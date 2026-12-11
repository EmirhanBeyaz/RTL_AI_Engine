"""Single-clock sequential safety checks and independent original-RTL replay."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from uuid import uuid4

from .eda_runner import EDARunner
from .execution import save_json, sha256
from .experiment_manager import fingerprint
from .sequential_contract import validate_design
from .sequential_results import classify_sby, trace_samples
from .source_snapshot import create_snapshot
from .asynchronous_timing import harness_body, initial_steps, is_asynchronous
from . import measurement_policy


def build_miter(ports, context):
    clock, reset = context["clock"]["port"], context["reset"]["port"]
    initial, active = context["reset"]["initial_cycles"], context["reset"]["active_level"]
    inputs = [n for n, p in ports.items() if p["direction"] == "input"]
    outputs = [n for n, p in ports.items() if p["direction"] == "output"]
    lines = ["module rtl_engine_seq_miter(" + ", ".join(inputs) + ");"]
    for name in inputs:
        lines.append(f"input wire [{ports[name]['width']-1}:0] {name};")
    for role, module in [("gold", "gold_dut"), ("gate", "gate_dut")]:
        for name in outputs:
            lines.append(f"wire [{ports[name]['width']-1}:0] __seq_{role}_{name};")
        connections = [f".{name}({name})" for name in inputs]
        connections += [f".{name}(__seq_{role}_{name})" for name in outputs]
        lines.append(f"{module} {role}(" + ", ".join(connections) + ");")
    if is_asynchronous(context):
        return "\n".join([*lines, *harness_body(ports, context), "endmodule", ""])
    lines.extend(["reg [3:0] __seq_reset_count = 0;", "reg __seq_ready = 0;",
                  f"always @(posedge {clock}) begin", "  if (!__seq_ready) begin",
                  f"    assume({reset} == 1'b{active});",
                  f"    if (__seq_reset_count == 4'd{initial-1}) __seq_ready <= 1;",
                  "    else __seq_reset_count <= __seq_reset_count + 1;", "  end"])
    for name, value in sorted(context["environment"]["constant_inputs"].items()):
        lines.append(f"  assume({name} == {ports[name]['width']}'d{value});")
    for name in context["comparison"]["outputs"]:
        lines.append(f"  if (__seq_ready) assert(__seq_gold_{name} == __seq_gate_{name});")
    lines.extend([f"  cover(__seq_ready && {reset} != 1'b{active});", "end", "endmodule", ""])
    return "\n".join(lines)


def prepare_design(runner, name, snapshot, context):
    role = "gold" if name == "reference" else "gate"
    relative = f"trials/{name}"
    folder = runner.directory / relative
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / "analysis.ys"
    script.write_text(runner.read_source(snapshot) + f"hierarchy -check -top {runner.config.top}\n"
                      f"proc\nflatten -noscopeinfo\ncheck -assert\nwrite_json {relative}/design.json\n"
                      f"rename {runner.config.top} {role}_dut\nwrite_verilog -noattr {relative}/{role}.v\n")
    result = runner.command(["yosys", "-Q", "-T", "-s", f"{relative}/analysis.ys"], f"{relative}/analysis.log")
    if result["status"] == "PASS":
        try:
            design = json.loads((folder / "design.json").read_text())
            ports, bits = validate_design(design, runner.config.top, context)
            state_types = {}
            for cell in design["modules"][runner.config.top].get("cells", {}).values():
                if cell["type"] in {"$dff", "$adff"}:
                    state_types[cell["type"]] = state_types.get(cell["type"], 0) + len(cell["connections"]["Q"])
            if is_asynchronous(context) and name == "reference" and not state_types.get("$adff"):
                raise ValueError("The asynchronous reference has no asynchronous-reset state")
            result.update(ports=ports, state_bits=bits, state_bits_by_type=state_types,
                          lowered_netlist=str(folder / f"{role}.v"))
        except ValueError as error:
            result.update(status="ERROR", reason=str(error))
    return result


def run_formal(runner, name, ports, mode, *, relative=None, gold_path=None, gate_path=None,
               miter_builder=None, cover_names=None, measure_resources=False, flatten=False):
    relative = relative or f"trials/{name}"
    folder = runner.directory / relative
    (folder / "miter.sv").write_text((miter_builder or build_miter)(ports, runner.config.proof_context))
    config = folder / f"{mode}.sby"
    timing_option = "multiclock on\n" if is_asynchronous(runner.config.proof_context) else ""
    engine = "abc pdr" if mode == "prove" and runner.config.proof_context.get("proof_engine") == "abc_pdr" else "smtbmc bitwuzla"
    config.write_text(f"[options]\nmode {mode}\ndepth {runner.config.depth}\n{timing_option}"
                      f"[engines]\n{engine}\n[script]\n"
                      "read_verilog -formal -sv gold.v gate.v miter.sv\nprep -top rtl_engine_seq_miter"
                      + (" -flatten\nopt_merge -share_all\nopt_clean\n" if flatten else "\n")
                      + f"[files]\n{gold_path or 'trials/reference/gold.v'}\n{gate_path or relative + '/gate.v'}\n{relative}/miter.sv\n")
    native_inputs = {runner.directory / (gold_path or 'trials/reference/gold.v'): 'gold.v',
                     runner.directory / (gate_path or relative + '/gate.v'): 'gate.v', folder / 'miter.sv': 'miter.sv'}
    before = {str(p): sha256(p) for p in [*native_inputs, config]} if miter_builder else {}
    result = runner.command(["sby", "-d", f"{relative}/{mode}", f"{relative}/{mode}.sby"], f"{relative}/{mode}.log",
                            measure_resources=measure_resources)
    result.update(classify_sby(folder / mode, result["returncode"], mode=mode,
                               timed_out=result["status"] == "TIMEOUT", engine=engine))
    result["config_sha256"] = sha256(config)
    if miter_builder:
        copies = {str(folder / mode / 'src' / local): before[str(p)] for p, local in native_inputs.items()}
        bound = all(Path(p).is_file() and sha256(Path(p)) == h for p, h in {**before, **copies}.items())
        result['artifact_binding'] = {'status': 'PASS' if bound else 'ERROR'}
        result['input_sha256'] = {**before, **{p: sha256(Path(p)) for p in copies if Path(p).is_file()}}
        if not bound and result['status'] not in {'ERROR', 'TIMEOUT'}:
            result.update(raw_formal_status=result['status'], status='ERROR', reason='Native SBY input binding failed')
    if mode == "cover":
        result["cover_traces"] = [str(p) for p in sorted((folder / mode / "engine_0").glob("trace*.vcd"))]
        if cover_names is not None:
            log = folder / mode / 'engine_0/logfile.txt'
            reached = set(re.findall(r'Reached cover statement.*?(cover_[A-Za-z_]+)', log.read_text() if log.exists() else ''))
            result['required_covers'] = list(cover_names)
            result['reached_covers'] = sorted(n for n in cover_names if 'cover_' + n in reached)
            if result['status'] == 'PASS' and set(result['reached_covers']) != set(cover_names):
                result.update(status='ERROR', reason='Cover completion lacks all required named statements')
    return result


def replay_testbench(top, parameters, ports, context, samples):
    clock = context["clock"]["port"]
    lines = ["`timescale 1ns/1ps", "module replay_tb;"]
    for name, port in ports.items():
        lines.append(f"{'reg' if port['direction']=='input' else 'wire'} [{port['width']-1}:0] {name};")
    settings = ", ".join(f".{name}({value})" for name, value in sorted(parameters.items()))
    lines.append(top + (" #(" + settings + ")" if settings else "") + " dut(" +
                 ", ".join(f".{name}({name})" for name in ports) + ");")
    lines.extend(["initial begin", f"  {clock} = 0;"])
    outputs = context["comparison"]["outputs"]
    for row in samples:
        if not is_asynchronous(context):
            lines.append(f"  {clock} = 0;")
        lines.extend(f"  {name} = {ports[name]['width']}'d{value};" for name, value in row["inputs"].items() if name != clock)
        if is_asynchronous(context):
            lines.append(f"  {clock} = 1'b{row['inputs'][clock]};")
        lines.append("  #2;")
        fmt = " ".join(n + "=%b" for n in outputs)
        lines.append(f'  $display("SEQ_SAMPLE {row["step"]} {fmt}", ' + ", ".join(outputs) + ");")
        lines.append("  #1;" if is_asynchronous(context) else f"  {clock} = 1; #2; {clock} = 0; #1;")
    lines.extend(["  $finish;", "end", "endmodule", ""])
    return "\n".join(lines)


def replay_counterexample(runner, name, snapshots, ports, equivalence, *, relative=None, gate_files=None,
                          require_mismatch=True, measure_resources=False, capture_inputs=False):
    if capture_inputs and gate_files is not None:
        raise ValueError('Captured event replay requires original source snapshots; mapped replay uses its own binding ledger')
    context = runner.config.proof_context
    trace = equivalence["counterexamples"][0]
    input_hashes = {str(Path(trace)): sha256(Path(trace))} if capture_inputs else {}
    try:
        samples = trace_samples(trace, ports, context)
    except ValueError as error:
        return {"status": "UNKNOWN", "reason": str(error), "trace": trace}
    relative = relative or f"trials/{name}"
    folder = runner.directory / relative
    (folder / "replay_tb.sv").write_text(replay_testbench(runner.config.top, runner.config.parameters, ports, context, samples))
    if capture_inputs:
        input_hashes[str(folder / 'replay_tb.sv')] = sha256(folder / 'replay_tb.sv')
        for snapshot in (snapshots['reference'], snapshots[name]):
            input_hashes.update({str(runner.directory / snapshot.prefix / logical): digest
                                 for logical, digest in snapshot.file_hashes.items()})
    observed = {}
    for role, snapshot in [("reference", snapshots["reference"]), ("candidate", snapshots[name])]:
        executable = f"{relative}/replay_{role}.vvp"
        command = ["iverilog", "-g2012", "-s", "replay_tb", "-o", executable]
        if role == "candidate" and gate_files is not None:
            (folder / "replay_mapped_tb.sv").write_text(replay_testbench(runner.config.top, {}, ports, context, samples))
            command.extend([*gate_files, f"{relative}/replay_mapped_tb.sv"])
        else:
            command.extend("-I" + p for p in snapshot.include_directories())
            command.extend("-D" + key + ("=" + str(value) if value is not None else "")
                           for key, value in sorted(snapshot.sources.defines.items()))
            command.extend([*snapshot.compiled_files(), f"{relative}/replay_tb.sv"])
        compiled = runner.command(command, f"{relative}/replay_{role}_compile.log", measure_resources=measure_resources)
        if compiled["status"] != "PASS":
            return {"status": compiled["status"], "reason": "Original RTL replay compilation failed", "trace": trace}
        if capture_inputs:
            input_hashes[str(runner.directory / executable)] = sha256(runner.directory / executable)
        simulated = runner.command(["vvp", executable], f"{relative}/replay_{role}.log", measure_resources=measure_resources)
        if simulated["status"] != "PASS":
            return {"status": simulated["status"], "reason": "Original RTL replay process failed", "trace": trace}
        rows = {}
        for line in Path(simulated["log"]).read_text().splitlines():
            match = re.fullmatch(r"SEQ_SAMPLE (\d+) (.*)", line)
            if not match:
                continue
            step = int(match[1])
            if step in rows:
                return {"status": "ERROR", "reason": "Duplicate replay sample", "trace": trace}
            pairs = match[2].split()
            values = {}
            for pair in pairs:
                output, _, bits = pair.partition("=")
                if output not in context["comparison"]["outputs"] or output in values or len(bits) != ports[output]["width"] or set(bits.lower()) - set("01xz"):
                    return {"status": "ERROR", "reason": "Malformed replay output", "trace": trace}
                values[output] = int(bits, 2) if set(bits) <= set("01") else None
            if set(values) != set(context["comparison"]["outputs"]):
                return {"status": "ERROR", "reason": "Missing replay output", "trace": trace}
            rows[step] = values
        if set(rows) != set(range(len(samples))):
            return {"status": "ERROR", "reason": "Replay samples are incomplete", "trace": trace}
        observed[role] = rows
    mismatches = []
    for row in samples:
        step = row["step"]
        row["rtl_outputs"] = {role: observed[role][step] for role in observed}
        if step < initial_steps(context):
            continue
        if any(value is None for outputs in row["rtl_outputs"].values() for value in outputs.values()):
            return {"status": "UNKNOWN", "reason": "Uninitialized post-reset RTL output; no state values were forced", "trace": trace}
        if row["rtl_outputs"] != row["formal_outputs"]:
            return {"status": "ERROR", "reason": "Original RTL replay disagrees with formal trace", "trace": trace}
        differing = [n for n in context["comparison"]["outputs"]
                     if observed["reference"][step][n] != observed["candidate"][step][n]]
        if differing:
            mismatch = {"step": step, "outputs": differing}
            if is_asynchronous(context):
                clock = context["clock"]["port"]
                mismatch.update(phase=step % 4, clock_edge=row["inputs"][clock] != samples[step-1]["inputs"][clock])
            mismatches.append(mismatch)
    result = {"status": "PASS" if bool(mismatches) == require_mismatch else "UNKNOWN", "trace": trace, "samples": samples,
              "mismatches": mismatches, "sampling": context["comparison"]["sampling"], "internal_state_forced": False}
    if not require_mismatch:
        result['evidence_kind'] = 'cover_replay'
    if capture_inputs:
        result['input_sha256'] = input_hashes
        if not all(Path(p).is_file() and sha256(Path(p)) == digest for p, digest in input_hashes.items()):
            result.update(status='ERROR', reason='Original RTL replay inputs changed during execution')
    if gate_files is not None:
        result["replay_scope"] = "original RTL snapshot versus measured mapped Verilog and Liberty-derived functional models"
    save_json(folder / ("counterexample.json" if require_mismatch else "replay.json"), result)
    return result


def evaluate_sequential(config, store, output_root, *, env=None, adapter=None):
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:8]
    directory = Path(output_root).resolve() / run_id
    directory.mkdir(parents=True)
    sources = {"reference": config.reference, **{c.name: c.source_set for c in config.candidates}}
    snapshots = {name: create_snapshot(source, directory, name) for name, source in sources.items()}
    context = config.proof_context
    report = {"schema_version": 4 if is_asynchronous(context) else 3, "kind": "sequential_equivalence", "run_id": run_id, "name": config.name,
              "top": config.top, "started_utc": datetime.now(timezone.utc).isoformat(), "status": "RUNNING",
              "result_path": str(directory / "results.json"), "run_directory": str(directory), "best": None,
              "config": config.as_dict(), "proof_context": context, "proof_context_sha256": fingerprint(context),
              "config_sha256": fingerprint(config.as_dict()), "comparison_key": None,
              "formal_scope": ("single-clock asynchronous-reset safety equivalence on an explicit four-phase time grid"
                               if is_asynchronous(context) else "single-posedge synchronous-reset safety equivalence; explicit assumptions and selected outputs"),
              "metrics_scope": "NOT_RUN: no optimization selection or PPA measurement in the F4 proof flow",
              "source_sets": {n: s.as_dict() for n, s in snapshots.items()}, "trials": [],
              "python": sys.version, "python_executable": sys.executable,
              "automation_sha256": {p.name: sha256(p) for p in sorted(Path(__file__).parent.glob("*.py"))}}
    if context["initial_state"] == "declared_or_unconstrained":
        report["initial_state_scope"] = ("Explicit source initialization is retained. Undeclared state and "
                                         "any unmapped initialization are unconstrained; compare after reset.")
    if adapter is not None:
        report.update(schema_version=1, kind='gated_control_event_equivalence', formal_scope=adapter.scope,
                      validation_adapter=adapter.identity(), input_manifest_sha256=sha256(config.path), optimization_success=False)
        report['proof_context_sha256'] = fingerprint({'context': context, 'parameters': config.parameters,
                                                      'adapter': report['validation_adapter']})
    for name, snapshot in snapshots.items():
        report["trials"].append({"name": name, "source_sha256": snapshot.digest, "source_manifest": snapshot.as_dict(),
                                 "eligible": False, **{k: {"status": "SKIPPED"} for k in ("lint", "analysis", "reachability", "equivalence")},
                                 "synthesis": {"status": "NOT_RUN", "reason": "Dedicated proof flow; no PPA or optimization decision"}})
    if measurement_policy.enabled(config):
        for trial in report["trials"]:
            trial["synthesis"]["reason"] = "Generic synthesis NOT_RUN; technology mapping is recorded separately"
    (directory / "input_manifest.json").write_bytes(config.path.read_bytes())
    save_json(directory / "results.json", report)
    store.begin(report)
    runner = EDARunner(config, directory, env=env)
    print(f"Sıralı deney: {run_id}\nKlasör: {directory}", flush=True)
    try:
        probes = {"yosys": ["yosys", "-V"], "verilator": ["verilator", "--version"], "sby": ["sby", "--version"],
                  "bitwuzla": ["bitwuzla", "--version"], "iverilog": ["iverilog", "-V"], "vvp": ["vvp", "-V"]}
        if measurement_policy.enabled(config):
            probes["sta"] = ["sta", "-version"]
            probes["abc"] = ["yosys-abc", "-c", "version"]
        if adapter is not None:
            probes['slang'] = ['yosys', '-Q', '-T', '-m', 'slang', '-p', 'help read_slang']
        tools = {}
        for name, command in probes.items():
            tools[name] = runner.command(command, f"tools/{name}.log", 15)
            tools[name]["version"] = Path(tools[name]["log"]).read_text().strip()
        report["tools"] = tools
        if any(t["status"] != "PASS" for t in tools.values()):
            raise ValueError("Required sequential proof/replay tools are unavailable")
        for trial in report["trials"]:
            name = trial["name"]
            trial["lint"] = adapter.lint(runner, name, snapshots[name]) if adapter is not None else runner.lint(name, snapshots[name])
            if trial["lint"]["status"] in {"PASS", "PASS_WITH_WARNINGS"}:
                trial["analysis"] = (adapter.prepare(runner, name, snapshots[name], context) if adapter is not None
                                     else prepare_design(runner, name, snapshots[name], context))
        reference = report["trials"][0]
        measurement_policy.attach(runner, reference, snapshots["reference"])
        for candidate, trial in zip(config.candidates, report["trials"][1:]):
            name = candidate.name
            trial["expected_equivalence"] = candidate.expected_equivalence
            if reference["analysis"]["status"] != "PASS" or trial["analysis"]["status"] != "PASS":
                trial["equivalence"] = {"status": "ERROR", "reason": "Reference/candidate analysis failed"}
            elif trial["analysis"]["ports"] != reference["analysis"]["ports"]:
                trial["equivalence"] = {"status": "ERROR", "reason": "Reference/candidate interfaces differ"}
            else:
                ports = reference["analysis"]["ports"]
                formal = adapter.formal if adapter is not None else run_formal
                trial["reachability"] = formal(runner, name, ports, "cover")
                if trial["reachability"]["status"] == "PASS":
                    trial["equivalence"] = formal(runner, name, ports, "prove")
                    if trial["equivalence"]["status"] == "FAIL":
                        replay_function = adapter.replay if adapter is not None else replay_counterexample
                        replay = replay_function(runner, name, snapshots, ports, trial["equivalence"])
                        trial["counterexample_replay"] = replay
                        if replay["status"] != "PASS":
                            trial["equivalence"].update(raw_status="FAIL", status=replay["status"], reason="Original RTL replay could not establish the counterexample")
                        else:
                            trial["equivalence"].update(rtl_counterexample_confirmed=True,
                                                        reason="Reachable base-case failure reproduced in both original RTL snapshots")
                    elif adapter is not None and trial['equivalence']['status'] == 'PASS':
                        trial['cover_replays'] = adapter.replay_covers(runner, name, snapshots, ports, trial['reachability'])
                        if not trial['cover_replays'] or any(r['status'] != 'PASS' for r in trial['cover_replays']):
                            trial['equivalence'].update(raw_status='PASS', status='UNKNOWN', reason='Original-source cover replay incomplete')
                else:
                    trial["equivalence"] = {"status": trial["reachability"]["status"], "reason": "Post-reset comparison reachability was not established"}
            trial["expectation_met"] = trial["equivalence"]["status"] == candidate.expected_equivalence
            measurement_policy.attach(runner, trial, snapshots[name])
            print(f"{name}: cover={trial['reachability']['status']}, formal={trial['equivalence']['status']}", flush=True)
    except Exception as error:
        report["reason"] = f"{type(error).__name__}: {error}"
    try:
        if adapter is not None:
            adapter.finalize(runner, report, snapshots)
        measurement_policy.complete(report, runner, snapshots)
    except Exception as error:
        reason = f"{'Event validation' if adapter is not None else 'Measurement'} finalization: {type(error).__name__}: {error}"
        if report.get('reason'):
            report['finalization_error'] = reason
        else:
            report['reason'] = reason
        report.update(best=None, optimization_success=False)
    report["sources_unchanged"] = all(s.unchanged(directory) for s in snapshots.values())
    accepted = (not report.get("reason") and report["sources_unchanged"] and
                report["trials"][0]["analysis"]["status"] == "PASS" and
                all(t.get("expectation_met") for t in report["trials"][1:]) and
                (not measurement_policy.enabled(config) or (measurement_policy.completed(report["trials"][0]) and
                 all(t.get("equivalence", {}).get("status") != "PASS" or measurement_policy.completed(t) for t in report["trials"][1:])))
                and report.get("measurement_inputs_unchanged", True))
    report["status"] = "PASS" if accepted else "ERROR"
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    save_json(directory / "results.json", report)
    lines = ["# Sıralı formel doğrulama", "", f"Deney `{run_id}`; kontrol kabulü **{report['status']}**.", "",
             ("Kontrol kabulü adayın optimizasyon başarısı değildir. Teknoloji sonuçları ve seçim aşağıdadır."
              if measurement_policy.enabled(config) else "Kontrol kabulü adayın optimizasyon başarısı değildir. PPA ve en iyi aday seçimi yapılmadı."), "",
             "| Aday | Reachability | Gerçek formal | RTL replay |", "|---|---|---|---|"]
    for trial in report["trials"][1:]:
        lines.append(f"| {trial['name']} | {trial['reachability']['status']} | {trial['equivalence']['status']} | {trial.get('counterexample_replay', {}).get('status', 'NOT_RUN')} |")
    lines.extend(measurement_policy.report_lines(report))
    lines.extend(["", "Varsayımlar, kapsam ve kaynak karmaları results.json içindedir.", ""])
    (directory / "REPORT.md").write_text("\n".join(lines))
    store.finish(report)
    print(f"Sıralı kontrol: {report['status']}; rapor: {directory / 'REPORT.md'}", flush=True)
    return report

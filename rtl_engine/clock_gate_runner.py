"""Native clock-gate safety/cover proofs and original-source event replay."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time
from uuid import uuid4

from .clock_gate_contract import validate_clock_gate_design
from .eda_runner import EDARunner
from .execution import save_json, sha256
from .experiment_manager import fingerprint
from .sequential_results import classify_sby
from .source_snapshot import create_snapshot
from .lint_policy import classify_lint, lint_accepted


MITER = "rtl_engine_clock_gate_miter"
COVERS = {
    "functional_enable": "__cg_phase == 2 && cg_enable && !cg_scan && cg_gold",
    "scan_override": "__cg_phase == 2 && !cg_enable && cg_scan && cg_gold",
    "disabled": "__cg_phase == 2 && !cg_enable && !cg_scan && !cg_gold",
    "high_enable_change": "__cg_phase == 3 && cg_enable != __cg_prev_en && !cg_scan && !__cg_prev_scan",
    "high_scan_change": "__cg_phase == 3 && cg_scan != __cg_prev_scan && !cg_enable && !__cg_prev_en",
    "low_data_change": "__cg_phase == 1 && (cg_enable != __cg_prev_en || cg_scan != __cg_prev_scan)",
    "stopped_two_cycles": "__cg_phase == 3 && __cg_blocked >= 8 && !cg_gold",
    "restart_after_stop": "__cg_phase == 3 && __cg_stopped_seen && cg_gold",
}


def build_clock_gate_miter(config):
    signals = config.signals
    names = {"clock": "cg_clock", "enable": "cg_enable", "scan": "cg_scan"}
    lines = [f"module {MITER}(input wire cg_clock, cg_enable, cg_scan);", "wire cg_gold, cg_gate;"]
    for role in ("gold", "gate"):
        connections = [f".{signals[k]}({v})" for k, v in names.items()]
        connections.append(f".{signals['output']}(cg_{role})")
        lines.append(f"{role}_dut {role}(" + ", ".join(connections) + ");")
    lines.extend(["reg [1:0] __cg_phase = 0;", "reg __cg_ready = 0;",
                  "reg __cg_prev_en, __cg_prev_scan, __cg_expected, __cg_prev_gold;",
                  "reg [3:0] __cg_blocked = 0; reg __cg_stopped_seen = 0;",
                  "always @($global_clock) begin",
                  "  __cg_phase <= __cg_phase + 1; __cg_ready <= 1;",
                  "  __cg_prev_en <= cg_enable; __cg_prev_scan <= cg_scan; __cg_prev_gold <= cg_gold;",
                  "  if (__cg_phase == 1) __cg_expected <= cg_enable | cg_scan;",
                  "  if (__cg_ready && !cg_gold && !cg_enable && !cg_scan) begin",
                  "    if (__cg_blocked < 8) __cg_blocked <= __cg_blocked + 1;",
                  "  end else __cg_blocked <= 0;",
                  "  if (__cg_blocked >= 8) __cg_stopped_seen <= 1;", "end",
                  "always @* begin", "  assume(cg_clock == __cg_phase[1]);",
                  "  if (__cg_ready && !__cg_phase[0]) begin",
                  "    assume(cg_enable == __cg_prev_en); assume(cg_scan == __cg_prev_scan);", "  end",
                  "  if (__cg_ready) begin", "    assert(cg_gold == cg_gate);",
                  "    if (!cg_clock) assert(!cg_gold);",
                  "    if (cg_clock) assert(cg_gold == __cg_expected);",
                  "    if (__cg_phase == 3) assert(cg_gold == __cg_prev_gold);", "  end"])
    for label, condition in COVERS.items():
        lines.append(f"  cover_{label}: cover(__cg_ready && ({condition}));")
    return "\n".join([*lines, "end", "endmodule", ""])


def prepare(runner, name, snapshot):
    relative = f"trials/{name}"
    folder = runner.directory / relative
    folder.mkdir(parents=True, exist_ok=True)
    role = "gold" if name == "reference" else "gate"
    script = folder / "analysis.ys"
    script.write_text(runner.read_source(snapshot) + f"hierarchy -check -top {runner.config.top}\n"
                      f"proc\nflatten -noscopeinfo\nopt_clean\ncheck -assert\nwrite_json {relative}/design.json\n"
                      f"rename {runner.config.top} {role}_dut\nwrite_verilog -noattr {relative}/{role}.v\n")
    result = runner.command(["yosys", "-Q", "-T", "-s", f"{relative}/analysis.ys"], f"{relative}/analysis.log", measure_resources=True)
    if result["status"] == "PASS":
        try:
            result.update(validate_clock_gate_design(json.loads((folder / "design.json").read_text()),
                                                    runner.config, reference=name == "reference"))
        except (ValueError, KeyError) as error:
            result.update(status="ERROR", reason=str(error))
    return result


def run_proof(runner, name, mode):
    relative = f"trials/{name}"
    folder = runner.directory / relative
    (folder / "miter.sv").write_text(build_clock_gate_miter(runner.config))
    script = folder / f"{mode}.sby"
    script.write_text(f"[options]\nmode {mode}\ndepth {runner.config.formal_depth}\nmulticlock on\n"
                      "[engines]\nsmtbmc bitwuzla\n[script]\n"
                      f"read_verilog -formal -sv gold.v gate.v miter.sv\nprep -top {MITER}\n"
                      f"[files]\ntrials/reference/gold.v\n{relative}/gate.v\n{relative}/miter.sv\n")
    inputs = {runner.directory / "trials/reference/gold.v": "gold.v", folder / "gate.v": "gate.v",
              folder / "miter.sv": "miter.sv"}
    before = {str(p): sha256(p) for p in [*inputs, script]}
    result = runner.command(["sby", "-d", f"{relative}/{mode}", f"{relative}/{mode}.sby"],
                            f"{relative}/{mode}.log", measure_resources=True)
    result.update(classify_sby(folder / mode, result["returncode"], mode=mode, timed_out=result["status"] == "TIMEOUT"))
    result["config_sha256"] = sha256(script)
    binding = (all(Path(p).is_file() and sha256(Path(p)) == digest for p, digest in before.items())
               and all((folder / mode / "src" / local).is_file()
                       and sha256(folder / mode / "src" / local) == before[str(p)] for p, local in inputs.items()))
    result["input_sha256"] = {**before, **{str(folder / mode / "src" / local): sha256(folder / mode / "src" / local)
                                          for local in inputs.values() if (folder / mode / "src" / local).is_file()}}
    result["artifact_binding"] = {"status": "PASS" if binding else "ERROR"}
    if not binding and result["status"] not in {"TIMEOUT", "ERROR"}:
        result.update(raw_formal_status=result["status"], status="ERROR", reason="Native proof inputs do not bind to the prepared models")
    if mode == "cover":
        result["cover_traces"] = [str(p) for p in sorted((folder / mode / "engine_0").glob("trace*.vcd"))]
        log = folder / mode / "engine_0/logfile.txt"
        reached = set(re.findall(r"Reached cover statement.*?(cover_[A-Za-z_]+)", log.read_text() if log.exists() else ""))
        result["required_covers"] = list(COVERS)
        result["reached_covers"] = sorted(label for label in COVERS if "cover_" + label in reached)
        if result["status"] == "PASS" and set(result["reached_covers"]) != set(COVERS):
            result.update(status="ERROR", reason="Cover PASS lacks every required named cover")
    return result


def read_event_trace(path):
    path = Path(path)
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Trace exceeds replay limit")
    required = {"cg_clock": 1, "cg_enable": 1, "cg_scan": 1, "cg_gold": 1, "cg_gate": 1,
                "__cg_phase": 2, "__cg_ready": 1}
    scope, names, frames, changes = [], {}, [], {}
    step_id = None
    for line in [*path.read_text().splitlines(), "#end"]:
        words = line.split()
        if line.startswith("$scope"):
            scope.append(words[2])
        elif line.startswith("$upscope"):
            scope.pop()
        elif line.startswith("$var"):
            if words[4] == "smt_step" and not scope:
                step_id = words[3]
            if scope == [MITER] and words[4] in required:
                if words[4] in names or int(words[2]) != required[words[4]]:
                    raise ValueError("Duplicate trace signal or wrong width")
                names[words[4]] = words[3]
        elif line.startswith("#"):
            if step_id in changes:
                frames.append(changes)
            changes = {}
        elif len(words) == 2 and line.startswith("b"):
            changes[words[1]] = words[0][1:]
        elif line and line[0] in "01xz" and not line.startswith("$"):
            changes[line[1:]] = line[0]
    if not frames or set(names) != set(required):
        raise ValueError("Missing full top-level event trace inputs/outputs")
    samples = []
    for index, frame in enumerate(frames):
        if index == len(frames)-1 and not any(names[n] in frame for n in required):
            continue
        if set(frame.get(step_id, "")) - set("01") or not frame.get(step_id) or int(frame[step_id], 2) != len(samples):
            raise ValueError("Trace steps must be contiguous from initialization")
        values = {}
        for name, width in required.items():
            bits = frame.get(names[name], "")
            if len(bits) != width or set(bits) - set("01"):
                raise ValueError("Incomplete or unknown trace sample; never fill missing bits")
            values[name] = int(bits, 2)
        samples.append({"step": len(samples), "phase": values["__cg_phase"],
                        "ready": values["__cg_ready"],
                        "inputs": {key: values[key] for key in ("cg_clock", "cg_enable", "cg_scan")},
                        "formal_outputs": {"reference": values["cg_gold"], "candidate": values["cg_gate"]}})
    validate_event_samples(samples)
    return samples


def validate_event_samples(samples):
    if len(samples) < 2:
        raise ValueError("No comparison after initial low observation")
    for index, row in enumerate(samples):
        if (row["step"] != index or row["phase"] != index % 4 or row["ready"] != int(index > 0)
                or set(row["inputs"]) != {"cg_clock", "cg_enable", "cg_scan"}
                or any(type(v) is not int or v not in (0, 1) for v in row["inputs"].values())
                or row["inputs"]["cg_clock"] != (index % 4)//2):
            raise ValueError("Trace violates clock phase/initial observation contract")
        if index and index % 4 in (0, 2):
            if any(row["inputs"][n] != samples[index-1]["inputs"][n] for n in ("cg_enable", "cg_scan")):
                raise ValueError("Trace changes enable/scan at a clock edge")


def replay_events(runner, name, snapshots, trace, *, label="counterexample", require_mismatch=True):
    folder = runner.directory / "trials" / name / label
    folder.mkdir(parents=True, exist_ok=True)
    try:
        trace_digest = sha256(Path(trace))
        samples = read_event_trace(trace)
    except (ValueError, OSError) as error:
        return {"status": "UNKNOWN", "trace": str(trace), "reason": str(error)}
    signals = runner.config.signals
    lines = ["`timescale 1ns/1ps", "module replay_tb;", "reg cg_clock, cg_enable, cg_scan; wire observed;"]
    connections = [f".{signals[k]}({v})" for k, v in {"clock": "cg_clock", "enable": "cg_enable", "scan": "cg_scan", "output": "observed"}.items()]
    lines.extend([runner.config.top + " dut(" + ", ".join(connections) + ");", "initial begin"])
    for row in samples:
        lines.extend(f"  {n} = 1'b{v};" for n, v in row["inputs"].items())
        lines.extend(["  #2;", f'  $display("CG_SAMPLE {row["step"]} %b", observed);', "  #1;"])
    lines.extend(["  $finish; end", "endmodule", ""])
    (folder / "replay_tb.sv").write_text("\n".join(lines))
    input_hashes = {str(Path(trace)): trace_digest, str(folder / "replay_tb.sv"): sha256(folder / "replay_tb.sv")}
    for snapshot in (snapshots["reference"], snapshots[name]):
        input_hashes.update({str(runner.directory / snapshot.prefix / logical): digest
                             for logical, digest in snapshot.file_hashes.items()})
    relative = folder.relative_to(runner.directory).as_posix()
    observed = {}
    for role, snapshot in [("reference", snapshots["reference"]), ("candidate", snapshots[name])]:
        command = ["iverilog", "-g2012", "-s", "replay_tb", "-o", f"{relative}/{role}.vvp"]
        command.extend("-I" + p for p in snapshot.include_directories())
        command.extend("-D" + k + ("=" + str(v) if v is not None else "") for k, v in sorted(snapshot.sources.defines.items()))
        compiled = runner.command([*command, *snapshot.compiled_files(), f"{relative}/replay_tb.sv"], f"{relative}/{role}_compile.log", measure_resources=True)
        if compiled["status"] != "PASS":
            return {"status": compiled["status"], "trace": str(trace), "reason": "Original model replay compilation failed"}
        input_hashes[str(folder / f"{role}.vvp")] = sha256(folder / f"{role}.vvp")
        simulated = runner.command(["vvp", f"{relative}/{role}.vvp"], f"{relative}/{role}.log", measure_resources=True)
        if simulated["status"] != "PASS":
            return {"status": simulated["status"], "trace": str(trace), "reason": "Original model replay failed"}
        rows = {}
        for line in Path(simulated["log"]).read_text().splitlines():
            match = re.fullmatch(r"CG_SAMPLE (\d+) ([01xz])", line)
            if match:
                step, bits = int(match[1]), match[2]
                if step in rows:
                    return {"status": "ERROR", "reason": "Duplicate replay sample"}
                rows[step] = int(bits) if bits in "01" else None
        if set(rows) != set(range(len(samples))):
            return {"status": "ERROR", "reason": "Incomplete replay samples"}
        observed[role] = rows
    mismatches = []
    status, reason = "PASS", "Original source event replay agrees with formal outputs"
    for row in samples:
        step = row["step"]
        row["rtl_outputs"] = {role: observed[role][step] for role in observed}
        if not row["ready"]:
            continue
        if None in row["rtl_outputs"].values():
            status, reason = "UNKNOWN", "Uninitialized observed output; no internal state was forced"
            break
        if row["rtl_outputs"] != row["formal_outputs"]:
            status, reason = "ERROR", "Original model replay disagrees with formal observations"
            break
        if observed["reference"][step] != observed["candidate"][step]:
            mismatches.append({"step": step, "phase": row["phase"],
                               "clock_edge": row["inputs"]["cg_clock"] != samples[step-1]["inputs"]["cg_clock"]})
    if status == "PASS" and require_mismatch != bool(mismatches):
        status, reason = "UNKNOWN", "Replay did not confirm the required equivalence/mismatch"
    if not all(Path(p).is_file() and sha256(Path(p)) == digest for p, digest in input_hashes.items()):
        status, reason = "ERROR", "Original-model replay inputs changed"
    result = {"status": status, "reason": reason, "trace": str(trace), "samples": samples,
              "mismatches": mismatches, "internal_state_forced": False, "sampling": runner.config.proof_context["sampling"],
              "path": str(folder / "results.json"), "input_sha256": input_hashes}
    save_json(folder / "results.json", result)
    return result


def evaluate_clock_gate(config, store, output_root, *, env=None):
    started = time.monotonic()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:8]
    directory = Path(output_root).resolve() / run_id
    directory.mkdir(parents=True)
    sources = {"reference": config.reference, **{c.name: c.source_set for c in config.candidates}}
    snapshots = {n: create_snapshot(s, directory, n) for n, s in sources.items()}
    report = {"schema_version": 1, "kind": "clock_gate_event_equivalence", "run_id": run_id,
              "name": config.name, "top": config.top, "started_utc": datetime.now(timezone.utc).isoformat(),
              "status": "RUNNING", "result_path": str(directory / "results.json"), "run_directory": str(directory),
              "config": config.as_dict(), "config_sha256": sha256(config.path), "config_resolved_sha256": fingerprint(config.as_dict()),
              "proof_context": config.proof_context,
              "proof_context_sha256": fingerprint({"timing": config.proof_context, "signals": config.signals}),
              "source_sets": {n: s.as_dict() for n, s in snapshots.items()}, "best": None, "comparison_key": None,
              "optimization_success": False, "formal_scope": "transparent-low clock gate; settled binary observations on a four-phase free-running parent clock",
              "metrics_scope": "NOT_RUN: no technology ICG, clock tree, STA, power or core equivalence",
              "python": sys.version, "python_executable": sys.executable,
              "automation_sha256": {p.name: sha256(p) for p in sorted(Path(__file__).parent.glob("*.py"))}, "trials": []}
    for name, snapshot in snapshots.items():
        report["trials"].append({"name": name, "source_sha256": snapshot.digest, "source_manifest": snapshot.as_dict(), "eligible": False,
                                 **{k: {"status": "SKIPPED"} for k in ("lint", "analysis", "reachability", "equivalence")},
                                 "synthesis": {"status": "NOT_RUN"}, "measurement": {"status": "NOT_RUN"}})
    (directory / "input_manifest.json").write_bytes(config.path.read_bytes())
    save_json(directory / "results.json", report)
    store.begin(report)
    runner = EDARunner(config, directory, env=env)
    ledger = {}
    try:
        probes = {"yosys": ["yosys", "-V"], "verilator": ["verilator", "--version"], "sby": ["sby", "--version"],
                  "bitwuzla": ["bitwuzla", "--version"], "iverilog": ["iverilog", "-V"], "vvp": ["vvp", "-V"]}
        report["tools"] = {n: runner.command(c, f"tools/{n}.log", 15) for n, c in probes.items()}
        for info in report["tools"].values():
            info["version"] = Path(info["log"]).read_text().strip()
        if any(info["status"] != "PASS" for info in report["tools"].values()):
            raise ValueError("Required real clock-gate proof/replay tools are unavailable")
        for trial in report["trials"]:
            name = trial["name"]
            trial["lint"] = runner.lint(name, snapshots[name])
            if name == "reference" and config.reference_lint_acceptance is not None:
                rule = {k: v for k, v in config.reference_lint_acceptance.items() if k != "schema_version"}
                trial["lint"] = classify_lint({**trial["lint"], "status": trial["lint"]["process_status"]},
                                              Path(trial["lint"]["log"]).read_text(), snapshots[name],
                                              {"schema_version": 1, "waivers": [rule]})
            if lint_accepted(trial["lint"]):
                trial["analysis"] = prepare(runner, name, snapshots[name])
                if trial["analysis"]["status"] == "PASS":
                    for filename in ("analysis.ys", "design.json", "gold.v" if name == "reference" else "gate.v"):
                        path = directory / "trials" / name / filename
                        ledger[str(path)] = sha256(path)
        for candidate, trial in zip(config.candidates, report["trials"][1:]):
            name = candidate.name
            trial["expected_equivalence"] = candidate.expected_equivalence
            if report["trials"][0]["analysis"]["status"] != "PASS" or trial["analysis"]["status"] != "PASS":
                trial["equivalence"] = {"status": "ERROR", "reason": "Reference/candidate analysis did not pass"}
                continue
            trial["reachability"] = run_proof(runner, name, "cover")
            trial["equivalence"] = run_proof(runner, name, "prove")
            for phase in ("reachability", "equivalence"):
                for path, digest in trial[phase].get("input_sha256", {}).items():
                    if path in ledger and ledger[path] != digest:
                        trial["equivalence"].update(status="ERROR", reason="Proof replaced the initial prepared-model hash")
                    ledger.setdefault(path, digest)
            folder = directory / "trials" / name
            for filename in ("miter.sv", "cover.sby", "prove.sby"):
                ledger.setdefault(str(folder / filename), sha256(folder / filename))
            if trial["equivalence"]["status"] == "FAIL":
                replay = replay_events(runner, name, snapshots, trial["equivalence"]["counterexamples"][0])
                trial["counterexample_replay"] = replay
                trial["equivalence"]["rtl_counterexample_confirmed"] = replay["status"] == "PASS"
                if replay["status"] != "PASS":
                    trial["equivalence"].update(raw_status="FAIL", status=replay["status"], reason=replay["reason"])
            elif trial["equivalence"]["status"] == "PASS":
                traces = trial["reachability"].get("cover_traces", [])
                trial["cover_replays"] = [replay_events(runner, name, snapshots, trace, label="cover_replay_" + str(i),
                                                       require_mismatch=False) for i, trace in enumerate(traces)]
                if (trial["reachability"]["status"] != "PASS" or not traces
                        or any(r["status"] != "PASS" for r in trial["cover_replays"])):
                    trial["equivalence"].update(raw_status="PASS", status="UNKNOWN", reason="Required cover/original-source event replay incomplete")
            trial["expectation_met"] = trial["equivalence"]["status"] == candidate.expected_equivalence
            for replay in [trial.get("counterexample_replay", {}), *trial.get("cover_replays", [])]:
                for path, digest in replay.get("input_sha256", {}).items():
                    if path in ledger and ledger[path] != digest:
                        trial["equivalence"].update(status="ERROR", reason="Replay replaced a previously captured input hash")
                        trial["expectation_met"] = False
                    ledger.setdefault(path, digest)
    except Exception as error:
        report["reason"] = f"{type(error).__name__}: {error}"
    report["sources_unchanged"] = all(s.unchanged(directory) for s in snapshots.values())
    report["lint_clean"] = all(t["lint"].get("lint_clean", False) for t in report["trials"])
    report["proof_input_sha256"] = ledger
    report["proof_inputs_unchanged"] = all(Path(p).is_file() and sha256(Path(p)) == value for p, value in ledger.items())
    report["status"] = "PASS" if (not report.get("reason") and report["sources_unchanged"] and report["proof_inputs_unchanged"]
                                    and sha256(config.path) == report["config_sha256"]
                                    and fingerprint(config.as_dict()) == report["config_resolved_sha256"]
                                    and all(t.get("expectation_met") and t["reachability"]["status"] == "PASS"
                                            for t in report["trials"][1:])) else "ERROR"
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    commands = [json.loads(p.read_text()) for p in directory.rglob("*.command.json")]
    measured = [c["resources"] for c in commands if {"user_seconds", "system_seconds", "max_rss_kib"} <= set(c.get("resources", {}))]
    report["resource_summary"] = {
        "wall_seconds": round(time.monotonic() - started, 6), "command_count": len(commands),
        "command_duration_seconds": round(sum(c["duration_seconds"] for c in commands), 6),
        "monitored_commands": len(measured), "unmonitored_commands": len(commands)-len(measured),
        "measured_command_user_seconds": round(sum(c["user_seconds"] for c in measured), 6) if measured else None,
        "measured_command_system_seconds": round(sum(c["system_seconds"] for c in measured), 6) if measured else None,
        "max_observed_command_rss_kib": max((c["max_rss_kib"] for c in measured), default=None),
        "scope": "GNU time child accounting for monitored native commands only; peak is max, not sum; Python driver and unmonitored lint/version costs have no CPU/RSS total",
    }
    save_json(directory / "results.json", report)
    lines = ["# Clock-gate olay doğrulaması", "", f"Deney: `{run_id}`; kontrol beklentileri: **{report['status']}**.",
             "", "| Aday | Lint | Cover | Gerçek formal |", "|---|---|---|---|"]
    lines.extend(f"| {t['name']} | {t['lint']['status']} | {t['reachability']['status']} | {t['equivalence']['status']} |" for t in report["trials"])
    lines.extend(["", "Negatif kontrol beklentisinin karşılanması optimizasyon başarısı değildir.",
                  "Bu sonuç core/sleep/reset, teknoloji ICG/STA veya güç ispatı/ölçümü değildir.", ""])
    (directory / "REPORT.md").write_text("\n".join(lines))
    store.finish(report)
    print(f"Clock-gate deneyi: {report['status']}; sonuç: {directory / 'results.json'}", flush=True)
    return report

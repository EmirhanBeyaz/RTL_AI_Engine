"""EC-09 diagnostic full-core technology mapping, event proof, and active-clock STA."""
import argparse
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import json
import re

from rtl_engine.configuration import SourceMember, overridden_sources, source_set
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.event_validation import event_proof, replay_root
from rtl_engine.execution import save_json, sha256
from rtl_engine.liberty_icg import icg_model
from rtl_engine.postmap_verification import check_models, port_signature
from rtl_engine.root_clock_events import ROOT_TIMING, build_root_miter
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.technology_config import read_liberty
from rtl_engine.technology_measurement import mapped_area
from scripts import cv32e40p_core_event_profile as event_profile
from scripts.run_ec09_core import CONFIGS, CORE_TARGET, read, verify_inputs

TOP = "cv32e40p_top"
GATE = "platforms/cv32e40p/cv32e40p_clock_gate.sv"
ICG = "CLKGATETST_X1"
PROOF_TIMEOUT = 180
PROOF_DEPTH = 24
MAP_TIMEOUT = 240
STA_TIMEOUT = 90
LATCH_MAP = '''module \\$_DLATCH_P_ (input D, input E, output Q);
  DLH_X1 _TECHMAP_REPLACE_ (.D(D), .G(E), .Q(Q));
endmodule
module \\$_DLATCH_N_ (input D, input E, output Q);
  DLL_X1 _TECHMAP_REPLACE_ (.D(D), .GN(E), .Q(Q));
endmodule
'''
LIB_PATH = CONFIGS / "technology/nangate45_typical.json"


def ys(runner, name, recipe, timeout=None):
    (runner.directory / (name + ".ys")).write_text(recipe)
    return runner.command(["yosys", "-Q", "-T", "-s", name + ".ys"], name + ".log", timeout,
                          measure_resources=True)


def require_pass(result):
    if result["status"] != "PASS":
        raise ValueError(f'{result["status"]}: {result["log"]}')


def binding(out, files):
    return {name: sha256(out / name) for name in files}


def unchanged(out, first):
    return all((out / name).is_file() and sha256(out / name) == digest for name, digest in first.items())


def make_snapshots(root, role, out, core):
    manifest = CONFIGS / "cv32e40p_pilot.json"
    original = source_set(core["source_set"], manifest.parent)
    if role == "candidate":
        integration = read(root / "integration/latest.json")
        if integration["status"] != "PASS_WITH_WARNINGS":
            raise ValueError("The exact c01 core instance must be integrated before candidate mapping")
        accepted = read(integration["result_path"])
        expected = accepted["contexts"]["candidate"]["source_manifest"]["file_sha256"]
        original = overridden_sources(original, {CORE_TARGET: str(root / "c01.sv")}, manifest.parent)
        if {m.relative_path: sha256(m.path) for m in original.members} != expected:
            raise ValueError("Candidate tech input is different from the integrated c01 source set")
    snapshot = create_snapshot(original, out, "original")
    overrides = {GATE: str(PROJECT / "platforms/cv32e40p/technology/nangate45_clock_gate.sv")}
    tech = overridden_sources(original, overrides, manifest.parent)
    stub_path = out / "icg_stub.v"
    stub_path.write_text(f"(* blackbox *) module {ICG}(input CK, E, SE, output GCK); endmodule\n")
    logical = "technology/icg_stub.v"
    tech = replace(tech, files=tech.files + (logical,), members=tech.members + (SourceMember(logical, stub_path, "source"),))
    technology = create_snapshot(tech, out, "technology")
    different = [name for name, digest in snapshot.file_hashes.items() if technology.file_hashes[name] != digest]
    if different != [GATE]:
        raise ValueError("Mapping source must differ from original only at the clock-gate adapter")
    return snapshot, technology


def map_core(runner, technology, report):
    out = runner.directory
    (out / "latch_map.v").write_text(LATCH_MAP)
    (out / "abc.constr").write_text("set_driving_cell BUF_X1\nset_load 5.0\n")
    recipe = runner.read_source(technology) + f"""read_liberty -lib -overwrite library.lib
hierarchy -check -top {TOP}
synth -top {TOP} -noabc
dfflibmap -liberty library.lib
techmap -map latch_map.v
abc -liberty library.lib -constr abc.constr -D 1000
flatten -noscopeinfo
clean
hierarchy -check -top {TOP}
check -assert
tee -o stat.json stat -json -liberty library.lib
write_json netlist.json
write_verilog -noattr netlist.v
"""
    result = ys(runner, "mapping", recipe, MAP_TIMEOUT)
    report["mapping"] = {**result, "stage": "hierarchical synthesis and ABC, then post-map flattening"}
    require_pass(result)
    first = binding(out, ("mapping.ys", "abc.constr", "latch_map.v", "netlist.v", "netlist.json", "stat.json", "library.lib"))
    report["mapping_binding"] = first
    require_pass(ys(runner, "read_exported", f"""read_liberty -lib library.lib
read_verilog netlist.v
hierarchy -check -top {TOP}
write_json exported.json
tee -o exported_stat.json stat -json -liberty library.lib
"""))
    raw, exported = read(out / "netlist.json"), read(out / "exported.json")
    library = read_liberty(out / "library.lib", first["library.lib"])
    raw_area = mapped_area(raw, read(out / "stat.json"), TOP, library)
    area = mapped_area(exported, read(out / "exported_stat.json"), TOP, library)
    top = exported["modules"][TOP]
    if raw_area != area or port_signature(top) != port_signature(raw["modules"][TOP]):
        raise ValueError("Exported mapped cell, area or port representation mismatch")
    report["mapping"]["area"] = area
    return exported, library


def clock_topology(design):
    top = design["modules"][TOP]
    cells = top["cells"]
    root = top["ports"]["clk_i"]["bits"]
    reset = top["ports"]["rst_ni"]["bits"]
    gates = [(name, cell["connections"]) for name, cell in cells.items() if cell["type"] == ICG]
    if len(gates) != 1 or gates[0][1]["CK"] != root or gates[0][1]["SE"] != top["ports"]["scan_cg_en_i"]["bits"]:
        raise ValueError("Mapped FPU=0 core must have the expected single root/scan clock gate")
    name, pins = gates[0]
    clock_bits = {"root_clk": root, "core_clk": pins["GCK"]}
    grouped = {key: [] for key in clock_bits}
    other = []
    resets = {"direct": 0, "other": 0, "none": 0}
    latches = []
    for instance, cell in cells.items():
        connections = cell["connections"]
        if cell["type"].startswith("DFF"):
            matched = next((key for key, value in clock_bits.items() if connections.get("CK") == value), None)
            (grouped[matched] if matched else other).append(instance)
            reset_pins = [connections[key] for key in ("RN", "SN") if key in connections]
            resets["direct" if reset in reset_pins else "other" if reset_pins else "none"] += 1
        elif cell["type"].startswith(("DLH_", "DLL_")):
            enable_pin = "G" if cell["type"].startswith("DLH_") else "GN"
            enabled_by = connections[enable_pin]
            aliases = sorted(n for n, net in top["netnames"].items()
                             if not net.get("hide_name", 0) and enabled_by == net["bits"])
            latches.append({"instance": instance, "type": cell["type"], "enable_pin": enable_pin,
                            "enable_aliases": aliases, "enable_bits": enabled_by})
    return {"icg": name, "root_port": "clk_i", "reset_port": "rst_ni", "reset_polarity": 0,
            "ff_groups": grouped, "ff_other_clocks": other, "ff_async_pin_counts": resets, "latches": latches}


def models(runner, exported, library, icg_verilog):
    out = runner.directory
    require_pass(ys(runner, "import_models",
                    "read_liberty -ignore_miss_func library.lib\nwrite_verilog -noattr ordinary_models.v\n"))
    cell_models = (out / "ordinary_models.v").read_text() + "\n" + icg_verilog
    (out / "cell_models.v").write_text(cell_models)
    require_pass(ys(runner, "check_models", "read_verilog -sv cell_models.v\nproc\nwrite_json cell_models.json\n"))
    coverage = check_models(exported, TOP, read(out / "cell_models.json"), library)
    netlist = (out / "netlist.v").read_text()
    top_start = f"module {TOP}("
    if netlist.count(top_start) != 1:
        raise ValueError("Ambiguous mapped top declaration")
    (out / "mapped_formal.v").write_text(netlist.replace(top_start, "module gate_dut(", 1) + "\n" + cell_models)
    (out / "mapped_replay.v").write_text(netlist + "\n" + cell_models)
    return coverage


def sta(runner, design, topology):
    out = runner.directory
    inputs = list(design["modules"][TOP]["ports"])
    data = [name for name in inputs if design["modules"][TOP]["ports"][name]["direction"] == "input"
            and name not in {"clk_i", "rst_ni"}]
    data = [name + "[*]" if len(design["modules"][TOP]["ports"][name]["bits"]) > 1 else name for name in data]
    targets = " ".join(data)
    icg = topology["icg"]
    sdc = f"""# Active-clock, pre-layout engineering constraint. No false paths are added.
create_clock -name root_clk -period 10.0 [get_ports clk_i]
create_generated_clock -name core_clk -source [get_ports clk_i] -divide_by 1 [get_pins {{{icg}/GCK}}]
set_input_delay -clock root_clk -max 2.5 [get_ports {{{targets}}}]
set_input_delay -clock root_clk -min 2.5 [get_ports {{{targets}}}]
set_input_delay -clock root_clk -clock_fall -add_delay -max 2.5 [get_ports {{{targets}}}]
set_input_delay -clock root_clk -clock_fall -add_delay -min 2.5 [get_ports {{{targets}}}]
set_input_delay -clock root_clk -clock_fall -max 2.5 [get_ports rst_ni]
set_input_delay -clock root_clk -clock_fall -min 2.5 [get_ports rst_ni]
set_input_transition 0.05 [get_ports {{{targets} rst_ni}}]
set_output_delay -clock root_clk -max 1.0 [all_outputs]
set_output_delay -clock root_clk -min 0.0 [all_outputs]
set_load 5.0 [all_outputs]
set_clock_transition 0.05 [get_clocks root_clk]
set_clock_uncertainty -setup 0.05 [all_clocks]
set_propagated_clock [all_clocks]
"""
    (out / "constraints.sdc").write_text(sdc)
    lines = ["""if {[catch {
read_liberty library.lib
read_verilog netlist.v
link_design cv32e40p_top
read_sdc constraints.sdc
report_units
report_clock_properties [all_clocks]
set status [open timing_coverage.txt w]
puts $status "CHECK_SETUP [check_setup -verbose]"
puts $status "CLOCKS [llength [all_clocks]]"
"""]
    for clock, names in topology["ff_groups"].items():
        lines.append(f"set pins {{{' '.join(x + '/CK' for x in names)}}}")
        lines += ["set missing 0", "foreach name $pins {",
                  "  set pin [get_pins $name]", "  set found [get_property $pin clocks]",
                  f'  if {{[llength $found]!=1 || [get_property [lindex $found 0] name] ne "{clock}"}} {{incr missing}}',
                  "}", f'puts $status "{clock} clock_pins [llength $pins] missing $missing"']
    lines.extend(["close $status",
                  "report_wns -digits 6", "report_tns -digits 6",
                  "report_checks -path_delay max -format full_clock_expanded -group_path_count 10 -digits 6",
                  "report_checks -path_delay min -format full_clock_expanded -group_path_count 10 -digits 6",
                  "report_checks -path_delay max -format json -group_path_count 10 > setup_paths.json",
                  "report_checks -path_delay min -format json -group_path_count 10 > hold_paths.json",
                  "report_checks -unconstrained -path_delay max -group_path_count 20 -digits 6 > unconstrained_paths.log",
                  "report_check_types -clock_gating_setup -clock_gating_hold -recovery -removal -min_pulse_width -min_period -digits 6",
                  "report_check_types -clock_gating_setup -clock_gating_hold -recovery -removal -min_pulse_width -min_period -violators",
                  '} reason]} {puts stderr "EC09_STA_ERROR: $reason"; exit 1}', 'puts "EC09_STA_DONE"', "exit 0", ""])
    (out / "sta.tcl").write_text("\n".join(lines))
    first = binding(out, ("netlist.v", "library.lib", "constraints.sdc", "sta.tcl"))
    command = runner.command(["sta", "-exit", "sta.tcl"], "sta.log", STA_TIMEOUT, measure_resources=True)
    result = {"status": command["status"], "process": command, "input_sha256": first,
              "measurement_stage": "diagnostic_post_synthesis_active_clock_no_parasitics", "accepted_ppa": False}
    if command["status"] != "PASS":
        return result
    log = (out / "sta.log").read_text()
    coverage = (out / "timing_coverage.txt").read_text()
    worst = re.findall(r"(?im)^wns(?:\s+max)?\s+([-+0-9.]+)", log)
    total = re.findall(r"(?im)^tns(?:\s+max)?\s+([-+0-9.]+)", log)
    warnings = [line for line in log.splitlines() if re.search(r"\b(warning|unconstrained|no clock|missing delay)\b", line, re.I)]
    result.update(coverage=coverage.splitlines(), warnings=warnings, wns_ns=float(worst[0]) if worst else None,
                  tns_ns=float(total[0]) if total else None, setup_paths="setup_paths.json", hold_paths="hold_paths.json",
                  auxiliary_violations="VIOLATED" in log, unchanged=unchanged(out, first))
    setup = [path for path in read(out / "setup_paths.json")["checks"]
             if path.get("path_group") != "asynchronous" and "slack" in path and path.get("source_path")]
    if setup:
        path = min(setup, key=lambda row: row["slack"])
        pins = path["source_path"]
        result["critical_setup"] = {key: path[key] for key in ("startpoint", "endpoint", "path_group")}
        result["critical_setup"].update(
            slack_ns=1e9 * path["slack"], arrival_ns=1e9 * path["data_arrival_time"],
            data_path_span_ns=1e9 * (pins[-1]["arrival"] - pins[0]["arrival"]),
            decoder_named_net_on_path=any("compressed_decoder" in row.get("net", "") for row in pins),
            observed_path_nodes=len(pins), source_data_time_ns=1e9 * pins[0]["arrival"])
    valid = ("CHECK_SETUP 1" in coverage and "CLOCKS 2" in coverage and not topology["ff_other_clocks"]
             and all(line.endswith("missing 0") for line in coverage.splitlines() if "clock_pins" in line)
             and result["unchanged"] and worst and total and setup and "EC09_STA_DONE" in log)
    result["status"] = "FAIL" if valid and (result["wns_ns"] < 0 or result["auxiliary_violations"]) else (
        "PASS" if valid else "UNKNOWN")
    return result


def postmap(runner, original, ports):
    out = runner.directory
    require_pass(ys(runner, "original_model", runner.read_source(original) + f"""hierarchy -check -top {TOP}
proc
flatten -noscopeinfo
opt_dff
opt_clean
bwmuxmap
check -assert
write_json original.json
rename {TOP} gold_dut
write_verilog -noattr original.v
"""))
    if ports != port_signature(read(out / "original.json")["modules"][TOP]):
        raise ValueError("Original and mapped top ports differ")
    profile = read(CONFIGS / "cv32e40p_core_event_validation.json")
    context = event_profile.context(profile, ports)
    context["environment"]["constant_inputs"] = {}
    context["timing"] = ROOT_TIMING
    miter = build_root_miter(ports, context, extra_body="""
always @* cover_park_low: cover(__root_ready && rst_ni && __root_parked>=4 && !clk_i);
always @* cover_park_high: cover(__root_ready && rst_ni && __root_parked>=4 && clk_i);
""")
    input_hashes = binding(out, ("netlist.v", "cell_models.v", "mapped_formal.v", "original.v"))
    proof = event_proof(runner, out / "original.v", out / "mapped_formal.v", miter, "mapped_proof", depth=PROOF_DEPTH)
    result = {"status": proof["status"], "proof": proof, "context": context, "input_sha256": input_hashes,
              "purpose": "Compare own source to actual mapped netlist with all physical outputs, no tied data ports"}
    from scripts.run_cv32e40p_core_event import replace_namespace
    def replay(trace, folder, require_mismatch):
        sv2v_lock = read(CONFIGS / "sv2v_source.lock.json")
        converter = PROJECT / sv2v_lock["binary_path"]
        if sha256(converter) != sv2v_lock["binary_sha256"]:
            raise ValueError("Original source converter checksum differs")
        replay_runner = EDARunner(replace_namespace(runner.config, timeout_seconds=90), out)
        conversion, converted = event_profile.convert_original(replay_runner, original, "original", converter)
        require_pass(conversion)
        alternate_sources = source_set({"root": str(out), "files": ["mapped_replay.v"]}, out)
        alternate = create_snapshot(alternate_sources, out, "replay_mapped")
        data = replay_root(replay_runner, {"reference": converted, "candidate": alternate}, ports, context,
                           trace, folder, concrete_candidate=True, require_mismatch=require_mismatch)
        return {"record": data, "conversion": conversion}
    if proof["status"] == "FAIL":
        trace = next(iter(proof.get("counterexamples", [])), None)
        result.update(status="UNKNOWN", reason="Native counterexample requires original RTL replay")
        if trace:
            try:
                attempt = replay(trace, "mapped_negative_replay", True)
                result["replay"] = attempt
                if attempt["record"]["status"] == "PASS":
                    result.update(status="FAIL", reason="Confirmed original RTL versus actual mapped mismatch")
            except (ValueError, OSError, KeyError) as error:
                result["replay"] = {"status": "UNKNOWN", "reason": str(error)}
    if proof["status"] == "PASS":
        cover = event_proof(runner, out / "original.v", out / "mapped_formal.v", miter, "mapped_cover",
                            mode="cover", depth=PROOF_DEPTH)
        traces = cover.get("cover_traces", [])
        result["cover"] = cover
        # If no reachability witness exists, keep the native proof as a sub-result.
        if cover["status"] != "PASS" or not traces:
            result.update(status="UNKNOWN", reason="Root pause reachability was not confirmed")
        else:
            try:
                attempt = replay(traces[0], "mapped_positive_replay", False)
                result["replay"] = attempt
                if attempt["record"]["status"] != "PASS":
                    result.update(status="UNKNOWN", reason="Original and mapped reachability replay incomplete")
            except (ValueError, OSError, KeyError) as error:
                result.update(status="UNKNOWN", reason="Original and mapped reachability could not be replayed",
                              replay={"status": "UNKNOWN", "reason": str(error)})
    if not unchanged(out, input_hashes):
        result.update(status="ERROR", reason="First postmap input changed")
    return result


def run(root, role, tag=None):
    verify_inputs(root)
    core = read(CONFIGS / "cv32e40p_pilot.json")
    profile = read(CONFIGS / "cv32e40p_core_integration.json")
    if core["parameters"] != profile["parameters"] or core.get("source_overrides"):
        raise ValueError("Core manifest must be the canonical FPU=0 source profile")
    if tag is not None and not re.fullmatch(r"[a-z0-9-]+", tag):
        raise ValueError("Invalid evidence directory tag")
    out = root / "technology" / (role if tag is None else f"{role}-{tag}")
    out.mkdir(parents=True)
    report = {"schema_version": 1, "role": role, "status": "RUNNING", "parameters": core["parameters"],
              "mapping": {"status": "NOT_RUN"}, "postmap": {"status": "NOT_RUN"}, "sta": {"status": "NOT_RUN"},
              "proof_limit_seconds": PROOF_TIMEOUT, "proof_depth": PROOF_DEPTH}
    cfg = SimpleNamespace(top=TOP, frontend="slang", parameters=core["parameters"],
                          timeout_seconds=PROOF_TIMEOUT, measurement=True)
    runner = EDARunner(cfg, out)
    try:
        # Match tools, Liberty and original source independently on each side.
        report["tools"] = runner.inspect_tools()
        require_pass(report["tools"])
        technology = read(LIB_PATH)
        lib = (LIB_PATH.parent / technology["liberty_path"]).resolve()
        icg_verilog, metadata = icg_model(lib, technology["liberty_sha256"], ICG)
        (out / "library.lib").write_bytes(lib.read_bytes())
        report["technology"] = technology
        report["icg_liberty_binding"] = metadata
        original, mapped_source = make_snapshots(root, role, out, core)
        report["source"] = {"original": original.as_dict(), "mapping": mapped_source.as_dict()}
        first = {"core_profile_sha256": sha256(CONFIGS / "cv32e40p_pilot.json"),
                 "liberty_sha256": sha256(out / "library.lib"), "workflow_sha256": sha256(Path(__file__))}
        report["first_config"] = first
        mapped, library = map_core(runner, mapped_source, report)
        topology = clock_topology(mapped)
        report["clock_topology"] = topology
        report["sta"] = sta(runner, mapped, topology)
        save_json(out / "results.json", report)
        report["models"] = models(runner, mapped, library, icg_verilog)
        report["postmap"] = postmap(runner, original, port_signature(mapped["modules"][TOP]))
        report["status"] = "PARTIAL"
        integrity = (original.unchanged(out) and mapped_source.unchanged(out)
                     and unchanged(out, report["mapping_binding"]))
        report["artifact_binding"] = {"status": "PASS" if integrity else "ERROR"}
        if not integrity:
            raise ValueError("First technology inputs changed")
        if report["postmap"]["status"] == "PASS" and report["sta"]["status"] == "PASS":
            report["status"] = "PASS"
            report["sta"]["accepted_ppa"] = True
    except (ValueError, OSError, KeyError, TypeError) as error:
        report.update(status="ERROR", reason=f"{type(error).__name__}: {error}")
    save_json(out / "results.json", report)
    save_json(root / "technology" / (role + "-latest.json"),
              {"result_path": str(out / "results.json"), "sha256": sha256(out / "results.json"),
               "status": report["status"]})
    print(role, report["status"], report["mapping"]["status"], report["postmap"]["status"],
          report["sta"]["status"], out, flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("role", choices=("reference", "candidate"))
    parser.add_argument("--tag")
    args = parser.parse_args()
    result = run(args.directory.resolve(), args.role, args.tag)
    raise SystemExit(0 if result["status"] == "PASS" else 2 if result["status"] == "PARTIAL" else 1)

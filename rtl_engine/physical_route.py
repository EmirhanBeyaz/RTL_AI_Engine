"""Bounded routing and extracted timing helpers for sealed OpenDB checkpoints."""
import os
from pathlib import Path
import re

from .execution import run_command, sha256
from .timing_paths import path_commands

SCHEMA = "rtl_post_route_ppa_v1"
CASE_FILES = ("input.odb", "library.lib", "constraints.sdc", "rcx_patterns.rules")
STA_FILES = ("routed.odb", "routed.def", "routed.v", "routed.spef", "library.lib", "constraints.sdc",
             "rcx_patterns.rules")


def seal(directory, names):
    return {name: sha256(directory / name) for name in names}


def verify_seal(directory, expected, required):
    if (not isinstance(expected, dict) or not set(required) <= expected.keys()
            or any(not isinstance(name, str) or Path(name).name != name for name in expected)):
        raise ValueError("Incomplete or invalid physical artifact seal")
    for name, digest in expected.items():
        path = directory / name
        if path.is_symlink() or not path.is_file() or sha256(path) != digest:
            raise ValueError(f"Physical artifact SHA mismatch: {name}")


def openroad_stage(install, directory, stage, tcl, timeout, threads):
    libraries = [install / "usr/lib/x86_64-linux-gnu", install / "opt/or-tools/lib"]
    libraries.extend(p.parent for p in install.rglob("libtclreadline-2.3.8.so"))
    env = {**os.environ, "LD_LIBRARY_PATH": ":".join(map(str, libraries))}
    (directory / f"{stage}.tcl").write_text(
        "if {[catch {\n" + tcl + "} message options]} {\n"
        "  puts stderr [dict get $options -errorinfo]\n  exit 1\n}\nexit 0\n"
    )
    return run_command([install / "usr/bin/openroad", "-no_init", "-threads", threads, "-exit",
                        stage + ".tcl"], directory, directory / f"{stage}.log", timeout=timeout,
                       env=env, measure_resources=True)


def route_commands(signal_layers, clock_layers, iterations, seed, *, global_only=False):
    if not all(re.fullmatch(r"[A-Za-z0-9_]+-[A-Za-z0-9_]+", val) for val in (signal_layers, clock_layers)):
        raise ValueError("Invalid route layer range")
    if type(iterations) is not int or not 0 <= iterations <= 64 or type(seed) is not int or not 0 <= seed <= 2**31-1:
        raise ValueError("Invalid detail routing limit or seed")
    global_tcl = f"""read_liberty library.lib
read_db input.odb
set block [ord::get_db_block]
foreach net [$block getNets] {{
    if {{[$net getSigType] ni {{POWER GROUND}} || [$net isSpecial]}} {{ continue }}
    if {{[llength [$net getITerms]] || [llength [$net getBTerms]] || [$net getWire] ne "NULL"
        || [llength [$net getSWires]]}} {{ error "Connected nonspecial supply net [$net getName]" }}
    puts "EC12_REMOVED_EMPTY_SUPPLY_ALIAS [$net getName] [$net getSigType]"
    odb::dbNet_destroy $net
}}
read_sdc constraints.sdc
set_propagated_clock [all_clocks]
set_routing_layers -signal {signal_layers} -clock {clock_layers}
set start [clock milliseconds]
global_route -guide_file global.guide -congestion_iterations 24 -congestion_report_file congestion.rpt -verbose
puts "EC12_GLOBAL_MS [expr {{[clock milliseconds]-$start}}]"
report_wire_length -global_route -summary
"""
    if global_only:
        return global_tcl
    return global_tcl + f"""set start [clock milliseconds]
detailed_route -or_seed {seed} -droute_end_iter {iterations} -output_drc detailed-drc.rpt -verbose 1
puts "EC12_DETAIL_MS [expr {{[clock milliseconds]-$start}}]"
puts "EC12_ROUTED [design_is_routed -verbose]"
report_wire_length -detailed_route -summary
if {{[catch {{check_antennas -report_file antenna.rpt}} antenna_error]}} {{
    puts "EC12_ANTENNA_UNAVAILABLE $antenna_error"
}}
report_design_area
set block [ord::get_db_block]
set wire_count 0
set skips 0
set missing [open unrouted.txt w]
foreach net [$block getNets] {{
    if {{[$net getSigType] in {{POWER GROUND}}}} {{ continue }}
    if {{[llength [$net getITerms]] + [llength [$net getBTerms]] < 2}} {{ incr skips; continue }}
    if {{[$net getWire] == "NULL"}} {{
        puts $missing [$net getName]
    }} else {{ incr wire_count }}
}}
close $missing
puts "EC12_REQUIRED_ROUTED $wire_count"
puts "EC12_SUBTWO_TERMINALS $skips"
write_verilog routed.v
write_def routed.def
write_db routed.odb
puts "EC12_ROUTE_COMPLETE"
"""


EXTRACTION = """read_db routed.odb
set start [clock milliseconds]
define_process_corner -ext_model_index 0 typical
extract_parasitics -ext_model_file rcx_patterns.rules
write_spef routed.spef
set nets [open routed-nets.txt w]
foreach net [[ord::get_db_block] getNets] {
    if {[$net getSigType] in {POWER GROUND}} { continue }
    if {[llength [$net getITerms]] + [llength [$net getBTerms]] >= 2 && [$net getWire] ne "NULL"} {
        puts $nets [$net getName]
    }
}
close $nets
write_verilog odb-reimport.v
puts "EC12_RCX_MS [expr {[clock milliseconds]-$start}]"
puts "EC12_RCX_COMPLETE"
"""


def timing_commands(clock_ports, path_count, *, activity=0.10, duty=0.50):
    if not 0 <= activity <= 1 or not 0 <= duty <= 1:
        raise ValueError("Invalid vectorless activity")
    return """read_liberty library.lib
read_db routed.odb
read_sdc constraints.sdc
set_propagated_clock [all_clocks]
read_spef routed.spef
report_parasitic_annotation
report_parasitic_annotation -report_unannotated > parasitic-annotation.rpt
puts "EC12_SETUP_COVERAGE [check_setup -verbose]"
report_checks -unconstrained -path_delay min_max -group_path_count 8 -format json > unconstrained.json
report_clock_properties [all_clocks]
report_clock_latency -include_internal_latency -digits 6
report_clock_skew -hold -include_internal_latency -digits 6
report_clock_skew -setup -include_internal_latency -digits 6
report_check_types -recovery -removal -clock_gating_setup -clock_gating_hold -max_slew -max_capacitance -max_fanout -min_pulse_width -min_period -digits 6 > check-types.rpt
report_check_types -recovery -removal -clock_gating_setup -clock_gating_hold -max_slew -max_capacitance -max_fanout -min_pulse_width -min_period -violators -digits 6 > violations.rpt
foreach check {recovery removal clock_gating_setup clock_gating_hold max_slew max_capacitance max_fanout min_pulse_width min_period} {
    report_check_types -$check -violators -digits 6 > violations-$check.rpt
}
report_floating_nets -verbose > floating.rpt
""" + path_commands(path_count, clock_ports) + f"""report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
report_wns -max -digits 6
report_tns -max -digits 6
report_wns -min -digits 6
report_tns -min -digits 6
set_power_activity -input -activity {activity} -duty {duty}
report_activity_annotation
report_units
report_power -digits 9 > power.rpt
report_power -format json -digits 9 > power.json
puts "EC12_STA_COMPLETE"
"""


def spef_inventory(path, expected_top):
    """Read the extracted net inventory without requiring the full SPEF in RAM."""
    aliases, nets, headers = {}, set(), {}
    in_names = False
    with path.open() as stream:
        for line in stream:
            fields = line.split()
            if not fields:
                continue
            head = fields[0]
            if head in {"*DESIGN", "*T_UNIT", "*C_UNIT", "*R_UNIT"}:
                headers[head] = " ".join(fields[1:]).strip('"')
            elif head == "*NAME_MAP":
                in_names = True
            elif head in {"*PORTS", "*D_NET"}:
                in_names = False
                if head == "*D_NET":
                    name = aliases.get(fields[1], fields[1]).replace("\\", "")
                    if name in nets:
                        raise ValueError(f"Duplicate SPEF D_NET: {name}")
                    nets.add(name)
            elif in_names and re.fullmatch(r"\*\d+", head):
                aliases[head] = " ".join(fields[1:])
    if headers.get("*DESIGN") != expected_top or not nets or not {"*T_UNIT", "*C_UNIT", "*R_UNIT"} <= headers.keys():
        raise ValueError("SPEF design, units or extracted net inventory invalid")
    return nets, headers


def check_annotation(spef, required_nets, top):
    nets, units = spef_inventory(spef, top)
    expected = {name.replace("\\", "") for name in required_nets}
    if not expected or len(expected) != len(required_nets):
        raise ValueError("Empty or ambiguous routed net inventory")
    missing = expected - nets
    return {"status": "PASS" if not missing else "FAIL", "required_routed_nets": len(expected),
            "annotated_routed_nets": len(expected & nets), "extracted_nets": len(nets),
            "missing": sorted(missing), "units": units}


def assess_timing(log, violations, annotation, gating_endpoints=()):
    metrics = {}
    for metric, side, value in re.findall(
        r"(?m)^(worst slack|wns|tns) (max|min) (-?\d+\.\d+)\s*$", log
    ):
        metrics[f"{metric.replace(' ', '_')}_{side}"] = float(value)
    if len(metrics) != 6 or "EC12_STA_COMPLETE" not in log:
        return {"status": "ERROR", "metrics": metrics}
    partial = re.findall(r"Found (\d+) partially unannotated drivers", log)
    driver_count = re.findall(r"Found (\d+) unannotated drivers", log)
    partial_count = int(partial[-1]) if partial else None
    coverage = "EC12_SETUP_COVERAGE 1" in log and annotation["status"] == "PASS" and partial_count == 0
    observed = sorted(set(re.findall(r"(?im)^\s*((?:min|max)_\w+|recovery|removal|clock_gating_\w+)"
                                     r"(?:\s|$)", violations)))
    violation = bool(re.search(r"(?i)\(VIOLATED\)|\bVIOLATED\b", violations))
    clean_path = metrics["worst_slack_max"] >= 0 and metrics["worst_slack_min"] >= 0
    classification = "FAIL" if violation or not clean_path else "PASS" if coverage else "PARTIAL"
    return {"status": classification, "metrics": metrics, "auxiliary_violation": violation,
            "auxiliary_report_types": observed, "complete_routed_coverage": coverage,
            "native_unannotated_drivers": int(driver_count[-1]) if driver_count else None,
            "native_partially_unannotated_drivers": partial_count,
            "icg_endpoint_reports": list(gating_endpoints)}


def validate_physical_report(report):
    if (not isinstance(report, dict) or report.get("schema") != SCHEMA or report.get("schema_version") != 1
            or not isinstance(report.get("designs"), dict) or not isinstance(report.get("comparisons"), dict)):
        raise ValueError("Invalid post-route report schema")
    for design in report["designs"].values():
        if not isinstance(design, dict) or not all(isinstance(design.get(stage), dict)
                                                  for stage in ("mapped", "placement_cts", "post_route")):
            raise ValueError("Physical report requires separate measurement stages")
    return report

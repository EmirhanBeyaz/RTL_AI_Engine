"""Reanalyze the exact EC-09 netlists with path-class and clock-load diagnostics."""
import argparse
import json
from collections import Counter
from pathlib import Path
from shutil import copyfile
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core_technology import binding, unchanged
from scripts.run_ec09_core import read

PATH_CLASSES = {
    "input_output": ("$primary", "[all_outputs]"),
    "input_register": ("$primary", "[all_registers -data_pins]"),
    "register_register": ("[all_registers -clock_pins]", "[all_registers -data_pins]"),
    "register_output": ("[all_registers -clock_pins]", "[all_outputs]"),
}


def timing(source, out):
    out.mkdir(parents=True)
    original = read(source / "results.json")
    files = ("library.lib", "netlist.v", "constraints.sdc")
    for name in files:
        if sha256(source / name) != original["sta"]["input_sha256"][name]:
            raise ValueError(f"Historical STA binding differs for {name}")
        copyfile(source / name, out / name)
    first = binding(out, files)
    tcl = '''read_liberty library.lib
read_verilog netlist.v
link_design cv32e40p_top
read_sdc constraints.sdc
set primary {}
foreach pin [all_inputs] {
    if {[get_full_name $pin] ni {clk_i rst_ni}} {lappend primary $pin}
}
puts "R1_CHECK_SETUP [check_setup -verbose]"
'''
    options = "-group_path_count 5 -endpoint_path_count 1 -digits 6"
    for group, (start, end) in PATH_CLASSES.items():
        for direction in ("min", "max"):
            cmd = f"report_checks -from {start} -to {end} -path_delay {direction} {options}"
            tcl += f"{cmd} -format json > {group}_{direction}.json\n"
            tcl += f"{cmd} -format full_clock_expanded > {group}_{direction}.log\n"
    tcl += """report_check_types -clock_gating_setup -clock_gating_hold -recovery -removal -min_pulse_width -min_period -digits 6 > auxiliary.log
report_wns -min -digits 6
report_tns -min -digits 6
unset_propagated_clock [all_clocks]
report_wns -min -digits 6
report_tns -min -digits 6
report_checks -path_delay min -format full_clock_expanded -group_path_count 5 -digits 6 > ideal_sensitivity.log
puts R1_TIMING_DONE
"""
    (out / "timing.tcl").write_text('if {[catch {\n' + tcl + '} reason]} {puts stderr $reason; exit 1}\nexit 0\n')
    first["timing.tcl"] = sha256(out / "timing.tcl")
    runner = EDARunner(SimpleNamespace(timeout_seconds=60), out)
    run = runner.command(["sta", "-exit", "timing.tcl"], "sta.log", measure_resources=True)
    if run["status"] != "PASS" or "R1_TIMING_DONE" not in (out / "sta.log").read_text():
        raise ValueError(f"STA diagnostic did not complete. See {out / 'sta.log'}")
    result = {"run": run, "source": str(source), "input_sha256": first,
              "binding": "PASS" if unchanged(out, first) else "ERROR", "paths": {},
              "sdc_exceptions": [line for line in (out / "constraints.sdc").read_text().splitlines()
                                 if line.startswith(("set_false_path", "set_multicycle_path", "set_disable_timing",
                                                     "set_max_delay", "set_min_delay", "set_clock_groups"))],
              "clock_binding": original["sta"]["coverage"],
              "prelayout_timing_acceptance": original["sta"]["status"]}
    for name in PATH_CLASSES:
        for direction in ("min", "max"):
            case = f"{name}_{direction}"
            paths = read(out / f"{case}.json")["checks"]
            valid = [path for path in paths if "slack" in path]
            summary = {"observed_count": len(valid), "clock_pairs": dict(Counter(
                f"{row.get('source_clock')}/{row.get('target_clock')}" for row in valid))}
            if valid:
                top = min(valid, key=lambda path: path["slack"])
                summary["worst"] = {k: v for k, v in top.items() if not k.endswith("_path")}
                for k in ("source_clock_path", "target_clock_path"):
                    summary[k] = top.get(k, [])
            result["paths"][case] = summary
    result["timing_stage"] = ("Identical EC-09 active-clock pre-layout netlist and SDC. "
                              "Ideal-clock sensitivity is a separate diagnostic and cannot close timing.")
    save_json(out / "results.json", result)
    print(json.dumps({"binding": result["binding"], "original_timing": result["prelayout_timing_acceptance"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    timing(args.source.resolve(), args.out.resolve())

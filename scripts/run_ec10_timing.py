"""Extract timing path classes from sealed mapped or placement/CTS inputs."""
import argparse
import os
from pathlib import Path

from rtl_engine.execution import run_command, save_json, sha256
from rtl_engine.timing_paths import PATH_CLASSES, path_commands
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import unchanged


def reports(source, out, *, mode, top, clock_ports, count, openroad=None, worst_slack=False):
    out.mkdir(parents=True)
    record = read(source / "results.json")
    if mode == "mapped":
        first = record["sta"]["input_sha256"]
        if not unchanged(source, first):
            raise ValueError("Frozen mapped STA input differs")
        tcl = f"""read_liberty {{{source / 'library.lib'}}}
read_verilog {{{source / 'netlist.v'}}}
link_design {top}
read_sdc {{{source / 'constraints.sdc'}}}
"""
        invocation = ["sta", "-exit"]
        env = None
    else:
        first = record["input_sha256"] | record["output_sha256"]
        if not unchanged(source, first):
            raise ValueError("Placement/CTS input or output differs")
        tcl = f"""read_liberty {{{source / 'library.lib'}}}
read_db {{{source / 'repaired.odb'}}}
read_sdc {{{source / 'constraints.sdc'}}}
source {{{source / 'setRC.tcl'}}}
estimate_parasitics -placement
set_propagated_clock [all_clocks]
"""
        install = openroad / "install"
        bin_path = install / "usr/bin/openroad"
        if sha256(bin_path) != record["tool_sha256"]:
            raise ValueError("OpenROAD executable changed from placement/CTS receipt")
        paths = [install / rel for rel in ("opt/or-tools/lib", "usr/lib/x86_64-linux-gnu")]
        paths.extend(path.parent for path in install.rglob("libtclreadline-2.3.8.so"))
        env = {**os.environ, "LD_LIBRARY_PATH": ":".join(str(path) for path in paths)}
        invocation = [str(bin_path), "-no_init", "-threads", "2", "-exit"]
    tcl += path_commands(count, clock_ports)
    tcl += """puts "EC10_TIMING_DONE [check_setup -verbose]"
report_wns -max -digits 6
report_tns -max -digits 6
report_wns -min -digits 6
report_tns -min -digits 6
"""
    if worst_slack:
        tcl += "report_worst_slack -max -digits 6\nreport_worst_slack -min -digits 6\n"
    script = out / "timing.tcl"
    script.write_text("if {[catch {\n" + tcl + "} why]} {puts stderr $why; exit 1}\nexit 0\n")
    run = run_command([*invocation, "timing.tcl"], out, out / "sta.log", timeout=60, env=env, measure_resources=True)
    outputs = [f"{name}_{side}.json" for name in PATH_CLASSES for side in ("max", "min")]
    passed = run["status"] == "PASS" and "EC10_TIMING_DONE 1" in (out / "sta.log").read_text() and all(
        (out / key).is_file() for key in outputs) and unchanged(source, first)
    report = {"status": "PASS" if passed else "ERROR", "stage": mode, "reference": str(source),
              "script_sha256": sha256(script), "input_sha256": first, "max_per_group": count, "process": run,
              "output_sha256": {key: sha256(out / key) for key in outputs if (out / key).is_file()}}
    save_json(out / "receipt.json", report)
    print(mode, report["status"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--mode", choices=("mapped", "placement_cts"), required=True)
    parser.add_argument("--top", required=True)
    parser.add_argument("--exclude-port", action="append", default=[])
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--openroad", type=Path, default=Path(".cache/ec09-r1-openroad"))
    args = parser.parse_args()
    reports(args.source.resolve(), args.out.resolve(), mode=args.mode, top=args.top,
            clock_ports=set(args.exclude_port), count=args.count, openroad=args.openroad.resolve())

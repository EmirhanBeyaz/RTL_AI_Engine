"""Place the frozen EC-09 netlists, build clock trees and repair hold in OpenROAD."""
import argparse
import os
from pathlib import Path
from shutil import copyfile
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import run_command, save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import binding, require_pass, unchanged, ys

RUN = """read_lef technology.lef
read_lef cells.lef
read_liberty library.lib
read_verilog tied_input.v
link_design cv32e40p_top
initialize_floorplan -die_area {0 0 400 400} -core_area {10 10 390 390} -site FreePDK45_38x28_10R_NP_162NW_34O
make_tracks
place_pins -hor_layers metal3 -ver_layers metal2
read_sdc constraints.sdc
source setRC.tcl
repair_tie_fanout -separation 0 LOGIC0_X1/Z
repair_tie_fanout -separation 0 LOGIC1_X1/Z
global_placement -density 0.46
detailed_placement
estimate_parasitics -placement
write_db placement.odb
clock_tree_synthesis -root_buf CLKBUF_X3 -buf_list {CLKBUF_X1 CLKBUF_X2 CLKBUF_X3} -sink_clustering_enable
detailed_placement
estimate_parasitics -placement
set_propagated_clock [all_clocks]
write_verilog cts.v
write_db cts.odb
report_clock_skew -hold -include_internal_latency -digits 6
report_wns -max -digits 6
report_tns -max -digits 6
report_wns -min -digits 6
report_tns -min -digits 6
report_checks -path_delay min -group_path_count 8 -format full_clock_expanded -digits 6 > cts_hold.log
repair_timing -hold -max_buffer_percent 25
detailed_placement
estimate_parasitics -placement
check_placement -verbose
write_verilog repaired.v
write_db repaired.odb
write_def repaired.def
report_design_area
report_clock_properties [all_clocks]
report_clock_skew -hold -include_internal_latency -digits 6
report_wns -max -digits 6
report_tns -max -digits 6
report_wns -min -digits 6
report_tns -min -digits 6
report_checks -path_delay min -group_path_count 8 -format full_clock_expanded -digits 6 > repaired_hold.log
report_checks -path_delay max -group_path_count 8 -format full_clock_expanded -digits 6 > repaired_setup.log
report_check_types -clock_gating_setup -clock_gating_hold -recovery -removal -min_pulse_width -min_period -digits 6 > checks.log
report_check_types -clock_gating_setup -clock_gating_hold -recovery -removal -min_pulse_width -min_period -violators -digits 6 > auxiliary_violators.log
set file [open clock_coverage.txt w]
set domains [dict create]
foreach pin [all_registers -clock_pins] {
    set clocks [get_property $pin clocks]
    set clock_name UNCONSTRAINED_OR_MULTIPLE
    if {[llength $clocks] == 1} {set clock_name [get_property [lindex $clocks 0] name]}
    dict incr domains $clock_name
}
puts $file $domains
close $file
puts "EC09_R1_PHYSICAL_DONE [check_setup -verbose]"
"""


def run(source, out, tool, repair_setup=False, repair_reset=False, *, top="cv32e40p_top", die_size=400):
    if not top.isidentifier() or type(die_size) is not int or not 100 <= die_size <= 2000:
        raise ValueError("Invalid physical-design top or floorplan size")
    out.mkdir(parents=True)
    record = read(source / "results.json")
    for name in ("netlist.v", "constraints.sdc", "library.lib"):
        if sha256(source / name) != record["sta"]["input_sha256"][name]:
            raise ValueError(f"Historical timing input differs at {name}")
        copyfile(source / name, out / name)
    replacements = {"cells.lef": PROJECT / ".tools/nangate45/NangateOpenCellLibrary.macro.mod.lef",
                    "technology.lef": tool / "technology.lef", "setRC.tcl": tool / "setRC.tcl"}
    downloaded = read(tool / "inputs.json")
    for target, path in replacements.items():
        if target in downloaded and sha256(path) != downloaded[target]["sha256"]:
            raise ValueError(f"Toolchain digest differs at {target}")
        copyfile(path, out / target)
    runner = EDARunner(SimpleNamespace(timeout_seconds=45), out)
    tie = ys(runner, "bind_ties", "read_liberty -lib library.lib\nread_verilog netlist.v\n"
             f"hierarchy -check -top {top}\n"
             "hilomap -singleton -hicell LOGIC1_X1 Z -locell LOGIC0_X1 Z\n"
             "check -assert\nwrite_verilog -noattr tied_input.v\n")
    require_pass(tie)
    recipe = RUN.replace("link_design cv32e40p_top", f"link_design {top}").replace(
        "{0 0 400 400} -core_area {10 10 390 390}",
        f"{{0 0 {die_size} {die_size}}} -core_area {{10 10 {die_size-10} {die_size-10}}}")
    if repair_reset:
        reset = ("insert_buffer -buffer_cell BUF_X8 -net rst_ni "
                 "-buffer_name ec09_reset_root -net_name ec09_reset_tree\n"
                 "detailed_placement\nestimate_parasitics -placement\n"
                 "repair_design -max_wire_length 120\n"
                 "detailed_placement\nestimate_parasitics -placement\n")
        recipe = recipe.replace("write_db placement.odb", reset + "write_db placement.odb")
    if repair_setup:
        setup = ("repair_timing -setup -setup_margin 0.02 -repair_tns 100 -max_passes 3 "
                 "-max_iterations 12 -skip_pin_swap -skip_gate_cloning -skip_buffer_removal -skip_last_gasp\n"
                 "detailed_placement\nestimate_parasitics -placement\n")
        recipe = recipe.replace("repair_timing -hold", setup + "repair_timing -hold")
    (out / "physical.tcl").write_text("if {[catch {\n" + recipe + "} why]} {puts stderr $why; exit 1}\nexit 0\n")
    first = binding(out, ("physical.tcl", "netlist.v", "bind_ties.ys", "tied_input.v", "constraints.sdc", "library.lib", *replacements))
    install = tool / "install"
    tool_bin = install / "usr/bin/openroad"
    paths = [install / rel for rel in ("opt/or-tools/lib", "usr/lib/x86_64-linux-gnu", "usr/lib/tcltk/x86_64-linux-gnu/tclreadline2.3.8")]
    paths.extend(path.parent for path in install.rglob("libtclreadline-2.3.8.so"))
    env = {**os.environ, "LD_LIBRARY_PATH": ":".join(str(path) for path in paths)}
    process = run_command([str(tool_bin), "-no_init", "-threads", "4", "-exit", "physical.tcl"], out,
                          out / "openroad.log", timeout=300, env=env, measure_resources=True)
    log = (out / "openroad.log").read_text()
    status = "OBSERVED" if "EC09_R1_PHYSICAL_DONE 1" in log and process["status"] == "PASS" else (
        "TIMEOUT" if process["status"] == "TIMEOUT" else "ERROR")
    save_json(out / "results.json", {"status": status, "stage": "Placed and CTS with placement RC, no detailed routing",
              "source": str(source), "scope": "Engineering floorplan, one Nangate45 typical scenario",
              "process": process, "tool_sha256": sha256(tool_bin), "input_sha256": first,
              "binding": "PASS" if unchanged(out, first) else "ERROR", "formal_netlist_binding": "NOT_RUN",
              "timing_acceptance": "NOT_RUN",
              "output_sha256": binding(out, [name for name in (
                  "placement.odb", "cts.odb", "cts.v", "repaired.odb", "repaired.def", "repaired.v",
                  "openroad.log", "cts_hold.log", "repaired_hold.log", "repaired_setup.log", "checks.log",
                  "auxiliary_violators.log", "clock_coverage.txt") if (out / name).is_file()])})
    print(status, process["returncode"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--tool", type=Path, default=PROJECT / ".cache/ec09-r1-openroad")
    parser.add_argument("--repair-setup", action="store_true")
    parser.add_argument("--repair-reset", action="store_true")
    args = parser.parse_args()
    run(args.source.resolve(), args.out.resolve(), args.tool.resolve(), args.repair_setup, args.repair_reset)

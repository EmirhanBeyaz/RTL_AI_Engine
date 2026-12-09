"""Measure and formally recheck a genuinely combinational exact module snapshot."""
import argparse
from pathlib import Path
from shutil import copyfile
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from rtl_engine.technology_config import read_liberty
from rtl_engine.technology_measurement import mapped_area
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import binding, require_pass, unchanged, ys


def run(pilot, trial_id, out):
    out.mkdir(parents=True)
    design = pilot / trial_id
    outcome = read(design / "trial.json")
    edit, = outcome["edits"]
    names = [name for name, result in outcome["composition"]["changed_modules"].items()
             if name.split("$")[0] == edit["module"] and result["status"] == "PASS"]
    module, = names
    report = {}
    for label, source in (("reference", pilot / "reference"), ("candidate", design)):
        folder = out / label
        folder.mkdir()
        runner = EDARunner(SimpleNamespace(timeout_seconds=40), folder)
        native = read(source / "hierarchy.json")["modules"][module]
        if any("ff" in cell["type"].lower() or "latch" in cell["type"].lower()
               or not cell["type"].startswith("$") for cell in native["cells"].values()):
            raise ValueError("This measurement only accepts a genuinely combinational, isolated specialization")
        save_json(folder / "module.json", {"modules": {"leaf": native}})
        copyfile(source / "library.lib", folder / "library.lib")
        copyfile(source / "abc.constr", folder / "abc.constr")
        command = ys(runner, "leaf_map", """read_json module.json
read_liberty -lib -overwrite library.lib
synth -top leaf -noabc
abc -liberty library.lib -constr abc.constr -D 1000
clean
tee -o stat.json stat -json -liberty library.lib
write_json netlist.json
write_verilog -noattr netlist.v
""")
        require_pass(command)
        first = binding(folder, ("module.json", "library.lib", "abc.constr", "stat.json", "netlist.json", "netlist.v", "leaf_map.ys"))
        library = read_liberty(folder / "library.lib", first["library.lib"])
        area = mapped_area(read(folder / "netlist.json"), read(folder / "stat.json"), "leaf", library)
        proof = ys(runner, "leaf_proof", """read_json module.json
rename leaf gold
read_liberty -ignore_miss_func library.lib
read_verilog netlist.v
rename leaf gate
miter -equiv -flatten gold gate diff
hierarchy -check -top diff
bmuxmap
flatten -wb
opt_clean
check -assert
sat -verify -enable_undef -set-def-inputs -prove trigger 0 -dump_vcd leaf_counterexample.vcd
""")
        passed = proof["status"] == "PASS" and "no model found: SUCCESS" in (folder / "leaf_proof.log").read_text()
        (folder / "sta.tcl").write_text("""if {[catch {
read_liberty library.lib
read_verilog netlist.v
link_design leaf
create_clock -name virtual -period 10
set_input_delay -clock virtual -max 2.5 [all_inputs]
set_input_delay -clock virtual -min 2.5 [all_inputs]
set_input_transition 0.05 [all_inputs]
set_output_delay -clock virtual -max 1.0 [all_outputs]
set_output_delay -clock virtual -min 0.0 [all_outputs]
set_load 5.0 [all_outputs]
report_checks -path_delay max -format json -group_path_count 1 > paths.json
puts "EC10_LEAF_STA_DONE [check_setup -verbose]"
} reason]} {puts stderr $reason; exit 1}
exit 0
""")
        sta = runner.command(["sta", "-exit", "sta.tcl"], "sta.log", measure_resources=True)
        require_pass(sta)
        path = min(read(folder / "paths.json")["checks"], key=lambda row: row["slack"])
        report[label] = {"mapped_proof": "PASS" if passed else "UNKNOWN",
                         "status": "PASS" if passed and unchanged(folder, first) else "DIAGNOSTIC",
                         "area": area, "data_arrival_ns": path["data_arrival_time"] * 1e9,
                         "setup_slack_ns": path["slack"] * 1e9, "STA": sta, "proof": proof,
                         "input_sha256": first, "native_source_sha256": sha256(source / "hierarchy.json")}
    save_json(out / "results.json", {"kind": "native_combinational_postmap_proof", "module": module,
                                    "scope": "Bound specialized native RTL, all output bits, virtual 10 ns local I/O",
                                    "experiment_trial": trial_id, "runs": report})
    print({k: (v["mapped_proof"], v["data_arrival_ns"]) for k, v in report.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilot", type=Path)
    parser.add_argument("trial")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.pilot.resolve(), args.trial, args.out.resolve())

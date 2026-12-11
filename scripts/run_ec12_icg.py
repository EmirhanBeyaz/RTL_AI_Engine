"""Independent native ICG graph and violating-enable fixture for the sealed Liberty."""
import argparse
from pathlib import Path
import re
import shutil

from rtl_engine.execution import save_json, sha256
from rtl_engine.liberty_icg import icg_model
from rtl_engine.physical_route import openroad_stage
from rtl_engine.technology_config import groups
from scripts.run_ec12 import TOOL, SINGLE


def qualify(out):
    out.mkdir(parents=True)
    source = SINGLE / "reference-reset"
    for name in ("library.lib", "technology.lef", "cells.lef"):
        shutil.copyfile(source / name, out / name)
    liberty = out / "library.lib"
    digest = sha256(liberty)
    binary, functional = icg_model(liberty, digest, "CLKGATETST_X1")
    (out / "icg-liberty-model.v").write_text(binary)
    body = dict(groups(liberty.read_text(), "cell"))[functional["cell"]]
    pins = dict(groups(body, "pin"))
    arc_types = {pin: re.findall(r"timing_type\s*:\s*(\w+)", pins[pin]) for pin in functional["roles"].values()}
    (out / "fixture.v").write_text("""module fixture(input clk, en, se, output gclk);
CLKGATETST_X1 gate (.CK(clk), .E(en), .SE(se), .GCK(gclk));
endmodule
""")
    run = openroad_stage(TOOL, out, "icg", """read_lef technology.lef
read_lef cells.lef
read_liberty library.lib
read_verilog fixture.v
link_design fixture
create_clock -name root -period 10.0 [get_ports clk]
create_generated_clock -name gated -source [get_ports clk] -divide_by 1 [get_pins gate/GCK]
set_input_delay -clock root -min 0.2 [get_ports {en se}]
set_input_delay -clock root -max 0.2 [get_ports {en se}]
set_output_delay -clock gated -max 0.2 [get_ports gclk]
set_output_delay -clock gated -min 0.0 [get_ports gclk]
set_propagated_clock [all_clocks]
puts EC12_GATE_EDGES
report_edges -from [get_pins gate/CK]
puts EC12_GATE_BASE
report_checks -to [get_pins gate/E] -path_delay min_max -digits 6
report_checks -to [get_pins gate/SE] -path_delay min_max -digits 6
report_check_types -clock_gating_setup -clock_gating_hold -min_pulse_width -digits 6
puts EC12_GATE_NEGATIVE
set_input_delay -clock root -max 12.0 [get_ports en]
report_checks -to [get_pins gate/E] -path_delay max -digits 6
report_check_types -clock_gating_setup -clock_gating_hold -violators -digits 6
puts EC12_GATE_DONE
""", 45, 1)
    log = (out / "icg.log").read_text()
    negative = log.split("EC12_GATE_NEGATIVE")[-1]
    base = log.split("EC12_GATE_BASE")[-1].split("EC12_GATE_NEGATIVE")[0]
    edges = log.split("EC12_GATE_EDGES")[-1].split("EC12_GATE_BASE")[0]
    passed = (run["status"] == "PASS" and "EC12_GATE_DONE" in log and "VIOLATED" in negative
              and all(pin in base for pin in ("gate/E", "gate/SE")) and all(arc in edges for arc in ("CK -> GCK combinational", "CK -> CK width",
                                               "CK -> E setup", "CK -> E hold",
                                               "CK -> SE setup", "CK -> SE hold")))
    outcome = {"status": "PASS" if passed else "PARTIAL", "function": functional, "declared_arc_types": arc_types,
               "visible_endpoints": [pin for pin in ("gate/E", "gate/SE") if pin in base],
               "negative_fixture": "FAIL" if "VIOLATED" in negative else "UNKNOWN",
               "command": run, "log_sha256": sha256(out / "icg.log")}
    save_json(out / "results.json", outcome)
    return outcome


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(qualify(parser.parse_args().output.resolve())["status"])

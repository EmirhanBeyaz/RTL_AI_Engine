"""Check the actual pre-map generic gate and the bound Liberty ICG under a pausable root."""
import argparse
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.event_validation import event_proof
from rtl_engine.execution import save_json, sha256
from rtl_engine.liberty_icg import icg_model
from rtl_engine.root_clock_events import build_root_miter
from scripts.run_ec09_core import read

GATE = "platforms/cv32e40p/cv32e40p_clock_gate.sv"
UPSTREAM = "third_party/cv32e40p/bhv/cv32e40p_sim_clock_gate.sv"


def check(source, out):
    out.mkdir(parents=True)
    old = read(source / "results.json")
    generic = source / "inputs/original" / GATE
    mapped = source / "inputs/technology" / GATE
    library = source / "library.lib"
    upstream = PROJECT / UPSTREAM
    if (sha256(generic) != old["source"]["original"]["file_sha256"][GATE]
            or sha256(mapped) != old["source"]["mapping"]["file_sha256"][GATE]):
        raise ValueError("Exact source and mapped clock gate adapter must match EC-09")
    model, table = icg_model(library, old["technology"]["liberty_sha256"], "CLKGATETST_X1")
    if model.strip() not in (source / "cell_models.v").read_text():
        raise ValueError("Cell model differs from the actual mapped proof input")
    ports = {name: {"direction": "input", "width": 1} for name in ("clk_i", "rst_ni", "en_i", "scan_cg_en_i")}
    ports["clk_o"] = {"direction": "output", "width": 1}
    context = deepcopy(old["postmap"]["context"])
    context["comparison"]["outputs"] = ["clk_o"]
    miter = build_root_miter(ports, context, extra_body="""
always @* park_low: cover(__root_ready && rst_ni && __root_parked>=4 && !clk_i);
always @* park_high: cover(__root_ready && rst_ni && __root_parked>=4 && clk_i);
always @* scan_opens: cover(__root_ready && rst_ni && clk_i && !en_i && scan_cg_en_i && __seq_gold_clk_o);
""")
    wrapper = """
module DUT(input wire clk_i,rst_ni,en_i,scan_cg_en_i, output wire clk_o);
  cv32e40p_clock_gate delegate(clk_i,en_i,scan_cg_en_i,clk_o);
endmodule
"""
    inputs = {p: sha256(p) for p in (generic, mapped, library, upstream, source / "cell_models.v")}
    runner = EDARunner(SimpleNamespace(timeout_seconds=35), out)
    result = {}
    for name, left, right in (("upstream_to_generic", upstream.read_text(), generic.read_text()),
                              ("generic_to_liberty", generic.read_text(), mapped.read_text() + "\n" + model)):
        gold, gate = out / f"{name}_gold.v", out / f"{name}_gate.v"
        gold.write_text((left + "\n" + wrapper.replace("DUT", "gold_dut"))
                        .replace("cv32e40p_clock_gate", "r1_gold_clock_gate"))
        gate.write_text((right + "\n" + wrapper.replace("DUT", "gate_dut"))
                        .replace("cv32e40p_clock_gate", "r1_gate_clock_gate"))
        proof = event_proof(runner, gold, gate, miter, name, depth=16)
        cover = event_proof(runner, gold, gate, miter, name + "_cover", mode="cover", depth=18)
        result[name] = {"status": "PASS" if proof["status"] == cover["status"] == "PASS" else "PARTIAL",
                        "proof": proof, "cover": cover}
    status = "PASS" if all(row["status"] == "PASS" for row in result.values()) else "PARTIAL"
    save_json(out / "results.json", {"status": status, "input_sha256": {str(p): digest for p, digest in inputs.items()},
              "binding": "PASS" if all(sha256(p) == h for p, h in inputs.items()) else "ERROR",
              "scope": "Independent latch states under shared pausable-root phase protocol, binary timing-free ICG behavior",
              "context": context, "liberty": table, "results": result})
    print(status, {k: v["status"] for k, v in result.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    check(args.source.resolve(), args.out.resolve())

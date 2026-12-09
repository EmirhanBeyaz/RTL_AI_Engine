"""Check native static ROM transitions and the unused sleep state."""
import argparse
from pathlib import Path
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import unchanged
from scripts.run_ec09_r2_transition import local_transition, state_equations


def expand_rom(design):
    changed = {}
    modules = {}
    for name, module in design.items():
        cells = {}
        for cell_name, cell in module["cells"].items():
            if cell["type"] == "$mem_v2":
                p, c = cell["parameters"], cell["connections"]
                expect = {"OFFSET": 0, "RD_PORTS": 1, "WR_PORTS": 0, "RD_CLK_ENABLE": 0,
                          "RD_WIDE_CONTINUATION": 0}
                if any(int(p[k], 2) != v for k, v in expect.items()) or (
                        c["RD_EN"], c["RD_ARST"], c["RD_SRST"]) != (["1"], ["0"], ["0"]):
                    raise ValueError("Memory is not a single always-enabled, reset-free asynchronous read-only LUT")
                depth, width, address = (int(p[k], 2) for k in ("SIZE", "WIDTH", "ABITS"))
                bits = list(reversed(p["INIT"]))
                if depth != 1 << address or len(bits) != depth * width or set(bits) - {"0", "1"}:
                    raise ValueError("ROM does not define all binary addresses")
                if len(c["RD_ADDR"]) != address or len(c["RD_DATA"]) != width:
                    raise ValueError("ROM address or data pins differ")
                cell = {**cell, "type": "$bmux",
                        "parameters": {"WIDTH": f"{width:032b}", "S_WIDTH": f"{address:032b}"},
                        "connections": {"A": bits, "S": c["RD_ADDR"], "Y": c["RD_DATA"]},
                        "port_directions": {"A": "input", "S": "input", "Y": "output"}}
                changed[cell_name] = {"module": name, "bits": width, "addresses": depth, "address_bits": address}
            cells[cell_name] = cell
        modules[name] = {**module, "cells": cells}
    return modules, changed


def run(stages, out):
    out.mkdir(parents=True)
    capture = read(stages / "results.json")
    if not unchanged(stages, capture["output_sha256"]):
        raise ValueError("Exact synthesis input changed")
    versions = ("width", "coarse", "pre_techmap")
    designs, roms = {}, {}
    for name in versions:
        designs[name], roms[name] = expand_rom(read(stages / f"{name}.json")["modules"])
    if roms["width"] or roms["pre_techmap"] or len(roms["coarse"]) != 3:
        raise ValueError("Frozen stages do not contain the expected three intermediate static ROMs")
    modules = {desc["module"] for desc in roms["coarse"].values()}
    register_file, = modules
    runner = EDARunner(SimpleNamespace(timeout_seconds=22), out)
    proof = {}
    for a, b in zip(versions, versions[1:]):
        proof[f"{a}_to_{b}"] = local_transition(runner, f"{a}_to_{b}", designs[a][register_file],
                                               designs[b][register_file], set(designs[a]), reset_constants=True)
    save_json(out / "results.json", {"status": "PASS" if all(v["status"] == "PASS" for v in proof.values()) else "PARTIAL",
                                    "scope": "Exact register-file transition on both sides of static ROM substitution",
                                    "roms": roms["coarse"], "proofs": proof,
                                    "input_sha256": {f"{n}.json": sha256(stages / f"{n}.json") for n in versions}})
    print({k: v["status"] for k, v in proof.items()}, flush=True)


def verify_sleep_dead_state(stages, out):
    out.mkdir(parents=True)
    versions = ("lowered", "pre_fsm")
    if not unchanged(stages, read(stages / "results.json")["output_sha256"]):
        raise ValueError("Exact synthesis input changed")
    designs = [read(stages / f"{name}.json")["modules"] for name in versions]
    name, = (part for part in designs[0] if part.split("$")[0] == "cv32e40p_sleep_unit")
    original, target = (design[name] for design in designs)
    removed_bit, = (bit for bit, data in state_equations(original).items() if data["cell"] == "$driver$p_elw_busy_q")
    if any(removed_bit in pins for cell in original["cells"].values() for p, pins in cell["connections"].items()
           if cell["port_directions"][p] == "input") or any(removed_bit in p["bits"] for p in original["ports"].values()):
        raise ValueError("Deleted Q has a use")
    reduced = {**original, "cells": {n: c for n, c in original["cells"].items() if n != "$driver$p_elw_busy_q"}}
    runner = EDARunner(SimpleNamespace(timeout_seconds=15), out)
    proof = local_transition(runner, "sleep", reduced, target, set(designs[0]))
    save_json(out / "results.json", {"status": proof["status"], "isolated_q_bit": removed_bit,
                                    "removed_by_no_fanout": True, "proof": proof,
                                    "scope": "Exact sleep transitions and clock gate boundary, no dead-Q assumptions",
                                    "input_sha256": {f"{n}.json": sha256(stages / f"{n}.json") for n in versions}})
    print("Sleep dead-state boundary", proof["status"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stages", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--sleep-dead-state", action="store_true")
    args = parser.parse_args()
    operation = verify_sleep_dead_state if args.sleep_dead_state else run
    operation(args.stages.resolve(), args.out.resolve())

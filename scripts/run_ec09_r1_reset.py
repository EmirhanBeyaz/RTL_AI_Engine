"""Reset-convergence certificate for the two source models under the EC-09 profile."""
import argparse
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import binding, unchanged, ys

TOP = "cv32e40p_top"
COMBINATIONAL = set("""$add $and $bmux $demux $eq $ge $gt $le $logic_and $logic_not
$logic_or $lt $mul $mux $ne $neg $not $or $pmux $reduce_bool $reduce_or
$shl $shr $sshr $sub $xor""".split())


def reset_cone(module):
    ports, cells = module["ports"], module["cells"]
    root = ports["clk_i"]["bits"]
    reset = ports["rst_ni"]["bits"]
    reset_values, drivers, ff, latches = {}, {}, {}, []
    if module.get("memories") or any("init" in x["attributes"] for x in module["netnames"].values()):
        raise ValueError("Reset inventory requires a closed hierarchy with arbitrary initial state")
    for name, cell in cells.items():
        pins, params = cell["connections"], cell["parameters"]
        if cell["type"] == "$adff":
            q = pins["Q"]
            value = params["ARST_VALUE"]
            if pins["ARST"] != reset or int(params["ARST_POLARITY"], 2) != 0 or len(value) != len(q) or set(value) - {"0", "1"}:
                raise ValueError(f"Incomplete asynchronous reset for {name}")
            for bit, data in zip(q, reversed(value)):
                if not isinstance(bit, int) or bit in reset_values:
                    raise ValueError(f"Ambiguous Q driver for {name}")
                reset_values[bit] = data
            ff[name] = {"q_bits": q, "reset_value": value, "clock": pins["CLK"],
                        "clock_polarity": int(params["CLK_POLARITY"], 2)}
        elif cell["type"] == "$dlatch":
            latches.append((name, cell))
        elif cell["type"] not in COMBINATIONAL:
            raise ValueError(f"Unaudited source primitive {cell['type']}")
        for port, bits in pins.items():
            if cell["port_directions"][port] == "output":
                for bit in bits:
                    if bit in drivers or not isinstance(bit, int):
                        raise ValueError(f"Ambiguous design driver at {name}")
                    drivers[bit] = name
    if len(latches) != 1:
        raise ValueError("Expect exactly the sleep gate latch")
    latch, gate = latches[0]
    pins = gate["connections"]
    if pins["EN"] != root or int(gate["parameters"]["EN_POLARITY"], 2) != 0 or len(pins["D"]) != 1:
        raise ValueError("Latch is not transparent in the root low phase")
    inputs = {bit for port in ports.values() if port["direction"] == "input" for bit in port["bits"]}
    cone, reached, pending, state = {}, set(), list(pins["D"]), set()
    while pending:
        bit = pending.pop()
        if bit in reached:
            continue
        reached.add(bit)
        if bit in reset_values:
            state.add(drivers[bit])
        elif isinstance(bit, int) and bit not in inputs:
            name = drivers[bit]
            cell = cells[name]
            if cell["type"] not in COMBINATIONAL:
                raise ValueError(f"Latch reset cone contains non-reset state {name}")
            cone[name] = cell
            pending.extend(net for port, nets in cell["connections"].items()
                           if cell["port_directions"][port] == "input" for net in nets)
    substituted = {bit: reset_values[bit] for bit in reached if bit in reset_values}
    substituted.update({reset[0]: "0", root[0]: "0"})
    aliases = {port: data for port, data in ports.items() if data["direction"] == "input"
               and port not in {"clk_i", "rst_ni"}}
    aliases["latch_d"] = {"direction": "output", "bits": pins["D"]}
    transformed = {}
    for name, cell in cone.items():
        connection = {port: [substituted.get(bit, bit) for bit in bits]
                      for port, bits in cell["connections"].items()}
        transformed[name] = {**cell, "connections": connection}
    # Every port gets a netname. Yosys read_json will represent internal bits
    # from the closed cone even when they have no original hierarchical alias.
    proof = {"attributes": {}, "ports": aliases, "cells": transformed,
             "netnames": {name: {"hide_name": 0, "bits": v["bits"], "attributes": {}} for name, v in aliases.items()}}
    evidence = {"ff_instances": len(ff), "ff_bits": len(reset_values), "latch": latch, "latch_pins": pins,
                "ff_clock_histogram": {str(k): v for k, v in Counter(tuple(x["clock"]) for x in ff.values()).items()},
                "latch_cone_cells": sorted(cone), "latch_cone_state": sorted(state),
                "latch_reset_substitutions": substituted, "ff": ff, "primitive_counts": dict(Counter(
                    c["type"] for c in cells.values()))}
    return proof, evidence


def prove(source, candidate, composition, out):
    out.mkdir(parents=True)
    premise = read(composition)
    if premise["status"] != "PASS" or not all(sha256(Path(path)) == digest for path, digest in premise["input_sha256"].items()):
        raise ValueError("Missing intact single-source-delta and four-state substitution certificate")
    runner = EDARunner(SimpleNamespace(timeout_seconds=30), out)
    inputs = {composition: sha256(composition)}
    integration_files = [Path(path) for path in premise["input_sha256"]
                         if Path(path).name == "results.json" and "integration" in Path(path).parts]
    if len(integration_files) != 1:
        raise ValueError("The composition record must identify its exact integrated sources")
    integration = read(integration_files[0])
    witnesses = {}
    results = {}
    for role, source_dir in (("reference", source), ("candidate", candidate)):
        path = source_dir / "original.json"
        capture_path = source_dir / "capture.json"
        capture = read(capture_path)
        original = read(Path(capture["historical_directory"]) / "results.json")["source"]["original"]
        expected = integration["contexts"][role]["source_manifest"]["file_sha256"]
        if original["file_sha256"] != expected or capture["output_sha256"]["original.json"] != sha256(path):
            raise ValueError("Reset model is unbound from composition source snapshots")
        inputs.update({path: sha256(path), capture_path: sha256(capture_path)})
        module = read(path)["modules"][TOP]
        cut, inventory = reset_cone(module)
        save_json(out / f"{role}_reset_inventory.json", inventory)
        save_json(out / f"{role}_reset_cone.json", {"modules": {"reset_cone": cut}})
        testcase = f"""read_json {role}_reset_cone.json
read_verilog compare.sv
hierarchy -check -top reset_lemma
flatten
opt_clean
check -assert
sat -verify -set-def-inputs -prove match 1
"""
        input_ports = {name: len(port["bits"]) for name, port in cut["ports"].items() if port["direction"] == "input"}
        declaration = ", ".join(f"input [{width-1}:0] {name}" for name, width in input_ports.items())
        connection = ", ".join(f".{name}({name})" for name in input_ports)
        wrapper = (f"module reset_lemma({declaration}, output match);\n"
                   f"wire value; reset_cone cone({connection}, .latch_d(value));\n"
                   "assign match = value == scan_cg_en_i;\nendmodule\n")
        (out / f"{role}_compare.sv").write_text(wrapper)
        result = ys(runner, f"{role}_reset", testcase.replace("compare.sv", f"{role}_compare.sv"))
        (out / f"{role}_negative.sv").write_text(wrapper.replace("value == scan_cg_en_i", "value != scan_cg_en_i"))
        negative = ys(runner, f"{role}_negative", testcase.replace("compare.sv", f"{role}_negative.sv")
                      .replace("-verify -set-def-inputs", "-set-def-inputs -dump_vcd " + role + "_negative.vcd"))
        negative_pass = (negative["status"] == "PASS"
                         and "model found: FAIL" in (out / f"{role}_negative.log").read_text()
                         and (out / f"{role}_negative.vcd").is_file())
        positive_pass = result["status"] == "PASS" and "no model found: SUCCESS" in (out / f"{role}_reset.log").read_text()
        results[role] = {"status": "PASS" if positive_pass and negative_pass else "UNKNOWN",
                         "reset_inventory": inventory, "positive": result, "negative": negative,
                         "negative_expected_sat": negative_pass}
        witnesses[role] = binding(out, tuple(f"{role}_{suffix}" for suffix in (
            "reset_inventory.json", "reset_cone.json", "compare.sv", "reset.ys", "reset.log", "negative.sv",
            "negative.ys", "negative.log", "negative.vcd"))) if negative_pass else {}
    stable = all(sha256(path) == digest for path, digest in inputs.items())
    result = {"status": "PASS" if stable and all(row["status"] == "PASS" for row in results.values()) else "UNKNOWN",
              "input_sha256": {str(p): h for p, h in inputs.items()}, "witness_sha256": witnesses, "results": results,
              "scope": ("Binary source transition systems, independent initial state, shared inputs; reset is held "
                        "active through a settled low root phase prior to observations. Each FF independently "
                        "takes its specified reset value, and the sole clock latch samples the shared scan bit "
                        "while root is low. EC-09's single-expression substitution gives the same transition "
                        "system thereafter. No relation is claimed before reset convergence."),
              "not_covered": ["source to normalized", "RTL to mapped", "arbitrary uninitialized 4-state equivalence",
                              "physical timing", "no-reset independent starts"]}
    save_json(out / "results.json", result)
    print("Independent source reset convergence", result["status"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("composition", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    prove(*(path.resolve() for path in (args.reference, args.candidate, args.composition, args.out)))

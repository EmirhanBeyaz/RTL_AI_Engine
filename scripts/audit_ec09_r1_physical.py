"""Check physical changes as exact terminal connectivity modulo Liberty identity cells."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import re

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import binding, unchanged, ys

TOP = "cv32e40p_top"


def native_identities(modules):
    buffers, constants = {}, {}
    for name, cell in modules.items():
        if not cell["cells"] and len(cell["ports"]) == 1:
            pin, port = next(iter(cell["ports"].items()))
            if port["direction"] == "output" and port["bits"] in (["0"], ["1"]):
                constants[name] = (pin, port["bits"][0])
        if cell["cells"] or len(cell["ports"]) != 2:
            continue
        pins = {port["direction"]: (pin, port["bits"]) for pin, port in cell["ports"].items()}
        if set(pins) == {"input", "output"} and len(pins["input"][1]) == 1 and pins["input"][1] == pins["output"][1]:
            buffers[name] = (pins["input"][0], pins["output"][0])
    return buffers, constants


def stateless_model(module):
    primitives = {"$and", "$or", "$xor", "$xnor", "$not", "$logic_not", "$logic_and", "$logic_or", "$mux",
                  "$_AND_", "$_OR_", "$_XOR_", "$_XNOR_", "$_NAND_", "$_NOR_", "$_NOT_", "$_MUX_", "$_BUF_"}
    if any(cell["type"] not in primitives for cell in module["cells"].values()):
        return None
    inputs, drivers = {}, {}
    for name, port in module["ports"].items():
        if port["direction"] == "input":
            inputs.update({bit: ("input", name, index) for index, bit in enumerate(port["bits"])})
    for cell in module["cells"].values():
        for name, pins in cell["connections"].items():
            if cell["port_directions"][name] == "output":
                drivers.update({bit: (cell, name, index) for index, bit in enumerate(pins)})

    @lru_cache(maxsize=None)
    def expression(bit):
        if isinstance(bit, str):
            return ("constant", bit)
        if bit in inputs:
            return inputs[bit]
        cell, port, index = drivers[bit]
        return (cell["type"], port, index, tuple(sorted(cell["parameters"].items())),
                tuple(sorted((pin, tuple(expression(child) for child in bits))
                             for pin, bits in cell["connections"].items() if cell["port_directions"][pin] == "input")))

    try:
        return tuple(sorted((name, port["direction"], len(port["bits"]),
                             tuple(expression(bit) for bit in port["bits"]) if port["direction"] == "output" else ())
                            for name, port in module["ports"].items()))
    except (KeyError, RecursionError):
        return None


def signature(module, buffers, constants, classes):
    parent = {value: value for value in ("0", "1")}
    for cell in module["cells"].values():
        for bits in cell["connections"].values():
            parent.update({bit: bit for bit in bits})
    for port in module["ports"].values():
        parent.update({bit: bit for bit in port["bits"]})

    def root(bit):
        while parent[bit] != bit:
            bit = parent[bit]
        return bit

    counts = Counter()
    for cell in module["cells"].values():
        model = cell["type"]
        if model in buffers:
            if buffers[model][1] not in cell["connections"]:
                continue
            i, o = (cell["connections"][name] for name in buffers[model])
        elif model in constants:
            pin, value = constants[model]
            i, o = [value], cell["connections"][pin]
        else:
            continue
        if len(i) != 1 or len(o) != 1 or not isinstance(o[0], int):
            raise ValueError("Unexpected Liberty identity/constant connection")
        a, b = root(i[0]), root(o[0])
        if a != b:
            parent[b] = a
        counts[model] += 1
    endpoints = defaultdict(set)
    for signal in parent:
        if isinstance(signal, str):
            endpoints[root(signal)].add(("constant", signal))
    for name, cell in module["cells"].items():
        if cell["type"] in buffers or cell["type"] in constants:
            continue
        model = classes.get(cell["type"])
        if model is not None and not any(cell["port_directions"][pin] == "output" and bits
                                         for pin, bits in cell["connections"].items()):
            counts["unloaded_" + cell["type"]] += 1
            continue
        for port, bits in cell["connections"].items():
            for index, signal in enumerate(bits):
                endpoints[root(signal)].add(("cell", name, model or cell["type"], port, index))
    for name, port in module["ports"].items():
        for index, bit in enumerate(port["bits"]):
            endpoints[root(bit)].add(("port", name, port["direction"], index))
    return {tuple(sorted(net)) for net in endpoints.values()}, dict(sorted(counts.items()))


def check(folder, *, top=TOP):
    if not top.isidentifier():
        raise ValueError("Invalid physical-design top")
    first = read(folder / "results.json")
    if first["status"] != "OBSERVED" or not unchanged(folder, first["input_sha256"] | first["output_sha256"]):
        raise ValueError("Incomplete physical flow or changed input/output")
    runner = EDARunner(SimpleNamespace(timeout_seconds=45), folder)
    native = ys(runner, "verify_identity_models", "read_liberty -ignore_miss_func library.lib\nproc\nwrite_json identity_models.json\n")
    if native["status"] != "PASS":
        raise ValueError("Could not import functional Liberty models")
    modules = read(folder / "identity_models.json")["modules"]
    models = native_identities(modules)
    groups, classes = {}, {}
    for name, cell in sorted(modules.items()):
        key = stateless_model(cell)
        if key is not None:
            classes[name] = groups.setdefault(key, name)
    runs = {}
    signatures = {}
    for role in ("netlist", "cts", "repaired"):
        status = ys(runner, f"verify_{role}", f"""read_liberty -lib library.lib
read_verilog {role}.v
hierarchy -check -top {top}
check -assert
write_json verify_{role}.json
""")
        if status["status"] != "PASS":
            raise ValueError(f"Could not re-import {role}")
        signatures[role], counts = signature(read(folder / f"verify_{role}.json")["modules"][top], *models, classes)
        runs[role] = {"native": status, "identity_cells": counts}
    gold = signatures["netlist"]
    for role in ("cts", "repaired"):
        current = signatures[role]
        runs[role]["status"] = "PASS" if current == gold else "UNKNOWN"
        runs[role]["unmatched_terminal_groups"] = {"reference": len(gold - current), "physical": len(current - gold)}
        runs[role]["examples"] = {"reference": sorted(gold - current)[:6], "physical": sorted(current - gold)[:6]}
    log = (folder / "openroad.log").read_text()
    metrics = [(direction, float(value)) for direction, value in re.findall(r"(?m)^(wns|tns)\s+(?:min\s+|max\s+)?(-?[0-9.]+)", log)]
    auxiliary = (folder / "auxiliary_violators.log").read_text()
    output = {"status": "PASS" if all(runs[key]["status"] == "PASS" for key in ("cts", "repaired")) else "UNKNOWN",
              "scope": "Binary zero-delay equivalence to the mapped input by contraction of Liberty identity buffers/constants and exact canonical stateless Liberty cell models.",
              "liberty_equivalent_classes": classes,
              "timing_metrics": metrics, "extra_timing_violation": bool(re.search(r"VIOLATED", auxiliary)),
              "original_to_mapped_acceptance": "OPEN", "runs": runs,
              "input_output_binding": "PASS" if unchanged(folder, first["input_sha256"] | first["output_sha256"]) else "ERROR",
              "audit_input_sha256": binding(folder, ("results.json", "identity_models.json",
                                                    "verify_netlist.json", "verify_cts.json", "verify_repaired.json"))}
    save_json(folder / "formal_and_timing_audit.json", output)
    print(output["status"], metrics, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    check(parser.parse_args().folder.resolve())

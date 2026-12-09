"""Check local mapping boundaries with shared state and instance port contracts."""
import argparse
from pathlib import Path
from types import SimpleNamespace
import re

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import binding, unchanged, ys

FF_TYPES = {"DFFR_X1": ("RN", "0"), "DFFS_X1": ("SN", "1")}
GENERIC_FF = re.compile(r"\$_DFF(E?)_PN([01])([PN]?)_")


def is_real(module):
    return not any(int(module["attributes"].get(flag, "0"), 2) for flag in ("blackbox", "whitebox"))


def cut_module(module, hierarchy, phase):
    ports = dict(module["ports"])
    cells = {}
    next_bit = 1 + max(bit for wire in module["netnames"].values() for bit in wire["bits"] if isinstance(bit, int))
    boundaries = {}

    def expose(name, direction, bits):
        if name in ports or not bits:
            raise ValueError("Invalid cut port")
        ports[name] = {"direction": direction, "bits": bits}

    def gate(name, kind, inputs, output=None):
        nonlocal next_bit
        if output is None:
            output = [next_bit]
            next_bit += 1
        cells[name] = {"type": kind, "hide_name": 0, "parameters": {}, "attributes": {},
                       "connections": {**inputs, "Y": output},
                       "port_directions": {**dict.fromkeys(inputs, "input"), "Y": "output"}}
        return output

    for name, cell in sorted(module["cells"].items()):
        kind, pins = cell["type"], cell["connections"]
        primitive = GENERIC_FF.fullmatch(kind)
        if kind in FF_TYPES or primitive:
            if primitive:
                enabled, reset_value, polarity = primitive.groups()
                clk, rst = pins["C"], pins["R"]
                value = pins["D"]
                if enabled:
                    disabled, selected = (pins["Q"], value) if polarity == "P" else (value, pins["Q"])
                    value = gate(f"{name}$enable", "$_MUX_", {"A": disabled, "B": selected, "S": pins["E"]})
            else:
                reset_pin, reset_value = FF_TYPES[kind]
                clk, rst, value = pins["CK"], pins[reset_pin], pins["D"]
                gate(f"{name}$complement", "$_NOT_", {"A": pins["Q"]}, pins["QN"])
            boundaries[name] = ("posedge_async_low_ff", reset_value)
            for suffix, direction, bits in (
                    ("clock", "output", clk), ("reset", "output", rst),
                    ("next", "output", value), ("state", "input", pins["Q"])):
                expose(f"{name}${suffix}", direction, bits)
        elif kind in hierarchy or kind == "CLKGATETST_X1":
            boundaries[name] = (kind, cell["port_directions"])
            for pin, direction in sorted(cell["port_directions"].items()):
                expose(f"{name}$port${pin}", "input" if direction == "output" else "output", pins[pin])
        elif "DFF" in kind or "LATCH" in kind or (phase == "dff" and not kind.startswith("$_")):
            raise ValueError(f"Unrecognized state or DFF-stage primitive {kind}")
        else:
            cells[name] = cell

    inputs = [bit for port in ports.values() if port["direction"] == "input" for bit in port["bits"]]
    if len(inputs) != len(set(inputs)) or not all(isinstance(v, int) for v in inputs):
        raise ValueError("Boundary inputs are aliased or constant")
    return ({"attributes": {}, "ports": ports, "cells": cells,
             "netnames": {name: {"hide_name": 0, "bits": v["bits"], "attributes": {}} for name, v in ports.items()}},
            boundaries)


def check_stage(root, label, left, right, max_time):
    left_def = {name: mod for name, mod in read(root / left)["modules"].items() if is_real(mod)}
    right_def = {name: mod for name, mod in read(root / right)["modules"].items() if is_real(mod)}
    if set(left_def) != set(right_def):
        raise ValueError("Hierarchy changed across a local mapping pass")
    out = root / f"{label}-proof"
    out.mkdir()
    runs = {}
    for index, name in enumerate(sorted(left_def), 1):
        try:
            a, cut_a = cut_module(left_def[name], left_def, label)
            b, cut_b = cut_module(right_def[name], right_def, label)
        except ValueError as error:
            runs[name] = {"status": "UNKNOWN", "reason": str(error)}
            print(label, name, error, flush=True)
            continue
        if cut_a != cut_b or {k: len(v["bits"]) for k, v in a["ports"].items()} != {
                k: len(v["bits"]) for k, v in b["ports"].items()}:
            runs[name] = {"status": "UNKNOWN", "reason": "Cut boundary changed"}
            print(label, name, runs[name]["reason"], flush=True)
            continue
        file = f"partition_{index:02}_cut.json"
        save_json(out / file, {"modules": {"gold_local": a, "gate_local": b}})
        runner = EDARunner(SimpleNamespace(timeout_seconds=max_time), out)
        jobs = []
        for mode in ("strict", "refinement") if label == "abc" else ("strict",):
            args = "" if mode == "strict" else "-ignore_gold_x "
            recipe = f"""read_verilog -sv ../cell_models.v
read_json {file}
miter -equiv {args}-flatten gold_local gate_local stage_miter
hierarchy -check -top stage_miter
proc
flatten -wb
opt_clean
check -assert
sat -set-def-inputs -prove trigger 0 -dump_vcd partition_{index:02}_{mode}.vcd
"""
            tag = f"partition_{index:02}_{mode}"
            process = ys(runner, tag, recipe)
            log = (out / f"{tag}.log").read_text()
            status = ("PASS" if "no model found: SUCCESS" in log and process["status"] == "PASS"
                      else "CUT_MISMATCH" if "model found: FAIL" in log and process["status"] == "PASS"
                      else process["status"] if process["status"] != "PASS" else "UNKNOWN")
            jobs.append({"mode": mode, "status": status, "process": process,
                         "recipe_sha256": sha256(out / f"{tag}.ys"),
                         "log_sha256": sha256(out / f"{tag}.log")})
            if status != "CUT_MISMATCH":
                break
        status = jobs[0]["status"]
        if status == "CUT_MISMATCH" and len(jobs) == 2 and jobs[1]["status"] == "PASS":
            status = "REFINEMENT_ONLY"
        runs[name] = {"status": status, "matched_instance_boundaries": len(cut_a),
                      "compared_output_bits": sum(len(p["bits"]) for p in a["ports"].values()
                                                  if p["direction"] == "output"),
                      "cut_sha256": sha256(out / file), "jobs": jobs}
        print(label, name, status, flush=True)
    result = {"status": "PASS" if runs and all(row["status"] == "PASS" for row in runs.values()) else "PARTIAL",
              "scope": "The shared-Q transition and module I/O contract for just this stage with defined cut inputs.",
              "input_sha256": binding(root, (left, right, "cell_models.v")), "partitions": runs}
    save_json(out / "results.json", result)
    return result


def run(root):
    first = read(root / "capture.json")
    if not unchanged(root, first["input_sha256"] | first["output_sha256"]):
        raise ValueError("Captured transformation boundary has changed")
    seq = check_stage(root, "dff", "before-dff.json", "before-abc.json", 12)
    abc = check_stage(root, "abc", "before-abc.json", "after-abc.json", 22)
    save_json(root / "stage-results.json", {"status": "PARTIAL", "full_own_mapped_acceptance": "OPEN",
              "dff_and_latch_mapping": seq["status"], "abc": abc["status"],
              "source_to_generic": "OPEN", "hierarchy_and_clean_equivalence": "OPEN",
              "scope": "Two intermediate native stage checks. Clock-gate replacement and other bridges separate."})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_directory", type=Path)
    run(parser.parse_args().capture_directory.resolve())

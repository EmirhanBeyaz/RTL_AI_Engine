"""Bounded shared-state transition proofs between exact CV32E40P synthesis checkpoints."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
from time import monotonic
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import unchanged, ys
from scripts.run_ec09_r2_synthesis import CHECKPOINTS

GENERIC = re.compile(r"\$_DFF(E?)_PN([01])([PN]?)_")
STATE_NAMES = {"$aldff", "$adff", "$adffe"}


def state_equations(module):
    state = {}
    for name, cell in module["cells"].items():
        kind, pins, params = cell["type"], cell["connections"], cell["parameters"]
        generic = GENERIC.fullmatch(kind)
        if generic:
            enabled, value, polarity = generic.groups()
            clock, reset, data, q = (pins[p] for p in ("C", "R", "D", "Q"))
            ena = pins["E"][0] if enabled else None
            ena_active = polarity == "P"
        elif kind in STATE_NAMES:
            clock, data, q = (pins[p] for p in ("CLK", "D", "Q"))
            if kind == "$aldff":
                reset, rlevel = pins["ALOAD"], params["ALOAD_POLARITY"]
                value = "".join(reversed(tuple(map(str, pins["AD"]))))
            else:
                reset, rlevel = pins["ARST"], params["ARST_POLARITY"]
                value = params["ARST_VALUE"]
            if int(params["CLK_POLARITY"], 2) != 1 or int(rlevel, 2):
                raise ValueError(f"Unsupported clock/reset polarity on {name}")
            ena = pins["EN"][0] if kind == "$adffe" else None
            ena_active = kind == "$adffe" and bool(int(params["EN_POLARITY"], 2))
        elif kind.startswith(("$mem", "$fsm", "$dff", "$sdff", "$dlatch", "$_DLATCH")):
            raise ValueError(f"Unmodeled state/ROM primitive {kind}")
        else:
            continue
        if len(data) != len(q) or len(value) != len(q) or set(value) - {"0", "1"} or len(reset) != 1 or len(clock) != 1:
            raise ValueError(f"Missing binary asynchronous load/reset value on {name}")
        if any(bit in state or not isinstance(bit, int) for bit in q):
            raise ValueError(f"Ambiguous Q state on {name}")
        for i, bit in enumerate(q):
            state[bit] = {"cell": name, "offset": i, "primitive": kind, "clock": clock[0], "reset": reset[0],
                          "reset_value": value[-i-1], "enable": ena, "enable_active": ena_active, "d": data[i]}
    if module.get("memories") or any("init" in n["attributes"] for n in module["netnames"].values()):
        raise ValueError("Memory or explicit initialization requires a separate contract")
    return state


def match_state(a, b, left, right, allow_reset_constants=False):
    pair = defaultdict(set)
    by_name = defaultdict(list)
    constants = defaultdict(set)
    for name, wire in a["netnames"].items():
        if name not in b["netnames"] or name.startswith("$"):
            continue
        other = b["netnames"][name]
        if len(wire["bits"]) != len(other["bits"]):
            continue
        for i, (x, y) in enumerate(zip(wire["bits"], other["bits"])):
            if x in left and y in right:
                pair[x].add(y)
                by_name[x, y].append([name, i])
            elif x in left and y in {"0", "1"}:
                constants[x].add(y)
    matched = sorted((x, next(iter(ys))) for x, ys in pair.items() if len(ys) == 1)
    fixed = {key: left[key]["reset_value"] for key, values in constants.items()
             if allow_reset_constants and key not in pair and values == {left[key]["reset_value"]}}
    if len(matched) + len(fixed) != len(left) or len({y for _, y in matched}) != len(right) or len(matched) != len(right):
        raise ValueError(f"Incomplete bijective Q aliases: matched {len(matched)} of {len(left)}/{len(right)} state bits")
    return matched, [{"gold": left[x], "gate": right[y], "gold_q_bit": x, "gate_q_bit": y,
                      "common_aliases": by_name[x, y]} for x, y in matched], fixed


def build_cut(module, state, order, hierarchy, fixed, expected_fixed):
    ports, cells = dict(module["ports"]), {}
    next_id = 1 + max(bit for wire in module["netnames"].values() for bit in wire["bits"] if isinstance(bit, int))
    state_cells = {entry["cell"] for entry in state.values()}
    def expose(name, direction, bits):
        if not bits or name in ports:
            raise ValueError(f"Unusable boundary port {name}")
        ports[name] = {"direction": direction, "bits": bits}
    contract = {}
    for name, cell in module["cells"].items():
        if name in state_cells:
            continue
        if cell["type"] in hierarchy:
            contract[name] = (cell["type"], cell["parameters"], cell["port_directions"])
            for port, pins in cell["connections"].items():
                direction = cell["port_directions"][port]
                if direction not in {"input", "output"}:
                    raise ValueError("Bidirectional child interface")
                expose(f"child_${name}_${port}", "input" if direction == "output" else "output", pins)
        else:
            cells[name] = cell
    values, clocks, resets = [], [], []
    fixed_next = []
    for q in [*order, *sorted(fixed)]:
        equation = state[q]
        value = equation["d"]
        if equation["enable"] is not None:
            first, second = (q, value) if equation["enable_active"] else (value, q)
            value = next_id
            next_id += 1
            cells[f"r2_next_{q}"] = {"type": "$_MUX_", "hide_name": 0, "parameters": {}, "attributes": {},
                                    "connections": {"A": [first], "B": [second], "S": [equation["enable"]], "Y": [value]},
                                    "port_directions": {"A": "input", "B": "input", "S": "input", "Y": "output"}}
        if q in fixed:
            fixed_next.append(value)
        else:
            values.append(value)
            clocks.append(equation["clock"])
            resets.append(equation["reset"])
    if order:
        for name, direction, bits in (("r2_q", "input", order), ("r2_next", "output", values),
                                      ("r2_clock", "output", clocks), ("r2_reset", "output", resets)):
            expose(name, direction, bits)
    if expected_fixed:
        expose("r2_pruned_next", "output", fixed_next if fixed else expected_fixed)
    if fixed:
        ports = {name: {**port, "bits": [fixed.get(bit, bit) for bit in port["bits"]]}
                 for name, port in ports.items()}
        cells = {name: {**cell, "connections": {pin: [fixed.get(bit, bit) for bit in bits]
                                                for pin, bits in cell["connections"].items()}}
                 for name, cell in cells.items()}
    inp = [bit for port in ports.values() if port["direction"] == "input" for bit in port["bits"]]
    if len(inp) != len(set(inp)) or any(not isinstance(bit, int) for bit in inp):
        raise ValueError("Child output, state, or module input is aliased/constant at cut")
    return {"attributes": {}, "ports": ports, "cells": cells, "netnames": {
        name: {"hide_name": 0, "bits": p["bits"], "attributes": {}} for name, p in ports.items()}}, contract


def local_transition(runner, name, gold, gate, known_modules, *, reset_constants=False):
    if gold == gate:
        return {"status": "PASS", "method": "Exact native module identity; no state relation assumed"}
    try:
        left, right = map(state_equations, (gold, gate))
        pairs, state_map, fixed = match_state(gold, gate, left, right, reset_constants)
        if any(left[x]["reset_value"] != right[y]["reset_value"] for x, y in pairs):
            raise ValueError("Asynchronous reset values disagree in proposed Q mapping")
        expected_fixed = [fixed[key] for key in sorted(fixed)]
        a, a_child = build_cut(gold, left, [x for x, _ in pairs], known_modules, fixed, expected_fixed)
        b, b_child = build_cut(gate, right, [y for _, y in pairs], known_modules, {}, expected_fixed)
        interface = lambda module: {n: (p["direction"], len(p["bits"])) for n, p in module["ports"].items()}
        if a_child != b_child or interface(a) != interface(b):
            raise ValueError("Child instance type, parameter, or cut port differs")
    except (ValueError, KeyError) as error:
        return {"status": "OPEN_STATE_OR_INTERFACE", "reason": str(error)}
    fixed_proof = {str(index): {**left[index], "expected_ever_since_reset": value} for index, value in fixed.items()}
    if a == b:
        return {"status": "PASS", "method": "Exact canonical transition cut; resets verified bitwise",
                "q_bits": len(pairs), "state_map": state_map, "removed_Q_invariants": fixed_proof}
    root = runner.directory
    filename = f"{name}.json"
    save_json(root / filename, {"modules": {"r2_gold": a, "r2_gate": b}})
    recipe = f"""read_json {filename}
miter -equiv -flatten -make_outputs r2_gold r2_gate r2_miter
hierarchy -check -top r2_miter
opt -full -keepdc
check -assert
sat -set-def-inputs -prove trigger 0 -show-inputs -show-outputs -dump_vcd {name}.vcd
"""
    process = ys(runner, name, recipe)
    log = (root / f"{name}.log").read_text()
    verdict = process["status"]
    if verdict == "PASS":
        verdict = ("PASS" if "no model found: SUCCESS" in log else
                   "ABSTRACT_MISMATCH" if "model found: FAIL" in log else "UNKNOWN")
    return {"status": verdict, "method": "SAT over all defined matched Q and child interface inputs",
            "state_map": state_map, "q_bits": len(pairs), "removed_Q_invariants": fixed_proof, "process": process,
            "cut_sha256": sha256(root / filename), "log_sha256": sha256(root / f"{name}.log")}


def prove(stages, out, seconds):
    report = read(stages / "results.json")
    if report["status"] != "PASS" or not report["generic_checkpoint_exact"] or not unchanged(stages, report["output_sha256"]):
        raise ValueError("Stage output does not bind to exact R1 netlist")
    out.mkdir(parents=True)
    start = monotonic()
    grouped = {}
    ordering = tuple(CHECKPOINTS)
    left = read(stages / f"{ordering[0]}.json")["modules"]
    for before, after in zip(ordering, ordering[1:]):
        right = read(stages / f"{after}.json")["modules"]
        if set(left) != set(right):
            raise ValueError("Hierarchical module set changed")
        selected = [n for n, m in left.items() if not int(m["attributes"].get("blackbox", "0"), 2)]
        modules = {}
        directory = out / f"{before}-to-{after}"
        directory.mkdir()
        for index, name in enumerate(sorted(selected), 1):
            remaining = seconds - (monotonic() - start)
            if remaining < 1:
                modules[name] = {"status": "NOT_RUN_BUDGET"}
                continue
            runner = EDARunner(SimpleNamespace(timeout_seconds=min(4, remaining)), directory)
            modules[name] = local_transition(runner, f"part_{index:02}", left[name], right[name], set(left))
        left = right
        grouped[directory.name] = {"summary": dict(Counter(r["status"] for r in modules.values())), "modules": modules}
        save_json(out / "results.json", {"status": "PARTIAL", "scope": "Adjacent native boundaries, binary cut conditions",
                  "stage_sha256": report["output_sha256"], "seconds": round(monotonic() - start, 3), "stages": grouped})
        print(directory.name, grouped[directory.name]["summary"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stages", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seconds", type=int, default=400)
    args = parser.parse_args()
    prove(args.stages.resolve(), args.out.resolve(), args.seconds)

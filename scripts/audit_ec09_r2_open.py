"""Bounded second strategy for open exact-checkpoint obligations."""
import argparse
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import unchanged, ys
from scripts.run_ec09_r2_transition import local_transition


def witness_differences(path):
    names, values = {}, {}
    for line in path.read_text().splitlines():
        words = line.split()
        if len(words) >= 6 and words[0] == "$var":
            names[words[3]] = words[4].lstrip("\\")
        elif len(words) == 2 and words[0].startswith("b"):
            values[words[1]] = words[0][1:].lower()
        elif len(words) == 1 and line[:1] in {"0", "1", "x", "z"}:
            values[line[1:]] = line[0]
    named = {names[key]: value for key, value in values.items() if key in names}
    differences = {}
    for name, gold in named.items():
        gate = named.get("gate_" + name[5:]) if name.startswith("gold_") else None
        if gate is not None and gate != gold:
            differences[name[5:]] = {"known_binary_difference_bits": sum(a != b and a in "01" and b in "01"
                                                                         for a, b in zip(gold, gate)),
                                     "gold_contains_xz": bool(set(gold) & set("xz")),
                                     "gate_contains_xz": bool(set(gate) & set("xz"))}
    return differences


def run(stages, first, out):
    out.mkdir(parents=True)
    source = read(stages / "results.json")
    if not unchanged(stages, source["output_sha256"]):
        raise ValueError("Exact checkpoint inputs changed")
    prior = read(first / "results.json")
    results, start = {}, monotonic()
    for boundary, before in prior["stages"].items():
        name_a, name_b = boundary.split("-to-")
        a, b = (read(stages / f"{name}.json")["modules"] for name in (name_a, name_b))
        directory = out / boundary
        directory.mkdir()
        attempts = {}
        for index, (name, row) in enumerate(before["modules"].items(), 1):
            if row["status"] == "PASS":
                continue
            if monotonic() - start >= 135:
                attempts[name] = {"status": "NOT_RUN_BUDGET"}
                continue
            tag = f"part_{index:02}"
            runner = EDARunner(SimpleNamespace(timeout_seconds=min(9, max(1, 135 - (monotonic() - start)))), directory)
            if row["status"] == "OPEN_STATE_OR_INTERFACE" and row["reason"].startswith("Incomplete bijective"):
                attempt = local_transition(runner, tag, a[name], b[name], set(a), reset_constants=True)
                attempts[name] = attempt
            if row["status"] == "ABSTRACT_MISMATCH":
                file = first / boundary / f"{tag}.json"
                witness = first / boundary / f"{tag}.vcd"
                if sha256(file) != row["cut_sha256"] or not witness.is_file():
                    raise ValueError(f"The first cut and witness must be preserved for {tag}")
                (directory / file.name).write_bytes(file.read_bytes())
                recipe = f"""read_json {file.name}
miter -equiv -ignore_gold_x -flatten r2_gold r2_gate r2_miter
hierarchy -check -top r2_miter
opt -full -keepdc
check -assert
sat -enable_undef -set-def-inputs -prove trigger 0 -show-inputs -dump_vcd {tag}_refinement.vcd
"""
                runlog = ys(runner, tag, recipe)
                verdict = runlog["status"]
                if verdict == "PASS":
                    log = (directory / f"{tag}.log").read_text()
                    verdict = "REFINEMENT_ONLY" if "no model found: SUCCESS" in log else (
                        "OPEN_CUT_MISMATCH" if "model found: FAIL" in log else "UNKNOWN")
                attempts[name] = {"status": verdict, "initial_witness_differences": witness_differences(witness),
                                  "initial_witness_sha256": sha256(witness), "process": runlog}
        results[boundary] = attempts
        save_json(out / "results.json", {"scope": "Reset-constant Q invariants or defined-gold refinement only",
                                         "original_transition_receipt_sha256": sha256(first / "results.json"),
                                         "seconds": round(monotonic() - start, 3), "attempts": results})
        print(boundary, {k.split("$")[0]: v["status"] for k, v in attempts.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stages", type=Path)
    parser.add_argument("first", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.stages.resolve(), args.first.resolve(), args.out.resolve())

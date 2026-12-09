"""Capture the exact EC-09 transformation boundaries and prove local obligations."""
import argparse
from collections import Counter
from pathlib import Path
from shutil import copyfile, copytree
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from rtl_engine.liberty_icg import icg_model
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import binding, require_pass, unchanged, ys

TOP = "cv32e40p_top"


def capture(source, out):
    out.mkdir(parents=True)
    record = read(source / "results.json")
    if not unchanged(source, record["mapping_binding"]):
        raise ValueError("Historical mapping binding differs")
    for which, manifest in record["source"].items():
        for name, digest in manifest["file_sha256"].items():
            if sha256(source / manifest["prefix"] / name) != digest:
                raise ValueError(f"Historical {which} input differs at {name}")
    copytree(source / "inputs", out / "inputs")
    first = {f"{item['prefix']}/{name}": digest for item in record["source"].values()
             for name, digest in item["file_sha256"].items()}
    for name in ("library.lib", "abc.constr", "latch_map.v", "cell_models.v"):
        copyfile(source / name, out / name)
        first[name] = sha256(out / name)
    if first["cell_models.v"] != record["postmap"]["input_sha256"]["cell_models.v"]:
        raise ValueError("Historical functional-cell input differs")
    recipe = (source / "mapping.ys").read_text()
    for boundary, command in (("before-dff", "dfflibmap -liberty library.lib\n"),
                              ("before-abc", "abc -liberty library.lib -constr abc.constr -D 1000\n"),
                              ("after-abc", "flatten -noscopeinfo\n")):
        if recipe.count(command) != 1:
            raise ValueError(f"Missing exact transformation boundary {boundary}")
        recipe = recipe.replace(command, f"design -save {boundary}\n" + command)
    for boundary in ("before-dff", "before-abc", "after-abc"):
        recipe += f"design -load {boundary}\nwrite_json {boundary}.json\n"
    runner = EDARunner(SimpleNamespace(timeout_seconds=60), out)
    mapping = ys(runner, "capture", recipe)
    require_pass(mapping)
    origin = ys(runner, "capture_original", (source / "original_model.ys").read_text())
    require_pass(origin)
    files = ("netlist.v", "netlist.json", "stat.json", "original.json", "original.v")
    replay = {name: sha256(out / name) == sha256(source / name) for name in files}
    if not unchanged(out, first) or not all(replay.values()):
        raise ValueError(f"Instrumented run differs from EC-09: {replay}")
    native = ("capture.ys", "capture_original.ys", "before-dff.json", "before-abc.json", "after-abc.json", *files)
    result = {"status": "PASS", "role": record["role"], "historical_directory": str(source),
              "matching_outputs": replay, "input_sha256": first, "output_sha256": binding(out, native),
              "mapping": mapping, "source_preparation": origin,
              "stage_status": {"source_to_generic": "NOT_RUN", "sequential_mapping": "NOT_RUN",
                               "abc": "NOT_RUN", "hierarchy_export": "NOT_RUN"}}
    save_json(out / "capture.json", result)
    print("Capture", record["role"], replay, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    capture(args.source.resolve(), args.out.resolve())

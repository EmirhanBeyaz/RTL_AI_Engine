"""Replay frozen synthesis, capture export aliases, and collect the actual Slang AST."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
from shutil import copyfile, copytree
from types import SimpleNamespace
import shlex

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import binding, require_pass, unchanged, ys


def verified_artifact(root, key, expected):
    path = root / "capture" / key
    if path.is_file():
        if sha256(path) != expected:
            raise ValueError(f"Capture artifact differs: {key}")
        return path
    receipt = read(root / "lossless-native-archive.json")[f"capture/{key}"]
    archive = path.with_suffix(path.suffix + ".gz")
    if receipt["original_sha256"] != expected or sha256(archive) != receipt["archive_sha256"]:
        raise ValueError(f"Capture archive differs: {key}")
    with gzip.open(archive, "rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"Restored capture artifact differs: {key}")
    return archive


def read_capture_json(path):
    if path.suffix != ".gz":
        return read(path)
    with gzip.open(path, "rb") as stream:
        return json.load(stream)


def capture(history, out):
    out.mkdir(parents=True)
    old = read(history / "capture.json")
    if not unchanged(history, old["input_sha256"] | old["output_sha256"]):
        raise ValueError("Historical exact-synthesis receipt differs at first binding")
    copytree(history / "inputs", out / "inputs")
    for name in ("library.lib", "abc.constr", "latch_map.v"):
        copyfile(history / name, out / name)
    recipe = (history / "capture.ys").read_text()
    export = "write_verilog -noattr netlist.v\n"
    if recipe.count(export) != 1:
        raise ValueError("Expected one native export boundary")
    recipe = recipe.replace(export, export + "write_verilog -noattr -norename fullnames.v\n")
    recipe += "design -load after-abc\nflatten -scopename\nclean\nwrite_json scoped.json\n"
    runner = EDARunner(SimpleNamespace(timeout_seconds=75), out)
    mapped = ys(runner, "provenance_mapping", recipe)
    require_pass(mapped)
    compare = ("before-dff.json", "before-abc.json", "after-abc.json", "netlist.v", "netlist.json", "stat.json")
    match = {name: sha256(out / name) == old["output_sha256"][name] for name in compare}
    if not all(match.values()):
        raise ValueError(f"Trace instrumentation altered the exact mapped synthesis outputs: {match}")
    slang_line = next(line for line in recipe.splitlines() if line.startswith("read_slang "))
    input_arguments = shlex.split(slang_line)[1:]
    args = ["slang", "--ast-json", "slang.json", "--ast-json-source-info", "--ast-json-detailed-types"]
    args += [value for value in input_arguments if value != "--keep-hierarchy"]
    slang = runner.command(args, "slang.log", measure_resources=True)
    require_pass(slang)
    pins = ys(runner, "export_pair", """read_liberty -lib library.lib
read_verilog netlist.v
write_json exported.json
design -reset
read_liberty -lib library.lib
read_verilog fullnames.v
write_json long_export.json
""")
    require_pass(pins)
    added = ("fullnames.v", "exported.json", "long_export.json", "scoped.json", "slang.json",
             "provenance_mapping.ys", "export_pair.ys")
    files = binding(out, (*compare, *added, "library.lib"))
    manifest = {n.removeprefix("inputs/technology/"): digest for n, digest in old["input_sha256"].items()
                if n.startswith("inputs/technology/")}
    save_json(out / "receipt.json", {"status": "PASS", "original_sha256": sha256(history / "capture.json"),
                                    "mapping_unchanged": match, "artifacts": files, "source_files": manifest,
                                    "source_prefix": "inputs/technology", "map": mapped, "slang": slang,
                                    "export_pair": pins, "slang_arguments": args})
    print(match, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    capture(args.history.resolve(), args.out.resolve())

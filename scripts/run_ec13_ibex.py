"""Optional bounded Ibex import and combinational ALU check using the common backend."""
import argparse
from pathlib import Path
import re

from rtl_engine.configuration import load_config
from rtl_engine.design_inspection import inspect_design
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_manager import evaluate
from rtl_engine.experiment_store import ExperimentStore
from scripts.run_ec09_core import read
from scripts.run_ec13 import MEASUREMENT, candidates, inspect_and_catalog

COMMIT = "3be5223a8d2700b443bdbb37f9f7a11b4ec65646"


def run(src, out):
    out.mkdir()
    prim = "vendor/lowrisc_ip/ip/prim/rtl"
    dv = "vendor/lowrisc_ip/dv/sv/dv_utils"
    declared = {"root": str(src), "revision": COMMIT, "defines": {"SYNTHESIS": 1}}
    core = (src / "ibex_core.core").read_text()
    package_files = [str(path.relative_to(src)) for path in sorted((src / "rtl").glob("*_pkg.sv"))
                     if path.name != "ibex_tracer_pkg.sv"]
    core_files = list(dict.fromkeys(re.findall(r"(?m)^\s*- (rtl/\w+\.sv)\s*$", core)))
    files = [f"{prim}/{name}.sv" for name in ("prim_util_pkg", "prim_mubi_pkg", "prim_secded_pkg", "prim_cipher_pkg")]
    files += package_files + ["syn/rtl/prim_clock_gating.v", f"{prim}/prim_lfsr.sv", "rtl/ibex_icache.sv"] + core_files
    include_dirs = [prim, dv, "rtl", "formal/icache"]
    dependencies = [str(path.relative_to(src)) for directory in include_dirs
                    for path in sorted((src / directory).glob("*.svh"))]
    dependencies.append(f"{prim}/prim_assert.sv")
    core_manifest = {"schema_version": 2, "name": "ibex_core", "top": "ibex_core", "frontend": "slang",
                     "candidates": [], "limits": {"timeout_seconds": 45},
                     "reference": {**declared, "files": files, "include_dirs": include_dirs,
                                   "dependencies": dependencies}}
    alu_manifest = {"schema_version": 2, "name": "ibex_alu", "top": "ibex_alu", "frontend": "slang",
                    "candidates": [], "limits": {"timeout_seconds": 35},
                    "reference": {**declared, "files": ["rtl/ibex_pkg.sv", "rtl/ibex_alu.sv"]},
                    "measurement": {**MEASUREMENT, "sdc": str(PROJECT / "configs/constraints/combinational_10ns.sdc")}}
    save_json(out / "upstream-lock.json", {"url": "https://github.com/lowRISC/ibex", "commit": COMMIT,
                                          "files": {str(p.relative_to(src)): sha256(p) for p in src.rglob("*") if p.is_file()}})
    result = {}
    for name, data in (("core", core_manifest), ("alu", alu_manifest)):
        folder = out / name
        path = folder / "manifest.json"
        save_json(path, data)
        try:
            config = load_config(path, allow_empty_candidates=True)
            if name == "core":
                result[name] = inspect_design(config, folder / "inspection")
            else:
                inspection, ports = inspect_and_catalog(config, folder, "rtl/ibex_alu.sv")
                result[name] = inspection
                if ports is not None:
                    rows = candidates(config, folder, "rtl/ibex_alu.sv", read(folder / "catalog.json"),
                                      (src / "rtl/ibex_alu.sv").read_text())
                    data["candidates"] = [{"name": row["name"], "expected_equivalence": "PASS",
                                           "overrides": {"rtl/ibex_alu.sv": row["path"]}} for row in rows[:1]]
                    if data["candidates"]:
                        trial = folder / "evaluation-manifest.json"
                        save_json(trial, data)
                        result["alu_evaluation"] = evaluate(load_config(trial),
                            ExperimentStore(PROJECT / "artifacts/experiments/index.sqlite3"), folder / "evaluation")["result_path"]
        except (OSError, ValueError, KeyError) as error:
            result[name] = {"status": "ERROR", "reason": str(error)}
        save_json(out / "results.json", result)
    print({key: item.get("status") if isinstance(item, dict) else item for key, item in result.items()})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    run(args.source.resolve(), args.output.resolve())

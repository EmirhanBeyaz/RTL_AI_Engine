"""Retry only open mapping partitions with structural sharing or AIG fraiging."""
import argparse
from pathlib import Path
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import ys


def retry(root, source_generic=False):
    out = root / ("source-generic-alternates" if source_generic else "partition-alternates")
    out.mkdir()
    results = {}
    runner = EDARunner(SimpleNamespace(timeout_seconds=35), out)
    for stage in (("source-generic",) if source_generic else ("dff", "abc")):
        old = root / f"{stage}-proof"
        receipt = read(old / "results.json")
        for index, (name, row) in enumerate(receipt["partitions"].items(), 1):
            if row["status"] != "TIMEOUT":
                continue
            tag = f"{stage}_{index:02}"
            cut = old / f"partition_{index:02}_cut.json"
            if sha256(cut) != row["cut_sha256"]:
                raise ValueError(f"Prior cut digest differs for {name}")
            data = read(cut)["modules"]
            if data["gold_local"] == data["gate_local"]:
                results[tag] = {"name": name, "status": "PASS", "method": "Exact cut JSON structural identity",
                                "cut_sha256": row["cut_sha256"]}
                continue
            recipe = f"""read_verilog -sv ../cell_models.v
read_json ../{stage}-proof/{cut.name}
miter -equiv -flatten gold_local gate_local stage_miter
hierarchy -check -top stage_miter
proc
flatten -wb
opt_clean
check -assert
techmap
opt -full -keepdc
"""
            if stage == "dff":
                cmd = ys(runner, tag, recipe + "sat -set-def-inputs -prove trigger 0\n")
                passed = cmd["status"] == "PASS" and "no model found: SUCCESS" in (out / f"{tag}.log").read_text()
                row_status = "PASS" if passed else cmd["status"] if cmd["status"] != "PASS" else "UNKNOWN"
                results[tag] = {"name": name, "status": row_status, "method": "Shared primitive optimization before SAT",
                                "cut_sha256": row["cut_sha256"], "process": cmd}
            else:
                # AIG is only an exact binary model when the miter contains
                # no undefined or high-impedance literals after elaboration.
                prep = ys(runner, tag, recipe + f"aigmap\nwrite_json {tag}.json\nwrite_aiger {tag}.aig\n")
                row_status = prep["status"]
                cmd = None
                if row_status == "PASS":
                    module = read(out / f"{tag}.json")["modules"]["stage_miter"]
                    bits = [bit for cell in module["cells"].values() for vector in cell["connections"].values() for bit in vector]
                    bits += [bit for port in module["ports"].values() for bit in port["bits"]]
                    if any(bit in {"x", "z"} for bit in bits):
                        row_status = "UNKNOWN"
                    else:
                        cmd = runner.command(["yosys-abc", "-c", f"read_aiger {tag}.aig; strash; iprove"],
                                             f"{tag}_abc.log", measure_resources=True)
                        lines = (out / f"{tag}_abc.log").read_text().splitlines()
                        passed = any(line.startswith("UNSATISFIABLE") for line in lines)
                        row_status = "PASS" if cmd["status"] == "PASS" and passed else (
                            cmd["status"] if cmd["status"] != "PASS" else "UNKNOWN")
                results[tag] = {"name": name, "status": row_status, "method": "Binary AIG, ABC iprove",
                                "cut_sha256": row["cut_sha256"], "preparation": prep, "process": cmd}
            print(tag, name, results[tag]["status"], flush=True)
    save_json(out / "results.json", results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--source-generic", action="store_true")
    args = parser.parse_args()
    retry(args.root.resolve(), args.source_generic)

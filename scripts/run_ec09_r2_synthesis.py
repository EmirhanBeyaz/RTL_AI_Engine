"""Checkpoint the frozen native synthesis recipe while protecting the R1 artifacts."""
import argparse
import json
from collections import Counter
from pathlib import Path
from shutil import copyfile, copytree
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import binding, unchanged, ys

TOP = "cv32e40p_top"
CHECKPOINTS = {
    "lowered": "proc",
    "pre_fsm": "check\nopt_expr\ncheck\nopt_clean\nopt -nodffe -nosdff",
    "width": "fsm\nopt\nwreduce\npeepopt\nopt_clean",
    "coarse": "alumacc\nshare\nopt\nmemory -nomap\nopt_clean",
    "pre_techmap": "opt -fast -full\nmemory_map\nopt -full",
    "generic": "techmap\nopt -fast\nhierarchy -check\nstat\ncheck",
}


def summarize(design):
    return {name: dict(Counter(c["type"] for c in module["cells"].values()))
            for name, module in design["modules"].items() if not int(module["attributes"].get("blackbox", "0"), 2)}


def capture(history, out):
    out.mkdir(parents=True)
    old = read(history / "capture.json")
    if not unchanged(history, old["input_sha256"] | old["output_sha256"]):
        raise ValueError("R1 synthesis receipt changed")
    copytree(history / "inputs", out / "inputs")
    for name in ("library.lib", "latch_map.v", "abc.constr"):
        copyfile(history / name, out / name)
    original = (history / "capture.ys").read_text()
    token = f"synth -top {TOP} -noabc\n"
    if original.count(token) != 1 or "design -save before-dff" not in original:
        raise ValueError("Unexpected historical synthesis command")
    phases = "design -save elaborated\n" + "".join(f"{code}\ndesign -save {name}\n"
                                                  for name, code in CHECKPOINTS.items())
    recipe = original.replace(token, phases)
    for name in ("elaborated", *CHECKPOINTS):
        recipe += f"design -load {name}\n"
        recipe += ("write_rtlil elaborated.il\n" if name == "elaborated" else f"write_json {name}.json\n")
    runner = EDARunner(SimpleNamespace(timeout_seconds=60), out)
    native = ys(runner, "staged_mapping", recipe)
    result = {"status": native["status"], "r1_capture_sha256": sha256(history / "capture.json"),
              "r1_capture": str(history), "native": native}
    if native["status"] != "PASS":
        save_json(out / "results.json", result)
        return result
    exact_files = ["before-dff.json", "before-abc.json", "after-abc.json", "netlist.json", "netlist.v", "stat.json"]
    exact = {name: sha256(out / name) == old["output_sha256"][name] for name in exact_files}
    result.update(status="PASS" if all(exact.values()) else "PARTIAL", historical_exact=exact,
                  generic_checkpoint_exact=sha256(out / "generic.json") == old["output_sha256"]["before-dff.json"],
                  output_sha256=binding(out, ["staged_mapping.ys", "elaborated.il", *exact_files,
                                              *(f"{name}.json" for name in CHECKPOINTS)]),
                  inventory={name: summarize(read(out / f"{name}.json")) for name in CHECKPOINTS},
                  scope="Native exact-output replay and intermediate model capture; not a functional proof.")
    save_json(out / "results.json", result)
    print(json.dumps({"exact": exact, "generic": result["generic_checkpoint_exact"]}), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    capture(args.history.resolve(), args.out.resolve())

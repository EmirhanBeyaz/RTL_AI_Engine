"""Route bound EC-09/11 CV32E40P designs with the shared physical backend."""
import argparse
from pathlib import Path
import shutil

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.physical_route import CASE_FILES, openroad_stage, route_commands, seal, verify_seal
from scripts.run_ec09_core import read

TOOL = PROJECT / ".cache/ec09-r1-openroad/install"
SINGLE = PROJECT / "artifacts/ec09_r1/20261209-c01-closure/physical"
DUAL = PROJECT / "artifacts/ec11/20261209-cv32e40p/independent"
CASES = {"S0": (SINGLE / "reference-reset", "cv32e40p_top"),
         "S1": (SINGLE / "candidate-reset", "cv32e40p_top"),
         "D0": (DUAL / "D0/placement", "cv32e40p_dual"),
         "D4": (DUAL / "D4/placement", "cv32e40p_dual")}
PROFILE = {"signal_layers": "metal2-metal10", "clock_layers": "metal4-metal10", "seed": 42,
           "detailed_iterations": 16, "threads": 4, "single_timeout_seconds": 900,
           "dual_timeout_seconds": 1200, "period_ns": 10.0, "corner": "Nangate45 typical"}
RULES_SHA256 = "2f65fafbe2c704b378563c53a680b93cef080c2799997019d43df7d1e5a563e9"
RULES_URL = ("https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/"
             "64939f3717ad7c694199ba04cb98924b98022868/flow/platforms/nangate45/rcx_patterns.rules")


def source_binding(case):
    folder, top = CASES[case]
    source = read(folder / "results.json")
    audit = read(folder / "formal_and_timing_audit.json")
    if source["status"] != "OBSERVED" or audit["status"] != "PASS" or audit["input_output_binding"] != "PASS":
        raise ValueError("Prior physical acceptance unavailable")
    if sha256(TOOL / "usr/bin/openroad") != source["tool_sha256"]:
        raise ValueError("OpenROAD differs from the placement tool")
    verify_seal(folder, source["input_sha256"] | source["output_sha256"] | audit["audit_input_sha256"],
                ("repaired.odb", "repaired.v", "netlist.v", "constraints.sdc", "library.lib"))
    return folder, top, source, audit


def route(root, case, *, iterations=None, threads=None, global_only=False):
    profile = PROFILE | {
        "detailed_iterations": PROFILE["detailed_iterations"] if iterations is None else iterations,
        "threads": PROFILE["threads"] if threads is None else threads,
        "global_only": global_only,
    }
    if not 1 <= profile["threads"] <= 4:
        raise ValueError("Unsupported routing thread budget")
    if shutil.disk_usage(root).free < 6 * 2**30:
        raise ValueError("Insufficient free disk for physical artifacts and validation")
    folder, top, source, audit = source_binding(case)
    rule = root / "technology/rcx_patterns.rules"
    if sha256(rule) != RULES_SHA256:
        raise ValueError("Nangate45 extraction model SHA differs")
    out = root / case
    out.mkdir()
    for name, path in {"input.odb": folder / "repaired.odb", "library.lib": folder / "library.lib",
                       "constraints.sdc": folder / "constraints.sdc", "rcx_patterns.rules": rule}.items():
        shutil.copyfile(path, out / name)
    inputs = seal(out, CASE_FILES)
    provenance = {"source": str(folder), "top": top, "source_receipt_sha256": sha256(folder / "results.json"),
                  "source_binding_sha256": sha256(folder / "formal_and_timing_audit.json"), "inputs": inputs,
                  "rules_url": RULES_URL, "profile": profile}
    save_json(out / "input-binding.json", provenance)
    timeout = profile["single_timeout_seconds" if case.startswith("S") else "dual_timeout_seconds"]
    result = openroad_stage(TOOL, out, "route",
                            route_commands(profile["signal_layers"], profile["clock_layers"],
                                           profile["detailed_iterations"], profile["seed"], global_only=global_only),
                            timeout, profile["threads"])
    verify_seal(out, inputs, CASE_FILES)
    records = {"status": result["status"], "global_only": global_only, "command": result, "inputs": inputs,
               "outputs": seal(out, [name for name in ("global.guide", "congestion.rpt", "detailed-drc.rpt",
                                                      "antenna.rpt", "unrouted.txt", "routed.v", "routed.def", "routed.odb")
                                     if (out / name).exists()])}
    save_json(out / "routing.json", records)
    print(case, "routing", records["status"], flush=True)
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("cases", choices=tuple(CASES), nargs="+")
    parser.add_argument("--detail-iterations", type=int)
    parser.add_argument("--threads", type=int)
    parser.add_argument("--global-only", action="store_true")
    args = parser.parse_args()
    for case in args.cases:
        route(args.root.resolve(), case, iterations=args.detail_iterations, threads=args.threads,
              global_only=args.global_only)

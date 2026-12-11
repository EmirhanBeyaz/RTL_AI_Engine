"""Extract, independently reread, and evaluate the bounded EC-12 routed checkpoints."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import re
import shutil
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from rtl_engine.physical_route import (CASE_FILES, EXTRACTION, STA_FILES, assess_timing, check_annotation,
                                       openroad_stage, seal, timing_commands, verify_seal)
from rtl_engine.technology_config import read_liberty
from rtl_engine.timing_paths import PATH_CLASSES, timing_rows
from scripts.audit_ec09_r1_physical import native_identities, signature, stateless_model
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import require_pass, ys
from scripts.run_ec12 import CASES, TOOL, source_binding


def routing_metrics(out):
    receipt = read(out / "routing.json")
    native = (out / "route.log").read_text()
    def integer(pattern):
        matches = re.findall(pattern, native, flags=re.M | re.I)
        return int(matches[-1]) if matches else None
    routed = integer(r"^EC12_ROUTED ([01])$")
    markers = integer(r"Number of (?:DRC )?violations\s*(?:=|:)\s*(\d+)")
    metrics = {"status": receipt["status"], "native_design_is_routed": routed,
               "global_seconds": (integer(r"^EC12_GLOBAL_MS (\d+)$") or 0) / 1000,
               "detail_seconds": (integer(r"^EC12_DETAIL_MS (\d+)$") or 0) / 1000,
               "unrouted_required": len((out / "unrouted.txt").read_text().splitlines())
               if (out / "unrouted.txt").exists() else None,
               "native_drc_markers": markers,
               "required_routed_nets": integer(r"^EC12_REQUIRED_ROUTED (\d+)$"),
               "native_vias": integer(r"(?:Total\s+(?:number\s+of\s+)?vias|vias)\s*(?:=|:)\s*(\d+)"),
               "removed_empty_supply_aliases": re.findall(r"(?m)^EC12_REMOVED_EMPTY_SUPPLY_ALIAS (.+)$", native),
               "native_log_sha256": sha256(out / "route.log")}
    matches = re.findall(r"(?im)^\s*Total\s+\d+\s+\d+\s+\S+%?\s+\d+\s*/\s*\d+\s*/\s*(\d+)\s*$", native)
    metrics["global_overflow"] = int(matches[-1]) if matches else None
    usage = re.findall(r"(?im)^\s*Total\s+\d+\s+\d+\s+([0-9.]+)%", native)
    metrics["global_usage_pct"] = float(usage[-1]) if usage else None
    predicted = re.findall(r"(?i)\bTotal wirelength:\s*([0-9.]+)\s*um", native)
    metrics["global_wirelength_um"] = float(predicted[-1]) if predicted else None
    length = re.findall(r"(?im)^Total wire length = ([0-9.]+) um", native)
    metrics["detail_wirelength_um"] = float(length[-1]) if length and routed is not None else None
    metrics["last_iteration_marker_count"] = markers
    if routed is None:
        metrics["native_drc_markers"] = None
        metrics["native_vias"] = None
    metrics["routing_integrity"] = ("PASS" if routed == 1 and metrics["unrouted_required"] == 0 else
                                    "FAIL" if routed == 0 or metrics["unrouted_required"] else receipt["status"])
    metrics["drc"] = ("UNKNOWN" if routed is None or markers is None else "PASS" if markers == 0 else "FAIL")
    if receipt.get("global_only"):
        metrics["routing_integrity"] = "NOT_RUN"
        metrics["drc"] = "NOT_RUN"
        metrics["status"] = "PARTIAL" if receipt["status"] == "PASS" else receipt["status"]
    metrics["global_status"] = ("PASS" if metrics["global_seconds"] > 0 else receipt["status"])
    metrics["antenna"] = "BLOCKED"
    metrics["antenna_scope"] = "Nangate45 selected LEFs lack routed-layer antenna ratios and load gate areas."
    if receipt["status"] == "PASS" and not receipt.get("global_only") and "EC12_ROUTE_COMPLETE" not in native:
        metrics["routing_integrity"] = "ERROR"
    save_json(out / "routing-metrics.json", metrics)
    return metrics


@lru_cache(maxsize=4)
def library_models(path, digest):
    del digest
    design = read(path)["modules"]
    models = native_identities(design)
    groups, classes = {}, {}
    for name, body in sorted(design.items()):
        key = stateless_model(body)
        if key is not None:
            classes[name] = groups.setdefault(key, name)
    return models, classes


def physical_binding(out, source, top):
    for role, path in (("mapped", source / "netlist.v"), ("placed", source / "repaired.v")):
        shutil.copyfile(path, out / f"{role}.v")
    for name in ("technology.lef", "cells.lef"):
        shutil.copyfile(source / name, out / name)
    geometry = openroad_stage(TOOL, out, "def_readback", """read_lef technology.lef
read_lef cells.lef
read_liberty library.lib
read_def routed.def
puts "EC12_DEF_ROUTED [design_is_routed]"
write_verilog def-reimport.v
""", 80, 1)
    if geometry["status"] != "PASS":
        return {"status": geometry["status"], "def_readback": geometry}
    job = EDARunner(SimpleNamespace(timeout_seconds=70), out)
    require_pass(ys(job, "identities", "read_liberty -ignore_miss_func library.lib\nproc\nwrite_json identities.json\n"))
    models, classes = library_models(out / "identities.json", sha256(out / "identities.json"))
    roles = {"mapped": "mapped.v", "placed": "placed.v", "routed": "routed.v",
             "odb": "odb-reimport.v", "def": "def-reimport.v"}
    for role, filename in roles.items():
        require_pass(ys(job, f"terminals_{role}", f"""read_liberty -lib library.lib
read_verilog {filename}
hierarchy -check -top {top}
check -assert
write_json terminals_{role}.json
"""))
    signatures, inst, identities = {}, {}, {}
    for role in roles:
        data = read(out / f"terminals_{role}.json")["modules"][top]
        inst[role] = {name: cell["type"] for name, cell in data["cells"].items()}
        signatures[role], identities[role] = signature(data, *models, classes)
    gold = signatures["mapped"]
    comparisons = {role: {"status": "PASS" if value == gold else "UNKNOWN",
                          "unmatched_terminal_groups": [len(gold - value), len(value - gold)]}
                   for role, value in signatures.items() if role != "mapped"}
    exact_placement_boundary = (inst["placed"] == inst["routed"] == inst["odb"] == inst["def"]
                                and signatures["placed"] == signatures["routed"] == signatures["odb"] == signatures["def"])
    passed = (all(item["status"] == "PASS" for item in comparisons.values()) and exact_placement_boundary
              and "EC12_DEF_ROUTED 1" in (out / "def_readback.log").read_text())
    lib = read_liberty(out / "library.lib", sha256(out / "library.lib"))
    with (out / "routed.def").open() as stream:
        header = "".join(next(stream) for _ in range(20))
    dbu = int(re.search(r"UNITS DISTANCE MICRONS (\d+)", header)[1])
    x0, y0, x1, y1 = map(int, re.search(r"DIEAREA \( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)", header).groups())
    physical_types = Counter(inst["routed"].values())
    return {"status": "PASS" if passed else "UNKNOWN",
            "scope": "Binary terminal graph modulo validated Liberty identity cells/constants and equivalent "
                     "stateless cell models, plus retained sequential and gate pin bindings.",
            "mapped_relative": comparisons, "exact_placement_instance_types_and_pins": exact_placement_boundary,
            "physical_cell_types": dict(physical_types),
            "standard_cell_area_um2": sum(lib["cells"][kind]["area_um2"] * n for kind, n in physical_types.items()),
            "physical_cell_count": sum(physical_types.values()), "identity_cells": identities,
            "die_area_um2": (x1-x0) * (y1-y0) / dbu**2,
            "routed_cell_edits_from_placement": {
                "added": sorted(inst["routed"].keys() - inst["placed"].keys()),
                "removed": sorted(inst["placed"].keys() - inst["routed"].keys()),
                "resized": sorted(key for key in inst["placed"].keys() & inst["routed"].keys()
                                  if inst["placed"][key] != inst["routed"][key])},
            "def_readback": geometry, "inputs": seal(out, (*STA_FILES, "mapped.v", "placed.v", "technology.lef", "cells.lef")),
            "native_model_sha256": seal(out, tuple(f"terminals_{role}.json" for role in roles))}


def report_path_groups(out):
    classes = {}
    for kind in PATH_CLASSES:
        for side, check in (("max", "setup"), ("min", "hold")):
            name = f"{kind}_{side}.json"
            if (out / name).is_file():
                classes[f"{kind}_{check}"] = timing_rows(read(out / name), kind, check, 0.25, 6)
    return classes


def evaluate(root, case):
    out = root / case
    source, top, _, _ = source_binding(case)
    metrics = routing_metrics(out)
    result = {"routing": metrics, "status": "PARTIAL", "rtl_to_mapped": "NOT_RUN"}
    if not (out / "routed.odb").is_file() or metrics["routing_integrity"] not in {"PASS", "FAIL"}:
        result["parasitics"] = {"status": "BLOCKED", "reason": "No returned detailed-routing geometry"}
        save_json(out / "post-route.json", result)
        return result
    route = read(out / "routing.json")
    verify_seal(out, route["inputs"] | route["outputs"], (*CASE_FILES, "routed.odb", "routed.def", "routed.v"))
    measure = openroad_stage(TOOL, out, "extract", EXTRACTION, 200, 4)
    if measure["status"] != "PASS" or "EC12_RCX_COMPLETE" not in (out / "extract.log").read_text():
        result["parasitics"] = {"status": measure["status"], "process": measure}
        save_json(out / "post-route.json", result)
        return result
    parasitics = check_annotation(out / "routed.spef", (out / "routed-nets.txt").read_text().splitlines(), top)
    if metrics["routing_integrity"] != "PASS":
        parasitics["routed_subset_annotation"] = parasitics["status"]
        parasitics["status"] = "PARTIAL"
    parasitics.update({"extraction": "OpenRCX using detailed geometry and pinned technology rules",
                      "input_sha256": seal(out, STA_FILES), "process": measure})
    save_json(out / "parasitics.json", parasitics)
    verify_seal(out, parasitics["input_sha256"], STA_FILES)
    gating = []
    for path in re.findall(r"get_pins \{([^}]+)/GCK\}", (out / "constraints.sdc").read_text()):
        if not re.fullmatch(r"[A-Za-z0-9_.$/]+", path):
            raise ValueError("Invalid bound ICG path")
        gating += [f"{path}/E", f"{path}/SE"]
    gate_report = "".join(f'report_checks -to [get_pins {{{pin}}}] -path_delay min_max -digits 6 >> icg-endpoints.rpt\n'
                          for pin in gating)
    sta = openroad_stage(TOOL, out, "sta", timing_commands({"clk_i", "rst_ni"}, 6) + gate_report, 180, 2)
    verify_seal(out, parasitics["input_sha256"], STA_FILES)
    if sta["status"] == "PASS":
        named = (out / "icg-endpoints.rpt").read_text() if gating and (out / "icg-endpoints.rpt").is_file() else ""
        timing = assess_timing((out / "sta.log").read_text(), (out / "violations.rpt").read_text(), parasitics,
                               [pin for pin in gating if pin in named])
        if "VIOLATED" in named:
            timing["status"] = "FAIL"
        timing["explicit_icg_violation"] = "VIOLATED" in named
        timing["per_check_reports"] = {
            p.stem.removeprefix("violations-"): {"violation_observed": "VIOLATED" in p.read_text(),
                                                 "sha256": sha256(p)}
            for p in sorted(out.glob("violations-*.rpt"))}
        timing.update({"path_classes": report_path_groups(out),
                       "power": {"status": "PASS", "scope": "VECTORLESS_ESTIMATE", "primary_input_activity": 0.10,
                                 "primary_input_duty": 0.50, "simulated_annotation": 0, "native": read(out / "power.json"),
                                 "power_report_units": "W", "simulation_activity_source": None,
                                 "pvt": read_liberty(out / "library.lib", sha256(out / "library.lib"))["pvt"]},
                       "clock_and_checks_log_sha256": sha256(out / "sta.log")})
    else:
        timing = {"status": sta["status"]}
    timing["process"] = sta
    save_json(out / "timing.json", timing)
    if "power" in timing:
        save_json(out / "power-estimation.json", timing["power"])
    result.update({"parasitics": parasitics, "timing": timing})
    proof = physical_binding(out, source, top)
    save_json(out / "formal-binding.json", proof)
    result["binding"] = proof
    save_json(out / "post-route.json", result)
    print(case, "extraction", parasitics["status"], "timing", timing["status"], "binding", proof["status"], flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("cases", choices=tuple(CASES), nargs="+")
    args = parser.parse_args()
    for case in args.cases:
        evaluate(args.root.resolve(), case)

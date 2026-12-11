"""Bounded portable behavioral/measurement study across unrelated RTL projects."""
import argparse
from collections import Counter
from pathlib import Path
import shutil

from rtl_engine.configuration import load_config
from rtl_engine.design_inspection import inspect_design
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.experiment_manager import evaluate
from rtl_engine.project_export import export_project, verify_export
from rtl_engine.region_transformations import common_offer
from rtl_engine.rtl_regions import apply_region_edit, capture_regions, verify_region_type
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.sequential_runner import evaluate_sequential
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.postmap_verification import port_signature
from scripts.run_ec09_core import read

MEASUREMENT = {
    "technology": str(PROJECT / "configs/technology/nangate45_typical.json"),
    "clock": {"name": "virtual_io", "port": None, "period_ns": 10.0},
    "mapping": {"driving_cell": "BUF_X1", "load_ff": 5.0, "target_delay_ps": 10000},
    "objective": {"metric": "standard_cell_area_um2", "max_delay_ns": 10.0,
                  "min_worst_slack_ns": 0.0, "min_hold_slack_ns": 0.0},
}


def configs(root):
    source = root / "upstream"
    local = PROJECT / "benchmarks/ec13_multifile"
    multi = {"root": str(local), "files": ["rtl/compare_lane.sv", "rtl/compare_array.sv"],
             "dependencies": ["include/compare_mode.svh"], "include_dirs": ["include"],
             "defines": {"ENABLE_EC13_MUX": None}, "revision": "ec13-fixture-v1"}
    pins = [
        ("picorv32", "picorv32", {"root": str(source / "picorv32"), "files": ["picorv32.v"],
                                 "revision": "87c89acc18994c8cf9a2311e871818e87d304568"}, {}, 75),
        ("uart", "txuartlite", {"root": str(source / "wbuart32"), "files": ["rtl/txuartlite.v"],
                               "revision": "f43a6b83c3a70fb2ac0696a45c5545b233fb860b"}, {}, 45),
        ("multifile", "compare_array", multi, {"WIDTH": 8}, 30),
        ("leaf", "compare_lane", {**multi, "files": ["rtl/compare_lane.sv"]}, {"WIDTH": 8, "FLIP": 0}, 30),
    ]
    result = {}
    for name, top, sources, parameters, seconds in pins:
        file = root / "manifests" / f"{name}.json"
        data = {"schema_version": 2, "name": name, "top": top, "frontend": "slang", "reference": sources,
                "parameters": parameters, "candidates": [], "limits": {"timeout_seconds": seconds, "formal_depth": 10}}
        if name in {"multifile", "leaf"}:
            data["measurement"] = {**MEASUREMENT, "sdc": str(PROJECT / "configs/constraints/combinational_10ns.sdc")}
        save_json(file, data)
        result[name] = file
    return result


def synchronized_manifest(root, base, ports, clock, reset, asserted, candidates):
    timing = root / "manifests" / f"{base['name']}.sdc"
    external = " ".join(name
                        for name, shape in ports.items() if shape["direction"] == "input" and name != clock)
    text = (PROJECT / "configs/constraints/counter_10ns.sdc").read_text()
    timing.write_text(text.replace("clk_i", clock).replace("enable_i rst_ni", external))
    measure = {**MEASUREMENT, "clock": {"name": "core_clk", "port": clock, "period_ns": 10.0}, "sdc": timing.name}
    path = root / "manifests" / f"{base['name']}-sequential.json"
    context = {"clock": {"port": clock, "edge": "posedge"},
               "reset": {"port": reset, "kind": "synchronous", "active_level": asserted, "initial_cycles": 2,
                         "after_initial": "unconstrained"},
               "initial_state": "declared_or_unconstrained",
               "comparison": {"outputs": sorted(k for k, v in ports.items() if v["direction"] == "output"),
                              "latency_cycles": 0, "sampling": "before_rising_edge", "start": "after_initial_reset"},
               "environment": {"constant_inputs": {}, "other_inputs": "unconstrained_binary", "fairness": "none"}}
    save_json(path, {"schema_version": 1, "kind": "sequential_equivalence", "name": base["name"], "top": base["top"],
                     "frontend": "slang", "reference": base["reference"], "candidates": candidates,
                     "proof_context": context, "parameters": base["parameters"], "measurement": measure,
                     "limits": {"timeout_seconds": base["limits"]["timeout_seconds"], "depth": 16}})
    return path


def inspect_and_catalog(config, folder, target):
    result = inspect_design(config, folder / "inspection", target_file=target)
    save_json(folder / "inspection-receipt.json", result)
    if result["status"] != "PASS":
        return result, None
    directory = Path(result["directory"])
    raw = read(directory / "hierarchy.raw.json")
    ports = port_signature(raw["modules"][config.top])
    knowledge = read(directory / result["hardware_knowledge"]["path"])
    (folder / "catalog").mkdir()
    job = EDARunner(config, folder / "catalog")
    snapshot = create_snapshot(config.reference, job.directory, "reference")
    catalogue = capture_regions(job, snapshot, target, knowledge, {}, "reference", structural=True)
    save_json(folder / "catalog.json", catalogue)
    return result, ports


def candidates(config, folder, target, catalog, base_content):
    candidates, seen, types = [], {catalog["target_sha256"]}, Counter()
    for region in catalog["regions"]:
        offer = common_offer(region)
        if not offer:
            continue
        replacement, receipt = apply_region_edit(base_content, catalog, catalog["snapshot_sha256"], [region],
                                                 [{"region_id": region["region_id"], "replacement": offer["replacement"]}])
        candidate_sha = receipt["candidate_target_sha256"]
        if candidate_sha in seen:
            continue
        seen.add(candidate_sha)
        types[offer["family"]] += 1
        candidates.append((offer["family"], replacement, receipt))
    rows, covered = [], set()
    for family, replacement, receipt in candidates:
        if family in covered or len(rows) == 2:
            continue
        name = f"c{len(rows)+1:02}"
        output = folder / "candidates" / name / target
        output.parent.mkdir(parents=True)
        output.write_text(replacement)
        rows.append({"name": name, "operation": family, "receipt": receipt, "path": str(output)})
        covered.add(family)
    save_json(folder / "pool.json", {"catalogue": len(candidates), "families": dict(types), "selected": rows,
                                    "criterion": "first admissible edit per deterministically ordered family, at most two",
                                    "region_count": len(catalog["regions"])})
    return rows


def build_sources(base, row, target):
    reference = Path(base["reference"]["root"])
    target_root = Path(row["path"])
    for _ in Path(target).parts:
        target_root = target_root.parent
    requested = {**base["reference"], "root": str(target_root)}
    for item in (*requested["files"], *requested.get("dependencies", [])):
        if item == target:
            continue
        (target_root / item).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(reference / item, target_root / item)
    return requested


def selection_export(config, source, folder):
    binding = export_project(config, source, folder / "exported-project")
    outcome = verify_export(folder / "exported-project", folder / "reimport")
    return {"binding": binding, "reimport": outcome}


def main(root, db):
    store = ExperimentStore(db)
    paths = configs(root)
    plans = {}
    for name, target in (("picorv32", "picorv32.v"), ("uart", "rtl/txuartlite.v"),
                         ("multifile", "rtl/compare_array.sv"), ("leaf", "rtl/compare_lane.sv")):
        folder = root / name
        folder.mkdir()
        config = load_config(paths[name], allow_empty_candidates=True)
        inspection, ports = inspect_and_catalog(config, folder, target)
        if ports is None:
            print(name, "elaboration", inspection["status"], flush=True)
            continue
        manifest = read(paths[name])
        text = (Path(manifest["reference"]["root"]) / target).read_text()
        rows = candidates(config, folder, target, read(folder / "catalog.json"), text)
        plans[name] = (config, manifest, folder, target, inspection, ports, rows)
        print(name, "elaboration PASS", len(rows), "frozen selected edits", flush=True)
    locked = {name: sha256(parts[2] / "pool.json") for name, parts in plans.items()}
    save_json(root / "candidate-pools-lock.json", locked)
    records = {}
    for name, (config, manifest, folder, target, inspection, ports, rows) in plans.items():
        if name == "multifile":
            continue
        result = {"inspection": inspection, "pool_sha256": locked[name]}
        if name in {"picorv32", "uart"}:
            seq_candidates = [{"name": row["name"], "source_set": build_sources(manifest, row, target),
                               "expected_equivalence": "PASS"} for row in rows]
            clock, reset, active = ("clk", "resetn", 0) if name == "picorv32" else ("i_clk", "i_reset", 1)
            path = synchronized_manifest(root, manifest, ports, clock, reset, active, seq_candidates)
            seq = load_sequential_config(path, allow_empty_candidates=True)
            measured = evaluate_sequential(seq, store, folder / "evaluation")
            result["sequential"] = measured["result_path"]
            best = measured.get("best") or {}
        else:
            modified = {**manifest, "candidates": [{"name": row["name"],
                        "overrides": {target: row["path"]}, "expected_equivalence": "PASS"} for row in rows]}
            eval_manifest = folder / "evaluation-manifest.json"
            save_json(eval_manifest, modified)
            eval_config = load_config(eval_manifest, allow_empty_candidates=True)
            measured = evaluate(eval_config, store, folder / "evaluation")
            result["optimization"] = measured["result_path"]
            best = measured.get("best") or {}
        # Keep the independent source bundle as the reference unless a measured native trial was selected.
        chosen = best.get("variant", best.get("name", "reference"))
        source = config.reference
        if chosen != "reference":
            row = next((item for item in rows if item["name"] == chosen), None)
            if row:
                from rtl_engine.configuration import source_set
                source = source_set(build_sources(manifest, row, target), folder)
        result["selection"] = chosen if source != config.reference else "reference"
        result["export"] = selection_export(config, source, folder)
        records[name] = result
        save_json(root / "study.json", records)
    return paths


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--db", type=Path, default=PROJECT / "artifacts/experiments/index.sqlite3")
    cli.add_argument("--uart-pdr-output", type=Path, help="Repeat the fixed UART PDR profile into a fresh destination")
    args = cli.parse_args()
    root = args.root.resolve()
    if args.uart_pdr_output is None:
        main(root, args.db.resolve())
    else:
        config = load_sequential_config(root / "manifests/uart-pdr.json", allow_empty_candidates=True)
        output = args.uart_pdr_output.resolve()
        output.mkdir(parents=True, exist_ok=False)
        report = evaluate_sequential(config, ExperimentStore(args.db), output)
        save_json(output / "receipt.json", {"result": report["result_path"], "status": report["status"]})
        if report["status"] != "PASS":
            raise SystemExit(1)

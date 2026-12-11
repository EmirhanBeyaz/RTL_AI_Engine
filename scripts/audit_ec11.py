"""Audit EC-11 composition, hardware measurements, and retained experiment data."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_manager import fingerprint
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.source_provenance import provenance_status, verify_terminal_graph
from rtl_engine.technology_config import read_liberty
from rtl_engine.timing_paths import PATH_CLASSES, timing_rows
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import require_pass, unchanged, ys
from scripts.run_ec11 import CROSSBAR, runner


def audit_formal(root):
    records = {}
    for name in ("independent", "shared-data"):
        lane = root / name
        impacts = read(lane / "change-impact.json")
        records[name] = {}
        for case, impact in impacts.items():
            folder = lane / case
            result = read(folder / "composition.json")
            assert result["status"] == "PASS"
            assert set(result["local"]) == set(impact["direct"])
            assert set(result["structural"]) == set(impact["protected"]) | set(impact["indirect"])
            for local in result["local"].values():
                assert local["status"] == "PASS"
                if "process" in local:
                    log = Path(local["process"]["log"])
                    assert sha256(log) == local["log_sha256"]
                    assert sha256(log.with_suffix(".json")) == local["cut_sha256"]
                    assert "no model found: SUCCESS" in log.read_text()
            for key, reset in result["reset"].items():
                assert reset["status"] == "PASS"
                assert unchanged(folder / ("reset-" + key), reset["evidence_sha256"])
            records[name][case] = {"verdict": "PASS", "direct": len(impact["direct"]),
                                   "protected": len(impact["protected"]),
                                   "indirect": len(impact["indirect"]), "reset_cases": len(result["reset"]),
                                   "receipt_sha256": sha256(folder / "composition.json"),
                                   "source_sha256": sha256(folder / "native-specialized.json")}
    arbiter = root / "interconnect-r2"
    arbiter_results = read(arbiter / "results.json")
    arbiter_sha = sha256(arbiter / "arbiter.sv")
    assert sha256(PROJECT / CROSSBAR) == arbiter_sha
    for snapshot in ("source-reference", "source-candidates"):
        assert read(root / "shared-data" / snapshot / "frontend.json")["source_sha256"][CROSSBAR] == arbiter_sha
    assert all(unchanged(arbiter, proof["witness_sha256"]) for proof in arbiter_results.values())
    assert arbiter_results["prove"]["status"] == arbiter_results["cover"]["status"] == "PASS"
    assert arbiter_results["negative_response"]["status"] == arbiter_results["negative_arbitration"]["status"] == "FAIL"
    return {"status": "PASS", "compositions": records, "arbiter": arbiter_results,
            "historical_open": {"full_rtl_to_mapped": "PARTIAL", "feedback_82_bit": "OPEN", "CG_C": "PARTIAL"},
            "new_full_rtl_to_mapped": "NOT_RUN", "arbiter_source_sha256": arbiter_sha}


def pin_audit(folder, top):
    out = folder / "pin-audit"
    if not out.exists():
        out.mkdir()
        result = ys(runner(out), "extract", f"""read_liberty -lib ../library.lib
read_verilog ../netlist.v
hierarchy -check -top {top}
write_json exported.json
""")
        require_pass(result)
    a = read(folder / "netlist.json")["modules"][top]
    b = read(out / "exported.json")["modules"][top]
    pairs = {name: name for name in a["cells"]}
    terminal_map = verify_terminal_graph(a, b, pairs)
    return {"status": "PASS", "mapped_cells": len(pairs), "mapped_net_bits": len(terminal_map),
            "artifact_sha256": sha256(out / "exported.json"), "method": "EC-10 exact exported terminal graph"}


def timing_summary(folder, top, check_pins=False):
    data = read(folder / "timing-results.json")
    assert unchanged(folder, data["input_sha256"])
    assert data["native_sta"]["status"] == "PASS"
    assert unchanged(folder / "timing", data["native_sta"]["output_sha256"])
    assert len(data["path_classes"]) == 8
    assert all(value is not None for value in data["minimum_slack_ns"].values())
    coverage, extremes = {}, {}
    origin_counts = Counter()
    for label, group in data["path_classes"].items():
        coverage[label] = {"paths": group["available_paths"], "selected": len(group["selected"]),
                           "possibly_truncated": group["potential_truncation"]}
        for path in group["selected"]:
            candidates = path["instance_provenance"].values()
            owners = sorted({hit["core"] for hit in candidates if hit["core"]})
            if any(hit["instance"] and hit["instance"].startswith(top + "/data_arbiter") for hit in candidates):
                owners.append(top + "/data_arbiter")
            for place in owners:
                key = place + "/" + path["analysis"]
                if key not in extremes or path["slack_ns"] < extremes[key]["slack_ns"]:
                    extremes[key] = {k: path[k] for k in ("slack_ns", "path_class", "startpoint", "endpoint")}
            origin_counts.update(hit["source_status"] for hit in candidates)
    generic = read(folder / "generic-stat.json")["design"]["num_cells"]
    mapped = read(folder / "netlist.json")["modules"][top]
    library = read_liberty(folder / "library.lib", data["input_sha256"]["library.lib"])
    partitions = {}
    for cell in mapped["cells"].values():
        metadata = cell["attributes"]
        native_scope = metadata.get("scopename") or metadata.get("hdlname") or ""
        root_cell = native_scope.split(" ", 1)[0] if native_scope else None
        group = root_cell if root_cell in {"cpu0", "cpu1", "data_arbiter"} else "top"
        totals = partitions.setdefault(group, {"cells": 0, "area_um2": 0.0})
        totals["cells"] += 1
        totals["area_um2"] += library["cells"][cell["type"]]["area_um2"]
    for totals in partitions.values():
        totals["area_um2"] = round(totals["area_um2"], 6)
    assert sum(group["cells"] for group in partitions.values()) == data["area"]["technology_cell_count"]
    assert abs(sum(group["area_um2"] for group in partitions.values()) - data["area"]["standard_cell_area_um2"]) < 0.001
    return {"status": "DIAGNOSTIC", "area": data["area"], "partitioned_flat_area": partitions,
            "preflatten_area_by_instance": data["area_by_instance"], "generic_cells": generic,
            "slack_ns": data["minimum_slack_ns"], "wns_tns": data["native_wns_tns"],
            "sampled_path_coverage": coverage, "sampled_worst_by_boundary": extremes,
            "source_span_status_counts": dict(origin_counts),
            "source_span_statuses": ["EXACT", "MULTIPLE", "INFERRED", "UNRESOLVED", "GENERATED"],
            "pin_graph": pin_audit(folder, top) if check_pins else {"status": "NOT_RUN"},
            "sdc_sha256": data["input_sha256"]["constraints.sdc"],
            "receipt_sha256": sha256(folder / "timing-results.json"), "seconds": data["seconds"]}


def audit_placement(root):
    results = read(root / "placement-cts.json")
    for case, row in results.items():
        if row.get("mapped_to_physical") != "PASS":
            continue
        directory = root / "independent" / case / "placement"
        seal = read(directory / "results.json")
        audit = read(directory / "formal_and_timing_audit.json")
        assert unchanged(directory, seal["input_sha256"] | seal["output_sha256"] | audit["audit_input_sha256"])
        before = set(read(directory / "verify_netlist.json")["modules"]["cv32e40p_dual"]["cells"])
        after = set(read(directory / "verify_repaired.json")["modules"]["cv32e40p_dual"]["cells"])
        sampled = set()
        timing = directory / "timing"
        for group in PATH_CLASSES:
            for side, check in (("max", "setup"), ("min", "hold")):
                native = read(timing / f"{group}_{side}.json")
                band = timing_rows(native, group, check, 0.25, 6)
                sampled.update(cell for path in band["selected"] for cell in path["instances"])
        generated = sorted((after - before) & sampled)
        row["generated_timing_cells"] = {
            "status": provenance_status([], None, generated=True), "count": len(generated), "cells": generated,
            "audit_input_sha256": sha256(directory / "formal_and_timing_audit.json")}
    save_json(root / "placement-provenance.json", results)
    return results


def archive_ast(path, expected):
    archive = path.with_suffix(".json.gz")
    if not path.is_file() or sha256(path) != expected or archive.exists():
        raise ValueError(f"AST input has changed or is already archived: {path}")
    raw = path.stat().st_size
    with archive.open("xb") as stream:
        with gzip.GzipFile(filename="", mode="wb", fileobj=stream, compresslevel=3, mtime=0) as zipped:
            with path.open("rb") as source:
                shutil.copyfileobj(source, zipped)
        stream.flush()
        os.fsync(stream.fileno())
    with gzip.open(archive, "rb") as opened:
        restored = hashlib.file_digest(opened, "sha256").hexdigest()
    if restored != expected or sha256(path) != expected:
        raise ValueError(f"Restored AST SHA differs: {path}")
    record = {"path": str(path), "archive": str(archive), "raw_bytes": raw, "archive_bytes": archive.stat().st_size,
              "action": "LOSSLESS_ARCHIVE", "sha256": expected, "archive_sha256": sha256(archive),
              "reason": "Sealed Slang JSON AST, regenerable from the stage and its closed source set.",
              "dependency_check": "Only generated by the frontend stage. Retained hierarchy and proof receipts remain readable.",
              "restore": f"gzip -dc {archive.name} > {path.name}", "verified_restore": "PASS"}
    save_json(path.parent / "elaborated.archive.json", record)
    path.unlink()
    return record


def memory_metrics(root):
    stages = {}
    for file in root.rglob("*.command.json"):
        command = read(file)
        data = command.get("resources", {})
        if "max_rss_kib" not in data:
            continue
        name = Path(command["log"]).name
        category = ("placement" if name == "openroad.log" else "mapping" if name == "map.log" else
                    "timing" if name == "sta.log" else "other")
        stage = stages.setdefault(category, {"wall_seconds_sum": 0, "cpu_user_system_seconds_sum": 0,
                                             "peak_measured_subprocess_rss_kib": 0, "processes": 0})
        stage["wall_seconds_sum"] += command["duration_seconds"]
        stage["cpu_user_system_seconds_sum"] += data["user_seconds"] + data["system_seconds"]
        stage["peak_measured_subprocess_rss_kib"] = max(stage["peak_measured_subprocess_rss_kib"], data["max_rss_kib"])
        stage["processes"] += 1
    return stages


def close(root):
    formal = audit_formal(root)
    save_json(root / "formal-evidence-audit.json", formal)
    reports = {}
    for key, lane, top in (("independent", "independent", "cv32e40p_dual"),
                           ("shared-data", "shared-data-mapped", "cv32e40p_shared")):
        reports[key] = {case: timing_summary(root / lane / case / "mapped", top, case in {"D0", "D4"})
                        for case in ("D0", "D1", "D2", "D3", "D4")}
        assert len({item["sdc_sha256"] for item in reports[key].values()}) == 1
    save_json(root / "timing-results.json", reports)
    placement = audit_placement(root)
    storage_start = shutil.disk_usage(root).free
    archives = []
    for front in root.rglob("frontend.json"):
        evidence = read(front)
        expected = evidence["hashes"]["elaborated.json"]
        assert unchanged(front.parent, {name: sha for name, sha in evidence["hashes"].items()
                                        if name != "elaborated.json"})
        modes = list((front.parent / "inputs").iterdir())
        assert len(modes) == 1 and unchanged(modes[0], evidence["source_sha256"])
        path = front.parent / "elaborated.json"
        archived = front.parent / "elaborated.archive.json"
        if archived.is_file() and not path.exists():
            record = read(archived)
            if record["sha256"] != expected:
                raise ValueError("AST archive record differs from its frontend receipt")
        else:
            record = archive_ast(path, expected)
        archives.append(record)
    storage_end = shutil.disk_usage(root).free
    usage = read(root / "resource-usage.json")
    def allocated(directory):
        value = subprocess.check_output(["du", "-s", "-B1", str(directory)], text=True)
        return int(value.split()[0])
    usage.update({"measured_processes": memory_metrics(root), "supplemental_placement_budget": 2,
                  "actual_placement_jobs": 2,
                  "actual_mapped_jobs": 10, "post_maintenance_free_bytes": storage_end,
                  "project_allocated_bytes": allocated(PROJECT),
                  "artifacts_allocated_bytes": allocated(PROJECT / "artifacts"),
                  "experiment_allocated_bytes": allocated(root)})
    save_json(root / "resource-usage.json", usage)
    storage = {"status": "PASS", "initial_free_bytes": usage["initial_free_bytes"],
               "before_cleanup_free_bytes": storage_start, "after_cleanup_free_bytes": storage_end,
               "observed_free_gain_bytes": storage_end - storage_start,
               "archived_raw_bytes": sum(x["raw_bytes"] for x in archives),
               "compressed_bytes": sum(x["archive_bytes"] for x in archives), "actions": archives,
               "experiment_allocated_bytes": usage["experiment_allocated_bytes"],
               "protected": ["source snapshots", "native proofs and witnesses", "netlists", "SQLite", "Git history"],
               "integrity": "PASS", "pending_removals": []}
    if not (root / "storage-maintenance.json").is_file():
        save_json(root / "storage-maintenance.json", storage)
    api = read(root / "api-acceptance.json")
    assert api["catalog_sha256"] == sha256(root / "independent/instance-report.json")
    for record in archives:
        file = Path(record["archive"])
        assert unchanged(file.parent, {file.name: record["archive_sha256"]})
    store = ExperimentStore(PROJECT / "artifacts/experiments/index.sqlite3")
    comparison = read(root / "comparison.json")
    supplemental = read(root / "shared-data-mapped/experiment.json")
    assert store.get(comparison["run_id"])["status"] == store.get(supplemental["run_id"])["status"] == "PARTIAL"
    final = {"status": "PARTIAL", "selected": "REFERENCE", "formal": "PASS",
             "formal_scope": "Settled low-phase asynchronous-reset source-only composition",
             "systems": reports, "single_core": comparison["single_core"],
             "placement": placement, "quad": comparison["quad"],
             "proof_status": {"rtl_to_mapped": "NOT_RUN", "historical_rtl_to_mapped": "PARTIAL",
                              "physical_signoff": "OPEN", "CG-C": "PARTIAL"}}
    final_path = root / "final/comparison.json"
    save_json(final_path, final)
    now = datetime.now(timezone.utc).isoformat()
    experiment = {"name": "ec11_bound_multicore_results", "top": "cv32e40p_dual",
                  "run_id": "ec11_bound_" + fingerprint([str(root), now])[:16],
                  "status": "PARTIAL", "result_path": str(final_path),
                  "started_utc": now, "finished_utc": now, "trials": []}
    for lane, trials in reports.items():
        for case, measurement in trials.items():
            source = (root / lane / "source-reference/native.json" if case == "D0" else
                      root / lane / case / "native-specialized.json")
            experiment["trials"].append({"name": f"{lane}/{case}", "source_sha256": sha256(source),
                                         "equivalence": {"status": "REFERENCE" if case == "D0" else "PASS"},
                                         "synthesis": {"status": "DIAGNOSTIC", "metrics": {
                                             "cell_count": measurement["area"]["technology_cell_count"]}},
                                         "eligible": False})
    store.begin(experiment)
    store.finish(experiment)
    assert store.get(experiment["run_id"])["status"] == "PARTIAL"
    acceptance_file = root / "acceptance.json"
    acceptance = read(acceptance_file)
    acceptance["checks"].update({"disk_maintenance": storage["status"], "new_artifact_integrity": "PASS"})
    save_json(acceptance_file, acceptance)
    integrity = {"status": "PASS", "new_scope": "Mapped/STA seals, native formal evidence, AST roundtrip, API and SQLite",
                 "experiment_id": experiment["run_id"], "historical_metadata": {"status": "ERROR", "known_count": 6},
                 "artifacts": {name: sha256(root / name) for name in (
                   "acceptance.json", "formal-evidence-audit.json", "timing-results.json", "final/comparison.json",
                   "storage-maintenance.json", "api-acceptance.json", "regression-audit.json")}}
    save_json(root / "artifact-integrity-audit.json", integrity)
    return integrity


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(close(parser.parse_args().root.resolve()))

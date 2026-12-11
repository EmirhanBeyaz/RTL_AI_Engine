"""Evidence assembly and negative controls for EC-12 post-route comparisons."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.physical_route import SCHEMA, check_annotation, seal, verify_seal
from scripts.audit_ec09_r1_physical import signature
from scripts.evaluate_ec12 import library_models, routing_metrics
from scripts.run_ec09_core import read
from scripts.run_ec12 import CASES


def negatives(control, out):
    out.mkdir()
    spef_file = control / "routed.spef"
    required = (control / "routed-nets.txt").read_text().splitlines()
    positive = check_annotation(spef_file, required, "fixture")
    if positive["status"] != "PASS":
        raise ValueError("Native positive SPEF not eligible")
    content = spef_file.read_text()
    wrong = out / "wrong-design.spef"
    wrong.write_text(content.replace('*DESIGN "fixture"', '*DESIGN "unrelated"', 1))
    missing = out / "missing-net.spef"
    removed = re.search(r"(?m)^\*D_NET .*?^\*END\s*\n", content, flags=re.S)
    if removed is None:
        raise ValueError("Expected a real routed SPEF net")
    missing.write_text(content[:removed.start()] + content[removed.end():])
    results = {"positive": positive}
    for key, test in (
        ("wrong_design", lambda: check_annotation(wrong, required, "fixture")),
        ("stale_sha", lambda: verify_seal(out, {wrong.name: sha256(spef_file)}, (wrong.name,))),
    ):
        try:
            test()
        except ValueError as error:
            results[key] = {"status": "PASS", "rejected": str(error)}
        else:
            results[key] = {"status": "FAIL"}
    coverage = check_annotation(missing, required, "fixture")
    results["missing_annotation"] = {"status": "PASS" if coverage["status"] == "FAIL" and len(coverage["missing"]) == 1
                                     else "FAIL", "observed": coverage}
    original = read(control / "terminals_routed.json")["modules"]["fixture"]
    wrong_cell = deepcopy(original)
    old = wrong_cell["cells"]["u"]["connections"]["A"]
    wrong_cell["cells"]["u"]["connections"]["A"] = wrong_cell["ports"]["data"]["bits"]
    model = control / "identities.json"
    models, classes = library_models(model, sha256(model))
    before, _ = signature(original, *models, classes)
    after, _ = signature(wrong_cell, *models, classes)
    results["changed_pin"] = {"status": "PASS" if before != after else "FAIL",
                              "cell": "u", "pin": "A", "before": old,
                              "after": wrong_cell["cells"]["u"]["connections"]["A"],
                              "terminal_groups_changed": [len(before-after), len(after-before)]}
    results["artifact_sha256"] = seal(out, (wrong.name, missing.name))
    save_json(out / "results.json", results)
    return results


def reduce_post_route(record):
    timing = record.get("timing", {"status": "NOT_RUN"})
    parasitics = record.get("parasitics", {"status": "NOT_RUN"})
    binding = record.get("binding", {"status": "NOT_RUN"})
    all_paths = [path for value in timing.get("path_classes", {}).values() for path in value["selected"]]
    extremes = {}
    for analysis in ("setup", "hold"):
        rows = [row for row in all_paths if row["analysis"] == analysis]
        if rows:
            worst = min(rows, key=lambda row: row["slack_ns"])
            extremes[analysis] = {key: worst[key] for key in ("startpoint", "endpoint", "slack_ns", "path_class")}
    return {"status": record.get("status", "NOT_RUN"), "routing": record.get("routing", {"status": "NOT_RUN"}),
            "parasitics": {key: parasitics.get(key) for key in
                           ("status", "required_routed_nets", "annotated_routed_nets", "extracted_nets")},
            "timing": {key: timing.get(key) for key in ("status", "metrics", "complete_routed_coverage",
                                                      "icg_endpoint_reports", "explicit_icg_violation")},
            "worst_sampled_paths": extremes, "power": timing.get("power", {"status": "NOT_RUN"}),
            "binding": {key: binding.get(key) for key in
                        ("status", "standard_cell_area_um2", "physical_cell_count", "die_area_um2")}}


def area_and_slack(folder):
    log = (folder / "openroad.log").read_text()
    area = re.findall(r"Design area\s+([\d.]+)\s+um\^2", log)
    rows = {}
    for check in ("setup", "hold"):
        report = folder / f"repaired_{check}.log"
        found = re.findall(r"(?m)^\s*([+-]?\d+\.\d+)\s+slack", report.read_text())
        rows[check] = min(map(float, found)) if found else None
    return {"status": "PASS_SCOPED", "standard_cell_area_um2": float(area[-1]) if area else None,
            "area_precision": "rounded physical tool output", "minimum_reported_slack_ns": rows,
            "rc_scope": "placement RC", "power": "NOT_RUN", "source": str(folder / "results.json")}


def make_comparison(root):
    designs = {}
    ec09 = PROJECT / "artifacts/ec09/20261208-c01-core/technology"
    for case, (folder, top) in CASES.items():
        lane = root / case
        report = lane / "post-route.json"
        if report.is_file():
            post = reduce_post_route(read(report))
        elif (lane / "routing.json").is_file():
            post = {"status": "PARTIAL", "routing": routing_metrics(lane)}
        else:
            post = {"status": "NOT_RUN"}
        if case in {"S0", "S1"}:
            mapped_name = "reference-v2" if case == "S0" else "candidate-v3"
            run = ec09 / mapped_name
            hist = read(run / "results.json")
            tech = {"area": hist["mapping"]["area"], "sta": hist["sta"], "source": str(run / "results.json")}
        else:
            run = folder.parent / "mapped"
            hist = read(run / "timing-results.json")
            tech = {"area": hist["area"], "minimum_slack_ns": hist["minimum_slack_ns"],
                    "source": str(run / "timing-results.json")}
        designs[case] = {"top": top, "mapped": tech, "placement_cts": area_and_slack(folder), "post_route": post}
    comparisons = {}
    for name, left, right in (("single_core", "S0", "S1"), ("dual_core", "D0", "D4")):
        a, b = designs[left], designs[right]
        ar, br = a["post_route"], b["post_route"]
        pair = {"reference": left, "candidate": right,
                "mapped_delta_area_um2": b["mapped"]["area"]["standard_cell_area_um2"] -
                                         a["mapped"]["area"]["standard_cell_area_um2"],
                "placement_delta_area_um2": b["placement_cts"]["standard_cell_area_um2"] -
                                            a["placement_cts"]["standard_cell_area_um2"]}
        left_binding = root / left / "input-binding.json"
        right_binding = root / right / "input-binding.json"
        if left_binding.is_file() and right_binding.is_file():
            x, y = read(left_binding), read(right_binding)
            if (x["profile"] != y["profile"] or any(x["inputs"][key] != y["inputs"][key]
                    for key in ("library.lib", "constraints.sdc", "rcx_patterns.rules"))):
                raise ValueError(f"Unmatched route configuration for {name}")
            a_tcl = sha256(Path(x["source"]) / "physical.tcl")
            if a_tcl != sha256(Path(y["source"]) / "physical.tcl"):
                raise ValueError(f"Unmatched physical recipe for {name}")
            pair["matched_configuration"] = {"status": "PASS", "physical_recipe_sha256": a_tcl,
                                              "profile": x["profile"]}
        for field, data in (("binding", "standard_cell_area_um2"), ("routing", "detail_wirelength_um"),
                            ("routing", "native_vias"), ("routing", "native_drc_markers")):
            x, y = ar.get(field, {}).get(data), br.get(field, {}).get(data)
            if x is not None and y is not None:
                pair["delta_" + data] = y - x
        for stage in ("timing", "power"):
            x, y = ar.get(stage, {}), br.get(stage, {})
            if stage == "power":
                x, y = x.get("native", {}).get("Total", {}), y.get("native", {}).get("Total", {})
            else:
                x, y = x.get("metrics") or {}, y.get("metrics") or {}
            pair[stage + "_differences"] = {key: y[key] - x[key] for key in x.keys() & y.keys()}
        comparisons[name] = pair
    report = {"schema": SCHEMA, "schema_version": 1, "status": "PARTIAL", "selected": "REFERENCE",
              "designs": designs, "comparisons": comparisons}
    save_json(root / "comparison.json", report)
    return report


def archive_intermediate(path):
    original = sha256(path)
    archive = path.with_suffix(".json.gz")
    size = path.stat().st_size
    with archive.open("xb") as output:
        with gzip.GzipFile(fileobj=output, filename="", mode="wb", compresslevel=3, mtime=0) as gz:
            with path.open("rb") as source:
                shutil.copyfileobj(source, gz)
        output.flush()
        os.fsync(output.fileno())
    with gzip.open(archive, "rb") as opened:
        if hashlib.file_digest(opened, "sha256").hexdigest() != original or sha256(path) != original:
            raise ValueError("Compressed audit intermediate failed readback")
    receipt = {"path": str(path), "archive": str(archive), "bytes": size, "compressed_bytes": archive.stat().st_size,
               "sha256": original, "archive_sha256": sha256(archive), "reason": "Native re-import evidence snapshot",
               "dependencies": "CLI and API use the bound final report; raw re-import can be restored for independent audit",
               "action": "LOSSLESS_ARCHIVE", "restore": f"gzip -dc {archive.name} > {path.name}"}
    save_json(path.with_suffix(".archive.json"), receipt)
    path.unlink()
    return receipt


def finish_storage(root, starting_free):
    before = shutil.disk_usage(root).free
    receipts = []
    for case in CASES:
        folder = root / case
        proof = folder / "formal-binding.json"
        if not proof.exists():
            continue
        data = read(proof)
        if data["status"] != "PASS":
            continue
        verify_seal(folder, data["native_model_sha256"], tuple(data["native_model_sha256"]))
        for role in ("odb", "def"):
            receipts.append(archive_intermediate(folder / f"terminals_{role}.json"))
    after = shutil.disk_usage(root).free
    allocated = {name: int(subprocess.check_output(["du", "-s", "-B1", str(path)], text=True).split()[0])
                 for name, path in {"project": PROJECT, "artifacts": PROJECT / "artifacts", "experiment": root}.items()}
    record = {"status": "PASS", "initial_free_bytes": starting_free, "before_cleanup_bytes": before,
              "after_cleanup_bytes": after, "gain_bytes": after-before, "actions": receipts,
              "allocated_bytes": allocated,
              "protected": ["historical evidence", "new routing/STA logs", "DEF/ODB/SPEF", "native negative evidence",
                            "placement and source snapshots", "SQLite and upstream"]}
    save_json(root / "storage-maintenance.json", record)
    return record


def audit_driver_annotation(folder, top):
    design = read(folder / "terminals_routed.json")["modules"][top]
    drivers, sinks = {}, set()
    for name, port in design["ports"].items():
        if port["direction"] == "output":
            sinks.update(port["bits"])
        elif len(port["bits"]) == 1:
            drivers[name] = port["bits"]
        else:
            drivers.update({f"{name}[{index}]": [bit] for index, bit in enumerate(port["bits"])})
    for name, cell in design["cells"].items():
        for pin, bits in cell["connections"].items():
            if cell["port_directions"][pin] == "input":
                sinks.update(bits)
            elif cell["port_directions"][pin] == "output":
                drivers[f"{name}/{pin}"] = bits
    native = (folder / "parasitic-annotation.rpt").read_text()
    names = [line.strip() for line in native.splitlines() if line.startswith(" ")]
    reported = int(re.search(r"Found (\d+) unannotated drivers", native)[1])
    with_load, no_load, unknown = [], [], []
    for name in names:
        bits = drivers.get(name)
        if bits is None:
            cell, sep, pin = name.rpartition("/")
            if sep and cell in design["cells"] and pin not in design["cells"][cell]["connections"]:
                no_load.append(name)
            else:
                unknown.append(name)
        elif any(bit in sinks for bit in bits):
            with_load.append(name)
        else:
            no_load.append(name)
    audit = {"status": "PASS" if len(names) == reported and not with_load and not unknown else "PARTIAL",
             "native_unannotated": reported, "proven_without_load": len(no_load),
             "load_bearing_unannotated": with_load, "unresolved": unknown,
             "native_report_sha256": sha256(folder / "parasitic-annotation.rpt"),
             "terminal_graph_sha256": sha256(folder / "terminals_routed.json")}
    save_json(folder / "annotation-audit.json", audit)
    return audit


def assemble_records(root):
    report = make_comparison(root)
    families = {
        "routing": "routing-metrics.json", "parasitics": "parasitics.json", "timing": "timing.json",
        "power": "power-estimation.json", "formal-binding": "formal-binding.json",
    }
    summaries = {}
    for field, filename in families.items():
        data = {}
        for case in CASES:
            path = root / case / filename
            details = report["designs"][case]["post_route"]
            if path.is_file():
                body = read(path)
                data[case] = {"status": body["status"], "path": path.relative_to(root).as_posix(),
                              "sha256": sha256(path)}
            else:
                data[case] = {"status": "BLOCKED" if details.get("routing") else "NOT_RUN"}
        save_json(root / f"{field}.json", data)
        summaries[field] = data
    budget = read(root / "resource-budget.json")
    processes = {}
    for folder in sorted(root.parent.glob("20261209-nangate45*")):
        for command in folder.rglob("*.command.json"):
            run = read(command)
            if not isinstance(run.get("resources"), dict):
                continue
            relative = str(command.relative_to(root.parent))
            record = {"wall_seconds": run["duration_seconds"], "status": run["status"], **run["resources"]}
            processes[relative] = record
    complete = [v for v in processes.values() if "max_rss_kib" in v]
    cpu = sum(row["user_seconds"] + row["system_seconds"] for row in complete)
    resource = {"budget": budget, "processes": processes, "complete_child_resource_records": len(complete),
                "recorded_cpu_seconds": cpu, "peak_recorded_child_rss_kib": max(
                    (row["max_rss_kib"] for row in complete), default=None)}
    save_json(root / "resource-usage.json", resource)
    driver_coverage = {case: audit_driver_annotation(root / case, top) for case, (_, top) in CASES.items()
                       if (root / case / "formal-binding.json").is_file()
                       and read(root / case / "formal-binding.json")["status"] == "PASS"}
    overall = {"status": "PARTIAL", "selected": "REFERENCE", "driver_annotation_audit": driver_coverage,
               "rtl_equivalence": {"status": "PASS", "scope": "Inherited low-phase reset source scope"},
               "rtl_to_mapped": {"status": "PARTIAL", "scope": "Inherited open bridge"},
               "known_blockers": ["82-bit feedback", "CG-C PARTIAL", "RTL expression provenance",
                                  "six historical metadata ERRORs", "HTTP instance job submission",
                                  "foundry sign-off and production antenna/LVS/MCMM/IR-drop/EM"],
               "observations": summaries, "icg_fixture": {"status": "PASS", "scope": "Actual Liberty, native arcs and negative"},
               "chromium": budget["chromium"], "native_control": {"status": "PASS", "scope": "Six routed nets"},
               "negative_controls": read(root / "negative-controls/results.json")}
    overall["case_acceptance"] = {}
    for case, design in report["designs"].items():
        post = design["post_route"]
        route = post.get("routing", {})
        drc = route.get("drc", "NOT_RUN")
        timing = post.get("timing", {}).get("status") or "NOT_RUN"
        overall["case_acceptance"][case] = {
            "global_routing": route.get("global_status", "NOT_RUN"),
            "routing_connectivity": route.get("routing_integrity", "NOT_RUN"),
            "drc": drc, "antenna": route.get("antenna", "NOT_RUN"),
            "parasitic_extraction": post.get("parasitics", {}).get("status") or "NOT_RUN",
            "post_route_sta": timing, "mapped_to_post_route_scoped": post.get("binding", {}).get("status") or "NOT_RUN",
            "final_physical_acceptance": "FAIL" if "FAIL" in {drc, timing} else "NOT_RUN",
        }
    save_json(root / "acceptance.json", overall)
    return overall


def finish(root):
    acceptance = assemble_records(root)
    budget = read(root / "resource-budget.json")
    storage_file = root / "storage-maintenance.json"
    storage = read(storage_file) if storage_file.exists() else finish_storage(root, budget["initial_free_bytes"])
    for item in storage["actions"]:
        if sha256(Path(item["archive"])) != item["archive_sha256"]:
            raise ValueError("Physical evidence archive SHA differs")
    stages = read(root / "comparison.json")
    comparison_sha = sha256(root / "comparison.json")
    store = ExperimentStore(PROJECT / "artifacts/experiments/index.sqlite3")
    run_id = "ec12_" + comparison_sha[:20]
    try:
        existing = store.get(run_id)
    except ValueError:
        now = datetime.now(timezone.utc).isoformat()
        entry = {"name": "ec12_pinned_post_route", "top": "cv32e40p_top", "run_id": run_id,
                 "result_path": str(root / "comparison.json"), "status": "PARTIAL",
                 "started_utc": now, "finished_utc": now, "comparison_key": comparison_sha, "trials": []}
        for case in stages["designs"]:
            input_receipt = root / case / "input-binding.json"
            if input_receipt.exists():
                recorded = read(input_receipt)
                entry["trials"].append({"name": case, "source_sha256": recorded["inputs"]["input.odb"],
                                        "eligible": False, "phase": "physical_input_odb"})
        store.begin(entry)
        store.finish(entry)
        existing = store.get(run_id)
    if existing["status"] != "PARTIAL":
        raise ValueError("Unexpected physical experiment qualification")
    acceptance["disk_maintenance"] = storage["status"]
    save_json(root / "acceptance.json", acceptance)
    records = ("acceptance.json", "comparison.json", "routing.json", "parasitics.json", "timing.json",
               "power.json", "formal-binding.json", "resource-usage.json", "regression-audit.json",
               "storage-maintenance.json")
    integrity = {"status": "PASS", "experiment_id": run_id, "scope": "New preserved and bound physical evidence",
                 "historical_metadata": {"status": "ERROR", "known": 6}, "artifact_sha256": seal(root, records)}
    save_json(root / "artifact-integrity-audit.json", integrity)
    verify_seal(root, integrity["artifact_sha256"], records)
    return integrity


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--control", type=Path)
    parser.add_argument("--assemble", action="store_true")
    parser.add_argument("--finish", action="store_true")
    args = parser.parse_args()
    if args.control:
        negatives(args.control.resolve(), args.root / "negative-controls")
    if args.finish:
        print(finish(args.root.resolve()))
    elif args.assemble:
        assemble_records(args.root.resolve())
    else:
        make_comparison(args.root.resolve())

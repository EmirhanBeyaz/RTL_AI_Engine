"""Freeze a common deterministic pool before any system-level EDA measurement."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_manager import fingerprint
from rtl_engine.region_transformations import common_offer
from rtl_engine.rtl_regions import apply_region_edit
from rtl_engine.source_provenance import Sources
from scripts.run_ec08_ranking import read_names, structural_data, structural_key
from scripts.run_ec09_core import read
from scripts.run_ec10_capture import read_capture_json, verified_artifact


def compile_pool(root, exclude, top):
    if (root / "pool.json").exists():
        raise ValueError("The candidate pool is already frozen")
    evidence = root / "timing-provenance.json"
    locations = root / "instance-catalog.json"
    timing, catalog = read(evidence), read(locations)
    capture = root / "capture"
    first = read(capture / "receipt.json")
    snapshot = catalog["snapshot"]
    hierarchy = read_capture_json(verified_artifact(root, "after-abc.json", first["artifacts"]["after-abc.json"]))["modules"]
    sources = Sources(capture, first["source_prefix"], first["source_files"])
    scores = timing["region_scores"]
    by_slice = defaultdict(list)
    structure, lost = {}, Counter()
    known_exclusions = {sha256(path) for path in exclude}
    for context in catalog["instances"]:
        if context["status"] != "EXACT":
            continue
        scope = context["regions"]
        fanout = Counter(signal for region in scope for signal in read_names(region))
        guard_use = Counter(guard["selector"] for region in scope for site in region["sites"]
                            for guard in site["enclosing_controls"] if guard["selector"])
        ports = hierarchy[context["elaborated_module"]]["ports"]
        for region in scope:
            block = region["source"]
            key = context["file"], block["start_byte"], block["end_byte"]
            by_slice[key].append((context, region, common_offer(region)))
            if common_offer(region):
                structure[region["region_id"]] = structural_data(region, fanout, guard_use, ports)
    options, seen = [], set()
    for group, sites in sorted(by_slice.items()):
        file, lo, hi = group
        if not all(offer and offer == sites[0][2] for _, _, offer in sites):
            lost["NO_COMMON_OFFER"] += 1
            continue
        context, region, offer = sites[0]
        peers = [item for item in catalog["instances"]
                 if item.get("file") == file and item.get("module") == context["module"]]
        if {tuple(site["instance"]) for site, _, _ in sites} != {tuple(peer["instance"]) for peer in peers}:
            lost["SHARED_FILE_SITE_COVERAGE"] += 1
            continue
        _, path = sources.resolve(f"{sources.prefix}/{file}")
        try:
            _, receipt = apply_region_edit(path.read_text(), {
                "snapshot_sha256": snapshot, "target_sha256": context["sha256"], "regions": context["regions"]},
                snapshot, [region], [{"region_id": region["region_id"], "replacement": offer["replacement"]}])
        except ValueError:
            lost["SCOPE_OR_SYMBOLS"] += 1
            continue
        if receipt["candidate_target_sha256"] in known_exclusions:
            lost["PREEXISTING_CANDIDATE"] += 1
            continue
        digest = fingerprint([file, receipt["candidate_target_sha256"]])
        if digest in seen:
            lost["DUPLICATE_EDIT"] += 1
            continue
        seen.add(digest)
        trace = [scores[region["region_id"]] for _, region, _ in sites if region["region_id"] in scores]
        options.append({"id": digest[:12], "target_file": file, "module": context["module"],
                        "operation": offer["family"], "structure": structure[region["region_id"]],
                        "edit": receipt, "site_receipts": [{"instance": source["instance"], "region_id": expr["region_id"],
                                                      "types": [[x["type"], x["source_type"]] for x in expr["sites"]]}
                                                     for source, expr, _ in sites],
                        "path_evidence": {"status": "INFERRED_OR_MULTIPLE" if trace else "UNRESOLVED",
                                          "rank": min((item["best_rank"] for item in trace), default=None),
                                          "paths": sum(item["paths"] for item in trace),
                                          "cells": sorted({cell for item in trace for cell in item["cells"]})}})
    structural = sorted(options, key=structural_key)
    path = sorted((item for item in options if item["path_evidence"]["rank"] is not None),
                  key=lambda x: (*x["path_evidence"]["rank"], -x["path_evidence"]["paths"], structural_key(x)))
    if not structural:
        raise ValueError("No source-safe transformations in this fixed profile")
    pool = [structural[0]]
    if path and path[0]["id"] != pool[0]["id"]:
        pool.append(path[0])
    for candidate in [*path, *structural]:
        if len(pool) == 3:
            break
        if candidate["module"] not in {row["module"] for row in pool}:
            pool.append(candidate)
    eligible_path = [row for row in path if row in pool]
    chosen = {"structural": structural[0]["id"], "critical_path": eligible_path[0]["id"] if eligible_path else None}
    plan = {"status": "FROZEN", "top": top, "frozen_before_measurement": True,
            "initial_catalog_sha256": sha256(locations), "timing_report_sha256": sha256(evidence),
            "source_profile_digest": snapshot, "arms": chosen, "pool": pool, "eligible_offer_count": len(options),
            "resolved_offer_count": len(path), "rejected_offers": dict(lost),
            "budget": {"eda_candidates_per_arm": 1, "exhaustive_unique_count": len(pool),
                       "physical_candidates": 1, "combine_validated_edits": 1},
            "selection_method": {"structural": "EC08 structural key over common validated offer format",
                                 "critical_path": "Native criticality, setup priority, slack and repeated observed path overlap"}}
    save_json(root / "pool.json", plan)
    print(chosen, [(r["id"], r["module"], r["operation"], r["edit"]["source"]["start"]) for r in pool], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--exclude-rtl", type=Path, action="append", default=[])
    parser.add_argument("--top", required=True)
    args = parser.parse_args()
    compile_pool(args.root.resolve(), args.exclude_rtl, args.top)

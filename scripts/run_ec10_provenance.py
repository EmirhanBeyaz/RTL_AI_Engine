"""Join bound OpenSTA paths to actual native scopes and Slang expression regions."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
from time import monotonic

from rtl_engine.execution import save_json, sha256
from rtl_engine.source_provenance import (ConeProvenance, Sources, catalog_instances, connect_hierarchy,
                                          export_names, join_spans, provenance_status)
from rtl_engine.timing_paths import PATH_CLASSES, SCHEMA, timing_rows
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import unchanged
from scripts.run_ec10_capture import read_capture_json, verified_artifact


def run(root, top, historic, physical, slack_band, output=None):
    begin = monotonic()
    folder = root / "capture"
    first = read(folder / "receipt.json")
    if first["status"] != "PASS":
        raise ValueError("Missing exact synthesis capture")
    output = output or root
    if (output / "timing-provenance.json").exists():
        raise ValueError("Use a fresh output directory to preserve the original timing report")
    native = {name: verified_artifact(root, name, digest) for name, digest in first["artifacts"].items()}
    sources = Sources(folder, first["source_prefix"], first["source_files"])
    for file in first["source_files"]:
        sources.resolve(f"{sources.prefix}/{file}")

    scoped = read_capture_json(native["scoped.json"])["modules"][top]
    flat_scopes = {**scoped, "cells": {name: c for name, c in scoped["cells"].items() if c["type"] != "$scopeinfo"}}
    hierarchy = read_capture_json(native["after-abc.json"])["modules"]
    pre_abc = read_capture_json(native["before-abc.json"])["modules"]
    raw = read(folder / "netlist.json")["modules"][top]
    short = read_capture_json(native["exported.json"])["modules"][top]
    longer = read_capture_json(native["long_export.json"])["modules"][top]
    name_map = export_names(raw, flat_scopes, short, longer)
    unique = connect_hierarchy(top, scoped, hierarchy)
    catalog = catalog_instances(read_capture_json(native["slang.json"]), top, hierarchy, sources,
                                first["artifacts"]["before-dff.json"])
    # Keep the original source catalog separate from the payload used in the API.
    save_json(output / "instance-catalog.json", {"snapshot": first["artifacts"]["before-dff.json"],
              "instances": list(catalog.values()), "source_hashes": first["source_files"]})
    physical_audit = read(physical / "formal_and_timing_audit.json")
    closure = read(physical / "results.json")
    if (closure["input_sha256"]["netlist.v"] != first["artifacts"]["netlist.v"]
            or physical_audit["status"] != "PASS") or not unchanged(
            physical, closure["input_sha256"] | closure["output_sha256"] | physical_audit["audit_input_sha256"]):
        raise ValueError("Physical name relation is not bound to the accepted R1 proof")
    physical_cells = read(physical / "verify_repaired.json")["modules"][top]["cells"]

    cone_cache = {}
    mapped = {}
    actual = read(historic / "setup_paths.json")["checks"]
    prior_sta = read(historic / "results.json")["sta"]["input_sha256"]
    if prior_sta["netlist.v"] != first["artifacts"]["netlist.v"] or not unchanged(historic, prior_sta):
        raise ValueError("Archived STA path doesn't belong to the captured netlist")
    sample = min((path for path in actual if path["path_group"] != "asynchronous"), key=lambda p: p["slack"])
    sample_cells = list(dict.fromkeys(row["instance"] for row in sample["source_path"] if row.get("instance")))

    def map_cell(instance, is_physical=False):
        library_cell = physical_cells[instance] if is_physical else short["cells"][instance]
        netlist_digest = closure["output_sha256"]["repaired.v"] if is_physical else first["artifacts"]["netlist.v"]
        physical_pins = {name: bits for name, bits in library_cell["connections"].items()}
        basic = {"cell": instance, "type": library_cell["type"], "pin_bits": physical_pins,
                 "pin_directions": library_cell["port_directions"], "netlist_sha256": netlist_digest}
        if is_physical and instance not in name_map:
            return {**basic, "status": "GENERATED", "method": "physically_inserted_cell",
                    "regions": [], "evidence_sha256": sha256(physical / "formal_and_timing_audit.json")}
        if instance not in mapped:
            raw_name = name_map[instance]
            path, module, leaf = unique[raw_name]
            if module not in cone_cache:
                cone_cache[module] = ConeProvenance(pre_abc[module], hierarchy[module], hierarchy)
            origin = cone_cache[module].origins(leaf)
            candidates = catalog.get(path, {})
            regions = join_spans([mark for _, mark in origin["generic_cells"]], candidates, sources)
            mapped[instance] = {"status": provenance_status(regions, origin["method"]),
                                "method": origin["method"], "instance": list(path),
                                "rtl_module": candidates.get("module"), "rtl_file": candidates.get("file"),
                                "rtl_file_sha256": candidates.get("sha256"), "native_cell": raw_name,
                                "regions": regions[:20], "region_count": len(regions),
                                "evidence": {"instance_definition": candidates.get("definition"),
                                             "stage_artifacts": {n: first["artifacts"][n] for n in
                                                        ("before-abc.json", "after-abc.json", "scoped.json")},
                                             "generic_cell_count": len(origin["generic_cells"]),
                                             "generic_examples": origin["generic_cells"][:12],
                                             "terminals": origin["boundary_terms"], "cone_truncated": origin["truncated"]}}
        result = {**basic, **mapped[instance]}
        if is_physical:
            result["physical_relation"] = "same_instance_after_verified_identity_and_liberty_resize_check"
            result["physical_proof_sha256"] = sha256(physical / "formal_and_timing_audit.json")
        return result

    measured, coverage, region_scores = {}, {}, defaultdict(lambda: {"paths": 0, "best_rank": None, "cells": set()})
    for stage, directory in (("mapped", "mapped"), ("placement_cts", "physical")):
        timing_dir = root / directory
        timing = read(timing_dir / "receipt.json")
        if timing["status"] != "PASS" or not unchanged(timing_dir, timing["output_sha256"]):
            raise ValueError(f"Missing trusted native {stage} timing observations")
        cells, paths = {}, {}
        for group in PATH_CLASSES:
            for kind, suffix in (("setup", "max"), ("hold", "min")):
                label = f"{group}_{suffix}"
                summary = timing_rows(read(timing_dir / f"{label}.json"), group, kind, slack_band, timing["max_per_group"])
                paths[label] = summary
                for row in summary["selected"]:
                    ids = set()
                    for instance in row["instances"]:
                        if instance not in cells:
                            cells[instance] = map_cell(instance, stage == "placement_cts")
                        if stage == "mapped":
                            for region in cells[instance]["regions"]:
                                rid = region["region_id"]
                                region_scores[rid]["cells"].add(instance)
                                ids.add(rid)
                    for rid in ids:
                        state = region_scores[rid]
                        state["paths"] += 1
                        rank = (0 if row["criticality"] == "CRITICAL" else 1, 0 if kind == "setup" else 1,
                                row["slack_ns"])
                        if state["best_rank"] is None or state["best_rank"] > rank:
                            state["best_rank"] = rank
        measured[stage] = {"stage": stage, "receipt_sha256": sha256(timing_dir / "receipt.json"),
                           "slack_band_ns": slack_band, "paths_per_group_limit": timing["max_per_group"],
                           "paths": paths, "cell_provenance": cells}
        coverage[stage] = dict(Counter(cell["status"] for cell in cells.values()))
    measurements = {"pre_synthesis": {"status": "NOT_MEASURED"}, **measured}
    original_cells = [map_cell(cell) for cell in sample_cells]
    coverage["archived_critical_path"] = dict(Counter(row["status"] for row in original_cells))
    coverage["exact_instances"] = sum(c.get("status") == "EXACT" for c in catalog.values())
    coverage["flattened_cell_terminal_bindings"] = len(name_map)
    scores = {k: {**v, "cells": sorted(v["cells"])} for k, v in region_scores.items()}
    summary = {"schema": SCHEMA, "schema_version": 1, "status": "PASS", "top": top,
               "mapping_coverage": coverage, "measurement_stages": measurements,
               "region_scores": scores, "runtime_seconds": round(monotonic() - begin, 3),
               "scope": ("Paired exporters and hierarchy connectivity bind STA pins exactly. Post-ABC functional cells use "
                         "boundary cones; inferred regions are possible dependencies, not exact single-cell origins."),
               "acceptance": {"core_rtl_to_mapped": "PARTIAL", "physical_signoff": "OPEN", "cg_c": "PARTIAL"}}
    summary["archived_path"] = {"startpoint": sample["startpoint"], "endpoint": sample["endpoint"],
                               "expected_instances": len(sample_cells), "cells": original_cells,
                               "native_sha256": sha256(historic / "setup_paths.json")}
    save_json(output / "timing-provenance.json", summary)
    # Small frontend payload, retaining native report identity for full offline review.
    api = {key: summary[key] for key in ("schema", "schema_version", "status", "top", "mapping_coverage", "acceptance")}
    api["measurement_stages"] = {stage: {"stage": stage, "receipt_sha256": data["receipt_sha256"],
                                "paths": {label: {**item, "selected": item["selected"][:3]} for label, item in data["paths"].items()}}
                                for stage, data in measured.items()}
    api["measurement_stages"]["pre_synthesis"] = measurements["pre_synthesis"]
    api["archived_path"] = summary["archived_path"]
    api["offline_report_sha256"] = sha256(output / "timing-provenance.json")
    save_json(output / "api-report.json", api)
    print(coverage, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("historic", type=Path)
    parser.add_argument("physical", type=Path)
    parser.add_argument("--top", required=True)
    parser.add_argument("--slack-band", type=float, default=0.25)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if args.output_dir is not None:
        args.output_dir.mkdir(parents=True)
    run(args.root.resolve(), args.top, args.historic.resolve(), args.physical.resolve(), args.slack_band, args.output_dir)

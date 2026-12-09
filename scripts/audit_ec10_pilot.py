"""Summarize the fixed-pool comparison, native bindings and physical scope separately."""
import argparse
from collections import Counter
from pathlib import Path

from rtl_engine.execution import save_json, sha256
from scripts.audit_ec09_r2_scope import slack
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import unchanged
from scripts.run_ec10_capture import verified_artifact


def summarize_timing(observations):
    return {
        "setup": min((data for label, data in observations.items() if label.endswith("setup")),
                     key=lambda row: row["slack_ns"]),
        "hold": min((data for label, data in observations.items() if label.endswith("hold")),
                    key=lambda row: row["slack_ns"]),
        "register_register_setup": observations["register_register_setup"],
        "register_register_hold": observations["register_register_hold"],
    }


def reference_timing(report):
    observed = {}
    for key, data in report["measurement_stages"]["mapped"]["paths"].items():
        row = min(data["selected"], key=lambda item: item["slack_ns"])
        group, side = key.rsplit("_", 1)
        observed[group + ("_setup" if side == "max" else "_hold")] = {
            field: row[field] for field in ("slack_ns", "startpoint", "endpoint", "path_group")}
    return summarize_timing(observed)


def check_native(root, first):
    for key, expected in first["artifacts"].items():
        verified_artifact(root, key, expected)
    return first["artifacts"]


def run(root, baseline, place, pilot):
    frozen_file = root / "pool.json"
    observed_file = root / "timing-provenance.json"
    frozen = read(frozen_file)
    observed = read(observed_file)
    digests = check_native(root, read(root / "capture/receipt.json"))
    final_path = pilot / "study.json"
    study = read(final_path)
    if (not unchanged(root, {"timing-provenance.json": frozen["timing_report_sha256"],
                            "instance-catalog.json": frozen["initial_catalog_sha256"]})
            or study["pool_sha256"] != sha256(frozen_file)):
        raise ValueError("The fixed pool or its evidence changed after native evaluation")
    baseline_record = read(baseline / "results.json")
    if digests["netlist.v"] != baseline_record["mapping_binding"]["netlist.v"]:
        raise ValueError("Baseline mapped netlist differs")
    base_timing = reference_timing(observed)
    rows = {}
    for trial in study["trials"]:
        name = trial["name"]
        folder = pilot / name
        if read(folder / "trial.json") != trial:
            raise ValueError(f"Persisted candidate receipt differs: {name}")
        synthesis = trial["synthesis"]
        row = {"module_rtl": trial["module_equivalence"], "module_mapped": trial["module_mapped"],
               "core_source": trial["core_source_equivalence"], "core_rtl_to_mapped": trial["core_rtl_to_mapped"],
               "placement_cts": trial["placement_cts"], "physical_signoff": "OPEN",
               "elapsed_seconds": trial["elapsed_seconds"], "errors": trial.get("error"),
               "modules": [edit["module"] for edit in trial["edits"]], "mapped_status": synthesis["status"]}
        if synthesis["status"] == "DIAGNOSTIC":
            source_receipt = read(folder / "results.json")
            if (not unchanged(folder, source_receipt["sta"]["input_sha256"])
                    or sha256(folder / "netlist.v") != synthesis["netlist_sha256"]
                    or sha256(folder / "timing/receipt.json") != synthesis["timing_sha256"]):
                raise ValueError("Candidate mapping/STA binding differs")
            source_hashes = trial["source_reset"]["evidence_sha256"]
            native_timing = read(folder / "timing/receipt.json")
            if not unchanged(folder, source_hashes) or not unchanged(folder / "timing", native_timing["output_sha256"]):
                raise ValueError("Candidate formal or timing input changed")
            for edit in trial["edits"]:
                file = edit["target_file"]
                digest = edit["edit"]["candidate_target_sha256"]
                if not all(sha256(folder / "inputs" / lane / file) == digest for lane in ("original", "technology")):
                    raise ValueError("Candidate edited source differs")
            row.update(area_um2=synthesis["area"]["standard_cell_area_um2"], **summarize_timing(synthesis["timing"]),
                       mapping_seconds=synthesis["seconds"], netlist_sha256=synthesis["netlist_sha256"])
        rows[name] = row

    leaf = read(root / "decoder-leaf/results.json")
    for role, record in leaf["runs"].items():
        if not unchanged(root / "decoder-leaf" / role, record["input_sha256"]):
            raise ValueError("Standalone mapped module evidence differs")
    decoder_row = rows[leaf["experiment_trial"]]
    decoder_row["module_mapped"] = leaf["runs"]["candidate"]["mapped_proof"]
    core_placement = root / "critical-placement"
    physical = {"status": "NOT_RUN"}
    if (core_placement / "results.json").is_file():
        placed = read(core_placement / "results.json")
        physical = {"status": placed["status"], "scope": "Same 10 ns placement/CTS, no sign-off",
                    "metrics": {}, "native_receipt": sha256(core_placement / "results.json")}
        if placed["status"] == "OBSERVED":
            ref = read(place / "results.json")
            files = placed["input_sha256"]
            if files["constraints.sdc"] != ref["input_sha256"]["constraints.sdc"] or not unchanged(
                    core_placement, files | placed["output_sha256"]):
                raise ValueError("Diagnostic placement used a changed SDC/input")
            audit = read(core_placement / "formal_and_timing_audit.json")
            physical.update(status="DIAGNOSTIC", mapped_to_physical=audit["status"],
                            old_state_binding=audit["input_output_binding"], time=placed["process"]["duration_seconds"],
                            auxiliary_violation=audit["extra_timing_violation"], wns_tns=audit["timing_metrics"],
                            metrics={role: {"reference": slack(place / f"repaired_{role}.log")["worst_reported"],
                                            "candidate": slack(core_placement / f"repaired_{role}.log")["worst_reported"]}
                                     for role in ("setup", "hold")})
            rows[frozen["arms"]["critical_path"]]["placement_cts"] = "DIAGNOSTIC"
    arms = {label: {"candidate": candidate, "eda_evaluations": int(candidate in rows and rows[candidate]["mapped_status"] == "DIAGNOSTIC"),
                    "validated_core_source": int(candidate in rows and rows[candidate]["core_source"] == "PASS"),
                    "result": rows.get(candidate)}
            for label, candidate in frozen["arms"].items()}
    arm_a, arm_b = (arms[label]["result"] for label in ("structural", "critical_path"))
    if arm_a and arm_b and arm_a["mapped_status"] == arm_b["mapped_status"] == "DIAGNOSTIC":
        compared = {
            "setup_delta_b_minus_a_ns": arm_b["setup"]["slack_ns"] - arm_a["setup"]["slack_ns"],
            "r2r_setup_delta_b_minus_a_ns": arm_b["register_register_setup"]["slack_ns"] - arm_a["register_register_setup"]["slack_ns"],
            "hold_delta_b_minus_a_ns": arm_b["hold"]["slack_ns"] - arm_a["hold"]["slack_ns"],
            "area_delta_b_minus_a_um2": arm_b["area_um2"] - arm_a["area_um2"],
        }
    else:
        compared = None
    report = {"schema_version": 1, "status": "PARTIAL", "selection": "REFERENCE_RETAINED",
              "baseline": {**base_timing, "area_um2": baseline_record["mapping"]["area"]["standard_cell_area_um2"]},
              "arms": arms, "comparison": compared, "candidates": rows, "diagnostic_placement": physical,
              "standalone_comb_decoder": leaf, "trial_seconds": study["elapsed_seconds"],
              "candidate_counts": dict(Counter(row["mapped_status"] for row in rows.values())),
              "scope": "Mapped system comparisons are diagnostic; full source-to-mapped and physical signoff open.",
              "artifact_sha256": {name: sha256(path) for name, path in {
                  "pool": frozen_file, "timing_provenance": observed_file, "study": final_path,
                  "local_decoder": root / "decoder-leaf/results.json"}.items()}}
    save_json(root / "comparison.json", report)
    print(report["status"], compared, physical["status"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("r1_physical", type=Path)
    parser.add_argument("--pilot", default="pilot-v2")
    args = parser.parse_args()
    root = args.root.resolve()
    run(root, args.baseline.resolve(), args.r1_physical.resolve(), root / args.pilot)

"""Audit matched region studies against recorded provider outcomes and proof stages."""
import argparse
from contextlib import closing
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from statistics import mean

from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_manager import fingerprint
from rtl_engine.optimization import AREA, ARRIVAL, measurement_proven
from rtl_engine.rtl_regions import RegionSchedule

REGION_STUDY_ARMS = ("free", "unique", "guided", "deterministic")
OPERATION_STUDY_ARMS = ("free", "guided", "typed", "deterministic")


def _distribution(values):
    present = [value for value in values if value is not None]
    return {"observed": len(present), "total": sum(present) if present else None,
            "mean": mean(present) if present else None, "values": present}


def summarize(result):
    trials = {trial["name"]: trial for trial in result["trials"]}
    baseline = trials["reference"]["technology_measurement"]
    seen = set()
    rows = []
    for attempt in result["attempts"]:
        call = attempt["model_call"]
        trial = trials.get(attempt["name"], {})
        measure = trial.get("technology_measurement", {})
        signature = attempt.get("structural_sha256")
        unique = (attempt.get("scope_validation") == "PASS" and
                  attempt.get("structural_kind") == "STRUCTURALLY_DIFFERENT" and
                  signature is not None and signature not in seen)
        if unique:
            seen.add(signature)
        metrics = None
        if measurement_proven(measure) and measure["context_sha256"] == baseline["context_sha256"]:
            metrics = {key: measure["metrics"][key] for key in (AREA, ARRIVAL, "technology_cell_count")}
            metrics["area_delta_um2"] = metrics[AREA] - baseline["metrics"][AREA]
            metrics["arrival_delta_ns"] = metrics[ARRIVAL] - baseline["metrics"][ARRIVAL]
        eqy = trial.get("equivalence", {})
        rows.append({
            "candidate": attempt["name"], "outcome": attempt["status"], "origin": attempt.get("candidate_origin"),
            "model_call": call["provider"]["model"] is not None,
            "decision": call.get("decision"), "structured": call.get("structured_valid"),
            "family": attempt.get("transformation_family"),
            "selected_operation": call.get("selected_operation"),
            "abstain_reason": attempt.get("abstain_reason"), "provider_error": attempt.get("provider_error"),
            "expression_diagnostic": attempt.get("expression_diagnostic"),
            "surface": attempt.get("surface_kind", call.get("surface_kind")),
            "structural": attempt.get("structural_kind"), "unique_valid": unique,
            "scope": attempt.get("scope_validation", "NOT_RUN"),
            "lint": trial.get("lint", {}).get("status", "NOT_RUN"),
            "elaboration": trial.get("analysis", {}).get("status", "NOT_RUN"),
            "region_type": trial.get("region_validation", {}).get("status", "NOT_RUN"),
            "eqy_reached": bool(eqy.get("log")), "eqy": eqy.get("status", "NOT_RUN"), "eqy_raw": eqy.get("raw_status"),
            "replay": trial.get("counterexample_replay", {}).get("status", "NOT_RUN"),
            "synthesis": trial.get("synthesis", {}).get("status", "NOT_RUN"),
            "mapped": measure.get("postmap_verification", {}).get("status", "NOT_RUN"),
            "binding": measure.get("artifact_binding", {}).get("status", "NOT_RUN"),
            "within_constraints": trial.get("within_constraints"), "metrics": metrics,
            "provider_seconds": call.get("duration_seconds"), "eda_seconds": attempt.get("eda_seconds"),
            "tokens": call.get("token_usage"), "offered": call["request_evidence"]["offered_region_ids"],
            "region_edit": attempt.get("region_edit"), "candidate_sha256": trial.get("source_sha256"),
        })

    def rate(predicate, eligible=None):
        population = rows if eligible is None else [row for row in rows if eligible(row)]
        return {"n": sum(bool(predicate(row)) for row in population), "N": len(population)}

    def equality(field, value):
        return rate(lambda row: row[field] == value)

    metrics = {
        "propose": equality("decision", "PROPOSE"),
        "abstain": equality("decision", "ABSTAIN"),
        "structured": equality("structured", True),
        "reference_repeat": equality("surface", "REFERENCE_REPEAT"),
        "trivia_only": equality("surface", "TRIVIA_ONLY"),
        "text_changed": equality("surface", "TEXT_CHANGED"),
        "structurally_same": equality("structural", "STRUCTURALLY_SAME"),
        "structurally_different": equality("structural", "STRUCTURALLY_DIFFERENT"),
        "structural_duplicate": equality("structural", "DUPLICATE_STRUCTURE"),
        "unique_valid": equality("unique_valid", True),
        "scope_pass": equality("scope", "PASS"),
        "lint_clean_pass": equality("lint", "PASS"),
        "lint_accepted": rate(lambda row: row["lint"] in {"PASS", "PASS_WITH_WARNINGS"}),
        "elaboration_pass": equality("elaboration", "PASS"),
        "eqy_reached": equality("eqy_reached", True),
        "mapped_pass": equality("mapped", "PASS"),
        "verified_improvement": equality("outcome", "VERIFIED_IMPROVEMENT"),
        "verified_no_improvement": equality("outcome", "VERIFIED_NO_IMPROVEMENT"),
    }
    for status in ("PASS", "FAIL", "UNKNOWN", "TIMEOUT", "ERROR"):
        metrics["eqy_" + status.lower()] = rate(lambda row: row["eqy"] == status,
                                                 lambda row: row["eqy_reached"])
    model = [row for row in rows if row["model_call"]]
    elapsed = datetime.fromisoformat(result["finished_utc"]) - datetime.fromisoformat(result["started_utc"])
    return {
        "status": result["status"], "run_id": result["run_id"], "model_calls": len(model),
        "attempts": rows, "rates": metrics, "elapsed_seconds": elapsed.total_seconds(),
        "reference_eda_seconds": result["reference_eda_seconds"],
        "model_seconds": _distribution(row["provider_seconds"] for row in model),
        "provider_seconds": _distribution(row["provider_seconds"] for row in rows),
        "candidate_eda_seconds": _distribution(row["eda_seconds"] for row in rows),
        "input_tokens": _distribution((row["tokens"] or {}).get("input") for row in model),
        "output_tokens": _distribution((row["tokens"] or {}).get("output") for row in model),
        "selected_trial": result["best"]["name"],
        "baseline": {key: baseline["metrics"][key] for key in (AREA, ARRIVAL)},
    }


def audit(root):
    browser = json.loads((root / "browser-summary.json").read_text())
    study = browser["study"]
    if study not in {"ec05", "ec06", "ec07"} or browser["status"] != "PASS" or browser["errors"] or browser["external"]:
        raise ValueError("Browser acceptance did not complete")
    arms = OPERATION_STUDY_ARMS if study == "ec07" else REGION_STUDY_ARMS
    state = root / "engine/state"
    evidence_count = 0
    results, summaries = {}, {}
    with closing(sqlite3.connect((state / "jobs.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        for arm in arms:
            job = browser["jobs"][arm]
            lifecycle, serialized = db.execute("SELECT status,outcome FROM jobs WHERE id=?", (job["id"],)).fetchone()
            outcome = json.loads(serialized)
            if lifecycle != "COMPLETED" or outcome["result"]["sha256"] != job["sha256"]:
                raise ValueError("Native result is not the browser result")
            job_root = state / "jobs" / job["id"]
            for entry in [outcome["result"], *outcome["artifacts"].values()]:
                path = job_root / entry["path"]
                if sha256(path) != entry["sha256"] or path.stat().st_size != entry["size"]:
                    raise ValueError(f"Artifact changed: {path}")
                evidence_count += 1
            path = job_root / outcome["result"]["path"]
            result = json.loads(path.read_text())
            results[arm] = result
            summaries[arm] = summarize(result)
            summaries[arm].update(result_path=str(path), result_sha256=job["sha256"])

    base = results["free"]
    matched = ("reference", "config_sha256", "measurement_context", "policy", "strategy", "budget", "automation_sha256",
               "tool_executable_sha256", "verification_contract_sha256")
    attempts = base["attempts"]
    for arm in arms:
        result = results[arm]
        if any(base[field] != result[field] for field in matched) or result["config"]["candidates"]:
            raise ValueError(f"Arm {arm} differs from the locked experiment context")
        for selected, original in zip(result["attempts"], attempts, strict=True):
            call = selected["model_call"]
            evidence = call["request_evidence"]
            compare = original["model_call"]
            reference = compare["request_evidence"]
            if evidence["offered_region_ids"] != reference["offered_region_ids"]:
                raise ValueError(f"Arm {arm} differs in offered regions")
            if arm != "deterministic":
                keys = ("model", "deployment_sha256", "completion_token_limit")
                if (any(call["provider"][key] != compare["provider"][key] for key in keys)
                        or evidence["seed"] != reference["seed"]
                        or evidence["edit_base_sha256"] != reference["edit_base_sha256"]):
                    raise ValueError(f"Arm {arm} differs in model controls")
            elif call["provider"]["model"] is not None:
                raise ValueError("Deterministic arm used a model")
    qualification = {}
    if study in {"ec06", "ec07"}:
        lock = root / f"engine/{study}-region-schedule.json"
        schedule = RegionSchedule.from_manifest(json.loads(lock.read_bytes()))
        digest = fingerprint(asdict(schedule))
        if base["reference"]["digest"] != schedule.snapshot_sha256:
            raise ValueError("Comparison ran against a different source snapshot")
        for arm, result in results.items():
            rows = result["attempts"]
            if (len(rows) != len(schedule.region_ids)
                    or any(row["model_call"]["provider"].get("region_schedule_sha256") != digest
                           or row["model_call"]["request_evidence"]["offered_region_ids"] != [region_id]
                           for row, region_id in zip(rows, schedule.region_ids, strict=True))):
                raise ValueError(f"Arm {arm} differs from the locked region schedule")
        control = summaries["deterministic"]["attempts"]
        before = datetime.fromisoformat(results["deterministic"]["finished_utc"])
        if (any(row["eqy"] != row["mapped"] or row["mapped"] != "PASS" or row["binding"] != "PASS"
                for row in control)
                or any(before > datetime.fromisoformat(results[arm]["started_utc"]) for arm in arms[:-1])):
            raise ValueError("All fixed regions must pass independent proof and binding before live generation")
        qualification = {"schedule_file_sha256": sha256(lock), "schedule_sha256": digest,
                         "region_ids": list(schedule.region_ids), "snapshot_sha256": schedule.snapshot_sha256,
                         "qualification_passed": len(control), "qualified_before_model_arms": True}
    typed_choices = []
    if study == "ec07":
        for typed, control, region_id in zip(results["typed"]["attempts"], summaries["deterministic"]["attempts"],
                                             schedule.region_ids, strict=True):
            call = typed["model_call"]
            if call["request_evidence"]["offered_operations"] != {region_id: control["family"]}:
                raise ValueError("Typed arm was not restricted to the eligible operation")
            edit = typed.get("region_edit")
            if not edit:
                continue
            if call.get("selected_operation") != control["family"] or edit != control["region_edit"]:
                raise ValueError("Selected operation did not materialize the bound deterministic edit")
            typed_choices.append({"region_id": region_id, "operation": call["selected_operation"],
                                  "target_sha256": edit["candidate_target_sha256"]})
    target = root / "comparison.json"
    if target.exists():
        raise ValueError("Preserve the prior output and choose fresh evidence")
    save_json(target, {"status": "PASS", "study": study, "matched": list(matched), "budget": base["budget"],
                       "qualification": qualification,
                       "typed_operations_matched_to_control": typed_choices,
                       "rates": "N is all provider attempts, including abstentions, except EQY outcomes use EQY executions",
                       "api_evidence_files": evidence_count, "arms": summaries,
                       "screenshots_sha256": {p.name: sha256(p) for p in sorted(root.glob("*.png"))}})
    print(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    audit(args.evidence.resolve())


if __name__ == "__main__":
    main()

"""Account for matched EC-04 generation outcomes without promoting missing evidence."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from statistics import mean

from rtl_engine.execution import save_json, sha256
from rtl_engine.lint_policy import lint_accepted
from rtl_engine.optimization import ARRIVAL, AREA, measurement_proven

ARMS = ("full", "exact", "line", "region")


def read(path):
    return json.loads(path.read_text())


def stage(trial, name):
    return trial.get(name, {}).get("status", "NOT_RUN")


def summarize(result, protocol):
    trials = {trial["name"]: trial for trial in result["trials"]}
    rows = []
    for attempt in result["attempts"]:
        call = attempt["model_call"]
        trial = trials.get(attempt["name"], {})
        measure = trial.get("technology_measurement", {})
        rows.append({
            "candidate": attempt["name"], "status": attempt["status"],
            "provider_error": call.get("provider_error"), "reason": attempt.get("reason"),
            "structured_valid": call.get("structured_valid"),
            "edit_applied": call.get("edit_applied") if protocol != "full" else None,
            "finish_reason": call.get("finish_reason"), "scope": attempt.get("scope_validation"),
            "lint": stage(trial, "lint"), "lint_admitted": lint_accepted({"status": stage(trial, "lint")}),
            "elaboration": stage(trial, "analysis"), "region_type": stage(trial, "region_validation"),
            "eqy_started": bool(trial.get("equivalence", {}).get("log")),
            "eqy": stage(trial, "equivalence"), "replay": stage(trial, "counterexample_replay"),
            "synthesis": stage(trial, "synthesis"), "technology": stage(trial, "technology_measurement"),
            "mapped_proof": measure.get("postmap_verification", {}).get("status", "NOT_RUN"),
            "binding": measure.get("artifact_binding", {}).get("status", "NOT_RUN"),
            "metrics": {key: measure["metrics"][key] for key in (AREA, ARRIVAL, "technology_cell_count")}
                       if measurement_proven(measure) else None,
            "within_constraints": trial.get("within_constraints"),
            "selected": (result.get("best") or {}).get("name") == attempt["name"],
            "model_seconds": call.get("duration_seconds"), "tokens": call.get("token_usage"),
            "source_sha256": trial.get("source_sha256"), "target_sha256": attempt.get("target_sha256"),
            "region_edit": attempt.get("region_edit"), "request": call.get("request_evidence"),
        })

    def count(predicate, base=None):
        population = rows if base is None else [row for row in rows if base(row)]
        return {"n": sum(bool(predicate(row)) for row in population), "N": len(population)}

    lint_ran = lambda row: row["lint"] not in {"NOT_RUN", "SKIPPED"}
    metrics = {
        "structured_response": count(lambda row: row["structured_valid"] is True),
        "edit_application": count(lambda row: row["edit_applied"] is True) if protocol != "full" else None,
        "scope_pass": count(lambda row: row["scope"] == "PASS"),
        "lint_reached": count(lint_ran),
        "lint_clean_pass": count(lambda row: row["lint"] == "PASS", lint_ran),
        "lint_admitted": count(lambda row: row["lint_admitted"], lint_ran),
        "elaboration_pass": count(lambda row: row["elaboration"] == "PASS"),
        "eqy_reached": count(lambda row: row["eqy_started"]),
        "eqy_pass": count(lambda row: row["eqy"] == "PASS", lambda row: row["eqy_started"]),
        "mapped_proof_pass": count(lambda row: row["mapped_proof"] == "PASS"),
        "verified_improvement": count(lambda row: row["status"] == "VERIFIED_IMPROVEMENT"),
        "duplicate": count(lambda row: row["status"] == "DUPLICATE"),
        "timeout": count(lambda row: row["status"] == "TIMEOUT"),
    }

    def observed(values):
        numbers = [value for value in values if value is not None]
        return {"count": len(numbers), "mean": mean(numbers) if numbers else None, "values": numbers}

    elapsed = datetime.fromisoformat(result["finished_utc"]) - datetime.fromisoformat(result["started_utc"])
    return {"run_id": result["run_id"], "status": result["status"], "elapsed_seconds": elapsed.total_seconds(),
            "model_calls": len(rows), "metrics": metrics, "attempts": rows, "best": result["best"]["name"],
            "model_duration_seconds": observed(row["model_seconds"] for row in rows),
            "input_tokens": observed((row["tokens"] or {}).get("input") for row in rows),
            "output_tokens": observed((row["tokens"] or {}).get("output") for row in rows)}


def audit(root):
    browser = read(root / "browser-summary.json")
    if browser["status"] != "PASS" or browser["external"] or browser["errors"]:
        raise ValueError("Browser result is incomplete")
    results, summaries = {}, {}
    files = 0
    state = root / "engine/state"
    with closing(sqlite3.connect((state / "jobs.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        for arm in ARMS:
            job = browser["jobs"][arm]
            job_root = state / "jobs" / job["id"]
            lifecycle, serialized = db.execute("SELECT status,outcome FROM jobs WHERE id=?", (job["id"],)).fetchone()
            outcome = json.loads(serialized)
            if lifecycle != "COMPLETED" or outcome["result"]["sha256"] != job["sha256"]:
                raise ValueError("Unbound browser result")
            for record in [outcome["result"], *outcome["artifacts"].values()]:
                path = job_root / record["path"]
                if path.stat().st_size != record["size"] or sha256(path) != record["sha256"]:
                    raise ValueError(f"Artifact changed: {path}")
                files += 1
            result_path = job_root / outcome["result"]["path"]
            results[arm] = read(result_path)
            summaries[arm] = summarize(results[arm], arm)
            summaries[arm]["result_path"] = str(result_path)
            summaries[arm]["result_sha256"] = job["sha256"]
    comparable = ("reference", "automation_sha256", "measurement_context", "tool_executable_sha256",
                  "config_sha256", "policy", "budget", "strategy")
    anchor = results["full"]
    # Tool locations are machine-wide; any optional preparation may add its own receipt outside this ledger.
    for arm in ARMS:
        result = results[arm]
        if any(result[field] != anchor[field] for field in comparable):
            raise ValueError(f"Incompatible matched contexts: {arm}")
        for attempt, baseline in zip(result["attempts"], anchor["attempts"], strict=True):
            model, baseline_model = attempt["model_call"], baseline["model_call"]
            controls = ("location", "model", "deployment_sha256", "completion_token_limit")
            if (any(model["provider"][key] != baseline_model["provider"][key] for key in controls)
                    or model["request_evidence"]["seed"] != baseline_model["request_evidence"]["seed"]
                    or model["request_evidence"]["edit_base_sha256"] != anchor["reference"]["file_sha256"][anchor["target_file"]]):
                raise ValueError(f"Incompatible model controls: {arm}")
    report = {"status": "PASS", "matched_fields": list(comparable), "api_files_verified": files,
              "screenshots_sha256": {path.name: sha256(path) for path in sorted(root.glob("*.png"))},
              "rates": "N is model calls except lint clean/admitted uses lint executions and EQY PASS uses EQY executions",
              "reference_snapshot_sha256": anchor["reference"]["digest"], "budget": anchor["budget"],
              "arms": summaries}
    save_json(root / "comparison.json", report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    audit(args.evidence.resolve())


if __name__ == "__main__":
    main()

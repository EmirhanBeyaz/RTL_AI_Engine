"""Extract bound EC-03 candidate accounting from completed native results."""
import argparse
from datetime import datetime
import difflib
import json
from pathlib import Path

from rtl_engine.execution import save_json, sha256
from rtl_engine.lint_policy import lint_accepted
from rtl_engine.optimization import AREA, ARRIVAL, measurement_proven


def read(path):
    return json.loads(Path(path).read_text())


def classify(attempt, trial):
    status = attempt["status"]
    trial = trial or {}
    if status == "PROVIDER_ERROR":
        code = attempt.get("provider_error", "PROVIDER_ERROR")
        return ("Invalid response" if code == "INVALID_RESPONSE" or code.startswith(("EDIT_", "INVALID_EDITS"))
                else "Model/provider failure"), code
    if status == "INVALID_CANDIDATE":
        reason = attempt.get("reason", "")
        scope = reason.startswith(("Target file", "Candidate must", "Unsupported syntax", "Tool-directed"))
        return ("Scope violation" if scope else "Invalid RTL"), reason
    if status == "DUPLICATE":
        return "Duplicate candidate", attempt.get("duplicate_of")
    if status == "VERIFIED_IMPROVEMENT":
        return "Verified improvement", None
    if status == "VERIFIED_NO_IMPROVEMENT":
        if not trial.get("within_constraints"):
            return "Constraint violation", trial.get("technology_measurement", {}).get("constraint_violations")
        return "Verified no improvement", "Objective did not strictly improve"
    if trial.get("lint") and not lint_accepted(trial["lint"]):
        return "Lint failure", trial["lint"]["status"]
    if trial.get("analysis") and trial["analysis"]["status"] != "PASS":
        return "Elaboration failure", trial["analysis"]["status"]
    if proof := trial.get("equivalence"):
        if proof.get("reason") == "Port interfaces differ":
            return "Scope violation", proof["reason"]
        if proof["status"] != "PASS":
            return "Formal " + proof["status"], proof.get("reason")
    for stage in ("synthesis", "technology_measurement"):
        if trial.get(stage) and trial[stage]["status"] != "PASS":
            return "Measurement failure", stage + " " + trial[stage]["status"]
    if status == "TIMEOUT" and attempt.get("model_call", {}).get("status") == "TIMEOUT":
        return "Model timeout", None
    return status, attempt.get("reason")


def mapped_signature(result, trial):
    measured = trial.get("technology_measurement", {})
    if not measurement_proven(measured):
        return None
    prefix = f"trials/{trial['name']}/technology/"
    directory = Path(result["run_directory"])
    files = {name: directory / (prefix + name) for name in ("netlist.v", "netlist.json")}
    sealed = measured["postmap_verification"]["artifact_sha256"]
    if any(sha256(path) != sealed[prefix + name] for name, path in files.items()):
        raise ValueError("Mapped representation changed after proof")
    module = read(files["netlist.json"])["modules"][result["top"]]
    if module.get("memories") or module.get("processes"):
        raise ValueError("Unexpected unmapped logic")
    # Keep the recorded names and bit IDs, dropping metadata such as source paths.
    cells = {name: {key: data.get(key) for key in ("type", "parameters", "connections", "port_directions")}
             for name, data in module["cells"].items()}
    return {"verilog_sha256": sealed[prefix + "netlist.v"], "ports": module["ports"], "cells": cells}


def changed_lines(result, reference, trial):
    destination = result["target_file"]
    directory = Path(result["run_directory"])
    sources = []
    for snapshot in (reference, trial):
        path = directory / snapshot["snapshot"] / destination
        if sha256(path) != snapshot["source_manifest"]["file_sha256"][destination]:
            raise ValueError("Target source differs from the recorded snapshot")
        sources.append(path.read_text().splitlines())
    diff = difflib.SequenceMatcher(None, *sources, autojunk=False)
    return [{"operation": tag, "reference_lines": [start + 1, end] if start < end else [],
             "candidate_lines": [left + 1, right] if left < right else []}
            for tag, start, end, left, right in diff.get_opcodes()
            if tag != "equal"]


def trial_metrics(trial):
    technology = trial.get("technology_measurement", {})
    metrics = technology.get("metrics", {}) if measurement_proven(technology) else {}
    return {"generic_cells": trial.get("synthesis", {}).get("metrics", {}).get("cell_count"),
            "mapped_cells": metrics.get("technology_cell_count"), "area_um2": metrics.get(AREA),
            "arrival_ns": metrics.get(ARRIVAL), "setup_slack_ns": metrics.get("worst_slack_ns"),
            "hold_slack_ns": metrics.get("hold_worst_slack_ns")}


def experiment(path):
    result = read(path)
    reference, *candidates = result["trials"]
    indexed = {trial["name"]: trial for trial in candidates}
    reference_signature = mapped_signature(result, reference)
    attempts = []
    for attempt in result["attempts"]:
        trial = indexed.get(attempt["name"], {})
        category, detail = classify(attempt, trial)
        signature = mapped_signature(result, trial)
        structure = None
        if signature and reference_signature:
            structure = {"verilog_bytes_equal": signature["verilog_sha256"] == reference_signature["verilog_sha256"],
                         "ports_and_cells_equal_with_recorded_names_and_bit_ids": all(
                             signature[key] == reference_signature[key] for key in ("ports", "cells"))}
        proof = trial.get("equivalence", {})
        log = proof.get("log")
        if log and proof["status"] in {"PASS", "FAIL"}:
            code = 0 if proof["status"] == "PASS" else 2
            if f'DONE ({proof["status"]}, rc={code})' not in Path(log).read_text():
                raise ValueError("Candidate verdict lacks matching EQY termination")
        attempts.append({"name": attempt["name"], "status": attempt["status"], "category": category, "detail": detail,
                         "snapshot_sha256": trial.get("source_sha256"), "target_sha256": attempt.get("target_sha256"),
                         "model_call": attempt.get("model_call"), "review": attempt.get("review"),
                         "feedback_context": attempt.get("feedback_context"), "total_attempt_seconds": attempt.get("duration_seconds"),
                         "stages": {stage: {key: trial[stage].get(key) for key in ("status", "duration_seconds", "log")}
                                    for stage in ("lint", "analysis", "equivalence", "synthesis", "technology_measurement")
                                    if stage in trial},
                         "replay": trial.get("counterexample_replay"), "metrics": trial_metrics(trial),
                         "within_constraints": trial.get("within_constraints"), "eligibility": trial.get("eligible"),
                         "selected": (result.get("best") or {}).get("name") == attempt["name"],
                         "mapped_representation": structure,
                         "changed_line_ranges": changed_lines(result, reference, trial) if trial else []})
    elapsed = (datetime.fromisoformat(result["finished_utc"]) - datetime.fromisoformat(result["started_utc"])).total_seconds()
    return {"result_path": str(path), "result_sha256": sha256(path), "run_id": result["run_id"], "status": result["status"],
            "total_run_seconds": elapsed,
            "reference_sha256": reference["source_sha256"], "reference_metrics": trial_metrics(reference),
            "model_call_count": sum(bool(a["model_call"] and a["model_call"]["provider"]["model"]) + bool(a["review"])
                                    for a in attempts),
            "strategy": result["strategy"], "policy": result["policy"], "budget": result["budget"],
            "model_routing": result.get("model_routing"), "measurement_context": result["measurement_context"],
            "best": result["best"]["name"], "attempts": attempts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", type=Path, help="EC-03 browser evidence directory")
    parser.add_argument("--pilot", type=Path, required=True, help="Native full-module pilot result")
    parser.add_argument("--baseline", type=Path, required=True, help="Native file-based decoder optimization result")
    args = parser.parse_args()
    root = args.browser.resolve()
    browser = read(root / "browser-summary.json")
    reports = {"full_module_pilot": experiment(args.pilot)}
    for name, job in browser["records"].items():
        path = root / "engine/state/jobs" / job["id"] / "runs" / job["run_id"] / "results.json"
        reports[name] = experiment(path)
        if reports[name]["result_sha256"] != job["result_sha256"]:
            raise ValueError("Browser native result differs from disk")
    a, b = (reports["replay_control"], None) if "replay_control" in reports else (
        reports["independent"], reports["evidence"])
    fields = ("reference_sha256", "model_routing", "policy", "budget", "measurement_context")
    if b and any(a[field] != b[field] for field in fields):
        raise ValueError("EC-03 arms used incompatible experimental contexts")
    engineering = experiment(args.baseline)
    if any(a[field] != engineering[field] for field in ("reference_sha256", "policy", "measurement_context")):
        raise ValueError("File baseline is not comparable")
    output = root / "experiment-accounting.json"
    if output.exists():
        raise ValueError("Accounting already exists; preserve the previous record")
    save_json(output, {"comparable_pair": list(fields) if b else None, "runs": reports, "separate_file_baseline": engineering})
    print(output)


if __name__ == "__main__":
    main()

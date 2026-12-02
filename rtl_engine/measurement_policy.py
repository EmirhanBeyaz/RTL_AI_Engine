"""Shared measurement attachment and deterministic area selection, not a new search algorithm."""
from .execution import save_json
from .technology_measurement import candidate_better, delta, fingerprint


def enabled(config):
    return getattr(config, "measurement", None) is not None


def attach(runner, trial, snapshot):
    if not enabled(runner.config):
        return
    if (trial["analysis"]["status"] != "PASS" or
            (trial["name"] != "reference" and trial.get("equivalence", {}).get("status") != "PASS") or
            trial["synthesis"]["status"] in {"ERROR", "TIMEOUT", "SKIPPED"}):
        trial["technology_measurement"] = {"status": "SKIPPED", "reason": "Analysis/formal/synthesis prerequisites not satisfied"}
        trial["eligible"] = False
        return
    measured = runner.measure_technology(trial["name"], snapshot, trial["analysis"]["ports"])
    trial["technology_measurement"] = measured
    trial["eligible"] = measured["status"] == "PASS" and measured["feasible"]


def complete(report, runner, snapshots):
    if not enabled(runner.config):
        return
    report.update(schema_version=6, optimization_success=False, best=None,
                  strategy={"name": "static_candidate_list", "selection": "minimum_area_subject_to_declared_timing_limits"},
                  measurement=runner.config.measurement.as_dict(),
                  metrics_scope="standard-cell area and post-synthesis STA without parasitics; power NOT_RUN")
    report["measurement_inputs_unchanged"] = runner.config.measurement.unchanged()
    if not hasattr(runner, "_technology_backend"):
        return
    backend = runner.technology_backend()
    report["measurement_inputs_unchanged"] = backend.unchanged()
    if not report["measurement_inputs_unchanged"]:
        return
    context = backend.context()
    report["measurement_context"] = context
    if report.get("comparison_context"):
        report["comparison_context"].update(measurement_schema=6, metric="standard_cell_area_um2", measurement=context)
    else:
        report["comparison_context"] = {"measurement_schema": 6, "metric": "standard_cell_area_um2", "measurement": context,
                                         "reference": snapshots["reference"].digest, "top": runner.config.top,
                                         "parameters": runner.config.parameters, "proof_context": getattr(runner.config, "proof_context", None),
                                         "source_read_recipe": runner.read_source(snapshots["reference"]),
                                         "tools": {n: t.get("version") for n, t in report.get("tools", {}).items() if isinstance(t, dict)}}
    report["comparison_key"] = fingerprint(report["comparison_context"])
    reference = report["trials"][0]
    measured = reference.get("technology_measurement", {})
    if measured.get("status") != "PASS":
        return
    selected = reference
    for trial in report["trials"][1:]:
        candidate = trial.get("technology_measurement", {})
        if candidate.get("status") == "PASS":
            trial["measurement_delta"] = delta(measured, candidate)
            if trial.get("equivalence", {}).get("status") == "PASS" and candidate_better(candidate, selected["technology_measurement"]):
                selected = trial
    metrics = selected["technology_measurement"]["metrics"]
    report["best"] = {"name": selected["name"], "role": "reference_baseline" if selected is reference else "formally_proven_candidate",
                      "snapshot": snapshots[selected["name"]].prefix,
                      "cell_count": selected["synthesis"].get("metrics", {}).get("cell_count"),
                      "metric": "standard_cell_area_um2", **metrics, "feasible": selected["technology_measurement"]["feasible"]}
    report["optimization_success"] = selected is not reference
    save_json(runner.directory / "best_source_set.json", {"name": selected["name"], **snapshots[selected["name"]].as_dict()})


def completed(trial):
    return trial.get("technology_measurement", {}).get("status") == "PASS"


def report_lines(report):
    if "measurement" not in report:
        return []
    lines = ["", "## Technology mapping and post-synthesis STA", "",
             "Area is standard-cell area (um2), not chip area. No parasitics, post-route/sign-off or power result.", "",
             "Delay is maximum reported data arrival including SDC input delay. Worst slack/hold and the full path report are recorded separately.", "",
             "| Design | Measurement | Post-map proof | Area um2 | Arrival ns | Setup slack ns | Hold slack ns | Feasible |",
             "|---|---|---|---:|---:|---:|---:|---|"]
    for trial in report["trials"]:
        measure = trial.get("technology_measurement", {})
        metrics = measure.get("metrics", {})
        lines.append(f"| {trial['name']} | {measure.get('status','SKIPPED')} | {measure.get('postmap_verification',{}).get('status','SKIPPED')} | {metrics.get('standard_cell_area_um2','—')} | "
                     f"{metrics.get('delay_ns','—')} | {metrics.get('worst_slack_ns','—')} | {metrics.get('hold_worst_slack_ns','—')} | {measure.get('feasible',False)} |")
        if measure.get("status") == "PASS":
            lines.append(f"[Mapping {trial['name']}](trials/{trial['name']}/technology/mapping.log), [STA](trials/{trial['name']}/technology/sta.log)")
        if measure.get('postmap_verification',{}).get('status')!='SKIPPED' and 'postmap_verification' in measure:
            lines.append(f"[Post-map proof {trial['name']}](trials/{trial['name']}/technology/postmap/results.json)")
        if trial.get("measurement_delta"):
            lines.append(f"Delta {trial['name']}: `{trial['measurement_delta']}`")
    lines.extend(["", f"Optimization success: {report.get('optimization_success',False)}. Valid but worse/infeasible candidates do not replace the reference."])
    return lines

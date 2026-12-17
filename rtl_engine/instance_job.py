"""Run an approved native instance edit through the product's strict EDA gates."""
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import time
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from .configuration import source_set
from .eda_runner import EDARunner
from .execution import ExecutionBudget, ExecutionStopped, execution_budget, save_json, sha256
from .experiment_manager import fingerprint
from .instance_optimization import SCHEMA, preview, specialize
from .objectives import decide
from .optimization import _evaluate, _objective_observation, _trial, _write_report
from .project_export import export_project, portable_identifiers, verify_export
from .source_snapshot import create_snapshot

BUNDLE_LIMIT = 16 * 1024 * 1024


def reference_context(config):
    source = config.reference
    return fingerprint({"top": config.top, "frontend": config.frontend, "parameters": config.parameters,
                        "files": source.files, "dependencies": source.dependencies,
                        "includes": source.include_dirs, "defines": source.defines})


def read_bundle(path, config):
    with path.open("rb") as source:
        raw = source.read(BUNDLE_LIMIT + 1)
    if len(raw) > BUNDLE_LIMIT:
        raise ValueError("INSTANCE_BUNDLE_LIMIT")
    bundle = json.loads(raw)
    if (not isinstance(bundle, dict) or set(bundle) != {
            "schema", "reference", "catalog", "operations", "variants", "parameters", "reference_context_sha256"}
            or bundle["schema"] != SCHEMA or not isinstance(bundle["catalog"], dict)
            or bundle["catalog"]["top"] != config.top or bundle["catalog"]["schema"] != SCHEMA
            or bundle["parameters"] != config.parameters
            or bundle["reference_context_sha256"] != reference_context(config)
            or not isinstance(bundle["operations"], dict)
            or not 1 <= len(bundle["operations"]) <= 32
            or bundle["catalog"]["design_sha256"] != fingerprint(bundle["reference"])
            or set(bundle["operations"]) != set(bundle["variants"])):
        raise ValueError("INVALID_INSTANCE_BUNDLE")
    hashes = {member.relative_path: sha256(member.path) for member in config.reference.members}
    if bundle["catalog"]["sources"] != hashes:
        raise ValueError("STALE_INSTANCE_SOURCE")
    return bundle


def bound_preview(profile, bundle, request):
    plan = preview(bundle["catalog"], bundle["operations"], request)
    return {**plan, "profile": profile.name, "profile_sha256": profile.digest,
            "parameters": profile.parameters,
            "preview_sha256": fingerprint([profile.digest, request, plan])}


class InstanceRunner(EDARunner):
    # Generated Verilog is already elaborated at the operator's sealed parameter values.
    def parameters_for(self, snapshot):
        return {} if snapshot is not None and snapshot.prefix == "inputs/candidate" else self.config.parameters

    def equivalent(self, name, reference, candidate, *, top_ports=None):
        ports = json.loads((self.directory / "trials/reference/analysis.json").read_text())["modules"][self.config.top]["ports"]
        return super().equivalent(name, reference, candidate, top_ports=ports)


def _stage(root, name):
    temporary = root / "progress.tmp"
    save_json(temporary, {"stage": name})
    temporary.replace(root / "progress.json")


def _materialize(runner, bundle, request):
    native, impact = specialize(bundle["reference"], bundle["catalog"], bundle["operations"], bundle["variants"], request)
    portable, names = portable_identifiers(native, runner.config.top)
    directory = runner.directory
    save_json(directory / "instance-impact.json", impact)
    save_json(directory / "export-identifiers.json", names)
    save_json(directory / "specialized.json", portable)
    (directory / "materialize.ys").write_text(
        f"read_json specialized.json\nhierarchy -check -top {runner.config.top}\ncheck -assert\n"
        "techmap\nsplitnets\nopt_clean -purge\nwrite_verilog -noattr specialized.v\n")
    command = runner.command(["yosys", "-Q", "-T", "-s", "materialize.ys"], "materialize.log")
    if command["status"] == "TIMEOUT":
        raise ExecutionStopped("TIMEOUT")
    if command["status"] != "PASS":
        raise ValueError(command.get("error_code", "INSTANCE_MATERIALIZATION_ERROR"))
    return source_set({"root": str(directory), "files": ["specialized.v"]}, directory)


def _export(runner, snapshot, accepted, label="design", *, notices=()):
    folder = runner.directory / (label + "-source-export")
    config = replace(runner.config, parameters=runner.parameters_for(snapshot))
    binding = export_project(config, snapshot.sources, folder)
    if binding["snapshot_sha256"] != snapshot.digest:
        raise ValueError("EXPORT_SNAPSHOT_CHANGED")
    reimport = verify_export(folder, runner.directory / (label + "-reimport"), env=runner.env)
    if reimport["status"] == "TIMEOUT":
        raise ExecutionStopped("TIMEOUT")
    if reimport["status"] != "PASS":
        raise ValueError("EXPORT_REIMPORT_FAILED")
    notice_hashes = {}
    for name, source, digest in notices:
        destination = folder / "notices" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("EXPORT_LICENSE_CHANGED")
        destination.write_bytes(data)
        notice_hashes[name] = digest
    if notice_hashes:
        save_json(folder / "license-inventory.json", notice_hashes)
    path = runner.directory / (label + "-export.zip")
    with ZipFile(path, "x", ZIP_DEFLATED) as packed:
        for file in sorted(folder.rglob("*")):
            if file.is_file():
                packed.write(file, file.relative_to(folder))
    return {"path": path.name, "sha256": sha256(path), "reimport": reimport["status"],
            "snapshot_sha256": snapshot.digest, "selection_accepted": accepted,
            "parameters_at_elaboration": runner.config.parameters,
            **({"license_files": notice_hashes} if notice_hashes else {})}


def run_instance_job(config, policy, limits, bundle, impact, request, store, root, budget, env, current):
    job_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex
    directory = root / "runs" / job_id
    directory.mkdir(parents=True)
    path = directory / "results.json"
    runner = InstanceRunner(config, directory, env=env)
    report = {"schema_version": 1, "kind": "instance_optimization", "run_id": job_id, "name": config.name, "top": config.top,
              "result_path": str(path), "run_directory": str(directory), "started_utc": datetime.now(timezone.utc).isoformat(),
              "status": "RUNNING", "best": None, "trials": [], "optimization_success": False,
              "instance_preview": impact, "provider": {"provider": "bound_native_operations", "location": "LOCAL"},
              "policy": policy.describe(), "formal_scope": "Combinational whole-design top ports, binary inputs, sealed parameters",
              "metrics_scope": "Whole-design mapped area and post-synthesis STA"}
    _write_report(path, report)
    store.begin(report)
    snapshots = {}
    try:
        _stage(root, "materialize")
        budget.check()
        reference = snapshots["reference"] = create_snapshot(config.reference, directory, "reference")
        if reference.file_hashes != bundle["catalog"]["sources"] or not current():
            raise ValueError("STALE_INSTANCE_SOURCE")
        candidate = _materialize(runner, bundle, request)
        snapshots["candidate"] = create_snapshot(candidate, directory, "candidate")
        if runner.check_top_parameters(reference)["status"] not in {"PASS", "NOT_RUN"}:
            raise ValueError("INCOMPATIBLE_INSTANCE_PARAMETERS")
        _stage(root, "reference")
        baseline = _trial("reference", reference, [])
        report["trials"].append(baseline)
        baseline["status"] = _evaluate(runner, reference, reference, baseline, baseline)
        if baseline["status"] != "PASS":
            if baseline["status"] == "TIMEOUT":
                raise ExecutionStopped("TIMEOUT")
            raise ValueError("INSTANCE_REFERENCE_UNVERIFIED")
        _stage(root, "candidate_verification")
        candidate = _trial("candidate", snapshots["candidate"], ["specialized.v"])
        candidate["verification_binding"] = {"reference_sha256": reference.digest,
                                              "candidate_sha256": snapshots["candidate"].digest,
                                              "preview_sha256": impact["preview_sha256"]}
        report["trials"].append(candidate)
        candidate_budget = ExecutionBudget(min(budget.deadline, time.monotonic() + limits.candidate_seconds), budget.cancel)
        with execution_budget(candidate_budget):
            candidate["status"] = _evaluate(runner, reference, snapshots["candidate"], baseline, candidate)
        report["eda_evaluations"] = 1
        if candidate["status"] == "TIMEOUT":
            raise ExecutionStopped("TIMEOUT")
        budget.check()
        _stage(root, "selection")
        decision = decide(policy, _objective_observation(policy, baseline), [_objective_observation(policy, candidate)])
        report["objective_result"] = decision
        selected = decision["selected"]
        _stage(root, "export_reimport")
        exported = _export(runner, snapshots[selected or "reference"], selected is not None)
        alternative = (_export(runner, snapshots["candidate"], False, "verified-candidate")
                       if selected != "candidate" and candidate["status"] == "PASS" else None)
        budget.check()
        if not current() or not all(s.unchanged(directory) for s in snapshots.values()) or not runner.technology_backend().unchanged():
            raise ValueError("INSTANCE_INPUTS_CHANGED")
        report.update(status=decision["status"], optimization_success=selected == "candidate", export=exported,
                      best=None if selected is None else {"name": selected, "snapshot": snapshots[selected].prefix})
        if alternative:
            report["candidate_export"] = alternative
    except ExecutionStopped as error:
        report.update(status=error.status, reason=error.status)
    except (OSError, ValueError, KeyError, TypeError) as error:
        report.update(status="ERROR", reason=str(error))
    if report["status"] in {"CANCELLED", "TIMEOUT", "ERROR"} and "objective_result" in report:
        report["objective_result"].update(selected=None, status=report["status"])
        for item in report["objective_result"]["observations"]:
            item.update(fully_accepted=False, decision=report["status"])
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    _write_report(path, report)
    store.finish(report)
    return report

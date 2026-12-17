"""Trusted API profiles, existing EDA entry points and job-owned artifacts."""
from dataclasses import dataclass, replace
import difflib
import hashlib
import json
from pathlib import Path
import re
from threading import Event
import time

from .candidate_providers import DeterministicRegionProvider, FileProvider, Location, ProviderError
from .configuration import load_config, relative_path, source_set
from .design_inspection import inspect_design
from .eda_runner import EDARunner, PROJECT, tool_environment
from .execution import DiskReserve, DiskReserveError, ExecutionBudget, ExecutionStopped, execution_budget, native_memory_limit, save_json, sha256
from .experiment_manager import evaluate, fingerprint
from .instance_job import _export, _stage, bound_preview, read_bundle, run_instance_job
from .source_snapshot import SourceSnapshot
from .model_routes import load_model_routes
from .objectives import CONSTRAINTS, METRICS, ObjectivePlan, metric_value
from .local_model import ManagedLlama, pinned_file
from .provider_policy import ProviderChain, ProviderLimits, UsageLedger, capabilities
from .optimization import (
    ARRIVAL, AREA, ConstrainedMinimum, IndependentProposals, Limits, RefineFromEvidence, optimize,
)

NAME = re.compile(r"[A-Za-z0-9_-]{1,80}")
OPERATIONS = {"inspect", "evaluate", "optimize", "optimize_instance"}
ARTIFACT_LIMIT = 16 * 1024 * 1024
DIFF_INPUT_LIMIT = 128 * 1024
STRATEGIES = {strategy.name: strategy for strategy in (IndependentProposals, RefineFromEvidence)}


@dataclass(frozen=True)
class JobProfile:
    name: str
    manifest: Path
    routes_path: Path | None
    target: str | None
    operations: tuple[str, ...]
    limits: Limits
    policy: ConstrainedMinimum | ObjectivePlan
    inputs: dict
    digest: str
    remote: bool
    top: str
    parameters: dict
    routing: dict | None
    replay_control: str | None
    strategy: str
    allow_objective_override: bool
    instance_bundle: Path | None = None
    inspection_receipt: Path | None = None
    imported: bool = False
    display_name: str | None = None

    def unchanged(self):
        return all(path.is_file() and sha256(path) == digest for path, digest in self.inputs.items())


def _control_provider(config, target, name):
    if not any(candidate.name == name and candidate.expected_equivalence == "FAIL"
               for candidate in config.candidates):
        raise ValueError("Replay control must name a manifest candidate with expected equivalence FAIL")
    files = FileProvider.from_config(config, target)
    return FileProvider(item for item in files.candidates if item[0] == name)


def _profile(name, spec, base):
    fields = {"manifest", "model_routes", "target_file", "operations", "timeout_seconds",
              "max_candidates", "candidate_seconds", "objective", "max_area_um2", "replay_control", "strategy",
              "objective_policy", "allow_objective_override", "max_eda_evaluations", "instance_bundle", "inspection_receipt"}
    if not NAME.fullmatch(name) or not isinstance(spec, dict) or set(spec) - fields:
        raise ValueError("Invalid API profile name or fields")
    operations = spec.get("operations")
    if (not isinstance(operations, list) or not operations or any(type(op) is not str for op in operations)
            or len(operations) != len(set(operations)) or set(operations) - OPERATIONS):
        raise ValueError("API profile requires unique supported operations")
    if not isinstance(spec.get("manifest"), str) or ("model_routes" in spec and not isinstance(spec["model_routes"], str)):
        raise ValueError("API profile requires operator-owned manifest paths")
    manifest = (base / spec["manifest"]).resolve(strict=True)
    routes_path = (base / spec["model_routes"]).resolve(strict=True) if "model_routes" in spec else None
    paths = (manifest, routes_path) if routes_path else (manifest,)
    inputs = {path: sha256(path) for path in paths}
    receipt = None
    if "inspection_receipt" in spec:
        locked = spec["inspection_receipt"]
        if ("inspect" not in operations or not isinstance(locked, dict) or set(locked) != {"path", "sha256"}
                or not isinstance(locked["path"], str)):
            raise ValueError("Inspection receipt requires an operator-bound path and SHA")
        receipt = (base / locked["path"]).resolve(strict=True)
        if receipt.stat().st_size > 65536 or sha256(receipt) != locked["sha256"]:
            raise ValueError("Inspection receipt differs from its digest")
        inputs[receipt] = locked["sha256"]
    config = load_config(manifest, allow_empty_candidates="evaluate" not in operations)
    if receipt:
        source_hashes = {member.relative_path: sha256(member.path) for member in config.reference.members}
        if json.loads(receipt.read_bytes()).get("source_sha256") != source_hashes:
            raise ValueError("Inspection receipt refers to a different source snapshot")
        inputs.update({member.path: source_hashes[member.relative_path] for member in config.reference.members})
    instance_bundle = None
    if "optimize_instance" in operations:
        if (not isinstance(spec.get("instance_bundle"), str) or not config.measurement
                or "objective_policy" not in spec or "optimize" in operations):
            raise ValueError("Instance optimization needs a bound bundle and objective profile")
        instance_bundle = (base / spec["instance_bundle"]).resolve(strict=True)
        inputs[instance_bundle] = sha256(instance_bundle)
        read_bundle(instance_bundle, config)
        for member in config.reference.members:
            inputs[member.path] = sha256(member.path)
        for file in (config.measurement.technology_path, config.measurement.liberty, config.measurement.sdc):
            inputs[file] = sha256(file)
    elif "instance_bundle" in spec:
        raise ValueError("Instance bundle requires the optimize_instance operation")
    target = relative_path(spec["target_file"], "target_file") if "target_file" in spec else None
    if target is not None and target not in config.reference.files:
        raise ValueError("API profile target must be a compiled reference file")
    remote = False
    routing = None
    control = spec.get("replay_control")
    if "replay_control" in spec and (type(control) is not str or not NAME.fullmatch(control)):
        raise ValueError("Invalid replay control name")
    if "optimize" in operations:
        if target is None or config.measurement is None:
            raise ValueError("Optimize profile requires a target file and technology measurement")
        if routes_path:
            generator, routes = load_model_routes(routes_path)
            for _, configured_provider, _ in getattr(generator, "configured_providers", {}).values():
                if asset := getattr(configured_provider, "configuration_path", None):
                    inputs[asset] = sha256(asset)
            configured = routes.describe(generator, True)
            remote = configured["mode"] != "LOCAL"
            if control:
                if isinstance(generator, ProviderChain) and not routes.orchestration:
                    raise ValueError("Replay control is supported by the original local demo routes")
                if remote or routes.repair is None:
                    raise ValueError("Replay control requires explicit LOCAL repair and LOCAL model routes")
                fixture = _control_provider(config, target, control)
                control_path = fixture.candidates[0][2]
                generator = routes.with_replay_control(generator, fixture)
                inputs[control_path] = sha256(control_path)
            routing = routes.describe(generator, True)
            for role, provider in (("generate", generator), ("repair", routes.repair or generator),
                                   ("review", routes.reviewer)):
                if provider is not None and role in routing["roles"]:
                    # Remote paths and credentials stay in the server. Report only local connection coordinates.
                    port = getattr(provider, "port", None)
                    if getattr(provider, "endpoint", None) is not None and provider.identity.location == "LOCAL":
                        port = provider.endpoint[2]
                    routing["roles"][role]["connection"] = (
                        f"http://127.0.0.1:{port}" if port else
                        "HTTPS · operator configured" if provider.identity.location != "LOCAL" else None
                    )
        else:
            if control:
                raise ValueError("Replay control requires model routes")
            FileProvider.from_config(config, target)
    elif routes_path or control or "strategy" in spec:
        raise ValueError("Model routes, replay control and strategy require the optimize operation")
    strategy = spec.get("strategy", RefineFromEvidence.name if routing else IndependentProposals.name)
    if type(strategy) is not str or strategy not in STRATEGIES:
        raise ValueError("Invalid API optimization strategy")
    if control and strategy != RefineFromEvidence.name:
        raise ValueError("Replay control requires refine_from_evidence")
    limits = Limits(spec.get("max_candidates", 8), spec.get("timeout_seconds", 600),
                    spec.get("candidate_seconds", 120), spec.get("max_eda_evaluations"))
    if control and limits.candidates < 2:
        raise ValueError("Replay control needs a candidate budget of at least two")
    if limits.runtime_seconds > 3600 or limits.candidate_seconds > 3600:
        raise ValueError("API profile time budgets cannot exceed one hour")
    objective = spec.get("objective", "area")
    if objective not in ("area", "timing"):
        raise ValueError("Invalid API profile objective")
    allow_override = spec.get("allow_objective_override", False)
    if type(allow_override) is not bool or (set(spec) & {"objective_policy", "allow_objective_override", "max_eda_evaluations"}
                                          and not set(operations) & {"optimize", "optimize_instance"}):
        raise ValueError("Objective options require an optimize profile")
    if "objective_policy" in spec:
        if set(spec) & {"objective", "max_area_um2"}:
            raise ValueError("Use one objective policy per profile")
        policy = ObjectivePlan.parse(spec["objective_policy"])
        policy.validate_live(config.top)
    else:
        policy = ConstrainedMinimum(ARRIVAL if objective == "timing" else AREA, spec.get("max_area_um2"))
    identity = fingerprint({"spec": spec, "inputs": {str(path): digest for path, digest in inputs.items()}})
    profile = JobProfile(name, manifest, routes_path, target, tuple(operations), limits, policy, inputs,
                         identity, remote, config.top, config.parameters, routing, control, strategy, allow_override, instance_bundle, receipt)
    if not profile.unchanged():
        raise ValueError("API profile changed during startup")
    return profile


def load_job_profiles(path):
    path = Path(path).resolve()
    with path.open("rb") as stream:
        payload = stream.read(65537)
    if len(payload) > 65536:
        raise ValueError("API profile manifest exceeds 64 KiB")
    data = json.loads(payload)
    if (not isinstance(data, dict) or set(data) != {"schema_version", "profiles"}
            or type(data["schema_version"]) is not int or data["schema_version"] != 1
            or not isinstance(data["profiles"], dict) or not 1 <= len(data["profiles"]) <= 64):
        raise ValueError("Invalid API profile manifest v1")
    return {name: _profile(name, spec, path.parent) for name, spec in data["profiles"].items()}


def _inside(root, path):
    path = (root / path).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Artifact must be a regular job-owned file")
    return path


def _entry(root, path):
    path = _inside(root, path)
    size = path.stat().st_size
    if size > ARTIFACT_LIMIT:
        raise ValueError("Artifact exceeds the API size limit")
    return {"path": path.relative_to(root).as_posix(), "size": size, "sha256": sha256(path)}


def read_artifact(root, item):
    path = _inside(root, item["path"])
    with path.open("rb") as stream:
        data = stream.read(ARTIFACT_LIMIT + 1)
    if len(data) != item["size"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise ValueError("Job artifact differs from the recorded digest")
    return data


def _rtl_diff(root, reference, candidate, target):
    left, right = reference.get("source_manifest", {}), candidate.get("source_manifest", {})
    if not left.get("files") or not right.get("files"):
        return None
    if target and target in left["files"] and target in right["files"]:
        pairs = [(target, target)]
    elif len(left["files"]) == len(right["files"]) == 1:
        pairs = [(left["files"][0], right["files"][0])]
    else:
        pairs = [(name, name) for name in sorted(set(left["files"]) & set(right["files"]))
                 if left["file_sha256"][name] != right["file_sha256"][name]]
    chunks = []
    total = 0
    for a, b in pairs:
        if left["file_sha256"][a] == right["file_sha256"][b]:
            continue
        paths = [_inside(root, f"{trial['snapshot']}/{name}") for trial, name in ((reference, a), (candidate, b))]
        total += sum(path.stat().st_size for path in paths)
        if total > DIFF_INPUT_LIMIT or any(sha256(path) != source["file_sha256"][name]
                                      for path, source, name in zip(paths, (left, right), (a, b), strict=True)):
            return None
        before, after = (path.read_text().splitlines(keepends=True) for path in paths)
        chunks.extend(difflib.unified_diff(before, after, fromfile="reference/" + a, tofile="candidate/" + b))
    if not chunks:
        return None
    output = root / f"{candidate['name']}.diff"
    with output.open("x", encoding="utf-8") as stream:
        stream.writelines(chunks)
    return output


def _outcome(report, root):
    result = _entry(root, report["result_path"])
    run_root = (root / result["path"]).parent
    artifacts = {}
    sources = {}

    def add(name, path, expected=None):
        if path:
            try:
                item = _entry(root, run_root / path)
                if expected is None or item["sha256"] == expected:
                    artifacts[name] = item
            except (OSError, ValueError):
                pass

    for binding in ("hardware_knowledge", "analysis_plan"):
        if binding in report:
            add(binding, report[binding]["path"], report[binding]["sha256"])
    for label, binding in report.get("region_catalogs", {}).items():
        if NAME.fullmatch(label):
            add(f"{label}.regions", binding["path"], binding["sha256"])
    add("elaboration", report.get("elaboration", {}).get("log"))
    if report.get("kind") == "instance_optimization":
        add("instance-impact", "instance-impact.json")
        add("materialization-log", "materialize.log")
        if alternative := report.get("candidate_export"):
            add("verified-candidate-export", alternative["path"], alternative["sha256"])
    if (export := report.get("export")) and export.get("reimport") == "PASS":
        add("design-export", export["path"], export["sha256"])
    trials = report.get("trials", [])
    reference = next((trial for trial in trials if trial["name"] == "reference"), None)
    if report.get("source_manifest"):
        trials = [{"name": "reference", "source_manifest": report["source_manifest"]}, *trials]
    for trial in trials:
        name = trial["name"]
        if not NAME.fullmatch(name):
            continue
        if manifest := trial.get("source_manifest"):
            for index, (file, digest) in enumerate(manifest["file_sha256"].items(), 1):
                asset = f"{name}.source-{index}"
                add(asset, str(Path(manifest["prefix"]) / file), digest)
                if asset in artifacts:
                    sources[asset] = {"snapshot": name, "file": file}
        for stage in ("lint", "analysis", "equivalence", "synthesis"):
            add(f"{name}.{stage}", trial.get(stage, {}).get("log"))
        add(f"{name}.sta", trial.get("technology_measurement", {}).get("timing", {}).get("log"))
        replay = trial.get("counterexample_replay", {})
        if replay.get("status") == "PASS":
            add(f"{name}.counterexample", replay.get("trace"))
        for label, binding in trial.get("repair_evidence", {}).items():
            add(f"{name}.repair-{label}", binding["path"], binding["sha256"])
        if reference and name != "reference":
            try:
                add(f"{name}.rtl-diff", _rtl_diff(run_root, reference, trial, report.get("target_file")))
            except (OSError, ValueError):
                pass
    return {"native_status": report["status"], "run_id": report.get("run_id"),
            "result": result, "artifacts": artifacts, "sources": sources}


def _selected_export(config, report, env, *, notices=()):
    if report["status"] not in {"IMPROVED", "NO_IMPROVEMENT"} or not report.get("best"):
        return {"status": "NOT_RUN", "reason": "NO_ACCEPTED_SELECTION"}
    name = report["best"]["name"]
    trial = next(row for row in report["trials"] if row["name"] == name)
    metric = trial.get("technology_measurement", {})
    if (not all(report.get(flag) is True for flag in (
            "sources_unchanged", "measurement_inputs_unchanged", "tool_and_recipe_inputs_unchanged"))
            or metric.get("status") != "PASS"
            or metric.get("postmap_verification", {}).get("status") != "PASS"
            or metric.get("artifact_binding", {}).get("status") != "PASS"
            or name != "reference" and (report["status"] != "IMPROVED" or not trial.get("eligible")
                                        or trial.get("equivalence", {}).get("status") != "PASS")):
        return {"status": "NOT_RUN", "reason": "UNVERIFIED_SELECTION"}
    folder = Path(report["run_directory"]).resolve()
    manifest = trial["source_manifest"]
    try:
        source_root = (folder / manifest["prefix"]).resolve()
        if not source_root.is_relative_to(folder):
            raise ValueError("Snapshot path escapes run")
        source = source_set({"root": str(source_root), **{key: manifest[key] for key in
                             ("files", "dependencies", "include_dirs", "defines")},
                             "revision": manifest["declared_revision"]}, folder)
        hashes = manifest["file_sha256"]
        snapshot = SourceSnapshot(manifest["prefix"], source, hashes, trial["source_sha256"])
        if not snapshot.unchanged(folder):
            raise ValueError("Selected snapshot changed")
        receipt = _export(EDARunner(config, folder, env=env), snapshot, True, notices=notices)
        return {"status": "PASS", **receipt}
    except ExecutionStopped:
        raise
    except (OSError, KeyError, ValueError):
        return {"status": "ERROR", "reason": "EXPORT_REIMPORT_FAILED"}


def imported_profile(record, manifest, inputs):
    settings = record["configuration"]
    inspections = settings.get("inspect_only", False)
    return JobProfile(name=record["id"], manifest=manifest, routes_path=None, target=settings["target"],
                      operations=("inspect",) if inspections else ("inspect", "optimize"),
                      limits=Limits(1, 120 if inspections else 70, 30, 1),
                      policy=ConstrainedMinimum(AREA), inputs=inputs,
                      digest=fingerprint([record["id"], record["revision_sha256"], sorted(inputs.values())]),
                      remote=False, top=settings["top"], parameters=settings["parameters"], routing=None,
                      replay_control=None, strategy=IndependentProposals.name, allow_objective_override=True,
                      imported=True, display_name=settings["name"])


class JobEngine:
    def __init__(self, profiles, store, *, desktop_advice=False):
        self.profiles = profiles
        self.store = store
        self.projects = None
        self.desktop_advice = desktop_advice
        self.desktop_models = None

    def all_profiles(self):
        return self.profiles | self.projects.profiles() if self.projects else self.profiles

    def catalog(self):
        workflows = self.desktop_models.listing()["workflows"] if self.desktop_models else []
        return [{"name": p.name, **({"display_name": p.display_name, "origin": "user_import"} if p.imported else {}),
                 **({"desktop_workflows": workflows} if workflows and "optimize" in p.operations and not p.routes_path else {}),
                 "operations": p.operations, "target_file": p.target,
                 "profile_sha256": p.digest, "optimize_requires_remote_source": p.remote,
                 "top": p.top, "parameters": dict(p.parameters),
                 "optimization": {"policy": p.policy.describe(), "max_candidates": p.limits.candidates,
                                  "runtime_seconds": p.limits.runtime_seconds,
                                  "candidate_seconds": p.limits.candidate_seconds,
                                  "candidate_source": ("bound_native_operations" if p.instance_bundle else
                                                       "replay_control" if p.replay_control else
                                                       "deterministic" if p.imported or (p.routing and
                                                       p.routing["roles"]["generate"]["provider"] == "deterministic_regions") else
                                                       "model_routes" if p.routing else "files"),
                                  "replay_control": p.replay_control, "model_routing": p.routing,
                                  "strategy": p.strategy,
                                  **({"allow_objective_override": True} if p.allow_objective_override else {}),
                                  **({"max_eda_evaluations": p.limits.eda_evaluations} if p.limits.eda_evaluations is not None else {})}
                 if set(p.operations) & {"optimize", "optimize_instance"} else None}
                for p in self.all_profiles().values()]

    def request(self, data):
        fields = {"profile", "operation", "allow_remote_source", "objective_policy", "budget", "model_provider", "provider_budget",
                  "instance_request", "preview_sha256", "export_selected", "desktop_workflow"}
        if (not isinstance(data, dict) or set(data) - fields or type(data.get("profile")) is not str
                or type(data.get("operation")) is not str or type(data.get("allow_remote_source", False)) is not bool):
            raise ValueError("INVALID_JOB_REQUEST")
        profile = self.all_profiles().get(data["profile"])
        operation = data["operation"]
        if operation == "baseline" and profile is not None and set(profile.operations) & {"optimize", "optimize_instance"}:
            if set(data) != {"profile", "operation"} or not profile.unchanged():
                raise ValueError("INVALID_BASELINE_REQUEST")
            return {"profile": profile.name, "profile_sha256": profile.digest, "operation": operation,
                    "allow_remote_source": False}
        if profile is None or operation not in profile.operations:
            raise ValueError("UNAVAILABLE_PROFILE_OPERATION")
        if operation == "optimize_instance":
            _, impact = self.instance_preview(profile.name, data.get("instance_request"))
            if data.get("preview_sha256") != impact["preview_sha256"]:
                raise ValueError("STALE_INSTANCE_PREVIEW")
        elif {"instance_request", "preview_sha256"} & data.keys():
            raise ValueError("INVALID_INSTANCE_REQUEST")
        remote = operation == "optimize" and profile.remote
        selection = set(data) & {"model_provider", "provider_budget"}
        workflow = data.get("desktop_workflow")
        if "desktop_workflow" in data:
            if (operation != "optimize" or self.desktop_models is None or selection or profile.routes_path
                    or not isinstance(workflow, str) or not profile.unchanged()):
                raise ValueError("DESKTOP_WORKFLOW_UNAVAILABLE")
            generator, routes, workflow_sha = self.desktop_models.resolve(workflow)
            routes.describe(generator, False)
        if selection:
            if operation != "optimize" or not profile.routing or profile.routing["schema_version"] != 2 or not profile.unchanged():
                raise ValueError("PROVIDER_SELECTION_UNAVAILABLE")
            choice = data.get("model_provider")
            if "model_provider" in selection and (not isinstance(choice, str) or choice not in profile.routing["generator_choices"]):
                raise ValueError("PROVIDER_SELECTION_UNAVAILABLE")
            if choice is not None:
                remote = profile.routing["generator_choices"][choice]["requires_remote_source"]
            if "provider_budget" in selection:
                try:
                    generator, _ = load_model_routes(profile.routes_path, choice)
                    generator.restrict(data["provider_budget"])
                except (ValueError, OSError):
                    raise ValueError("INVALID_PROVIDER_BUDGET") from None
        if remote != data.get("allow_remote_source", False):
            raise ValueError("REMOTE_SOURCE_PERMISSION_REQUIRED" if remote else "UNEXPECTED_REMOTE_SOURCE_PERMISSION")
        request = {"profile": profile.name, "profile_sha256": profile.digest,
                   "operation": operation, "allow_remote_source": remote}
        request.update({key: data[key] for key in selection})
        if workflow is not None:
            request.update(desktop_workflow=workflow, desktop_workflow_sha256=workflow_sha)
        if "export_selected" in data:
            if operation != "optimize" or data["export_selected"] is not True:
                raise ValueError("EXPORT_SELECTION_UNAVAILABLE")
            request["export_selected"] = True
        if operation == "optimize_instance":
            request.update(instance_request=data["instance_request"], preview_sha256=data["preview_sha256"])
        if (options := set(data) & {"objective_policy", "budget"}):
            if operation not in {"optimize", "optimize_instance"} or not profile.allow_objective_override:
                raise ValueError("OBJECTIVE_OVERRIDE_UNAVAILABLE")
            try:
                _job_optimization(profile, data)
            except ValueError:
                raise ValueError("INVALID_OBJECTIVE_OR_BUDGET") from None
            request.update({key: data[key] for key in options})
        return request

    def _instance_inputs(self, name):
        profile = self.all_profiles().get(name)
        if profile is None or profile.instance_bundle is None:
            raise ValueError("INSTANCE_PROFILE_UNAVAILABLE")
        if not profile.unchanged():
            raise ValueError("STALE_INSTANCE_SOURCE")
        config = load_config(profile.manifest, allow_empty_candidates=True)
        return profile, read_bundle(profile.instance_bundle, config)

    def instance_catalog(self, name):
        profile, bundle = self._instance_inputs(name)
        return {"profile": name, "profile_sha256": profile.digest, "parameters": profile.parameters,
                "hierarchy": bundle["catalog"], "operations": bundle["operations"]}

    def instance_preview(self, name, request):
        profile, bundle = self._instance_inputs(name)
        return bundle, bound_preview(profile, bundle, request)

    def baseline(self, name, queue):
        profile = self.all_profiles().get(name)
        if profile is None or not set(profile.operations) & {"optimize", "optimize_instance"}:
            raise ValueError("BASELINE_UNAVAILABLE")
        if not profile.unchanged():
            raise ValueError("PROFILE_CHANGED")
        config = load_config(profile.manifest, allow_empty_candidates=True)
        spec = config.measurement
        if spec is None or not spec.unchanged():
            raise ValueError("BASELINE_UNAVAILABLE")
        tech = {"technology": spec.technology_sha256, "liberty": spec.technology["liberty_sha256"], "sdc": spec.sdc_sha256}
        hashes = {member.relative_path: sha256(member.path) for member in config.reference.members}
        expected = {"files": list(config.reference.files), "dependencies": list(config.reference.dependencies),
                    "include_dirs": list(config.reference.include_dirs), "defines": config.reference.defines, "file_sha256": hashes}
        adviser = ((profile.routing or {}).get("advisory_roles") or {}).get("analysis", {})
        configured_local = adviser.get("location") == Location.LOCAL and all(
            provider.get("location") == Location.LOCAL for provider in adviser.get("chain", {}).get("providers", ()))
        fallback_local = self._desktop_analyst_lock() if not configured_local else None
        record = {"profile_sha256": profile.digest, "status": "NOT_MEASURED", "top": profile.top,
                  "parameters": profile.parameters, "stage": "mapped", "technology": spec.technology["name"],
                  "pvt": spec.technology["pvt"], "clock": spec.clock, "timing_limits": spec.objective,
                  "local_advice": bool(configured_local or fallback_local),
                  "advice_model": adviser.get("model") if configured_local else fallback_local["model"]["alias"] if fallback_local else None,
                  "source_file_count": len(hashes), "metrics": {}, "latest_measurement": None}
        for row in queue.reference_jobs(profile.name, profile.digest):
            if row["operation"] == "baseline" and record["latest_measurement"] is None:
                record["latest_measurement"] = {key: row[key] for key in ("id", "status", "error_code")}
            outcome = row["outcome"] or {}
            if row["status"] != "COMPLETED" or not outcome.get("result") or record["status"] == "MEASURED":
                continue
            try:
                result = json.loads(read_artifact(queue.root / "jobs" / row["id"], outcome["result"]))
                reference = next(trial for trial in result["trials"] if trial["name"] == "reference")
                context, measured = result["measurement_context"], reference["technology_measurement"]
                snapshot = reference["source_manifest"]
                if (result["top"] != config.top or result["config"]["parameters"] != config.parameters or
                        result["config"]["frontend"] != config.frontend or
                        any(snapshot.get(key) != value for key, value in expected.items()) or
                        any(context[f"{key}_sha256"] != value for key, value in tech.items()) or
                        context["mapping"] != spec.mapping or context["clock"] != spec.clock or
                        measured["context_sha256"] != fingerprint(context) or
                        not result.get("sources_unchanged") or not result.get("measurement_inputs_unchanged") or
                        not all(measured[key]["status"] == "PASS" for key in ("postmap_verification", "artifact_binding")) or
                        measured["status"] != "PASS"):
                    continue
                metrics = {key: n for key, n in measured["metrics"].items() if key in METRICS and key != "power_mw"
                           and metric_value(key, n)}
                if AREA not in metrics or ARRIVAL not in metrics:
                    continue
                record.update(status="MEASURED", metrics=metrics, job_id=row["id"], measured_utc=row["finished_utc"],
                              timing_diagnostics={key: measured["metrics"][key] for key in ("wns_ns", "tns_ns")
                                                  if key in measured["metrics"] and type(measured["metrics"][key]) in (int, float)},
                              mapped_cells=measured["metrics"].get("technology_cell_count"),
                              ports=len(reference.get("analysis", {}).get("ports", {})),
                              source_sha256=reference["source_sha256"], result_sha256=outcome["result"]["sha256"])
            except (KeyError, OSError, StopIteration, TypeError, ValueError):
                continue
        return record

    def _desktop_analyst_lock(self):
        if not self.desktop_advice:
            return None
        try:
            lock = json.loads((PROJECT / "configs/demo_local_model.lock.json").read_text())
            for section, key in (("runtime", "server"), ("runtime", "archive"), ("model", "file")):
                pinned_file(lock[section][key])
            return lock
        except (KeyError, OSError, TypeError, ValueError):
            return None

    def baseline_advice(self, data, queue):
        if not isinstance(data, dict) or set(data) != {"profile"} or not isinstance(data["profile"], str):
            raise ValueError("INVALID_BASELINE_ADVICE_REQUEST")
        reference = self.baseline(data["profile"], queue)
        if reference["status"] != "MEASURED" or not reference["local_advice"]:
            raise ValueError("BASELINE_ADVICE_UNAVAILABLE")
        profile = self.all_profiles()[data["profile"]]
        analyst = None
        if profile.routes_path:
            _, routes = load_model_routes(profile.routes_path)
            analyst = (routes.tasks or {}).get("analysis")
        if (analyst is None or analyst.locations != {Location.LOCAL}) and (lock := self._desktop_analyst_lock()):
            local = ManagedLlama(lock, device="cpu", context=4096, threads=4, quantization="Q4_K_M",
                                 max_ram_bytes=3 * 2**30)
            budget = ProviderLimits(calls=1, completion_tokens=192, call_seconds=25, max_cost_microusd=0)
            analyst = ProviderChain((("desktop_analysis", local, None),), UsageLedger(budget), set(), task="analysis")
        if analyst is None or analyst.locations != {Location.LOCAL} or not profile.unchanged():
            raise ValueError("BASELINE_ADVICE_UNAVAILABLE")
        try:
            DiskReserve(queue.root).check()
            analyst.restrict({"calls": 1})
            advice = analyst.recommend_objective({
                "stage": reference["stage"], "metrics": reference["metrics"],
                "profile_policy": profile.policy.describe(), "timing_limits": reference["timing_limits"],
            }, ExecutionBudget(time.monotonic() + 26, Event()))
        except (ExecutionStopped, ProviderError) as error:
            return {"status": getattr(error, "code", getattr(error, "status", "ERROR"))}
        if not isinstance(advice, dict):
            return {"status": "ABSTAIN"}
        return {"status": "PASS", "objective": advice["objective"], "scope": "UNTRUSTED_ADVICE",
                "model": analyst.identity.model, "source_sha256": reference["source_sha256"]}

    def studio_advice(self, data, queue):
        modes = ("area", "performance", "balanced", "custom", "pareto")
        if (not isinstance(data, dict) or set(data) - {"profile", "workflow", "goal"}
                or not isinstance(data.get("profile"), str) or data.get("goal") not in (*modes, None)
                or ("workflow" in data and not isinstance(data["workflow"], str))):
            raise ValueError("INVALID_STUDIO_ADVICE_REQUEST")
        reference = self.baseline(data["profile"], queue)
        if reference["status"] != "MEASURED":
            raise ValueError("BASELINE_ADVICE_UNAVAILABLE")
        profile = self.all_profiles()[data["profile"]]
        if not profile.allow_objective_override:
            raise ValueError("BASELINE_ADVICE_UNAVAILABLE")
        metrics = reference["metrics"]
        policy = profile.policy.describe()
        limits = reference["timing_limits"]
        profile_area = policy.get("constraints", {}).get("max_area_um2", policy.get("max_area_um2"))
        area = metrics[AREA]
        arrival = metrics[ARRIVAL]
        delay_limit = limits.get("max_delay_ns", arrival)
        profile_area = area if profile_area is None else profile_area
        choices = {"mode": (*modes, "abstain"), "area_bound": ("profile", "measured"),
                   "arrival_bound": ("profile", "measured"), "effort": ("one", "profile")}
        goal = data.get("goal") or ("performance" if policy.get("metric") == ARRIVAL else "area")
        default = {"mode": goal, "area_bound": "profile", "arrival_bound": "profile", "effort": "one"}
        selected = default
        status, calls, identity = "NOT_RUN", [], None
        route = None
        if "workflow" in data and self.desktop_models:
            _, routes, _ = self.desktop_models.resolve(data["workflow"])
            route = (routes.tasks or {}).get("analysis")
        elif profile.routes_path:
            _, routes = load_model_routes(profile.routes_path)
            route = (routes.tasks or {}).get("analysis")
        if route is None and (lock := self._desktop_analyst_lock()):
            local = ManagedLlama(lock, device="cpu", context=4096, threads=4, quantization="Q4_K_M", max_ram_bytes=3 * 2**30)
            route = ProviderChain((("desktop_analysis", local, None),),
                                  UsageLedger(ProviderLimits(calls=1, call_seconds=27)), set(), task="analysis")
        if route and route.locations == {Location.LOCAL}:
            DiskReserve(queue.root).check()
            identity = route.identity.model
            try:
                response = route.recommend_settings({"user_goal": goal, "metrics": metrics, "profile": policy,
                    "bounds": limits, "verified_stage": reference["stage"], "clock": reference["clock"],
                    "parameters": reference["parameters"], "ports": reference.get("ports"),
                    "source_files": reference["source_file_count"], "eligible_options": choices,
                    "budgets": {"candidates": profile.limits.candidates, "eda": profile.limits.eda_evaluations}},
                    choices, ExecutionBudget(time.monotonic() + 32, Event()))
                status = "ABSTAIN" if response["mode"] == "abstain" else "PASS"
                if status == "PASS":
                    selected = response
            except (ExecutionStopped, ProviderError) as error:
                status = getattr(error, "code", getattr(error, "status", "ERROR"))
            calls = route.last_calls
        count = 1 if selected["effort"] == "one" else profile.limits.candidates
        eda = 1 if selected["effort"] == "one" else (profile.limits.eda_evaluations or profile.limits.candidates)
        fields = {"mode": selected["mode"],
                  "max_area_um2": min(profile_area, area) if selected["area_bound"] == "measured" else profile_area,
                  "max_delay_ns": min(delay_limit, arrival) if selected["arrival_bound"] == "measured" else delay_limit,
                  "min_setup_slack_ns": limits.get("min_worst_slack_ns", 0),
                  "min_hold_slack_ns": limits.get("min_hold_worst_slack_ns", 0),
                  "candidates": count, "eda": eda}
        return {"status": status, "origin": "MODEL_CHOICE" if status == "PASS" else "MEASURED_FALLBACK",
                "model": identity, "settings": fields, "choices": selected, "calls": calls,
                "power": "NOT_EVALUABLE", "source_sha256": reference["source_sha256"], "stage": reference["stage"],
                "clock": reference["clock"], "job_id": reference["job_id"]}

    def execute(self, request, root, cancel):
        profile = self.all_profiles().get(request["profile"])
        if profile is None or profile.digest != request["profile_sha256"] or not profile.unchanged():
            return {"native_status": "NOT_RUN", "error_code": "PROFILE_CHANGED"}
        try:
            DiskReserve(root).check()
        except DiskReserveError:
            return {"native_status": "NOT_RUN", "error_code": "INSUFFICIENT_DISK"}
        config = load_config(profile.manifest, allow_empty_candidates=request["operation"] != "evaluate")
        operation = request["operation"]
        budget = ExecutionBudget(time.monotonic() + profile.limits.runtime_seconds, cancel)
        output = root / "runs"
        env = {key: value for key, value in tool_environment().items() if key in {"PATH", "LANG", "LC_ALL"}}
        env["HOME"] = str(root)
        with execution_budget(budget), native_memory_limit(2 * 1024**3 if profile.imported else None):
            budget.check()
            if operation == "optimize_instance":
                bundle, impact = self.instance_preview(profile.name, request["instance_request"])
                if impact["preview_sha256"] != request["preview_sha256"]:
                    return {"native_status": "NOT_RUN", "error_code": "STALE_INSTANCE_PREVIEW"}
                policy, limits = _job_optimization(profile, request)
                report = run_instance_job(config, policy, limits, bundle, impact, request["instance_request"],
                                          self.store, root, budget, env, profile.unchanged)
            elif operation == "optimize":
                policy, limits = _job_optimization(profile, request)
                routes = None
                if "desktop_workflow" in request:
                    try:
                        if self.desktop_models is None:
                            raise ValueError("DESKTOP_WORKFLOW_UNAVAILABLE")
                        provider, routes, _ = self.desktop_models.resolve(request["desktop_workflow"], request["desktop_workflow_sha256"])
                        routes.describe(provider, False)
                    except (OSError, ValueError):
                        return {"native_status": "NOT_RUN", "error_code": "DESKTOP_WORKFLOW_CHANGED"}
                elif profile.routes_path:
                    provider, routes = load_model_routes(profile.routes_path, request.get("model_provider"))
                    if "provider_budget" in request:
                        provider.restrict(request["provider_budget"])
                    if profile.replay_control:
                        provider = routes.with_replay_control(provider, _control_provider(config, profile.target, profile.replay_control))
                elif profile.imported:
                    provider = DeterministicRegionProvider()
                else:
                    provider = FileProvider.from_config(config, profile.target)
                if not profile.unchanged():
                    return {"native_status": "NOT_RUN", "error_code": "PROFILE_CHANGED"}
                _stage(root, "optimization")
                report = optimize(config, profile.target, provider, policy, limits, self.store, output,
                                  strategy=STRATEGIES[profile.strategy](), cancel=cancel,
                                  allow_remote_source=request["allow_remote_source"], model_routes=routes,
                                  closed_import=profile.imported)
                if request.get("export_selected"):
                    _stage(root, "export_reimport")
                    notice_root = profile.manifest.parent / "notices"
                    notices = [(path.relative_to(notice_root).as_posix(), path, digest)
                               for path, digest in profile.inputs.items() if profile.imported and path.is_relative_to(notice_root)]
                    report["export"] = _selected_export(config, report, env, notices=notices)
                    save_json(Path(report["result_path"]), report)
            elif not profile.unchanged():
                return {"native_status": "NOT_RUN", "error_code": "PROFILE_CHANGED"}
            elif operation == "inspect":
                report = inspect_design(config, output, target_file=profile.target, env=env, summarize_structure=profile.imported)
                if profile.inspection_receipt and report["status"] == "PASS":
                    raw = profile.inspection_receipt.read_bytes()
                    if not profile.unchanged() or hashlib.sha256(raw).hexdigest() != profile.inputs[profile.inspection_receipt]:
                        return {"native_status": "NOT_RUN", "error_code": "PROFILE_CHANGED"}
                    report["recorded_evidence"] = {"origin": "operator_bound_previous_run",
                                                   "sha256": profile.inputs[profile.inspection_receipt],
                                                   "receipt": json.loads(raw)}
                    save_json(Path(report["result_path"]), report)
            elif operation == "baseline":
                report = evaluate(replace(config, candidates=()), self.store, output, env=env)
            else:
                report = evaluate(config, self.store, output, env=env)
        return _outcome(report, root.resolve())

    def provider_catalog(self):
        rows = []
        for profile in self.all_profiles().values():
            if profile.instance_bundle:
                rows.append({"profile": profile.name, "profile_sha256": profile.digest, "schema_version": 2,
                             "mode": "LOCAL", "roles": {"generate": {"provider": "bound_native_operations",
                                         "location": "LOCAL", "model": None}},
                             "orchestration": {"mode": "deterministic_only", "task_order": ["generate"]}})
                continue
            if "optimize" not in profile.operations:
                continue
            default_provider = DeterministicRegionProvider() if profile.imported else FileProvider(())
            description = profile.routing or {"schema_version": 1, "mode": "LOCAL",
                                              "roles": {"generate": capabilities(default_provider)}}
            rows.append({"profile": profile.name, "profile_sha256": profile.digest, **description})
        return rows

    def provider_health(self, data):
        if (not isinstance(data, dict) or set(data) - {"profile", "provider"} or not isinstance(data.get("profile"), str)
                or ("provider" in data and not isinstance(data["provider"], str))):
            raise ValueError("INVALID_PROVIDER_PROBE")
        profile = self.all_profiles().get(data["profile"])
        if profile is None or "optimize" not in profile.operations or not profile.unchanged():
            raise ValueError("PROVIDER_PROBE_UNAVAILABLE")
        if profile.routes_path is None:
            if "provider" in data:
                raise ValueError("UNKNOWN_PROVIDER")
            return {"status": "PASS", "scope": "deterministic profile configuration"}
        provider, _ = load_model_routes(profile.routes_path)
        if "provider" in data:
            configured = getattr(provider, "configured_providers", {})
            if data["provider"] not in configured:
                raise ValueError("UNKNOWN_PROVIDER")
            provider = configured[data["provider"]][1]
        if provider.identity.location.value != "LOCAL":
            return {"status": "NOT_RUN", "reason": "REMOTE_PROBE_REQUIRES_OPERATOR"}
        try:
            return provider.health(ExecutionBudget(time.monotonic() + 3, Event())) if hasattr(provider, "health") else {"status": "PASS", "scope": "configured provider"}
        except ProviderError as error:
            return {"status": error.code}
        except ExecutionStopped as error:
            return {"status": error.status}


def _job_optimization(profile, request):
    policy = profile.policy
    if "objective_policy" in request:
        policy = ObjectivePlan.parse(request["objective_policy"])
        policy.validate_live(profile.top)
        limits_by_metric = dict(policy.constraints)
        fixed = (dict(profile.policy.constraints) if isinstance(profile.policy, ObjectivePlan) else
                 {"max_area_um2": profile.policy.max_area_um2} if profile.policy.max_area_um2 is not None else {})
        for name, limit in fixed.items():
            strongest = min if CONSTRAINTS[name][1] == "max" else max
            limits_by_metric[name] = strongest(limit, limits_by_metric.get(name, limit))
        policy = replace(policy, constraints=tuple(sorted(limits_by_metric.items())))
    limits = profile.limits
    if "budget" not in request:
        return policy, limits
    budget = request["budget"]
    if not isinstance(budget, dict) or not budget or set(budget) - {"candidates", "eda_evaluations"}:
        raise ValueError("Invalid request budget")
    ceiling = limits.candidates if limits.eda_evaluations is None else limits.eda_evaluations
    count = budget.get("candidates", limits.candidates)
    if type(count) is not int or not 1 <= count <= limits.candidates or (profile.replay_control and count < 2):
        raise ValueError("Candidate budget exceeds profile or replay requires two attempts")
    eda = budget.get("eda_evaluations", min(ceiling, count))
    if type(eda) is not int or not 1 <= eda <= min(ceiling, count):
        raise ValueError("EDA budget exceeds profile or candidate budget")
    return policy, replace(limits, candidates=count, eda_evaluations=eda)

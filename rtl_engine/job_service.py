"""Trusted API profiles, existing EDA entry points and job-owned artifacts."""
from dataclasses import dataclass
import difflib
import hashlib
import json
from pathlib import Path
import re
import time

from .candidate_providers import FileProvider
from .configuration import load_config, relative_path
from .design_inspection import inspect_design
from .eda_runner import tool_environment
from .execution import ExecutionBudget, execution_budget, sha256
from .experiment_manager import evaluate, fingerprint
from .model_routes import load_model_routes
from .optimization import (
    ARRIVAL, AREA, ConstrainedMinimum, IndependentProposals, Limits, RefineFromEvidence, optimize,
)

NAME = re.compile(r"[A-Za-z0-9_-]{1,80}")
OPERATIONS = {"inspect", "evaluate", "optimize"}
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
    policy: ConstrainedMinimum
    inputs: dict
    digest: str
    remote: bool
    top: str
    parameters: dict
    routing: dict | None
    replay_control: str | None
    strategy: str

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
              "max_candidates", "candidate_seconds", "objective", "max_area_um2", "replay_control", "strategy"}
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
    config = load_config(manifest, allow_empty_candidates="evaluate" not in operations)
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
            configured = routes.describe(generator, True)
            remote = configured["mode"] != "LOCAL"
            if control:
                if remote or routes.repair is None:
                    raise ValueError("Replay control requires explicit LOCAL repair and LOCAL model routes")
                generator = _control_provider(config, target, control)
                control_path = generator.candidates[0][2]
                inputs[control_path] = sha256(control_path)
            routing = routes.describe(generator, True)
            for role, provider in (("generate", generator), ("repair", routes.repair or generator),
                                   ("review", routes.reviewer)):
                if provider is not None:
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
    limits = Limits(spec.get("max_candidates", 8), spec.get("timeout_seconds", 600), spec.get("candidate_seconds", 120))
    if control and limits.candidates < 2:
        raise ValueError("Replay control needs a candidate budget of at least two")
    if limits.runtime_seconds > 3600 or limits.candidate_seconds > 3600:
        raise ValueError("API profile time budgets cannot exceed one hour")
    objective = spec.get("objective", "area")
    if objective not in ("area", "timing"):
        raise ValueError("Invalid API profile objective")
    policy = ConstrainedMinimum(ARRIVAL if objective == "timing" else AREA, spec.get("max_area_um2"))
    identity = fingerprint({"spec": spec, "inputs": {str(path): digest for path, digest in inputs.items()}})
    profile = JobProfile(name, manifest, routes_path, target, tuple(operations), limits, policy, inputs,
                         identity, remote, config.top, config.parameters, routing, control, strategy)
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
    trials = report.get("trials", [])
    reference = next((trial for trial in trials if trial["name"] == "reference"), None)
    for trial in trials:
        name = trial["name"]
        if not NAME.fullmatch(name):
            continue
        for stage in ("lint", "analysis", "equivalence", "synthesis"):
            add(f"{name}.{stage}", trial.get(stage, {}).get("log"))
        add(f"{name}.sta", trial.get("technology_measurement", {}).get("timing", {}).get("log"))
        replay = trial.get("counterexample_replay", {})
        if replay.get("status") == "PASS":
            add(f"{name}.counterexample", replay.get("trace"))
        if reference and name != "reference":
            try:
                add(f"{name}.rtl-diff", _rtl_diff(run_root, reference, trial, report.get("target_file")))
            except (OSError, ValueError):
                pass
    return {"native_status": report["status"], "run_id": report.get("run_id"),
            "result": result, "artifacts": artifacts}


class JobEngine:
    def __init__(self, profiles, store):
        self.profiles = profiles
        self.store = store

    def catalog(self):
        return [{"name": p.name, "operations": p.operations, "target_file": p.target,
                 "profile_sha256": p.digest, "optimize_requires_remote_source": p.remote,
                 "top": p.top, "parameters": dict(p.parameters),
                 "optimization": {"policy": p.policy.describe(), "max_candidates": p.limits.candidates,
                                  "runtime_seconds": p.limits.runtime_seconds,
                                  "candidate_seconds": p.limits.candidate_seconds,
                                  "candidate_source": ("replay_control" if p.replay_control else
                                                       "deterministic" if p.routing and
                                                       p.routing["roles"]["generate"]["provider"] == "deterministic_regions" else
                                                       "model_routes" if p.routing else "files"),
                                  "replay_control": p.replay_control, "model_routing": p.routing,
                                  "strategy": p.strategy}
                 if "optimize" in p.operations else None}
                for p in self.profiles.values()]

    def request(self, data):
        fields = {"profile", "operation", "allow_remote_source"}
        if (not isinstance(data, dict) or set(data) - fields or type(data.get("profile")) is not str
                or type(data.get("operation")) is not str or type(data.get("allow_remote_source", False)) is not bool):
            raise ValueError("INVALID_JOB_REQUEST")
        profile = self.profiles.get(data["profile"])
        operation = data["operation"]
        if profile is None or operation not in profile.operations:
            raise ValueError("UNAVAILABLE_PROFILE_OPERATION")
        remote = operation == "optimize" and profile.remote
        if remote != data.get("allow_remote_source", False):
            raise ValueError("REMOTE_SOURCE_PERMISSION_REQUIRED" if remote else "UNEXPECTED_REMOTE_SOURCE_PERMISSION")
        return {"profile": profile.name, "profile_sha256": profile.digest,
                "operation": operation, "allow_remote_source": remote}

    def execute(self, request, root, cancel):
        profile = self.profiles.get(request["profile"])
        if profile is None or profile.digest != request["profile_sha256"] or not profile.unchanged():
            return {"native_status": "NOT_RUN", "error_code": "PROFILE_CHANGED"}
        config = load_config(profile.manifest, allow_empty_candidates=request["operation"] != "evaluate")
        operation = request["operation"]
        budget = ExecutionBudget(time.monotonic() + profile.limits.runtime_seconds, cancel)
        output = root / "runs"
        env = {key: value for key, value in tool_environment().items() if key in {"PATH", "LANG", "LC_ALL"}}
        env["HOME"] = str(root)
        with execution_budget(budget):
            budget.check()
            if operation == "optimize":
                routes = None
                if profile.routes_path:
                    provider, routes = load_model_routes(profile.routes_path)
                    if profile.replay_control:
                        provider = _control_provider(config, profile.target, profile.replay_control)
                else:
                    provider = FileProvider.from_config(config, profile.target)
                if not profile.unchanged():
                    return {"native_status": "NOT_RUN", "error_code": "PROFILE_CHANGED"}
                report = optimize(config, profile.target, provider, profile.policy, profile.limits, self.store, output,
                                  strategy=STRATEGIES[profile.strategy](), cancel=cancel,
                                  allow_remote_source=request["allow_remote_source"], model_routes=routes)
            elif not profile.unchanged():
                return {"native_status": "NOT_RUN", "error_code": "PROFILE_CHANGED"}
            elif operation == "inspect":
                report = inspect_design(config, output, target_file=profile.target, env=env)
            else:
                report = evaluate(config, self.store, output, env=env)
        return _outcome(report, root.resolve())

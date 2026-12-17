"""Phase A module optimization using the existing EDARunner and measurement contracts."""
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
from threading import Event
import time
from typing import Protocol
from uuid import uuid4

from .candidate_providers import (
    REGION_FORMATS, Abstention, CandidateRequest, CandidateReview, CandidateSeed, Counterexample,
    DeterministicRegionProvider, Feedback, Location, Proposal, ProviderError,
)
from .candidate_scope import module_text
from .configuration import relative_path
from .eda_runner import EDARunner, tool_environment
from .execution import ExecutionBudget, ExecutionStopped, execution_budget, save_json, sha256
from .experiment_manager import fingerprint
from .hardware_knowledge import bind_artifacts, build_plan, capture_knowledge, write_record
from .hierarchy import map_source_changes
from .lint_policy import lint_accepted
from .measurement_policy import attach
from .model_routes import ModelRoutes
from .provider_policy import ProviderChain
from .objectives import ObjectivePlan, Observation, decide
from .orchestration import advisory_event, critique_consensus
from .region_transformations import DETERMINISTIC_REGIONS, DIVERSITY_FORMATS, GUIDED_REGIONS, TYPED_REGIONS
from .rtl_regions import apply_region_edit, candidate_region, capture_regions, surface_kind, verify_region_type
from .source_snapshot import create_snapshot
from .technology_measurement import delta

AREA = "standard_cell_area_um2"
ARRIVAL = "delay_ns"
ERROR_CODES = {
    "RESPONSE_TOO_LARGE", "FILE_UNREADABLE", "HTTP_ERROR", "INVALID_RESPONSE",
    "LOCAL_ENDPOINT_UNAVAILABLE", "LOCAL_ONLY_UNCONFIRMED", "WORKER_EXITED", "TIMEOUT",
    "REMOTE_ENDPOINT_UNAVAILABLE", "PROVIDER_AUTH", "PROVIDER_CREDENTIAL_MISSING",
    "INVALID_EDITS", "EDIT_ANCHOR_NOT_FOUND", "EDIT_ANCHOR_AMBIGUOUS", "EDIT_OVERLAP",
    "REGION_NOT_OFFERED", "REGION_SNAPSHOT_MISMATCH", "REGION_SOURCE_MISMATCH",
    "REGION_EXPRESSION_OUT_OF_SCOPE", "INVALID_REGION_EDIT", "REGION_CATALOG_UNAVAILABLE",
    "REGION_SCHEDULE_EXHAUSTED", "REGION_SCHEDULE_INELIGIBLE", "REGION_SCHEDULE_REQUIRES_INDEPENDENT_ATTEMPT",
    "TRIVIA_ONLY", "UNSUPPORTED_TRANSFORMATION", "INVALID_EXPRESSION",
    "OOM", "RATE_LIMIT", "REMOTE_ENDPOINT_BLOCKED", "MODEL_UNAVAILABLE", "GPU_UNAVAILABLE", "LOCAL_RUNTIME_ERROR",
    "MODEL_ASSET_INTEGRITY_ERROR", "RESOURCE_BUDGET_EXCEEDED", "PROVIDER_BUDGET_EXCEEDED", "COST_BUDGET_EXCEEDED",
    "GPU_OFFLOAD_UNVERIFIED", "GPU_RESOURCE_RELEASE_UNVERIFIED", "PRICE_UNAVAILABLE", "ERROR",
}


class RankingPolicy(Protocol):
    def score(self, trial): ...
    def within_constraints(self, trial) -> bool: ...
    def accepts(self, trial, reference) -> bool: ...
    def describe(self) -> dict: ...


@dataclass(frozen=True)
class ConstrainedMinimum:
    metric: str = AREA
    max_area_um2: float | None = None

    def __post_init__(self):
        if self.metric not in (AREA, ARRIVAL):
            raise ValueError("Unsupported optimization objective")
        if self.metric == ARRIVAL:
            positive(self.max_area_um2, "max_area_um2")
        elif self.max_area_um2 is not None:
            raise ValueError("Area cap is only supported for the timing objective")

    def score(self, trial):
        return trial["technology_measurement"]["metrics"][self.metric]

    def accepts(self, trial, reference):
        return self.within_constraints(trial) and self.score(trial) < self.score(reference) - 1e-9

    def within_constraints(self, trial):
        measured = trial["technology_measurement"]
        return (measured["feasible"] and (self.max_area_um2 is None
                or measured["metrics"][AREA] <= self.max_area_um2))

    def describe(self):
        return {"name": "constrained_minimum", **asdict(self)}


def positive(value, field):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field} must be finite and positive")


@dataclass(frozen=True)
class Limits:
    candidates: int
    runtime_seconds: float
    candidate_seconds: float
    eda_evaluations: int | None = None

    def __post_init__(self):
        if type(self.candidates) is not int or not 1 <= self.candidates <= 1000:
            raise ValueError("Candidate limit must be an integer from 1 to 1000")
        positive(self.runtime_seconds, "runtime_seconds")
        positive(self.candidate_seconds, "candidate_seconds")
        if self.eda_evaluations is not None and (type(self.eda_evaluations) is not int or not 1 <= self.eda_evaluations <= self.candidates):
            raise ValueError("EDA evaluation limit must be between one and the candidate limit")


class SearchStrategy(Protocol):
    name: str

    def next_request(self, reference: CandidateRequest) -> CandidateRequest | None:
        """Build the next provider request, or stop. Hard budgets stay with the controller."""


class IndependentProposals:
    name = "independent_proposals"

    def next_request(self, reference):
        return replace(reference, seed=None) if reference.seed else reference


class RefineFromEvidence:
    name = "refine_from_evidence"
    uses_seed = True

    def next_request(self, reference):
        return reference


def _replayed_counterexample(trial, ports):
    replay = trial.get("counterexample_replay", {})
    if trial.get("equivalence", {}).get("status") != "FAIL" or replay.get("status") != "PASS":
        return None
    inputs = {name for name, port in ports.items() if port["direction"] == "input"}
    outputs = {name for name, port in ports.items() if port["direction"] == "output"}
    result_values = replay.get("outputs")
    if not isinstance(result_values, dict):
        return None
    expected, observed = result_values.get("reference"), result_values.get("candidate")
    for names, values in ((inputs, replay.get("inputs")), (outputs, expected), (outputs, observed)):
        if (not isinstance(values, dict) or names != set(values)
                or any(type(v) is not int or not 0 <= v < 2 ** ports[k]["width"] for k, v in values.items())):
            return None
    mismatched = tuple(sorted(n for n in outputs if expected[n] != observed[n]))
    if not mismatched or list(mismatched) != sorted(replay.get("mismatched_outputs") or []):
        return None
    return Counterexample(dict(replay["inputs"]), dict(expected), dict(observed), mismatched)


def _seed(trial, snapshot, directory, target, ports):
    if trial is None:
        return None
    witness = _replayed_counterexample(trial, ports) if trial["status"] == "FAIL" else None
    measured = trial["status"] in {"VERIFIED_IMPROVEMENT", "VERIFIED_NO_IMPROVEMENT"}
    if not (witness or measured):
        return None
    path = directory / snapshot.prefix / target
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != snapshot.file_hashes[target]:
        raise ValueError("A previous candidate changed before constructing model feedback")
    return CandidateSeed(trial["name"], snapshot.digest, data.decode("utf-8"),
                         "repair" if witness else "refine", witness)


def _repair_evidence(directory, trial, snapshot, reference, sealed):
    binding = trial["verification_binding"]
    if (binding["candidate_sha256"] != snapshot.digest or binding["reference_sha256"] != reference.digest
            or not snapshot.unchanged(directory) or not reference.unchanged(directory)):
        raise ValueError("Repair evidence does not belong to the frozen reference and candidate")
    work = directory / "trials" / trial["name"]
    replay = trial["counterexample_replay"]
    data = work / "counterexample.json"
    if json.loads(data.read_text()) != replay:
        raise ValueError("Repair replay artifact changed")
    return bind_artifacts(directory, {"witness": Path(replay["trace"]), "replay": data,
                                     "reference_log": work / "replay_reference.log",
                                     "candidate_log": work / "replay_candidate.log",
                                     "recipe": Path(binding["eqy_recipe"]["path"])}, sealed)


def _prepare(runner, snapshot, trial):
    name = trial["name"]
    trial["lint"] = runner.lint(name, snapshot)
    if lint_accepted(trial["lint"]):
        trial["analysis"] = runner.analyze(name, snapshot)
    else:
        trial["analysis"] = {"status": "SKIPPED", "reason": "Lint did not pass"}
    if trial["analysis"].get("hierarchy"):
        graph = json.loads(Path(trial["analysis"]["hierarchy"]["path"]).read_text())
        trial["source_change_map"] = map_source_changes(graph, trial["changed_files"])


def _prove(runner, reference, snapshot, baseline, trial):
    ports = baseline["analysis"]["ports"]
    if trial["analysis"]["ports"] != ports:
        trial["equivalence"] = {"status": "ERROR", "reason": "Port interfaces differ"}
        return
    name = trial["name"]
    proof = runner.equivalent(name, reference, snapshot)
    config_path = runner.directory / "trials" / name / "equivalence.eqy"
    if not config_path.is_file() or sha256(config_path) != proof["config_sha256"]:
        raise ValueError("Formal recipe artifact differs from the evaluated recipe")
    trial["verification_binding"]["eqy_recipe"] = {
        "path": str(config_path), "sha256": proof["config_sha256"],
    }
    trial["equivalence"] = proof
    if proof["status"] == "FAIL":
        replay = runner.replay(name, reference, snapshot, ports, proof)
        trial["counterexample_replay"] = replay
        if replay["status"] != "PASS":
            proof.update(raw_status="FAIL", status=replay["status"],
                         reason="A complete original RTL mismatch could not be replayed")


def _evaluate(runner, reference, snapshot, baseline, trial, *, check_region=None):
    _prepare(runner, snapshot, trial)
    if trial["analysis"]["status"] != "PASS":
        return next((trial[key]["status"] for key in ("lint", "analysis")
                     if trial[key]["status"] in ("TIMEOUT", "UNKNOWN")), "ERROR")
    if baseline is not trial:
        if check_region is not None:
            status = check_region()
            if status != "PASS":
                return status
        _prove(runner, reference, snapshot, baseline, trial)
        if trial["equivalence"]["status"] != "PASS":
            return trial["equivalence"]["status"]
    trial["synthesis"] = runner.synthesize(trial["name"], snapshot)
    if trial["synthesis"]["status"] != "PASS":
        return trial["synthesis"]["status"]
    attach(runner, trial, snapshot)
    measured = trial["technology_measurement"]
    if measured["status"] == "ERROR" and measured.get("timing", {}).get("process_status") == "TIMEOUT":
        return "TIMEOUT"
    if measured["status"] != "PASS":
        return measured["status"]
    return "PASS" if measurement_proven(measured) else "ERROR"


def _candidate_origin(provider, role):
    if provider.identity.provider == "files":
        return "file"
    if getattr(provider, "proposal_format", None) == DETERMINISTIC_REGIONS:
        return "deterministic"
    if role == "repair" and provider.identity.model:
        return "repaired"
    if getattr(provider, "proposal_format", None) == TYPED_REGIONS:
        return "typed_ai"
    if getattr(provider, "proposal_format", None) == GUIDED_REGIONS:
        return "guided_ai"
    return "free_ai" if provider.identity.model else None


def _check_region_diversity(previous, replacement, shape_seen, strict):
    old = previous.get("structural_sites", [])
    new = replacement.get("structural_sites", [])
    if not old or not new or any(shape is None for shape in old + new):
        return "UNSUPPORTED_TRANSFORMATION", None
    if old == new:
        return "STRUCTURALLY_SAME", None
    identity = fingerprint([previous["region_id"], new])
    if strict and identity in shape_seen:
        return "DUPLICATE_STRUCTURE", identity
    shape_seen.add(identity)
    return "STRUCTURALLY_DIFFERENT", identity


def measurement_proven(measured):
    return (measured.get("status") == "PASS"
            and measured.get("postmap_verification", {}).get("status") == "PASS"
            and measured.get("artifact_binding", {}).get("status") == "PASS")


def _trial(name, snapshot, changed):
    return {"name": name, "source_sha256": snapshot.digest, "snapshot": snapshot.prefix,
            "source_manifest": snapshot.as_dict(), "changed_files": changed, "eligible": False}


def _objective_observation(plan, trial):
    measured = trial.get("technology_measurement", {})
    binding = measured.get("artifact_binding", {}).get("status", "NOT_RUN")
    rtl = trial.get("equivalence", {}).get("status", "NOT_RUN")
    if trial["name"] == "reference" and trial["status"] == "PASS":
        rtl = "PASS"
    path_class = "input_output" if plan.path_class == "input_output" else "all"
    return Observation(trial["name"], measured.get("metrics", {}), "mapped", measured.get("context_sha256"),
                       (plan.scope_kind, plan.scope_target), path_class, rtl,
                       measured.get("postmap_verification", {}).get("status", "NOT_RUN"), binding,
                       measured.get("status", "NOT_RUN"), recipe_feasible=measured.get("feasible", False),
                       completion="PASS" if trial["status"] in {"PASS", "VERIFIED_IMPROVEMENT", "VERIFIED_NO_IMPROVEMENT"} else trial["status"])


def _write_report(path, report):
    temporary = path.with_suffix(".tmp")
    save_json(temporary, report)
    temporary.replace(path)


def _validate_proposal(proposal, target, top, *, closed_import=False):
    if not isinstance(proposal, Proposal) or proposal.target_file != target:
        raise ValueError("Candidate must replace only the approved logical target file")
    if not isinstance(proposal.label, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", proposal.label):
        raise ValueError("Invalid candidate label")
    for value in (proposal.input_tokens, proposal.output_tokens):
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("Invalid token usage")
    if closed_import and not proposal.region_edit:
        raise ValueError("An imported project requires an exact edit bound to the region catalog")
    module_text(proposal.rtl, top, untrusted=not closed_import, allow_declared_directives=closed_import)


def _provider_code(error):
    return error.code if isinstance(error, ProviderError) and error.code in ERROR_CODES else "PROVIDER_ERROR"


def _needs_regions(provider):
    return getattr(provider, "uses_region_catalog", False) or getattr(provider, "proposal_format", None) in REGION_FORMATS


def _review_candidate(reviewer, request, rtl, event, budget, review_seconds):
    start = time.monotonic()
    slice_budget = ExecutionBudget(min(budget.deadline, start + review_seconds), budget.cancel)
    try:
        slice_budget.check()
        review = reviewer.review(request, rtl, slice_budget)
        slice_budget.check()
        if not isinstance(review, CandidateReview):
            raise ProviderError("INVALID_RESPONSE")
        event.update(status="COMPLETED", **review.advice(),
                     token_usage={"input": review.input_tokens, "output": review.output_tokens})
        return review
    except ExecutionStopped as error:
        event["status"] = error.status
        if error.status == "CANCELLED":
            raise
    except Exception as error:
        code = _provider_code(error)
        event.update(status="TIMEOUT" if code == "TIMEOUT" else "PROVIDER_ERROR", provider_error=code)
    finally:
        event["duration_seconds"] = round(time.monotonic() - start, 6)
        if hasattr(reviewer, "last_calls"):
            event["provider_calls"] = list(reviewer.last_calls)
    return None


def optimize(config, target_file, provider, policy: RankingPolicy | ObjectivePlan, limits, store, output_root,
             *, strategy: SearchStrategy | None = None, cancel=None, allow_remote_source=False,
             model_routes: ModelRoutes | None = None, closed_import=False):
    """Evaluate independent proposals against one frozen reference and tool recipe."""
    if closed_import and not (type(provider) is DeterministicRegionProvider and model_routes is None):
        generators = (provider, model_routes.repair if model_routes else None)
        if (not isinstance(provider, ProviderChain) or model_routes is None or not model_routes.orchestration
                or model_routes.describe(provider, False)["mode"] != "LOCAL"
                or any(not isinstance(chain, ProviderChain) or
                       any(type(member) is not DeterministicRegionProvider and
                           getattr(member, "proposal_format", None) != TYPED_REGIONS for _, member, _ in chain.entries)
                       for chain in generators if chain is not None)):
            raise ValueError("Closed imports require local, typed region transformations")
    config = deepcopy(config)
    target = relative_path(target_file, "optimization target")
    if config.measurement is None or target not in config.reference.files:
        raise ValueError("Optimization needs technology measurement and a declared target source")
    multi_objective = isinstance(policy, ObjectivePlan)
    if multi_objective:
        policy.validate_live(config.top)
    locations = getattr(provider, "locations", {provider.identity.location})
    if locations - {Location.LOCAL} and allow_remote_source is not True:
        raise ValueError("Remote provider requires explicit source sharing authorization")
    routing = model_routes.describe(provider, allow_remote_source) if model_routes is not None else None
    orchestration = model_routes.orchestration if model_routes else None
    advisory_routes = (model_routes.tasks or {}) if orchestration else {}
    cancel = cancel if cancel is not None else Event()
    strategy = strategy if strategy is not None else IndependentProposals()
    run_budget = ExecutionBudget(time.monotonic() + limits.runtime_seconds, cancel)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex
    directory = Path(output_root).resolve() / run_id
    directory.mkdir(parents=True)
    path = directory / "results.json"
    snapshots = {}
    sealed = {}
    report = {
        "schema_version": 1, "kind": "module_optimization", "run_id": run_id,
        "name": config.name, "top": config.top, "target_file": target,
        "result_path": str(path), "run_directory": str(directory), "status": "RUNNING",
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "provider": asdict(provider.identity), "source_sharing_authorized": allow_remote_source is True,
        "policy": policy.describe(), "strategy": strategy.name,
        "budget": {k: v for k, v in asdict(limits).items() if v is not None}, "attempts": [], "trials": [],
        "ranked_candidates": [], "best": None, "optimization_success": False,
        "formal_scope": "Combinational module and declared dependencies, binary inputs and fixed parameters",
        "metrics_scope": "Standard-cell area and post-synthesis STA without parasitics", "power": None,
    }
    if routing is not None:
        report["model_routing"] = routing
    if orchestration:
        report["orchestration"] = {**routing["orchestration"], "events": [], "repair_rounds": 0, "critique_rounds": 0}
    # The configuration is immutable for this run. Provider files are recorded per attempt.
    config = replace(config, candidates=())
    report["config"] = config.as_dict()
    report["config_sha256"] = fingerprint(report["config"])
    (directory / "input_manifest.json").write_bytes(config.path.read_bytes())
    sealed[str(directory / "input_manifest.json")] = sha256(directory / "input_manifest.json")
    report["automation_sha256"] = {p.name: sha256(p) for p in sorted(Path(__file__).parent.glob("*.py"))}
    _write_report(path, report)
    store.begin(report)
    environment = {
        key: value for key, value in tool_environment().items()
        if key in {"PATH", "LANG", "LC_ALL"}
    }
    environment["HOME"] = str(directory)
    runner = EDARunner(config, directory, env=environment)
    baseline = None
    seen = {}
    shape_seen = set()
    catalogs = {}
    eda_evaluations = 0
    interaction = report.get("orchestration")
    model_context = None

    def event_for(role, payload, context, budget):
        event = advisory_event(advisory_routes[role], role, payload, context, budget, allow_remote_source)
        event["sequence"] = len(interaction["events"]) + 1
        interaction["events"].append(event)
        _write_report(path, report)
        if event["status"] == "CANCELLED":
            raise ExecutionStopped("CANCELLED")
        return event

    def catalog(snapshot, label):
        if snapshot.digest not in catalogs:
            record = capture_regions(runner, snapshot, target, knowledge, sealed, label, structural=True)
            catalogs[snapshot.digest] = record
            report.setdefault("region_catalogs", {})[label] = write_record(
                directory, f"regions/{label}/catalog.json", record, sealed)
        return catalogs[snapshot.digest]

    try:
        with execution_budget(run_budget):
            run_budget.check()
            reference = create_snapshot(config.reference, directory, "reference")
            snapshots["reference"] = reference
            reference_path = directory / reference.prefix / target
            rtl = reference_path.read_bytes().decode("utf-8")
            module_text(rtl, config.top, untrusted=False, allow_declared_directives=closed_import)
            seen[reference.file_hashes[target]] = "reference"
            report["reference"] = reference.as_dict()
            report["tools"] = runner.inspect_tools()
            if report["tools"]["status"] != "PASS":
                raise ValueError("Required EDA tool probes failed")
            for tool in report["tools"]["tools"].values():
                binary = Path(tool["executable"]).resolve()
                sealed[str(binary)] = sha256(binary)
            report["tool_executable_sha256"] = {
                file: digest for file, digest in sealed.items()
                if file != str(directory / "input_manifest.json")
            }
            baseline = _trial("reference", reference, [])
            report["trials"].append(baseline)
            reference_eda_started = time.monotonic()
            baseline["status"] = _evaluate(runner, reference, reference, baseline, baseline)
            report["reference_eda_seconds"] = round(time.monotonic() - reference_eda_started, 6)
            if baseline["status"] == "TIMEOUT":
                raise ExecutionStopped("TIMEOUT")
            if baseline["status"] != "PASS":
                raise ValueError("Reference evaluation incomplete: " + baseline["status"])
            report["measurement_context"] = runner.technology_backend().context()
            analysis = baseline["analysis"]
            knowledge = capture_knowledge(runner, reference, analysis["hierarchy"]["path"],
                                          directory / "trials/reference/analysis.ys", analysis,
                                          report["tools"]["tools"]["yosys"], sealed)
            report["hardware_knowledge"] = write_record(directory, "hardware_knowledge.json", knowledge, sealed)
            metrics = baseline["technology_measurement"]["metrics"]
            measurement = directory / "trials/reference/technology"
            baseline_evidence = bind_artifacts(directory, {
                "measurement": measurement / "results.json",
                "mapped_proof": measurement / "postmap/results.json",
                "sta_log": measurement / "sta.log",
            }, sealed)
            plan = build_plan(knowledge, target, policy=report["policy"], limits=report["budget"],
                              constraints=dict(config.measurement.objective),
                              baseline={"area_um2": metrics[AREA], "delay_ns": metrics[ARRIVAL],
                                        "measurement_context_sha256": baseline["technology_measurement"]["context_sha256"],
                                        "evidence": baseline_evidence},
                              evidence=report["hardware_knowledge"])
            report["analysis_plan"] = write_record(directory, "analysis_plan.json", plan, sealed)
            plan_context = {"reference_interface": analysis["ports"],
                            "required_checks": list(plan["candidate_checks"])}
            report["verification_contract_sha256"] = fingerprint({
                "config": report["config_sha256"], "reference": reference.digest,
                "source_read_recipe": runner.read_source(reference), "formal_scope": report["formal_scope"],
                "tools": report["tool_executable_sha256"],
                "measurement": report["measurement_context"],
            })
            frozen_root = directory / reference.prefix
            frozen_sources = replace(reference.sources, root=frozen_root, members=tuple(
                replace(member, path=frozen_root / member.relative_path) for member in reference.sources.members))
            region_roles = (provider, model_routes.repair if model_routes else None)
            if any(_needs_regions(role) for role in region_roles):
                catalog(reference, "reference")
            if interaction is not None:
                model_context = {"module": config.top, "target_file": target, "scope": "module",
                                 "reference_sha256": reference.digest,
                                 "analysis_evidence": report["analysis_plan"]}
                if "analysis" in advisory_routes:
                    offered = catalogs.get(reference.digest, {}).get("regions", [])[:16]
                    facts = {**model_context, "ports": analysis["ports"], "policy": report["policy"],
                             "regions": [{key: region[key] for key in ("region_id", "kind", "operators")}
                                         for region in offered]}
                    advice = event_for("analysis", {"module": config.top, "facts": facts}, model_context, run_budget)
                    if advice["status"] == "COMPLETED":
                        model_context = {**model_context, "analysis_advice": advice["advice"]["summary"]}
            _write_report(path, report)
        feedback = []
        last_evidence_trial = None
        prior_reviews = {}
        metrics = baseline["technology_measurement"]["metrics"]
        baseline_feedback = Feedback("REFERENCE", None, metrics[AREA], metrics[ARRIVAL])
        provider_stopped = False
        constraints = {
            **config.measurement.objective,
            "optimization": report["policy"],
            "parameters": dict(config.parameters),
        }
        for number in range(1, limits.candidates + 1):
            run_budget.check()
            if limits.eda_evaluations is not None and eda_evaluations >= limits.eda_evaluations:
                report["stop_reason"] = "EDA_EVALUATION_LIMIT"
                break
            start = time.monotonic()
            seed = None
            request_context = model_context
            if interaction is not None:
                prior = last_evidence_trial
                if (model_routes.repair and prior and prior["status"] == "FAIL"
                        and interaction["repair_rounds"] < orchestration.max_repair_rounds):
                    previous = snapshots[prior["name"]]
                    seed = _seed(prior, previous, directory, target, baseline["analysis"]["ports"])
                    last_evidence_trial = None
                    if seed:
                        evidence = _repair_evidence(directory, prior, previous, reference, sealed)
                        request_context = {**model_context, "candidate_id": seed.attempt,
                                           "candidate_sha256": seed.snapshot_sha256, "counterexample_evidence": evidence}
                        if "cex_analysis" in advisory_routes:
                            payload = {"module": config.top, "counterexample": {
                                **asdict(seed.counterexample), "mismatched_outputs": list(seed.counterexample.mismatched_outputs)}}
                            event = event_for("cex_analysis", payload, request_context, run_budget)
                            if event["status"] == "COMPLETED":
                                request_context = {**request_context, "cex_advice": event["advice"]["summary"]}
            elif last_evidence_trial and getattr(strategy, "uses_seed", False):
                seed = _seed(last_evidence_trial, snapshots[last_evidence_trial["name"]], directory, target,
                             baseline["analysis"]["ports"])
            initial = CandidateRequest(
                config.top, target, rtl, reference.digest,
                report["policy"].get("metric", "custom"), number, tuple(feedback),
                seed=seed, constraints=constraints, baseline=baseline_feedback,
                analysis_plan=deepcopy(plan_context),
                prior_review=prior_reviews.get(seed.attempt) if seed else None,
                orchestration_context=request_context)
            request = strategy.next_request(initial) if not (interaction is not None and seed) else initial
            run_budget.check()
            if request is None:
                report["stop_reason"] = "STRATEGY_STOP"
                break
            budget = ExecutionBudget(min(run_budget.deadline, start + limits.candidate_seconds), cancel)
            name = f"candidate_{number:04d}"
            attempt = {"number": number, "name": name, "status": "RUNNING",
                       "started_utc": datetime.now(timezone.utc).isoformat()}
            active_provider = provider
            role = "generate"
            if routing is not None:
                role = "repair" if seed and seed.counterexample and request.seed == seed else "generate"
                if role == "repair" and model_routes.repair is not None:
                    active_provider = model_routes.repair
                    if interaction is not None:
                        interaction["repair_rounds"] += 1
                attempt["model_call"] = {"role": role, "provider": routing["roles"][role], "status": "RUNNING"}
                if request_context is not None:
                    attempt["model_call"]["submission_context_sha256"] = fingerprint(request_context)
                    attempt["model_call"]["reference_sha256"] = reference.digest
                    if seed:
                        attempt["model_call"]["counterexample_evidence"] = request_context["counterexample_evidence"]
            if origin := _candidate_origin(active_provider, role):
                attempt["candidate_origin"] = origin
            if request.seed:
                attempt["feedback_context"] = {
                    "purpose": request.seed.purpose, "prior_candidate": request.seed.attempt,
                    "prior_snapshot_sha256": request.seed.snapshot_sha256,
                    "counterexample_included": request.seed.counterexample is not None,
                }
            report["attempts"].append(attempt)
            _write_report(path, report)
            trial = None
            exhausted = False
            try:
                with execution_budget(budget):
                    call = attempt.get("model_call")
                    call_start = time.monotonic()
                    try:
                        budget.check()
                        if _needs_regions(active_provider):
                            base_name = request.seed.attempt if request.seed else "reference"
                            base_snapshot = snapshots[base_name]
                            if not base_snapshot.unchanged(directory):
                                raise ProviderError("REGION_SNAPSHOT_MISMATCH")
                            request = replace(request, region_catalog=catalog(base_snapshot, base_name))
                        request_evidence = getattr(active_provider, "request_evidence", None)
                        if call is not None and callable(request_evidence):
                            call["request_evidence"] = request_evidence(request)
                        proposal = active_provider.propose(request, budget)
                        budget.check()
                        if call is not None:
                            call["status"] = ("ABSTAIN" if isinstance(proposal, Abstention)
                                              else "PROPOSED" if proposal is not None else "EXHAUSTED")
                        if actual := getattr(active_provider, "last_provider", None):
                            attempt["candidate_origin"] = _candidate_origin(actual, role)
                    except ExecutionStopped as error:
                        if call is not None:
                            call["status"] = error.status
                        raise
                    except Exception as error:
                        code = _provider_code(error)
                        attempt.update(stage="provider", provider_error=code)
                        attempt["status"] = (code if code in {"TIMEOUT", "TRIVIA_ONLY", "UNSUPPORTED_TRANSFORMATION",
                                                               "INVALID_EXPRESSION"} else "PROVIDER_ERROR")
                        if call is not None:
                            call.update(status=attempt["status"], provider_error=code)
                            if isinstance(error, ProviderError) and error.response:
                                call.update(error.response)
                        if getattr(active_provider, "provider_failure_terminal", False):
                            provider_stopped = True
                            report["stop_reason"] = code
                            break
                        continue
                    finally:
                        if call is not None:
                            call["duration_seconds"] = round(time.monotonic() - call_start, 6)
                            if hasattr(active_provider, "last_calls"):
                                call["provider_calls"] = list(active_provider.last_calls)
                            if interaction is not None:
                                interaction["events"].append({"sequence": len(interaction["events"]) + 1,
                                                              "candidate_id": name, **call})
                    budget.check()
                    if proposal is None:
                        report["stop_reason"] = "PROVIDER_EXHAUSTED"
                        exhausted = True
                    elif isinstance(proposal, Abstention):
                        attempt.update(status="ABSTAIN", abstain_reason=proposal.reason)
                        if call is not None:
                            call.update(decision="ABSTAIN", structured_valid=True,
                                        token_usage={"input": proposal.input_tokens, "output": proposal.output_tokens})
                    else:
                        attempt["stage"] = "candidate_validation"
                        if call is not None and isinstance(proposal, Proposal):
                            call["structured_valid"] = True
                            call["decision"] = "PROPOSE"
                            if getattr(active_provider, "proposal_format", None):
                                call["edit_applied"] = True
                            call["token_usage"] = {
                                key: value if type(value) is int and value >= 0 else None
                                for key, value in (("input", proposal.input_tokens), ("output", proposal.output_tokens))
                            }
                        if isinstance(proposal, Proposal) and proposal.region_edit:
                            receipt = proposal.region_edit
                            if not request.region_catalog or not base_snapshot.unchanged(directory):
                                raise ValueError("Region snapshot changed before application")
                            base_rtl = request.seed.rtl if request.seed else request.reference_rtl
                            original, receipt_check = apply_region_edit(
                                base_rtl, request.region_catalog, base_snapshot.digest,
                                request.region_catalog["regions"],
                                [{"region_id": receipt["region_id"], "replacement": receipt["replacement"]}])
                            if original != proposal.rtl or receipt != receipt_check:
                                raise ValueError("Region application differs from the bound source edit")
                            attempt["region_edit"] = receipt
                            attempt["surface_kind"] = surface_kind(receipt["original"], receipt["replacement"])
                            if proposal.transformation_family:
                                attempt["transformation_family"] = proposal.transformation_family
                                if call is not None and getattr(active_provider, "proposal_format", None) == TYPED_REGIONS:
                                    call["selected_operation"] = proposal.transformation_family
                        _validate_proposal(proposal, target, config.top, closed_import=closed_import)
                        attempt["scope_validation"] = "PASS"
                        data = proposal.rtl.encode("utf-8")
                        digest = hashlib.sha256(data).hexdigest()
                        attempt.update(label=proposal.label, target_sha256=digest,
                                       token_usage={"input": proposal.input_tokens, "output": proposal.output_tokens})
                        if digest in seen:
                            attempt.update(status="DUPLICATE", duplicate_of=seen[digest])
                            continue
                        seen[digest] = name
                        candidate_path = directory / "proposals" / name / Path(target).name
                        candidate_path.parent.mkdir(parents=True)
                        candidate_path.write_bytes(data)
                        sources = replace(frozen_sources, members=tuple(
                            replace(member, path=candidate_path) if member.relative_path == target else member
                            for member in frozen_sources.members))
                        snapshot = create_snapshot(sources, directory, name)
                        snapshots[name] = snapshot
                        expected = {**reference.file_hashes, target: digest}
                        if snapshot.file_hashes != expected:
                            raise RuntimeError("Candidate snapshot differs from approved source hashes")
                        trial = _trial(name, snapshot, [target])
                        trial["verification_binding"] = {
                            "candidate_sha256": snapshot.digest, "reference_sha256": reference.digest,
                            "contract_sha256": report["verification_contract_sha256"],
                        }
                        report["trials"].append(trial)
                        attempt["stage"] = "evaluation"
                        eda_evaluations += 1
                        eda_started = time.monotonic()
                        try:
                            if proposal.region_edit:
                                def check_region():
                                    record = catalog(snapshot, name)
                                    valid = verify_region_type(proposal.region_edit, record)
                                    trial["region_validation"] = {"status": "PASS" if valid else "FAIL",
                                                                  "scope": "elaborated expression width and signedness"}
                                    if not valid:
                                        return "REGION_TYPE_MISMATCH"
                                    previous = next(item for item in request.region_catalog["regions"]
                                                    if item["region_id"] == proposal.region_edit["region_id"])
                                    strict = active_provider.proposal_format in DIVERSITY_FORMATS
                                    delta_kind, structure = _check_region_diversity(
                                        previous, candidate_region(proposal.region_edit, record), shape_seen, strict)
                                    attempt["structural_kind"] = delta_kind
                                    if structure:
                                        attempt["structural_sha256"] = structure
                                    return "PASS" if not strict or delta_kind == "STRUCTURALLY_DIFFERENT" else delta_kind
                                attempt["status"] = _evaluate(runner, reference, snapshot, baseline, trial,
                                                              check_region=check_region)
                            else:
                                attempt["status"] = _evaluate(runner, reference, snapshot, baseline, trial)
                        finally:
                            attempt["eda_seconds"] = round(time.monotonic() - eda_started, 6)
                        if proposal.region_edit and trial.get("lint", {}).get("status") == "ERROR":
                            lint_log = trial["lint"].get("log")
                            if lint_log and re.search(r"syntax error", Path(lint_log).read_text(), re.I):
                                attempt["expression_diagnostic"] = "INVALID_EXPRESSION"
                        recipe = trial["verification_binding"].get("eqy_recipe")
                        if recipe:
                            sealed[recipe["path"]] = recipe["sha256"]
                        if interaction is not None and attempt["status"] == "FAIL":
                            trial["repair_evidence"] = _repair_evidence(directory, trial, snapshot, reference, sealed)
                        budget.check()
                        if attempt["status"] == "PASS":
                            measured = trial["technology_measurement"]
                            trial["measurement_delta"] = delta(baseline["technology_measurement"], measured)
                            if not multi_objective:
                                trial["within_constraints"] = bool(policy.within_constraints(trial))
                                trial["eligible"] = bool(trial["within_constraints"] and policy.accepts(trial, baseline))
                            improved = not multi_objective and trial["eligible"]
                            attempt["status"] = "VERIFIED_IMPROVEMENT" if improved else "VERIFIED_NO_IMPROVEMENT"
                        if (model_routes and model_routes.reviewer and attempt["status"] in {
                                "FAIL", "VERIFIED_IMPROVEMENT", "VERIFIED_NO_IMPROVEMENT"}
                                and (interaction is None or interaction["critique_rounds"] < orchestration.max_critique_rounds)):
                            event = {"role": "review", "provider": routing["roles"]["review"], "status": "RUNNING",
                                     "target_sha256": digest, "snapshot_sha256": snapshot.digest}
                            attempt["review"] = event
                            _write_report(path, report)
                            review_request = request
                            if interaction is not None:
                                interaction["critique_rounds"] += 1
                                context = {**model_context, "candidate_id": name, "candidate_sha256": snapshot.digest,
                                           "region_id": (proposal.region_edit or {}).get("region_id"),
                                           "native_status": trial["equivalence"]["status"]}
                                review_request = replace(request, orchestration_context=context)
                                event["context"] = context
                            review = _review_candidate(model_routes.reviewer, review_request, proposal.rtl, event,
                                                       budget, model_routes.review_seconds)
                            if review is not None:
                                prior_reviews[name] = review
                            if interaction is not None:
                                reviews = [event]
                                for index, critic in enumerate(model_routes.critics):
                                    peer = {"role": "review", "provider": routing["critics"][index], "context": context}
                                    _review_candidate(critic, review_request, proposal.rtl, peer, budget, model_routes.review_seconds)
                                    reviews.append(peer)
                                attempt["critiques"] = reviews
                                for item in reviews:
                                    interaction["events"].append({"sequence": len(interaction["events"]) + 1,
                                                                  "candidate_id": name, **item})
                                consensus = critique_consensus(reviews)
                                attempt["critique_consensus"] = consensus
                                if consensus["status"] == "CONFLICT":
                                    prior_reviews.pop(name, None)
            except ExecutionStopped as error:
                attempt["status"] = error.status
                if error.status == "CANCELLED":
                    raise
            except ValueError as error:
                if attempt.get("stage") != "candidate_validation":
                    attempt["status"] = "ERROR"
                    attempt["reason"] = str(error)
                else:
                    attempt.update(status="INVALID_CANDIDATE", scope_validation="FAIL", reason=str(error))
            except Exception:
                attempt.update(status="ERROR", reason="Candidate evaluation could not complete")
            finally:
                attempt["completed_utc"] = datetime.now(timezone.utc).isoformat()
                if exhausted:
                    if routing is None:
                        report["attempts"].pop()
                    else:
                        attempt.update(status="EXHAUSTED", duration_seconds=round(time.monotonic() - start, 6))
                else:
                    attempt["duration_seconds"] = round(time.monotonic() - start, 6)
                    if trial is not None:
                        trial["status"] = attempt["status"]
                        trial["eligible"] = attempt["status"] == "VERIFIED_IMPROVEMENT"
                        if (trial["status"] in {"VERIFIED_IMPROVEMENT", "VERIFIED_NO_IMPROVEMENT"}
                                or (trial["status"] == "FAIL" and _replayed_counterexample(
                                    trial, baseline["analysis"]["ports"]))):
                            last_evidence_trial = trial
                    measured = (trial or {}).get("technology_measurement", {}).get("metrics", {})
                    feedback.append(Feedback(attempt["status"], (trial or {}).get("equivalence", {}).get("status"),
                                             measured.get(AREA), measured.get(ARRIVAL)))
                _write_report(path, report)
            if exhausted:
                break
        run_budget.check()
        if "ranking" in advisory_routes:
            options = {trial["name"]: {"snapshot_sha256": trial["source_sha256"], "status": trial["status"],
                                       "rtl": trial.get("equivalence", {}).get("status", "NOT_RUN"),
                                       "findings": next((a.get("critique_consensus") for a in report["attempts"]
                                                         if a["name"] == trial["name"]), None)}
                       for trial in report["trials"][1:33]}
            if options:
                recommendation = event_for("ranking", {"candidates": options}, model_context, run_budget)
                if recommendation["status"] == "COMPLETED":
                    interaction["recommended_priority"] = recommendation["advice"]["ranking"]
        report.setdefault("stop_reason", "CANDIDATE_LIMIT")
        report["status"] = "PROVIDER_ERROR" if provider_stopped else "NO_IMPROVEMENT"
    except ExecutionStopped as error:
        report.update(status=error.status, stop_reason=error.status)
    except Exception as error:
        report.update(status="ERROR", reason=str(error))
    try:
        report["sources_unchanged"] = all(s.unchanged(directory) for s in snapshots.values())
        backend = getattr(runner, "_technology_backend", None)
        report["measurement_inputs_unchanged"] = bool(backend and backend.unchanged())
        report["tool_and_recipe_inputs_unchanged"] = all(
            Path(file).is_file() and sha256(Path(file)) == digest for file, digest in sealed.items())
        if (not report["sources_unchanged"] or not report["tool_and_recipe_inputs_unchanged"]
                or (backend and not report["measurement_inputs_unchanged"])):
            report.update(status="ERROR", reason="First source, measurement or proof input changed")
        if baseline and baseline.get("status") == "PASS" and report["status"] != "ERROR" and multi_objective:
            observations = [_objective_observation(policy, trial) for trial in report["trials"]]
            decision = decide(policy, observations[0], observations[1:])
            report["objective_result"] = decision
            report["eda_evaluations"] = eda_evaluations
            if report["status"] == "NO_IMPROVEMENT":
                report["status"] = decision["status"]
            selected = decision["selected"] if report["status"] in {"IMPROVED", "NO_IMPROVEMENT"} else None
            if selected is None and decision["selected"] is not None:
                decision["provisional_selection"] = decision["selected"]
                decision["selected"] = None
                for row in decision["observations"]:
                    if row["fully_accepted"]:
                        row.update(fully_accepted=False, decision=report["status"])
            report["ranked_candidates"] = [name for name in decision["ranking"] if name != "reference"]
            attempts = {attempt["name"]: attempt for attempt in report["attempts"]}
            for trial, row in zip(report["trials"], decision["observations"], strict=True):
                trial["objective_decision"] = row
                if trial["name"] in attempts:
                    attempts[trial["name"]]["objective_decision"] = row["decision"]
                if trial["name"] == selected:
                    report["best"] = {"name": selected, "source_sha256": trial["source_sha256"],
                                      "snapshot": trial["snapshot"], "metrics": trial["technology_measurement"]["metrics"]}
                    save_json(directory / "best_source_set.json", snapshots[selected].as_dict())
            # The untouched reference is always available independently of feasibility.
            report["preserved_reference"] = {"name": "reference", "snapshot": baseline["snapshot"],
                                             "source_sha256": baseline["source_sha256"]}
            if selected and selected != "reference":
                report["optimization_success"] = True
                next(trial for trial in report["trials"] if trial["name"] == selected).update(
                    eligible=True, status="VERIFIED_IMPROVEMENT")
                attempts[selected]["status"] = "VERIFIED_IMPROVEMENT"
        elif baseline and baseline.get("status") == "PASS" and report["status"] != "ERROR":
            ranked = sorted((trial for trial in report["trials"][1:] if trial.get("within_constraints")
                             and trial["status"] in {"VERIFIED_IMPROVEMENT", "VERIFIED_NO_IMPROVEMENT"}),
                            key=lambda trial: (policy.score(trial), trial["name"]))
            report["ranked_candidates"] = [trial["name"] for trial in ranked]
            # A cancelled run keeps the verified reference, even if earlier attempts succeeded.
            best = baseline
            if report["status"] not in {"CANCELLED", "PROVIDER_ERROR"}:
                best = next((trial for trial in ranked if trial["eligible"]), baseline)
            report["best"] = {"name": best["name"], "source_sha256": best["source_sha256"],
                              "snapshot": best["snapshot"],
                              "metrics": best["technology_measurement"]["metrics"]}
            if best is not baseline:
                report["optimization_success"] = True
                if report["status"] == "NO_IMPROVEMENT":
                    report["status"] = "IMPROVED"
            save_json(directory / "best_source_set.json", snapshots[best["name"]].as_dict())
    except Exception:
        report.update(status="ERROR", best=None, optimization_success=False, reason="Result finalization failed")
    if interaction is not None:
        report["eda_evaluations"] = eda_evaluations
        if "explanation" in advisory_routes and report["status"] in {"IMPROVED", "NO_IMPROVEMENT"}:
            facts = {**model_context, "native_result": report["status"],
                     "selected": report["best"], "formal_scope": report["formal_scope"],
                     "metrics_scope": report["metrics_scope"]}
            try:
                event_for("explanation", {"module": config.top, "facts": facts}, model_context, run_budget)
            except ExecutionStopped as error:
                report.update(status=error.status, stop_reason=error.status, best=None, optimization_success=False)
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    _write_report(path, report)
    store.finish(report)
    return report

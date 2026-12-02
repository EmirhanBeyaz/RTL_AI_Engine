"""Routing, advisory review and native EDA acceptance for multiple providers."""
import json
import time
from threading import Event

import pytest

from rtl_engine.candidate_providers import (
    CandidateRequest, CandidateReview, ChatProvider, FileProvider, Location, ProviderError, ProviderIdentity, REVIEW_SCHEMA,
    _completion, _prompt,
)
from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import ExecutionBudget, ExecutionStopped
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.model_routes import ModelRoutes, load_model_routes
from rtl_engine.optimization import ConstrainedMinimum, Limits, RefineFromEvidence, _review_candidate, optimize


def test_real_eda_controls_acceptance_with_disagreeing_reviewer(tmp_path):
    config = load_config(PROJECT / "configs/alu4_ppa_validation.json")
    good, bad = [c.source_set.members[0].path for c in config.candidates]
    events = []

    class Generator(FileProvider):
        identity = ProviderIdentity("test_generator", Location.LOCAL, "generator")

        def propose(self, request, budget):
            events.append(("generate", request))
            return super().propose(request, budget)

    class Repair(FileProvider):
        identity = ProviderIdentity("test_repair", Location.LOCAL, "repairer")

        def propose(self, request, budget):
            events.append(("repair", request))
            return super().propose(request, budget)

    class Reviewer:
        identity = ProviderIdentity("test_review", Location.LOCAL, "reviewer")

        def review(self, request, rtl, budget):
            events.append(("review", request))
            if request.attempt == 1:
                assert rtl == bad.read_text()
                return CandidateReview("NO_CONCERNS", (), 20, 10)
            assert rtl == good.read_text()
            return CandidateReview("CONCERNS", ("WIDTH_SIGN",), 21, 8)

    generator = Generator([("bad", "reference.sv", bad)])
    repair = Repair([("unused", "reference.sv", bad), ("good", "reference.sv", good)])
    store = ExperimentStore(tmp_path / "store.sqlite3")
    result = optimize(config, "reference.sv", generator, ConstrainedMinimum(), Limits(3, 90, 30), store,
                      tmp_path / "runs", strategy=RefineFromEvidence(), model_routes=ModelRoutes(repair, Reviewer()))
    assert result["status"] == "IMPROVED" and result == store.get(result["run_id"])
    assert [role for role, _ in events] == ["generate", "review", "repair", "review", "generate"]
    first, second, last = result["attempts"]
    assert first["review"]["snapshot_sha256"] == result["trials"][1]["source_sha256"]
    assert first["status"] == "FAIL" and first["review"]["verdict"] == "NO_CONCERNS"
    assert second["status"] == "VERIFIED_IMPROVEMENT" and second["review"]["verdict"] == "CONCERNS"
    assert result["trials"][2]["equivalence"]["status"] == "PASS" and result["best"]["name"] == "candidate_0002"
    assert second["model_call"]["provider"]["model"] == "repairer"
    assert last["status"] == last["model_call"]["status"] == "EXHAUSTED"
    repair_request = events[2][1]
    assert repair_request.seed.counterexample and repair_request.prior_review.verdict == "NO_CONCERNS"
    assert json.loads(_prompt(events[-1][1]))["prior_review_advice"]["findings"] == ["WIDTH_SIGN"]


def test_all_remote_hybrid_roles_need_permission_before_any_run(tmp_path):
    path = tmp_path / "routes.json"
    endpoint = "https://review.example/v1/chat/completions"
    path.write_text(json.dumps({"schema_version": 1, "generate": {"adapter": "llama_cpp", "model": "generator"},
                                "review": {"adapter": "cloud", "model": "reviewer", "endpoint": endpoint,
                                           "key_env": "REVIEW_API_KEY"}}))
    generator, routes = load_model_routes(path)
    with pytest.raises(ValueError, match="explicit source sharing"):
        optimize(load_config(PROJECT / "configs/alu4_ppa_validation.json"), "reference.sv", generator,
                 ConstrainedMinimum(), Limits(1, 60, 30), None, tmp_path / "runs", model_routes=routes)
    assert not (tmp_path / "runs").exists()
    description = routes.describe(generator, True)
    assert description["mode"] == "HYBRID"
    assert description["roles"]["generate"] == description["roles"]["repair"]
    assert description["roles"]["review"]["location"] == "CLOUD"
    assert endpoint not in json.dumps(description) and "REVIEW_API_KEY" not in json.dumps(description)


def test_same_model_keeps_distinct_deployment_ids():
    a = ChatProvider("model", Location.LOCAL, port=8000)
    b = ChatProvider("model", Location.LOCAL, port=8001)
    roles = ModelRoutes(reviewer=b).describe(a, False)["roles"]
    assert roles["generate"]["model"] == roles["review"]["model"]
    assert roles["generate"]["deployment_sha256"] != roles["review"]["deployment_sha256"]


def test_route_manifest_rejects_duplicate_roles(tmp_path):
    path = tmp_path / "routes.json"
    path.write_text('{"schema_version":1,"generate":{},"generate":{"adapter":"llama_cpp","model":"model"}}')
    with pytest.raises(ValueError, match="duplicate field"):
        load_model_routes(path)


@pytest.mark.parametrize("location", [Location.LOCAL, Location.SERVER])
def test_review_payload_is_minimal_and_local_schema_is_enabled(monkeypatch, location):
    from rtl_engine import candidate_providers

    endpoint = "https://review.example/v1/chat/completions" if location == Location.SERVER else None
    provider = ChatProvider("review-model", location, endpoint=endpoint)
    request = CandidateRequest("top", "internal/top.sv", "reference", "digest", "area", 2, (),
                               analysis_plan={"local_artifact": "internal/evidence.json"})

    def worker(budget, target, arguments, *, review=False):
        assert review
        payload = arguments[1]
        data = json.loads(payload["messages"][1]["content"])
        assert set(data) == {"module", "reference_rtl", "candidate_rtl", "objective", "constraints"}
        assert data["candidate_rtl"] == "candidate"
        assert payload["response_format"].get("schema") == (REVIEW_SCHEMA if location == Location.LOCAL else None)
        return CandidateReview("UNSURE", ())

    monkeypatch.setattr(candidate_providers, "_request_response", worker)
    assert provider.review(request, "candidate", ExecutionBudget(time.monotonic()+2, Event())).verdict == "UNSURE"


@pytest.mark.parametrize("error,status", [(ProviderError("TIMEOUT"), "TIMEOUT"),
                                          (RuntimeError("secret detail"), "PROVIDER_ERROR"),
                                          (ExecutionStopped("TIMEOUT"), "TIMEOUT")])
def test_review_failures_end_as_events_without_raw_errors(error, status):
    class Reviewer:
        def review(self, request, rtl, budget):
            assert budget.check() <= 2
            raise error

    event = {}
    budget = ExecutionBudget(time.monotonic() + 30, Event())
    assert _review_candidate(Reviewer(), None, "module", event, budget, 2) is None
    assert event["status"] == status and "secret detail" not in json.dumps(event)
    assert budget.check() > 2


@pytest.mark.parametrize("body", [
    {"verdict": "PASS", "findings": []}, {"verdict": "CONCERNS", "findings": []},
    {"verdict": "NO_CONCERNS", "findings": ["TIMING_AREA"]},
    {"verdict": "UNSURE", "findings": ["INTERFACE", "INTERFACE"]},
    {"verdict": "CONCERNS", "findings": ["arbitrary text"]},
    {"verdict": "UNSURE", "findings": [], "rtl": "module test; endmodule"},
])
def test_review_response_rejects_unbounded_or_proof_like_claims(body):
    with pytest.raises(ValueError):
        _completion(body, (51, 14), review=True)

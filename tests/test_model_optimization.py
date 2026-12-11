"""Structured model transport and replay-driven optimization integration."""
import json
from pathlib import Path
from threading import Event
import time

import pytest

from rtl_engine.candidate_providers import (
    EDIT_TOKEN_LIMIT, EXACT_EDITS, LINE_EDITS, CandidateRequest, CandidateSeed, ChatProvider, Counterexample, FileProvider,
    Location, ProviderError, apply_exact_edits, apply_line_edits,
    _generate_chat, _prompt,
)
from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import ExecutionBudget
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.optimization import (
    ConstrainedMinimum, Limits, RefineFromEvidence, _replayed_counterexample, optimize,
)


def test_exact_edits_apply_all_ranges_against_the_same_input():
    source = "logic left;\nlogic right;"
    edits = [{"find": "logic left;", "replace": "logic right;"},
             {"find": "logic right;", "replace": "logic result;"}]
    assert apply_exact_edits(source, edits) == "logic right;\nlogic result;"


def test_line_edits_disambiguate_repeated_source_and_preserve_unselected_lines():
    base = "if (a) y = 0;\nif (b) y = 0;\nassign z = a;\nendmodule\n"
    edits = [{"start_line": 2, "end_line": 2, "replace": "if (b) y = 1;"},
             {"start_line": 3, "end_line": 3, "replace": ""}]
    assert apply_line_edits(base, edits) == "if (a) y = 0;\nif (b) y = 1;\nendmodule\n"
    with pytest.raises(ProviderError, match="EDIT_OVERLAP"):
        apply_line_edits(base, [edits[0], {**edits[1], "start_line": 2}])
    with pytest.raises(ProviderError, match="INVALID_EDITS"):
        apply_line_edits(base, [{**edits[0], "end_line": 99}])
    with pytest.raises(ProviderError, match="INVALID_EDITS"):
        apply_line_edits(base, [{**edits[0], "start_line": True}])
    with pytest.raises(ProviderError, match="INVALID_EDITS"):
        apply_line_edits("line\n" * 20, [{**edits[0], "end_line": 18}])


def test_numbered_prompt_numbers_only_the_bound_base_and_keeps_replay():
    seed = CandidateSeed("candidate_0001", "seed-digest", "foo\nbar\n", "repair",
                         counterexample=Counterexample({"a": 0}, {"y": 0}, {"y": 1}, ("y",)))
    request = CandidateRequest("top", "top.sv", "ref\n", "digest", "area", 2, (), seed=seed)
    data = json.loads(_prompt(request, edit=LINE_EDITS))
    assert data["reference_rtl"] == "ref\n"
    assert data["edit_base"] == "candidate_rtl" and data["candidate_rtl"] == "1| foo\n2| bar"
    assert data["counterexample"]["inputs"] == {"a": 0}


@pytest.mark.parametrize("edits,code", [
    ([{"find": "missing", "replace": "foo"}], "EDIT_ANCHOR_NOT_FOUND"),
    ([{"find": "logic", "replace": "wire"}], "EDIT_ANCHOR_AMBIGUOUS"),
    ([{"find": "logic left;", "replace": ""}, {"find": "left;", "replace": ""}], "EDIT_OVERLAP"),
    ([{"find": "", "replace": "wire"}], "INVALID_EDITS"),
    ([{"find": "left", "replace": "wire", "path": "elsewhere"}], "INVALID_EDITS"),
])
def test_exact_edit_rejects_unbound_edits(edits, code):
    with pytest.raises(ProviderError, match=code):
        apply_exact_edits("logic left;\nlogic right;", edits)


def test_edit_provider_retains_reference_and_applies_only_to_bound_candidate(monkeypatch):
    captured = []

    def complete(_budget, _target, arguments):
        captured.append(arguments[1])
        return [{"find": "y = 0", "replace": "y = a"}], 81, 12

    monkeypatch.setattr("rtl_engine.candidate_providers._request_response", complete)
    reference = "module top(input a, output y); assign y = a; endmodule"
    candidate = reference.replace("y = a", "y = 0")
    request = CandidateRequest("top", "top.sv", reference, "ref-digest", "area", 2, (),
                               seed=CandidateSeed("candidate_0001", "seed-digest", candidate, "refine"),
                               constraints={"parameters": {"TEST": 1}})
    provider = ChatProvider("coder", Location.LOCAL, proposal_format=EXACT_EDITS)
    answer = provider.propose(request, ExecutionBudget(time.monotonic() + 1, Event()))
    payload, = captured
    data = json.loads(payload["messages"][1]["content"])
    assert data["reference_rtl"] == reference and data["candidate_rtl"] == candidate
    assert data["edit_base"] == "candidate_rtl" and data["constraints"]["parameters"] == {"TEST": 1}
    assert answer.rtl == reference and answer.output_tokens == 12
    assert payload["max_tokens"] == EDIT_TOKEN_LIMIT
    evidence = provider.request_evidence(request)
    assert evidence["seed"] == payload["seed"] and evidence["reference_snapshot_sha256"] == "ref-digest"
    with pytest.raises(ValueError, match="local llama.cpp"):
        ChatProvider("coder", Location.SERVER, endpoint="https://example.invalid/v1/chat/completions",
                     proposal_format=EXACT_EDITS)


def test_real_repair_then_refinement_threads_only_bound_evidence(tmp_path):
    config = load_config(PROJECT / "configs/alu4_ppa_validation.json")
    good, bad = [candidate.source_set.members[0].path for candidate in config.candidates]
    requests = []

    class ScriptedTestProvider(FileProvider):
        def propose(self, request, budget):
            requests.append(request)
            if request.attempt == 2:
                raise ProviderError("HTTP_ERROR")
            if request.attempt == 3:
                return self.candidates_for_repair(request, budget)
            if request.attempt == 4:
                return None
            return super().propose(request, budget)

        def candidates_for_repair(self, request, budget):
            from dataclasses import replace
            return super().propose(replace(request, attempt=2), budget)

    provider = ScriptedTestProvider([("seed", "reference.sv", bad), ("repair", "reference.sv", good)])
    result = optimize(config, "reference.sv", provider, ConstrainedMinimum(), Limits(4, 90, 30),
                      ExperimentStore(tmp_path / "index.sqlite3"), tmp_path / "runs",
                      strategy=RefineFromEvidence())
    assert result["status"] == "IMPROVED"
    assert requests[0].seed is None
    failed_transport, repair, refine = requests[1:]
    assert failed_transport.seed == repair.seed
    assert repair.seed.purpose == "repair" and repair.seed.rtl == bad.read_text()
    assert repair.seed.counterexample.inputs == result["trials"][1]["counterexample_replay"]["inputs"]
    assert repair.seed.counterexample.expected != repair.seed.counterexample.observed
    assert result["attempts"][1]["status"] == "PROVIDER_ERROR"
    assert result["attempts"][2]["feedback_context"]["prior_snapshot_sha256"] == result["trials"][1]["source_sha256"]
    assert refine.seed.purpose == "refine" and refine.seed.rtl == good.read_text()
    assert refine.seed.counterexample is None
    assert refine.feedback[-1].area_um2 < refine.baseline.area_um2
    assert "counterexample" in json.loads(_prompt(repair))
    assert "counterexample" not in json.loads(_prompt(refine))
    assert "reference_rtl" not in Path(result["result_path"]).read_text()
    assert result["trials"][2]["equivalence"]["status"] == "PASS"
    directory = Path(result["run_directory"])
    plan = json.loads((directory / result["analysis_plan"]["path"]).read_text())
    assert plan["status"] == "READY" and plan["definition_instances"] == ["alu4"]
    assert plan["knowledge"] == result["hardware_knowledge"]
    assert plan["baseline"]["area_um2"] == requests[0].baseline.area_um2
    model_plan = json.loads(_prompt(repair))["analysis_plan"]
    assert set(model_plan) == {"reference_interface", "required_checks"}
    assert model_plan["required_checks"] == list(plan["candidate_checks"])


@pytest.mark.parametrize("status,replay_status", [
    ("UNKNOWN", "PASS"), ("TIMEOUT", "PASS"), ("FAIL", "UNKNOWN"), ("FAIL", "PASS"),
])
def test_incomplete_or_unverified_replay_is_never_repair_evidence(status, replay_status):
    trial = {
        "equivalence": {"status": status},
        "counterexample_replay": {"status": replay_status, "inputs": {},
                                  "outputs": {"reference": {"y": 1}, "candidate": {"y": 0}},
                                  "mismatched_outputs": ["y"]},
    }
    ports = {"a": {"direction": "input", "width": 1}, "y": {"direction": "output", "width": 1}}
    assert _replayed_counterexample(trial, ports) is None


@pytest.mark.parametrize("url", [
    "http://example.com/v1/chat/completions", "https://x:y@example.com/v1/chat/completions",
    "https://example.com/v1/chat/completions?secret=x", "https://example.com/other",
])
def test_remote_endpoint_configuration_excludes_insecure_or_credential_urls(url):
    with pytest.raises(ValueError, match="fixed HTTPS"):
        ChatProvider("example-model", Location.SERVER, endpoint=url)


def test_missing_cloud_key_stops_before_transport(monkeypatch):
    monkeypatch.delenv("TEST_RTL_KEY", raising=False)
    provider = ChatProvider("example-model", Location.CLOUD,
                            endpoint="https://example.com/v1/chat/completions", key_env="TEST_RTL_KEY")
    request = CandidateRequest("top", "top.sv", "module top; endmodule", "digest", "area", 1, ())
    with pytest.raises(ProviderError, match="PROVIDER_CREDENTIAL_MISSING"):
        provider.propose(request, ExecutionBudget(time.monotonic() + 10, Event()))


@pytest.mark.parametrize("http_status,finish,tools,expected", [
    (200, "stop", False, "PASS"), (200, "length", False, "INVALID_RESPONSE"),
    (200, "stop", True, "INVALID_RESPONSE"), (302, "stop", False, "HTTP_ERROR"),
    (401, "stop", False, "PROVIDER_AUTH"),
])
def test_chat_exchange_rejects_redirects_tool_actions_and_incomplete_results(
        monkeypatch, http_status, finish, tools, expected):
    requests = []

    class Response:
        status = http_status

        def read(self, limit):
            message = {"content": json.dumps({"rtl": "module top; endmodule"})}
            if tools:
                message["tool_calls"] = [{"id": "unsafe"}]
            return json.dumps({"choices": [{"message": message, "finish_reason": finish}],
                               "usage": {"prompt_tokens": 50, "completion_tokens": 17}}).encode()

    class Transport:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("example.com", 443)

        def request(self, method, path, body, headers):
            requests.append((method, path, headers["Authorization"]))

        def getresponse(self):
            return Response()

        def close(self):
            pass

    class Receipt:
        def send(self, message):
            self.result = message

        def close(self):
            pass

    monkeypatch.setattr("rtl_engine.candidate_providers.http.client.HTTPSConnection", Transport)
    monkeypatch.setattr("rtl_engine.provider_network.socket.getaddrinfo", lambda *_a, **_k:
                        [(2, 1, 6, "", ("93.184.216.34", 443))])
    receipt = Receipt()
    _generate_chat(receipt, ("https", "example.com", 443, "/v1/chat/completions"),
                   {"model": "synthetic"}, "test-key", 5)
    assert requests == [("POST", "/v1/chat/completions", "Bearer test-key")]
    assert receipt.result[0] == expected and "test-key" not in str(receipt.result)
    if expected == "PASS":
        assert receipt.result[1][1:] == (50, 17)

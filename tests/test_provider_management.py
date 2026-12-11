"""Bounded provider routing, network boundaries and preservation of native gates."""
from dataclasses import replace
import json
from pathlib import Path
from threading import Event
import time

import pytest

from rtl_engine.candidate_providers import (Abstention, CandidateRequest, ChatProvider, FileProvider, Location, Proposal,
                                           ProviderError, ProviderIdentity, _generate_chat, bound_payload)
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import ExecutionBudget, ExecutionStopped
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.job_service import JobEngine, load_job_profiles
from rtl_engine.local_model import managed_slot
from rtl_engine.model_routes import ModelRoutes, load_model_routes
from rtl_engine.objectives import ObjectivePlan
from rtl_engine.optimization import Limits, optimize
from rtl_engine.provider_network import BlockedEndpoint, provider_connection
from rtl_engine.provider_policy import ProviderChain, ProviderLimits, UsageLedger, parse_prices


def budget(seconds=10):
    return ExecutionBudget(time.monotonic() + seconds, Event())


REQUEST = CandidateRequest("top", "top.sv", "module top; endmodule", "snapshot", "area", 1, ())


class Stub:
    def __init__(self, name, *answers, location=Location.LOCAL):
        self.identity = ProviderIdentity("stub", location, name)
        self.answers = list(answers)

    def propose(self, request, limit):
        limit.check()
        bound_payload({"messages": [{"role": "user", "content": request.reference_rtl}], "max_tokens": 90})
        result = self.answers.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def advisory(self, instructions, prompt, schema, limit):
        limit.check()
        bound_payload({"messages": [], "max_tokens": 64})
        return self.answers.pop(0), 4, 5


@pytest.mark.parametrize("url", ["https://127.0.0.1/v1/chat/completions", "https://[::1]/v1/chat/completions",
                                  "https://169.254.169.254/v1/chat/completions", "https://metadata.google.internal/v1/chat/completions",
                                  "https://[64:ff9b::7f00:1]/v1/chat/completions"])
def test_remote_private_authority_denied(url):
    with pytest.raises(BlockedEndpoint):
        ChatProvider("model", Location.SERVER, endpoint=url)


def test_mixed_dns_answer_blocks_before_tls(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *_a, **_k: [(2, 1, 6, "", ("93.184.216.34", 443)),
                                                               (2, 1, 6, "", ("10.0.0.6", 443))])
    with pytest.raises(BlockedEndpoint):
        provider_connection(("https", "example.test", 443, "/v1/chat/completions"), 1)


def test_dns_pin_uses_resolved_address_but_retains_tls_hostname(monkeypatch):
    contacts = []
    monkeypatch.setattr("socket.getaddrinfo", lambda *_a, **_k: [(2, 1, 6, "", ("93.184.216.34", 443))])

    class Socket:
        def __init__(self, *_):
            pass

        def settimeout(self, value):
            pass

        def connect(self, address):
            contacts.append(address)

    client = provider_connection(("https", "example.test", 443, "/v1/chat/completions"), 1)
    assert client.host == "example.test"
    monkeypatch.setattr("socket.socket", Socket)
    monkeypatch.setattr("socket.getaddrinfo", lambda *_a, **_k: pytest.fail("Socket must not resolve again"))
    client._create_connection((client.host, 443), 1)
    assert contacts == [("93.184.216.34", 443)]


@pytest.mark.parametrize(("status", "body", "expected"), [
    (401, b'{"error":"secret-fixture"}', "PROVIDER_AUTH"), (429, b"{}", "RATE_LIMIT"),
    (500, b'{"error":{"code":"out_of_memory","message":"secret-fixture"}}', "OOM"),
    (200, b'{"secret":"secret-fixture"}', "INVALID_RESPONSE"),
])
def test_remote_protocol_status_and_secret_suppression(monkeypatch, status, body, expected):
    class Transport:
        def request(self, method, path, payload, headers):
            assert headers["Authorization"] == "Bearer secret-fixture"

        def getresponse(self):
            return self

        def read(self, limit):
            return body[:limit]

        def close(self):
            pass

    transport = Transport()
    transport.status = status
    monkeypatch.setattr("rtl_engine.candidate_providers.provider_connection", lambda *_: transport)
    output = []

    class Pipe:
        send = staticmethod(output.append)

        def close(self):
            pass

    _generate_chat(Pipe(), ("https", "example.test", 443, "/v1/chat/completions"), {}, "secret-fixture", 1)
    assert output[0][0] == expected and "secret-fixture" not in str(output)


def test_retry_fallback_and_missing_usage_are_distinct():
    stub = Stub("first", ProviderError("RATE_LIMIT"), Abstention("UNSURE_SEMANTICS", 4, 8))
    fallback = Stub("second", Proposal("top.sv", "module top; endmodule", "candidate"))
    ledger = UsageLedger(ProviderLimits.parse({"calls": 3, "retries": 1}))
    chain = ProviderChain([("first", stub, None), ("second", fallback, None)], ledger, {"ABSTAIN"}, task="generate")
    assert chain.propose(REQUEST, budget()).label == "candidate"
    assert [r["status"] for r in chain.last_calls] == ["RATE_LIMIT", "ABSTAIN", "PASS"]
    assert chain.last_calls[2]["fallback_from"] == "ABSTAIN"
    assert chain.last_calls[2]["input_tokens"] is None and chain.last_calls[2]["cost_microusd"] is None
    assert ledger.calls == 3
    with pytest.raises(ProviderError, match="PROVIDER_BUDGET_EXCEEDED"):
        chain.propose(REQUEST, budget())


def test_remote_fallback_requires_consent_and_declared_price():
    cpu = Stub("cpu", ProviderError("OOM"))
    remote = Stub("remote", Proposal("top.sv", "module top; endmodule", "candidate", 10, 3), location=Location.CLOUD)
    sparse = ProviderChain([("cpu", cpu, None), ("remote", remote, None)],
                           UsageLedger(ProviderLimits.parse({"max_cost_microusd": 10})), {"OOM"}, task="generate")
    with pytest.raises(ValueError, match="explicit source sharing"):
        ModelRoutes().describe(sparse, False)
    from rtl_engine.configuration import load_config
    original = load_config(PROJECT / "configs/alu4_ppa_validation.json")
    with pytest.raises(ValueError, match="explicit source sharing"):
        optimize(original, "reference.sv", sparse, None, None, None, None)
    assert ModelRoutes().describe(sparse, True)["mode"] == "HYBRID"
    with pytest.raises(ProviderError, match="PRICE_UNAVAILABLE"):
        sparse.propose(REQUEST, budget())
    assert len(remote.answers) == 1
    pricing = parse_prices({"input_usd_per_million": 2, "output_usd_per_million": 5})
    funded = ProviderChain([("remote", remote, pricing)], UsageLedger(ProviderLimits.parse({"max_cost_microusd": 5000})), set(), task="generate")
    assert funded.propose(REQUEST, budget()).label == "candidate"
    assert funded.last_calls[0]["cost_microusd"] == 35


def test_timeout_fallback_cancellation_and_cycle_rejection():
    slow = Stub("slow", ExecutionStopped("TIMEOUT"))
    ok = Stub("ok", Abstention("UNSURE_SEMANTICS"))
    shared = UsageLedger(ProviderLimits())
    with pytest.raises(ValueError, match="unique"):
        ProviderChain([("loop", slow, None), ("loop", slow, None)], shared, {"TIMEOUT"}, task="generate")
    chain = ProviderChain([("slow", slow, None), ("ok", ok, None)], shared, {"TIMEOUT"}, task="generate")
    assert isinstance(chain.propose(REQUEST, budget()), Abstention)
    assert [r["status"] for r in chain.last_calls] == ["TIMEOUT", "ABSTAIN"]
    canceled = budget()
    canceled.cancel.set()
    with pytest.raises(ExecutionStopped, match="CANCELLED"):
        chain.propose(REQUEST, canceled)


def test_managed_concurrency_wait_obeys_budget():
    with managed_slot(budget()):
        with pytest.raises(ExecutionStopped, match="TIMEOUT"), managed_slot(budget(0.01)):
            pytest.fail("Second managed resource lease admitted")
    with managed_slot(budget()):
        pass


def test_unreachable_endpoint_is_sanitized(monkeypatch):
    def denied(*_):
        raise ConnectionRefusedError("do not expose endpoint diagnostics")

    monkeypatch.setattr("rtl_engine.candidate_providers.provider_connection", denied)
    captured = []

    class Pipe:
        send = staticmethod(captured.append)

        def close(self):
            pass

    _generate_chat(Pipe(), ("https", "example.test", 443, "/v1/chat/completions"), {}, "secret-fixture", 1)
    assert captured == [("REMOTE_ENDPOINT_UNAVAILABLE", None)]


@pytest.mark.parametrize("reply", [{"decision": "PROVIDE", "ranking": ["b", "a"]},
                                   {"decision": "ABSTAIN"}, {"decision": "PROVIDE", "ranking": ["a", "unknown"]},
                                   {"decision": "PROVIDE", "ranking": ["a", "b"], "tool_result": "FAKE_PASS"}])
def test_ranking_advice_must_match_offered_candidates(reply):
    chain = ProviderChain([("rank", Stub("model", reply), None)], UsageLedger(ProviderLimits()), set(), task="ranking")
    data = {"candidates": {"a": {"shape": "and"}, "b": {"shape": "or"}}}
    if reply == {"decision": "ABSTAIN"}:
        assert isinstance(chain.advisory("ranking", data, budget()), Abstention)
    elif reply == {"decision": "PROVIDE", "ranking": ["b", "a"]}:
        assert chain.advisory("ranking", data, budget())["scope"] == "UNTRUSTED_ADVICE"
    else:
        with pytest.raises(ProviderError, match="INVALID_RESPONSE"):
            chain.advisory("ranking", data, budget())


def test_api_catalog_budget_and_remote_isolation(tmp_path):
    routes = tmp_path / "routes.json"
    routes.write_text(json.dumps({"schema_version": 2, "providers": {"local": {"adapter": "deterministic_regions"},
        "outside": {"adapter": "cloud", "model": "remote", "endpoint": "https://example.test/private/chat/completions",
                    "key_env": "TEST_RTL_PRIVATE_NAME"}}, "roles": {"generate": ["local"]},
        "generator_choices": {"cloud": ["outside"]}, "budget": {"calls": 2}}))
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps({"schema_version": 1, "profiles": {"alu": {"manifest": str(PROJECT / "configs/alu4_ppa_validation.json"),
        "target_file": "reference.sv", "operations": ["optimize"], "model_routes": str(routes)}}}))
    engine = JobEngine(load_job_profiles(path), ExperimentStore(tmp_path / "index.sqlite3"))
    request = {"profile": "alu", "operation": "optimize"}
    catalog = str(engine.provider_catalog())
    assert "private/chat" not in catalog and "TEST_RTL_PRIVATE_NAME" not in catalog
    assert engine.provider_health({"profile": "alu", "provider": "outside"})["status"] == "NOT_RUN"
    with pytest.raises(ValueError, match="REMOTE_SOURCE_PERMISSION_REQUIRED"):
        engine.request({**request, "model_provider": "cloud"})
    with pytest.raises(ValueError, match="INVALID_PROVIDER_BUDGET"):
        engine.request({**request, "provider_budget": {"calls": 9}})
    selection = engine.request({**request, "model_provider": "cloud", "provider_budget": {"calls": 1}, "allow_remote_source": True})
    assert selection["model_provider"] == "cloud" and selection["provider_budget"] == {"calls": 1}
    generator, _ = load_model_routes(routes, "cloud")
    assert generator.identity.location == Location.CLOUD


def test_scoped_wrong_file_and_native_fail_cannot_become_ec14_winner(tmp_path):
    from rtl_engine.configuration import load_config

    config = load_config(PROJECT / "configs/alu4_ppa_validation.json")
    manifest = {"schema_version": 1, "mode": "area", "scope": {"kind": "module", "target": "alu4"}}
    bad = FileProvider((("bad", "reference.sv", PROJECT / "benchmarks/alu4/incorrect_shift.sv"),))

    class Scoped(FileProvider):
        def propose(self, request, limit):
            if request.attempt == 1:
                return Proposal("wrong_instance.sv", request.reference_rtl, "wrong_scope")
            return bad.propose(replace(request, attempt=1), limit)

    provider = ProviderChain([("files", Scoped(()), None)], UsageLedger(ProviderLimits()), set(), task="generate")
    result = optimize(config, "reference.sv", provider, ObjectivePlan.parse(manifest), Limits(2, 30, 15),
                      ExperimentStore(tmp_path / "runs.sqlite3"), tmp_path / "runs", model_routes=ModelRoutes())
    assert [a["status"] for a in result["attempts"]] == ["INVALID_CANDIDATE", "FAIL"]
    assert result["trials"][1]["counterexample_replay"]["status"] == "PASS"
    assert result["objective_result"]["observations"][1]["status"] == "REJECTED"
    assert result["best"]["name"] == "reference"

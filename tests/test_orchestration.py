"""EC-16 role sequencing, native authority and managed runtime boundaries."""
import json
from pathlib import Path
import sys
import tempfile
from threading import Event
import time

import pytest

from rtl_engine.candidate_providers import (Abstention, CandidateRequest, CandidateReview, FileProvider,
                                            Location, Proposal, ProviderError, ProviderIdentity, bound_payload)
from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import ExecutionBudget, ExecutionStopped, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.job_service import JobEngine, load_job_profiles
from rtl_engine.local_model import ManagedLlama, llama_command, llama_process, native_offload
from rtl_engine.model_routes import ModelRoutes
from rtl_engine.objectives import ObjectivePlan
from rtl_engine.optimization import Limits, optimize
from rtl_engine.orchestration import OrchestrationPlan
from rtl_engine.provider_policy import ProviderChain, ProviderLimits, UsageLedger


def budget(seconds=10, event=None):
    return ExecutionBudget(time.monotonic() + seconds, event or Event())


class Model:
    def __init__(self, name, verdict="NO_CONCERNS"):
        self.identity = ProviderIdentity("test_model", Location.LOCAL, name)
        self.verdict = verdict
        self.requests = []

    def propose(self, request, limit):
        limit.check()
        bound_payload({"messages": [], "max_tokens": 32})
        self.requests.append(request)
        if request.seed:
            return Proposal(request.target_file, (PROJECT / "benchmarks/alu4/shared_arithmetic.sv").read_text(), "repair", 8, 8)
        return Abstention("UNSURE_SEMANTICS", 8, 8)

    def review(self, request, rtl, limit):
        limit.check()
        bound_payload({"messages": [], "max_tokens": 32})
        return CandidateReview(self.verdict, ("WIDTH_SIGN",) if self.verdict == "CONCERNS" else (), 8, 8)

    def advisory(self, _instructions, prompt, _schema, limit):
        limit.check()
        bound_payload({"messages": [], "max_tokens": 32})
        facts = json.loads(prompt)
        answer = {"ranking": list(facts["candidates"])} if "candidates" in facts else {"summary": "Controlled advisory fixture"}
        return {"decision": "PROVIDE", **answer}, 8, 8


def chain(task, model, ledger):
    return ProviderChain([(model.identity.model or "files", model, None)], ledger, set(), task=task)


def test_critiques_cannot_promote_native_failure_and_repair_requires_bound_replay(tmp_path):
    config = load_config(PROJECT / "configs/alu4_ppa_validation.json")
    objective = ObjectivePlan.parse({"schema_version": 1, "mode": "area",
                                    "scope": {"kind": "module", "target": "alu4"}})
    ledger = UsageLedger(ProviderLimits(calls=10))
    analyzer, critic, peer, repairer = Model("analysis"), Model("first"), Model("second", "CONCERNS"), Model("repair")
    repairer.provider_ledger = UsageLedger(ProviderLimits(calls=1))
    fixture = FileProvider((FileProvider.from_config(config, "reference.sv").candidates[1],))
    routes = ModelRoutes(chain("repair", repairer, ledger), chain("review", critic, ledger),
                         tasks={task: chain(task, analyzer, ledger) for task in ("analysis", "cex_analysis", "ranking", "explanation")},
                         critics=(chain("review", peer, ledger),),
                         orchestration=OrchestrationPlan("critique_repair", 1, 1))
    result = optimize(config, "reference.sv", chain("generate", fixture, ledger), objective,
                      Limits(2, 40, 15, 2), ExperimentStore(tmp_path / "index.sqlite3"), tmp_path / "runs", model_routes=routes)
    first, repaired = result["attempts"]
    assert first["status"] == "FAIL" and first["critique_consensus"]["status"] == "CONFLICT"
    assert repaired["model_call"]["role"] == "repair" and "review" not in repaired
    assert result["orchestration"]["recommended_priority"][0] == first["name"]
    assert result["objective_result"]["selected"] != first["name"]
    assert not result["objective_result"]["observations"][1]["fully_accepted"]
    assert result["objective_result"]["observations"][2]["gates"]["rtl_to_mapped"] == "PASS"
    assert result["objective_result"]["observations"][2]["gates"]["binding"] == "PASS"
    assert [e["role"] for e in result["orchestration"]["events"]] == [
        "analysis", "generate", "review", "review", "cex_analysis", "repair", "ranking", "explanation"]
    request, = repairer.requests
    assert request.seed.counterexample.mismatched_outputs
    assert request.prior_review is None
    assert request.orchestration_context["candidate_sha256"] == result["trials"][1]["source_sha256"]
    for item in repaired["model_call"]["counterexample_evidence"].values():
        assert sha256(Path(result["run_directory"]) / item["path"]) == item["sha256"]
    assert result["eda_evaluations"] == 2 and result["orchestration"]["repair_rounds"] == 1


def test_per_model_budget_is_shared_across_roles():
    model = Model("shared")
    model.provider_ledger = UsageLedger(ProviderLimits(calls=1, total_seconds=5))
    shared = UsageLedger(ProviderLimits(calls=5))
    assert chain("analysis", model, shared).advisory("analysis", {"module": "a", "facts": {}}, budget())
    generator = chain("generate", model, shared)
    with pytest.raises(ProviderError, match="PROVIDER_BUDGET_EXCEEDED"):
        generator.propose(CandidateRequest("a", "a.sv", "", "sha", "area", 1, ()), budget())
    assert generator.last_calls[0]["transport_calls"] == 0
    assert shared.calls == model.provider_ledger.calls == 1


@pytest.mark.parametrize("options", [{"mode": "unbounded"}, {"mode": "single_model", "max_repair_rounds": True},
                                     {"mode": "single_model", "max_critique_rounds": 5},
                                     {"mode": "single_model", "max_repair_rounds": 1}])
def test_orchestration_rejects_unbounded_or_unbound_roles(options):
    with pytest.raises(ValueError):
        OrchestrationPlan.parse(options, {"generate": ["a"]}, [])


def test_advisory_remote_authorization_reaches_api_generator_choice(tmp_path):
    routes = {"schema_version": 2,
              "providers": {"local": {"adapter": "llama_cpp", "model": "a"},
                            "remote": {"adapter": "cloud", "model": "b", "endpoint": "https://provider.example/v1/chat/completions"}},
              "roles": {"generate": ["local"], "analysis": ["remote"]},
              "generator_choices": {"local_cpu": ["local"]},
              "orchestration": {"mode": "sequential_multi_model"}}
    route_path = tmp_path / "routes.json"
    route_path.write_text(json.dumps(routes))
    profile_path = tmp_path / "profiles.json"
    profile_path.write_text(json.dumps({"schema_version": 1, "profiles": {"pilot": {
        "manifest": str(PROJECT / "configs/alu4_ppa_validation.json"), "operations": ["optimize"],
        "target_file": "reference.sv", "model_routes": "routes.json"}}}))
    engine = JobEngine(load_job_profiles(profile_path), None)
    data = {"profile": "pilot", "operation": "optimize", "model_provider": "local_cpu"}
    with pytest.raises(ValueError, match="REMOTE_SOURCE_PERMISSION_REQUIRED"):
        engine.request(data)
    assert engine.request(data | {"allow_remote_source": True})["allow_remote_source"]
    catalogue = json.dumps(engine.provider_catalog())
    assert "provider.example" not in catalogue and "RTL_MODEL_API_KEY" not in catalogue


def test_ranker_cannot_return_fabricated_candidate():
    model = Model("ranker")
    model.advisory = lambda *args: ({"decision": "PROVIDE", "ranking": ["nonexistent"]}, 4, 4)
    ranker = chain("ranking", model, UsageLedger(ProviderLimits()))
    with pytest.raises(ProviderError, match="INVALID_RESPONSE"):
        ranker.advisory("ranking", {"candidates": {"real": {"snapshot_sha256": "real"}}}, budget())


@pytest.fixture
def managed_lock(monkeypatch, tmp_path):
    asset = tmp_path / "model.gguf"
    asset.write_bytes(b"controlled native asset placeholder")
    monkeypatch.setattr("rtl_engine.local_model.pinned_file", lambda p: asset)
    return {"model": {"alias": "qwen", "file": "model.gguf", "sha256": "a"}, "runtime": {"server": "llama-server", "release": "test"}}


def test_gpu_configuration_and_estimate_are_exposed_without_claiming_native_use(managed_lock, monkeypatch):
    args = dict(lock=managed_lock, context=4096, threads=4, quantization="Q4_K_M")
    full = ManagedLlama(**args, device="gpu")
    part = ManagedLlama(**args, device="gpu", gpu_layers=8)
    for provider, expected in ((full, "999"), (part, "8")):
        command = llama_command(managed_lock, 1234, 4096, 4, "gpu", provider.gpu_layers)
        assert command[command.index("--n-gpu-layers") + 1] == expected
    monkeypatch.setattr("rtl_engine.local_model.hardware", lambda: {"available_ram_bytes": 2**34, "gpus": []})
    assert full.health(budget())["status"] == "GPU_UNAVAILABLE"
    monkeypatch.setattr("rtl_engine.local_model.hardware", lambda: {"available_ram_bytes": 2**34, "gpus": [{"free_vram_bytes": 2**20}]})
    assert part.health(budget())["status"] == "RESOURCE_BUDGET_EXCEEDED"
    assert part.capability()["estimated_vram_bytes"] and "observed_peak_vram_bytes" not in part.capability()
    with pytest.raises(ValueError):
        ManagedLlama(**args, device="cpu", gpu_layers=8)


def test_offload_count_comes_from_native_log_field():
    with tempfile.TemporaryFile() as log:
        log.write(b"load_tensors: offloaded 8/25 layers to GPU\n")
        log.flush()
        assert native_offload(log) == {"offloaded_layers": 8, "total_layers": 25}


@pytest.mark.parametrize(("source", "code"), [
    ("import sys; sys.exit('CUDA failed to allocate: out of memory')", "OOM"),
    ("import sys; sys.exit('runtime startup failed')", "LOCAL_RUNTIME_ERROR"),
])
def test_startup_failure_runs_cleanup_without_leaking_log(source, code):
    with tempfile.TemporaryFile() as log:
        receipt = {}
        with pytest.raises(ProviderError, match=code):
            with llama_process([sys.executable, "-c", source, "--port", "65534", "--n-gpu-layers", "0"], budget(), log, receipt):
                pytest.fail("Failed runtime reached inference")
    assert receipt["unloaded"] and "native_log" not in receipt


@pytest.mark.parametrize("status", ["TIMEOUT", "CANCELLED"])
def test_timeout_and_cancellation_release_runtime(tmp_path, status):
    marker = tmp_path / "pid"
    body = f"import pathlib, os, time; pathlib.Path({str(marker)!r}).write_text(str(os.getpid())); time.sleep(30)"
    stop = Event()
    started = time.monotonic()

    def cancel_when_started():
        while not marker.exists() and time.monotonic() - started < 1:
            time.sleep(0.01)
        stop.set()

    if status == "CANCELLED":
        from threading import Thread
        Thread(target=cancel_when_started, daemon=True).start()
    with tempfile.TemporaryFile() as log:
        receipt = {}
        with pytest.raises(ExecutionStopped, match=status):
            with llama_process([sys.executable, "-c", body, "--port", "65534", "--n-gpu-layers", "0"],
                               budget(1, stop), log, receipt):
                pytest.fail("Sleeping process reached inference")
    assert receipt["unloaded"] and not Path("/proc", marker.read_text()).exists()


def test_managed_cuda_loader_does_not_inherit_library_path(tmp_path, monkeypatch):
    from rtl_engine.local_model import library_directory, runtime_environment

    libraries = tmp_path / ".tools" / "cuda" / "libs"
    libraries.mkdir(parents=True)
    monkeypatch.setattr("rtl_engine.local_model.PROJECT", tmp_path)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/unverified")
    locked = {"runtime": {"libraries": {"root": ".tools/cuda", "search": "libs"}}}
    assert runtime_environment(library_directory(locked))["LD_LIBRARY_PATH"] == str(libraries)
    assert "LD_LIBRARY_PATH" not in runtime_environment()
    locked["runtime"]["libraries"]["search"] = "../"
    with pytest.raises(ValueError, match="search directory"):
        library_directory(locked)

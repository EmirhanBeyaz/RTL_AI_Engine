"""Reference selection and bounded advice gates exercised without launching EDA."""
import json
from types import SimpleNamespace

import pytest

from rtl_engine.candidate_providers import Location, ProviderError, ProviderIdentity
from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import sha256
from rtl_engine.experiment_manager import fingerprint
from rtl_engine.job_service import JobEngine, load_job_profiles
from rtl_engine.provider_policy import ProviderChain, ProviderLimits, UsageLedger
from test_job_api import http


def test_baseline_does_not_accept_optimization_or_remote_settings():
    engine = JobEngine(load_job_profiles(PROJECT / "configs/demo_job_profiles.json"), None)
    request = {"operation": "baseline", "profile": "alu4"}
    prepared = engine.request(request)
    assert prepared["operation"] == "baseline" and prepared["allow_remote_source"] is False
    for field, value in (("objective_policy", {}), ("allow_remote_source", True), ("export_selected", True)):
        with pytest.raises(ValueError, match="INVALID_BASELINE_REQUEST"):
            engine.request({**request, field: value})


def test_reference_rejects_wrong_source_and_unproven_measurements(tmp_path):
    engine = JobEngine(load_job_profiles(PROJECT / "configs/demo_job_profiles.json"), None)
    profile = engine.profiles["alu4"]
    config = load_config(profile.manifest)
    ref = config.reference
    spec = config.measurement
    context = {"technology_sha256": spec.technology_sha256, "liberty_sha256": spec.technology["liberty_sha256"],
               "sdc_sha256": spec.sdc_sha256, "clock": spec.clock, "mapping": spec.mapping}
    reference = {"name": "reference", "source_sha256": "a" * 64,
                 "source_manifest": {"files": ref.files, "include_dirs": ref.include_dirs, "defines": ref.defines,
                                     "dependencies": ref.dependencies,
                                     "file_sha256": {f.relative_path: sha256(f.path) for f in ref.members}},
                 "technology_measurement": {"status": "PASS", "context_sha256": fingerprint(context),
                                            "postmap_verification": {"status": "PASS"}, "artifact_binding": {"status": "PASS"},
                                            "metrics": {"standard_cell_area_um2": 12, "delay_ns": 0.5, "power_mw": 999}}}
    native = {"top": config.top, "config": config.as_dict(), "trials": [reference], "measurement_context": context,
              "sources_unchanged": True, "measurement_inputs_unchanged": True}
    job = "1" * 32
    path = tmp_path / "jobs" / job / "results.json"
    path.parent.mkdir(parents=True)

    def recent(name, digest):
        assert (name, digest) == (profile.name, profile.digest)
        return [{"id": job, "status": "COMPLETED", "finished_utc": "2026-12-15T12:00:00Z", "operation": "evaluate",
                 "outcome": {"result": {"path": path.name, "size": path.stat().st_size, "sha256": sha256(path)}}}]

    def recorded():
        path.write_text(json.dumps(native))
        return engine.baseline("alu4", SimpleNamespace(root=tmp_path, reference_jobs=recent))

    current = recorded()
    assert current["status"] == "MEASURED" and current["metrics"] == {"standard_cell_area_um2": 12, "delay_ns": 0.5}
    reference["technology_measurement"]["postmap_verification"]["status"] = "UNKNOWN"
    assert recorded()["status"] == "NOT_MEASURED"
    reference["technology_measurement"]["postmap_verification"]["status"] = "PASS"
    reference["source_manifest"]["file_sha256"][ref.files[0]] = "b" * 64
    assert recorded()["status"] == "NOT_MEASURED"


def test_workbench_preference_requires_token_and_only_accepts_supported_language(tmp_path):
    server = SimpleNamespace(server_port=8765, token="test-token-0123456789-abcdefghijklmnopqrstuvwxyz",
                             queue=SimpleNamespace(root=tmp_path), workbench=True)
    path = "/v1/workbench-preferences"
    assert http(server, "GET", path, token=None)[0] == 401
    assert http(server, "GET", path) == (200, {"language": None})
    assert http(server, "POST", path, {"language": "de"})[0] == 400
    assert http(server, "POST", path, {"language": "tr"}) == (200, {"language": "tr"})
    assert http(server, "GET", path) == (200, {"language": "tr"})
    assert http(server, "POST", path, {"help_seen": 1})[0] == 400
    assert http(server, "POST", path, {"help_seen": True}, token=None)[0] == 401
    assert http(server, "POST", path, {"help_seen": True}) == (200, {"language": "tr", "help_seen": True})
    assert http(server, "POST", path, {"language": "en"}) == (200, {"language": "en", "help_seen": True})
    assert http(server, "GET", path) == (200, {"language": "en", "help_seen": True})


def test_local_objective_advice_excludes_unvalidated_settings():
    from threading import Event
    from time import monotonic
    from rtl_engine.execution import ExecutionBudget

    class Advisor:
        identity = ProviderIdentity("test", Location.LOCAL, "local")
        payload = {"objective": "performance"}

        def advisory(self, _instructions, _prompt, schema, _budget):
            assert schema["properties"]["objective"]["enum"] == ["area", "performance", "abstain"]
            return self.payload, 5, 5

    provider = Advisor()
    chain = ProviderChain((("local", provider, None),), UsageLedger(ProviderLimits()), set(), task="analysis")
    budget = ExecutionBudget(monotonic() + 10, Event())
    assert chain.recommend_objective({}, budget) == {"objective": "performance"}
    provider.payload = {"objective": "area", "max_area_um2": 1}
    with pytest.raises(ProviderError, match="INVALID_RESPONSE"):
        chain.recommend_objective({}, budget)

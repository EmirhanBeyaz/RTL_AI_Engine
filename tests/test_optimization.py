"""The optimization entry point must preserve proof and artifact boundaries."""
from pathlib import Path
from threading import Event, Timer
import json
import sys
import time

import pytest

from rtl_engine.candidate_providers import (
    FileProvider, Location, Proposal, ProviderError,
    ProviderIdentity, _generate_local,
)
from rtl_engine.candidate_scope import module_text
from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import ExecutionBudget, ExecutionStopped, execution_budget, run_command, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.objectives import ObjectivePlan
from rtl_engine.optimization import AREA, ARRIVAL, ConstrainedMinimum, Limits, optimize


@pytest.fixture
def setup(tmp_path):
    config = load_config(PROJECT / "configs/alu4_ppa_validation.json")
    store = ExperimentStore(tmp_path / "experiments.sqlite3")
    return config, store, tmp_path / "runs"


def files(config):
    return [(candidate.name, "reference.sv", candidate.source_set.members[0].path)
            for candidate in config.candidates]


def run(setup, provider, **kwargs):
    config, store, root = setup
    return optimize(config, "reference.sv", provider, ConstrainedMinimum(),
                    kwargs.pop("limits", Limits(8, 90, 30)), store, root, **kwargs)


def test_real_equivalence_selection_negative_and_duplicates(setup):
    config, store, _ = setup
    first, bad = files(config)
    before = sha256(config.reference.members[0].path)
    provider = FileProvider([first, first, bad, ("unchanged", "reference.sv", config.reference.members[0].path)])
    result = run(setup, provider)
    assert result["status"] == "IMPROVED", result["attempts"]
    assert [a["status"] for a in result["attempts"]] == [
        "VERIFIED_IMPROVEMENT", "DUPLICATE", "FAIL", "DUPLICATE"]
    assert result["attempts"][1]["duplicate_of"] == "candidate_0001"
    assert result["attempts"][3]["duplicate_of"] == "reference"
    assert result["stop_reason"] == "PROVIDER_EXHAUSTED"
    snapshot = Path(result["run_directory"]) / result["best"]["snapshot"] / "reference.sv"
    assert sha256(snapshot) == sha256(first[2])
    assert sha256(config.reference.members[0].path) == before
    reference, winner, rejected = result["trials"]
    assert winner["verification_binding"]["candidate_sha256"] == result["best"]["source_sha256"]
    assert winner["verification_binding"]["contract_sha256"] == result["verification_contract_sha256"]
    assert winner["technology_measurement"]["postmap_verification"]["status"] == "PASS"
    assert winner["technology_measurement"]["artifact_binding"]["status"] == "PASS"
    assert winner["technology_measurement"]["metrics"][AREA] < reference["technology_measurement"]["metrics"][AREA]
    assert rejected["counterexample_replay"]["status"] == "PASS"
    assert "technology_measurement" not in rejected
    saved = store.get(result["run_id"])
    assert saved["attempts"] == result["attempts"]
    assert saved["best"] == result["best"]


def test_no_improvement_and_candidate_budget(setup):
    config, _, _ = setup
    result = run(setup, FileProvider([files(config)[1], files(config)[0]]), limits=Limits(1, 60, 30))
    assert result["status"] == "NO_IMPROVEMENT"
    assert result["best"]["name"] == "reference"
    assert result["stop_reason"] == "CANDIDATE_LIMIT"
    assert [a["status"] for a in result["attempts"]] == ["FAIL"]


def test_verified_candidate_does_not_claim_an_unselected_objective_gain(setup):
    config, store, root = setup
    policy = ObjectivePlan.parse({"schema_version": 1, "mode": "performance",
                                  "scope": {"kind": "module", "target": config.top}})
    result = optimize(config, "reference.sv", FileProvider(files(config)[:1]),
                      policy, Limits(1, 60, 30), store, root)
    assert result["status"] == "NO_IMPROVEMENT" and result["best"]["name"] == "reference"
    candidate = result["trials"][1]
    assert candidate["equivalence"]["status"] == "PASS"
    assert candidate["status"] == "VERIFIED_NO_IMPROVEMENT" and candidate["eligible"] is False


def test_strategy_can_stop_after_observing_verified_feedback(setup):
    class StopAfterFirst:
        name = "stop_after_first"

        def next_request(self, request):
            if not request.feedback:
                return request
            assert request.feedback[0].formal_status == "PASS"
            assert request.feedback[0].area_um2 > 0
            return None

    result = run(setup, FileProvider(files(setup[0])), strategy=StopAfterFirst())
    assert result["status"] == "IMPROVED"
    assert result["strategy"] == "stop_after_first"
    assert result["stop_reason"] == "STRATEGY_STOP"
    assert result["ranked_candidates"] == ["candidate_0001"]
    assert len(result["attempts"]) == 1


@pytest.mark.parametrize("verdict", ["UNKNOWN", "TIMEOUT"])
def test_unproven_status_never_selected(setup, monkeypatch, verdict):
    def equivalent(runner, name, reference, candidate):
        path = runner.directory / "trials" / name / "equivalence.eqy"
        path.write_text("[fixture]")
        return {"status": verdict, "config_sha256": sha256(path)}
    monkeypatch.setattr(EDARunner, "equivalent", equivalent)
    result = run(setup, FileProvider(files(setup[0])[:1]))
    assert result["status"] == "NO_IMPROVEMENT"
    assert result["attempts"][0]["status"] == verdict
    assert result["best"]["name"] == "reference"
    assert "technology_measurement" not in result["trials"][1]


def test_candidate_deadline_stops_running_tool_and_records_timeout(setup, monkeypatch):
    lint = EDARunner.lint
    def slow_candidate(runner, name, snapshot):
        if name != "reference":
            runner.command([sys.executable, "-c", "import time; time.sleep(30)"],
                           "trials/candidate_0001/slow.log")
        return lint(runner, name, snapshot)
    monkeypatch.setattr(EDARunner, "lint", slow_candidate)
    result = run(setup, FileProvider(files(setup[0])[:1]), limits=Limits(1, 30, 1))
    assert result["status"] == "NO_IMPROVEMENT"
    assert result["attempts"][0]["status"] == "TIMEOUT"
    receipt = Path(result["run_directory"]) / "trials/candidate_0001/slow.command.json"
    assert json.loads(receipt.read_text())["status"] == "TIMEOUT"


def test_ranking_is_deterministic_and_enforces_area_cap():
    def trial(area, delay):
        return {"technology_measurement": {"feasible": True, "metrics": {AREA: area, ARRIVAL: delay}}}
    reference = trial(10, 2)
    eligible = [trial(11, 1.8), trial(10.5, 1.6), trial(12, 1.2), trial(9, 2.1)]
    timing = ConstrainedMinimum(ARRIVAL, 11)
    assert sorted(filter(lambda t: timing.accepts(t, reference), eligible), key=timing.score) == [eligible[1], eligible[0]]
    area = ConstrainedMinimum()
    assert area.accepts(eligible[3], reference)
    assert not area.accepts(reference, reference)


@pytest.mark.parametrize("extra", [
    '`include "/tmp/outside.sv"', 'initial $system("touch /tmp/outside");',
    'assign y = 1\'bx;', '(* blackbox *)', 'assign top.other = 1;',
    '/* verilator lint_off WIDTH */', '/* synthesis translate_off */',
    'endmodule module unapproved;',
])
def test_rejects_unsafe_or_out_of_scope_source(extra):
    with pytest.raises(ValueError):
        module_text(f"module top; {extra} endmodule", "top", untrusted=True)


def test_provider_errors_and_invalid_candidate_are_recorded_without_raw_provider_payload(setup):
    class Provider:
        identity = ProviderIdentity("test", Location.LOCAL)
        def propose(self, request, budget):
            if request.attempt == 1:
                raise RuntimeError("sensitive diagnostic")
            if request.attempt == 2:
                return Proposal("../different.sv", "untrusted payload", "invalid")
            if request.attempt == 3:
                raise ProviderError("HTTP_ERROR")
            assert [entry.status for entry in request.feedback] == [
                "PROVIDER_ERROR", "INVALID_CANDIDATE", "PROVIDER_ERROR"]
            return None
    result = run(setup, Provider())
    assert result["status"] == "NO_IMPROVEMENT"
    assert [a["status"] for a in result["attempts"]] == [
        "PROVIDER_ERROR", "INVALID_CANDIDATE", "PROVIDER_ERROR"]
    for forbidden in ("sensitive diagnostic", "untrusted payload"):
        assert forbidden not in Path(result["result_path"]).read_text()


def test_remote_provider_requires_consent_before_receiving_rtl(setup):
    class Provider:
        identity = ProviderIdentity("test", Location.SERVER)
        def propose(self, request, budget):
            pytest.fail("Unauthorized remote call")
    with pytest.raises(ValueError, match="source sharing"):
        run(setup, Provider())


def test_cancelled_run_is_finalized_without_calling_provider(setup):
    class Provider:
        identity = ProviderIdentity("test", Location.LOCAL)
        def propose(self, request, budget):
            pytest.fail("Cancelled run called a provider")
    cancel = Event()
    cancel.set()
    result = run(setup, Provider(), cancel=cancel)
    assert result["status"] == setup[1].get(result["run_id"])["status"] == "CANCELLED"
    assert result["attempts"] == []


def test_cancel_kills_tool_process_group_even_if_child_ignores_sigterm(tmp_path):
    child_pid = tmp_path / "descendant.pid"
    child_code = ("import os,signal,time;from pathlib import Path;"
                  "signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                  f"Path({str(child_pid)!r}).write_text(str(os.getpid()));time.sleep(30)")
    parent_code = f"import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',{child_code!r}]);time.sleep(30)"
    cancel = Event()
    timer = Timer(0.8, cancel.set)
    timer.start()
    try:
        with execution_budget(ExecutionBudget(time.monotonic() + 5, cancel)):
            with pytest.raises(ExecutionStopped, match="CANCELLED"):
                run_command([sys.executable, "-c", parent_code], tmp_path, tmp_path / "tool.log")
    finally:
        timer.cancel()
        timer.join()
    pid = int(child_pid.read_text())
    stat = Path(f"/proc/{pid}/stat")
    deadline = time.monotonic() + 2
    while True:
        try:
            if stat.read_text().split(") ", 1)[1][0] == "Z":
                break
        except FileNotFoundError:
            break
        assert time.monotonic() < deadline, "Tool descendant survived group cancellation"
        time.sleep(0.02)
    assert json.loads((tmp_path / "tool.command.json").read_text())["status"] == "CANCELLED"


def test_global_runtime_budget_includes_baseline(setup, monkeypatch):
    def slow_tools(runner):
        runner.command([sys.executable, "-c", "import time; time.sleep(30)"], "slow_baseline.log")
    monkeypatch.setattr(EDARunner, "inspect_tools", slow_tools)
    result = run(setup, FileProvider(files(setup[0])), limits=Limits(2, 0.5, 30))
    assert result["status"] == "TIMEOUT"
    assert result["attempts"] == []
    assert result["best"] is None


def test_mutated_measured_artifact_revokes_selection(setup, monkeypatch):
    measure = EDARunner.measure_technology
    def changed(runner, name, snapshot, ports):
        result = measure(runner, name, snapshot, ports)
        if name != "reference" and result["status"] == "PASS":
            path = runner.directory / "trials" / name / "technology" / "netlist.v"
            assert path.is_file()
            path.write_text(path.read_text() + "// unexpected change\n")
        return result
    monkeypatch.setattr(EDARunner, "measure_technology", changed)
    result = run(setup, FileProvider(files(setup[0])[:1]))
    assert result["status"] == "ERROR"
    assert not result["measurement_inputs_unchanged"]
    assert result["best"] is None


@pytest.mark.parametrize("cloud_disabled", [True, False])
def test_ollama_protocol_checks_local_mode_before_source(monkeypatch, cloud_disabled):
    requests = []
    class Message:
        status = 200
        def __init__(self, value):
            self.value = value
        def read(self, limit):
            return json.dumps(self.value).encode()[:limit]
    class LocalEndpoint:
        def __init__(self, host, port, timeout):
            assert host == "127.0.0.1"
        def request(self, method, path, body=None, headers=None):
            requests.append((method, path, body))
        def getresponse(self):
            if len(requests) == 1:
                return Message({"cloud": {"disabled": cloud_disabled}})
            return Message({"done": True, "response": json.dumps({"rtl": "module top; endmodule"}),
                            "prompt_eval_count": 42, "eval_count": 10})
        def close(self):
            pass
    class Pipe:
        def send(self, message):
            self.message = message
        def close(self):
            pass
    monkeypatch.setattr("rtl_engine.candidate_providers.http.client.HTTPConnection", LocalEndpoint)
    output = Pipe()
    _generate_local(output, 11434, {"model": "installed", "prompt": "RTL"}, 5)
    assert output.message[0] == ("PASS" if cloud_disabled else "LOCAL_ONLY_UNCONFIRMED")
    assert len(requests) == (2 if cloud_disabled else 1)
    assert requests[0][2] is None

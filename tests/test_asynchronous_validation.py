"""Real reset-between-edges counterexamples, replay and pinned IP controls."""
from copy import deepcopy
import json
from pathlib import Path
import shutil

import pytest

from rtl_engine.asynchronous_timing import TIMING_CONTRACT, initial_steps, validate_samples
from rtl_engine.eda_runner import PROJECT, tool_environment
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.sequential_results import trace_samples
from rtl_engine.sequential_runner import evaluate_sequential
from scripts.run_cv32e40p_sequential import run_pilot


@pytest.fixture(scope="module", params=["asynchronous_counter_validation.json", "cv32e40p_obi_sequential_validation.json"])
def real_result(request, tmp_path_factory):
    env = tool_environment()
    if not all(shutil.which(t, path=env["PATH"]) for t in ["yosys", "verilator", "sby", "bitwuzla", "iverilog", "vvp"]):
        pytest.skip("Real asynchronous proof and replay tools unavailable")
    folder = tmp_path_factory.mktemp("asynchronous_real")
    config = load_sequential_config(PROJECT / "configs" / request.param)
    result = evaluate_sequential(config, ExperimentStore(folder / "db.sqlite3"), folder / "runs", env=env)
    return result, config


def test_real_async_equivalence_and_between_edge_failure(real_result):
    result, config = real_result
    assert result["status"] == "PASS", result.get("reason", result["trials"])
    assert result["schema_version"] == 4 and result["config"]["schema_version"] == 2
    reference, positive, negative = result["trials"]
    assert reference["analysis"]["state_bits_by_type"] == {"$adff": reference["analysis"]["state_bits"]}
    assert negative["analysis"]["state_bits_by_type"] == {"$dff": reference["analysis"]["state_bits"]}
    assert positive["equivalence"]["status"] == "PASS" and positive["equivalence"]["induction_passed"]
    assert negative["equivalence"]["status"] == "FAIL" and negative["equivalence"]["rtl_counterexample_confirmed"]
    assert len(positive["reachability"]["cover_traces"]) == 2
    assert len(negative["reachability"]["cover_traces"]) == 2
    replay = negative["counterexample_replay"]
    assert replay["status"] == "PASS" and not replay["internal_state_forced"]
    mismatch = next(m for m in replay["mismatches"] if not m["clock_edge"])
    step = mismatch["step"]
    assert step >= initial_steps(config.proof_context) and mismatch["phase"] in (1, 3)
    reset = config.proof_context["reset"]["port"]
    assert replay["samples"][step]["inputs"][reset] == config.proof_context["reset"]["active_level"]
    assert replay["samples"][step]["rtl_outputs"] == replay["samples"][step]["formal_outputs"]
    assert result["sources_unchanged"] and result["best"] is None and result["comparison_key"] is None
    if config.top == "cv32e40p_obi_interface":
        assert reference["analysis"]["state_bits"] == 76
        assert len(config.proof_context["comparison"]["outputs"]) == 10


def test_sby_uses_event_model_instead_of_async_to_sync_abstraction(real_result):
    result, _ = real_result
    folder = Path(result["run_directory"]) / "trials" / result["trials"][1]["name"]
    recipe = (folder / "prove/model/design_prep.ys").read_text()
    assert "clk2fflogic" in recipe and "async2sync" not in recipe
    assert "multiclock on" in (folder / "prove.sby").read_text()


def test_trace_requires_clock_and_all_input_samples(tmp_path, real_result):
    result, config = real_result
    trial = result["trials"][2]
    trace = Path(trial["equivalence"]["counterexamples"][0])
    corrupted = tmp_path / "missing_clock.vcd"
    clock = config.proof_context["clock"]["port"]
    corrupted.write_text(trace.read_text().replace(" " + clock + " $end", " omitted_clock $end"))
    with pytest.raises(ValueError, match="missing"):
        trace_samples(corrupted, trial["analysis"]["ports"], config.proof_context)


@pytest.mark.parametrize("corruption", ["clock", "edge_data", "reset_release"])
def test_replay_rejects_trace_violating_timing_contract(real_result, corruption):
    result, config = real_result
    context = config.proof_context
    samples = deepcopy(result["trials"][2]["counterexample_replay"]["samples"])
    clock, reset = context["clock"]["port"], context["reset"]["port"]
    if corruption == "clock":
        samples[2]["inputs"][clock] = 0
    elif corruption == "edge_data":
        data_port = next(n for n in samples[2]["inputs"] if n not in (clock, reset))
        samples[2]["inputs"][data_port] = samples[1]["inputs"][data_port] ^ 1
    else:
        samples[3]["inputs"][reset] = 1 - context["reset"]["active_level"]
    with pytest.raises(ValueError):
        validate_samples(samples, context)


@pytest.mark.parametrize("change", ["missing_timing", "wrong_waveform", "ambiguous_release", "old_sampling", "boolean_waveform", "too_short"])
def test_versioned_contract_cannot_silently_change_time_model(tmp_path, change):
    data = json.loads((PROJECT / "configs/asynchronous_counter_validation.json").read_text())
    data["reference"]["root"] = str(PROJECT / "benchmarks/asynchronous_counter")
    for candidate in data["candidates"]:
        candidate["source_set"]["root"] = data["reference"]["root"]
    if change == "missing_timing":
        del data["proof_context"]["timing"]
    elif change == "wrong_waveform":
        data["proof_context"]["timing"]["clock_pattern"] = [0, 1]
    elif change == "ambiguous_release":
        data["proof_context"]["reset"]["after_initial"] = "unconstrained"
    elif change == "old_sampling":
        data["proof_context"]["comparison"]["sampling"] = "before_rising_edge"
    elif change == "boolean_waveform":
        data["proof_context"]["timing"]["clock_pattern"] = [False, False, True, True]
    else:
        data["limits"]["depth"] = 12
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_sequential_config(path)


def test_stale_upstream_lock_stops_platform_before_formal(tmp_path):
    lock = json.loads((PROJECT / "configs/cv32e40p_source.lock.json").read_text())
    lock["commit"] = "0" * 40
    lock_path = tmp_path / "stale.lock.json"
    lock_path.write_text(json.dumps(lock))
    database = tmp_path / "db.sqlite3"
    result = run_pilot(tmp_path / "runs", database, lock_path=lock_path)
    assert result["status"] == "ERROR"
    assert result["stages"]["block"]["status"] == "SKIPPED"
    assert not database.exists()


def test_reference_without_async_state_is_rejected(tmp_path):
    data = json.loads((PROJECT / "configs/asynchronous_counter_validation.json").read_text())
    root = str(PROJECT / "benchmarks/asynchronous_counter")
    data["reference"] = {"root": root, "files": ["synchronous_reset.sv"]}
    data["candidates"] = [{"name": "same", "source_set": data["reference"], "expected_equivalence": "PASS"}]
    path = tmp_path / "synchronous_reference.json"
    path.write_text(json.dumps(data))
    result = evaluate_sequential(load_sequential_config(path), ExperimentStore(tmp_path / "db.sqlite3"), tmp_path / "runs")
    assert result["status"] == "ERROR"
    assert "no asynchronous-reset state" in result["trials"][0]["analysis"]["reason"]
    assert result["trials"][1]["reachability"]["status"] == "SKIPPED"

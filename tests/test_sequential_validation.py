"""Real sequential proof/replay and conservative contract/evidence regressions."""
import json
from pathlib import Path
import shutil

import pytest

from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT, tool_environment
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.sequential_results import classify_sby, trace_samples
from rtl_engine.sequential_runner import evaluate_sequential


def manifest(tmp_path):
    data = json.loads((PROJECT / "configs/sequential_counter_validation.json").read_text())
    data["reference"]["root"] = str(PROJECT / "benchmarks/sequential_counter")
    for candidate in data["candidates"]:
        candidate["source_set"]["root"] = data["reference"]["root"]
    path = tmp_path / "sequential.json"
    path.write_text(json.dumps(data))
    return path, data


@pytest.fixture(scope="module")
def real_result(tmp_path_factory):
    directory = tmp_path_factory.mktemp("sequential_real")
    env = tool_environment()
    if not all(shutil.which(t, path=env["PATH"]) for t in ["yosys", "sby", "bitwuzla", "verilator", "iverilog", "vvp"]):
        pytest.skip("Real sequential proof and replay tools unavailable")
    config = load_sequential_config(PROJECT / "configs/sequential_counter_validation.json")
    store = ExperimentStore(directory / "experiments.sqlite3")
    result = evaluate_sequential(config, store, directory / "runs", env=env)
    return result, config, store


def test_real_unbounded_positive_and_original_rtl_multicycle_failure(real_result):
    result, config, store = real_result
    assert result["status"] == "PASS", result.get("reason", result["trials"])
    assert result["schema_version"] == 3 and result["kind"] == "sequential_equivalence"
    positive, negative = result["trials"][1:]
    assert positive["reachability"]["status"] == negative["reachability"]["status"] == "PASS"
    assert positive["equivalence"]["status"] == "PASS"
    assert positive["equivalence"]["basecase_passed"] and positive["equivalence"]["induction_passed"]
    assert negative["equivalence"]["status"] == "FAIL" and negative["equivalence"]["rtl_counterexample_confirmed"]
    replay = negative["counterexample_replay"]
    assert replay["status"] == "PASS" and not replay["internal_state_forced"]
    first_mismatch = replay["mismatches"][0]["step"]
    assert first_mismatch >= config.proof_context["reset"]["initial_cycles"] + 3
    row = replay["samples"][first_mismatch]
    assert row["rtl_outputs"] == row["formal_outputs"]
    assert row["rtl_outputs"] == {"reference": {"count_o": 3}, "candidate": {"count_o": 2}}
    assert all(t["synthesis"]["status"] == "NOT_RUN" and not t["eligible"] for t in result["trials"])
    assert result["best"] is None and result["sources_unchanged"]
    assert store.get(result["run_id"])["proof_context"] == config.proof_context
    with pytest.raises(ValueError, match="Incompatible"):
        store.compare(result["run_id"], result["run_id"])


@pytest.mark.parametrize("section,field,value", [
    ("clock", "edge", "negedge"), ("clock", "port", "clk_i; shell"),
    ("reset", "kind", "asynchronous"), ("reset", "active_level", True),
    ("reset", "initial_cycles", 0), ("reset", "after_initial", "always_inactive"),
    ("comparison", "latency_cycles", 1), ("comparison", "sampling", "after_edge"),
    ("comparison", "outputs", []), ("environment", "fairness", "strong"),
    ("environment", "constant_inputs", {"rst_ni": 0}),
])
def test_unsupported_or_ambiguous_contract_is_rejected(tmp_path, section, field, value):
    path, data = manifest(tmp_path)
    data["proof_context"][section][field] = value
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_sequential_config(path)


def test_missing_contract_is_not_replaced_with_implicit_assumptions(tmp_path):
    path, data = manifest(tmp_path)
    del data["proof_context"]["initial_state"]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="explicit"):
        load_sequential_config(path)


def test_combinational_command_does_not_silently_enable_sequential_mode():
    with pytest.raises(ValueError):
        load_config(PROJECT / "configs/sequential_counter_validation.json")


def test_missing_tools_record_error_and_no_proof(tmp_path):
    config = load_sequential_config(PROJECT / "configs/sequential_counter_validation.json")
    result = evaluate_sequential(config, ExperimentStore(tmp_path / "db.sqlite3"), tmp_path / "runs", env={"PATH": "/nonexistent"})
    assert result["status"] == "ERROR"
    assert all(t["equivalence"]["status"] == "SKIPPED" for t in result["trials"])
    assert result["best"] is None


def test_actual_induction_only_failure_is_unknown_not_counterexample(tmp_path, real_result):
    path, data = manifest(tmp_path)
    text = '''module enabled_counter(input clk_i, rst_ni, enable_i, output count_o);
reg [7:0] state_q;
always @(posedge clk_i) if (!rst_ni) state_q <= 0; else if (enable_i) state_q <= state_q + 8'd1;
assign count_o = state_q[7];
endmodule
'''
    (tmp_path / "hidden_reference.sv").write_text(text)
    (tmp_path / "hidden_candidate.sv").write_text(text.replace("state_q", "different_state_q"))
    data["reference"] = {"root": ".", "files": ["hidden_reference.sv"]}
    data["candidates"] = [{"name": "hidden_state", "source_set": {"root": ".", "files": ["hidden_candidate.sv"]}, "expected_equivalence": "PASS"}]
    data["parameters"] = {}
    data["limits"]["depth"] = 4
    path.write_text(json.dumps(data))
    result = evaluate_sequential(load_sequential_config(path), ExperimentStore(tmp_path / "db.sqlite3"), tmp_path / "runs")
    trial = result["trials"][1]
    assert result["status"] == "ERROR" and trial["equivalence"]["status"] == "UNKNOWN"
    assert trial["equivalence"]["basecase_passed"] and not trial["equivalence"]["induction_passed"]
    assert not trial["equivalence"]["counterexamples"]  # induction VCD is deliberately excluded
    assert "counterexample_replay" not in trial


@pytest.mark.parametrize("change", ["asynchronous", "derived_clock", "clock_as_data"])
def test_real_unsupported_rtl_model_is_rejected_before_proof(tmp_path, real_result, change):
    path, data = manifest(tmp_path)
    text = (PROJECT / "benchmarks/sequential_counter/reference.sv").read_text()
    if change == "asynchronous":
        text = text.replace("@(posedge clk_i)", "@(posedge clk_i or negedge rst_ni)")
    elif change == "derived_clock":
        text = text.replace("  always_ff", "  wire gated_clock = clk_i & enable_i;\n  always_ff").replace("@(posedge clk_i)", "@(posedge gated_clock)")
    else:
        text = text.replace("else if (enable_i)", "else if (enable_i && clk_i)")
    (tmp_path / "unsupported.sv").write_text(text)
    data["reference"] = {"root": ".", "files": ["unsupported.sv"]}
    data["candidates"] = [{"name": "same", "source_set": data["reference"], "expected_equivalence": "PASS"}]
    path.write_text(json.dumps(data))
    result = evaluate_sequential(load_sequential_config(path), ExperimentStore(tmp_path / "db.sqlite3"), tmp_path / "runs")
    assert result["status"] == "ERROR"
    assert result["trials"][0]["analysis"]["status"] == "ERROR"
    assert result["trials"][1]["equivalence"]["status"] == "ERROR"
    assert result["trials"][1]["reachability"]["status"] == "SKIPPED"


def test_real_wrong_expectation_cannot_relabel_fail_as_pass(tmp_path, real_result):
    path, data = manifest(tmp_path)
    data["candidates"] = [data["candidates"][1]]
    data["candidates"][0]["expected_equivalence"] = "PASS"
    path.write_text(json.dumps(data))
    result = evaluate_sequential(load_sequential_config(path), ExperimentStore(tmp_path / "db.sqlite3"), tmp_path / "runs")
    assert result["status"] == "ERROR"
    assert result["trials"][1]["equivalence"]["status"] == "FAIL"
    assert not result["trials"][1]["expectation_met"]


def test_partial_input_trace_is_not_completed_by_guessing(tmp_path, real_result):
    result, config, _ = real_result
    trial = result["trials"][2]
    trace = Path(trial["equivalence"]["counterexamples"][0])
    incomplete = tmp_path / "partial.vcd"
    incomplete.write_text(trace.read_text().replace("enable_i", "omitted_enable"))
    with pytest.raises(ValueError, match="missing"):
        trace_samples(incomplete, trial["analysis"]["ports"], config.proof_context)


@pytest.mark.parametrize("case,expected", [
    ("bounded_pass", "UNKNOWN"), ("induction_only_fail", "UNKNOWN"),
    ("missing_trace", "UNKNOWN"), ("contradiction", "ERROR"),
    ("tool_error", "ERROR"), ("timeout", "TIMEOUT"),
])
def test_sby_classifier_does_not_overstate_evidence(tmp_path, case, expected):
    engine = tmp_path / "engine_0"
    engine.mkdir()
    (tmp_path / "status").write_text("PASS" if case in {"bounded_pass", "contradiction"} else "ERROR" if case == "tool_error" else "FAIL")
    (engine / "logfile_basecase.txt").write_text("Status: passed" if case == "bounded_pass" else "BMC failed!\nAssert failed")
    (engine / "logfile_induction.txt").write_text("Temporal induction failed!\nAssert failed")
    (engine / "trace_induct.vcd").write_text("induction-only fixture")
    classified = classify_sby(tmp_path, 0 if case == "bounded_pass" else 2,
                              mode="bmc" if case == "bounded_pass" else "prove", timed_out=case == "timeout")
    assert classified["status"] == expected

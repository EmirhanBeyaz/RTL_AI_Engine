"""Real CG-A event proofs, replay, scope and provenance rejection controls."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import re
import shutil

import pytest

from rtl_engine.clock_gate_contract import load_clock_gate_config, validate_clock_gate_design
from rtl_engine.clock_gate_runner import COVERS, read_event_trace, validate_event_samples, run_proof, evaluate_clock_gate
from rtl_engine.eda_runner import PROJECT, EDARunner, tool_environment
from rtl_engine.execution import sha256
from rtl_engine.experiment_store import ExperimentStore
from scripts.run_cv32e40p_clock_gate import run_pilot


CONFIG = PROJECT / "configs/cv32e40p_clock_gate_validation.json"


@pytest.fixture(scope="module")
def real_result(tmp_path_factory):
    env = tool_environment()
    if not all(shutil.which(t, path=env["PATH"]) for t in ("yosys", "verilator", "sby", "bitwuzla", "iverilog", "vvp")):
        pytest.skip("Actual CG-A proof/replay tools unavailable")
    folder = tmp_path_factory.mktemp("clock_gate_real")
    pilot = run_pilot(folder / "pilot", folder / "db.sqlite3", experiment_root=folder / "runs", env=env)
    assert "result_path" in pilot["stages"]["model"], pilot
    result = json.loads(Path(pilot["stages"]["model"]["result_path"]).read_text())
    return pilot, result


def test_real_clock_gate_model_pass_and_source_lock(real_result):
    pilot, result = real_result
    assert pilot["status"] == "PASS_WITH_WARNINGS", pilot.get("reason", result)
    assert pilot["gates"]["CG-A"]["status"] == "PASS"
    assert all(pilot["gates"][gate]["status"] == "NOT_RUN" for gate in ("CG-B", "CG-C", "CG-D", "CG-E"))
    assert pilot["stages"]["source_before"]["verified_files"] == pilot["stages"]["source_after"]["verified_files"] == 341
    assert pilot["generic_model_binding"]["status"] == "PASS"
    assert result["status"] == "PASS" and result["kind"] == "clock_gate_event_equivalence"
    positive = result["trials"][1]
    assert positive["equivalence"]["status"] == "PASS"
    assert positive["equivalence"]["basecase_passed"] and positive["equivalence"]["induction_passed"]
    assert positive["equivalence"]["artifact_binding"]["status"] == "PASS"
    assert result["sources_unchanged"] and result["proof_inputs_unchanged"]
    assert result["resource_summary"]["monitored_commands"] > 0
    assert result["resource_summary"]["max_observed_command_rss_kib"] > 0
    assert all(sha256(Path(p)) == digest for p, digest in result["proof_input_sha256"].items())
    assert result["best"] is None and not result["optimization_success"] and result["comparison_key"] is None
    assert result["trials"][0]["analysis"]["state_bits"] == positive["analysis"]["state_bits"] == 1


def test_all_eight_covers_replay_original_nonblocking_and_blocking_sources(real_result):
    _, result = real_result
    trial = result["trials"][1]
    assert set(trial["reachability"]["reached_covers"]) == set(COVERS)
    assert len(trial["cover_replays"]) == len(trial["reachability"]["cover_traces"]) >= 1
    for replay in trial["cover_replays"]:
        assert replay["status"] == "PASS", replay.get("reason")
        assert not replay["internal_state_forced"] and not replay["mismatches"]
        assert all(s["formal_outputs"] == s["rtl_outputs"] for s in replay["samples"] if s["ready"])
    assert "stopped_two_cycles" in trial["reachability"]["reached_covers"]
    assert "restart_after_stop" in trial["reachability"]["reached_covers"]


@pytest.mark.parametrize("index", [2, 3, 4])
def test_three_real_faults_have_reachable_counterexamples_and_original_replay(real_result, index):
    _, result = real_result
    trial = result["trials"][index]
    assert trial["equivalence"]["status"] == "FAIL" and trial["equivalence"]["rtl_counterexample_confirmed"]
    replay = trial["counterexample_replay"]
    assert replay["status"] == "PASS" and replay["mismatches"] and not replay["internal_state_forced"]
    assert trial["measurement"]["status"] == trial["synthesis"]["status"] == "NOT_RUN"
    if index in (2, 4):
        assert any(m["phase"] == 3 and not m["clock_edge"] for m in replay["mismatches"])
    for mismatch in replay["mismatches"]:
        row = replay["samples"][mismatch["step"]]
        assert row["formal_outputs"] == row["rtl_outputs"]
        assert row["rtl_outputs"]["reference"] != row["rtl_outputs"]["candidate"]


def test_latch_event_recipe_retains_digital_clock_and_scope(real_result):
    _, result = real_result
    folder = Path(result["run_directory"]) / "trials/generic_model"
    recipe = (folder / "prove/model/design_prep.ys").read_text()
    assert "clk2fflogic" in recipe and "async2sync" not in recipe
    assert "multiclock on" in (folder / "prove.sby").read_text()
    reference = result["trials"][0]["lint"]
    assert reference["status"] == "PASS_WITH_WARNINGS" and not reference["lint_clean"]
    assert reference["warnings_by_type"] == {"DECLFILENAME": 1, "COMBDLY": 1}
    assert not reference["unaccepted_warnings"]
    assert "nonblocking" in reference["accepted_warnings"][-1]["reason"]


@pytest.mark.parametrize("corruption", ["missing_input", "unknown_input", "missing_sample", "wrong_width"])
def test_incomplete_or_unknown_witness_is_never_filled(real_result, tmp_path, corruption):
    _, result = real_result
    trace = Path(result["trials"][2]["equivalence"]["counterexamples"][0])
    text = trace.read_text()
    header = re.search(r"\$var wire 1 (\S+) cg_enable \$end", text)
    assert header
    code = re.escape(header[1])
    if corruption == "missing_input":
        text = text.replace(" cg_enable $end", " omitted_enable $end")
    elif corruption == "wrong_width":
        text = text.replace(header[0], header[0].replace("wire 1", "wire 2"))
    else:
        text = re.sub(r"(?m)^b[01] " + code + r"$", "bx " + header[1] if corruption == "unknown_input" else "", text, count=1)
    path = tmp_path / "invalid.vcd"
    path.write_text(text)
    with pytest.raises(ValueError):
        read_event_trace(path)


@pytest.mark.parametrize("change", ["clock", "edge_enable", "phase", "ready"])
def test_replay_rejects_violations_of_the_event_contract(real_result, change):
    _, result = real_result
    samples = deepcopy(result["trials"][2]["counterexample_replay"]["samples"])
    if change == "clock": samples[2]["inputs"]["cg_clock"] = 0
    elif change == "edge_enable": samples[2]["inputs"]["cg_enable"] = 1 - samples[1]["inputs"]["cg_enable"]
    elif change == "phase": samples[1]["phase"] = 3
    else: samples[1]["ready"] = 0
    with pytest.raises(ValueError):
        validate_event_samples(samples)


@pytest.mark.parametrize("change", ["waveform", "initialized", "latency", "waiver_sha", "waiver_code", "waiver_count"])
def test_manifest_cannot_weaken_time_or_source_pinned_warning_acceptance(tmp_path, change):
    data = json.loads(CONFIG.read_text())
    for source in [data["reference"], *[c["source_set"] for c in data["candidates"]]]:
        source["root"] = str((CONFIG.parent / source["root"]).resolve())
    if change == "waveform": data["proof_context"]["clock_pattern"] = [0, 1]
    elif change == "initialized": data["proof_context"]["dut_initial_state"] = "zero"
    elif change == "latency": data["proof_context"]["latency_cycles"] = False
    elif change == "waiver_sha": data["reference_lint_acceptance"]["source_sha256"] = "0" * 64
    elif change == "waiver_code": data["reference_lint_acceptance"]["code"] = "UNUSEDSIGNAL"
    else: data["reference_lint_acceptance"]["max_count"] = 2
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError): load_clock_gate_config(path)


@pytest.mark.parametrize("change", ["flip_flop", "initialized", "width"])
def test_clock_gate_scope_does_not_admit_core_state_or_initialized_latches(real_result, change):
    _, result = real_result
    design = json.loads((Path(result["run_directory"]) / "trials/reference/design.json").read_text())
    module = design["modules"][result["top"]]
    if change == "flip_flop": module["cells"]["injected_state"] = {"type": "$dff"}
    elif change == "initialized": next(iter(module["netnames"].values())).setdefault("attributes", {})["init"] = "0"
    else: module["ports"]["en_i"]["bits"].append(99999)
    with pytest.raises(ValueError): validate_clock_gate_design(design, load_clock_gate_config(CONFIG), reference=True)


def test_missing_tools_do_not_pass_or_start_a_proof(tmp_path):
    env = {**tool_environment(), "PATH": str(tmp_path)}
    result = evaluate_clock_gate(load_clock_gate_config(CONFIG), ExperimentStore(tmp_path / "db.sqlite3"), tmp_path / "runs", env=env)
    assert result["status"] == "ERROR"
    assert all(t["equivalence"]["status"] == "SKIPPED" for t in result["trials"])


def native_runner(tmp_path, real_result, *, timeout=60):
    _, result = real_result
    for role, relative in [("gold", "reference"), ("gate", "generic_model")]:
        target = tmp_path / "trials" / relative
        target.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(result["run_directory"]) / "trials" / relative / (role + ".v"), target / (role + ".v"))
    return EDARunner(replace(load_clock_gate_config(CONFIG), timeout_seconds=timeout), tmp_path)


def test_real_proof_timeout_remains_timeout(tmp_path, real_result):
    runner = native_runner(tmp_path, real_result, timeout=0.001)
    proof = run_proof(runner, "generic_model", "prove")
    assert proof["status"] == "TIMEOUT" and proof["returncode"] != 0


def test_native_proof_cannot_hide_postproof_model_mutation(tmp_path, real_result, monkeypatch):
    runner = native_runner(tmp_path, real_result)
    command = runner.command
    def tamper(*args, **kwargs):
        result = command(*args, **kwargs)
        with (tmp_path / "trials/reference/gold.v").open("a") as stream:
            stream.write("\n")
        return result
    monkeypatch.setattr(runner, "command", tamper)
    proof = run_proof(runner, "generic_model", "prove")
    assert proof["status"] == "ERROR" and proof["raw_formal_status"] == "PASS"
    assert proof["artifact_binding"]["status"] == "ERROR"


def test_reference_combdly_is_rejected_without_explicit_acceptance(tmp_path):
    config = replace(load_clock_gate_config(CONFIG), reference_lint_acceptance=None)
    result = evaluate_clock_gate(config, ExperimentStore(tmp_path / "db.sqlite3"), tmp_path / "runs")
    assert result["status"] == "ERROR" and result["trials"][0]["lint"]["status"] == "ERROR"
    assert result["trials"][0]["analysis"]["status"] == "SKIPPED"


def test_stale_source_lock_blocks_clock_gate_pilot(tmp_path):
    lock = json.loads((PROJECT / "configs/cv32e40p_source.lock.json").read_text())
    lock["commit"] = "0" * 40
    path = tmp_path / "stale.lock.json"
    path.write_text(json.dumps(lock))
    result = run_pilot(tmp_path / "pilot", tmp_path / "db.sqlite3", lock_path=path, experiment_root=tmp_path / "runs")
    assert result["status"] == "ERROR" and result["stages"]["model"]["status"] == "SKIPPED"
    assert not (tmp_path / "db.sqlite3").exists()

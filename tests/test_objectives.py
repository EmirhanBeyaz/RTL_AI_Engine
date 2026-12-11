"""Independent arithmetic expectations and real backend admission for the objective modes."""
from dataclasses import replace
import json

import pytest

from rtl_engine.eda_runner import PROJECT
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.job_service import JobEngine, load_job_profiles
from rtl_engine.objectives import AREA, DELAY, POWER, ObjectivePlan, Observation, decide
from rtl_engine.job_queue import JobQueue
from tests.test_job_api import wait_job


def policy(mode, **options):
    return ObjectivePlan.parse({"schema_version": 1, "mode": mode,
                                "scope": {"kind": "module", "target": "alu4"}, **options})


POWER_PROFILE = {"method": "activity_based", "activity_sha256": "a" * 64, "liberty_sha256": "b" * 64,
                 "voltage_v": 1.1, "temperature_c": 25, "frequency_mhz": 100}


def row(name, delay, area, power=4, **overrides):
    base = Observation(name, {DELAY: delay, AREA: area, POWER: power, "worst_slack_ns": 1,
                              "hold_worst_slack_ns": 0.01}, "mapped", "same-context", ("module", "alu4"),
                       "all", "PASS", "PASS", "PASS", "PASS", power_profile=POWER_PROFILE)
    return replace(base, **overrides)


@pytest.mark.parametrize(("mode", "options", "winner"), [
    ("performance", {}, "fast"), ("area", {}, "small"), ("power", {}, "efficient"),
    ("balanced", {"weights": {DELAY: 2, AREA: 2, POWER: 0}}, "fast"),
    ("custom", {"objectives": [AREA, DELAY]}, "small"), ("pareto", {}, "reference"),
])
def test_all_modes(mode, options, winner):
    ref = row("reference", 10, 10)
    alternatives = [row("fast", 5, 11, 5), row("small", 11, 7, 3), row("efficient", 10, 10, 1)]
    result = decide(policy(mode, **options), ref, alternatives)
    assert result["selected"] == winner
    if mode == "balanced":
        fast = result["observations"][1]
        assert fast["normalized_costs"] == {DELAY: 0.5, AREA: 1.1}
        assert fast["objective_score"] == pytest.approx((5 + 11) / 20)


def test_pareto_front_equal_points_dominance_and_reference_ties():
    ref = row("reference", 10, 10)
    candidates = [row("tradeoff", 5, 11), row("b", 8, 8), row("a", 8, 8), row("dominated", 9, 9)]
    result = decide(policy("pareto"), ref, candidates)
    assert result["pareto_front"] == ["tradeoff", "a", "b"]
    assert result["selected"] == "a"
    assert decide(policy("area"), ref, [row("same", 4, 10 - 5e-10)])["selected"] == "reference"
    assert decide(policy("performance", objectives=["worst_slack_ns"]), ref,
                  [row("slower", 11, 8, metrics={"worst_slack_ns": 2})])["selected"] == "slower"


def test_constraints_bound_both_reference_and_candidate():
    p = policy("performance", constraints={"max_area_um2": 8, "max_delay_ns": 12, "min_hold_slack_ns": 0.005})
    ref, fast, fixed = row("reference", 10, 10), row("fast", 2, 9), row("fixed", 11, 8)
    assert decide(p, ref, [fast])["status"] == "NO_FEASIBLE_SOLUTION"
    x = decide(p, ref, [fast, fixed])
    assert x["selected"] == "fixed" and x["observations"][2]["decision"] == "FEASIBLE_REPLACEMENT"
    assert x["observations"][0]["constraints"][0]["status"] == "FAIL"
    unknown = decide(p, replace(ref, metrics={AREA: 10}), [fixed])
    assert unknown["status"] == "NOT_EVALUABLE" and unknown["selected"] is None


def test_missing_staged_power_and_failed_evidence_are_distinct():
    ref = row("reference", 10, 10)
    bad = [row("stage", 1, 1, stage="post_route"), row("failed", 1, 1, rtl="FAIL"),
           row("partial", 1, 1, mapped="PARTIAL"), row("timeout", 1, 1, completion="TIMEOUT"),
           row("bad_hash", 1, 1, binding="ERROR"), row("timing", 1, 1, timing_path_class="register_register"),
           row("missing", 1, 1, metrics={AREA: 1})]
    result = decide(policy("performance"), ref, bad)
    assert result["selected"] == "reference"
    assert [x["status"] for x in result["observations"][1:]] == ["NOT_EVALUABLE", "REJECTED", "REJECTED", "REJECTED",
                                                                 "REJECTED", "NOT_EVALUABLE", "NOT_EVALUABLE"]
    mixed = row("power", 1, 1, 1, power_profile={**POWER_PROFILE, "activity_sha256": "c" * 64})
    assert decide(policy("power"), ref, [mixed])["observations"][1]["status"] == "NOT_EVALUABLE"
    unknown = decide(policy("power"), replace(ref, power_profile=None, metrics={AREA: 10}), [])
    assert unknown["status"] == "NOT_EVALUABLE" and unknown["selected"] is None
    vectorless = replace(ref, power_profile={**POWER_PROFILE, "method": "vectorless"})
    assert decide(policy("power"), vectorless, [], diagnostic=True)["status"] == "DIAGNOSTIC"
    assert decide(policy("power"), vectorless, [], diagnostic=True)["selected"] is None


@pytest.mark.parametrize("options", [
    {"weights": {AREA: float("nan")}}, {"weights": {AREA: float("inf")}},
    {"weights": {AREA: 0}}, {"weights": {AREA: -1}}, {"constraints": {"max_area_um2": -5}},
    {"objectives": [{"metric": AREA, "unit": "ns", "direction": "max"}]},
])
def test_invalid_policy_values(options):
    with pytest.raises(ValueError):
        policy("balanced", **options)


def test_zero_reference_normalization_fails_closed():
    result = decide(policy("balanced", weights={AREA: 1}), row("reference", 1, 0), [row("candidate", 1, 1)])
    assert result["status"] == "NOT_EVALUABLE" and result["selected"] is None
    assert all(o["objective_score"] is None for o in result["observations"])


def test_queue_runs_real_objective_under_operator_budget(tmp_path):
    config = PROJECT / "configs/alu4_ppa_validation.json"
    root = tmp_path / "profiles.json"
    root.write_text(json.dumps({"schema_version": 1, "profiles": {
        "open": {"manifest": str(config), "target_file": "reference.sv", "operations": ["optimize"],
                 "allow_objective_override": True, "max_candidates": 2, "max_eda_evaluations": 1},
        "fixed": {"manifest": str(config), "target_file": "reference.sv", "operations": ["optimize"]}}}))
    engine = JobEngine(load_job_profiles(root), ExperimentStore(tmp_path / "index.sqlite3"))
    request = {"profile": "open", "operation": "optimize", "budget": {"candidates": 2, "eda_evaluations": 1},
               "objective_policy": {"schema_version": 1, "mode": "area", "scope": {"kind": "module", "target": "alu4"}}}
    with pytest.raises(ValueError, match="OBJECTIVE_OVERRIDE_UNAVAILABLE"):
        engine.request({**request, "profile": "fixed"})
    with pytest.raises(ValueError, match="INVALID_OBJECTIVE_OR_BUDGET"):
        engine.request({**request, "budget": {"eda_evaluations": 2}})
    with pytest.raises(ValueError, match="INVALID_OBJECTIVE_OR_BUDGET"):
        engine.request({**request, "objective_policy": {**request["objective_policy"], "scope": {"kind": "instance", "target": "other"}}})
    queue = JobQueue(tmp_path / "state", engine.execute)
    try:
        job = wait_job(queue, queue.submit(engine.request(request))["id"])
        assert job["status"] == "COMPLETED"
        recorded = next((tmp_path / "state/jobs" / job["id"] / "runs").glob("*/results.json"))
        result = json.loads(recorded.read_text())
        assert result["stop_reason"] == "EDA_EVALUATION_LIMIT" and result["eda_evaluations"] == 1
        decision = result["objective_result"]
        assert decision["observations"][1]["gates"]["rtl_to_mapped"] == "PASS"
        expected = min(result["trials"], key=lambda trial: (trial["technology_measurement"]["metrics"][AREA], trial["name"] != "reference"))
        assert decision["selected"] == expected["name"]
    finally:
        queue.close()

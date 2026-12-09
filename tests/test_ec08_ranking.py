import pytest

from scripts.run_ec08_ranking import kendall_tau, parse_rank, prefix_metrics, prompt_for, unique_object


def test_model_ranking_requires_all_ids_and_uses_canonical_ties():
    ids = ["c01", "c02", "c03"]
    assert parse_rank({"decision": "ABSTAIN"}, ids) == ("ABSTAIN", [])
    order = {"c03": 1, "c02": 2, "c01": 2}
    assert parse_rank({"decision": "RANK", "priorities": order}, ids) == ("PASS", ["c03", "c01", "c02"])
    with pytest.raises(ValueError, match="cover every"):
        parse_rank({"decision": "RANK", "priorities": {**order, "c01": True}}, ids)
    with pytest.raises(ValueError, match="cover every"):
        parse_rank({"decision": "RANK", "priorities": {"c01": 1, "c02": 3}}, ids)
    with pytest.raises(ValueError, match="duplicate fields"):
        unique_object([("c01", 1), ("c01", 4)])


def test_blind_prompt_excludes_measurements_and_historical_candidate_annotations():
    entry = {"id": "c01", "operation": "comparison_reduction", "original": "a==2'b0",
             "replacement": "~|a", "line": 5, "kind": "condition", "structure": {"operand_bits": 2},
             "arrival_ns": 0.7, "prior_result": "IMPROVED", "historical_run": "ec07"}
    payload = prompt_for({"module": "dut", "parameters": {}, "ports": {}, "max_area_um2": 255,
                          "candidates": [entry], "area_um2": 249.7, "old_rank": ["c01"]})
    assert payload["candidates"] == [{key: value for key, value in entry.items()
                                      if key not in {"arrival_ns", "prior_result", "historical_run"}}]
    assert "area_um2" not in payload and "old_rank" not in payload


def test_tau_b_preserves_observed_ties_and_undefined_order():
    truth = {"a": 1.0, "b": 1.0, "c": 2.0}
    assert kendall_tau(["a", "b", "c"], truth)["tau_b"] == pytest.approx(2 / (2 * 3)**0.5)
    assert kendall_tau(["c", "a", "b"], truth)["tau_b"] < 0
    assert kendall_tau(["b", "a"], truth)["tau_b"] is None


def test_budget_prefix_keeps_eda_cost_and_abstentions_distinct():
    data = {"rows": [
        {"id": "a", "within_constraints": False, "arrival_ns": None, "area_um2": None,
         "attempt_status": "TIMEOUT", "eqy": "NOT_RUN", "eda_seconds": 1.0,
         "started_utc": "2026-12-08T10:00:01Z", "completed_utc": "2026-12-08T10:00:02Z"},
        {"id": "b", "within_constraints": True, "arrival_ns": 0.8, "area_um2": 4.0,
         "attempt_status": "VERIFIED_IMPROVEMENT", "eqy": "PASS", "eda_seconds": 2.0,
         "started_utc": "2026-12-08T10:00:02Z", "completed_utc": "2026-12-08T10:00:04Z"},
    ], "started_utc": "2026-12-08T10:00:00Z"}
    plan = {"ranking_seconds": 2.0, "status": "PASS"}
    first = prefix_metrics(data, plan, 1, 1.0, 0.8, {"b"})
    best = prefix_metrics(data, plan, 2, 1.0, 0.8, {"b"})
    assert first["outcomes"] == {"TIMEOUT": 1} and first["evaluations"] == 1 and first["eqy_executions"] == 0
    assert best["best_id"] == "b" and best["gap_ns"] == 0 and best["time_to_best_seconds"] == 6.0
    assert best["top_k_recall"] == {"n": 1, "N": 1}
    declined = prefix_metrics({"rows": []}, {**plan, "status": "ABSTAIN"}, 1, 1.0, 0.8, {"b"})
    assert declined["outcomes"] == {"ABSTAIN": 1} and declined["formal_pass"] == {"n": 0, "N": 0}

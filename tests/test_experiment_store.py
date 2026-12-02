import sqlite3

import pytest

from rtl_engine.experiment_store import ExperimentStore


def report(run_id, key="same", cells=10):
    return {"run_id": run_id, "name": "test", "top": "demo", "started_utc": "2026-10-26T00:00:00Z",
            "finished_utc": "2026-10-26T00:00:01Z", "result_path": "/tmp/test-result.json",
            "status": "PASS", "comparison_key": key, "best": {"name": "reference", "cell_count": cells},
            "trials": [{"name": "reference", "source_sha256": "abc", "eligible": True,
                        "synthesis": {"status": "PASS", "metrics": {"cell_count": cells}}}]}


def complete(store, data):
    store.begin(data)
    store.finish(data)


def test_running_and_completed_history_is_persistent(tmp_path):
    path = tmp_path / "history.sqlite3"
    store = ExperimentStore(path)
    data = report("first")
    store.begin(data)
    assert store.get("first")["status"] == "RUNNING"
    store.finish(data)
    assert ExperimentStore(path).get("first")["best"]["cell_count"] == 10


def test_completed_run_cannot_be_rewritten(tmp_path):
    store = ExperimentStore(tmp_path / "history.sqlite3")
    complete(store, report("first"))
    with pytest.raises(ValueError, match="only once"):
        store.finish(report("first", cells=1))
    assert store.get("first")["best"]["cell_count"] == 10


def test_trial_failure_rolls_back_whole_finalization(tmp_path):
    store = ExperimentStore(tmp_path / "history.sqlite3")
    data = report("first")
    store.begin(data)
    data["trials"] *= 2
    with pytest.raises(sqlite3.IntegrityError):
        store.finish(data)
    assert store.get("first")["status"] == "RUNNING"


def test_comparison_rejects_different_reference_or_recipe_signature(tmp_path):
    store = ExperimentStore(tmp_path / "history.sqlite3")
    complete(store, report("a", key="alu"))
    complete(store, report("b", key="mux"))
    with pytest.raises(ValueError, match="Incompatible"):
        store.compare("a", "b")


def test_compatible_runs_can_be_compared(tmp_path):
    store = ExperimentStore(tmp_path / "history.sqlite3")
    complete(store, report("a", cells=10))
    complete(store, report("b", cells=8))
    assert store.compare("a", "b")["cell_count_delta"] == -2


def test_unfinished_experiment_cannot_be_compared(tmp_path):
    store = ExperimentStore(tmp_path / "history.sqlite3")
    store.begin(report("a"))
    complete(store, report("b"))
    with pytest.raises(ValueError, match="completed"):
        store.compare("a", "b")


def test_relocated_artifacts_resolve_without_rewriting_historical_report(tmp_path):
    store = ExperimentStore(tmp_path / "history.sqlite3")
    data = report("historical")
    data["result_path"] = "/old/runs/historical/results.json"
    data["run_directory"] = "/old/runs/historical"
    data["trials"][0]["log"] = "/old/runs/historical/reference.log"
    complete(store, data)
    with store.connect() as db:
        original = db.execute("SELECT summary_json FROM experiments WHERE id='historical'").fetchone()[0]
        db.execute("UPDATE experiments SET result_path=? WHERE id='historical'", ("/new/runs/historical/results.json",))
    resolved = store.get("historical")
    assert resolved["result_path"] == "/new/runs/historical/results.json"
    assert resolved["trials"][0]["log"] == "/new/runs/historical/reference.log"
    with store.connect() as db:
        assert db.execute("SELECT summary_json FROM experiments WHERE id='historical'").fetchone()[0] == original

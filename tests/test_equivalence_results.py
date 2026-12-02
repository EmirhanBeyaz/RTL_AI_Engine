"""Regression tests for the distinction between disproof and unsuccessful proof."""

from rtl_engine.equivalence_results import classify_eqy


def evidence(tmp_path, status=None, marker="FAIL", trace=False):
    (tmp_path / "partition.list").write_text("alu4 alu4.y : y[3:0]\n")
    if marker:
        (tmp_path / marker).touch()
    if status is not None:
        strategy = tmp_path / "strategies" / "alu4.y" / "proof"
        strategy.mkdir(parents=True)
        (strategy / "status").write_text(status + "\n")
        if trace:
            (strategy / "trace.vcd").write_text("$enddefinitions $end\n")
            (strategy / "run.log").write_text("SAT temporal induction proof finished - model found for base case: FAIL!\n")
    return tmp_path


def test_top_level_fail_alone_is_not_disproof(tmp_path):
    assert classify_eqy(evidence(tmp_path), 1)["status"] == "ERROR"


def test_unknown_with_fail_marker_stays_unknown(tmp_path):
    assert classify_eqy(evidence(tmp_path, "UNKNOWN"), 1)["status"] == "UNKNOWN"


def test_engine_error_is_not_disproof(tmp_path):
    assert classify_eqy(evidence(tmp_path, "ERROR", trace=True), 1)["status"] == "ERROR"


def test_failure_requires_witness(tmp_path):
    assert classify_eqy(evidence(tmp_path, "FAIL"), 1)["status"] == "UNKNOWN"


def test_failure_with_witness(tmp_path):
    assert classify_eqy(evidence(tmp_path, "FAIL", trace=True), 1)["status"] == "FAIL"


def test_unrelated_trace_cannot_supply_witness(tmp_path):
    evidence(tmp_path, "FAIL")
    other = tmp_path / "strategies" / "unrelated" / "proof"
    other.mkdir(parents=True)
    (other / "trace.vcd").write_text("$enddefinitions $end\n")
    assert classify_eqy(tmp_path, 1)["status"] == "UNKNOWN"


def test_pass_requires_consistent_evidence(tmp_path):
    assert classify_eqy(evidence(tmp_path, "PASS", "PASS"), 0)["status"] == "PASS"


def test_incomplete_pass_is_error(tmp_path):
    assert classify_eqy(evidence(tmp_path, "UNKNOWN", "PASS"), 0)["status"] == "ERROR"


def test_successful_return_without_pass_is_error(tmp_path):
    assert classify_eqy(evidence(tmp_path, "UNKNOWN"), 0)["status"] == "ERROR"


def test_timeout_dominates_partial_evidence(tmp_path):
    assert classify_eqy(evidence(tmp_path, "FAIL", trace=True), -15, timed_out=True)["status"] == "TIMEOUT"


def test_signal_exit_is_error(tmp_path):
    assert classify_eqy(evidence(tmp_path, "FAIL", trace=True), -9)["status"] == "ERROR"


def test_unknown_strategy_status_is_error(tmp_path):
    assert classify_eqy(evidence(tmp_path, "BOGUS"), 1)["status"] == "ERROR"


def test_conflicting_markers_are_error(tmp_path):
    evidence(tmp_path, "PASS", "PASS")
    (tmp_path / "FAIL").touch()
    assert classify_eqy(tmp_path, 0)["status"] == "ERROR"


def test_missing_partition_cannot_pass(tmp_path):
    evidence(tmp_path, "PASS", "PASS")
    with (tmp_path / "partition.list").open("a") as f:
        f.write("alu4 alu4.other : other[0]\n")
    assert classify_eqy(tmp_path, 0)["status"] == "ERROR"


def test_trace_without_failed_assertion_log_is_not_disproof(tmp_path):
    evidence(tmp_path, "FAIL", trace=True)
    (tmp_path / "strategies/alu4.y/proof/run.log").write_text("Engine stopped.\n")
    assert classify_eqy(tmp_path, 1)["status"] == "UNKNOWN"


def test_sby_timeout_status_is_preserved(tmp_path):
    assert classify_eqy(evidence(tmp_path, "TIMEOUT"), 2)["status"] == "TIMEOUT"


def test_sat_timeout_log_is_preserved(tmp_path):
    evidence(tmp_path, "UNKNOWN")
    (tmp_path / "strategies/alu4.y/proof/run.log").write_text("Interrupted SAT solver: TIMEOUT!\n")
    assert classify_eqy(tmp_path, 2)["status"] == "TIMEOUT"

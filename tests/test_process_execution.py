"""Process failures must not be mistaken for a successful EDA stage."""
import sys

from rtl_engine.execution import run_command


def test_missing_executable_reports_error(tmp_path):
    result = run_command([str(tmp_path / "missing_eda_tool")], tmp_path, tmp_path / "missing.log")
    assert result["status"] == "ERROR"
    assert result["returncode"] is None
    assert "No such file" in (tmp_path / "missing.log").read_text()


def test_actual_process_timeout_is_preserved(tmp_path):
    result = run_command([sys.executable, "-c", "import time; time.sleep(30)"],
                         tmp_path, tmp_path / "timeout.log", timeout=0.02)
    assert result["status"] == "TIMEOUT"
    assert result["returncode"] != 0
    assert result["duration_seconds"] < 5

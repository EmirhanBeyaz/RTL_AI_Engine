"""Process failures must not be mistaken for a successful EDA stage."""
from collections import namedtuple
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


def test_low_disk_blocks_native_process_before_launch(tmp_path, monkeypatch):
    monkeypatch.setenv("RTL_ENGINE_MIN_FREE_BYTES", str(2**60))
    executable = tmp_path / "yosys"
    executable.symlink_to(sys.executable)
    target = tmp_path / "would-have-run"
    result = run_command([executable, "-c", f"open({str(target)!r},'w').close()"],
                         tmp_path, tmp_path / "guard.log")
    assert result["status"] == "ERROR" and result["error_code"] == "INSUFFICIENT_DISK"
    assert not target.exists() and result["returncode"] is None


def test_runtime_disk_drop_terminates_native_process(tmp_path, monkeypatch):
    monkeypatch.setenv("RTL_ENGINE_MIN_FREE_BYTES", "100")
    usage = namedtuple("Usage", "free")
    started = tmp_path / "started"
    monkeypatch.setattr("rtl_engine.execution.shutil.disk_usage", lambda path: usage(50 if started.exists() else 200))
    executable = tmp_path / "openroad"
    executable.symlink_to(sys.executable)
    code = f"import time; open({str(started)!r},'w').close(); time.sleep(30)"
    result = run_command([executable, "-c", code], tmp_path, tmp_path / "monitor.log", timeout=5)
    assert started.exists()
    assert result["error_code"] == "INSUFFICIENT_DISK" and result["returncode"] != 0
    assert result["disk"]["lowest_sampled_free_bytes"] == 50

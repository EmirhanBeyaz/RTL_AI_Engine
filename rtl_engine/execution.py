"""Shared command execution and provenance helpers."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import time
from contextlib import contextmanager
from contextvars import ContextVar


DISK_WRITERS = {"yosys", "yosys-abc", "eqy", "sby", "yosys-smtbmc", "bitwuzla", "slang",
                "sv2v", "verilator", "iverilog", "vvp", "openroad", "sta"}
VERSION_OPTIONS = {"-V", "-version", "--version"}


class DiskReserveError(RuntimeError):
    pass


class DiskReserve:
    """Check the output volume before launch and during native tool execution."""

    def __init__(self, path):
        path = Path(path).resolve()
        while not path.exists():
            path = path.parent
        self.path = path
        try:
            self.minimum = int(os.environ.get("RTL_ENGINE_MIN_FREE_BYTES", "1250000000"))
        except ValueError as error:
            raise ValueError("RTL_ENGINE_MIN_FREE_BYTES must be a non-negative integer") from error
        if self.minimum < 0:
            raise ValueError("RTL_ENGINE_MIN_FREE_BYTES must be a non-negative integer")
        self.initial = self.lowest = self.latest = shutil.disk_usage(self.path).free

    def check(self, expected_write_bytes=0):
        if expected_write_bytes < 0:
            raise ValueError("Expected disk writes must be non-negative")
        self.latest = shutil.disk_usage(self.path).free
        self.lowest = min(self.lowest, self.latest)
        required = self.minimum + expected_write_bytes
        if self.latest < required:
            raise DiskReserveError(f"Disk budget requires {required} bytes; {self.latest} bytes available")

    def describe(self):
        return {"minimum_free_bytes": self.minimum, "initial_free_bytes": self.initial,
                "lowest_sampled_free_bytes": self.lowest, "last_sampled_free_bytes": self.latest}


class ExecutionStopped(RuntimeError):
    def __init__(self, status):
        super().__init__(status)
        self.status = status


class ExecutionBudget:
    def __init__(self, deadline, cancel):
        self.deadline = deadline
        self.cancel = cancel

    def check(self):
        if self.cancel.is_set():
            raise ExecutionStopped("CANCELLED")
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise ExecutionStopped("TIMEOUT")
        return remaining


_budget = ContextVar("eda_execution_budget", default=None)
_memory_limit = ContextVar("eda_tool_memory_limit", default=None)


@contextmanager
def native_memory_limit(limit):
    token = _memory_limit.set(limit)
    try:
        yield
    finally:
        _memory_limit.reset(token)


@contextmanager
def execution_budget(budget):
    token = _budget.set(budget)
    try:
        yield
    finally:
        _budget.reset(token)


def _terminate_group(process):
    # Include descendants still running after their group leader exits.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            break
        if sig == signal.SIGTERM:
            try:
                process.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                pass
    process.wait()

def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_command(command, cwd, log, timeout=120, *, env=None, measure_resources=False):
    """Never invoke a shell; keep raw output and terminate the whole process group."""
    command = [str(arg) for arg in command]
    log.parent.mkdir(parents=True, exist_ok=True)
    result = {"command": command, "cwd": str(cwd), "log": str(log),
              "executable": shutil.which(command[0], path=env.get("PATH") if env else None),
              "timeout_seconds": timeout, "started_utc": datetime.now(timezone.utc).isoformat()}
    start = time.monotonic()
    budget = _budget.get()
    stopped = None
    process = None
    disk = (DiskReserve(cwd) if Path(command[0]).name in DISK_WRITERS
            and not VERSION_OPTIONS.intersection(command[1:]) else None)
    launched = command
    resource_log = log.with_suffix(".resources.txt")
    if measure_resources:
        launched = ["/usr/bin/time", "-f", "user_seconds %U\nsystem_seconds %S\nmax_rss_kib %M", "-o", str(resource_log), *command]
        result["resource_monitor"] = "/usr/bin/time; child process accounting"
    if (limit := _memory_limit.get()) is not None:
        launched = ["/usr/bin/prlimit", f"--as={limit}", "--core=0", "--", *launched]
        result["process_address_space_limit_bytes"] = limit
    with log.open("w") as output:
        try:
            if budget is not None:
                budget.check()
            if disk is not None:
                disk.check()
            process = subprocess.Popen(launched, cwd=cwd, stdout=output,
                                       stderr=subprocess.STDOUT, shell=False, start_new_session=True, env=env)
            try:
                if budget is None and disk is None:
                    result["returncode"] = process.wait(timeout=timeout)
                else:
                    deadline = start + timeout
                    sample_at = start + 0.5
                    while True:
                        now = time.monotonic()
                        remaining = deadline - now
                        if budget is not None:
                            remaining = min(budget.check(), remaining)
                        if disk is not None and now >= sample_at:
                            disk.check()
                            sample_at = now + 0.5
                        if remaining <= 0:
                            raise subprocess.TimeoutExpired(command, timeout)
                        try:
                            result["returncode"] = process.wait(timeout=min(0.1, remaining))
                            break
                        except subprocess.TimeoutExpired:
                            continue
                    if budget is not None:
                        budget.check()
                    if disk is not None:
                        disk.check()
                result["status"] = "PASS" if process.returncode == 0 else "ERROR"
            except subprocess.TimeoutExpired:
                _terminate_group(process)
                result.update(status="TIMEOUT", returncode=process.returncode)
            except BaseException:
                _terminate_group(process)
                raise
        except ExecutionStopped as error:
            stopped = error
            result.update(status=error.status, returncode=process.returncode if process is not None else None)
        except DiskReserveError as error:
            output.write(str(error) + "\n")
            result.update(status="ERROR", error_code="INSUFFICIENT_DISK",
                          returncode=process.returncode if process is not None else None, error=str(error))
        except OSError as error:
            output.write(str(error) + "\n")
            result.update(status="ERROR", returncode=None, error=str(error))
    result["duration_seconds"] = round(time.monotonic() - start, 6)
    if disk is not None:
        result["disk"] = disk.describe()
    if measure_resources:
        resources = {}
        if resource_log.is_file():
            for line in resource_log.read_text().splitlines():
                words = line.split()
                if len(words) == 2 and words[0] in {"user_seconds", "system_seconds", "max_rss_kib"}:
                    resources[words[0]] = float(words[1])
        result["resources"] = resources if len(resources) == 3 else {"status": "UNAVAILABLE", "reason": "Resource monitor did not complete"}
    save_json(log.with_suffix(".command.json"), result)
    if stopped is not None:
        raise stopped
    return result


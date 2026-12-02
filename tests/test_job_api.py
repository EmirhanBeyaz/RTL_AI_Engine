"""Queue lifecycle, actual EDA and the local HTTP contract."""
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import sys
from threading import Event
import time
from types import SimpleNamespace

import pytest

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import ExecutionBudget, execution_budget, run_command
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.job_api import JobHandler
from rtl_engine.job_queue import JobQueue, QueueFull, utc_now
from rtl_engine.job_service import JobEngine, load_job_profiles

TOKEN = "test-token-0123456789-abcdefghijklmnopqrstuvwxyz"


def wait_for(predicate, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError("Timed out waiting for test state")


def wait_job(queue, job_id):
    def terminal():
        job = queue.get(job_id)
        return job if job["finished_utc"] else None

    return wait_for(terminal)


def request(profile, operation="inspect"):
    return {"profile": profile, "operation": operation, "profile_sha256": "test"}


def test_fifo_capacity_and_pending_cancellation(tmp_path):
    started, release = Event(), Event()
    recorded = []

    def work(job, root, cancel):
        recorded.append(job["profile"])
        if job["profile"] == "first":
            started.set()
            assert release.wait(2)
        return {"native_status": "PASS"}

    queue = JobQueue(tmp_path, work, capacity=3)
    try:
        first = queue.submit(request("first"))
        assert started.wait(2)
        skipped = queue.submit(request("skipped"))
        last = queue.submit(request("last"))
        with pytest.raises(QueueFull, match="QUEUE_FULL"):
            queue.submit(request("extra"))
        assert queue.get(first["id"])["status"] == "RUNNING"
        assert queue.cancel(skipped["id"])["status"] == "CANCELLED"
        release.set()
        assert wait_job(queue, last["id"])["status"] == "COMPLETED"
        assert recorded == ["first", "last"]
    finally:
        release.set()
        queue.close()


def test_restart_keeps_queue_and_marks_abandoned_active_job(tmp_path):
    queue = JobQueue(tmp_path, lambda *_: {"native_status": "PASS"})
    try:
        with pytest.raises(ValueError, match="active worker"):
            JobQueue(tmp_path, lambda *_: None)
    finally:
        queue.close()
    with closing(sqlite3.connect(queue.database)) as db, db:
        for name, status in [("abandoned", "RUNNING"), ("pending", "QUEUED")]:
            db.execute("INSERT INTO jobs(id,body,status,created_utc) VALUES(?,?,?,?)",
                       (name, json.dumps(request(name)), status, utc_now()))
    resumed = JobQueue(tmp_path, lambda *_: {"native_status": "PASS"})
    try:
        assert resumed.get("abandoned")["status"] == "INTERRUPTED"
        assert resumed.get("abandoned")["error_code"] == "WORKER_RESTARTED"
        assert wait_job(resumed, "pending")["status"] == "COMPLETED"
    finally:
        resumed.close()


def test_api_queue_cancellation_reaps_active_tool(tmp_path):
    pid_file = tmp_path / "tool.pid"
    log = tmp_path / "tool.log"

    def work(job, root, cancel):
        args = [sys.executable, "-c", "import os,sys,time; from pathlib import Path; "
                "Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(40)", str(pid_file)]
        with execution_budget(ExecutionBudget(time.monotonic() + 20, cancel)):
            run_command(args, tmp_path, log)
        return {"native_status": "PASS"}

    queue = JobQueue(tmp_path / "queue", work)
    try:
        job = queue.submit(request("slow"))
        wait_for(lambda: pid_file.is_file() and pid_file.stat().st_size)
        assert queue.cancel(job["id"])["status"] == "CANCELLING"
        assert wait_job(queue, job["id"])["status"] == "CANCELLED"
        assert json.loads(log.with_suffix(".command.json").read_text())["status"] == "CANCELLED"
        assert not Path(f"/proc/{pid_file.read_text()}/stat").exists()
    finally:
        queue.close()


def http(server, method, path, data=None, *, token=TOKEN, origin=None):
    body = b"" if data is None else json.dumps(data).encode()
    headers = [f"{method} {path} HTTP/1.0", "Host: 127.0.0.1:8765"]
    if token is not None:
        headers.append(f"Authorization: Bearer {token}")
    if origin is not None:
        headers.append(f"Origin: {origin}")
    if body:
        headers.extend(["Content-Type: application/json", f"Content-Length: {len(body)}"])
    wire = ("\r\n".join(headers) + "\r\n\r\n").encode() + body

    class MemoryHandler(JobHandler):
        def setup(self):
            self.rfile, self.wfile = io.BytesIO(wire), io.BytesIO()

        def finish(self):
            pass

    handler = MemoryHandler(None, ("127.0.0.1", 12345), server)
    head, content = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
    code = int(head.split()[1])
    return code, json.loads(content) if b"application/json" in head else content


def test_http_real_alu_result_diff_and_counterexample(tmp_path):
    store = ExperimentStore(tmp_path / "experiments.sqlite3")
    engine = JobEngine(load_job_profiles(PROJECT / "configs/demo_job_profiles.json"), store)
    queue = JobQueue(tmp_path / "state", engine.execute)
    service = SimpleNamespace(server_port=8765, token=TOKEN, engine=engine, queue=queue)
    try:
        assert http(service, "GET", "/v1/profiles", token=None)[0] == 401
        assert http(service, "GET", "/v1/profiles", origin="https://untrusted.invalid")[0] == 403
        assert http(service, "POST", "/v1/jobs", {"profile": "alu4", "operation": "optimize", "path": "/tmp"})[0] == 400
        assert not queue.list(100)
        code, submitted = http(service, "POST", "/v1/jobs", {"profile": "alu4", "operation": "optimize"})
        assert code == 202 and submitted["status"] == "QUEUED"
        job = wait_job(queue, submitted["id"])
        route = f"/v1/jobs/{job['id']}"
        assert job["status"] == "COMPLETED" and job["outcome"]["native_status"] == "IMPROVED"
        code, result = http(service, "GET", route + "/result")
        assert code == 200 and result == store.get(result["run_id"])
        assert [t["equivalence"]["status"] for t in result["trials"][1:]] == ["PASS", "FAIL"]
        code, diff = http(service, "GET", route + "/artifacts/candidate_0001.rtl-diff")
        assert code == 200 and b"--- reference/reference.sv" in diff and b"+++ candidate/reference.sv" in diff
        code, vcd = http(service, "GET", route + "/artifacts/candidate_0002.counterexample")
        assert code == 200 and b"$enddefinitions" in vcd
        artifact = job["outcome"]["artifacts"]["candidate_0002.counterexample"]
        path = queue.root / "jobs" / job["id"] / artifact["path"]
        path.write_bytes(path.read_bytes() + b"mutated\n")
        assert http(service, "GET", route + "/artifacts/candidate_0002.counterexample")[0] == 409
        assert http(service, "GET", route + "/artifacts/%2e%2e")[0] == 404
    finally:
        queue.close()


def test_changed_profile_prevents_pending_job_execution(tmp_path):
    rtl = tmp_path / "leaf.sv"
    rtl.write_text("module leaf(input a, output y); assign y = a; endmodule\n")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"schema_version": 1, "name": "leaf", "top": "leaf", "reference": "leaf.sv"}))
    profiles = tmp_path / "profiles.json"
    profiles.write_text(json.dumps({"schema_version": 1, "profiles": {
        "leaf": {"manifest": "manifest.json", "operations": ["inspect"]}}}))
    engine = JobEngine(load_job_profiles(profiles), None)
    job = engine.request({"profile": "leaf", "operation": "inspect"})
    manifest.write_text(manifest.read_text() + "\n")
    root = tmp_path / "job"
    assert engine.execute(job, root, Event()) == {"native_status": "NOT_RUN", "error_code": "PROFILE_CHANGED"}
    assert not root.exists()

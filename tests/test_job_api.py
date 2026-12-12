"""Queue lifecycle, actual EDA and the local HTTP contract."""
from contextlib import closing
import io
import json
from pathlib import Path
from zipfile import ZipFile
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


def http(server, method, path, data=None, *, token=TOKEN, origin=None, idempotency=None, remote_retry=False):
    body = b"" if data is None else json.dumps(data).encode()
    headers = [f"{method} {path} HTTP/1.0", "Host: 127.0.0.1:8765"]
    if token is not None:
        headers.append(f"Authorization: Bearer {token}")
    if origin is not None:
        headers.append(f"Origin: {origin}")
    if idempotency is not None:
        headers.append(f"Idempotency-Key: {idempotency}")
    if remote_retry:
        headers.append("Allow-Remote-Source: true")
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


def test_workbench_serves_only_local_public_assets_with_protected_api():
    service = SimpleNamespace(server_port=8765, token=TOKEN, engine=None, queue=None, workbench=True)
    code, index = http(service, "GET", "/workbench/", token=None)
    assert code == 200 and b"RTL AI Engine" in index and TOKEN.encode() not in index
    assert http(service, "GET", "/workbench/src/api.js", token=None)[0] == 200
    assert http(service, "GET", "/workbench/", token=None, origin="https://untrusted.invalid")[0] == 403
    assert http(service, "GET", "/workbench/src/../../.git/config")[0] == 404
    assert http(service, "GET", "/v1/profiles", token=None)[0] == 401
    service.workbench = False
    assert http(service, "GET", "/workbench/")[0] == 404


def test_catalog_exposes_declared_demo_limits_and_file_provenance():
    engine = JobEngine(load_job_profiles(PROJECT / "configs/demo_job_profiles.json"), None)
    decoder = next(p for p in engine.catalog() if p["name"] == "cv32e40p_decoder_rv32imfc")
    assert decoder["parameters"] == {"FPU": 1, "ZFINX": 0}
    assert decoder["optimization"] == {
        "policy": {"name": "constrained_minimum", "metric": "delay_ns", "max_area_um2": 255},
        "max_candidates": 2, "runtime_seconds": 180, "candidate_seconds": 60, "candidate_source": "files",
        "replay_control": None, "model_routing": None, "strategy": "independent_proposals",
        "allow_objective_override": True,
    }
    assert "path" not in decoder and decoder["optimize_requires_remote_source"] is False


def model_profiles(tmp_path, *, remote=False, control=None, strategy=None):
    local = {"adapter": "llama_cpp", "model": "qwen-local", "port": 15555}
    reviewer = {"adapter": "cloud", "model": "cloud-model",
                "endpoint": "https://example.invalid/private-route/chat/completions",
                "key_env": "PRIVATE_ENV_NAME"} if remote else {
                    "adapter": "ollama", "model": "reviewer", "port": 15556}
    (tmp_path / "routes.json").write_text(json.dumps({
        "schema_version": 1, "generate": local, "repair": local, "review": reviewer,
    }))
    spec = {"manifest": str(PROJECT / "configs/alu4_ppa_validation.json"), "target_file": "reference.sv",
            "operations": ["optimize"], "model_routes": "routes.json", "max_candidates": 2}
    if control is not None:
        spec["replay_control"] = control
    if strategy is not None:
        spec["strategy"] = strategy
    profiles = tmp_path / "profiles.json"
    profiles.write_text(json.dumps({"schema_version": 1, "profiles": {"model_job": spec}}))
    return profiles


def test_model_catalog_shows_safe_deployments_and_requires_remote_consent(tmp_path):
    engine = JobEngine(load_job_profiles(model_profiles(tmp_path, remote=True)), None)
    service = SimpleNamespace(server_port=8765, token=TOKEN, engine=engine, queue=None)
    code, payload = http(service, "GET", "/v1/profiles")
    assert code == 200
    profile = payload["profiles"][0]
    routing = profile["optimization"]["model_routing"]
    assert profile["optimize_requires_remote_source"] is True
    assert routing["mode"] == "HYBRID"
    assert routing["roles"]["generate"]["connection"] == "http://127.0.0.1:15555"
    remote = routing["roles"]["review"]
    assert remote["connection"] == "HTTPS · operator configured"
    assert len(remote["deployment_sha256"]) == 64
    assert all(value not in json.dumps(payload) for value in
               ("PRIVATE_ENV_NAME", "private-route", "example.invalid"))
    request = {"profile": "model_job", "operation": "optimize"}
    assert http(service, "POST", "/v1/jobs", request) == (400, {"error": "REMOTE_SOURCE_PERMISSION_REQUIRED"})
    assert engine.request({**request, "allow_remote_source": True})["allow_remote_source"]


@pytest.mark.parametrize("remote, control, error", [
    (True, "shift_bug", "explicit LOCAL"),
    (False, "shared_arithmetic", "expected equivalence FAIL"),
    (False, "nonexistent", "expected equivalence FAIL"),
])
def test_replay_control_is_local_and_declared_negative(tmp_path, remote, control, error):
    with pytest.raises(ValueError, match=error):
        load_job_profiles(model_profiles(tmp_path, remote=remote, control=control))


def test_local_replay_catalog_preserves_control_origin(tmp_path):
    profile = load_job_profiles(model_profiles(tmp_path, control="shift_bug"))["model_job"]
    assert PROJECT / "benchmarks/alu4/incorrect_shift.sv" in profile.inputs
    engine = JobEngine({profile.name: profile}, None)
    info = engine.catalog()[0]["optimization"]
    assert info["replay_control"] == "shift_bug" and info["candidate_source"] == "replay_control"
    assert info["strategy"] == "refine_from_evidence"
    roles = info["model_routing"]["roles"]
    assert roles["generate"] == {"provider": "files", "model": None, "location": "LOCAL", "connection": None}
    assert roles["repair"]["model"] == "qwen-local" and roles["review"]["connection"] == "http://127.0.0.1:15556"
    job = {"profile": profile.name, "operation": "optimize", "allow_remote_source": True}
    with pytest.raises(ValueError, match="UNEXPECTED_REMOTE_SOURCE_PERMISSION"):
        engine.request(job)
    with pytest.raises(ValueError, match="INVALID_JOB_REQUEST"):
        engine.request({**job, "replay_control": "shift_bug"})


def test_operator_can_select_independent_model_strategy(tmp_path):
    path = model_profiles(tmp_path, strategy="independent_proposals")
    engine = JobEngine(load_job_profiles(path), None)
    assert engine.catalog()[0]["optimization"]["strategy"] == "independent_proposals"
    with pytest.raises(ValueError, match="Replay control requires refine_from_evidence"):
        load_job_profiles(model_profiles(tmp_path, control="shift_bug", strategy="independent_proposals"))
    with pytest.raises(ValueError, match="Invalid API optimization strategy"):
        load_job_profiles(model_profiles(tmp_path, strategy="unknown_method"))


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


def test_http_exports_the_accepted_alu_snapshot_and_serves_bound_sources(tmp_path):
    engine = JobEngine(load_job_profiles(PROJECT / "configs/demo_job_profiles.json"), ExperimentStore(tmp_path / "index.sqlite3"))
    queue = JobQueue(tmp_path / "state", engine.execute)
    service = SimpleNamespace(server_port=8765, token=TOKEN, engine=engine, queue=queue)
    try:
        code, submitted = http(service, "POST", "/v1/jobs", {"profile": "alu4", "operation": "optimize", "export_selected": True})
        assert code == 202
        job = wait_job(queue, submitted["id"])
        route = f"/v1/jobs/{job['id']}"
        _, result = http(service, "GET", route + "/result")
        assert result["export"]["reimport"] == "PASS" and result["export"]["selection_accepted"] is True
        code, archive = http(service, "GET", route + "/artifacts/design-export")
        assert code == 200
        code, source = http(service, "GET", route + "/artifacts/candidate_0001.source-1")
        assert code == 200
        with ZipFile(io.BytesIO(archive)) as packed:
            binding = json.loads(packed.read("export-binding.json"))
            assert binding["snapshot_sha256"] == result["best"]["source_sha256"]
            assert packed.read(binding["source_root"] + "/reference.sv") == source
        assert http(service, "GET", route + "/artifacts/reference.source-1", token=None)[0] == 401
        assert http(service, "POST", route + "/retry", idempotency="retry")[0] == 409
    finally:
        queue.close()


def test_http_retry_reuses_frozen_job_without_a_client_body(tmp_path):
    queue = JobQueue(tmp_path, lambda *_: {"native_status": "TIMEOUT"})
    service = SimpleNamespace(server_port=8765, token=TOKEN, queue=queue)
    try:
        original = queue.submit(request("example"))["id"]
        wait_job(queue, original)
        path = f"/v1/jobs/{original}/retry"
        assert http(service, "POST", path, token=None, idempotency="attempt")[0] == 401
        assert http(service, "POST", path, {"profile": "other"}, idempotency="attempt")[0] == 400
        code, response = http(service, "POST", path, idempotency="attempt")
        assert code == 202 and response["profile"] == "example"
        assert http(service, "POST", path, idempotency="attempt")[1]["id"] == response["id"]
        assert http(service, "POST", path, idempotency="new")[0] == 409
        remote = queue.submit({**request("remote"), "allow_remote_source": True})["id"]
        assert wait_job(queue, remote)["remote_source_authorized"] is True
        path = f"/v1/jobs/{remote}/retry"
        assert http(service, "POST", path, idempotency="remote-retry") == (409, {"error": "REMOTE_SOURCE_PERMISSION_REQUIRED"})
        assert http(service, "POST", path, idempotency="remote-retry", remote_retry=True)[0] == 202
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


def test_instance_impact_requires_token_and_rejects_shared_scope_leak():
    from rtl_engine.experiment_manager import fingerprint
    from rtl_engine.instance_optimization import SCHEMA

    definition = "leaf.sv:1.8:leaf"
    paths = ["top/a", "top/b"]
    row = {"sha256": "a" * 64, "parameters": {}, "parent": "top"}
    hierarchy = {"schema": SCHEMA, "top": "top", "instances": {"top": {"parent": None}, **dict.fromkeys(paths, row)},
                 "definitions": {definition: paths}, "core_boundaries": paths, "groups": {},
                 "design_sha256": "d" * 64}
    catalog = {"schema": SCHEMA, "hierarchy": hierarchy,
               "operations": {"assign": {"definition": definition, "base_sha256": row["sha256"],
                                         "parameter_sha256": [fingerprint({})]}}}
    server = SimpleNamespace(server_port=8765, token=TOKEN, queue=None, instance_catalog=catalog)
    query = {"policy": "shared", "scope": {"kind": "entire-design", "id": "top"},
             "edits": [{"operation": "assign", "policy": "shared",
                        "scope": {"kind": "single-instance", "id": "top/a"}}]}
    assert http(server, "GET", "/v1/instance-catalog", token=None)[0] == 401
    assert http(server, "POST", "/v1/instance-impact", query, token=None)[0] == 401
    assert http(server, "GET", "/v1/instance-catalog") == (200, catalog)
    assert http(server, "POST", "/v1/instance-impact", query)[0] == 400
    query["policy"] = query["edits"][0]["policy"] = "instance-specific"
    code, result = http(server, "POST", "/v1/instance-impact", query)
    assert code == 200 and result["direct"] == {"top/a": "assign"}
    assert result["protected"] == ["top/b"] and result["indirect"] == ["top"]


def test_idempotency_and_single_retry_survive_restart(tmp_path):
    from rtl_engine.job_queue import JobConflict

    work = lambda *_: {"native_status": "ERROR"}
    original = request("example")
    queue = JobQueue(tmp_path, work)
    try:
        first = queue.submit(original, key="first")["id"]
        assert queue.submit(original, key="first")["id"] == first
        with pytest.raises(JobConflict, match="IDEMPOTENCY_KEY_CONFLICT"):
            queue.submit(request("other"), key="first")
        assert wait_job(queue, first)["status"] == "FAILED"
        retry = queue.submit(original, key="retry", retry_of=first)["id"]
        assert wait_job(queue, retry)["status"] == "FAILED"
    finally:
        queue.close()
    queue = JobQueue(tmp_path, work)
    try:
        assert queue.submit(original, key="retry", retry_of=first)["id"] == retry
        with pytest.raises(JobConflict, match="RETRY_UNAVAILABLE"):
            queue.submit(original, key="another", retry_of=first)
        with pytest.raises(JobConflict, match="RETRY_UNAVAILABLE"):
            queue.submit(original, key="chained", retry_of=retry)
    finally:
        queue.close()


def test_instance_bundle_rejects_changed_parameter_and_defines(tmp_path):
    from dataclasses import replace
    from rtl_engine.configuration import load_config
    from rtl_engine.execution import sha256
    from rtl_engine.experiment_manager import fingerprint
    from rtl_engine.instance_job import read_bundle, reference_context
    from rtl_engine.instance_optimization import SCHEMA

    config = load_config(PROJECT / "configs/alu4_ppa_validation.json")
    reference = {"modules": {}}
    ledger = {m.relative_path: sha256(m.path) for m in config.reference.members}
    bundle = {"schema": SCHEMA, "reference": reference, "parameters": config.parameters,
              "reference_context_sha256": reference_context(config),
              "catalog": {"schema": SCHEMA, "top": config.top, "design_sha256": fingerprint(reference), "sources": ledger},
              "operations": {"approved": {}}, "variants": {"approved": {}}}
    path = tmp_path / "bundle.json"
    path.write_text(json.dumps(bundle))
    assert read_bundle(path, config)["catalog"]["sources"] == ledger
    with pytest.raises(ValueError, match="INVALID_INSTANCE_BUNDLE"):
        read_bundle(path, replace(config, parameters={"WIDTH": 9}))
    with pytest.raises(ValueError, match="INVALID_INSTANCE_BUNDLE"):
        read_bundle(path, replace(config, reference=replace(config.reference, defines={"CHANGED": None})))


def test_project_import_requires_bearer_and_same_origin_and_has_its_own_body_limit(tmp_path):
    import base64

    from rtl_engine.imported_projects import IMPORT_BODY_LIMIT, ProjectRegistry
    from rtl_engine.job_service import imported_profile

    engine = JobEngine({}, None)
    engine.projects = ProjectRegistry(tmp_path / "projects", imported_profile)
    server = SimpleNamespace(server_port=8765, token=TOKEN, engine=engine, queue=None)
    path = "/v1/projects"
    rtl = b"// " + b" " * 10000 + b"\nmodule import_top(input a, output y); assign y=a; endmodule\n"
    data = {"name": "Import API test", "top": "import_top",
            "files": [{"path": "top.v", "data": base64.b64encode(rtl).decode("ascii")}]}
    assert http(server, "POST", path, data, token=None)[0] == 401
    assert http(server, "POST", path, data, origin="https://example.invalid")[0] == 403
    assert http(server, "POST", "/v1/jobs", data)[0] == 413
    assert http(server, "POST", path, {"junk": "x" * IMPORT_BODY_LIMIT})[0] == 413
    assert http(server, "GET", path)[1] == {"projects": []}
    status, body = http(server, "POST", path, data)
    assert status == 201
    assert http(server, "GET", path)[1]["projects"] == [body["project"]]
    assert http(server, "GET", "/v1/algorithms", token=None)[0] == 401
    status, algorithms = http(server, "GET", "/v1/algorithms")
    assert status == 200 and len(algorithms["families"]) == 5
    assert algorithms["research_method"] == "UNSELECTED"
    assert http(server, "GET", "/v1/research-evidence", token=None)[0] == 401
    status, receipt = http(server, "GET", "/v1/research-evidence")
    assert status == 200 and receipt["origin"] == "historical_published_receipt"

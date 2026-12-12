"""Exercise loopback deployment, private tokens and additive queue recovery."""
import argparse
from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json
from rtl_engine.local_model import local_port, validate_model_assets
from scripts.check_pre_ec17_gpu import locks

BODY = {"profile": "alu4", "operation": "inspect", "profile_sha256": "test-legacy-stale"}


def run(root, *, model_negative=False):
    root.mkdir(parents=True, exist_ok=False)
    state, port = root / "state", local_port()
    command = [sys.executable, "-m", "scripts.release_cli", "--state", str(state),
               "--db", str(root / "experiments.sqlite3"), "--port", str(port)]

    def invoke(*args, expected=0, env=None):
        process = subprocess.run([*command, *args], capture_output=True, text=True, timeout=35,
                                 cwd=PROJECT, env=env)
        if process.returncode != expected:
            raise ValueError(f"Release {args[0]} got exit {process.returncode}: {process.stdout}")
        return json.loads(process.stdout)

    initial = invoke("setup")
    token = (state / "api.token").read_text().strip()
    assert invoke("setup") == initial and token == (state / "api.token").read_text().strip()
    assert state.stat().st_mode & 0o777 == 0o700
    assert (state / "api.token").stat().st_mode & 0o777 == 0o600
    before = invoke("doctor")
    low = invoke("doctor", expected=2, env={**os.environ, "RTL_ENGINE_MIN_FREE_BYTES": str(2**60)})
    assert low["paths"]["state"]["status"] == "INSUFFICIENT_DISK"
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", port))
        reserved.listen()
        conflict = invoke("doctor", expected=2)
        assert conflict["port"]["status"] == "PORT_IN_USE"
        failed_start = invoke("start", expected=2)
        assert "startup failed" in failed_start["error"]
    assert invoke("status")["status"] == "STOPPED"
    with closing(sqlite3.connect(state / "jobs.sqlite3")) as db, db:
        db.executescript("""CREATE TABLE jobs (
            seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, body TEXT NOT NULL,
            status TEXT NOT NULL, created_utc TEXT NOT NULL, started_utc TEXT, finished_utc TEXT,
            outcome TEXT, error_code TEXT);""")
        db.execute("INSERT INTO jobs(id,body,status,created_utc) VALUES(?,?,'RUNNING',?)",
                   ("d" * 32, json.dumps(BODY), "2000-01-01T00:00:00Z"))
    legacy = invoke("doctor")["sqlite"]["databases"]["queue"]
    assert legacy["effective_layout"] == "queue/1"

    def query(path, *, auth=True, origin=None):
        with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client:
            headers = {"Authorization": "Bearer " + token} if auth else {}
            if origin:
                headers["Origin"] = origin
            client.request("GET", path, headers=headers)
            response = client.getresponse()
            return response.status, response.read()

    try:
        started = invoke("start", "--workbench", "--capacity", "4")
        assert started["health"]["queue_capacity"] == 4
        assert invoke("start", expected=2)["status"] == "ERROR"
        assert query("/v1/health", auth=False)[0] == 401
        assert query("/v1/health", origin="https://invalid-origin.invalid")[0] == 403
        status, page = query("/workbench/", auth=False)
        assert status == 200 and token.encode() not in page
        info = json.loads(query("/v1/jobs/" + "d" * 32)[1])
        assert info["status"] == "INTERRUPTED" and info["error_code"] == "WORKER_RESTARTED"
    finally:
        invoke("stop")
    restarted = invoke("start", "--capacity", "4")
    try:
        assert restarted["health"]["status"] == "PASS"
        assert json.loads(query("/v1/jobs/" + "d" * 32)[1])["status"] == "INTERRUPTED"
    finally:
        assert invoke("stop")["status"] == "STOPPED"
    after = invoke("doctor")
    assert after["sqlite"]["databases"]["queue"]["effective_layout"] == "queue/2"
    assert after["sqlite"]["databases"]["experiments"]["effective_layout"] == "experiment-index/1"
    assert token not in (state / "server.log").read_text()
    digest_result = "NOT_RUN"
    if model_negative:
        lock = locks("05")[0]
        lock["model"]["sha256"] = "0" * 64
        try:
            validate_model_assets(lock)
        except ValueError as error:
            assert "pinned digest" in str(error)
            digest_result = "REJECTED"
        else:
            raise ValueError("Altered model digest was accepted")
    evidence = {"status": "PASS", "setup_idempotent": True, "wrong_asset_digest": digest_result,
                "before": before, "port_conflict": conflict["port"], "low_disk": low["paths"]["state"],
                "migrated": after["sqlite"]["databases"], "legacy": legacy, "stale_job": info["status"],
                "restarted": restarted["health"], "shutdown": "STOPPED", "anonymous": 401,
                "foreign_origin": 403, "secret_leaks": 0}
    save_json(root / "installation-evidence.json", evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model-negative", action="store_true")
    args = parser.parse_args()
    run(args.output.resolve(), model_negative=args.model_negative)

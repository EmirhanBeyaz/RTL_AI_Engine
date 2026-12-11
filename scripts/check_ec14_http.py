"""Run the registered small decoder experiment over the authenticated loopback API."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rtl_engine.execution import save_json, sha256
from rtl_engine.objectives import AREA, DELAY
from scripts.run_ec09_core import read


def run(root, evidence_name, record_name):
    frozen = read(root / "objective-constraint.json")["cases"]["live"]
    lock = read(root / "live-input-lock.json")
    assert sha256(root / "profiles.json") == lock["profile_sha256"]
    assert sha256(root / "decoder-manifest.json") == lock["configuration_sha256"]
    evidence = root / evidence_name
    evidence.mkdir()
    token = secrets.token_urlsafe(40)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    start = time.monotonic()
    with (evidence / "service.log").open("w") as log:
        server = subprocess.Popen([sys.executable, "-m", "rtl_engine", "--db", str(evidence / "experiments.sqlite3"),
                                   "serve", "--profiles", str(root / "profiles.json"), "--state-root", str(evidence / "jobs"),
                                   "--port", str(port)], env={**os.environ, "RTL_ENGINE_API_TOKEN": token},
                                  stdout=log, stderr=subprocess.STDOUT)

        def call(path, body=None, authenticated=True):
            headers = {"Authorization": f"Bearer {token}"} if authenticated else {}
            if body is not None:
                headers["Content-Type"] = "application/json"
            req = Request(f"http://127.0.0.1:{port}{path}", headers=headers,
                          data=None if body is None else json.dumps(body).encode())
            try:
                with urlopen(req, timeout=4) as response:
                    raw = response.read()
                    return response.status, json.loads(raw), hashlib.sha256(raw).hexdigest()
            except HTTPError as error:
                return error.code, json.loads(error.read()), None

        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                try:
                    assert call("/v1/profiles", authenticated=False)[0] == 401
                    break
                except OSError:
                    if server.poll() is not None:
                        raise
                    time.sleep(0.1)
            else:
                raise RuntimeError("Loopback API did not start")
            status, profiles, _ = call("/v1/profiles")
            assert status == 200
            request = {"profile": "decoder", "operation": "optimize", "objective_policy": frozen["policies"][0],
                       "budget": {"candidates": frozen["candidate_budget"], "eda_evaluations": frozen["new_eda_budget"]}}
            invalid = {
                "unauthenticated": call("/v1/jobs", request, False)[0],
                "over_budget": call("/v1/jobs", {**request, "budget": {"eda_evaluations": 2}})[0],
                "path_in_request": call("/v1/jobs", {**request, "artifact_path": "/outside/rtl.sv"})[0],
                "instance_job": call("/v1/jobs", {**request, "objective_policy": {**request["objective_policy"],
                     "scope": {"kind": "instance", "target": "unauthorized"}}})[0],
            }
            assert invalid == {"unauthenticated": 401, "over_budget": 400, "path_in_request": 400, "instance_job": 400}
            status, job, _ = call("/v1/jobs", request)
            assert status == 202
            job_path = "/v1/jobs/" + job["id"]
            deadline = time.monotonic() + 70
            while time.monotonic() < deadline:
                _, result, _ = call(job_path)
                if result.get("finished_utc"):
                    break
                time.sleep(0.2)
            assert result.get("status") == "COMPLETED", result
            status, native, digest = call(job_path + "/result")
            assert status == 200 and native["status"] == "IMPROVED"
            assert native["eda_evaluations"] == 1 and native["stop_reason"] == "EDA_EVALUATION_LIMIT"
            objective = native["objective_result"]
            ref, gate = objective["observations"]
            assert gate["gates"]["rtl"] == gate["gates"]["rtl_to_mapped"] == gate["gates"]["binding"] == "PASS"
            assert gate["metrics"][AREA] <= 255 and gate["metrics"][DELAY] < ref["metrics"][DELAY]
            assert native["attempts"][0]["target_sha256"] == lock["candidate_sha256"]
            assert native["attempts"][0]["status"] == "VERIFIED_IMPROVEMENT"
            assert native["attempts"][0]["objective_decision"] == "OBJECTIVE_IMPROVEMENT"
            assert native["sources_unchanged"] and native["measurement_inputs_unchanged"] and native["tool_and_recipe_inputs_unchanged"]
            save_json(root / record_name, {"status": "PASS", "job": job["id"], "result_sha256": digest,
                "native_result_path": str(next((evidence / "jobs/jobs" / job["id"] / "runs").glob("*/results.json"))),
                "elapsed_seconds": round(time.monotonic() - start, 3), "rejections": invalid, "profile_catalog": profiles,
                "request": request, "decision": objective, "independent_expected": "faster feasible verified c01"})
        finally:
            server.terminate()
            server.wait(timeout=10)
    assert token not in (evidence / "service.log").read_text()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--evidence", default="http")
    parser.add_argument("--record", default="api-acceptance.json")
    args = parser.parse_args()
    run(args.root.resolve(), args.evidence, args.record)

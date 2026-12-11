"""Exercise a pinned CPU model, an explicit GPU fallback and the real authenticated EDA job."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.local_model import hardware, local_port
from rtl_engine.region_transformations import TYPED_REGIONS


def run(root):
    out = root / "live"
    out.mkdir()
    system = hardware()
    assets = json.loads((PROJECT / "configs/demo_local_model.lock.json").read_text())
    assets["model"] = json.loads((PROJECT / "configs/demo_local_reviewer.lock.json").read_text())["model"]
    save_json(out / "model.lock.json", assets)
    save_json(out / "resources.json", system)
    managed = {"adapter": "llama_cpp_managed", "lock": "model.lock.json", "context_tokens": 8192,
               "threads": 4, "quantization": "Q4_K_M", "proposal_format": TYPED_REGIONS}
    routes = {"schema_version": 2, "providers": {"gpu": {**managed, "device": "gpu"}, "cpu": {**managed, "device": "cpu"},
                   "deterministic": {"adapter": "deterministic_regions"}},
              "roles": {"generate": ["cpu"], "analysis": ["cpu"]},
              "generator_choices": {"gpu_to_cpu": ["gpu", "cpu"], "deterministic_only": ["deterministic"]},
              "fallback_on": ["GPU_UNAVAILABLE", "RESOURCE_BUDGET_EXCEEDED"],
              "budget": {"calls": 1, "input_tokens": 14000, "output_tokens": 384, "completion_tokens": 384, "call_seconds": 45,
                         "max_cost_microusd": 0}}
    save_json(out / "routes.json", routes)
    prior = PROJECT / "artifacts/ec13/20261210-general-purpose-v4/leaf/evaluation-manifest.json"
    target = "rtl/compare_lane.sv"
    objective = {"schema_version": 1, "mode": "area", "scope": {"kind": "module", "target": "compare_lane"}}
    save_json(out / "profiles.json", {"schema_version": 1, "profiles": {"pilot": {"manifest": str(prior),
              "model_routes": "routes.json", "target_file": target, "operations": ["optimize"], "max_candidates": 1,
              "max_eda_evaluations": 1, "timeout_seconds": 95, "candidate_seconds": 85, "objective_policy": objective,
              "strategy": "independent_proposals"}, "default": {
              "manifest": str(PROJECT / "configs/alu4_ppa_validation.json"), "target_file": "reference.sv", "operations": ["optimize"],
              "max_candidates": 1, "max_eda_evaluations": 1, "timeout_seconds": 35, "candidate_seconds": 25,
              "objective_policy": {"schema_version": 1, "mode": "area", "scope": {"kind": "module", "target": "alu4"}}}}})
    save_json(out / "protocol-lock.json", {"scope": "one managed inference plus independent deterministic control",
             "config_sha256": sha256(prior), "routes_sha256": sha256(out / "routes.json"),
             "profiles_sha256": sha256(out / "profiles.json"), "model_lock_sha256": sha256(out / "model.lock.json")})
    token = secrets.token_urlsafe(40)
    port = local_port()
    with (out / "api.log").open("w") as log:
        server = subprocess.Popen([sys.executable, "-m", "rtl_engine", "--db", str(out / "index.sqlite3"), "serve",
                                   "--profiles", str(out / "profiles.json"), "--state-root", str(out / "state"), "--port", str(port)],
                                  env={**os.environ, "RTL_ENGINE_API_TOKEN": token}, stdout=log, stderr=subprocess.STDOUT)

        def call(path, data=None, auth=True):
            headers = {"Authorization": f"Bearer {token}"} if auth else {}
            if data is not None:
                headers["Content-Type"] = "application/json"
            req = Request(f"http://127.0.0.1:{port}{path}", headers=headers,
                          data=json.dumps(data).encode() if data is not None else None)
            try:
                with urlopen(req, timeout=6) as response:
                    return response.status, json.loads(response.read())
            except HTTPError as error:
                return error.code, json.loads(error.read())

        def job(choice=None, profile="pilot"):
            request = {"profile": profile, "operation": "optimize"}
            if profile == "pilot":
                request["provider_budget"] = {"calls": 1}
            if choice:
                request["model_provider"] = choice
            status, record = call("/v1/jobs", request)
            assert status == 202, record
            path = "/v1/jobs/" + record["id"]
            deadline = time.monotonic() + 105
            while time.monotonic() < deadline:
                _, row = call(path)
                if row["finished_utc"]:
                    status, native = call(path + "/result")
                    assert status == 200, row
                    artifact = next((out / "state/jobs" / record["id"] / "runs").glob("*/results.json"))
                    return {"id": record["id"], "job_status": row["status"], "native_status": native["status"],
                            "result_path": str(artifact), "result_sha256": sha256(artifact), "attempts": native["attempts"],
                            "objective_result": native.get("objective_result")}
                time.sleep(0.2)
            raise RuntimeError("Inference and EDA job did not finish within the registered deadline")

        try:
            until = time.monotonic() + 10
            while time.monotonic() < until:
                try:
                    assert call("/v1/providers", auth=False)[0] == 401
                    break
                except OSError:
                    if server.poll() is not None:
                        raise
                    time.sleep(0.1)
            else:
                raise RuntimeError("Loopback API failed to start")
            catalog = call("/v1/providers")
            assert catalog[0] == 200
            health = {p: call("/v1/provider-health", {"profile": "pilot", "provider": p}) for p in ("cpu", "gpu", "deterministic")}
            negative = {"unauthenticated": call("/v1/provider-health", {"profile": "pilot"}, False)[0],
                        "arbitrary_endpoint": call("/v1/provider-health", {"profile": "pilot", "endpoint": "http://127.0.0.1"})[0],
                        "unknown_provider": call("/v1/jobs", {"profile": "pilot", "operation": "optimize", "model_provider": "outside"})[0],
                        "oversized_budget": call("/v1/jobs", {"profile": "pilot", "operation": "optimize", "provider_budget": {"calls": 2}})[0]}
            assert set(negative.values()) == {400, 401}
            live = job(None if system["gpus"] else "gpu_to_cpu")
            control = job("deterministic_only")
            default = job(profile="default")
            assert default["objective_result"]["observations"][1]["gates"]["rtl_to_mapped"] == "PASS"
            save_json(root / "api-acceptance.json", {"status": "PASS", "catalog": catalog[1], "health": health, "negative": negative,
                                                     "live_job": live["id"], "deterministic_job": control["id"]})
            events = [a for attempt in live["attempts"] for a in attempt["model_call"].get("provider_calls", [])]
            observed = [x for x in events if x.get("provider_id") == "cpu" and x.get("transport_calls") == 1]
            inference_pass = bool(observed and observed[0]["status"] in {"PASS", "ABSTAIN"})
            save_json(root / "live-evidence.json", {"status": "PASS" if inference_pass else "PARTIAL",
                "observation": "real installed model and loopback llama.cpp; zero cloud expenditure",
                "live": live, "calls": events, "deterministic": control, "default_file_provider": default,
                "asset": assets["model"], "system": system,
                "gpu": "BLOCKED" if not system["gpus"] else "NOT_RUN", "server_live": "NOT_RUN", "cloud_live": "NOT_RUN"})
        finally:
            server.terminate()
            server.wait(timeout=12)
    assert token not in (out / "api.log").read_text()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    run(parser.parse_args().root.resolve())

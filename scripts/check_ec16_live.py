"""Run the frozen EC-16 local orchestration protocol over the authenticated loopback API."""
import argparse
import http.client
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from threading import Event
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rtl_engine.candidate_providers import LINE_EDITS, ProviderError
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import ExecutionBudget, ExecutionStopped, save_json, sha256
from rtl_engine.local_model import hardware, llama_command, llama_process, local_port, managed_slot, validate_model_assets
from rtl_engine.region_transformations import TYPED_REGIONS

MIN_FREE = 1_250_000_000
LEAF = PROJECT / "artifacts/ec13/20261210-general-purpose-v4/leaf/evaluation-manifest.json"
ALU = PROJECT / "configs/alu4_ppa_validation.json"


def configure(output):
    large = json.loads((PROJECT / "configs/demo_local_model.lock.json").read_text())
    small = large | {"model": json.loads((PROJECT / "configs/demo_local_reviewer.lock.json").read_text())["model"]}
    save_json(output / "qwen05.lock.json", small)
    save_json(output / "qwen15.lock.json", large)

    def provider(size, proposal=None, *, device="cpu", calls=1):
        result = {"adapter": "llama_cpp_managed", "lock": f"qwen{size}.lock.json",
                  "device": device, "context_tokens": 8192, "threads": 4, "quantization": "Q4_K_M",
                  "max_ram_bytes": 3 * 2**30, "budget": {"calls": calls, "total_seconds": 65,
                  "input_tokens": 20000, "output_tokens": 384, "completion_tokens": 192, "call_seconds": 55}}
        if proposal:
            result["proposal_format"] = proposal
        if device == "gpu":
            result.update(gpu_layers=999, max_vram_bytes=3 * 2**30)
        return result

    cpu = provider("05", TYPED_REGIONS)
    gpu = provider("05", TYPED_REGIONS, device="gpu")
    deterministic = {"adapter": "deterministic_regions"}
    fallback = ["ABSTAIN", "INVALID_RESPONSE", "GPU_UNAVAILABLE", "GPU_OFFLOAD_UNVERIFIED", "RESOURCE_BUDGET_EXCEEDED"]
    registrations = {
        "A": ({"det": deterministic}, {"generate": ["det"]}, "deterministic_only", {}),
        "B": ({"cpu": cpu, "gpu": gpu}, {"generate": ["cpu"]}, "single_model", {"generator_choices": {"gpu": ["gpu"]}}),
        "D": ({"cpu": cpu, "gpu": gpu, "det": deterministic}, {"generate": ["cpu", "det"]},
              "hybrid", {"fallback_on": fallback, "generator_choices": {"gpu_cpu_deterministic": ["gpu", "cpu", "det"]}}),
        "E": ({"analyzer": provider("05", calls=2), "generator": provider("15", TYPED_REGIONS)},
              {"analysis": ["analyzer"], "generate": ["generator"], "explanation": ["analyzer"]}, "sequential_multi_model", {}),
        "F": ({"det": deterministic, "critic": provider("15"), "repair": provider("05", LINE_EDITS)},
              {"generate": ["det"], "review": ["critic"], "repair": ["repair"]}, "critique_repair", {"review_seconds": 55}),
    }
    profiles = {}
    for arm, (providers, roles, mode, extra) in registrations.items():
        caps = {"calls": 3 if arm == "E" else 2 if arm == "F" else 1, "max_cost_microusd": 0,
                "total_seconds": 125, "call_seconds": 55, "input_tokens": 28000,
                "completion_tokens": 192, "output_tokens": 576, "max_ram_bytes": 3 * 2**30,
                "max_vram_bytes": 3 * 2**30}
        routes = {"schema_version": 2, "providers": providers, "roles": roles, "budget": caps,
                  "orchestration": {"mode": mode}, **extra}
        if arm == "F":
            routes["orchestration"].update(max_repair_rounds=1, max_critique_rounds=1)
        route_name = f"{arm}.routes.json"
        save_json(output / route_name, routes)
        src, file, top = (ALU, "reference.sv", "alu4") if arm == "F" else (LEAF, "rtl/compare_lane.sv", "compare_lane")
        profiles[arm] = {"manifest": str(src), "model_routes": route_name, "target_file": file, "operations": ["optimize"],
                         "max_candidates": 2 if arm == "F" else 1, "max_eda_evaluations": 2 if arm == "F" else 1,
                         "timeout_seconds": 150, "candidate_seconds": 80,
                         "objective_policy": {"schema_version": 1, "mode": "area", "scope": {"kind": "module", "target": top}}}
    profiles["F"]["replay_control"] = "shift_bug"
    save_json(output / "profiles.json", {"schema_version": 1, "profiles": profiles})
    save_json(output / "protocol-lock.json", {"starting_resources": hardware(), "reserve_bytes": MIN_FREE,
              "sha256": {p.name: sha256(p) for p in [LEAF, ALU, *output.glob("*.json")]},
              "roles": {arm: data[1] for arm, data in registrations.items()},
              "protocol": {"A": "native deterministic", "B": "CPU", "C": "same route/model and GPU choice",
                           "D": "explicit GPU → CPU → deterministic fallback when triggers apply",
                           "E": "0.5B analysis, 1.5B generation, 0.5B explanation", "F": "native incorrect fixture, critic, bound repair"}})
    return small


def probe(output, lock, device):
    target = output / f"native-{device}.log"
    transport = {"model": lock["model"]["alias"], "temperature": 0, "seed": 417, "max_tokens": 32,
                 "messages": [{"role": "user", "content": "Return a JSON object containing only the key status with value ready."}],
                 "response_format": {"type": "json_object"}}
    port = local_port()
    command = llama_command(lock, port, 8192, 4, device)
    receipt = {}
    limit = ExecutionBudget(time.monotonic() + 45, Event())
    started = time.monotonic()
    with managed_slot(limit), target.open("w+b") as log, llama_process(command, limit, log, receipt):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=limit.check())
        try:
            inf_start = time.monotonic()
            connection.request("POST", "/v1/chat/completions", json.dumps(transport), {"Content-Type": "application/json"})
            reply = connection.getresponse()
            assert reply.status == 200
            response = json.loads(reply.read(65536))
        finally:
            connection.close()
        inference = time.monotonic() - inf_start
    usage = response["usage"]
    timings = response.get("timings", {})
    answer = json.loads(response["choices"][0]["message"]["content"])
    return {"status": "PASS" if answer == {"status": "ready"} else "FAIL", "device": device,
            "protocol": transport, "configured_context_tokens": 8192, "threads": 4, "gpu_layers": 999 if device == "gpu" else 0,
            "prompt_tokens": usage["prompt_tokens"], "completion_tokens": usage["completion_tokens"],
            "prompt_tokens_per_second": timings.get("prompt_per_second"),
            "generation_tokens_per_second": timings.get("predicted_per_second"),
            "inference_seconds": inference, "command_seconds": time.monotonic() - started, "resources": receipt, "answer": answer,
            "native_log": str(target), "native_log_sha256": sha256(target)}


def launch(root, resume_api=False, *, configure_gpu=None, retry_hybrid=False):
    output = root / "live"
    if resume_api:
        results = json.loads((root / "live-evidence.json").read_text())["arms"]
        if set(results) != set("ABCDEF"):
            raise ValueError("Resume requires all frozen arms to have completed")
    elif configure_gpu is not None:
        output.mkdir(parents=True)
        configure_gpu(output)
        machine = hardware()
        results = {}
    else:
        output.mkdir(parents=True)
        lock = configure(output)
        validate_model_assets(lock)
        machine = hardware()
        cpu = probe(output, lock, "cpu")
        assert cpu["resources"]["unloaded"]
        gpu = {"status": "BLOCKED", "gpu_layers": 999, "reason": "NVIDIA driver inaccessible on host",
               "prompt_tokens": None, "completion_tokens": None, "observed_peak_vram_bytes": None}
        if machine["gpus"]:
            try:
                gpu = probe(output, lock, "gpu")
                if not (gpu["resources"].get("observed_peak_vram_bytes") and gpu["resources"].get("vram_release_observed")):
                    gpu["status"] = "PARTIAL"
            except (ProviderError, OSError, ValueError, AssertionError, ExecutionStopped) as error:
                gpu = {"status": "BLOCKED", "reason": getattr(error, "code", type(error).__name__)}
        save_json(root / "cpu-gpu-comparison.json", {"status": "PASS" if cpu["status"] == gpu["status"] == "PASS" else "PARTIAL",
                  "model_sha256": lock["model"]["sha256"], "cpu": cpu, "gpu": gpu, "speedup": None if gpu["status"] != "PASS" else
                  gpu["generation_tokens_per_second"] / cpu["generation_tokens_per_second"]
                  if gpu["generation_tokens_per_second"] and cpu["generation_tokens_per_second"] else None})
        results = {}
    token, port = secrets.token_urlsafe(40), local_port()
    log_path = output / ("api-resume.log" if resume_api else "api.log")
    with log_path.open("w") as log:
        server = subprocess.Popen([sys.executable, "-m", "rtl_engine", "--db", str(output / "index.sqlite3"), "serve",
                                   "--profiles", str(output / "profiles.json"), "--state-root", str(output / "state"),
                                   "--port", str(port)], env={**os.environ, "RTL_ENGINE_API_TOKEN": token}, stdout=log, stderr=subprocess.STDOUT)

        def call(path, data=None, auth=True, method=None):
            headers = {"Authorization": f"Bearer {token}"} if auth else {}
            if data is not None:
                headers["Content-Type"] = "application/json"
            request = Request(f"http://127.0.0.1:{port}{path}", headers=headers,
                              data=json.dumps(data).encode() if data is not None else None, method=method)
            try:
                with urlopen(request, timeout=6) as response:
                    return response.status, json.loads(response.read())
            except HTTPError as error:
                return error.code, json.loads(error.read())

        def job(arm, choice=None, cancel=False):
            if shutil.disk_usage(output).free < MIN_FREE:
                raise RuntimeError("reserved disk space reached")
            data = {"profile": arm, "operation": "optimize"}
            if choice:
                data["model_provider"] = choice
            started = time.monotonic()
            code, row = call("/v1/jobs", data)
            assert code == 202, row
            endpoint = "/v1/jobs/" + row["id"]
            job_id = row["id"]
            for _ in range(800):
                _, row = call(endpoint)
                if cancel and row["status"] == "RUNNING":
                    code, _ = call(endpoint + "/cancel", method="POST")
                    assert code in {200, 202}
                    cancel = False
                if row["finished_utc"]:
                    if row["status"] == "CANCELLED":
                        return {"id": job_id, "status": "CANCELLED", "wall_seconds": time.monotonic() - started}
                    code, native = call(endpoint + "/result")
                    assert code == 200, row
                    result = next((output / "state/jobs" / job_id / "runs").glob("*/results.json"))
                    return {"id": job_id, "queue_status": row["status"], "status": native["status"],
                            "wall_seconds": time.monotonic() - started, "result_path": str(result), "result_sha256": sha256(result),
                            "trial_statuses": [{"name": t["name"], "status": t["status"],
                                "rtl": t.get("equivalence", {}).get("status", "NOT_RUN"),
                                "replay": t.get("counterexample_replay", {}).get("status", "NOT_RUN"),
                                "mapped": t.get("technology_measurement", {}).get("postmap_verification", {}).get("status", "NOT_RUN"),
                                "binding": t.get("technology_measurement", {}).get("artifact_binding", {}).get("status", "NOT_RUN")}
                                for t in native["trials"]], "orchestration": native.get("orchestration"),
                            "eda_evaluations": native.get("eda_evaluations"), "objective_result": native.get("objective_result")}
                time.sleep(0.2)
            raise RuntimeError("EC-16 job did not finish within its deadline")

        try:
            for _ in range(100):
                try:
                    code, catalog = call("/v1/providers")
                    assert code == 200
                    break
                except OSError:
                    if server.poll() is not None:
                        raise
                    time.sleep(0.1)
            else:
                raise RuntimeError("EC-16 API did not start")
            if retry_hybrid:
                save_json(root / "gpu-hybrid-two-call.json", job("D2", choice="gpu_cpu_deterministic"))
                return
            health = {p: call("/v1/provider-health", {"profile": "B", "provider": p}) for p in ("cpu", "gpu")}
            negative = {"anonymous": call("/v1/providers", auth=False)[0],
                        "unknown_deployment": call("/v1/jobs", {"profile": "B", "operation": "optimize", "model_provider": "arbitrary"})[0],
                        "budget_increase": call("/v1/jobs", {"profile": "B", "operation": "optimize", "provider_budget": {"calls": 2}})[0],
                        "external_source_permission_on_local": call("/v1/jobs", {"profile": "B", "operation": "optimize", "allow_remote_source": True})[0],
                        "instance_override": call("/v1/jobs", {"profile": "B", "operation": "optimize", "instance": "other.design"})[0]}
            assert set(negative.values()) == {400, 401}
            if not resume_api:
                for arm in "ABCDEF":
                    if arm == "C" and not machine["gpus"]:
                        results[arm] = {"status": "BLOCKED", "reason": "GPU_UNAVAILABLE", "inference_calls": 0}
                    else:
                        profile = "B" if arm == "C" else arm
                        choice = {"C": "gpu", "D": "gpu_cpu_deterministic"}.get(arm)
                        results[arm] = job(profile, choice)
                    save_json(root / "live-evidence.json", {"scope": "pinned local models and native EDA", "arms": results,
                              "remote_inference": "NOT_RUN", "paid_api_calls": 0})
            replay_path = "/artifacts/candidate_0001.repair-replay"
            isolation = {"owner": call("/v1/jobs/" + results["F"]["id"] + replay_path)[0],
                         "different_job": call("/v1/jobs/" + results["A"]["id"] + replay_path)[0],
                         "anonymous": call("/v1/jobs/" + results["F"]["id"] + replay_path, auth=False)[0]}
            assert isolation == {"owner": 200, "different_job": 404, "anonymous": 401}
            cancelled = job("B", choice="gpu" if configure_gpu is not None else None, cancel=True)
            assert cancelled["status"] == "CANCELLED"
            if configure_gpu is not None:
                save_json(root / "resource-fallback.json", job("D", choice="budget_to_cpu"))
            save_json(root / "api-acceptance.json", {"status": "PASS", "catalog": catalog, "health": health,
                         "negative": negative, "artifact_isolation": isolation, "cancellation": cancelled,
                         "job_ids": {a: r.get("id") for a, r in results.items()}})
        finally:
            server.terminate()
            server.wait(timeout=12)
    assert token not in log_path.read_text()
    for p in (root / "api-acceptance.json", root / "live-evidence.json"):
        assert token not in p.read_text()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--resume-api", action="store_true")
    args = parser.parse_args()
    launch(args.root.resolve(), args.resume_api)

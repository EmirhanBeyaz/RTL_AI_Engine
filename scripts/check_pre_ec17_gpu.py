"""Install verified llama.cpp release assets and measure the pinned CPU/CUDA pair."""
import argparse
import http.client
import json
from pathlib import Path
import statistics
import tarfile
from threading import Event
import time

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import DiskReserve, ExecutionBudget, ExecutionStopped, save_json, sha256
from rtl_engine.local_model import hardware, library_directory, llama_command, llama_process, local_port, managed_slot, validate_model_assets
from scripts.check_ec16_live import configure, launch

RELEASE = "b12753"
RELEASE_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{RELEASE}"
ROOT = PROJECT / ".tools/llama-b12753-cuda128"
ASSET = f"llama-{RELEASE}-bin-ubuntu-cuda-12.8-x64.tar.gz"
SHA = {
    ASSET: "1b39c5dedfb74a1cdc0f18798f31787fd012d9e9f60fa9d8f0e4cb4d3c4af002",
    "cudart-" + ASSET: "e368076a3d44385d68c06316bd457cc20eda682893a7e79e907941e24a98fd63",
}
CONTEXT = 4096
CAP = 3 * 2**30


def rel(path):
    return path.relative_to(PROJECT).as_posix()


def install(output):
    manifest = {}
    for name, digest in SHA.items():
        archive = ROOT / name
        if sha256(archive) != digest:
            raise ValueError(f"Vendor digest differs: {name}")
        destination = ROOT / "dependencies" if name.startswith("cudart-") else ROOT
        with tarfile.open(archive, "r:gz") as bundle:
            unpack = sum(m.size for m in bundle.getmembers() if m.isfile())
            DiskReserve(destination).check(unpack)
            bundle.extractall(destination, filter="data")
        manifest[name] = {"url": f"{RELEASE_URL}/{name}", "sha256": digest,
                          "download_bytes": archive.stat().st_size, "unpacked_regular_bytes": unpack,
                          "installed_to": rel(destination)}
    save_json(output / "runtime-installation.json", {
        "release": RELEASE, "cuda_build": "12.8", "packages": manifest, "llama_license": "MIT",
        "cuda_libraries_license": "NVIDIA CUDA Toolkit EULA and redistribution terms",
        "verification": "Publisher GitHub release SHA-256",
    })


def locks(size):
    cpu = json.loads((PROJECT / "configs/demo_local_model.lock.json").read_text())
    if size == "05":
        cpu["model"] = json.loads((PROJECT / "configs/demo_local_reviewer.lock.json").read_text())["model"]
    accelerated = {**cpu, "runtime": {
        "release": RELEASE, "server": rel(ROOT / f"llama-{RELEASE}/llama-server"),
        "archive": rel(ROOT / ASSET), "sha256": SHA[ASSET],
        "libraries": {"root": rel(ROOT / "dependencies"), "archive": rel(ROOT / ("cudart-" + ASSET)),
                      "search": ("cudart-" + ASSET).removesuffix(".tar.gz"),
                      "sha256": SHA["cudart-" + ASSET]},
    }}
    return cpu, accelerated


def configure_gpu(output):
    configure(output)
    for size in ("05", "15"):
        _, gpu = locks(size)
        save_json(output / f"qwen{size}-cuda.lock.json", gpu)
    for arm, devices in {"B": {"gpu": 999}, "D": {"gpu": 8}, "E": {"analyzer": 999, "generator": 999}}.items():
        path = output / f"{arm}.routes.json"
        config = json.loads(path.read_text())
        for name, layers in devices.items():
            provider = config["providers"][name]
            lock = provider["lock"].removesuffix(".lock.json")
            provider.update(lock=f"{lock}-cuda.lock.json", device="gpu", gpu_layers=layers,
                            max_vram_bytes=CAP)
        if arm == "D":
            config["providers"]["gpu_budget"] = {**config["providers"]["gpu"], "max_vram_bytes": 32 * 2**20}
            config["generator_choices"]["budget_to_cpu"] = ["gpu_budget", "cpu", "det"]
        save_json(path, config)
    save_json(output / "gpu-protocol.json", {
        "scope": "B CPU; C full GPU; D partial GPU with explicit CPU/deterministic fallback; E sequential GPU; F native FAIL control",
        "inputs": {path.name: sha256(path) for path in sorted(output.glob("*.json"))},
    })


def benchmark(output, lock, mode):
    validate_model_assets(lock)
    gpu = mode != "cpu"
    layers = 8 if mode == "partial" else 999 if gpu else 0
    budget = ExecutionBudget(time.monotonic() + 110, Event())
    receipt = {}
    port = local_port()
    transport = {
        "model": lock["model"]["alias"], "temperature": 0, "seed": 417, "max_tokens": 48, "cache_prompt": False,
        "messages": [{"role": "user", "content": "Return only a JSON object with a status field containing the value ready."}],
        "response_format": {"type": "json_object"},
    }
    command = llama_command(lock, port, CONTEXT, 4, "gpu" if gpu else "cpu", layers)
    log = output.with_suffix(".log")
    trials = []
    started = time.monotonic()
    with managed_slot(budget), log.open("w+b") as native, llama_process(
            command, budget, native, receipt, vram_limit=CAP if gpu else None,
            libraries=library_directory(lock)):
        for _ in range(3):
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=budget.check())
            begin = time.monotonic()
            try:
                connection.request("POST", "/v1/chat/completions", json.dumps(transport), {"Content-Type": "application/json"})
                reply = connection.getresponse()
                if reply.status != 200:
                    raise ValueError(f"Native response status {reply.status}")
                answer = json.loads(reply.read(65536))
            finally:
                connection.close()
            choice = answer["choices"][0]
            trials.append({"seconds": time.monotonic() - begin, "usage": answer["usage"], "timings": answer.get("timings", {}),
                           "answer": choice["message"]["content"], "finish_reason": choice["finish_reason"]})
    valid = all(json.loads(row["answer"]) == {"status": "ready"} for row in trials)
    native_gpu = bool(receipt.get("observed_peak_vram_bytes") and receipt.get("vram_release_observed"))
    result = {"status": "PASS" if valid and receipt["unloaded"] and (not gpu or native_gpu) else "PARTIAL",
              "protocol": transport, "context": CONTEXT, "threads": 4, "layers_requested": layers,
              "model_sha256": lock["model"]["sha256"], "runtime": lock["runtime"]["release"],
              "native_log": str(log), "resources": receipt, "warm_up": trials[0], "samples": trials[1:],
              "inference_median_seconds": statistics.median(x["seconds"] for x in trials[1:]),
              "elapsed_seconds": time.monotonic() - started}
    save_json(output.with_suffix(".json"), result)
    return result


def cancel_loaded_gpu(output, lock):
    validate_model_assets(lock)
    stopped = Event()
    limit = ExecutionBudget(time.monotonic() + 60, stopped)
    receipt = {}
    command = llama_command(lock, local_port(), CONTEXT, 4, "gpu")
    try:
        with managed_slot(limit), (output / "native-gpu-cancel.log").open("w+b") as log, llama_process(
                command, limit, log, receipt, vram_limit=CAP, libraries=library_directory(lock)):
            stopped.set()
            limit.check()
    except ExecutionStopped as error:
        assert error.status == "CANCELLED"
    assert receipt.get("loaded") and receipt.get("unloaded") and receipt.get("vram_release_observed") is True
    save_json(output / "native-gpu-cancel.json", {"status": "PASS", "resources": receipt})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--cpu-only", action="store_true")
    parser.add_argument("--api", action="store_true")
    parser.add_argument("--retry-hybrid", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    save_json(output / "hardware.json", hardware())
    if args.install:
        install(output)
    if args.retry_hybrid:
        live = output / "live"
        profiles = json.loads((live / "profiles.json").read_text())
        routes = json.loads((live / "D.routes.json").read_text())
        routes["budget"]["calls"] = 2
        save_json(live / "D2.routes.json", routes)
        profiles["profiles"]["D2"] = {**profiles["profiles"]["D"], "model_routes": "D2.routes.json"}
        save_json(live / "profiles.json", profiles)
        launch(output, resume_api=True, retry_hybrid=True)
        return
    if args.api:
        launch(output, configure_gpu=configure_gpu)
        cancel_loaded_gpu(output, locks("05")[1])
        return
    for size in ("05", "15"):
        cpu, gpu = locks(size)
        for mode in (("cpu",) if args.cpu_only else ("cpu", "full", "partial")):
            target = output / f"qwen{size}-{mode}"
            if not target.with_suffix(".json").exists():
                benchmark(target, cpu if mode == "cpu" else gpu, mode)


if __name__ == "__main__":
    main()

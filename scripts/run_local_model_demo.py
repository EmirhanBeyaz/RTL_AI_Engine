"""Run a pinned offline CPU model through the real optimization controller."""
import argparse
from contextlib import ExitStack, contextmanager
from dataclasses import replace
import http.client
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
from threading import Event
import time
from uuid import uuid4

from rtl_engine.candidate_providers import ChatProvider, FileProvider, Location
from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.model_routes import ModelRoutes
from rtl_engine.optimization import ConstrainedMinimum, Limits, RefineFromEvidence, optimize


class SeedThenModel:
    """Inject a known failing control, then ask the real provider to repair it."""

    def __init__(self, provider, candidate):
        self.provider = provider
        self.identity = replace(provider.identity, provider="seed_then_llama_cpp")
        self.seed = FileProvider((("known_failing_seed", "reference.sv", candidate),))

    def propose(self, request, budget):
        if request.attempt == 1:
            return self.seed.propose(request, budget)
        return self.provider.propose(request, budget)


def validate_downloads(lock):
    entries = ((lock["runtime"]["archive"], lock["runtime"]["sha256"]),
               (lock["model"]["file"], lock["model"]["sha256"]))
    for name, digest in entries:
        if sha256(PROJECT / name) != digest:
            raise ValueError("Local model or runtime package differs from the pinned publisher digest")
    # Compare extracted executables and libraries with the verified archive.
    import hashlib
    import tarfile
    runtime = PROJECT / Path(lock["runtime"]["server"]).parent.parent
    with tarfile.open(PROJECT / lock["runtime"]["archive"], "r:gz") as archive:
        for member in archive:
            local = runtime / member.name
            if member.isfile():
                with archive.extractfile(member) as data:
                    if sha256(local) != hashlib.file_digest(data, "sha256").hexdigest():
                        raise ValueError("Extracted local runtime differs from pinned archive")
            elif member.issym() and (not local.is_symlink() or os.readlink(local) != member.linkname):
                raise ValueError("Extracted runtime link differs from pinned archive")


def available_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def wait_ready(process, port, cancel):
    deadline = time.monotonic() + 45
    while not cancel.is_set() and time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Offline model server exited during startup")
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            conn.request("GET", "/health")
            response = conn.getresponse()
            if response.status == 200:
                return
        except OSError:
            pass
        finally:
            conn.close()
        cancel.wait(0.25)
    raise RuntimeError("Offline model server did not become ready")


@contextmanager
def offline_model(lock, directory, cancel, *, record, log, mode, ctx_size=8192):
    port = available_port()
    server = PROJECT / lock["runtime"]["server"]
    alias = lock["model"]["alias"]
    command = [
        str(server), "--offline", "--no-webui", "--host", "127.0.0.1",
        "--port", str(port), "--alias", alias, "--model", str(PROJECT / lock["model"]["file"]),
        "--threads", "4", "--ctx-size", str(ctx_size), "--parallel", "1", "--n-gpu-layers", "0",
        "--log-verbosity", "1",
    ]
    save_json(directory / record, {
        "command": command, "lock": lock, "server_sha256": sha256(server), "mode": mode,
    })
    with (directory / log).open("wb") as output:
        process = subprocess.Popen(command, stdout=output, stderr=output)
        try:
            wait_ready(process, port, cancel)
            yield ChatProvider(alias, Location.LOCAL, port=port)
        finally:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("generation", "repair"), default="generation")
    parser.add_argument("--candidates", type=int, default=3)
    parser.add_argument("--review", action="store_true", help="Run a second pinned local model as reviewer")
    args = parser.parse_args()
    lock = json.loads((PROJECT / "configs/demo_local_model.lock.json").read_text())
    validate_downloads(lock)
    if args.review:
        reviewer = json.loads((PROJECT / "configs/demo_local_reviewer.lock.json").read_text())
        review_lock = {**lock, "model": reviewer["model"]}
        validate_downloads(review_lock)
    phase = "phase_c" if args.review else "phase_b"
    directory = PROJECT / "artifacts/optimization" / phase / (args.mode + "_" + uuid4().hex)
    directory.mkdir(parents=True, exist_ok=False)
    cancel = Event()

    def stop(_signal, _frame):
        cancel.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    with ExitStack() as stack:
        generator = stack.enter_context(offline_model(lock, directory, cancel, record="runtime.json",
                                                      log="server.log", mode=args.mode))
        routes = None
        if args.review:
            reviewer = stack.enter_context(offline_model(review_lock, directory, cancel, record="reviewer_runtime.json",
                                                         log="reviewer_server.log", mode="review"))
            routes = ModelRoutes(repair=generator, reviewer=reviewer)
        config = load_config(PROJECT / "configs/alu4_ppa_validation.json")
        provider = generator
        if args.mode == "repair":
            bad = next(c for c in config.candidates if c.expected_equivalence == "FAIL")
            provider = SeedThenModel(generator, bad.source_set.members[0].path)
            if args.review:
                provider = provider.seed
        report = optimize(config, "reference.sv", provider, ConstrainedMinimum(),
                          Limits(args.candidates, 400, 90),
                          ExperimentStore(PROJECT / "artifacts/experiments/index.sqlite3"),
                          directory / "runs", strategy=RefineFromEvidence(), cancel=cancel, model_routes=routes)
        save_json(directory / "summary.json", {"result_path": report["result_path"], "status": report["status"]})
        print(str(directory), report["status"], flush=True)
        return 0 if report["status"] in {"IMPROVED", "NO_IMPROVEMENT"} else 2


if __name__ == "__main__":
    raise SystemExit(main())

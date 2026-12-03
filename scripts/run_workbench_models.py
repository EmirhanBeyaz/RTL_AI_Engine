"""Serve the offline academic workbench with two verified local model assets."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import signal
import socket
from threading import Event

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json
from rtl_engine.job_api import serve
from scripts.run_local_model_demo import offline_model, validate_downloads


def llama_role(provider):
    return {"adapter": "llama_cpp", "model": provider.identity.model, "port": provider.endpoint[2]}


def write_profiles(directory, generator, reviewer, unavailable_port=None):
    configs = PROJECT / "configs"
    catalog = json.loads((configs / "demo_job_profiles.json").read_text())
    profiles = catalog["profiles"]
    for base in profiles.values():
        base["manifest"] = str(configs / base["manifest"])
    base = {**profiles["alu4"], "operations": ["optimize"], "max_candidates": 3,
            "timeout_seconds": 300, "candidate_seconds": 90}

    def add(name, routes, **options):
        path = directory / f"{name}.routes.json"
        save_json(path, {"schema_version": 1, **routes})
        profiles[name] = {**base, "model_routes": path.name, **options}

    roles = {"generate": llama_role(generator), "repair": llama_role(generator),
             "review": llama_role(reviewer), "review_seconds": 45}
    add("alu4_local_models", roles)
    add("alu4_replay_repair", roles, replay_control="shift_bug", max_candidates=4)
    if unavailable_port is not None:
        add("acceptance_model_error", {"generate": {**roles["generate"], "port": unavailable_port}}, max_candidates=1)
        add("acceptance_model_timeout", {"generate": roles["generate"]}, max_candidates=1, candidate_seconds=0.15)
        add("acceptance_remote_permission", {"generate": roles["generate"],
            "review": {"adapter": "server", "model": "permission-control",
                       "endpoint": f"https://127.0.0.1:{unavailable_port}/v1/chat/completions"}}, max_candidates=1)
    path = directory / "profiles.json"
    save_json(path, catalog)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New directory for runs, logs and databases")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--acceptance-controls", action="store_true", help="Add timeout, error and consent test profiles")
    args = parser.parse_args()
    if not re.fullmatch(r"[!-~]{32,256}", os.environ.get("RTL_ENGINE_API_TOKEN", "")):
        parser.error("Set RTL_ENGINE_API_TOKEN to a private access token of 32–256 printable ASCII characters")
    directory = args.output.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    lock = json.loads((PROJECT / "configs/demo_local_model.lock.json").read_text())
    reviewer_lock = json.loads((PROJECT / "configs/demo_local_reviewer.lock.json").read_text())
    review = {**lock, "model": reviewer_lock["model"]}
    cancel = Event()

    def stop(_signal, _frame):
        cancel.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    validate_downloads(lock)
    validate_downloads(review)
    with ExitStack() as stack:
        generator = stack.enter_context(offline_model(lock, directory, cancel, record="generator-runtime.json",
                                                    log="generator.log", mode="generate_and_repair"))
        reviewer = stack.enter_context(offline_model(review, directory, cancel, record="reviewer-runtime.json",
                                                   log="reviewer.log", mode="review"))
        port = None
        if args.acceptance_controls:
            # Hold a bound port without a listener. All control connections remain on loopback.
            socket_guard = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
            socket_guard.bind(("127.0.0.1", 0))
            port = socket_guard.getsockname()[1]
        profile_path = write_profiles(directory, generator, reviewer, port)
        if cancel.is_set():
            return 130
        return serve(profile_path, directory / "state", directory / "experiments.sqlite3", args.port, workbench=True)


if __name__ == "__main__":
    raise SystemExit(main())

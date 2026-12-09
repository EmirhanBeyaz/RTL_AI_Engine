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

from rtl_engine.candidate_providers import EDIT_FORMATS, EXACT_EDITS, LINE_EDITS
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json
from rtl_engine.job_api import serve
from rtl_engine.region_transformations import GUIDED_REGIONS, TYPED_REGIONS, UNIQUE_REGIONS
from rtl_engine.rtl_regions import REGION_EDITS, RegionSchedule
from scripts.run_local_model_demo import offline_model, validate_downloads


def llama_role(provider):
    return {"adapter": "llama_cpp", "model": provider.identity.model, "port": provider.endpoint[2]}


def write_profiles(directory, generator, reviewer, unavailable_port=None, *,
                   ec03_format=None, ec04=False, ec05=False, ec06=False, ec07=False):
    configs = PROJECT / "configs"
    catalog = json.loads((configs / "demo_job_profiles.json").read_text())
    profiles = catalog["profiles"]
    for base in profiles.values():
        base["manifest"] = str(configs / base["manifest"])
    base = {**profiles["alu4"], "operations": ["optimize"], "max_candidates": 3,
            "timeout_seconds": 300, "candidate_seconds": 90}

    def add(name, routes, *, defaults=base, **options):
        path = directory / f"{name}.routes.json"
        save_json(path, {"schema_version": 1, **routes})
        profiles[name] = {**defaults, "model_routes": path.name, **options}

    roles = {"generate": llama_role(generator), "repair": llama_role(generator),
             "review": llama_role(reviewer), "review_seconds": 45}
    add("alu4_local_models", roles)
    add("alu4_replay_repair", roles, replay_control="shift_bug", max_candidates=4)
    if ec03_format:
        decoder = {**profiles["cv32e40p_decoder_rv32imfc"], "max_candidates": 3,
                   "timeout_seconds": 540, "candidate_seconds": 150}
        edit_role = {**roles["generate"], "proposal_format": ec03_format}
        decoder_roles = {"generate": edit_role, "repair": edit_role, "review": roles["review"], "review_seconds": 60}
        add("cv32e40p_ec03_independent", decoder_roles, defaults=decoder, strategy="independent_proposals")
        add("cv32e40p_ec03_evidence", decoder_roles, defaults=decoder, strategy="refine_from_evidence")
        add("cv32e40p_ec03_replay_control", decoder_roles, defaults=decoder, operations=["optimize"],
            replay_control="incorrect_flag", max_candidates=2, timeout_seconds=350)
    if ec04:
        decoder = {**profiles["cv32e40p_decoder_rv32imfc"], "max_candidates": 2,
                   "timeout_seconds": 330, "candidate_seconds": 150}
        for name, protocol in (("full", None), ("exact", EXACT_EDITS), ("line", LINE_EDITS), ("region", REGION_EDITS)):
            role = {**roles["generate"], "matched_generation": True}
            if protocol:
                role["proposal_format"] = protocol
            add("cv32e40p_ec04_" + name, {"generate": role}, defaults=decoder, strategy="independent_proposals")
    if ec05 or ec06 or ec07:
        decoder = {**profiles["cv32e40p_decoder_rv32imfc"], "max_candidates": 6,
                   "timeout_seconds": 690, "candidate_seconds": 110}
        for study, enabled in (("ec05", ec05), ("ec06", ec06), ("ec07", ec07)):
            if not enabled:
                continue
            qualification = {}
            if study in {"ec06", "ec07"}:
                locked = (configs / "cv32e40p_ec06_region_schedule.json").read_bytes()
                schedule = json.loads(locked)
                if len(RegionSchedule.from_manifest(schedule).region_ids) != decoder["max_candidates"]:
                    raise ValueError("Decoder candidate budget and region schedule disagree")
                (directory / f"{study}-region-schedule.json").write_bytes(locked)
                qualification["region_schedule"] = schedule
            decision = ("typed", TYPED_REGIONS) if study == "ec07" else ("unique", UNIQUE_REGIONS)
            for name, protocol in (("free", REGION_EDITS), decision, ("guided", GUIDED_REGIONS),
                                   ("deterministic", None)):
                if protocol is None:
                    role = {"adapter": "deterministic_regions"}
                else:
                    role = {**roles["generate"], "matched_generation": True, "proposal_format": protocol}
                add(f"cv32e40p_{study}_{name}", {"generate": {**role, **qualification}},
                    defaults=decoder, strategy="independent_proposals")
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
    parser.add_argument("--ec03", action="store_true", help="Add the paired real decoder experiment profiles")
    parser.add_argument("--ec04", action="store_true", help="Add four matched real decoder candidate generation profiles")
    parser.add_argument("--ec05", action="store_true", help="Add bounded structured decoder transformation profiles")
    parser.add_argument("--ec06", action="store_true", help="Add fixed eligible-region decoder profiles")
    parser.add_argument("--ec07", action="store_true", help="Compare free expressions and model-selected typed operations")
    parser.add_argument("--ec03-format", choices=EDIT_FORMATS, default=LINE_EDITS, help="Decoder proposal format")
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
    ctx_size = 16384 if args.ec03 or args.ec04 or args.ec05 or args.ec06 or args.ec07 else 8192
    with ExitStack() as stack:
        generator = stack.enter_context(offline_model(lock, directory, cancel, record="generator-runtime.json",
                                                    log="generator.log", mode="generate_and_repair", ctx_size=ctx_size))
        reviewer = stack.enter_context(offline_model(review, directory, cancel, record="reviewer-runtime.json",
                                                   log="reviewer.log", mode="review", ctx_size=ctx_size))
        port = None
        if args.acceptance_controls:
            # Hold a bound port without a listener. All control connections remain on loopback.
            socket_guard = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
            socket_guard.bind(("127.0.0.1", 0))
            port = socket_guard.getsockname()[1]
        profile_path = write_profiles(directory, generator, reviewer, port,
                                      ec03_format=args.ec03_format if args.ec03 else None,
                                      ec04=args.ec04, ec05=args.ec05, ec06=args.ec06, ec07=args.ec07)
        if cancel.is_set():
            return 130
        return serve(profile_path, directory / "state", directory / "experiments.sqlite3", args.port, workbench=True)


if __name__ == "__main__":
    raise SystemExit(main())

"""Command line for evaluating manifests and querying local experiment history."""
import argparse
import json
from pathlib import Path
import sys
import sqlite3
import signal
from threading import Event

from .configuration import load_config
from .experiment_manager import evaluate
from .eda_runner import PROJECT
from .experiment_store import ExperimentStore


def run_optimization(args, config, store):
    from .candidate_providers import ChatProvider, FileProvider, Location, OllamaProvider
    from .model_routes import load_model_routes
    from .optimization import (
        ARRIVAL, AREA, ConstrainedMinimum, IndependentProposals, Limits, RefineFromEvidence, optimize,
    )

    if args.objective_policy:
        from .objectives import ObjectivePlan
        if args.objective is not None or args.max_area_um2 is not None:
            raise ValueError("Use --objective-policy or legacy objective flags")
        policy = ObjectivePlan.parse(json.loads(args.objective_policy.read_text()))
    else:
        policy = ConstrainedMinimum(ARRIVAL if args.objective == "timing" else AREA, args.max_area_um2)
    remote = args.server_model or args.cloud_model
    if remote and not args.allow_remote_source:
        raise ValueError("Remote generation requires --allow-remote-source")
    if not remote and (args.provider_endpoint or args.provider_key_env):
        raise ValueError("Endpoint and credential settings require a SERVER or CLOUD model")
    routes = None
    if args.model_routes:
        provider, routes = load_model_routes(args.model_routes)
    elif args.ollama_model:
        provider = OllamaProvider(args.ollama_model, port=args.ollama_port)
    elif args.llama_model:
        provider = ChatProvider(args.llama_model, Location.LOCAL, port=args.llama_port)
    elif remote:
        location = Location.SERVER if args.server_model else Location.CLOUD
        provider = ChatProvider(remote, location, endpoint=args.provider_endpoint,
                                key_env=args.provider_key_env or ("RTL_MODEL_API_KEY" if args.cloud_model else None))
    else:
        provider = FileProvider.from_config(config, args.target_file)
    model_requested = bool(args.ollama_model or args.llama_model or remote or routes)
    iterative = args.strategy == "iterative" or (args.strategy is None and model_requested)
    strategy = RefineFromEvidence() if iterative else IndependentProposals()
    cancel = Event()
    def stop(_signal, _frame):
        cancel.set()
    previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        result = optimize(config, args.target_file, provider, policy,
                          Limits(args.max_candidates, args.runtime_seconds, args.candidate_seconds, args.max_eda_evaluations),
                          store, args.output_root, strategy=strategy, cancel=cancel,
                          allow_remote_source=args.allow_remote_source, model_routes=routes)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return {"IMPROVED": 0, "NO_IMPROVEMENT": 0, "NOT_EVALUABLE": 3, "NO_FEASIBLE_SOLUTION": 3,
            "TIMEOUT": 124, "CANCELLED": 130}.get(result["status"], 2)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Yerel RTL değerlendirme motoru")
    parser.add_argument("--db", type=Path, default=PROJECT / "artifacts/experiments/index.sqlite3")
    commands = parser.add_subparsers(dest="command", required=True)
    service = commands.add_parser("serve", help="Run the local EDA job API")
    service.add_argument("--profiles", required=True, type=Path)
    service.add_argument("--state-root", type=Path, default=PROJECT / "artifacts/api")
    service.add_argument("--port", type=int, default=8765)
    service.add_argument("--queue-capacity", type=int, default=32)
    service.add_argument("--workbench", action="store_true", help="Serve the local graphical workbench")
    service.add_argument("--physical-report", type=Path, help="Serve a bound post-route measurement report")
    service.add_argument("--instance-report", type=Path, help="Serve a frozen instance catalog and authenticated impact previews")
    service.add_argument("--timing-report", type=Path, help="Serve an existing versioned timing report over the authenticated API")
    service.add_argument("--doctor-report", type=Path, help="Serve a sanitized operator-registered Doctor receipt")
    run = commands.add_parser("evaluate", help="JSON manifestindeki RTL örneklerini değerlendir")
    run.add_argument("config", type=Path)
    run.add_argument("--output-root", type=Path, default=PROJECT / "artifacts/experiments/runs")
    inspection = commands.add_parser("inspect-design", help="Elaborate the reference and record structural evidence")
    inspection.add_argument("config", type=Path)
    inspection.add_argument("--target-file", help="Compiled logical file to locate in the hierarchy")
    inspection.add_argument("--output-root", type=Path, default=PROJECT / "artifacts/inspection/runs")
    optimization = commands.add_parser("optimize", help="Optimize a declared combinational module with real EDA")
    optimization.add_argument("config", type=Path)
    optimization.add_argument("--target-file", required=True)
    optimization.add_argument("--objective", choices=("area", "timing"))
    optimization.add_argument("--objective-policy", type=Path, help="Versioned user objective and constraint JSON")
    optimization.add_argument("--max-area-um2", type=float)
    optimization.add_argument("--max-candidates", type=int, default=8)
    optimization.add_argument("--max-eda-evaluations", type=int)
    optimization.add_argument("--runtime-seconds", type=float, default=600)
    optimization.add_argument("--candidate-seconds", type=float, default=120)
    providers = optimization.add_mutually_exclusive_group()
    providers.add_argument("--ollama-model")
    providers.add_argument("--llama-model", help="Model alias in a dedicated offline llama.cpp server")
    providers.add_argument("--server-model")
    providers.add_argument("--cloud-model")
    providers.add_argument("--model-routes", type=Path, help="Explicit role-to-provider JSON manifest")
    optimization.add_argument("--ollama-port", type=int, default=11434)
    optimization.add_argument("--llama-port", type=int, default=8080)
    optimization.add_argument("--provider-endpoint", help="Explicit HTTPS Chat Completions URL")
    optimization.add_argument("--provider-key-env", help="Environment variable name for the credential")
    optimization.add_argument("--allow-remote-source", action="store_true",
                              help="Authorize sending target RTL, candidate RTL and structured feedback to configured remote roles")
    optimization.add_argument("--strategy", choices=("independent", "iterative"))
    optimization.add_argument("--output-root", type=Path, default=PROJECT / "artifacts/optimization/runs")
    sequential = commands.add_parser("verify-sequential", help="Açık sözleşmeyle tek saatli sıralı eşdeğerlik kontrolü")
    sequential.add_argument("config", type=Path)
    sequential.add_argument("--output-root", type=Path, default=PROJECT / "artifacts/experiments/runs")
    clock_gate = commands.add_parser("verify-clock-gate", help="Açık dört fazlı clock-gate model eşdeğerliği; ölçüm/seçim yok")
    clock_gate.add_argument("config", type=Path)
    clock_gate.add_argument("--output-root", type=Path, default=PROJECT / "artifacts/experiments/runs")
    listing = commands.add_parser("list", help="Deney geçmişini listele")
    listing.add_argument("--limit", type=int, default=20)
    show = commands.add_parser("show", help="Tek deneyin saklanan sonucunu göster")
    show.add_argument("run_id")
    compare = commands.add_parser("compare", help="Aynı referans/tarif/araçlarla ölçülmüş iki deneyi karşılaştır")
    compare.add_argument("left_id")
    compare.add_argument("right_id")
    args = parser.parse_args(argv)
    try:
        if args.command == "serve":
            from .job_api import serve
            return serve(args.profiles, args.state_root, args.db, args.port, workbench=args.workbench,
                         timing_report=args.timing_report, instance_report=args.instance_report,
                         physical_report=args.physical_report, queue_capacity=args.queue_capacity,
                         doctor_report=args.doctor_report)
        if args.command == "inspect-design":
            from .design_inspection import inspect_design
            result = inspect_design(load_config(args.config, allow_empty_candidates=True), args.output_root,
                                    target_file=args.target_file)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return {"PASS": 0, "TIMEOUT": 124}.get(result["status"], 2)
        config = load_config(args.config) if args.command == "evaluate" else None
        if args.command == "verify-sequential":
            from .sequential_contract import load_sequential_config
            config = load_sequential_config(args.config)
        if args.command == "verify-clock-gate":
            from .clock_gate_contract import load_clock_gate_config
            config = load_clock_gate_config(args.config)
        store = ExperimentStore(args.db)
        if args.command == "optimize":
            return run_optimization(args, load_config(args.config, allow_empty_candidates=True), store)
        if args.command == "verify-clock-gate":
            from .clock_gate_runner import evaluate_clock_gate
            return 0 if evaluate_clock_gate(config, store, args.output_root)["status"] == "PASS" else 1
        if args.command == "verify-sequential":
            from .sequential_runner import evaluate_sequential
            result = evaluate_sequential(config, store, args.output_root)
            return 0 if result["status"] == "PASS" else 1
        if args.command == "evaluate":
            result = evaluate(config, store, args.output_root)
            return 0 if result["status"] == "PASS" else 1
        if args.command == "list":
            result = store.list(args.limit)
        elif args.command == "show":
            result = store.get(args.run_id)
        else:
            result = store.compare(args.left_id, args.right_id)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, sqlite3.Error) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

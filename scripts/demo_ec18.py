"""Run the bounded academic demo over the release's authenticated HTTP service."""
import argparse
from http.client import HTTPConnection
import json
from pathlib import Path
from types import SimpleNamespace
from time import monotonic, sleep
from zipfile import ZipFile, ZIP_DEFLATED

from rtl_engine.configuration import load_config, source_set
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import DiskReserve, save_json, sha256
from rtl_engine.local_model import local_port, validate_model_assets
from rtl_engine.project_export import export_project, verify_export
from scripts.check_pre_ec17_gpu import locks
from scripts.prepare_ec17_hybrid import hybrid_fixture
from scripts.release_cli import controller, start, stop, token_file
from scripts.run_ec13 import candidates, configs, inspect_and_catalog
from scripts.run_ec13_instances import instance_bundle

PLAN = PROJECT / "configs/academic_demo_ec18.json"


def read(path):
    return json.loads(path.read_text())


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def parametric_profiles(root, max_seconds):
    manifests = configs(root)
    for name in ("leaf", "multifile"):
        folder = root / name
        folder.mkdir()
        cfg = load_config(manifests[name], allow_empty_candidates=True)
        target = cfg.reference.files[-1]
        inspection, _ = inspect_and_catalog(cfg, folder, target)
        require(inspection["status"] == "PASS", "Parametric source elaboration failed")
        if name == "leaf":
            require(bool(candidates(cfg, folder, target, read(folder / "catalog.json"),
                                    (cfg.reference.root / target).read_text())), "Missing sealed operation")
    variant = root / "parametric"
    variant.mkdir()
    bundle, manifest, target, paths = instance_bundle(root, variant)
    save_json(root / "parametric.json", {**manifest, "candidates": []})
    save_json(root / "parametric-bundle.json", bundle)
    group = root / "hybrid"
    group.mkdir()
    hybrid_fixture(group, root)
    common = {"operations": ["optimize_instance"], "max_candidates": 1, "timeout_seconds": max_seconds,
              "candidate_seconds": 35, "target_file": target, "objective_policy": {
                  "schema_version": 1, "mode": "area", "scope": {"kind": "design", "target": manifest["top"]}}}
    profiles = {"parametric": {**common, "manifest": "parametric.json", "instance_bundle": "parametric-bundle.json"},
                "hybrid": {**common, "manifest": "hybrid/hybrid-manifest.json",
                           "instance_bundle": "hybrid/hybrid-bundle.json"}}
    definition = next(iter(bundle["operations"].values()))["definition"]
    scope = {"kind": "entire-design", "id": bundle["catalog"]["top"]}
    requests = {}
    for policy, selection in (("shared", {"kind": "module-definition", "id": definition}),
                              ("instance-specific", {"kind": "single-instance", "id": paths[0]})):
        requests[policy] = ("parametric", {"policy": policy, "scope": scope, "edits": [
            {"operation": "typed_mux", "policy": policy, "scope": selection}]})
    requests["hybrid"] = ("hybrid", read(group / "hybrid-request.json"))
    return profiles, requests


def model_profiles(root, use_gpu, max_seconds):
    def provider(size, *, gpu=False, typed=False):
        lock = locks(size)[int(gpu)]
        validate_model_assets(lock)
        file = f"qwen{size}-{'gpu' if gpu else 'cpu'}.json"
        save_json(root / file, lock)
        spec = {"adapter": "llama_cpp_managed", "lock": file, "device": "gpu" if gpu else "cpu",
                "context_tokens": 8192, "threads": 4, "quantization": "Q4_K_M", "max_ram_bytes": 3 * 2**30,
                "budget": {"calls": 1, "total_seconds": 55, "input_tokens": 18000, "output_tokens": 384,
                           "completion_tokens": 192, "call_seconds": 45}}
        if gpu:
            spec.update(gpu_layers=8, max_vram_bytes=3 * 2**30)
        if typed:
            spec["proposal_format"] = "region_operation_v1"
        return spec

    caps = {"calls": 2, "input_tokens": 28000, "output_tokens": 576, "completion_tokens": 192,
            "total_seconds": 100, "call_seconds": 45, "max_cost_microusd": 0,
            "max_ram_bytes": 3 * 2**30, "max_vram_bytes": 3 * 2**30}
    routes = {"schema_version": 2, "providers": {"analysis": provider("05", gpu=use_gpu),
              "generator": provider("15", gpu=use_gpu, typed=True)}, "budget": caps,
              "roles": {"analysis": ["analysis"], "generate": ["generator"]},
              "orchestration": {"mode": "sequential_multi_model"}}
    save_json(root / "sequential-routes.json", routes)
    area = {"target_file": "reference.sv", "manifest": str(PROJECT / "configs/alu4_ppa_validation.json"),
            "operations": ["optimize"], "max_candidates": 1, "max_eda_evaluations": 1,
            "timeout_seconds": max_seconds, "candidate_seconds": 35}
    profiles = {"models_sequential": {**area, "model_routes": "sequential-routes.json"}}
    fallback = {"schema_version": 2, "providers": {"cpu": provider("05", typed=True), "det": {"adapter": "deterministic_regions"}},
                "budget": caps, "roles": {"generate": ["cpu", "det"]}, "orchestration": {"mode": "hybrid"},
                "fallback_on": ["GPU_UNAVAILABLE", "GPU_OFFLOAD_UNVERIFIED", "RESOURCE_BUDGET_EXCEEDED", "ABSTAIN", "INVALID_RESPONSE"]}
    if use_gpu:
        fallback["providers"]["gpu"] = provider("05", gpu=True, typed=True)
        fallback["roles"]["generate"].insert(0, "gpu")
    save_json(root / "fallback-routes.json", fallback)
    profiles["models_fallback"] = {**area, "model_routes": "fallback-routes.json"}
    return profiles


def safe_extract(archive, target):
    target.mkdir()
    with ZipFile(archive) as packed:
        for info in packed.infolist():
            path = target / info.filename
            require(path.resolve().is_relative_to(target) and not info.is_dir() and info.file_size <= 32 * 2**20,
                    "Invalid export archive member")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as raw:
                raw.write(packed.read(info))


def export_alu(run, winner, folder):
    cfg = load_config(PROJECT / "configs/alu4_ppa_validation.json")
    source = winner["source_manifest"]
    selected = source_set({"root": str(Path(run["run_directory"]) / winner["snapshot"]),
                           "files": source["files"]}, folder)
    packed = folder / "alu-selected.zip"
    receipt = export_project(cfg, selected, folder / "alu-export")
    require(receipt["snapshot_sha256"] == winner["source_sha256"] and receipt["files"] == source["file_sha256"],
            "Selected ALU snapshot changed before export")
    with ZipFile(packed, "x", ZIP_DEFLATED) as archive:
        for path in sorted((folder / "alu-export").rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(folder / "alu-export"))
    return packed


def run(args):
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    DiskReserve(output).check(150_000_000)
    plan = read(PLAN)
    limits = plan["scenario_limits_seconds"]
    profiles = read(PROJECT / "configs/demo_job_profiles.json")["profiles"]
    for row in profiles.values():
        row["manifest"] = str(PROJECT / "configs" / row["manifest"])
    negative = read(PROJECT / "configs/alu4_ppa_validation.json")
    negative["reference"] = str(PROJECT / "benchmarks/alu4/reference.sv")
    negative["candidates"] = [{**negative["candidates"][1], "path": str(PROJECT / "benchmarks/alu4/incorrect_shift.sv")}]
    for key in ("sdc", "technology"):
        negative["measurement"][key] = str(PROJECT / "configs" / negative["measurement"][key])
    save_json(output / "negative.json", negative)
    profiles["negative"] = {**profiles["alu4"], "manifest": "negative.json", "max_candidates": 1,
                            "timeout_seconds": limits["F"]}
    prep = monotonic()
    instances, requests = parametric_profiles(output, limits["C"]) if args.instances else ({}, {})
    profiles.update(instances)
    evidence = {"schema_version": 1, "plan_sha256": sha256(PLAN), "status": "RUNNING", "scenarios": {},
                "instance_preparation_seconds": round(monotonic() - prep, 3),
                "requested_models": args.models}
    model_unavailable = None
    if args.models != "off":
        try:
            profiles.update(model_profiles(output, args.models == "gpu", limits["E"]))
        except (OSError, ValueError):
            model_unavailable = "Pinned local assets missing or invalid"
    save_json(output / "profiles.json", {"schema_version": 1, "profiles": profiles})
    historical = args.dual_receipts.resolve() if args.dual_receipts else None
    if historical:
        for name, key in (("dual-preview.json", "catalog_sha256"), ("dual-request.json", "request_sha256")):
            require(sha256(historical / name) == plan["dual_core"][key], "Historical dual-core digest mismatch")
    options = SimpleNamespace(state=output / "state", db=output / "experiments.sqlite3", profiles=output / "profiles.json",
                              port=local_port(), capacity=4, reserve=None, workbench=True, physical_report=None,
                              timing_report=None, instance_report=historical / "dual-preview.json" if historical else None)

    def record(name, row):
        evidence["scenarios"][name] = row
        save_json(output / "demo-evidence.json", evidence)

    def request(path, body=None, expected=200):
        connection = HTTPConnection("127.0.0.1", options.port, timeout=5)
        method = "POST" if body is not None else "GET"
        data = json.dumps(body) if body is not None else None
        try:
            connection.request(method, path, data, {"Authorization": "Bearer " + token_file(options.state),
                                                    "Content-Type": "application/json"})
            response = connection.getresponse()
            payload = response.read(16 * 2**20 + 1)
            require(response.status == expected, f"HTTP error {response.status} for {path}")
            require(len(payload) <= 16 * 2**20, "HTTP result exceeds demo read budget")
            return json.loads(payload) if "application/json" in response.headers.get("Content-Type", "") else payload
        finally:
            connection.close()

    def execute(name, body, seconds, *, save=True):
        began = monotonic()
        key = request("/v1/jobs", body, 202)["id"]
        uri = "/v1/jobs/" + key
        while monotonic() - began < seconds + 10:
            queue = request(uri)
            if queue["finished_utc"]:
                native = request(uri + "/result")
                if save:
                    record(name, {"origin": "LIVE_HTTP", "queue": queue["status"], "status": native["status"],
                                  "job_id": key, "seconds": round(monotonic() - began, 3), "result": native["result_path"]})
                return key, native
            sleep(.1)
        request(uri + "/cancel", {}, 202)
        raise ValueError(f"Demo case {name} exceeded its envelope")

    def gates(trial):
        measurement = trial["technology_measurement"]
        require(trial["equivalence"]["status"] == measurement["postmap_verification"]["status"] ==
                measurement["artifact_binding"]["status"] == "PASS", "Candidate proof gate not passed")
        return measurement["metrics"]

    try:
        with controller(options.state):
            start(options)
        require(request("/v1/health")["status"] == "PASS", "API readiness failed")
        for letter, profile in (("A", "alu4"), ("B", "cv32e40p_decoder_rv32imfc")):
            _, native = execute(letter, {"profile": profile, "operation": "optimize"}, limits[letter])
            require(native["status"] == "IMPROVED", f"Case {letter} did not improve")
            winner = next(trial for trial in native["trials"] if trial["name"] == native["best"]["name"])
            metrics = gates(winner)
            if letter == "A":
                pack = export_alu(native, winner, output)
            else:
                require(metrics["standard_cell_area_um2"] <= 255, "Decoder exceeds hard area cap")
        if requests:
            for name, (profile, plan_request) in requests.items():
                scenario = "C_" + name
                begin = monotonic()
                preview = request("/v1/instance-impact", {"profile": profile, "request": plan_request})
                require(len(preview["direct"]) == {"shared": 2, "instance-specific": 1, "hybrid": 3}[name],
                        "Instance preview scope differs")
                require(len(preview["protected"]) == (0 if name == "shared" else 1), "Protected instance scope differs")
                key, native = execute(scenario, {"profile": profile, "operation": "optimize_instance",
                                     "instance_request": plan_request, "preview_sha256": preview["preview_sha256"]}, limits["C"])
                gates(native["trials"][1])
                require(native["status"] == "NO_IMPROVEMENT", "Instance fixture should retain its area reference")
                if name == "instance-specific":
                    blob = request(f"/v1/jobs/{key}/artifacts/verified-candidate-export")
                    instance_export = output / "instance-specific.zip"
                    instance_export.write_bytes(blob)
                    require(sha256(instance_export) == native["candidate_export"]["sha256"], "Instance ZIP mismatch")
                record(scenario, {**evidence["scenarios"][scenario], "seconds_including_preview": round(monotonic()-begin, 3),
                                  "proof": "PASS", "direct": len(preview["direct"]), "protected": len(preview["protected"])})
        else:
            record("C", {"status": "NOT_RUN"})
        if historical:
            begin = monotonic()
            preview = request("/v1/instance-impact", read(historical / "dual-request.json"))
            catalog = request("/v1/instance-catalog")
            require(preview["scope"]["kind"] == "selected-core" and catalog["source_evidence"]["source_rtl"] == "PASS",
                    "Historical dual catalogue scope differs")
            record("D", {"origin": "HISTORICAL_CATALOG_LIVE_HTTP_PREVIEW", "status": "PASS", "new_proof": "NOT_RUN",
                         "seconds": round(monotonic()-begin, 3), "source": catalog["source_evidence"], "scope": preview["scope"]})
        else:
            record("D", {"status": "NOT_RUN", "reason": "Optional historical receipt unavailable"})
        if model_unavailable or args.models == "off":
            record("E", {"status": "NOT_RUN", "acceptance": "PARTIAL" if model_unavailable else "NOT_RUN",
                         "reason": model_unavailable or "Deterministic release run"})
        else:
            for mode in ("sequential", "fallback"):
                _, native = execute("E_" + mode, {"profile": "models_" + mode, "operation": "optimize"}, limits["E"])
                calls = [call for event in native["orchestration"]["events"] for call in event.get("provider_calls", [])]
                ran = [c for c in calls if c["transport_calls"]]
                distinct = len({call["model_version"] for call in ran})
                required = (distinct == 2 if mode == "sequential" else
                            any(call["provider_id"] == "cpu" for call in ran)
                            and any(call["provider_id"] == "det" for call in calls))
                result = evidence["scenarios"]["E_" + mode]
                record("E_" + mode, {**result, "calls": calls, "distinct_models_called": distinct,
                                     "acceptance": "PASS" if required else "PARTIAL"})
        _, native = execute("F", {"profile": "negative", "operation": "optimize"}, limits["F"])
        bad = native["trials"][1]
        require(native["best"]["name"] == "reference" and native["status"] == "NO_IMPROVEMENT" and
                bad["equivalence"]["status"] == "FAIL" and bad["counterexample_replay"]["status"] == "PASS" and
                not bad.get("technology_measurement"), "Incorrect RTL passed or native replay missing")
        began = monotonic()
        export_list = [pack, instance_export] if requests else [pack]
        reimports = {}
        for bundle in export_list:
            unpacked = output / (bundle.stem + "-independent")
            safe_extract(bundle, unpacked)
            receipt = verify_export(unpacked, output / (bundle.stem + "-reimport"))
            require(receipt["status"] == "PASS", "Independent reimport failed")
            reimports[bundle.name] = {"sha256": sha256(bundle), "snapshot_sha256": receipt["snapshot_sha256"]}
        record("G", {"status": "PASS", "seconds": round(monotonic() - began, 3), "independent_reimports": reimports})
        evidence["status"] = ("PARTIAL" if any(case.get("acceptance") == "PARTIAL"
                               for case in evidence["scenarios"].values()) else "PASS")
    except (OSError, ValueError) as error:
        evidence.update(status="ERROR", reason=str(error))
        raise
    finally:
        with controller(options.state):
            stopped = stop(options)
        evidence["shutdown"] = stopped["status"]
        save_json(output / "demo-evidence.json", evidence)
    return evidence["status"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--instances", action="store_true")
    parser.add_argument("--dual-receipts", type=Path)
    parser.add_argument("--models", choices=("off", "cpu", "gpu"), default="off")
    return 0 if run(parser.parse_args()) == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

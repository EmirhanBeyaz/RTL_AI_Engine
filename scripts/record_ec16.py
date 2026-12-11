"""Build auditable EC-16 receipts from native experiment and regression evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256


def read(path):
    return json.loads(Path(path).read_text())


def record_experiments(root):
    live = read(root / "live-evidence.json")
    api = read(root / "api-acceptance.json")
    comparison = read(root / "cpu-gpu-comparison.json")
    controlled = next((root / "controlled").glob("test_critiques*/runs/*/results.json"))
    control = read(controlled)
    positive = next((root / "positive-control").glob("*/results.json"))
    deterministic = read(positive)
    assert deterministic["trials"][1]["equivalence"]["status"] == "PASS"
    assert deterministic["objective_result"]["observations"][1]["gates"]["rtl_to_mapped"] == "PASS"
    assert deterministic["objective_result"]["observations"][1]["gates"]["binding"] == "PASS"
    assert control["attempts"][0]["critique_consensus"]["status"] == "CONFLICT"
    assert api["status"] == "PASS" and api["cancellation"]["status"] == "CANCELLED"
    arms = live["arms"]
    events, files = {}, [root / "api-acceptance.json", root / "cpu-gpu-comparison.json", controlled, positive]
    for arm, row in arms.items():
        if path := row.get("result_path"):
            assert sha256(Path(path)) == row["result_sha256"]
            files.append(Path(path))
        jobs = (row.get("orchestration") or {}).get("events", [])
        assert [event["sequence"] for event in jobs] == list(range(1, len(jobs) + 1))
        events[arm] = [dict(call, sequence=event["sequence"], candidate_id=event.get("candidate_id"))
                       for event in jobs for call in event.get("provider_calls", [])]
    assert arms["C"]["status"] == "BLOCKED" or events["C"]
    assert events["D"][0]["status"] in {"GPU_UNAVAILABLE", "PASS", "ABSTAIN", "GPU_OFFLOAD_UNVERIFIED"}
    e_models = {call["model_version"] for call in events["E"] if call["transport_calls"]}
    assert len(e_models) == 2 and None not in e_models
    for event in events["E"]:
        receipt = event["resources"]
        assert receipt["loaded"] and receipt["unloaded"]
    failure = read(arms["F"]["result_path"])
    f_trial = failure["trials"][1]
    failed_evidence = f_trial["repair_evidence"]
    assert f_trial["equivalence"]["status"] == "FAIL" and f_trial["counterexample_replay"]["status"] == "PASS"
    assert failure["attempts"][1]["model_call"]["counterexample_evidence"] == failed_evidence
    for item in failed_evidence.values():
        path = Path(failure["run_directory"]) / item["path"]
        assert sha256(path) == item["sha256"]
        files.append(path)
    save_json(root / "orchestration-evidence.json", {"status": "PASS", "live": events,
              "scripted_candidate_source": "ALU shift_bug trusted fixture; reviewer and repairer are live",
              "control_result": str(controlled), "control_positive_cli": str(positive), "native_cex_evidence": failed_evidence,
              "live_repair_final_status": failure["attempts"][1]["status"]})
    save_json(root / "mock-evidence.json", {"status": "PASS", "scope": "test doubles for model outputs and native child failure fixtures",
              "actual_eda": str(controlled), "conflict": control["attempts"][0]["critique_consensus"],
              "advisory_ranking": control["orchestration"]["recommended_priority"],
              "native_selected": control["objective_result"]["selected"], "real_gpu": "NOT_RUN_IN_CONTROL"})
    save_json(root / "resource-usage.json", {"status": "PARTIAL", "cpu_probe": comparison["cpu"]["resources"],
              "call_receipts": events, "cuda_resource_measurement": comparison["gpu"]["status"],
              "ram_scope": "process high-water RSS; sum of sequential model RSS is not concurrent usage",
              "vram_scope": "per-PID NVML sampling when accessible", "paid_api_calls": 0})
    save_json(root / "security-audit.json", {"status": "PASS", "api_negative": api["negative"],
              "artifact_isolation": api["artifact_isolation"], "external_api_live": "NOT_RUN",
              "scope": "operator-configured profiles, same-job proof artifact authorization, credentials never returned",
              "native_verdict_authority": "EQY, original-RTL replay, mapped proof, binding, EC-14",
              "controlled_test_suites": ["tests/test_orchestration.py", "tests/test_provider_management.py", "tests/test_job_api.py"]})
    save_json(root / "gpu-diagnostic.json", {"status": "BLOCKED", "host_native": str(root / "gpu-host.log"),
              "sandbox_native": str(root / "gpu-sandbox.log"), "runtime_archive": str(root / "runtime-build.log"),
              "gpu": "RTX 3050 Ti Mobile", "pci": "0000:01:00.0 [10de:25a0]", "kernel": "7.0.0-44-generic",
              "driver_bound": False, "nvidia_smi_exit": 9, "module_present": True, "secure_boot": True,
              "module_signing_cert": "/var/lib/shim-signed/mok/MOK.der",
              "cert_serial": "37DF51A025A55DB082B5A3DD04832833C85CE56C",
              "cert_sha256": "087b3447f97ce3a85f1814c511c54292959889cf9f1bc7fa25dfe0bdaf18e44f",
              "firmware_enrollment": "MISSING", "active_module_load": "NOT_RUN", "cuda_toolkit": "NOT_FOUND",
              "llama_backend": "CPU_BUILD", "gpu_tokens": None, "gpu_observed_vram": None})
    save_json(root / "native-inference-evidence.json", {"cpu_status": comparison["cpu"]["status"],
              "gpu_status": comparison["gpu"]["status"], "matched_probe_result": str(root / "cpu-gpu-comparison.json"),
              "model_sha256": comparison["model_sha256"], "native_gpu_log": None, "live_cpu_job_receipts": str(root / "live-evidence.json")})
    return files


def verify_regression(root, validation):
    # Reuse the same historical auditor as EC-10 through EC-15 with the new baseline and count.
    original = PROJECT / "artifacts/ec10/verify_regression.py"
    out = root / "regression-audit.json"
    source = original.read_text()
    with tempfile.TemporaryDirectory(dir=root) as scratch:
        native = Path(scratch) / "native-regression.json"
        edits = {"tests==804": "tests==890",
                 "20261209T144544Z_6/summary.json": "20261210T080751Z_10/summary.json",
                 "'EC-10 critical path pilot regression audit; no whole-core equivalence acceptance'":
                     "'EC-16 final source regression; core obligations remain open'",
                 "v/'ec10_regression_audit.json'": f"Path({str(native)!r})"}
        for before, after in edits.items():
            assert before in source
            source = source.replace(before, after)
        old_argv = sys.argv[:]
        sys.argv = [str(original), str(validation)]
        try:
            exec(compile(source, str(original), "exec"), {"__name__": "__main__"})
        except SystemExit as exc:
            assert exc.code == 2
        finally:
            sys.argv = old_argv
        data = read(native)
    assert data["regression_status"] == "PASS" and len(data["historical_integrity"]["changed"]) == 6
    assert "# pass 15" in (root / "javascript.log").read_text()
    browser = read(root / "browser-verified/browser-summary.json")
    assert browser["status"] == "PASS"
    data.update(validation_directory=str(validation), chromium_routes=22, javascript_tests=15)
    save_json(out, data)


def verify_storage(root):
    receipt_path = root / "storage-maintenance.json"
    receipt = read(receipt_path)
    retained = []
    historical = set(read(PROJECT / "artifacts/ec01/development/20261108/historical_inputs_sha256.json"))
    historical.update(read(PROJECT / "artifacts/native_origin/development/20261108/historical_inputs_sha256.json"))
    for item in receipt["operations"]:
        archive = PROJECT / item["archive"]
        manifest = archive.with_name(archive.name.removesuffix(".tar.zst") + ".json")
        assert sha256(archive) == item["archive_sha256"] and sha256(manifest) == item["manifest_sha256"]
        expected = read(manifest)
        assert not (historical & {str(PROJECT / name) for name in expected})
        assert len(expected) == item["file_count"]
        with subprocess.Popen(["zstd", "-dc", archive], stdout=subprocess.PIPE) as stream:
            with tarfile.open(fileobj=stream.stdout, mode="r|") as tar:
                for member in tar:
                    original = expected.pop(member.name)
                    with tar.extractfile(member) as files:
                        assert original["sha256"] == hashlib.file_digest(files, "sha256").hexdigest()
                    assert not (PROJECT / member.name).exists()
            stream.stdout.read()
            assert stream.wait() == 0 and not expected
        item["closing_readback"] = "PASS"
        retained += [archive, manifest]
    receipt["closing_free_bytes"] = shutil.disk_usage(PROJECT).free
    receipt["archive_files"] = sum(row["file_count"] for row in receipt["operations"])
    receipt["archived_payload_bytes"] = sum(row["uncompressed_bytes"] for row in receipt["operations"])
    receipt["closing_project_allocated_bytes"] = int(subprocess.check_output(["du", "-sB1", PROJECT]).split()[0])
    save_json(receipt_path, receipt)
    return retained


def record_closure(root, validation):
    verify_regression(root, validation)
    paths = record_experiments(root) + verify_storage(root)
    integrity = {}
    for db in (root / "live/index.sqlite3", root / "positive.sqlite3", PROJECT / "artifacts/experiments/index.sqlite3"):
        connection = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
        try:
            assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            integrity[str(db)] = "PASS"
        finally:
            connection.close()
    rows = {
        "nvidia_gpu_access": "BLOCKED", "cuda_backend": "BLOCKED", "real_gpu_inference": "BLOCKED",
        "full_partial_offloading": "PARTIAL", "vram_measurement_and_budget": "PARTIAL",
        "model_loading_and_unloading": "PARTIAL", "explicit_cpu_gpu_fallback": "PASS",
        "matched_cpu_gpu_comparison": "PARTIAL", "role_based_management": "PASS",
        "single_model": "PASS", "sequential_multi_model": "PASS", "hybrid": "PASS",
        "critique_repair_loop": "PARTIAL", "model_consensus_and_native_authority": "PASS",
        "formal_verification": "PASS", "objective_integration": "PASS",
        "resources_and_cost_limits": "PARTIAL", "api_and_security": "PASS",
        "regression": "PASS", "storage_and_artifact_integrity": "PASS",
    }
    save_json(root / "acceptance.json", {"status": "PARTIAL", "acceptance": rows,
              "evidence": {"gpu": "gpu-diagnostic.json", "live": "live-evidence.json",
                           "controlled": "mock-evidence.json", "security": "security-audit.json",
                           "regression": "regression-audit.json", "storage": "storage-maintenance.json"},
              "historical_metadata": {"status": "ERROR", "known_files": 6},
              "open": {"full_core_rtl_to_mapped": "PARTIAL", "82_bit_feedback": "PARTIAL", "CG-C": "PARTIAL",
                       "rtl_expression_trace": "PARTIAL", "physical_signoff": "PARTIAL",
                       "http_instance_job": "NOT_RUN", "EC-17": "NOT_RUN"},
              "research_algorithm_selected": False})
    paths += list(root.glob("*.json")) + list(root.glob("*.log")) + list((root / "live").glob("*.json"))
    paths += list((root / "browser-verified").glob("*.png"))
    paths += [root / "browser-verified/browser-summary.json", validation / "summary.json", validation / "pytest.xml"]
    paths = sorted(set(paths) - {root / "artifact-integrity-audit.json", root / "closure.log"})
    save_json(root / "artifact-integrity-audit.json", {"new_evidence": "PASS", "status": "PASS_WITH_KNOWN_HISTORICAL_ERROR",
              "database_quick_check": integrity, "historical_metadata_errors": 6, "sha256": {str(p): sha256(p) for p in paths}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--validation", type=Path)
    args = parser.parse_args()
    if args.validation:
        record_closure(args.root.resolve(), args.validation.resolve())
    else:
        record_experiments(args.root.resolve())

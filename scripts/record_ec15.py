"""Independent checks for EC-15 provider, regression and storage evidence."""
import argparse
import hashlib
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from threading import Event
import time
import xml.etree.ElementTree as ET

from rtl_engine.candidate_providers import Location, ProviderIdentity, bound_payload
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import ExecutionBudget, save_json, sha256
from rtl_engine.provider_policy import ProviderChain, ProviderLimits, UsageLedger
from scripts.audit_ec13 import verify_bound_inputs
from scripts.run_ec09_core import read


def advisory_controls(root):
    class ProtocolFixture:
        identity = ProviderIdentity("protocol_fixture", Location.LOCAL, "fixed-schema-output")

        def advisory(self, instructions, prompt, schema, budget):
            budget.check()
            bound_payload({"messages": [{"content": prompt}], "max_tokens": 32})
            return {"decision": "PROVIDE", "summary": "Advisory observation based on submitted facts."}, 35, 10

    cases = {"analysis": {"module": "alu4", "facts": {"ports": 4}}, "explanation": {"module": "alu4", "facts": {"stage": "source"}},
             "cex_analysis": {"module": "alu4", "counterexample": {"inputs": {"data": 0}, "expected": {"result": 1},
                                                                    "observed": {"result": 0}, "mismatched_outputs": ["result"]}}}
    evidence = {}
    for task, data in cases.items():
        usage = UsageLedger(ProviderLimits())
        route = ProviderChain([("mock", ProtocolFixture(), None)], usage, set(), task=task)
        budget = ExecutionBudget(time.monotonic() + 2, Event())
        output = route.advisory(task, data, budget)
        assert output["scope"] == "UNTRUSTED_ADVICE" and route.last_calls[0]["transport_calls"] == 1
        evidence[task] = {"status": "PASS", "mode": "control_fixture", "output": output, "events": route.last_calls}
    save_json(root / "advisory-controls.json", evidence)


def final_regression(root, validation):
    historic = PROJECT / "artifacts/ec10/verify_regression.py"
    source = historic.read_text()
    out = root / "regression-audit.json"
    patches = {"tests==804": "tests==876", "20261209T144544Z_6/summary.json": "20261210T072832Z_10/summary.json",
        "'EC-10 critical path pilot regression audit; no whole-core equivalence acceptance'":
             "'EC-15 final source regression; historical core obligations remain open'",
        "v/'ec10_regression_audit.json'": f"Path({str(out)!r})"}
    for old, new in patches.items():
        assert old in source
        source = source.replace(old, new)
    sys.argv = [str(historic), str(validation)]
    try:
        exec(compile(source, str(historic), "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        assert exc.code == 2
    result = read(out)
    assert result["regression_status"] == "PASS" and result["tests"] == 876
    assert len(result["historical_integrity"]["changed"]) == 6
    assert "# pass 15" in (root / "javascript.log").read_text()
    assert read(root / "browser-verified/browser-summary.json")["status"] == "PASS"
    result.update(javascript_pass_count=15, chromium_routes=22, validation_directory=str(validation),
                  chromium_result=str(root / "browser-verified/browser-summary.json"), first_attempt="CANCELLED before final safety changes")
    save_json(out, result)


def independent_storage(root):
    path = root / "storage-maintenance.json"
    raw = read(path)
    for operation in raw["operations"]:
        p = PROJECT / operation["archive"]
        assert sha256(p) == operation["archive_sha256"]
        details = read(PROJECT / operation["receipt"])
        stream = subprocess.Popen(["zstd", "-q", "-dc", p], stdout=subprocess.PIPE)
        with tarfile.open(fileobj=stream.stdout, mode="r|") as archive:
            actual = {m.name: hashlib.file_digest(archive.extractfile(m), "sha256").hexdigest() for m in archive if m.isfile()}
        stream.stdout.close()
        assert stream.wait() == 0
        assert actual == {name: row["sha256"] for name, row in details["ledger"].items()}
        assert all(not (PROJECT / name).exists() for name in actual)
        operation["final_readback"] = "PASS"
    raw["closing_free_bytes"] = shutil.disk_usage(PROJECT).free
    raw["closing_project_allocated_bytes"] = int(subprocess.check_output(["du", "-sB1", PROJECT]).split()[0])
    raw["closing_artifact_allocated_bytes"] = int(subprocess.check_output(["du", "-sB1", PROJECT / "artifacts"]).split()[0])
    save_json(path, raw)
    return raw


def finish(root, validation):
    verify_bound_inputs(PROJECT, read(root / "regression-source-sha256.json"))
    final_regression(root, validation)
    advisory_controls(root)
    final = root / "verified"
    live = read(final / "live-evidence.json")
    api = read(final / "api-acceptance.json")
    assert live["status"] == api["status"] == "PASS"
    for key in ("live", "deterministic", "default_file_provider"):
        case = live[key]
        path = Path(case["result_path"])
        assert path.is_relative_to(final) and sha256(path) == case["result_sha256"]
        result = read(path)
        assert result["sources_unchanged"] and result["measurement_inputs_unchanged"]
        for trial in result["trials"]:
            proof = trial.get("technology_measurement", {}).get("postmap_verification", {})
            if proof.get("status") == "PASS":
                verify_bound_inputs(path.parent, proof["artifact_sha256"])
    reference_probe = live["calls"]
    assert reference_probe[0]["status"] == "GPU_UNAVAILABLE" or live["system"]["gpus"]
    cpu = next(call for call in reference_probe if call["provider_id"] == "cpu")
    assert cpu["status"] in {"PASS", "ABSTAIN"} and cpu["resources"]["loaded"] and cpu["resources"]["unloaded"]
    assert cpu["transport_calls"] == 1 and cpu["resources"]["observed_peak_vram_bytes"] is None
    assert live["server_live"] == live["cloud_live"] == "NOT_RUN"
    assert sha256(PROJECT / live["asset"]["file"]) == live["asset"]["sha256"]
    pf = validation / "pytest.xml"
    testcases = [node for node in ET.parse(pf).iter("testcase") if node.get("classname", "").endswith("test_provider_management")]
    assert len(testcases) == 22 and all(node.find(x) is None for node in testcases for x in ("failure", "error", "skipped"))
    scopes = {"status": "PASS", "scope": "configuration, isolated protocol stubs, controller integration and native EDA negative; no remote inference",
              "tests": [node.get("name") for node in testcases], "role_fixtures": "advisory-controls.json",
              "live_evidence": "verified/live-evidence.json", "upstream_transports": {"server": "MOCK", "cloud": "MOCK"}}
    save_json(root / "mock-evidence.json", scopes)
    save_json(root / "security.json", {"status": "PASS", "api": api["negative"],
              "network": {"private_literal": "BLOCKED", "mixed_dns": "BLOCKED", "pinned_socket": "PASS", "redirect": "BLOCKED"},
              "application": {"unauthorized_remote_source": "BLOCKED", "secret_echo": "BLOCKED", "unknown_ranking_id": "BLOCKED",
                              "tool_result_claim": "BLOCKED", "foreign_rtl_target": "BLOCKED", "formal_fail_winner": "BLOCKED"},
              "native_remote_tls_and_inference": "NOT_RUN", "test_evidence": "mock-evidence.json"})
    save_json(root / "provider-capability.json", {"status": "PASS", "catalog": api["catalog"], "health": api["health"],
              "verified_deployment": "loopback managed CPU only", "available_modes": ["DETERMINISTIC", "LOCAL_CPU", "LOCAL_GPU", "SERVER", "CLOUD"],
              "runtime_limitations": {"gpu": "driver not communicating; installed runtime is CPU build", "remote": "no inference credentials used"}})
    maintenance = independent_storage(root)
    samples = [int(line.split()[1]) for line in (root / "regression-disk-final.tsv").read_text().splitlines()]
    save_json(root / "resource-usage.json", {"hardware": live["system"], "existing_models": maintenance["initial"]["models"],
              "measured": cpu["resources"], "native_token_counts": {"input": cpu["input_tokens"], "output": cpu["output_tokens"]},
              "cpu_duration_seconds": cpu["duration_seconds"], "cost_usd": 0, "paid_network_calls": 0,
              "temporary_model_files_retained": 0, "regression_min_sampled_disk_bytes": min(samples),
              "regression_time_log": str(root / "final-checks.time"), "managed_limit": 1})
    save_json(root / "acceptance.json", {"schema_version": 1, "status": "PARTIAL",
        "providers": {"deterministic": {"status": "PASS", "native_default_eda": "PASS", "typed_control": live["deterministic"]["native_status"]},
                      "local_cpu": {"status": "PASS", "inference": cpu["status"], "managed_load_unload": "PASS", "api": "PASS"},
                      "local_gpu": {"status": "BLOCKED", "inference": "NOT_RUN", "fallback_to_cpu": "PASS"},
                      "remote_server": {"status": "PARTIAL", "configuration_and_mock": "PASS", "inference": "NOT_RUN"},
                      "cloud_api": {"status": "PARTIAL", "configuration_and_mock": "PASS", "inference": "NOT_RUN"}},
        "gates": {"resource": "PASS", "protocol": "PASS", "security": "PASS", "native_formal_controls": "PASS", "api": "PASS",
                  "regression": "PASS", "browser": "PASS", "disk": "PASS"},
        "inherited": {"historical_metadata_errors": 6, "full_core_rtl_to_mapped": "PARTIAL", "CG-C": "PARTIAL",
                      "feedback_82bit": "OPEN", "critical_path_source": "OPEN", "physical_signoff": "OPEN", "HTTP_instance_job": "EC-17_PENDING"},
        "EC-16": "NOT_RUN"})
    for database in (PROJECT / "artifacts/experiments/index.sqlite3", final / "live/index.sqlite3", final / "live/state/jobs.sqlite3"):
        if not database.exists():
            if database.name == "jobs.sqlite3":
                continue
            raise FileNotFoundError(database)
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as conn:
            assert conn.execute("PRAGMA quick_check").fetchone() == ("ok",)
    seals = ("acceptance.json", "security.json", "mock-evidence.json", "advisory-controls.json", "provider-capability.json", "resource-usage.json",
             "regression-audit.json", "storage-maintenance.json", "verified/live-evidence.json", "verified/api-acceptance.json", "final-checks.time",
             "targeted-final.log", "javascript.log", "browser-verified/browser-summary.json", "regression-source-sha256.json")
    digests = {name: sha256(root / name) for name in seals}
    for case in ("live", "deterministic", "default_file_provider"):
        file = Path(live[case]["result_path"])
        digests[str(file.relative_to(root))] = sha256(file)
    digests.update({str(path.relative_to(root)): sha256(path) for path in (root / "browser-verified").glob("*.png")})
    verify_bound_inputs(root, digests)
    save_json(root / "artifact-integrity-audit.json", {"status": "PASS", "historical_metadata_errors": 6,
              "record_sha256": digests, "closing_free_bytes": shutil.disk_usage(PROJECT).free})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--validation", type=Path)
    args = parser.parse_args()
    if args.validation:
        finish(args.root.resolve(), args.validation.resolve())
    else:
        advisory_controls(args.root.resolve())

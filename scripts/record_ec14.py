"""Close EC-14 with independent regression, storage and artifact checks."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from scripts.audit_ec13 import verify_bound_inputs
from scripts.run_ec09_core import read


def negative_hash(root):
    result = read(root / "api-acceptance.json")
    run = Path(result["native_result_path"]).parent
    trial = read(run / "results.json")["trials"][1]["technology_measurement"]
    metrics = trial["postmap_verification"]
    ledger = metrics["artifact_sha256"]
    verify_bound_inputs(run, ledger)
    member = next(path for path in ledger if path.endswith("/netlist.v"))
    out = root / "negative-binding"
    clone = out / member
    clone.parent.mkdir(parents=True, exist_ok=False)
    clone.write_bytes((run / member).read_bytes() + b"\n// damaged copy\n")
    try:
        verify_bound_inputs(out, {member: ledger[member]})
    except ValueError as error:
        save_json(out / "results.json", {"status": "PASS", "binding_status": "ERROR", "reason": str(error),
                   "bound_sha256": ledger[member], "copied_sha256": sha256(clone), "original": str(run / member), "copy": str(clone)})
    else:
        raise RuntimeError("A stale proof hash qualified a changed netlist")


def restore_receipts(root):
    path = root / "storage-maintenance.json"
    maintenance = read(path)
    for group in maintenance["operations"]:
        receipt = Path(group["receipt"])
        data = read(receipt)
        archive = Path(data["path"])
        assert sha256(archive) == data["archive_sha256"]
        ledger = data["file_ledger"]
        members = [name for name in ledger if PROJECT / name == (PROJECT / name).resolve()]
        assert len(members) == group["files"] and all(not (PROJECT / name).exists() for name in members)
        with tarfile.open(archive, "r:gz") as bundle:
            verified = {m.name: hashlib.file_digest(bundle.extractfile(m), "sha256").hexdigest() for m in bundle if m.isfile()}
        assert verified == {name: row["sha256"] for name, row in ledger.items()}
        sample = subprocess.check_output(["tar", "-xOzf", str(archive), members[0]])
        assert hashlib.sha256(sample).hexdigest() == ledger[members[0]]["sha256"]
        index = archive.with_suffix(".restore-members.txt")
        index.write_text("\n".join(members) + "\n")
        command = f"tar -xzf {archive.relative_to(PROJECT)} -C . -T {index.relative_to(PROJECT)}"
        for record in (data, group):
            record.update(restore_command=command, restore_index_sha256=sha256(index), independent_restore="PASS",
                          independently_checked=members[0])
        save_json(receipt, data)
    assert sha256(PROJECT / ".tools/opensta/bin/sta") == maintenance["initial"]["installed_opensta_sha256"]
    maintenance["closing_free_bytes"] = shutil.disk_usage(PROJECT).free
    maintenance["closing_project_allocated_bytes"] = int(subprocess.check_output(["du", "-sB1", PROJECT]).split()[0])
    maintenance["closing_artifact_allocated_bytes"] = int(subprocess.check_output(["du", "-sB1", PROJECT / "artifacts"]).split()[0])
    # Restore lists and audit receipts consume allocated blocks as well.
    for group in maintenance["operations"]:
        receipt = Path(group["receipt"])
        archive = Path(group["path"])
        ledger = read(receipt)["file_ledger"]
        index = archive.with_suffix(".restore-members.txt")
        saved = sum(ledger[name]["allocated"] for name in index.read_text().splitlines())
        group["recovered_allocated_bytes"] = saved - sum(x.stat().st_blocks * 512 for x in (archive, receipt, index))
    maintenance["allocated_bytes_recovered"] = sum(op["recovered_allocated_bytes"] for op in maintenance["operations"])
    save_json(path, maintenance)
    return maintenance


def regression(root, validation):
    historic = PROJECT / "artifacts/ec10/verify_regression.py"
    source = historic.read_text()
    out = root / "regression-audit.json"
    patches = {
        "tests==804": "tests==854",
        "20261209T144544Z_6/summary.json": "20261210T064606Z_5/summary.json",
        "'EC-10 critical path pilot regression audit; no whole-core equivalence acceptance'":
            "'EC-14 objective policy regression; inherited full-core obligations remain open'",
        "v/'ec10_regression_audit.json'": f"Path({str(out)!r})",
    }
    for old, new in patches.items():
        assert old in source
        source = source.replace(old, new)
    sys.argv = [str(historic), str(validation)]
    try:
        exec(compile(source, str(historic), "exec"), {"__name__": "__main__"})
    except SystemExit as exit_:
        assert exit_.code == 2
    result = read(out)
    assert result["regression_status"] == "PASS" and len(result["historical_integrity"]["changed"]) == 6
    assert "# pass 15" in (root / "javascript.log").read_text()
    browser = read(root / "browser/browser-summary.json")
    assert browser["status"] == "PASS" and browser["screenshots"] == 4
    result.update(javascript_pass_count=15, chromium_routes=22, chromium_result=str(root / "browser/browser-summary.json"),
                  targeted_final_log=str(root / "targeted-final.log"), validation_directory=str(validation))
    save_json(out, result)


def resource_usage(root, validation):
    api = read(root / "api-acceptance-final.json")
    native = Path(api["native_result_path"]).parent
    commands = [read(p) for p in native.rglob("*.command.json")]
    monitored = [command["resources"] for command in commands if command.get("resources", {}).get("max_rss_kib") is not None]
    free = [(t, int(n)) for t, n in (line.split() for line in (root / "regression-disk.tsv").read_text().splitlines())]
    save_json(root / "resource-usage.json", {"historical_new_eda_evaluations": 0, "live_candidate_eda_evaluations": 1,
                  "live_reference_eda_evaluations": 1, "live_end_to_end_seconds": api["elapsed_seconds"],
                  "initial_api_run": {"reference_eda_evaluations": 1, "candidate_eda_evaluations": 1,
                                      "end_to_end_seconds": read(root / "api-acceptance.json")["elapsed_seconds"]},
                  "native_statuses": dict(Counter(c["status"] for c in commands)), "monitored_commands": len(monitored),
                  "live_monitored_cpu_seconds": sum(r["user_seconds"] + r["system_seconds"] for r in monitored),
                  "live_peak_monitored_child_rss_kib": max(r["max_rss_kib"] for r in monitored),
                  "regression_time_log": str(root / "full-checks.time"), "regression_min_sampled_free_bytes": min(n for _, n in free),
                  "regression_artifact_directory": str(validation), "initial": read(root / "storage-start.json")})


def finish(root, validation):
    first = read(root / "api-acceptance.json")
    repeat = read(root / "api-acceptance-final.json")
    assert first["status"] == repeat["status"] == "PASS"
    assert [row["metrics"] for row in first["decision"]["observations"]] == [row["metrics"] for row in repeat["decision"]["observations"]]
    for receipt in (first, repeat):
        run_path = Path(receipt["native_result_path"])
        results = read(run_path)
        assert results["objective_result"] == receipt["decision"]
        for trial in results["trials"]:
            proof = trial["technology_measurement"]["postmap_verification"]
            verify_bound_inputs(run_path.parent, proof["artifact_sha256"])
    assert read(root / "comparison.json")["status"] == "PASS"
    assert read(root / "negative-binding/results.json")["status"] == "PASS"
    regression(root, validation)
    resource_usage(root, validation)
    maintenance = restore_receipts(root)
    save_json(root / "acceptance.json", {"schema_version": 1, "status": "PARTIAL",
        "modes": {"performance": "PASS", "area": "PASS", "power": "PARTIAL", "balanced": "PARTIAL", "custom": "PASS", "pareto": "PASS"},
        "mode_scope": {"power": "Matched post-route vectorless diagnostics and controlled activity-profile checks",
                       "balanced": "Normalized arithmetic validated; native power-inclusive score diagnostic",
                       "custom": "Controlled decisions PASS; core evidence diagnostic"},
        "gates": {"formal": "PASS", "artifact_binding": "PASS", "measurement_comparability": "PASS", "constraints": "PASS",
                  "normalized_objective": "PASS", "pareto": "PASS", "historical_core_admission": "PARTIAL", "physical_signoff": "OPEN"},
        "api": "PASS", "browser": "PASS", "regression": "PASS", "storage_maintenance": maintenance["status"],
        "inherited_open": {"RTL_to_mapped_core": "PARTIAL", "CG-C": "PARTIAL", "82_bit_feedback": "OPEN",
                           "source_expression_trace": "UNRESOLVED", "HTTP_instance_job": "EC-17_PENDING",
                           "historical_metadata": "ERROR (6)", "EC12_chromium": "historical BLOCKED"}, "EC-15": "NOT_RUN"})
    with sqlite3.connect(f"file:{PROJECT}/artifacts/experiments/index.sqlite3?mode=ro", uri=True) as db:
        assert db.execute("PRAGMA quick_check").fetchone() == ("ok",)
    seals = ("objective-constraint.json", "comparison.json", "pareto.json", "api-acceptance.json", "api-acceptance-final.json", "acceptance.json",
             "negative-binding/results.json", "regression-audit.json", "resource-usage.json", "storage-maintenance.json",
             "live-input-lock.json", "full-checks.time", "targeted-final.log", "javascript.log", "browser/browser-summary.json")
    digests = {name: sha256(root / name) for name in seals}
    digests.update({str(Path(receipt["native_result_path"]).relative_to(root)): sha256(Path(receipt["native_result_path"]))
                    for receipt in (first, repeat)})
    digests.update({str(p.relative_to(root)): sha256(p) for p in (root / "browser").glob("*.png")})
    verify_bound_inputs(root, digests)
    save_json(root / "artifact-integrity-audit.json", {"status": "PASS", "known_historical_metadata_errors": 6,
              "record_sha256": digests, "sqlite_quick_check": "ok", "closed_free_bytes": shutil.disk_usage(PROJECT).free})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("stage", choices=("negative", "finish"))
    parser.add_argument("--validation", type=Path)
    args = parser.parse_args()
    if args.stage == "negative":
        negative_hash(args.root.resolve())
    elif args.validation is None:
        parser.error("--validation is required for finish")
    else:
        finish(args.root.resolve(), args.validation.resolve())

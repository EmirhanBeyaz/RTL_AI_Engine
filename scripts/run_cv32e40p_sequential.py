"""Verify pinned CV32E40P source provenance around the asynchronous block proof."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.sequential_runner import evaluate_sequential
from .run_cv32e40p_pilot import verify_checkout


def run_pilot(output_root, database, *, config_path=None, lock_path=None):
    config_path = Path(config_path or PROJECT / "configs/cv32e40p_obi_sequential_validation.json")
    lock_path = Path(lock_path or PROJECT / "configs/cv32e40p_source.lock.json")
    directory = Path(output_root).resolve() / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:8])
    directory.mkdir(parents=True)
    report = {"schema_version": 1, "kind": "cv32e40p_sequential_pilot", "status": "RUNNING",
              "started_utc": datetime.now(timezone.utc).isoformat(), "directory": str(directory),
              "stages": {n: {"status": "SKIPPED"} for n in ("source_before", "block", "source_after")},
              "core_equivalence": {"status": "NOT_RUN"}, "protocol_verification": {"status": "NOT_RUN"},
              "physical_ppa": {"status": "NOT_RUN"},
              "automation_sha256": {"sequential_pilot": sha256(Path(__file__)),
                                    "source_verifier": sha256(PROJECT / "scripts/run_cv32e40p_pilot.py"),
                                    **{p.name: sha256(p) for p in sorted((PROJECT / "rtl_engine").glob("*.py"))}}}
    save_json(directory / "results.json", report)
    try:
        lock = json.loads(lock_path.read_text())
        repository = (PROJECT / lock["directory"]).resolve()
        report["stages"]["source_before"] = verify_checkout(repository, lock, directory / "provenance/before")
        config = load_sequential_config(config_path)
        if config.reference.revision != lock["commit"]:
            raise ValueError("Reference revision differs from the verified source lock")
        for member in config.reference.members:
            if not member.path.is_relative_to(repository):
                raise ValueError("Reference source is outside the verified CV32E40P checkout")
            relative = member.path.relative_to(repository).as_posix()
            if lock["file_sha256"].get(relative) != sha256(member.path):
                raise ValueError("Reference source differs from the pinned upstream content")
        report.update(config_sha256=sha256(config_path), source_lock_sha256=sha256(lock_path))
        (directory / "input_manifest.json").write_bytes(config_path.read_bytes())
        (directory / "source.lock.json").write_bytes(lock_path.read_bytes())
        block = evaluate_sequential(config, ExperimentStore(database), PROJECT / "artifacts/experiments/runs")
        report["stages"]["block"] = {"status": block["status"], "run_id": block["run_id"],
                                     "result_path": block["result_path"], "proof_context_sha256": block["proof_context_sha256"]}
        report["stages"]["source_after"] = verify_checkout(repository, lock, directory / "provenance/after")
        report["status"] = "PASS" if block["status"] == "PASS" else "ERROR"
    except Exception as error:
        report.update(status="ERROR", reason=f"{type(error).__name__}: {error}")
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    save_json(directory / "results.json", report)
    save_json(Path(output_root) / "latest.json", {"status": report["status"], "result_path": str(directory / "results.json")})
    print(f"CV32E40P sıralı pilot: {report['status']}; sonuç: {directory / 'results.json'}", flush=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=PROJECT / "artifacts/platforms/cv32e40p_sequential")
    parser.add_argument("--db", type=Path, default=PROJECT / "artifacts/experiments/index.sqlite3")
    args = parser.parse_args(argv)
    result = run_pilot(args.output_root, args.db)
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

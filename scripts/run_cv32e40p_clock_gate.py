"""CG-A source-locked simulation/generic model validation, without PPA claims."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from rtl_engine.clock_gate_contract import load_clock_gate_config
from rtl_engine.clock_gate_runner import evaluate_clock_gate
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from .run_cv32e40p_pilot import verify_checkout


def run_pilot(output_root, database, *, config_path=None, lock_path=None, experiment_root=None, env=None):
    config_path = Path(config_path or PROJECT / "configs/cv32e40p_clock_gate_validation.json").resolve()
    lock_path = Path(lock_path or PROJECT / "configs/cv32e40p_source.lock.json").resolve()
    directory = Path(output_root).resolve() / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:8])
    directory.mkdir(parents=True)
    report = {"schema_version": 1, "kind": "cv32e40p_clock_gate_pilot", "status": "RUNNING",
              "started_utc": datetime.now(timezone.utc).isoformat(), "directory": str(directory),
              "stages": {n: {"status": "SKIPPED"} for n in ("source_before", "model", "source_after")},
              "gates": {n: {"status": "NOT_RUN"} for n in ("CG-A", "CG-B", "CG-C", "CG-D", "CG-E")},
              "core_equivalence": {"status": "NOT_RUN"}, "technology_ppa": {"status": "NOT_RUN"},
              "automation_sha256": {"pilot": sha256(Path(__file__)), "source_verifier": sha256(PROJECT / "scripts/run_cv32e40p_pilot.py")}}
    save_json(directory / "results.json", report)
    lock = repository = None
    try:
        lock = json.loads(lock_path.read_text())
        repository = (PROJECT / lock["directory"]).resolve()
        report["stages"]["source_before"] = verify_checkout(repository, lock, directory / "provenance/before")
        config = load_clock_gate_config(config_path)
        if config.reference.revision != lock["commit"]:
            raise ValueError("Reference revision differs from pinned source lock")
        for member in config.reference.members:
            if (not member.path.is_relative_to(repository)
                    or lock["file_sha256"].get(member.path.relative_to(repository).as_posix()) != sha256(member.path)):
                raise ValueError("Reference model is outside the pinned upstream content")
        # The generic model must be the same bytes actually used by the core pilot.
        generic = next((c for c in config.candidates if c.name == "generic_model"), None)
        expected = PROJECT / "platforms/cv32e40p/cv32e40p_clock_gate.sv"
        if generic is None or len(generic.source_set.files) != 1 or generic.source_set.members[0].path != expected:
            raise ValueError("Positive control must bind to the actual generic core model")
        report.update(config_sha256=sha256(config_path), source_lock_sha256=sha256(lock_path), generic_model_sha256=sha256(expected))
        (directory / "input_manifest.json").write_bytes(config_path.read_bytes())
        (directory / "source.lock.json").write_bytes(lock_path.read_bytes())
        block = evaluate_clock_gate(config, ExperimentStore(database), experiment_root or PROJECT / "artifacts/experiments/runs", env=env)
        report["stages"]["model"] = {"status": block["status"], "run_id": block["run_id"], "result_path": block["result_path"],
                                     "proof_context_sha256": block["proof_context_sha256"]}
        snapshot = block["trials"][1]["source_manifest"]
        bound = snapshot["file_sha256"].get(generic.source_set.files[0]) == report["generic_model_sha256"] == sha256(expected)
        report["generic_model_binding"] = {"status": "PASS" if bound else "ERROR", "sha256": report["generic_model_sha256"]}
        report["gates"]["CG-A"] = {"status": "PASS" if block["status"] == "PASS" and bound else "ERROR"}
        report["lint_clean"] = block["lint_clean"]
    except Exception as error:
        report["reason"] = f"{type(error).__name__}: {error}"
    finally:
        if repository is not None and report["stages"]["source_before"]["status"] == "PASS":
            try:
                report["stages"]["source_after"] = verify_checkout(repository, lock, directory / "provenance/after")
            except Exception as error:
                report["stages"]["source_after"] = {"status": "ERROR", "reason": str(error)}
    report["status"] = "PASS" if (not report.get("reason") and report["gates"]["CG-A"]["status"] == "PASS"
                                    and report["stages"]["source_after"]["status"] == "PASS") else "ERROR"
    if report["status"] == "ERROR" and report["gates"]["CG-A"]["status"] == "PASS":
        report["gates"]["CG-A"] = {"status": "ERROR", "reason": "Pilot provenance/binding acceptance failed"}
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    if report["status"] == "PASS" and not report.get("lint_clean"):
        report["status"] = "PASS_WITH_WARNINGS"
    save_json(directory / "results.json", report)
    save_json(Path(output_root) / "latest.json", {"status": report["status"], "result_path": str(directory / "results.json")})
    print(f"CV32E40P CG-A pilot: {report['status']}; sonuç: {directory / 'results.json'}", flush=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=PROJECT / "artifacts/platforms/cv32e40p_clock_gate")
    parser.add_argument("--db", type=Path, default=PROJECT / "artifacts/experiments/index.sqlite3")
    args = parser.parse_args(argv)
    return 0 if run_pilot(args.output_root, args.db)["status"] in {"PASS", "PASS_WITH_WARNINGS"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

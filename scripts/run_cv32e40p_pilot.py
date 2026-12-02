"""Pinned CV32E40P import checks; core synthesis is separate from block proof."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import sys
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.configuration import identifier, load_config, relative_path, source_set, overridden_sources
from rtl_engine.eda_runner import EDARunner, PROJECT, SYNTHESIS_RECIPE
from rtl_engine.execution import run_command, save_json, sha256
from rtl_engine.experiment_manager import evaluate
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.hardware_knowledge import capture_knowledge, write_record
from rtl_engine.hierarchy import build_hierarchy
from rtl_engine.source_snapshot import create_snapshot


def verify_checkout(repository, lock, logs):
    """Verify the actual Git revision and every pinned file before using the IP."""
    repository, logs = Path(repository).resolve(), Path(logs)
    if not (repository / ".git").is_dir():
        raise ValueError("Pinned CV32E40P checkout is missing; see docs/CV32E40P_PILOT.md")
    refusal = "Refusing to overwrite existing source-verification evidence; use a fresh log directory"
    if logs.is_symlink():
        raise ValueError(refusal)
    logs = logs.resolve()
    if logs.exists() and (not logs.is_dir() or any(logs.iterdir())):
        raise ValueError(refusal)
    logs.mkdir(parents=True, exist_ok=True)
    # The empty-directory check alone has a TOCTOU race: two callers can pass
    # before either writes commit.log. Exclusive creation also works across
    # processes and canonical parent aliases. Keep the claim after failures so
    # an interrupted first attempt is never silently reused.
    claim = logs / ".source_verification.claim.json"
    try:
        with claim.open("x", encoding="utf-8") as output:
            json.dump({"schema_version": 1, "kind": "source_verification_claim",
                       "owner": uuid4().hex, "directory": str(logs),
                       "started_utc": datetime.now(timezone.utc).isoformat()}, output, indent=2)
            output.write("\n")
    except FileExistsError as error:
        raise ValueError(refusal) from error
    if any(path != claim for path in logs.iterdir()):
        raise ValueError(refusal)

    def git(name, *arguments):
        result = run_command(["git", "-C", repository, *arguments], PROJECT, logs / f"{name}.log", 15)
        if result["status"] != "PASS":
            raise ValueError(f"Git provenance check failed: {name}; see {result['log']}")
        return Path(result["log"]).read_text().strip()

    observed = {"commit": git("commit", "rev-parse", "HEAD"),
                "tag_commit": git("tag", "rev-parse", f"refs/tags/{lock['tag']}^{{commit}}"),
                "git_tree": git("tree", "rev-parse", "HEAD^{tree}"),
                "repository": git("remote", "remote", "get-url", "origin")}
    if (observed["commit"] != lock["commit"] or observed["tag_commit"] != lock["commit"]
            or observed["git_tree"] != lock["git_tree"] or observed["repository"] != lock["repository"]):
        raise ValueError("Checkout revision/tag/tree/remote differs from the pinned source lock")
    if git("status", "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Upstream checkout has local changes or untracked files")
    tracked = set(git("tracked", "ls-files", "-z").strip("\0").split("\0"))
    if tracked != set(lock["file_sha256"]) or len(tracked) != lock["tracked_file_count"]:
        raise ValueError("Tracked file list differs from the pinned source lock")
    for logical, digest in lock["file_sha256"].items():
        path = repository / relative_path(logical, "locked source")
        if path.is_symlink() or not path.is_file() or sha256(path) != digest:
            raise ValueError(f"Pinned source hash differs: {logical}")
    return {"status": "PASS", **observed, "tag": lock["tag"], "verified_files": len(tracked)}


def lint_diagnostics(command_result):
    """A zero exit code with warnings is never presented as clean lint."""
    text = Path(command_result["log"]).read_text()
    warnings = Counter(re.findall(r"^%Warning-([A-Z0-9_]+):", text, re.M))
    result = {**command_result, "process_status": command_result["status"],
              "warning_count": sum(warnings.values()), "warnings_by_type": dict(sorted(warnings.items())),
              "lint_clean": command_result["status"] == "PASS" and not warnings}
    if command_result["status"] == "PASS" and warnings:
        result.update(status="WARNINGS", reason="Upstream diagnostics retained; this is not clean lint")
    return result


def run_pilot(config_path, output_root, database, *, env=None):
    config_path = Path(config_path).resolve()
    directory = Path(output_root).resolve() / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                                               + "_" + uuid4().hex[:8])
    directory.mkdir(parents=True)
    report = {"schema_version": 1, "kind": "cv32e40p_import_pilot", "status": "RUNNING",
              "started_utc": datetime.now(timezone.utc).isoformat(), "directory": str(directory),
              "stages": {name: {"status": "SKIPPED", "reason": "Prerequisites have not completed"}
                         for name in ["source", "tools", "lint", "elaboration", "synthesis", "block"]},
              "core_equivalence": {"status": "NOT_RUN", "reason": "Sequential proof contract is not implemented"},
              "isa_verification": {"status": "NOT_RUN"}, "workload_simulation": {"status": "NOT_RUN"},
              "physical_ppa": {"status": "NOT_RUN"},
              "automation_sha256": {"pilot": sha256(Path(__file__)),
                                    **{p.name: sha256(p) for p in sorted((PROJECT / "rtl_engine").glob("*.py"))}}}
    save_json(directory / "results.json", report)
    snapshot = None
    knowledge_evidence = {}
    try:
        data = json.loads(config_path.read_text())
        if data.get("schema_version") != 1 or data.get("kind") != "cv32e40p_import_pilot":
            raise ValueError("Unsupported pilot manifest")
        lock_path = config_path.parent / data["source_lock"]
        lock = json.loads(lock_path.read_text())
        repository = PROJECT / lock["directory"]
        report["stages"]["source"] = verify_checkout(repository, lock, directory / "provenance/before")
        report.update(config_sha256=sha256(config_path), source_lock_sha256=sha256(lock_path),
                      config=data, python=sys.version, python_executable=sys.executable)
        (directory / "pilot_manifest.json").write_bytes(config_path.read_bytes())
        (directory / "source.lock.json").write_bytes(lock_path.read_bytes())
        sources = source_set(data["source_set"], config_path.parent)
        if data.get("source_overrides"):
            sources = overridden_sources(sources, data["source_overrides"], config_path.parent)
        snapshot = create_snapshot(sources, directory, "reference")
        report["source_manifest"] = snapshot.as_dict()
        parameters = data["parameters"]
        if any(type(value) is not int for value in parameters.values()):
            raise ValueError("Pilot parameters must be integers")
        for key in parameters:
            identifier(key, "parameter")
        if data["frontend"] != "slang":
            raise ValueError("This pinned pilot requires the Slang frontend")
        timeout = data["timeout_seconds"]
        if type(timeout) is not int or not 1 <= timeout <= 600:
            raise ValueError("Pilot timeout must be an integer from 1 to 600 seconds")
        # Reuse tool/read/synthesis helpers without routing a sequential core
        # through evaluate()'s intentionally combinational analysis/proof gate.
        config = SimpleNamespace(top=identifier(data["top"], "top"), frontend="slang",
                                 parameters=parameters, timeout_seconds=timeout)
        runner = EDARunner(config, directory, env=env)
        report["stages"]["tools"] = runner.inspect_tools()
        if report["stages"]["tools"]["status"] != "PASS":
            raise ValueError("Required EDA tools are missing or failed version checks")

        lint_command = ["verilator", "--lint-only", "--top-module", config.top, "-Wall", "-Wno-fatal"]
        lint_command.extend(f"-G{k}={v}" for k, v in sorted(parameters.items()))
        lint_command.extend("-I" + p for p in snapshot.include_directories())
        lint_command.extend("-D" + k + ("=" + str(v) if v is not None else "")
                            for k, v in sorted(sources.defines.items()))
        lint_command.extend(snapshot.compiled_files())
        report["stages"]["lint"] = lint_diagnostics(runner.command(lint_command, "core/lint.log"))

        output = "core/hierarchy.raw.json"
        read = runner.read_source(snapshot)
        recipe = read + (f"hierarchy -check -top {config.top}\nproc\ncheck -assert\nwrite_json {output}\n")
        script = directory / "core/elaboration.ys"
        script.write_text(recipe)
        elaboration = runner.command(["yosys", "-Q", "-T", "-s", "core/elaboration.ys"], "core/elaboration.log")
        report["stages"]["elaboration"] = elaboration
        if elaboration["status"] == "PASS":
            graph = build_hierarchy(json.loads((directory / output).read_text()), config.top,
                                    top_parameters=parameters)
            save_json(directory / "core/hierarchy.json", graph)
            elaboration["hierarchy"] = {key: graph[key] for key in ["instance_count", "module_definition_count", "max_instance_depth"]}
            elaboration["hierarchy"]["path"] = str(directory / "core/hierarchy.json")
            knowledge = capture_knowledge(runner, snapshot, directory / "core/hierarchy.json",
                                          script, elaboration, report["stages"]["tools"]["tools"]["yosys"],
                                          knowledge_evidence)
            report["hardware_knowledge"] = write_record(directory, "hardware_knowledge.json", knowledge, knowledge_evidence)
            report["stages"]["synthesis"] = runner.synthesize("core", snapshot)
            synthesis_log = Path(report["stages"]["synthesis"]["log"]).read_text()
            report["stages"]["synthesis"]["warnings"] = re.findall(r"^Warning:.*$", synthesis_log, re.M)

        block_path = config_path.parent / data["block_manifest"]
        block_config = load_config(block_path)
        block = evaluate(block_config, ExperimentStore(database), PROJECT / "artifacts/experiments/runs", env=env)
        report["stages"]["block"] = {"status": block["status"], "run_id": block["run_id"],
                                     "result_path": block["result_path"], "formal_scope": block["formal_scope"],
                                     "trials": [{"name": t["name"], "equivalence": t.get("equivalence"),
                                                 "counterexample_replay": t.get("counterexample_replay"),
                                                 "synthesis": t["synthesis"]} for t in block["trials"]]}
        if elaboration["status"] == "PASS":
            report["block_instance_paths"] = [node["instance_path"] for node in graph["instances"]
                                              if node["elaborated_module"].split("$", 1)[0] == block_config.top]
            if not report["block_instance_paths"]:
                raise ValueError("Selected block is absent from the elaborated core")
        report["measurement_context"] = {"top": config.top, "parameters": parameters,
                                         "source_digest": snapshot.digest, "source_read_recipe": read,
                                         "synthesis_recipe": SYNTHESIS_RECIPE,
                                         "metric": "generic_logic_cells_including_behavioral_clock_gate",
                                         "clock_gate_model": "platforms/cv32e40p/cv32e40p_clock_gate.sv",
                                         "physical_area": None, "delay": None, "power": None}
        report["source_verification_after"] = verify_checkout(repository, lock, directory / "provenance/after")
        successful = all(step["status"] in {"PASS", "WARNINGS"} for step in report["stages"].values())
        report["status"] = ("PASS_WITH_WARNINGS" if report["stages"]["lint"]["status"] == "WARNINGS"
                            else "PASS") if successful else "ERROR"
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        report.update(status="ERROR", reason=f"{type(error).__name__}: {error}")
    if snapshot is not None:
        report["sources_unchanged"] = snapshot.unchanged(directory)
        if not report["sources_unchanged"]:
            report.update(status="ERROR", reason="Source or snapshot changed during the pilot")
    if any(not Path(path).is_file() or sha256(Path(path)) != digest for path, digest in knowledge_evidence.items()):
        report.update(status="ERROR", reason="First-bound structural evidence changed during the pilot")
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    save_json(directory / "results.json", report)
    save_json(Path(output_root) / "latest.json", {"status": report["status"], "result_path": str(directory / "results.json")})
    print(f"CV32E40P pilot: {report['status']}; sonuç: {directory / 'results.json'}", flush=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=PROJECT / "configs/cv32e40p_pilot.json")
    parser.add_argument("--output-root", type=Path, default=PROJECT / "artifacts/platforms/cv32e40p")
    parser.add_argument("--db", type=Path, default=PROJECT / "artifacts/experiments/index.sqlite3")
    args = parser.parse_args(argv)
    result = run_pilot(args.config, args.output_root, args.db)
    return 0 if result["status"] in {"PASS", "PASS_WITH_WARNINGS"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

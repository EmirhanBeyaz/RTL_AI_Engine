"""Manifest evaluation and baseline retention; no candidate generation or search."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import shutil
import sys
import uuid

from .execution import ExecutionStopped, save_json, sha256
from .eda_runner import EDARunner, SYNTHESIS_RECIPE
from .source_snapshot import create_snapshot
from .hierarchy import map_source_changes
from . import measurement_policy
from .lint_policy import lint_accepted


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def write_report(report, directory):
    lines = ["# Yapılandırılabilir RTL değerlendirmesi", "", f"Deney: `{report['run_id']}`", "",
             f"Kabul sonucu: **{report['status']}**", "",
             "Kabul sonucu, manifestteki kontrol beklentilerinin karşılandığını belirtir. Adayların gerçek formal durumları aşağıdadır.", "",
             "| Tasarım | Lint | Analiz | Formal | Sentez | Hücre | Seçilebilir |", "|---|---|---|---|---|---:|---|"]
    for trial in report["trials"]:
        synthesis = trial.get("synthesis", {})
        lines.append(f"| {trial['name']} | {trial.get('lint', {}).get('status', 'SKIPPED')} | "
                     f"{trial.get('analysis', {}).get('status', 'SKIPPED')} | {trial.get('equivalence', {}).get('status', 'BASELINE' if trial['name'] == 'reference' else 'SKIPPED')} | "
                     f"{synthesis.get('status', 'SKIPPED')} | {synthesis.get('metrics', {}).get('cell_count', '—')} | {trial.get('eligible', False)} |")
    if report.get("best") and "measurement" not in report:
        lines.extend(["", f"En iyi bulunan: `{report['best']['name']}`, generic hücre sayısı {report['best']['cell_count']}.",
                      "Eşit hücre sayısında referans korunur. Bu seçim fiziksel PPA iyileşmesi iddiası değildir."])
    for trial in report["trials"]:
        name = trial["name"]
        lines.extend(["", f"## {name}", "", f"[Lint logu](trials/{name}/lint.log)"])
        if "equivalence" in trial:
            lines.append(f"[Formal logu](trials/{name}/equivalence.log)")
        if trial.get("analysis", {}).get("hierarchy"):
            graph = trial["analysis"]["hierarchy"]
            lines.append(f"[Hiyerarşi](trials/{name}/hierarchy.json): {graph['instance_count']} alt instance, "
                         f"azami derinlik {graph['max_instance_depth']}.")
        if trial.get("changed_files") is not None:
            lines.append("Referansa göre değişen dosyalar: " + (", ".join(trial["changed_files"]) or "yok") + ".")
        if trial.get("source_change_map", {}).get("definition_instances"):
            lines.append("Değişen dosyalardaki modüllerin instance'ları: " +
                         ", ".join(path for values in trial["source_change_map"]["definition_instances"].values() for path in values) + ".")
        if trial.get("synthesis", {}).get("status") == "PASS":
            lines.append(f"[Sentez logu](trials/{name}/synthesis/yosys.log), [istatistik](trials/{name}/synthesis/stat.json)")
        if trial.get("counterexample_replay", {}).get("trace"):
            lines.append(f"[Karşı örnek VCD]({Path(trial['counterexample_replay']['trace']).relative_to(directory).as_posix()})")
    lines.extend(measurement_policy.report_lines(report))
    lines.extend(["", "Fiziksel çip alanı, post-route gecikme ve güç ölçülmedi. Girdi, araç, tarif ve ayrıntılı sonuçlar `results.json` içindedir.", ""])
    (directory / "REPORT.md").write_text("\n".join(lines))


def evaluate(config, store, output_root, *, env=None):
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex[:8]
    directory = Path(output_root).resolve() / run_id
    directory.mkdir(parents=True)
    sources = {"reference": config.reference, **{c.name: c.source_set for c in config.candidates}}
    snapshots, hashes = {}, {}
    for name, source in sources.items():
        snapshots[name] = create_snapshot(source, directory, name)
        hashes[name] = snapshots[name].digest
    report = {"schema_version": 2, "manifest_schema_version": config.schema_version,
              "run_id": run_id, "name": config.name, "top": config.top,
              "started_utc": datetime.now(timezone.utc).isoformat(), "status": "RUNNING",
              "result_path": str(directory / "results.json"), "run_directory": str(directory),
              "config": config.as_dict(), "config_sha256": fingerprint(config.as_dict()),
              "source_sha256": hashes, "trials": [], "best": None,
              "source_sets": {name: snapshot.as_dict() for name, snapshot in snapshots.items()},
              "python": sys.version, "python_executable": sys.executable, "platform": platform.platform(),
              "formal_scope": "combinational design from declared source set; specified parameters and defined binary inputs",
              "metrics_scope": "generic logic cells; no physical area, delay or power"}
    report["automation_sha256"] = {p.name: sha256(p) for p in sorted(Path(__file__).parent.glob("*.py"))}
    (directory / "input_manifest.json").write_bytes(config.path.read_bytes())
    save_json(directory / "config.resolved.json", config.as_dict())
    save_json(directory / "results.json", report)
    store.begin(report)
    runner = EDARunner(config, directory, env=env)
    print(f"Deney: {run_id}\nKlasör: {directory}", flush=True)
    interrupted = None
    try:
        tools = runner.inspect_tools()
        report["tools"] = tools
        if tools["status"] != "PASS":
            report["reason"] = "Required EDA tools are missing or failed version probes"
            for name in sources:
                report["trials"].append({"name": name, "source_sha256": hashes[name], "eligible": False,
                                         "lint": {"status": "SKIPPED"}, "analysis": {"status": "SKIPPED"},
                                         "synthesis": {"status": "SKIPPED"}, "reason": report["reason"]})
        else:
            def prepare(name):
                snapshot = snapshots[name]
                changed = sorted(path for path in set(snapshot.file_hashes) | set(snapshots["reference"].file_hashes)
                                 if snapshot.file_hashes.get(path) != snapshots["reference"].file_hashes.get(path))
                trial = {"name": name, "source_sha256": hashes[name], "snapshot": snapshot.prefix,
                         "source_manifest": snapshot.as_dict(), "changed_files": changed, "eligible": False}
                reference_manifest = snapshots["reference"].as_dict()
                trial["changed_configuration"] = {key: {"reference": reference_manifest[key], "candidate": snapshot.as_dict()[key]}
                                                  for key in ("files", "dependencies", "include_dirs", "defines")
                                                  if reference_manifest[key] != snapshot.as_dict()[key]}
                report["trials"].append(trial)
                trial["lint"] = runner.lint(name, snapshots[name])
                if lint_accepted(trial["lint"]):
                    trial["analysis"] = runner.analyze(name, snapshots[name])
                else:
                    trial["analysis"] = {"status": "SKIPPED", "reason": "Lint did not pass"}
                if trial["analysis"].get("hierarchy"):
                    graph = json.loads(Path(trial["analysis"]["hierarchy"]["path"]).read_text())
                    trial["source_change_map"] = map_source_changes(graph, changed)
                return trial

            reference = prepare("reference")
            ref_ok = reference["analysis"]["status"] == "PASS"
            reference["synthesis"] = runner.synthesize("reference", snapshots["reference"]) if ref_ok else {"status": "SKIPPED"}
            reference["eligible"] = reference["synthesis"]["status"] == "PASS"
            measurement_policy.attach(runner, reference, snapshots["reference"])
            if reference["eligible"]:
                report["best"] = {"name": "reference", "cell_count": reference["synthesis"]["metrics"]["cell_count"],
                                  "snapshot": snapshots["reference"].prefix, "role": "reference_baseline"}
            for candidate in config.candidates:
                trial = prepare(candidate.name)
                trial["expected_equivalence"] = candidate.expected_equivalence
                if not ref_ok or trial["analysis"]["status"] != "PASS":
                    trial["equivalence"] = {"status": "ERROR", "reason": "Reference/candidate analysis did not pass"}
                elif trial["analysis"]["ports"] != reference["analysis"]["ports"]:
                    trial["equivalence"] = {"status": "ERROR", "reason": "Reference and candidate port interfaces differ"}
                else:
                    trial["equivalence"] = runner.equivalent(candidate.name, snapshots["reference"], snapshots[candidate.name])
                    if trial["equivalence"]["status"] == "FAIL":
                        replay = runner.replay(candidate.name, snapshots["reference"], snapshots[candidate.name],
                                               reference["analysis"]["ports"], trial["equivalence"])
                        trial["counterexample_replay"] = replay
                        if replay["status"] != "PASS":
                            trial["equivalence"].update(raw_status="FAIL", status=replay["status"],
                                                         reason="Failing partition trace could not establish a full RTL counterexample")
                formal_status = trial["equivalence"]["status"]
                trial["expectation_met"] = formal_status == candidate.expected_equivalence
                if formal_status == "PASS":
                    trial["synthesis"] = runner.synthesize(candidate.name, snapshots[candidate.name])
                    trial["eligible"] = trial["synthesis"]["status"] == "PASS"
                else:
                    trial["synthesis"] = {"status": "SKIPPED", "reason": "Candidate is not formally proven PASS"}
                measurement_policy.attach(runner, trial, snapshots[candidate.name])
                if trial["eligible"]:
                    cells = trial["synthesis"]["metrics"]["cell_count"]
                    if report["best"] and cells < report["best"]["cell_count"]:
                        report["best"] = {"name": candidate.name, "cell_count": cells, "snapshot": snapshots[candidate.name].prefix,
                                          "role": "formally_proven_candidate"}
                print(f"{candidate.name}: formal={formal_status}, synthesis={trial['synthesis']['status']}", flush=True)
            report["comparison_context"] = {
                "measurement_schema": 2, "reference": hashes["reference"], "top": config.top,
                "frontend": config.frontend, "source_read_recipe": runner.read_source(snapshots["reference"]),
                "parameters": config.parameters, "recipe": SYNTHESIS_RECIPE,
                "tools": {name: info["version"] for name, info in tools["tools"].items()},
                "suite_digest": tools.get("toolchain_installation", {}).get("sha256"), "metric": "generic_cell_count"}
            report["comparison_key"] = fingerprint(report["comparison_context"])
            if config.lint_policy is not None:
                report["comparison_context"]["lint_policy"] = config.lint_policy
                report["comparison_key"] = fingerprint(report["comparison_context"])
    except ExecutionStopped as error:
        interrupted = error.status
        report.update(reason=error.status, best=None, optimization_success=False)
        for trial in report["trials"]:
            trial["eligible"] = False
    except Exception as error:
        report["reason"] = f"{type(error).__name__}: {error}"
    if interrupted is None:
        try:
            measurement_policy.complete(report, runner, snapshots)
        except Exception as error:
            report.update(reason=f"Measurement finalization: {type(error).__name__}: {error}", best=None, optimization_success=False)
    report["sources_unchanged"] = all(snapshot.unchanged(directory) for snapshot in snapshots.values())
    candidates = [t for t in report["trials"] if t["name"] != "reference"]
    accepted = (not report.get("reason") and report["sources_unchanged"] and report["best"] is not None
                and len(candidates) == len(config.candidates)
                and all(t.get("expectation_met") and
                        (t.get("equivalence", {}).get("status") == "FAIL" or
                         (measurement_policy.completed(t) if measurement_policy.enabled(config) else t.get("eligible"))) for t in candidates)
                and report.get("measurement_inputs_unchanged", True))
    report["status"] = interrupted or ("PASS" if accepted else "ERROR")
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    if report.get("best"):
        selected = snapshots[report["best"]["name"]]
        save_json(directory / "best_source_set.json", {"name": report["best"]["name"], **selected.as_dict()})
        if len(selected.sources.files) == 1 and not selected.sources.dependencies:
            shutil.copyfile(directory / selected.compiled_files()[0], directory / "best.sv")
    save_json(directory / "results.json", report)
    write_report(report, directory)
    store.finish(report)
    print(f"Sonuç: {report['status']}; rapor: {directory / 'REPORT.md'}", flush=True)
    return report

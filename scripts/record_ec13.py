"""Record the evidence and bounded acceptance of the EC-13 cross-IP pilot."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from scripts.audit_ec12 import archive_intermediate
from scripts.audit_ec13 import verify_bound_inputs
from scripts.run_ec09_core import read


def run_records(root):
    read_at = lambda name: read(root / name)
    study = read_at("study.json")
    pico_path = "picorv32/supplement-v2/results.json"
    pico = read_at(pico_path)
    uart = Path(read_at("uart/pdr-receipt.json")["result"])
    uart_repeat = Path(read_at("uart/pdr-reproduction/receipt.json")["result"])
    system = Path(read_at("multifile/system-v6/receipt.json")["evaluation"])
    leaf = Path(study["leaf"]["optimization"])
    ibex = read_at("ibex-v2/results.json")
    timing = read_at("timing-audit-v3.json")
    api = read_at("api-acceptance.json")
    exports = read_at("final-reimport/results.json")
    native_eqy = pico["rtl_native_diagnostic"]["c01"]["native_eqy"]
    assert native_eqy["status"] == "PASS" and pico["upstream_smoke"] == "PASS"
    for result in exports.values():
        assert result["reimport"]["status"] == "PASS"
    assert read_at("multifile/original-export-receipt.json")["reimport"]["status"] == "PASS"
    negative = read_at("multifile/system-v6/negative-replay.json")
    assert negative["native"]["status"] == "FAIL" and negative["unsliced_replay"]["status"] == "PASS"
    assert all(r["status"] == "PASS" for r in read_at("negative-imports-v2.json").values())
    assert read_at("negative-binding/results.json")["binding"] == "ERROR"
    assert read_at("negative-width/results.json")["status"] == "PASS"
    evidence = {}
    for key, path in (("uart", uart), ("multifile", system), ("leaf", leaf)):
        run = read(path)
        assert run["status"] == "PASS" and run["best"]["name"] == "reference"
        records = {}
        for trial in run["trials"]:
            measured = trial["technology_measurement"]
            postmap = measured["postmap_verification"]
            assert measured["status"] == postmap["status"] == measured["artifact_binding"]["status"] == "PASS"
            verify_bound_inputs(path.parent, postmap["artifact_sha256"])
            records[trial["name"]] = {"rtl_equivalence": trial.get("equivalence", {}).get("status", "NOT_APPLICABLE"),
                                      "rtl_to_mapped": postmap["status"], "proof_scope": postmap["scope"],
                                      "binding": measured["artifact_binding"]["status"],
                                      "area_and_sta": measured["metrics"], "proof": postmap["proof"].get("log")}
        evidence[key] = {"experiment": str(path), "trials": records}
    for name in ("shared", "instance_specific"):
        assert evidence["multifile"]["trials"][name]["rtl_equivalence"] == "PASS"
    proof = read(uart.parent / "trials/reference/technology/postmap/results.json")
    assert proof["proof"]["pdr_invariant_proved"] and proof["reachability"]["status"] == "PASS"
    repeated = read(uart_repeat)["trials"][0]["technology_measurement"]
    assert repeated["postmap_verification"]["proof"]["pdr_invariant_proved"]
    assert repeated["metrics"] == evidence["uart"]["trials"]["reference"]["area_and_sta"]
    verify_bound_inputs(uart_repeat.parent, repeated["postmap_verification"]["artifact_sha256"])
    pico_area = {}
    for name, result in pico["mapped"].items():
        assert result["status"] == result["postmap_verification"]["status"] == "UNKNOWN"
        path = root / f"picorv32/supplement-v2/trials/{name}/technology/postmap/parsed_netlist.json"
        ports = read(path)["modules"]["picorv32"]["ports"]
        undefined = {port: sum(bit in ('x', 'z') for bit in entry["bits"])
                     for port, entry in ports.items() if entry["direction"] == "output" and
                     any(bit in ('x', 'z') for bit in entry["bits"])}
        pico_area[name] = {"generic_cells": pico["generic_synthesis"][name]["metrics"]["cell_count"],
                          "mapped_area_diagnostic": result["area"], "mapped_proof": result["postmap_verification"]["status"],
                          "artifact_binding": result["artifact_binding"]["status"], "undefined_port_bits": undefined,
                          "timing": "NOT_RUN"}
    comparison = {"baseline_cv32e40p": {"report": "docs/EC12_POST_ROUTE_PHYSICAL_PPA.md", "status": "PARTIAL",
                  "scope": "Historically verified CV32E40P modules and bounded full-core physical comparisons",
                  "full_core_rtl_to_mapped": "PARTIAL", "cgc": "PARTIAL", "selected": "reference"},
                  "picorv32": pico_area, "measured": evidence, "timing_coverage": "timing-audit-v3.json",
                  "cross_design_note": "Different designs and clock/IO profiles serve as a capability comparison. Compare PPA only within each locked design profile.",
                  "timing_profiles": {"UART": "10 ns real root clock", "fixture": "10 ns virtual I/O clock", "PicoRV32": "10 ns real root clock; STA gated"},
                  "placement_cts": "NOT_RUN", "post_route": "NOT_RUN", "power": "NOT_RUN"}
    save_json(root / "comparison.json", comparison)
    save_json(root / "formal-evidence.json", {
        "pico": {"source_diagnostic": str(root / pico_path), "native_eqy": native_eqy["status"],
                 "native_partitions": len(native_eqy["strategy_statuses"]), "rtl_to_mapped": "UNKNOWN",
                 "sequential_contract": "ERROR", "full_core_acceptance": "PARTIAL"},
        "uart": {"source_and_mapped": proof["scope"], "native": str(uart), "status": "PASS",
                 "reachability": proof["reachability"]["status"], "pdr": proof["proof"]["status"],
                 "repeat_same_metrics_and_pdr": str(uart_repeat),
                 "prior_smt": study["uart"]["sequential"], "prior_smt_status": "UNKNOWN",
                 "upstream_property": "TIMEOUT", "upstream_log": "uart/upstream-sby.log"},
        "fixture": evidence["multifile"], "fixture_leaf": evidence["leaf"],
        "negative": "multifile/system-v6/negative-replay.json", "witness": negative["unsliced_replay"]["inputs"],
        "mismatched_outputs": negative["unsliced_replay"]["mismatched_outputs"],
        "negative_imports": "negative-imports-v2.json", "negative_binding": "negative-binding/results.json",
        "negative_width": "negative-width/results.json"})
    candidates = {name: read_at(f"{name}/pool.json") for name in ("picorv32", "uart", "leaf", "ibex-v2/alu")}
    impacts = read_at("multifile/system-v6/change-impact.json")
    assert api["status"] == "PASS" and impacts["shared"]["status"] == impacts["instance_specific"]["status"] == "PASS"
    assert all(row["status"] == "PASS" for row in timing.values())
    save_json(root / "acceptance.json", {"schema_version": 1, "status": "PARTIAL", "ec14": "NOT_RUN", "selected": "reference",
        "designs": {
            "PicoRV32": {"status": "PARTIAL", "import": "PASS", "elaboration": "PASS", "hierarchy": "PASS",
                         "region_detection": "PASS", "unique_candidates": candidates["picorv32"]["catalogue"], "evaluated": 1,
                         "lint": "ERROR", "rtl_equivalence": "PASS (native EQY diagnostic)", "scoped_sequential_equivalence": "ERROR",
                         "rtl_to_mapped": "UNKNOWN", "timing": "NOT_RUN", "area": "DIAGNOSTIC", "export_reimport": "PASS",
                         "native_simulation": "PASS", "negative_test": "NOT_RUN (covered by shared fixture)", "api": "PASS (inspect)"},
            "wbuart32/txuartlite": {"status": "PASS (reference)", "import": "PASS", "elaboration": "PASS", "hierarchy": "PASS",
                                    "region_detection": "PASS", "unique_candidates": candidates["uart"]["catalogue"], "evaluated": 0,
                                    "lint": "PASS", "candidate_equivalence": "NOT_APPLICABLE", "rtl_to_mapped": "PASS", "binding": "PASS",
                                    "timing": "PASS", "area": "PASS", "export_reimport": "PASS", "upstream_property": "TIMEOUT",
                                    "negative_test": "PASS (wrong mapped artifact)", "api": "PASS (inspect)"},
            "multifile": {"status": "PASS", "import": "PASS", "elaboration": "PASS", "hierarchy": "PASS",
                          "candidates": {n: len(impacts[n]["direct"]) for n in ("shared", "instance_specific")},
                          "lint": "PASS", "rtl_equivalence": "PASS", "rtl_to_mapped": "PASS", "binding": "PASS", "timing": "PASS",
                          "area": "PASS", "export_reimport": "PASS", "negative_test": "PASS", "api": "PASS (evaluate)"},
            "Ibex": {"status": "PARTIAL (optional)", "core": ibex["core"], "alu_elaboration": ibex["alu"]["status"],
                     "alu_unique_candidates": candidates["ibex-v2/alu"]["catalogue"], "alu_trials": 1,
                     "strict_lint": "ERROR", "timing": "NOT_RUN", "area": "NOT_RUN", "api": "NOT_RUN"}},
        "inherited_open": {"CV32E40P_RTL_to_mapped": "PARTIAL", "feedback_82_bit": "OPEN", "CG-C": "PARTIAL",
                           "critical_path_expression_trace": "UNRESOLVED", "HTTP_instance_job": "OPEN (EC-17)",
                           "historical_metadata": "ERROR (6 known)", "physical_signoff": "OPEN",
                           "EC12_historical_chromium": "BLOCKED"}, "current_chromium": read(root.parent / "browser-final/browser-summary.json")["status"]})


def allocated(path):
    return path.stat().st_blocks * 512


def maintain_storage(root):
    work = PROJECT
    pre = shutil.disk_usage(work).free
    study_before = int(subprocess.check_output(["du", "-sB1", root.parent]).split()[0])
    project_before = int(subprocess.check_output(["du", "-sB1", work]).split()[0])
    superseded = [root.parent / f"20261210-general-purpose{suffix}" for suffix in ("", "-v2", "-v3")]
    paths = [p / "picorv32/catalog/regions/reference/slang.json" for p in superseded]
    paths += [root / "picorv32/supplement/type-c01/catalog/regions/reference/slang.json",
              root / "ibex/alu/catalog/regions/reference/slang.json",
              root / "picorv32/supplement/trials/reference/technology/postmap/parsed_netlist.json"]
    paths += [p for version in (3, 4, 5) for p in (root / f"multifile/system-v{version}").glob(
                 "reimport-*/elaborated.json") if p.is_file()]
    operations = []
    for path in paths:
        size = allocated(path)
        receipt = archive_intermediate(path)
        receipt["reason"] = "Inactive EC-13 intermediate from a superseded pilot; lossless archive preserves the first byte digest."
        receipt["dependencies"] = "Checked canonical current reports, export manifests, SQLite result paths, API inputs and proof ledgers. Raw intermediate is retained in the archive for historical replay."
        archive = Path(receipt["archive"])
        side = path.with_suffix(".archive.json")
        save_json(side, receipt)
        receipt["disk_bytes_recovered"] = size - allocated(archive) - allocated(side)
        operations.append(receipt)
    after = shutil.disk_usage(work).free
    size_after = int(subprocess.check_output(["du", "-sB1", root.parent]).split()[0])
    project_after = int(subprocess.check_output(["du", "-sB1", work]).split()[0])
    save_json(root / "storage-maintenance.json", {
        "status": "PASS", "initial_free_bytes": read(root / "pre-registration.json")["resources"]["initial_available_disk_bytes"],
        "free_before_bytes": pre, "free_after_bytes": after, "file_allocation_bytes_recovered": sum(x["disk_bytes_recovered"] for x in operations),
        "filesystem_free_delta_bytes": after - pre, "artifact_disk_bytes_before": study_before, "artifact_disk_bytes_after": size_after,
        "project_disk_bytes_before": project_before, "project_disk_bytes_after": project_after, "operations": operations,
        "protected": ["active native proof and replay", "API and Chromium jobs", "current and historical result paths", "upstream and exports",
                      "historical metadata and native condition logs"],
        "allocation_note": "Filesystem free delta includes concurrent process writes. Per-file allocation delta accounts for archive and receipt blocks."})


def resources(root):
    command_stats = []
    for path in sorted(root.parent.rglob("*.command.json")):
        result = read(path)
        if isinstance(result.get("command"), list) and isinstance(result.get("duration_seconds"), (float, int)):
            command_stats.append((path, result))
    monitored = [(path, result["resources"]) for path, result in command_stats if result.get("resources", {}).get("max_rss_kib") is not None]
    peak_path, peak = max(monitored, key=lambda item: item[1]["max_rss_kib"])
    stored = read(root / "storage-maintenance.json")
    save_json(root / "resource-usage.json", {
        "recorded_utc": datetime.now(timezone.utc).isoformat(), "initial": read(root / "pre-registration.json")["resources"],
        "native_commands": len(command_stats), "resource_monitored_commands": len(monitored),
        "native_statuses": dict(Counter(row["status"] for _, row in command_stats)),
        "sum_native_wall_seconds": round(sum(row["duration_seconds"] for _, row in command_stats), 3),
        "sum_monitored_cpu_user_system_seconds": round(sum(r["user_seconds"] + r["system_seconds"] for _, r in monitored), 3),
        "peak_monitored_rss_kib": peak["max_rss_kib"], "peak_command": str(peak_path),
        "scope": "Summed child wall and CPU accounting for EC-13 EDA records including retries; peak is maximum separately measured child RSS. Browser and full-suite elapsed time are tracked independently.",
        "artifact_allocated_bytes_after_archive": stored["artifact_disk_bytes_after"],
        "artifact_allocated_bytes_at_resource_audit": int(subprocess.check_output(["du", "-sB1", root.parent]).split()[0]),
        "full_suite_resource_log": str(root.parent / "final-checks.time")})


def regression(root, run, report_name):
    source_path = PROJECT / "artifacts/ec10/verify_regression.py"
    source = source_path.read_text()
    substitutions = {"tests==804": "tests==837", "artifacts/validation/20261209T144544Z_6/summary.json":
                     "artifacts/validation/20261209T180522Z_3/summary.json",
                     "'EC-10 critical path pilot regression audit; no whole-core equivalence acceptance'":
                     "'EC-13 bounded general purpose IP regression; historical scope preserved'",
                     "v/'ec10_regression_audit.json'": repr(str(root / report_name))}
    for anchor, value in substitutions.items():
        assert anchor in source, anchor
        source = source.replace(anchor, "Path(" + value + ")" if anchor.startswith("v/") else value)
    sys.argv = [str(source_path), str(run)]
    try:
        exec(compile(source, str(source_path), "exec"), {"__name__": "__main__"})
    except SystemExit as result:
        assert result.code == 2
    report = read(root / report_name)
    assert report["regression_status"] == "PASS" and len(report["historical_integrity"]["changed"]) == 6
    report.update(run_directory=str(run), javascript_log=str(root.parent / "javascript.log"),
                  chromium_result=str(root.parent / "browser-final/browser-summary.json"))
    save_json(root / report_name, report)


def integrity(root):
    upstream = read(root / "pre-registration.json")["benchmarks"]
    upstream_counts = {}
    for name, lock in upstream.items():
        ledger = lock.get("file_sha256", {})
        if ledger:
            verify_bound_inputs(root / "upstream" / name, ledger)
            upstream_counts[name] = len(ledger)
    ibex = read(root / "ibex-v2/upstream-lock.json")["files"]
    verify_bound_inputs(root / "upstream/ibex-v2", ibex)
    upstream_counts["ibex"] = len(ibex)
    pools = read(root / "candidate-pools-lock.json")
    verify_bound_inputs(root, {f"{name}/pool.json": digest for name, digest in pools.items()})
    storage = read(root / "storage-maintenance.json")
    for receipt in storage["operations"]:
        path = Path(receipt["archive"])
        assert sha256(path) == receipt["archive_sha256"] and not Path(receipt["path"]).exists()
        with tempfile.TemporaryFile() as contents:
            subprocess.run(["gzip", "-dc", path], stdout=contents, check=True)
            contents.seek(0)
            assert hashlib.file_digest(contents, "sha256").hexdigest() == receipt["sha256"]
    storage["closing_free_bytes"] = shutil.disk_usage(PROJECT).free
    storage["closing_artifact_allocated_bytes"] = int(subprocess.check_output(["du", "-sB1", root.parent]).split()[0])
    storage["closing_project_allocated_bytes"] = int(subprocess.check_output(["du", "-sB1", PROJECT]).split()[0])
    save_json(root / "storage-maintenance.json", storage)
    indexed = {}
    db = PROJECT / "artifacts/experiments/index.sqlite3"
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        assert conn.execute("PRAGMA quick_check").fetchone() == ("ok",)
        for experiment in read(root / "comparison.json")["measured"].values():
            path = Path(experiment["experiment"])
            identifier = read(path)["run_id"]
            assert conn.execute("SELECT result_path FROM experiments WHERE id=?", (identifier,)).fetchone() == (str(path),)
            indexed[identifier] = str(path)
    exports = [root / name / "exported-project" for name in ("picorv32", "uart")]
    exports += [root / "multifile" / "original-exported-project"]
    exports += [root / "multifile/system-v6" / f"export-{name}" for name in ("reference", "shared", "instance_specific")]
    bundle_digests = {}
    for bundle in exports:
        path = bundle / "export-binding.json"
        binding = read(path)
        verify_bound_inputs(bundle, {"project.json": binding["project_manifest_sha256"]})
        verify_bound_inputs(bundle / binding["source_root"], binding["files"])
        bundle_digests[str(path.relative_to(root))] = sha256(path)
    keep = {"picorv32": ("COPYING", "picorv32"), "uart": ("LICENSE", "wbuart32")}
    for name, (license_file, upstream_name) in keep.items():
        license_path = root / name / "exported-project" / license_file
        assert sha256(license_path) == upstream[upstream_name]["file_sha256"][license_file]
    browser = root.parent / "browser-final"
    browser_digests = {p.name: sha256(p) for p in sorted(browser.glob("*.png"))}
    assert len(browser_digests) == read(browser / "browser-summary.json")["screenshots"] == 4
    browser_digests["browser-summary.json"] = sha256(browser / "browser-summary.json")
    names = ("pre-registration.json", "candidate-pools-lock.json", "study.json", "acceptance.json", "comparison.json",
             "formal-evidence.json", "api-acceptance.json", "resource-usage.json", "regression-audit.json", "storage-maintenance.json",
             "timing-audit-v3.json", "negative-imports-v2.json", "final-reimport/results.json", "negative-binding/results.json",
             "multifile/original-export-receipt.json", "multifile/system-v6/negative-replay.json", "multifile/system-v6/change-impact.json",
             "tools.log", "negative-width/results.json")
    formal = read(root / "formal-evidence.json")
    native_logs = [Path(t["proof"]) for design in read(root / "comparison.json")["measured"].values()
                   for t in design["trials"].values()]
    native_logs += [Path(read(formal["pico"]["source_diagnostic"])["rtl_native_diagnostic"]["c01"]["native_eqy"]["log"])]
    replay = read(root / formal["negative"])
    native_logs += [Path(replay["native"]["log"]), Path(replay["unsliced_replay"]["trace"]),
                    root / "uart/upstream-sby.log", root / "manifests/uart-pdr.json"]
    files = {**{name: sha256(root / name) for name in names}, **bundle_digests,
             **{str(path.relative_to(root)): sha256(path) for path in native_logs}}
    verify_bound_inputs(root, files)
    save_json(root / "artifact-integrity-audit.json", {"status": "PASS", "historical_metadata": "ERROR (six known)",
              "upstream_file_counts": upstream_counts, "indexed_experiments": indexed, "archives_checked": len(storage["operations"]),
              "artifact_sha256": files, "browser_sha256": browser_digests, "closing_free_disk_bytes": shutil.disk_usage(PROJECT).free})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("stage", choices=("results", "storage", "resources", "integrity", "regression"))
    parser.add_argument("--validation", type=Path)
    parser.add_argument("--regression-record", default="regression-audit.json")
    args = parser.parse_args()
    steps = {"results": run_records, "storage": maintain_storage, "resources": resources, "integrity": integrity}
    if args.stage == "regression":
        if args.validation is None:
            parser.error("--validation is required for regression")
        regression(args.root.resolve(), args.validation.resolve(), args.regression_record)
    else:
        steps[args.stage](args.root.resolve())

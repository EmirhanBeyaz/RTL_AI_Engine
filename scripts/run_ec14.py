"""Replay fixed objective policies against checked EC-08–13 artifacts."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import re

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.objectives import AREA, CONSTRAINTS, DELAY, POWER, ObjectivePlan, Observation, decide
from rtl_engine.technology_measurement import fingerprint
from scripts.audit_ec10_pilot import check_native, reference_timing, summarize_timing
from scripts.audit_ec13 import verify_bound_inputs
from scripts.run_ec09_core import read

ARTIFACTS = PROJECT / "artifacts"
E08 = ARTIFACTS / "ec08/20261208-ranking"
E10 = ARTIFACTS / "ec10/20261209-cv32e40p"
E11 = ARTIFACTS / "ec11/20261209-cv32e40p"
E12 = ARTIFACTS / "ec12/20261209-nangate45-bounded"
E13 = ARTIFACTS / "ec13/20261210-general-purpose-v4"
SETUP = "worst_slack_ns"
HOLD = "hold_worst_slack_ns"
DECODER = "cv32e40p_compressed_decoder"
DECODER_SOURCE = "rtl/cv32e40p_compressed_decoder.sv"


def plan(mode, top, *, kind="module", stage="mapped", **options):
    return {"schema_version": 1, "mode": mode, "scope": {"kind": kind, "target": top},
            "measurement_stage": stage, **options}


def freeze(out):
    common = {"max_area_um2": 255, "min_setup_slack_ns": 0, "min_hold_slack_ns": 0}
    cases = {
        "decoder": {"catalogue": [f"c{i:02d}" for i in range(1, 16)], "candidate_budget": 15, "new_eda_budget": 0,
                    "policies": [plan("performance", DECODER, constraints=common), plan("area", DECODER, constraints=common)]},
        "core": {"catalogue": ["52e643cf23c0", "7c791ccdc624", "b54cbc8f78b3", "combined"],
                 "candidate_budget": 4, "new_eda_budget": 0, "policies": [
                     plan("custom", "cv32e40p_top", kind="core", objectives=[SETUP, AREA], constraints={"max_area_um2": 52300}),
                     plan("performance", "cv32e40p_top", kind="core", objectives=[SETUP], timing_path_class="register_register")]},
        "dual": {"catalogue": ["D1", "D2", "D3", "D4"], "candidate_budget": 4, "new_eda_budget": 0,
                 "systems": ["independent", "shared-data-mapped"], "policies": [
                     plan("area", "cv32e40p_dual", kind="design"),
                     plan("performance", "cv32e40p_dual", kind="design", objectives=[SETUP]),
                     plan("pareto", "cv32e40p_dual", kind="design", objectives=[SETUP, AREA])]},
        "post_route": {"catalogue": ["S1"], "candidate_budget": 1, "new_eda_budget": 0, "policies": [
                           plan("power", "cv32e40p_top", kind="core", stage="post_route"),
                           plan("balanced", "cv32e40p_top", kind="core", stage="post_route", weights={AREA: 1, POWER: 1})]},
        "fixture": {"catalogue": ["shared", "instance_specific"], "candidate_budget": 2, "new_eda_budget": 0,
                    "policies": [plan("area", "compare_array", kind="design"),
                                 plan("pareto", "compare_array", kind="design")]},
        "live": {"catalogue": ["c01"], "candidate_budget": 2, "new_eda_budget": 1,
                 "policies": [plan("performance", DECODER, timing_path_class="input_output", constraints=common)]},
    }
    sources = [E08 / "comparison.json", E10 / "comparison.json", E11 / "independent/comparison.json",
               E11 / "shared-data-mapped/comparison.json", E12 / "artifact-integrity-audit.json",
               E13 / "artifact-integrity-audit.json"]
    out.mkdir(parents=True, exist_ok=True)
    path = out / "objective-constraint.json"
    if path.exists():
        raise ValueError("Objective registrations are immutable")
    save_json(path, {"utc": datetime.now(timezone.utc).isoformat(), "schema_version": 1, "cases": cases,
                     "source_receipts": {str(path.relative_to(PROJECT)): sha256(path) for path in sources},
                     "source_revalidation": "Check original binds, path/STA scope, source snapshots and recipe before ranking."})


def sealed_json(path, expected):
    if sha256(path) != expected:
        raise ValueError(f"First hash differs: {path}")
    return read(path)


def verified_mapped(run_path, labels, scope):
    run = read(run_path)
    variants = {trial["name"]: trial for trial in run["trials"]}
    rows = []
    count = 0
    context = variants["reference"]["technology_measurement"]["context_sha256"]
    for name, variant in labels:
        trial = variants[variant]
        measured = trial["technology_measurement"]
        formal = measured["postmap_verification"]
        assert measured["status"] == formal["status"] == measured["artifact_binding"]["status"] == "PASS"
        assert formal["inputs_unchanged"] and measured["context_sha256"] == context
        ledger = formal["artifact_sha256"]
        verify_bound_inputs(run_path.parent, ledger)
        snapshot = trial.get("snapshot", trial["source_manifest"]["snapshot"] if "snapshot" in trial["source_manifest"] else None)
        verify_bound_inputs(run_path.parent / snapshot, trial["source_manifest"]["file_sha256"])
        count += len(ledger) + len(trial["source_manifest"]["file_sha256"])
        eqy = trial.get("equivalence", {})
        if variant != "reference":
            assert eqy["status"] == "PASS" and (Path(eqy["workdir"]) / "PASS").is_file()
        rows.append(Observation(name, measured["metrics"], "mapped", context, scope, "all", "PASS", formal["status"],
                                measured["artifact_binding"]["status"], measured["status"], recipe_feasible=measured["feasible"]))
    return rows, count


def decoder(config):
    design = E08 / "compressed_decoder"
    summary = read(E08 / "comparison.json")
    registration = sealed_json(E08 / "pre-registration.json", summary["pre_registration_sha256"])
    sealed_json(E08 / "ranking-lock.json", summary["ranking_lock_sha256"])
    listed = sealed_json(design / "candidate-catalog.json", registration["catalogs"]["compressed_decoder"]["sha256"])
    arm = summary["modules"]["compressed_decoder"]["arms"]["exhaustive"]
    assert arm["scheduled"] == config["catalogue"]
    path = Path(arm["result_path"])
    native = sealed_json(path, arm["result_sha256"])
    assert native["reference"]["digest"] == listed["reference_sha256"]
    assert native["measurement_context"] == arm["measurement_context"]
    expectation = {row["id"]: row["target_sha256"] for row in listed["candidates"]}
    labels = [("reference", "reference")] + [(row["id"], row["candidate"]) for row in arm["rows"]]
    for (name, _), trial in zip(labels[1:], native["trials"][1:], strict=True):
        assert trial["source_manifest"]["file_sha256"][DECODER_SOURCE] == expectation[name]
    rows, count = verified_mapped(path, labels, ("module", DECODER))
    return rows, count, path


def core(config):
    record = read(E10 / "comparison.json")
    original = read(E10 / "acceptance.json")["sha256"]
    assert read(E10 / "acceptance.json")["full_rtl_to_mapped"] == "PARTIAL"
    sealed_json(E10 / "comparison.json", original[str((E10 / "comparison.json").relative_to(PROJECT))])
    check_native(E10, read(E10 / "capture/receipt.json"))
    observed = sealed_json(E10 / "timing-provenance.json", record["artifact_sha256"]["timing_provenance"])
    study = sealed_json(E10 / "pilot-v2/study.json", record["artifact_sha256"]["study"])
    ref = ARTIFACTS / "ec09/20261208-c01-core/technology/reference-v2"
    native = read(ref / "results.json")
    baselines = native["sta"]["input_sha256"]
    verify_bound_inputs(ref, baselines)
    assert native["mapping"]["area"][AREA] == record["baseline"]["area_um2"]
    timing_receipt = read(E10 / "mapped/receipt.json")
    verify_bound_inputs(E10 / "mapped", timing_receipt["output_sha256"])
    expected_context = {key: baselines[key] for key in ("constraints.sdc", "library.lib")}
    pairs = [("reference", reference_timing(observed), record["baseline"]["area_um2"], "PASS", "PARTIAL")]
    count = len(timing_receipt["output_sha256"]) + len(baselines)
    for trial in study["trials"]:
        name = trial["name"]
        assert name in config["catalogue"]
        folder = E10 / "pilot-v2" / name
        assert read(folder / "trial.json") == trial
        native_record = read(folder / "results.json")
        ledger = native_record["sta"]["input_sha256"]
        verify_bound_inputs(folder, ledger | trial["source_reset"]["evidence_sha256"])
        assert all(ledger[key] == digest for key, digest in expected_context.items())
        synthesis = trial["synthesis"]
        proof = trial["core_source_equivalence"]
        assert ledger["netlist.v"] == synthesis["netlist_sha256"]
        timing_path = folder / "timing/receipt.json"
        timing = sealed_json(timing_path, synthesis["timing_sha256"])
        verify_bound_inputs(timing_path.parent, timing["output_sha256"])
        pairs.append((name, summarize_timing(synthesis["timing"]), synthesis["area"][AREA], proof, trial["core_rtl_to_mapped"]))
        count += len(ledger) + len(timing["output_sha256"]) + len(trial["source_reset"]["evidence_sha256"])
    return pairs, count, fingerprint(expected_context)


def dual(system, config):
    source = E11 / system / "comparison.json"
    archive = read(source)
    assert len(archive) == 1 + len(config["catalogue"])
    rows, count = [], 0
    for name in ("D0", *config["catalogue"]):
        value = archive[name]
        m = value["mapped"]
        path = Path(m["report"])
        ledger = m["input_sha256"]
        report = read(path)
        assert report["input_sha256"] == ledger
        verify_bound_inputs(path.parent, ledger)
        rtl = value["equivalence"]
        if "record" in rtl:
            assert read(Path(rtl["record"]))["status"] == rtl["status"]
        rows.append(Observation(name, {AREA: m["area"][AREA], SETUP: m["minimum_slack_ns"]["setup"],
                                               HOLD: m["minimum_slack_ns"]["hold"]}, "mapped",
                                fingerprint({key: ledger[key] for key in ("constraints.sdc", "library.lib")}),
                                ("design", "cv32e40p_dual"), "all", "PASS" if name == "D0" else rtl["status"],
                                m["rtl_to_mapped"], "PASS", m["native_sta"], recipe_feasible=m["minimum_slack_ns"]["hold"] >= 0))
        count += len(ledger)
    return rows, count


def post_route(config):
    integrity = read(E12 / "artifact-integrity-audit.json")
    verify_bound_inputs(E12, integrity["artifact_sha256"])
    source = read(E12 / "comparison.json")["designs"]
    rows, count = [], 0
    for name in ("S0", *config["catalogue"]):
        base = E12 / name
        q = source[name]["post_route"]
        p = read(E12 / "power.json")[name]
        v = sealed_json(E12 / p["path"], p["sha256"])
        assert v == q["power"] and v["power_report_units"] == "W" and v["scope"] == "VECTORLESS_ESTIMATE"
        timing = read(E12 / "timing.json")[name]
        t = sealed_json(E12 / timing["path"], timing["sha256"])
        binding = read(E12 / "formal-binding.json")[name]
        f = sealed_json(E12 / binding["path"], binding["sha256"])
        assert f["status"] == "PASS" and q["binding"]["standard_cell_area_um2"] == f["standard_cell_area_um2"]
        receipt = read(base / "parasitics.json")
        files = receipt["input_sha256"]
        verify_bound_inputs(base, files)
        sdc = (base / "constraints.sdc").read_text()
        clock = re.search(r"^create_clock -name root_clk -period ([0-9.]+)\b", sdc, re.M)
        scope = {key: v[key] for key in ("primary_input_activity", "primary_input_duty", "simulated_annotation", "simulation_activity_source", "scope")}
        assert scope["simulated_annotation"] == 0 and scope["simulation_activity_source"] is None and clock
        profile = {"method": "vectorless", "activity_sha256": fingerprint(scope), "liberty_sha256": files["library.lib"],
                   "voltage_v": v["pvt"]["voltage_v"], "temperature_c": v["pvt"]["temperature_c"], "frequency_mhz": 1000 / float(clock[1])}
        native = t["metrics"]
        values = {AREA: f["standard_cell_area_um2"], POWER: v["native"]["Total"]["total"] * 1000.0,
                  SETUP: native["worst_slack_max"], HOLD: native["worst_slack_min"]}
        rows.append(Observation(name, values, "post_route",
                                fingerprint({key: files[key] for key in ("constraints.sdc", "library.lib", "rcx_patterns.rules")}),
                                ("core", "cv32e40p_top"), "all", "PASS", "PARTIAL", f["status"], t["status"],
                                physical=q["routing"]["drc"], power_profile=profile, recipe_feasible=False))
        count += len(files) + 3
    return rows, count


def check_independent(plan_, rows, result):
    """Check fixed pilot policies by independently scanning the admissible tuples."""
    ready = {}
    for row in rows:
        if row.binding != "PASS" or row.rtl == "FAIL" or row.mapped == "FAIL":
            continue
        if not result["diagnostic"] and (row.rtl != "PASS" or row.mapped != "PASS" or row.measurement != "PASS" or not row.recipe_feasible):
            continue
        for name, bound in plan_.constraints:
            metric, direction = CONSTRAINTS[name]
            measured = row.metrics[metric]
            if (direction == "max" and measured > bound + 1e-9) or (direction == "min" and measured < bound - 1e-9):
                break
        else:
            ready[row.name] = row.metrics
    assert set(ready) == {v["name"] for v in result["observations"] if v["scoreable"]}
    keys = plan_.objectives
    signs = {SETUP: -1, HOLD: -1}
    weights = dict(plan_.weights)
    if weights:
        def raw(values):
            return (sum(weight * (values[key] / rows[0].metrics[key]) for key, weight in weights.items()),)
    else:
        def raw(values):
            return tuple(signs.get(key, 1) * values[key] for key in keys)
    vectors = {name: raw(values) for name, values in ready.items()}
    if plan_.mode == "pareto":
        front = {name for name, point in vectors.items() if not any(all(x <= y for x, y in zip(other, point))
                 and any(y - x > 1e-9 for x, y in zip(other, point)) for other in vectors.values())}
        assert set(result["pareto_front"]) == front
    if not result["diagnostic"] and plan_.mode != "pareto":
        baseline = rows[0].name
        winner = min(vectors, key=lambda name: (vectors[name], name != baseline, name))
        assert result["selected"] == winner
    if vectors:
        assert result["ranking"] and raw(ready[result["ranking"][0]])[0] <= min(v[0] for v in vectors.values()) + 1e-9
    elif result["status"] == "DIAGNOSTIC":
        raise ValueError("A diagnostic rank requires comparable evidence")
    if result["diagnostic"]:
        assert result["selected"] is None
    return {"status": "PASS", "scoreable": len(ready), "enumerated": len(rows), "raw_costs": vectors}


def compare(out):
    locked = read(out / "objective-constraint.json")
    verify_bound_inputs(PROJECT, locked["source_receipts"])
    cases = locked["cases"]
    results, ledger = {}, {}

    def apply(name, scope, rows, diagnostic=False):
        result = decide(scope, rows[0], rows[1:], diagnostic=diagnostic)
        result["independent_scan"] = check_independent(scope, rows, result)
        results.setdefault(name, {})[scope.mode + ("_" + scope.path_class if scope.path_class != "all" else "")] = result

    rows, ledger["EC08_mapped_evidence"], _ = decoder(cases["decoder"])
    for p in cases["decoder"]["policies"]:
        apply("EC08_decoder", ObjectivePlan.parse(p), rows)
    core_rows, ledger["EC10_native_evidence"], identity = core(cases["core"])
    for raw in cases["core"]["policies"]:
        p = ObjectivePlan.parse(raw)
        prefix = "register_register_" if p.path_class == "register_register" else ""
        rows = [Observation(name, {AREA: area, SETUP: stats[prefix + "setup"]["slack_ns"], HOLD: stats[prefix + "hold"]["slack_ns"]},
                            "mapped", identity, ("core", "cv32e40p_top"), p.path_class, rtl, mapped, "PASS", "PASS",
                            recipe_feasible=stats[prefix + "hold"]["slack_ns"] >= 0) for name, stats, area, rtl, mapped in core_rows]
        apply("EC10_core", p, rows, True)
    for system in cases["dual"]["systems"]:
        rows, ledger[f"EC11_{system}"] = dual(system, cases["dual"])
        for p in cases["dual"]["policies"]:
            apply(f"EC11_{system}", ObjectivePlan.parse(p), rows, True)
    rows, ledger["EC12_routed_evidence"] = post_route(cases["post_route"])
    for p in cases["post_route"]["policies"]:
        apply("EC12_post_route", ObjectivePlan.parse(p), rows, True)
    qualified = read(E13 / "artifact-integrity-audit.json")
    verify_bound_inputs(E13, qualified["artifact_sha256"])
    source = Path(read(E13 / "multifile/system-v6/receipt.json")["evaluation"])
    labels = [(name, name) for name in ("reference", *cases["fixture"]["catalogue"])]
    rows, ledger["EC13_mapped_evidence"] = verified_mapped(source, labels, ("design", "compare_array"))
    for p in cases["fixture"]["policies"]:
        apply("EC13_fixture", ObjectivePlan.parse(p), rows)
    save_json(out / "comparison.json", {"status": "PASS", "qualification": "PARTIAL where diagnostic", "eda_evaluations": 0,
                                         "objective_lock_sha256": sha256(out / "objective-constraint.json"), "audited": ledger, "results": results})
    save_json(out / "pareto.json", {name: {mode: {"front": x["pareto_front"], "diagnostic": x["diagnostic"], "selected": x["selected"],
                 "independent_scan": x["independent_scan"]} for mode, x in modes.items() if mode == "pareto"}
                 for name, modes in results.items() if "pareto" in modes})


def prepare_live(out):
    locked = read(out / "objective-constraint.json")["cases"]
    _, _, history = decoder(locked["decoder"])
    native = read(history)
    target = history.parent / native["trials"][1]["snapshot"] / DECODER_SOURCE
    assert locked["live"]["catalogue"] == ["c01"]
    config_path = PROJECT / "configs/cv32e40p_compressed_decoder_rv32imfc.json"
    manifest = read(config_path)
    manifest["reference"]["root"] = str((config_path.parent / manifest["reference"]["root"]).resolve())
    for key in ("technology", "sdc"):
        manifest["measurement"][key] = str((config_path.parent / manifest["measurement"][key]).resolve())
    manifest["candidates"] = [{"name": "c01", "overrides": {DECODER_SOURCE: str(target)}, "expected_equivalence": "PASS"}]
    save_json(out / "decoder-manifest.json", manifest)
    save_json(out / "profiles.json", {"schema_version": 1, "profiles": {
        "decoder": {"manifest": "decoder-manifest.json", "target_file": DECODER_SOURCE, "operations": ["optimize"],
                    "objective_policy": locked["live"]["policies"][0], "max_candidates": 2, "max_eda_evaluations": 1,
                    "timeout_seconds": 60, "candidate_seconds": 20, "allow_objective_override": True}}})
    save_json(out / "live-input-lock.json", {"candidate_sha256": sha256(target), "configuration_sha256": sha256(out / "decoder-manifest.json"),
                                             "profile_sha256": sha256(out / "profiles.json")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("step", choices=("freeze", "compare", "prepare-live"))
    args = parser.parse_args()
    {"freeze": freeze, "compare": compare, "prepare-live": prepare_live}[args.step](args.out.resolve())

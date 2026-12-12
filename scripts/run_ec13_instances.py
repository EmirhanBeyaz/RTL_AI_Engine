"""Validate typed shared and single-instance source edits in a portable hierarchy."""
import argparse
from pathlib import Path
from types import SimpleNamespace

from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_manager import evaluate, fingerprint
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.instance_optimization import inspect_instances, preview, specialize
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.project_export import export_project, portable_identifiers, verify_export
from rtl_engine.rtl_regions import _walk, verify_region_type
from rtl_engine.source_provenance import Sources, _concrete_instances, catalog_instances
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import require_pass, ys
from scripts.run_ec13 import inspect_and_catalog


def bound_hierarchy(folder, top):
    result = read(folder / "inspection-receipt.json")
    raw = read(Path(result["directory"]) / "hierarchy.raw.json")
    catalogue_root = folder / "catalog"
    ast_file = catalogue_root / "regions/reference/slang.json"
    ast = read(ast_file)
    objects = {str(row["addr"]): row for row in _walk(ast) if "addr" in row}
    instance_ast = _concrete_instances(ast, objects)
    by_dotted = {".".join(location): {row["name"]: row.get("value")
                                      for row in body["members"]
                                      if row["kind"] == "Parameter" and not row["isLocal"]}
                 for location, (_, body) in instance_ast.items()}
    if len(by_dotted) != len(instance_ast):
        raise ValueError("Ambiguous generate path")
    prefix = "inputs/reference"
    hashes = read(catalogue_root / prefix / "source_manifest.json")["file_sha256"]
    regions = catalog_instances(ast, top, raw["modules"], Sources(catalogue_root, prefix, hashes), sha256(ast_file))
    catalog = inspect_instances(raw, top, hashes, prefix=prefix + "/", regions={
        "/".join(path): data.get("regions", []) for path, data in regions.items()})
    for path, node in catalog["instances"].items():
        node["parameters"] = by_dotted[path.replace("/", ".")]
        node["parameter_metadata_available"] = True
    return raw, catalog, regions


def instance_bundle(root, candidate_folder):
    multi, leaf = root / "multifile", root / "leaf"
    old_config = read(root / "manifests/multifile.json")
    top = old_config["top"]
    leaf_pool = read(leaf / "pool.json")
    offer = leaf_pool["selected"][0]
    target = read(root / "manifests/leaf.json")["reference"]["files"][0]
    old, catalog, origins = bound_hierarchy(multi, top)
    selected = [path for path, row in catalog["instances"].items() if row["file"] == target]
    operation = "typed_mux"
    if len(selected) < 2 or len({fingerprint(catalog["instances"][path]["parameters"]) for path in selected}) < 2:
        raise ValueError("Missing distinct concrete parameter specializations")
    manifest = {**old_config, "candidates": [{"name": "whole_definition", "expected_equivalence": "PASS",
                                             "overrides": {target: offer["path"]}}]}
    path = candidate_folder / "candidate-manifest.json"
    save_json(path, manifest)
    config = load_config(path)
    from dataclasses import replace
    gate_config = replace(config, reference=config.candidates[0].source_set)
    variant = candidate_folder / "whole-definition"
    variant.mkdir()
    inspect_and_catalog(gate_config, variant, old_config["reference"]["files"][-1])
    new, new_rows, after = bound_hierarchy(variant, top)
    instances = catalog["instances"]
    first = instances[selected[0]]
    facts = {"definition": first["definition"], "base_sha256": first["sha256"],
             "candidate_sha256": sha256(Path(offer["path"])),
             "parameter_sha256": sorted({fingerprint(instances[path]["parameters"]) for path in selected})}
    operations = {operation: facts}
    replacements = {}
    for path in selected:
        item = new_rows["instances"][path]
        key = tuple(path.split("/"))
        assert origins[key]["status"] == after[key]["status"] == "EXACT"
        assert verify_region_type(offer["receipt"], {"regions": item["regions"], "target_sha256": item["sha256"]})
        replacements[path] = {"definition": item["definition"], "parameters": item["parameters"],
                              "source_sha256": item["sha256"], "body": new["modules"][item["elaborated_module"]]}
    save_json(candidate_folder / "instance-catalog.json", {"catalog": catalog, "selected": selected, "operations": operations})
    from rtl_engine.instance_job import reference_context
    bundle = {"schema": catalog["schema"], "reference": old, "catalog": catalog, "operations": operations,
              "variants": {operation: replacements}, "parameters": old_config["parameters"],
              "reference_context_sha256": reference_context(config)}
    return bundle, manifest, target, selected


def materialize(root, candidate_folder):
    bundle, manifest, target, selected = instance_bundle(root, candidate_folder)
    catalog, operations = bundle["catalog"], bundle["operations"]
    operation, = operations
    facts = operations[operation]
    top = catalog["top"]
    [first_lane, *_] = selected
    design_scope = {"kind": "entire-design", "id": top}
    specific_scope = {"kind": "single-instance", "id": first_lane}
    definition_scope = {"kind": "module-definition", "id": facts["definition"]}
    requests = {"shared": {"policy": "shared", "scope": design_scope,
                           "edits": [{"operation": operation, "scope": definition_scope, "policy": "shared"}]},
                "instance_specific": {"policy": "instance-specific", "scope": design_scope,
                                      "edits": [{"operation": operation, "scope": specific_scope, "policy": "instance-specific"}]}}
    impacts = {}
    for policy, request in requests.items():
        native, impact = specialize(bundle["reference"], catalog, operations, bundle["variants"], request)
        folder = candidate_folder / policy
        folder.mkdir()
        save_json(folder / "specialized-native.json", native)
        portable, identifiers = portable_identifiers(native, top)
        save_json(folder / "export-identifiers.json", identifiers)
        save_json(folder / "specialized.json", portable)
        require_pass(ys(EDARunner(SimpleNamespace(timeout_seconds=25), folder), "export",
                        f"read_json specialized.json\nhierarchy -check -top {top}\ncheck -assert\ntechmap\nsplitnets\nopt_clean -purge\nwrite_verilog -noattr specialized.v\n"))
        impacts[policy] = impact
    try:
        preview(catalog, operations, {"policy": "shared", "scope": specific_scope,
                                       "edits": [{"operation": operation, "scope": specific_scope, "policy": "shared"}]})
    except ValueError as error:
        impacts["negative_shared_scope"] = {"status": "PASS", "reason": str(error)}
    else:
        raise ValueError("Shared definition escaped declared scope")
    save_json(candidate_folder / "change-impact.json", impacts)
    return requests, manifest, target


def run(root, tag="system"):
    folder = root / "multifile" / tag
    folder.mkdir()
    requests, manifest, target = materialize(root, folder)
    cfg = {**manifest, "parameters": {}, "name": "ec13_multifile_scope"}
    bad = folder / "negative" / target
    bad.parent.mkdir(parents=True)
    baseline = (Path(cfg["reference"]["root"]) / target).read_text()
    bad.write_text(baseline.replace("data_i < ZERO", "$unsigned(data_i) < $unsigned(ZERO)", 1))
    cfg["candidates"] = [{"name": policy, "expected_equivalence": "PASS",
                          "source_set": {"root": str(folder / policy), "files": ["specialized.v"]}}
                         for policy in requests]
    path = folder / "evaluate.json"
    save_json(path, cfg)
    config = load_config(path)
    report = evaluate(config, ExperimentStore(PROJECT / "artifacts/experiments/index.sqlite3"), folder / "evaluation")
    from rtl_engine.configuration import overridden_sources
    result_folder = folder / "negative-formal"
    result_folder.mkdir()
    runner = EDARunner(config, result_folder)
    ref = create_snapshot(config.reference, result_folder, "reference")
    negative_snapshot = create_snapshot(overridden_sources(config.reference, {target: str(bad)}, folder),
                                         result_folder, "incorrect_signedness")
    candidate_analysis = runner.analyze("incorrect_signedness", negative_snapshot)
    ports = candidate_analysis["ports"]
    proof = runner.equivalent("incorrect_signedness", ref, negative_snapshot, top_ports=ports)
    replay = runner.replay("incorrect_signedness", ref, negative_snapshot, ports, proof) if proof["status"] == "FAIL" else {}
    unsliced = {}
    if replay.get("status") != "PASS":
        top = config.top
        ports_in = [name for name, item in ports.items() if item["direction"] == "input"]
        recipe = runner.read_source(ref) + f"prep -top {top} -flatten\nrename {top} gold\ndesign -stash reference\n"
        recipe += runner.read_source(negative_snapshot) + f"prep -top {top} -flatten\nrename {top} gate\n"
        recipe += "design -copy-from reference gold\nmiter -equiv -flatten gold gate trial_miter\n"
        recipe += "hierarchy -check -top trial_miter\ncd trial_miter\n"
        recipe += "".join(f"rename in_{name} __pi_{name}\n" for name in ports_in)
        recipe += "sat -set-def-inputs -prove trigger 0 -show-inputs -dump_vcd unsliced.vcd\n"
        command = ys(runner, "unsliced", recipe)
        log = (result_folder / "unsliced.log").read_text()
        if command["status"] == "PASS" and "model found: FAIL" in log:
            unsliced = runner.replay("incorrect_signedness", ref, negative_snapshot, ports,
                                     {"workdir": str(result_folder), "counterexamples": ["unsliced.vcd"]})
        else:
            unsliced = {"status": "UNKNOWN", "reason": "Missing complete top-level SAT counterexample"}
        unsliced["command"] = command
    save_json(folder / "negative-replay.json", {"native": proof, "partition_replay": replay, "unsliced_replay": unsliced,
                  "status": "PASS" if "PASS" in {replay.get("status"), unsliced.get("status")} else "UNKNOWN"})
    exports = {}
    for item in config.candidates[:2]:
        source = item.source_set
        export_project(config, source, folder / ("export-" + item.name))
        exports[item.name] = verify_export(folder / ("export-" + item.name), folder / ("reimport-" + item.name))
    export_project(config, config.reference, folder / "export-reference")
    exports["reference"] = verify_export(folder / "export-reference", folder / "reimport-reference")
    save_json(folder / "receipt.json", {"evaluation": report["result_path"], "export": exports,
                                        "parameter_scope": "Source TOP defaults WIDTH=8, equal to initial locked WIDTH; specialized RTL fixed."})
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--tag", default="system")
    args = p.parse_args()
    print(run(args.root.resolve(),args.tag)["status"])

"""Source-bound structural evidence and a deterministic module evaluation plan."""
import json
from pathlib import Path

from .configuration import relative_path
from .execution import sha256
from .experiment_manager import fingerprint


def _reference(directory, path):
    path = Path(path).resolve(strict=True)
    return {"path": path.relative_to(directory).as_posix(), "sha256": sha256(path)}


def bind_artifacts(directory, paths, sealed):
    evidence = {name: _reference(directory, path) for name, path in paths.items()}
    for item in evidence.values():
        path = str(directory / item["path"])
        if sealed.setdefault(path, item["sha256"]) != item["sha256"]:
            raise ValueError("First-bound structural evidence changed")
    return evidence


def _definition_files(location, snapshot):
    prefix = snapshot.prefix + "/"
    paths = {part.partition(":")[0] for part in (location or "").split("|")}
    return sorted(path[len(prefix):] for path in paths
                  if path.startswith(prefix) and path[len(prefix):] in snapshot.file_hashes)


def write_record(directory, filename, record, sealed):
    path = directory / filename
    with path.open("x", encoding="utf-8") as output:
        json.dump(record, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")
    return bind_artifacts(directory, {"record": path}, sealed)["record"]


def capture_knowledge(runner, snapshot, hierarchy_path, recipe_path, command, yosys_info, sealed):
    """Capture facts from this invocation's successful, hierarchy-preserving elaboration."""
    if command["status"] != "PASS" or yosys_info["status"] != "PASS":
        raise ValueError("Structural knowledge requires successful elaboration")
    directory = runner.directory.resolve()
    graph_path = Path(hierarchy_path)
    evidence_paths = {
        "source_manifest": directory / snapshot.prefix / "source_manifest.json",
        "hierarchy": graph_path,
        "yosys_json": graph_path.with_name("hierarchy.raw.json"),
        "elaboration_recipe": recipe_path,
        "elaboration_log": command["log"],
        "yosys_version": yosys_info["log"],
    }
    evidence = bind_artifacts(directory, evidence_paths, sealed)
    graph = json.loads(graph_path.read_text())
    identity = {"source_sha256": snapshot.digest, "top": runner.config.top,
                "frontend": runner.config.frontend, "parameters": dict(runner.config.parameters)}
    if (graph["top"] != identity["top"] or graph["configured_top_parameters"] != identity["parameters"]
            or json.loads(evidence_paths["source_manifest"].read_text()) != snapshot.as_dict()):
        raise ValueError("Structural evidence does not match its source or elaboration context")
    modules = {m["elaborated_name"]: {"definition_files": _definition_files(m["source"], snapshot),
                                      "cell_count": m["cell_count"]} for m in graph["modules"]}
    parents = {edge["child"]: edge["parent"] for edge in graph["edges"]}
    instances = {n["instance_path"]: {
        "module": n["elaborated_module"], "parent": parents.get(n["instance_path"]),
        "ports": n["ports"], "parameters": n["parameters"],
    } for n in graph["instances"]}
    return {"schema_version": 1, "kind": "hardware_knowledge", "context_sha256": fingerprint(identity),
            "context": identity, "evidence": evidence, "sources": snapshot.as_dict(),
            "tool": {"name": "yosys", "version": yosys_info["version"]},
            "modules": modules, "instances": instances,
            "coverage": {"structure": "OBSERVED", "source_configuration": "DECLARED",
                         "protocols": "NOT_RUN", "clock_reset_domains": "NOT_RUN",
                         "license_verification": "NOT_RUN", "whole_design_equivalence": "NOT_RUN"}}


def build_plan(knowledge, target_file, *, policy=None, limits=None, constraints=None, baseline=None, evidence=None):
    """Resolve definition sites even when several instances use the same logical file."""
    target_file = relative_path(target_file, "analysis target")
    if target_file not in knowledge["sources"]["files"]:
        raise ValueError("Analysis target must be a compiled source file")
    targets = [path for path, instance in knowledge["instances"].items()
               if target_file in knowledge["modules"][instance["module"]]["definition_files"]]
    stages = {"lint": "NOT_RUN", "interface": "NOT_RUN", "rtl_equivalence": "NOT_RUN",
              "synthesis": "NOT_RUN", "mapped_equivalence": "NOT_RUN", "area_timing": "NOT_RUN"}
    return {"schema_version": 1, "kind": "module_analysis_plan",
            "status": "READY" if baseline is not None else "INSPECTION_ONLY",
            "context_sha256": knowledge["context_sha256"], "knowledge": evidence,
            "target_file": target_file, "definition_instances": sorted(targets),
            "definition_status": "OBSERVED" if targets else "UNRESOLVED",
            "scope": "combinational_module" if baseline is not None else "structural_inspection",
            "target_interfaces": {path: knowledge["instances"][path]["ports"] for path in sorted(targets)},
            "top_parameters": knowledge["context"]["parameters"],
            "policy": policy, "limits": limits, "measurement_constraints": constraints,
            "baseline": baseline, "candidate_checks": stages}

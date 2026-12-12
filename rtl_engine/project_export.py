"""Portable export of an immutable RTL source set and its elaboration manifest."""
from copy import deepcopy
import json
from pathlib import Path
import re

from .configuration import load_config
from .eda_runner import EDARunner
from .execution import save_json, sha256
from .source_snapshot import create_snapshot


def export_project(config, source_set, destination):
    """Export sources into a fresh directory with relative paths and a verification ledger."""
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    snapshot = create_snapshot(source_set, destination, "rtl")
    manifest = {
        "schema_version": 2, "name": config.name, "top": config.top,
        "frontend": config.frontend, "parameters": config.parameters, "candidates": [],
        "reference": {"root": snapshot.prefix, "files": list(source_set.files),
                      "dependencies": list(source_set.dependencies), "include_dirs": list(source_set.include_dirs),
                      "defines": source_set.defines, "revision": source_set.revision},
        "limits": {"timeout_seconds": config.timeout_seconds},
    }
    path = destination / "project.json"
    save_json(path, manifest)
    evidence = {"schema_version": 1, "status": "PASS", "snapshot_sha256": snapshot.digest,
                "project_manifest_sha256": sha256(path), "files": snapshot.file_hashes,
                "manifest": path.name, "source_root": snapshot.prefix, "top": config.top,
                "scope": "portable source elaboration and synthesis; proofs stay in the originating experiment"}
    save_json(destination / "export-binding.json", evidence)
    return evidence


def verify_export(destination, output, *, env=None):
    """Re-import only the exported files, independent of the source repository."""
    destination = Path(destination).resolve()
    binding = json.loads((destination / "export-binding.json").read_text())
    path = destination / "project.json"
    if sha256(path) != binding["project_manifest_sha256"]:
        raise ValueError("Export manifest SHA differs")
    config = load_config(path, allow_empty_candidates=True)
    if {member.relative_path: sha256(member.path) for member in config.reference.members} != binding["files"]:
        raise ValueError("Export source SHA or member inventory differs")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    snapshot = create_snapshot(config.reference, output, "reference")
    if snapshot.digest != binding["snapshot_sha256"]:
        raise ValueError("Export snapshot digest differs")
    job = EDARunner(config, output, env=env)
    script = output / "elaborate.ys"
    script.write_text(job.read_source(snapshot) + f"hierarchy -check -top {config.top}\nproc\ncheck -assert\nwrite_json elaborated.json\n")
    elaboration = job.command(["yosys", "-Q", "-T", "-s", script.name], "elaborate.log", measure_resources=True)
    parameters = job.check_top_parameters(snapshot) if elaboration["status"] == "PASS" else {"status": "NOT_RUN"}
    qualified = elaboration["status"] == "PASS" and parameters["status"] in {"PASS", "NOT_RUN"}
    synthesis = job.synthesize("reference", snapshot) if qualified else {"status": "NOT_RUN"}
    result = {"status": "PASS" if elaboration["status"] == synthesis["status"] == "PASS" else "ERROR",
              "elaboration": elaboration, "parameter_binding": parameters, "synthesis": synthesis, "snapshot_sha256": snapshot.digest,
              "inputs_unchanged": snapshot.unchanged(output)}
    if not result["inputs_unchanged"]:
        result["status"] = "ERROR"
    save_json(output / "results.json", result)
    return result


def portable_identifiers(design, top):
    """Use simple identifiers for exported hierarchy while preserving native connectivity."""
    from .experiment_manager import fingerprint

    def names(values, prefix):
        mapping = {}
        for name in values:
            safe = name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else prefix + fingerprint(name)[:24]
            if safe != name and (safe in values or safe in mapping.values()):
                raise ValueError("Portable RTL identifier collision")
            mapping[name] = safe
        return mapping

    modules = design["modules"]
    module_names = names(modules, "rtl_export_module_")
    if module_names[top] != top:
        raise ValueError("Portable RTL requires a simple top identifier")
    output, hierarchy_cells = {}, {}
    for name, module in modules.items():
        copy = deepcopy(module)
        # Library primitives keep their native type. Only names of instances and user modules change.
        cell_names = names(module["cells"], "rtl_export_cell_")
        copy["cells"] = {cell_names[key]: {**cell, "type": module_names.get(cell["type"], cell["type"])}
                         for key, cell in module["cells"].items()}
        output[module_names[name]] = copy
        hierarchy_cells[name] = {key: value for key, value in cell_names.items() if key != value}
    return {**design, "modules": output}, {"modules": module_names, "renamed_cells": hierarchy_cells}

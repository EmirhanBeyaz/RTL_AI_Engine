import json
from dataclasses import replace

import pytest

from rtl_engine.configuration import load_config
from rtl_engine.design_inspection import inspect_design
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json
from rtl_engine.project_export import export_project, verify_export
from rtl_engine.rtl_regions import _walk
from rtl_engine.sequential_contract import load_sequential_config, validate_design
from rtl_engine.sequential_results import classify_sby
from rtl_engine.source_provenance import _concrete_instances
from scripts.run_ec13 import inspect_and_catalog


def manifest(path, *, leaf=False):
    data = {"schema_version": 2, "name": "portable", "top": "compare_lane" if leaf else "compare_array",
            "frontend": "slang", "parameters": {"WIDTH": 8}, "candidates": [],
            "reference": {"root": str(PROJECT / "benchmarks/ec13_multifile"),
                          "files": ["rtl/compare_lane.sv"] + ([] if leaf else ["rtl/compare_array.sv"]),
                          "dependencies": ["include/compare_mode.svh"], "include_dirs": ["include"],
                          "defines": {"ENABLE_EC13_MUX": None}}}
    save_json(path, data)
    return load_config(path, allow_empty_candidates=True)


def test_portable_source_export_reimports_frozen_bundle(tmp_path):
    config = manifest(tmp_path / "manifest.json")
    export = tmp_path / "export"
    evidence = export_project(config, config.reference, export)
    reimport = verify_export(export, tmp_path / "readback")
    assert reimport["snapshot_sha256"] == evidence["snapshot_sha256"]
    assert reimport["parameter_binding"]["applied"] == {"WIDTH": "8"}
    invalid = inspect_design(replace(config, parameters={"NOT_A_PARAMETER": 8}), tmp_path / "unapplied")
    assert invalid["elaboration"]["status"] == "PASS" and invalid["status"] == "ERROR"
    assert invalid["reason"] == "Unapplied top parameter overrides: NOT_A_PARAMETER"
    assert (tmp_path / "readback/results.json").is_file()
    with pytest.raises(FileExistsError):
        export_project(config, config.reference, export)


@pytest.mark.parametrize("fault", ["stale-hash", "missing-header"])
def test_export_refuses_replaced_or_missing_dependency(tmp_path, fault):
    config = manifest(tmp_path / "manifest.json")
    export = tmp_path / "export"
    export_project(config, config.reference, export)
    dependency = export / "inputs/rtl/include/compare_mode.svh"
    if fault == "stale-hash":
        dependency.write_text(dependency.read_text() + "// mismatch\n")
    else:
        dependency.unlink()
    with pytest.raises(ValueError):
        verify_export(export, tmp_path / "readback")


def test_slang_binds_signed_ports_and_distinct_generate_paths(tmp_path):
    leaf = manifest(tmp_path / "leaf.json", leaf=True)
    child = tmp_path / "leaf"
    child.mkdir()
    inspect_and_catalog(leaf, child, "rtl/compare_lane.sv")
    regions = json.loads((child / "catalog.json").read_text())
    assert regions["slang_port_types"]["data_i"] == {"width": 8, "signed": True}
    config = manifest(tmp_path / "array.json")
    root = tmp_path / "array"
    root.mkdir()
    inspect_and_catalog(config, root, "rtl/compare_array.sv")
    ast = json.loads((root / "catalog/regions/reference/slang.json").read_text())
    declarations = {str(node["addr"]): node for node in _walk(ast) if "addr" in node}
    paths = _concrete_instances(ast, declarations)
    assert ("compare_array", "lanes[0]", "u_lane") in paths
    assert ("compare_array", "lanes[1]", "u_lane") in paths


def test_explicit_initialization_policy_preserves_legacy_default(tmp_path):
    base = PROJECT / "configs/sequential_counter_ppa_validation.json"
    config = load_sequential_config(base)
    data = {"modules": {"top": {"ports": {
        "clk_i": {"direction": "input", "bits": [2]},
        "rst_ni": {"direction": "input", "bits": [3]},
        "count_o": {"direction": "output", "bits": [4]}},
        "netnames": {"count_o": {"bits": [4], "attributes": {"init": "0"}}},
        "cells": {"state": {"type": "$dff", "parameters": {"CLK_POLARITY": "1"},
                             "connections": {"CLK": [2], "D": [3], "Q": [4]}}}}}}
    with pytest.raises(ValueError, match="initialized DUT state"):
        validate_design(data, "top", config.proof_context)
    assert validate_design(data, "top", {**config.proof_context,
                                        "initial_state": "declared_or_unconstrained"})[1] == 1


def test_pdr_requires_native_invariant_and_is_not_temporal_induction(tmp_path):
    (tmp_path / "engine_0").mkdir()
    (tmp_path / "status").write_text("PASS 0 1\n")
    assert classify_sby(tmp_path, 0, engine="abc pdr")["status"] == "UNKNOWN"
    (tmp_path / "engine_0/logfile.txt").write_text("Property proved. Time = 2.46 sec\n")
    (tmp_path / "logfile.txt").write_text("engine_0 (abc pdr) returned PASS\n")
    result = classify_sby(tmp_path, 0, engine="abc pdr")
    assert result["status"] == "PASS" and result["pdr_invariant_proved"]
    assert not result["basecase_passed"] and not result["induction_passed"]
    assert classify_sby(tmp_path, 0)["status"] == "UNKNOWN"

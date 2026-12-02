"""Exercise source-bound plans with genuine Yosys hierarchy and negative controls."""
from dataclasses import replace
import json
from pathlib import Path

import pytest

from rtl_engine.configuration import load_config
from rtl_engine.design_inspection import inspect_design
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import sha256
from rtl_engine.hardware_knowledge import bind_artifacts


@pytest.fixture
def config():
    return load_config(PROJECT / "configs/hierarchical_datapath_validation.json")


def read_bound(directory, binding):
    path = Path(directory) / binding["path"]
    assert sha256(path) == binding["sha256"]
    return json.loads(path.read_text())


def test_real_hierarchy_distinguishes_instances_and_target_interface(config, tmp_path):
    result = inspect_design(config, tmp_path, target_file="rtl/bitwise_unit.sv")
    assert result["status"] == "PASS"
    assert result["proof"] == result["measurement"] == "NOT_RUN"
    knowledge = read_bound(result["directory"], result["hardware_knowledge"])
    plan = read_bound(result["directory"], result["analysis_plan"])
    assert knowledge["tool"]["version"].startswith("Yosys ")
    for binding in knowledge["evidence"].values():
        assert sha256(Path(result["directory"]) / binding["path"]) == binding["sha256"]
    assert knowledge["sources"]["files"] == list(config.reference.files)
    assert knowledge["sources"]["dependencies"] == ["include/datapath_options.svh"]
    assert knowledge["sources"]["declared_revision"] == "local-validation-v1"
    assert plan["knowledge"] == result["hardware_knowledge"]
    paths = plan["definition_instances"]
    assert paths == [f"datapath_top/lanes[{i}].u_stage/u_bitwise" for i in range(2)]
    for path in paths:
        assert knowledge["instances"][path]["parent"] == path.rsplit("/", 1)[0]
        assert plan["target_interfaces"][path]["y"]["width"] == 8
    assert knowledge["instances"][config.top]["ports"]["y"]["width"] == 16
    assert plan["status"] == "INSPECTION_ONLY" and plan["baseline"] is None
    assert set(plan["candidate_checks"].values()) == {"NOT_RUN"}


def test_context_tracks_parameters_even_when_source_bytes_match(config, tmp_path):
    first = inspect_design(config, tmp_path)
    second = inspect_design(replace(config, parameters={"WIDTH": 4}), tmp_path)
    baseline = read_bound(first["directory"], first["hardware_knowledge"])
    other = read_bound(second["directory"], second["hardware_knowledge"])
    assert baseline["sources"]["digest"] == other["sources"]["digest"]
    assert baseline["context_sha256"] != other["context_sha256"]
    assert other["instances"][config.top]["ports"]["y"]["width"] == 8


def test_compiled_package_without_module_site_stays_unresolved(config, tmp_path):
    result = inspect_design(config, tmp_path, target_file="rtl/datapath_pkg.sv")
    assert result["status"] == "PASS"
    plan = read_bound(result["directory"], result["analysis_plan"])
    assert plan["definition_status"] == "UNRESOLVED" and plan["target_interfaces"] == {}


def test_target_header_is_not_a_compiled_module(config, tmp_path):
    with pytest.raises(ValueError, match="compiled source file"):
        inspect_design(config, tmp_path, target_file="include/datapath_options.svh")
    assert not list(tmp_path.iterdir())


def test_missing_yosys_never_produces_a_knowledge_record(config, tmp_path):
    result = inspect_design(config, tmp_path, env={"PATH": str(tmp_path)})
    assert result["status"] == "ERROR"
    assert result["elaboration"]["status"] == "ERROR"
    assert "hardware_knowledge" not in result and "analysis_plan" not in result


def test_sealed_evidence_cannot_be_rebound(tmp_path):
    file = tmp_path / "hierarchy.json"
    file.write_text("{}")
    sealed = {}
    binding = bind_artifacts(tmp_path, {"hierarchy": file}, sealed)["hierarchy"]
    file.write_text('{"forged": true}')
    with pytest.raises(ValueError, match="First-bound structural evidence changed"):
        bind_artifacts(tmp_path, {"hierarchy": file}, sealed)
    assert sealed[str(file)] == binding["sha256"]

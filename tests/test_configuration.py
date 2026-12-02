import json
from pathlib import Path

import pytest

from rtl_engine.configuration import load_config

PROJECT = Path(__file__).resolve().parents[1]


def manifest(tmp_path, **changes):
    source = tmp_path / "design.sv"
    source.write_text("module demo(input a, output y); assign y=a; endmodule\n")
    data = {"schema_version": 1, "name": "example", "top": "demo", "reference": "design.sv",
            "candidates": [{"name": "candidate", "path": "design.sv"}]}
    data.update(changes)
    path = tmp_path / "experiment.json"
    path.write_text(json.dumps(data))
    return path


def test_relative_sources_resolve_from_manifest_not_working_directory(tmp_path, monkeypatch):
    path = manifest(tmp_path)
    monkeypatch.chdir(PROJECT)
    assert load_config(path).reference.members[0].path == tmp_path / "design.sv"


@pytest.mark.parametrize("top", ["demo; shell x", "demo\nread_verilog /tmp/x", "../demo", "\\escaped"])
def test_command_like_top_is_rejected(tmp_path, top):
    with pytest.raises(ValueError):
        load_config(manifest(tmp_path, top=top))


def test_unknown_executable_field_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="unsupported fields"):
        load_config(manifest(tmp_path, command="arbitrary command"))


@pytest.mark.parametrize("value", [0, -1, True, float("nan"), float("inf"), 3601])
def test_invalid_time_limits_are_rejected(tmp_path, value):
    with pytest.raises(ValueError):
        load_config(manifest(tmp_path, limits={"timeout_seconds": value}))


def test_duplicate_candidate_names_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="Duplicate"):
        load_config(manifest(tmp_path, candidates=[{"name": "same", "path": "design.sv"}] * 2))


def test_missing_source_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="does not exist"):
        load_config(manifest(tmp_path, reference="missing.sv"))


def test_only_supported_design_kind_is_accepted(tmp_path):
    with pytest.raises(ValueError, match="combinational"):
        load_config(manifest(tmp_path, design_kind="sequential"))


def test_parameter_boolean_is_not_an_integer_override(tmp_path):
    with pytest.raises(ValueError, match="integer parameter"):
        load_config(manifest(tmp_path, parameters={"WIDTH": True}))


def test_packaged_parameterized_manifest():
    config = load_config(PROJECT / "configs/mux8_validation.json")
    assert config.top == "mux2" and config.parameters == {"WIDTH": 8}

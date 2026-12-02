"""Manifest v2 closure, safe overrides, and complete source provenance."""
import json
from pathlib import Path

import pytest

from rtl_engine.configuration import load_config
from rtl_engine.source_snapshot import create_snapshot


def manifest_v2(tmp_path):
    root = tmp_path / "project"
    (root / "rtl").mkdir(parents=True)
    (root / "include").mkdir()
    (root / "rtl/top.sv").write_text('`include "options.svh"\nmodule top(input a, output y); assign y=a; endmodule\n')
    (root / "rtl/leaf.sv").write_text('module leaf(input a, output y); assign y=a; endmodule\n')
    (root / "include/options.svh").write_text('`define WIDTH 8\n')
    (tmp_path / "alternative.sv").write_text('`include "options.svh"\nmodule top(input a, output y); assign y=~a; endmodule\n')
    data = {"schema_version": 2, "name": "project", "top": "top",
            "reference": {"root": "project", "files": ["rtl/leaf.sv", "rtl/top.sv"],
                          "dependencies": ["include/options.svh"], "include_dirs": ["include"],
                          "defines": {"FEATURE": 1}, "revision": "test-v1"},
            "candidates": [{"name": "alternative", "overrides": {"rtl/top.sv": "alternative.sv"}}]}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data))
    return path, data


def write_config(path, data):
    path.write_text(json.dumps(data))
    return load_config(path)


def test_v2_preserves_order_and_unchanged_dependencies(tmp_path):
    path, _ = manifest_v2(tmp_path)
    config = load_config(path)
    assert config.reference.files == ("rtl/leaf.sv", "rtl/top.sv")
    run = tmp_path / "run"
    ref = create_snapshot(config.reference, run, "reference")
    candidate = create_snapshot(config.candidates[0].source_set, run, "alternative")
    changed = [name for name in ref.file_hashes if ref.file_hashes[name] != candidate.file_hashes[name]]
    assert changed == ["rtl/top.sv"]
    assert ref.unchanged(run) and candidate.unchanged(run)
    assert (run / candidate.prefix / "include/options.svh").is_file()


def test_dependency_changes_affect_source_set_identity(tmp_path):
    path, _ = manifest_v2(tmp_path)
    first = create_snapshot(load_config(path).reference, tmp_path / "run1", "reference")
    (tmp_path / "project/include/options.svh").write_text('`define WIDTH 16\n')
    assert not first.unchanged(tmp_path / "run1")
    second = create_snapshot(load_config(path).reference, tmp_path / "run2", "reference")
    assert first.digest != second.digest


def test_define_changes_affect_source_set_identity(tmp_path):
    path, data = manifest_v2(tmp_path)
    first = create_snapshot(load_config(path).reference, tmp_path / "run1", "reference")
    data["reference"]["defines"]["FEATURE"] = 0
    second = create_snapshot(write_config(path, data).reference, tmp_path / "run2", "reference")
    assert first.file_hashes == second.file_hashes
    assert first.digest != second.digest


def test_compile_order_changes_source_set_identity(tmp_path):
    path, data = manifest_v2(tmp_path)
    first = create_snapshot(load_config(path).reference, tmp_path / "run1", "reference")
    data["reference"]["files"].reverse()
    second = create_snapshot(write_config(path, data).reference, tmp_path / "run2", "reference")
    assert first.file_hashes == second.file_hashes
    assert first.digest != second.digest


def test_existing_but_undeclared_include_is_rejected(tmp_path):
    path, data = manifest_v2(tmp_path)
    data["reference"]["dependencies"] = []
    with pytest.raises(ValueError, match="Undeclared or missing include"):
        write_config(path, data)


def test_missing_declared_dependency_is_rejected(tmp_path):
    path, _ = manifest_v2(tmp_path)
    (tmp_path / "project/include/options.svh").unlink()
    with pytest.raises(ValueError, match="does not exist"):
        load_config(path)


def test_transitive_include_must_also_be_declared(tmp_path):
    path, data = manifest_v2(tmp_path)
    (tmp_path / "project/include/options.svh").write_text('`include "nested.svh"\n')
    (tmp_path / "project/include/nested.svh").write_text('`define WIDTH 8\n')
    with pytest.raises(ValueError, match="nested.svh"):
        load_config(path)
    data["reference"]["dependencies"].append("include/nested.svh")
    assert write_config(path, data).reference.dependencies[-1] == "include/nested.svh"


def test_include_in_comments_is_not_a_dependency(tmp_path):
    path, _ = manifest_v2(tmp_path)
    p = tmp_path / "project/rtl/leaf.sv"
    p.write_text('// `include "comment_only.svh"\n/*\n`include "also_comment.svh"\n*/\n' + p.read_text())
    assert load_config(path).top == "top"


def test_dynamic_include_is_rejected_explicitly(tmp_path):
    path, _ = manifest_v2(tmp_path)
    (tmp_path / "project/include/options.svh").write_text('`include `DYNAMIC_HEADER\n')
    with pytest.raises(ValueError, match="literal quoted include"):
        load_config(path)


@pytest.mark.parametrize("logical", ["../outside.sv", "/tmp/outside.sv", "rtl/top.sv; delete x", "rtl/file name.sv"])
def test_unsafe_snapshot_paths_are_rejected(tmp_path, logical):
    path, data = manifest_v2(tmp_path)
    data["reference"]["files"] = [logical]
    with pytest.raises(ValueError):
        write_config(path, data)


def test_symlink_outside_source_root_is_rejected(tmp_path):
    path, _ = manifest_v2(tmp_path)
    target = tmp_path / "project/rtl/leaf.sv"
    target.unlink()
    target.symlink_to(tmp_path / "alternative.sv")
    with pytest.raises(ValueError, match="symlink escapes"):
        load_config(path)


@pytest.mark.parametrize("value", ["1; read_verilog x", "1\nscript x", True, {"x": 1}])
def test_define_command_and_wrong_types_are_rejected(tmp_path, value):
    path, data = manifest_v2(tmp_path)
    data["reference"]["defines"]["FEATURE"] = value
    with pytest.raises(ValueError, match="Define values"):
        write_config(path, data)


def test_override_cannot_add_undeclared_source(tmp_path):
    path, data = manifest_v2(tmp_path)
    data["candidates"][0]["overrides"] = {"rtl/undeclared.sv": "alternative.sv"}
    with pytest.raises(ValueError, match="not declared"):
        write_config(path, data)


def test_override_must_declare_new_include_dependency(tmp_path):
    path, _ = manifest_v2(tmp_path)
    (tmp_path / "alternative.sv").write_text('`include "not_declared.svh"\nmodule top; endmodule\n')
    with pytest.raises(ValueError, match="not_declared.svh"):
        load_config(path)


def test_complete_candidate_source_set_is_supported(tmp_path):
    path, data = manifest_v2(tmp_path)
    data["candidates"][0].pop("overrides")
    data["candidates"][0]["source_set"] = data["reference"]
    assert write_config(path, data).candidates[0].source_set.files == ("rtl/leaf.sv", "rtl/top.sv")


def test_candidate_cannot_mix_overrides_and_source_set(tmp_path):
    path, data = manifest_v2(tmp_path)
    data["candidates"][0]["source_set"] = data["reference"]
    with pytest.raises(ValueError, match="exactly one"):
        write_config(path, data)


def test_duplicate_source_declarations_are_rejected(tmp_path):
    path, data = manifest_v2(tmp_path)
    data["reference"]["files"].append("rtl/top.sv")
    with pytest.raises(ValueError, match="must be unique"):
        write_config(path, data)

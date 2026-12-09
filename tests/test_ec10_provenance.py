"""Native hierarchy/region controls and fail-closed timing provenance tests."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import sha256
from rtl_engine.source_provenance import (
    Sources, catalog_instances, connect_hierarchy, export_names, join_spans,
    provenance_status, verify_terminal_graph,
)
from rtl_engine.timing_paths import PATH_CLASSES, path_commands, timing_rows, validate_report
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import require_pass, ys


@pytest.fixture(scope="module")
def native_design(tmp_path_factory):
    out = tmp_path_factory.mktemp("ec10_hierarchy")
    src = out / "inputs"
    src.mkdir()
    (src / "logic.svh").write_text("`define BOTH(x,y) ((x)&(y))\n")
    (src / "fixture.sv").write_text('''`include "logic.svh"
module leaf #(parameter W=2) (input [W-1:0] a,b,input p, output [2:0] y);
  assign y[0] = (a[0] & b[0]) | (a[0] & p);
  assign y[1] = (a[0] & b[0]) | (a[0] & p);
  assign y[2] = `BOTH(a[W-1],b[W-1]);
  wire dropped = a[0] ^ b[0];
endmodule
module probe(input [2:0] a,b,input p,output [8:0] y);
  leaf #(.W(2)) left(a[1:0],b[1:0],p,y[2:0]);
  leaf #(.W(2)) right(a[1:0],b[1:0],p,y[5:3]);
  leaf #(.W(3)) wide(a,b,p,y[8:6]);
endmodule
''')
    liberty = PROJECT / ".tools/nangate45/NangateOpenCellLibrary_typical.lib"
    runner = EDARunner(SimpleNamespace(timeout_seconds=45), out)
    args = ["--top", "probe", "-Iinputs", "inputs/fixture.sv"]
    require_pass(runner.command(["slang", "--ast-json", "ast.json", "--ast-json-source-info",
                                 "--ast-json-detailed-types", *args], "slang.log"))
    require_pass(ys(runner, "run", f"""plugin -i slang
read_slang --keep-hierarchy {' '.join(args)}
read_liberty -lib -overwrite {liberty}
synth -top probe -noabc
write_json before.json
abc -liberty {liberty}
write_json hierarchical.json
design -save the_hierarchy
flatten -noscopeinfo
clean
write_json canonical.json
write_verilog -noattr netlist.v
write_verilog -noattr -norename fullnames.v
design -load the_hierarchy
flatten -scopename
clean
write_json scoped.json
design -reset
read_liberty -lib {liberty}
read_verilog netlist.v
write_json short.json
design -reset
read_liberty -lib {liberty}
read_verilog fullnames.v
write_json long.json
"""))
    return out


def native_module(directory, name):
    return read(directory / f"{name}.json")["modules"]["probe"]


def test_exact_flatten_and_paired_export_pin_graph(native_design):
    directory = native_design
    canonical, scoped, shorter, longer = (native_module(directory, name) for name in
        ("canonical", "scoped", "short", "long"))
    hier = read(directory / "hierarchical.json")["modules"]
    projected = connect_hierarchy("probe", scoped, hier)
    flat = {**scoped, "cells": {n: c for n, c in scoped["cells"].items() if c["type"] != "$scopeinfo"}}
    aliases = export_names(canonical, flat, shorter, longer)
    assert len(aliases) == len(projected)
    assert {v[0][-1] for v in projected.values()} == {"left", "right", "wide"}
    assert all(c["type"] != "$scopeinfo" for c in canonical["cells"].values())


def test_wrong_terminal_or_source_is_rejected(native_design):
    module = native_module(native_design, "canonical")
    changed = deepcopy(module)
    changed["ports"]["y"]["bits"][0] = "0"
    with pytest.raises(ValueError, match="constant"):
        verify_terminal_graph(module, changed, {name: name for name in module["cells"]})
    bad = Sources(native_design, "inputs", {"fixture.sv": "0" * 64})
    with pytest.raises(ValueError, match="SHA"):
        bad.resolve("inputs/fixture.sv")
    assert bad.resolve("inputs/../short.json") is None


def test_instance_specialization_macro_scope_and_shared_logic(native_design):
    directory = native_design
    paths = ("fixture.sv", "logic.svh")
    sources = Sources(directory, "inputs", {p: sha256(directory / "inputs" / p) for p in paths})
    hier = read(directory / "hierarchical.json")["modules"]
    catalog = catalog_instances(read(directory / "ast.json"), "probe", hier, sources, "fixture")
    left, right, wide = (catalog["probe", name] for name in ("left", "right", "wide"))
    assert left["status"] == right["status"] == wide["status"] == "EXACT"
    assert left["file"] == right["file"] == wide["file"] == "fixture.sv"
    assert len(hier[left["elaborated_module"]]["ports"]["a"]["bits"]) == 2
    assert len(hier[wide["elaborated_module"]]["ports"]["a"]["bits"]) == 3
    assert left["regions"] and left["regions"][0]["region_id"] != right["regions"][0]["region_id"]
    raw = native_module(directory, "before")
    assert any("left" in name or "right" in name for name in raw["cells"])
    logical = hier[left["elaborated_module"]]
    assert logical["ports"]["y"]["bits"][0] == logical["ports"]["y"]["bits"][1]
    assert not any("dropped" in mark for cell in logical["cells"].values() for mark in cell["attributes"].values())
    assert sources.resolve("inputs/logic.svh")[0] == "logic.svh"
    assert not join_spans(["inputs/logic.svh:1.11-1.20"], left, sources)


def test_mapping_uncertainty_and_generated_cells():
    assert provenance_status([], "abc_boundary_cone") == "UNRESOLVED"
    one = [{"identical_range": True}]
    assert provenance_status(one, "abc_boundary_cone") == "INFERRED"
    assert provenance_status(one * 2, "abc_boundary_cone") == "MULTIPLE"
    assert provenance_status(one, "retained_boundary_cell") == "EXACT"
    assert provenance_status([], "physical", generated=True) == "GENERATED"
    with pytest.raises(ValueError, match="cannot"):
        provenance_status(one, "physical", generated=True)


def test_timing_classes_bounds_and_schema():
    commands = path_commands(5, {"sysclk", "rst"})
    assert all(kind in commands for kind in PATH_CLASSES)
    with pytest.raises(ValueError):
        path_commands(5, {"foo]; exit"})
    row = {"path_type": "max", "source_path": [], "path_group": "cc", "slack": 1e-9,
           "startpoint": "data", "endpoint": "out"}
    data = {"checks": [row, {**row, "endpoint": "near", "slack": 1.05e-9},
                       {**row, "endpoint": "far", "slack": 2e-9}]}
    report = timing_rows(data, "input_output", "setup", 0.1, 3)
    assert [p["criticality"] for p in report["selected"]] == ["CRITICAL", "NEAR_CRITICAL"]
    assert report["potential_truncation"]
    with pytest.raises(ValueError):
        timing_rows(data, "input_output", "hold", 0.1, 3)
    with pytest.raises(ValueError, match="schema"):
        validate_report({"schema_version": 2})

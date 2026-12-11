from copy import deepcopy
import shutil

import pytest

from rtl_engine.eda_runner import tool_environment
from rtl_engine.execution import run_command
from rtl_engine.experiment_manager import fingerprint
from rtl_engine.instance_optimization import inspect_instances, preview, specialize


def fixture_design():
    port = lambda direction, bits: {"direction": direction, "bits": bits}
    leaf = {"attributes": {"src": "leaf.sv:1.8"}, "parameter_default_values": {"WIDTH": "01"},
            "ports": {"i": port("input", [2]), "o": port("output", [2])}, "cells": {}}
    def cell(kind, output):
        return {"type": kind, "parameters": {}, "port_directions": {"i": "input", "o": "output"},
                "connections": {"i": [2], "o": [output]}}
    branch = {"attributes": {"src": "branch.sv:1.8"}, "parameter_default_values": {},
              "ports": {"i": port("input", [2]), "o": port("output", [3])}, "cells": {"g[0].u": cell("leaf", 3)}}
    top = {"attributes": {"src": "top.sv:1.8"}, "ports": {},
           "cells": {"c0": cell("branch", 4), "c1": cell("branch", 5)}}
    design = {"modules": {"top": top, "branch": branch, "leaf": leaf}}
    sources = {"top.sv": "t" * 64, "branch.sv": "b" * 64, "leaf.sv": "a" * 64, "types.svh": "0" * 64}
    leaf0 = "top/c0/g[0].u"
    leaf1 = "top/c1/g[0].u"
    catalog = inspect_instances(design, "top", sources, cores=("top/c0", "top/c1"), groups={"leaves": [leaf0, leaf1]})
    definition = catalog["instances"][leaf0]["definition"]
    operations = {"edit": {"definition": definition, "base_sha256": sources["leaf.sv"], "candidate_sha256": "e" * 64,
                           "parameter_sha256": [fingerprint({"WIDTH": "01"})]}}
    alternative = deepcopy(leaf)
    alternative["ports"]["o"]["bits"] = ["0"]
    variants = {"edit": {path: {"source_sha256": "e" * 64, "parameters": {"WIDTH": "01"},
                              "definition": definition, "body": alternative} for path in (leaf0, leaf1)}}
    def request(mode, kind, key):
        return {"policy": mode, "scope": {"kind": "entire-design", "id": "top"},
                "edits": [{"operation": "edit", "policy": mode, "scope": {"kind": kind, "id": key}}]}
    return design, catalog, operations, variants, request, leaf0, leaf1


@pytest.mark.parametrize("kind", ["selected-core", "single-instance", "instance-group"])
def test_selective_native_specialization(kind):
    design, catalog, operations, variants, request, leaf0, leaf1 = fixture_design()
    catalog["groups"]["leaf0"] = [leaf0]
    key = {"selected-core": "top/c0", "single-instance": leaf0, "instance-group": "leaf0"}[kind]
    modified, plan = specialize(design, catalog, operations, variants, request("instance-specific", kind, key))
    assert set(plan["direct"]) == {leaf0}
    assert leaf1 in plan["protected"]
    assert modified["modules"]["leaf"] == design["modules"]["leaf"]
    assert modified["modules"]["branch"] == design["modules"]["branch"]
    assert modified["modules"]["top"]["cells"]["c1"] == design["modules"]["top"]["cells"]["c1"]
    assert modified["modules"]["top"]["cells"]["c0"]["type"].startswith("rtl_specialized_")
    assert plan["indirect"] == ["top", "top/c0"]


def test_shared_and_direct_scope():
    _, catalog, ops, _, request, leaf0, leaf1 = fixture_design()
    result = preview(catalog, ops, request("shared", "module-definition", ops["edit"]["definition"]))
    assert set(result["direct"]) == {leaf0, leaf1}
    with pytest.raises(ValueError, match="INSTANCE_IMPACT_OUTSIDE_SCOPE"):
        preview(catalog, ops, request("shared", "selected-core", "top/c0"))


@pytest.mark.parametrize("fault, message", [
    ("wrong-target", "UNKNOWN_INSTANCE_SCOPE"),
    ("leak", "INSTANCE_IMPACT_OUTSIDE_SCOPE"),
    ("parameter", "INCOMPATIBLE_INSTANCE_PARAMETERS"),
    ("sha", "STALE_INSTANCE_SOURCE"),
    ("stale-native", "STALE_ELABORATED_DESIGN"),
    ("variant", "INVALID_VARIANT_BINDING"),
    ("port", "VARIANT_INTERFACE_MISMATCH"),
    ("conflict", "OVERLAPPING_INSTANCE_EDITS"),
    ("hybrid", "HYBRID_REQUIRES_BOTH_POLICIES"),
])
def test_rejects_unsafe_instance_changes(fault, message):
    design, catalog, ops, variants, request, leaf0, leaf1 = fixture_design()
    query = request("instance-specific", "single-instance", leaf0)
    edit = query["edits"][0]
    if fault == "wrong-target":
        edit["scope"]["id"] = leaf0 + ".wrong"
    elif fault == "leak":
        edit["scope"]["id"] = leaf1
        query["scope"] = {"kind": "selected-core", "id": "top/c0"}
    elif fault == "parameter":
        catalog["instances"][leaf0]["parameters"]["WIDTH"] = "10"
    elif fault == "sha":
        ops["edit"]["base_sha256"] = "3" * 64
    elif fault == "stale-native":
        design["modules"]["top"]["cells"]["c1"]["connections"]["o"] = ["0"]
    elif fault == "variant":
        variants["edit"][leaf0]["source_sha256"] = "0" * 64
    elif fault == "port":
        variants["edit"][leaf0]["body"]["ports"]["o"]["direction"] = "input"
    elif fault == "conflict":
        query["edits"].append(edit.copy())
    elif fault == "hybrid":
        query["policy"] = "hybrid"
    with pytest.raises(ValueError, match=message):
        specialize(design, catalog, ops, variants, query)


def test_missing_source_is_rejected():
    design, catalog, *_ = fixture_design()
    sources = catalog["sources"].copy()
    del sources["leaf.sv"]
    with pytest.raises(ValueError, match="Source outside closed manifest"):
        inspect_instances(design, "top", sources)


def test_native_generate_header_and_specialized_parameter_context(tmp_path):
    env = tool_environment()
    assert shutil.which("yosys", path=env["PATH"])
    (tmp_path / "types.svh").write_text("`define BITNING 2\n")
    (tmp_path / "top.sv").write_text(
        '`include "types.svh"\nmodule leaf #(parameter integer W=1)(input [W-1:0] i, output [W-1:0] o);'
        ' assign o=~i; endmodule\n'
        'module top(input [`BITNING-1:0] i, output [`BITNING-1:0] o);'
        ' for(genvar k=0;k<2;k++) begin:g '
        ' wire [k:0] tmp; leaf #(.W(k+1)) u(.i(i[k:0]),.o(tmp)); assign o[k]=tmp[k]; end endmodule\n'
    )
    from rtl_engine.execution import sha256
    from scripts.run_ec09_core import read
    cmd = run_command(["yosys", "-p", "plugin -i slang; read_slang --keep-hierarchy --top top -I. top.sv;"
                       " hierarchy -check -top top; proc; write_json fixture.json"], tmp_path,
                      tmp_path / "yosys.log", timeout=15, env=env)
    assert cmd["status"] == "PASS"
    design = read(tmp_path / "fixture.json")
    catalog = inspect_instances(design, "top", {name: sha256(tmp_path / name) for name in ("top.sv", "types.svh")})
    leaf = [n for n in catalog["instances"].values() if n["instance_path"] != "top"]
    assert sorted(n["ports"]["o"]["width"] for n in leaf) == [1, 2]
    assert len({n["definition"] for n in leaf}) == 1
    assert len({n["elaborated_module"] for n in leaf}) == 2
    assert catalog["file_definition_sites"]["types.svh"] == []

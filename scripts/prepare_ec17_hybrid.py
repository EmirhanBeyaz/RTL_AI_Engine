"""Compose the existing typed mux operation across two independent definitions."""
from pathlib import Path
import shutil

from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json
from scripts.run_ec09_core import read
from scripts.run_ec13 import candidates, inspect_and_catalog
from scripts.run_ec13_instances import instance_bundle


def hybrid_fixture(output, historical):
    fixture = output / "hybrid-source"
    (fixture / "rtl").mkdir(parents=True)
    original = PROJECT / "benchmarks/ec13_multifile"
    shutil.copytree(original / "include", fixture / "include")
    lane = (original / "rtl/compare_lane.sv").read_text()
    (fixture / "rtl/compare_lane.sv").write_text(lane)
    (fixture / "rtl/compare_lane_alt.sv").write_text(lane.replace("module compare_lane ", "module compare_lane_alt ", 1))
    top = (original / "rtl/compare_array.sv").read_text()
    top = top.replace("2*WIDTH", "4*WIDTH").replace("[1:0]", "[3:0]")
    top = top.replace("input logic [WIDTH-1:0]", "input logic [4*WIDTH-1:0]")
    top = top.replace("input logic select_i", "input logic [3:0] select_i")
    head, body = top.split("    for (genvar lane", 1)
    _, instances = body.split(" begin : lanes\n", 1)
    instance = instances.rsplit("    end\nendmodule", 1)[0].replace(".FLIP(lane == 1)", ".FLIP(lane % 2 == 1)")
    instance = instance.replace(".data_i(data_i)", ".data_i(data_i[lane*WIDTH +: WIDTH])")
    instance = instance.replace(".rhs_i(rhs_i >> lane)", ".rhs_i(rhs_i[lane*WIDTH +: WIDTH])")
    instance = instance.replace(".select_i(select_i)", ".select_i(select_i[lane])")
    top = head + """    for (genvar lane = 0; lane < 4; lane++) begin : lanes
        if (lane < 2) begin : primary
""" + instance + """        end else begin : secondary
""" + instance.replace("compare_lane #", "compare_lane_alt #") + """        end
    end
endmodule
"""
    (fixture / "rtl/compare_array.sv").write_text(top)
    original_manifest = read(historical / "manifests/multifile.json")
    source = {**original_manifest["reference"], "root": str(fixture)}
    base = {**original_manifest, "name": "ec17_hybrid",
            "reference": {**source, "files": ["rtl/compare_lane.sv", "rtl/compare_lane_alt.sv", "rtl/compare_array.sv"]}}
    components = []
    for module in ("compare_lane", "compare_lane_alt"):
        stage = output / ("hybrid-" + module)
        manifests = stage / "manifests"
        manifests.mkdir(parents=True)
        target = f"rtl/{module}.sv"
        leaf = {**base, "top": module, "parameters": {"WIDTH": 8, "FLIP": 0},
                "reference": {**source, "files": [target]}}
        save_json(manifests / "leaf.json", leaf)
        save_json(manifests / "multifile.json", base)
        for label, logical in (("leaf", target), ("multifile", "rtl/compare_array.sv")):
            folder = stage / label
            folder.mkdir()
            config = load_config(manifests / (label + ".json"), allow_empty_candidates=True)
            inspected, _ = inspect_and_catalog(config, folder, logical)
            if inspected["status"] != "PASS":
                raise ValueError("Hybrid fixture failed native elaboration")
            if label == "leaf":
                candidates(config, folder, logical, read(folder / "catalog.json"), (fixture / logical).read_text())
        prepared = stage / "operation"
        prepared.mkdir()
        bundle, _, _, paths = instance_bundle(stage, prepared)
        components.append((bundle, paths))
    first, selected = components[0]
    second, second_paths = components[1]
    assert first["catalog"]["design_sha256"] == second["catalog"]["design_sha256"]
    first["operations"]["alternate_mux"] = second["operations"]["typed_mux"]
    first["variants"]["alternate_mux"] = second["variants"]["typed_mux"]
    first["catalog"]["groups"]["edits"] = [*selected, second_paths[0]]
    save_json(output / "hybrid-bundle.json", first)
    save_json(output / "hybrid-manifest.json", base)
    save_json(output / "hybrid-request.json", {"policy": "hybrid", "scope": {"kind": "instance-group", "id": "edits"},
              "edits": [{"operation": "typed_mux", "policy": "shared", "scope": {
                         "kind": "module-definition", "id": first["operations"]["typed_mux"]["definition"]}},
                        {"operation": "alternate_mux", "policy": "instance-specific", "scope": {
                         "kind": "single-instance", "id": second_paths[0]}}]})

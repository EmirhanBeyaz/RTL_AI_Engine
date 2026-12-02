"""These integration tests invoke real installed EDA tools, never fake PASS output."""
import json
from pathlib import Path
import shutil

import pytest

from rtl_engine.configuration import load_config
from rtl_engine.experiment_manager import evaluate
from rtl_engine.eda_runner import tool_environment
from rtl_engine.experiment_store import ExperimentStore

PROJECT = Path(__file__).resolve().parents[1]


@pytest.fixture
def eda():
    env = tool_environment()
    if not all(shutil.which(tool, path=env["PATH"]) for tool in ["yosys", "verilator", "eqy", "yosys-abc", "make"]):
        pytest.skip("Real EDA tools unavailable; no equivalence result is claimed")
    return env


@pytest.mark.parametrize("manifest", ["alu4_validation.json", "mux8_validation.json"])
def test_real_manifest_positive_and_negative_proofs(tmp_path, eda, manifest):
    config = load_config(PROJECT / "configs" / manifest)
    store = ExperimentStore(tmp_path / "experiments.sqlite3")
    result = evaluate(config, store, tmp_path / "runs", env=eda)
    assert result["status"] == "PASS", result.get("reason", result["trials"])
    positive, negative = result["trials"][1:]
    assert positive["equivalence"]["status"] == "PASS" and positive["eligible"]
    assert negative["equivalence"]["status"] == "FAIL" and not negative["eligible"]
    assert negative["synthesis"]["status"] == "SKIPPED"
    assert negative["counterexample_replay"]["status"] == "PASS"
    assert result["sources_unchanged"]
    assert store.get(result["run_id"])["best"] == result["best"]
    if manifest == "mux8_validation.json":
        assert positive["analysis"]["ports"]["a"]["width"] == 8
        assert result["best"]["name"] == "reference"  # a tied candidate must not replace baseline


def test_missing_tools_cannot_create_successful_run(tmp_path):
    config = load_config(PROJECT / "configs/alu4_validation.json")
    result = evaluate(config, ExperimentStore(tmp_path / "history.sqlite3"), tmp_path / "runs", env={"PATH": "/nonexistent"})
    assert result["status"] == "ERROR"
    assert result["best"] is None
    assert all(t["synthesis"]["status"] == "SKIPPED" for t in result["trials"])


def test_sequential_rtl_is_rejected_in_combinational_scope(tmp_path, eda):
    source = tmp_path / "flop.sv"
    source.write_text("module flop(input logic clk, d, output logic q); always_ff @(posedge clk) q <= d; endmodule\n")
    manifest = tmp_path / "sequential.json"
    manifest.write_text(json.dumps({"schema_version": 1, "name": "sequential", "top": "flop", "reference": "flop.sv",
                                    "candidates": [{"name": "copy", "path": "flop.sv"}]}))
    result = evaluate(load_config(manifest), ExperimentStore(tmp_path / "history.sqlite3"), tmp_path / "runs", env=eda)
    assert result["status"] == "ERROR"
    assert "State/memory" in result["trials"][0]["analysis"]["reason"]
    assert result["best"] is None


def test_interface_mismatch_is_error_not_equivalence_failure(tmp_path, eda):
    (tmp_path / "ref.sv").write_text("module demo(input [3:0] a, output [3:0] y); assign y=a; endmodule\n")
    (tmp_path / "candidate.sv").write_text("module demo(input [7:0] a, output [7:0] y); assign y=a; endmodule\n")
    manifest = tmp_path / "mismatch.json"
    manifest.write_text(json.dumps({"schema_version": 1, "name": "mismatch", "top": "demo", "reference": "ref.sv",
                                    "candidates": [{"name": "wide", "path": "candidate.sv", "expected_equivalence": "FAIL"}]}))
    result = evaluate(load_config(manifest), ExperimentStore(tmp_path / "history.sqlite3"), tmp_path / "runs", env=eda)
    candidate = result["trials"][1]
    assert result["status"] == "ERROR"
    assert candidate["equivalence"]["status"] == "ERROR"
    assert "interfaces differ" in candidate["equivalence"]["reason"]
    assert not candidate["eligible"]


def hierarchical_manifest(tmp_path):
    root = tmp_path / "project"
    shutil.copytree(PROJECT / "benchmarks/hierarchical_datapath", root)
    data = json.loads((PROJECT / "configs/hierarchical_datapath_validation.json").read_text())
    data["reference"]["root"] = "project"
    for candidate in data["candidates"]:
        for target, source in candidate["overrides"].items():
            candidate["overrides"][target] = "project/variants/" + Path(source).name
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data))
    return path, data


def test_real_multifile_package_include_defines_and_hierarchy(tmp_path, eda):
    path, data = hierarchical_manifest(tmp_path)
    # Override the RTL default (8) so a silently ignored frontend parameter is detected.
    data["parameters"]["WIDTH"] = 16
    path.write_text(json.dumps(data))
    result = evaluate(load_config(path), ExperimentStore(tmp_path / "history.sqlite3"), tmp_path / "runs", env=eda)
    assert result["status"] == "PASS", result.get("reason", result["trials"])
    assert result["schema_version"] == 2 and result["manifest_schema_version"] == 2
    reference, positive, negative = result["trials"]
    assert positive["equivalence"]["status"] == "PASS"
    assert negative["equivalence"]["status"] == "FAIL"
    assert negative["counterexample_replay"]["status"] == "PASS"
    assert negative["counterexample_replay"]["mismatched_outputs"] == ["y"]
    assert negative["synthesis"]["status"] == "SKIPPED" and not negative["eligible"]
    graph = json.loads(Path(reference["analysis"]["hierarchy"]["path"]).read_text())
    assert graph["instance_count"] == 4 and graph["max_instance_depth"] == 2
    assert graph["configured_top_parameters"] == {"WIDTH": 16}
    assert all(node["ports"]["a"]["width"] == 16 for node in graph["instances"])
    assert {n["instance_path"] for n in graph["instances"] if n["depth"] == 2} == {
        "datapath_top/lanes[0].u_stage/u_bitwise", "datapath_top/lanes[1].u_stage/u_bitwise"}
    for trial in [positive, negative]:
        assert trial["changed_files"] == ["rtl/bitwise_unit.sv"]
        assert trial["changed_configuration"] == {}
        assert trial["source_change_map"]["unresolved_files"] == []
        assert set(trial["source_change_map"]["definition_instances"]["rtl/bitwise_unit.sv"]) == {
            "datapath_top/lanes[0].u_stage/u_bitwise", "datapath_top/lanes[1].u_stage/u_bitwise"}
        for path, digest in reference["source_manifest"]["file_sha256"].items():
            if path != "rtl/bitwise_unit.sv":
                assert trial["source_manifest"]["file_sha256"][path] == digest
    assert result["source_sets"]["reference"]["defines"] == {"ENABLE_XOR": 1}
    assert "read_slang" in result["comparison_context"]["source_read_recipe"]
    assert "-DENABLE_XOR=1" in result["comparison_context"]["source_read_recipe"]
    assert "$scopeinfo" not in reference["synthesis"]["metrics"]["cells_by_type"]
    assert result["sources_unchanged"]
    assert (Path(result["run_directory"]) / "best_source_set.json").is_file()


def test_missing_module_dependency_is_error_not_formal_fail(tmp_path, eda):
    path, data = hierarchical_manifest(tmp_path)
    data["reference"]["files"].remove("rtl/bitwise_unit.sv")
    # Remove the now-invalid overrides; candidate uses the same intentionally broken source list.
    data["candidates"] = [{"name": "broken_copy", "source_set": data["reference"], "expected_equivalence": "FAIL"}]
    path.write_text(json.dumps(data))
    result = evaluate(load_config(path), ExperimentStore(tmp_path / "history.sqlite3"), tmp_path / "runs", env=eda)
    assert result["status"] == "ERROR" and result["best"] is None
    assert result["trials"][0]["lint"]["status"] == "ERROR"
    assert result["trials"][1]["equivalence"]["status"] == "ERROR"
    assert not result["trials"][1]["expectation_met"]


def test_source_file_order_is_preserved_in_real_commands(tmp_path, eda):
    path, data = hierarchical_manifest(tmp_path)
    data["reference"]["files"].reverse()
    path.write_text(json.dumps(data))
    result = evaluate(load_config(path), ExperimentStore(tmp_path / "history.sqlite3"), tmp_path / "runs", env=eda)
    # These installed frontends resolve this package regardless of file order.
    # Preserve and record the requested order; do not invent an error requirement.
    assert result["status"] == "PASS"
    reference = result["trials"][0]
    expected_files = ["inputs/reference/" + path for path in data["reference"]["files"]]
    assert reference["lint"]["command"][-len(expected_files):] == expected_files
    assert reference["source_manifest"]["files"] == data["reference"]["files"]
    script = (Path(result["run_directory"]) / "trials/reference/analysis.ys").read_text()
    offsets = [script.index(path) for path in expected_files]
    assert offsets == sorted(offsets)


def test_undeclared_header_is_configuration_error_before_experiment(tmp_path, capsys):
    from rtl_engine.__main__ import main
    path, data = hierarchical_manifest(tmp_path)
    data["reference"]["dependencies"] = []
    path.write_text(json.dumps(data))
    db = tmp_path / "history.sqlite3"
    assert main(["--db", str(db), "evaluate", str(path), "--output-root", str(tmp_path / "runs")]) == 2
    assert "Undeclared or missing include" in capsys.readouterr().err
    assert not db.exists()


def test_builtin_yosys_frontend_handles_multifile_project(tmp_path, eda):
    (tmp_path / "helper.sv").write_text('module helper(input [3:0] a,b, output [3:0] y); assign y=a^b; endmodule\n')
    (tmp_path / "top.sv").write_text('module demo(input [3:0] a,b, output [3:0] y); helper u_helper(.a(a),.b(b),.y(y)); endmodule\n')
    (tmp_path / "alternative.sv").write_text('module helper(input [3:0] a,b, output [3:0] y); assign y=(a|b)&~(a&b); endmodule\n')
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"schema_version": 2, "name": "builtin", "top": "demo", "frontend": "yosys",
                                "reference": {"root": ".", "files": ["helper.sv", "top.sv"]},
                                "candidates": [{"name": "equivalent", "overrides": {"helper.sv": "alternative.sv"}}]}))
    result = evaluate(load_config(path), ExperimentStore(tmp_path / "history.sqlite3"), tmp_path / "runs", env=eda)
    assert result["status"] == "PASS", result.get("reason", result["trials"])
    assert result["trials"][0]["analysis"]["hierarchy"]["instance_count"] == 1

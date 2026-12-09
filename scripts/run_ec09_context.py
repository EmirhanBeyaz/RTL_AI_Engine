"""EC-09 context composition and bounded state-obligation diagnostics."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

from rtl_engine.alignment_partitions import load_alignment
from rtl_engine.cross_model_history import load_cross_history
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_preparation import _miter
from rtl_engine.proof_diagnostics import assumption_record
from rtl_engine.state_alignment import STATE_PORT, alignment_miter
from rtl_engine.state_implications import derive_role_obligation, role_dependencies
from scripts.run_ec09_core import CONFIGS, CORE_TARGET, read, verify_inputs
from scripts.run_cv32e40p_decoder import verify_proof_binding

SOURCE_LEAF = "cv32e40p_compressed_decoder"


def without_source_locations(value):
    if isinstance(value, list):
        return [without_source_locations(item) for item in value]
    if isinstance(value, dict):
        return {key: ({name: datum for name, datum in item.items() if name != "src"}
                      if key == "attributes" and isinstance(item, dict) else without_source_locations(item))
                for key, item in value.items()}
    return value


def elaborated_context(integration, role):
    path = Path(integration["directory"]) / "contexts" / role / "hierarchy.raw.json"
    design = read(path)
    modules = design["modules"]
    leaf = "cv32e40p_top"
    for name in ("core_i", "if_stage_i", "compressed_decoder_i"):
        leaf = modules[leaf]["cells"][name]["type"]
    if leaf.split("$", 1)[0] != SOURCE_LEAF:
        raise ValueError("Resolved instance is not the compressed decoder")
    uses = [(key, name) for key, module in modules.items() for name, cell in module.get("cells", {}).items()
            if cell["type"] == leaf]
    if len(uses) != 1:
        raise ValueError("Expected exactly one instantiated decoder specialization")
    ports = modules[leaf]["ports"]
    definition = {key: module for key, module in modules.items() if key != leaf}
    return path, ports, uses, without_source_locations(definition)


def compose(root, tag=None):
    verify_inputs(root)
    latest = read(root / "integration/latest.json")
    result_path = Path(latest["result_path"])
    integration = read(result_path)
    if integration["status"] != "PASS_WITH_WARNINGS" or not integration["inputs_unchanged"]:
        raise ValueError("Expected a bound CG-C instance result")
    for path, digest in integration["input_sha256"].items():
        if sha256(Path(path)) != digest:
            raise ValueError("Integration proof input changed")
    snapshots = {role: entry["source_manifest"] for role, entry in integration["contexts"].items()}
    block_receipt = read(root / "block-result.json")
    block_path = Path(block_receipt["path"])
    if sha256(block_path) != block_receipt["sha256"]:
        raise ValueError("FPU=0 source block binding changed")
    block = read(block_path)
    initial, candidate = block["trials"][:2]
    if (candidate["name"] != "c01" or candidate["equivalence"]["status"] != "PASS"
            or any(trial["technology_measurement"]["artifact_binding"]["status"] != "PASS"
                   for trial in (initial, candidate))):
        raise ValueError("Missing FPU=0 native proof or binding")
    verify_proof_binding(snapshots["reference"]["file_sha256"], snapshots["candidate"]["file_sha256"], CORE_TARGET,
                         {"reference": initial["source_manifest"]["file_sha256"]["rtl/cv32e40p_compressed_decoder.sv"],
                          "candidate": candidate["source_manifest"]["file_sha256"]["rtl/cv32e40p_compressed_decoder.sv"]})
    if any(snapshots["reference"][field] != snapshots["candidate"][field]
           for field in ("files", "include_dirs", "defines", "dependencies")):
        raise ValueError("Core elaboration context lists differ")

    a_path, a_ports, a_uses, a_definition = elaborated_context(integration, "reference")
    b_path, b_ports, b_uses, b_definition = elaborated_context(integration, "candidate")
    if a_ports != b_ports or a_uses != b_uses:
        raise ValueError("Leaf interface or instantiation changed")
    differing = sorted(key for key in set(a_definition) | set(b_definition)
                       if a_definition.get(key) != b_definition.get(key))

    old_run = read(root / "candidate-binding.json")
    old_path = Path(old_run["ec08_result_path"])
    if sha256(old_path) != old_run["ec08_result_sha256"]:
        raise ValueError("Originating region edit changed")
    original_result = read(old_path)
    edit = next(row["region_edit"] for row in original_result["attempts"]
                if row.get("target_sha256") == old_run["candidate_sha256"])
    old, new = edit["original"], edit["replacement"]
    if (old, new) != ("instr_i[12:5] == 8'b0", "~|(instr_i[12:5])"):
        raise ValueError("Expression falls outside the exhaustive four-state experiment")
    integration_root = Path(integration["directory"])
    reference = (integration_root / snapshots["reference"]["prefix"] / CORE_TARGET).read_bytes()
    altered = (integration_root / snapshots["candidate"]["prefix"] / CORE_TARGET).read_bytes()
    start, end = (edit["source"][key] for key in ("start_byte", "end_byte"))
    if reference[start:end] != old.encode() or altered != reference[:start] + f"({new})".encode() + reference[end:]:
        raise ValueError("Source delta is not the exact single expression replacement")
    if tag is not None and not tag.isalnum():
        raise ValueError("Invalid composition evidence tag")
    out = root / ("composition" if tag is None else f"composition-{tag}")
    out.mkdir()
    (out / "four_state.sv").write_text(f"""module ec09_four_state;
logic [31:0] instr_i = '0;
wire reference_expression = {old};
wire candidate_expression = {new};
initial begin
  for (int i = 0; i < 65536; i++) begin
    for (int bit_index = 0; bit_index < 8; bit_index++) begin
      case ((i >> (bit_index*2)) & 3)
        0: instr_i[bit_index+5] = 1'b0;
        1: instr_i[bit_index+5] = 1'b1;
        2: instr_i[bit_index+5] = 1'bx;
        3: instr_i[bit_index+5] = 1'bz;
      endcase
    end
    #1;
    if (reference_expression !== candidate_expression) $fatal(1, "Mismatch %b", instr_i[12:5]);
  end
  $display("EC09_EXHAUSTIVE_FOUR_STATE 65536");
  $finish;
end
endmodule
""")
    runner = EDARunner(SimpleNamespace(timeout_seconds=30), out)
    compiler = runner.command(["iverilog", "-g2012", "-s", "ec09_four_state", "-o", "four_state.vvp", "four_state.sv"], "compile.log")
    simulation = runner.command(["vvp", "four_state.vvp"], "replay.log") if compiler["status"] == "PASS" else {"status": "NOT_RUN"}
    passed = simulation["status"] == "PASS" and "EC09_EXHAUSTIVE_FOUR_STATE 65536" in (out / "replay.log").read_text()
    output = {
        "status": "PASS" if passed and not differing else "PARTIAL", "source_delta": "PASS",
        "changed_file": CORE_TARGET, "only_decoder_expression_changed": True,
        "input_sha256": {str(p): sha256(p) for p in (result_path, block_path, a_path, b_path, out / "four_state.sv")},
        "external_context_native_json": {"status": "PASS" if not differing else "UNKNOWN",
                                         "ignored_field": "attributes.src", "different_modules": differing,
                                         "compared_module_count": len(a_definition), "leaf_uses": a_uses},
        "four_state_expression": {"status": "PASS" if passed else "ERROR",
                                  "vectors": 65536 if passed else None, "compiler": compiler, "simulation": simulation},
        "scope": "Source substitution preserves the complete transition system for paired initial valuations. "
                 "This certificate does not prove the canonical comparison with independent initial states after reset.",
        "independent_init_core_acceptance": "NOT_RUN",
    }
    save_json(out / "results.json", output)
    print("Composition", output["status"], sorted(differing), flush=True)
    return output


def reachable(graph, start):
    pending = [start]
    visited = set()
    while pending:
        cell = pending.pop()
        if cell in visited:
            continue
        visited.add(cell)
        pending.extend(graph[cell])
    return visited


def state_diagnostics(root):
    setup = read(CONFIGS / "cv32e40p_role_implications.json")
    paired = deepcopy(setup["paired"])
    paired["path"] = str(PROJECT / paired["path"])
    plan = load_cross_history(paired)
    prior_alignment = load_alignment(plan["parent"])
    source_folder = Path(prior_alignment["plan_path"]).parent
    inventory = read(source_folder / "plan.json")
    source = read(source_folder / "source.json")
    cell = setup["targets"][0]["cell"]
    latch = derive_role_obligation(paired, cell, "D")
    clock = derive_role_obligation(paired, setup["targets"][1]["cell"], "CLK")
    if len(latch["dependencies"]["indices"]) != 83 or len(clock["dependencies"]["indices"]) != 1:
        raise ValueError("Earlier latch data and gated clock obligation no longer match")
    native_cells = source["modules"][inventory["top"]]["cells"]
    facts = {}
    for state in inventory["cells"]:
        name = state["cell"]
        roles = native_cells[name]["connections"].keys() & {"D", "CLK", "ARST", "EN"}
        facts[name] = {role: role_dependencies(source, inventory, name, role) for role in sorted(roles)}
    graph = {key: set(dep for fact in value.values() for dep in fact["cells"]) for key, value in facts.items()}
    source_top = source["modules"][inventory["top"]]
    counter = Counter(inventory["mapping"][idx]["cell"] for idx in latch["dependencies"]["indices"])
    owners = {}
    for name, count in counter.items():
        seen = reachable(graph, name)
        strongly_connected = sorted(candidate for candidate in seen if name in reachable(graph, candidate))
        owners[name] = {"latch_input_bits": count, "cell_type": source_top["cells"][name]["type"],
                        "reachable_source_state_cells": len(seen), "feedback_component_size": len(strongly_connected),
                        "roles": facts[name]}
    out = root / "state-diagnostics"
    out.mkdir()
    save_json(out / "obligations.json", {"latch_data": latch, "gated_clock": clock, "owners": owners,
                                         "dependency_kind": "Closed source-Q fan-in; structural upper bound, not an invariant"})
    normalized = PROJECT / setup["normalized"]["path"]
    if sha256(normalized) != setup["normalized"]["sha256"]:
        raise ValueError("Historical normalize pair digest differs")
    old_models = read(normalized)["modules"]
    model_specs = {}
    for role, top in setup["modules"].items():
        path = out / f"{role}.json"
        save_json(path, {"modules": {top: old_models[top]}})
        model_specs[role] = {"path": str(path), "top": top, "sha256": sha256(path)}
    context = plan["proof_context"]
    indices = latch["dependencies"]["indices"]
    sleep_bits = [idx for idx in indices if inventory["mapping"][idx]["cell"].endswith(("$core_busy_q", "$fetch_enable_q"))]
    obligations = (("sleep_feedback_q", sleep_bits, 60), ("latch_antecedent_joint", indices, 120))
    report = {"status": "PARTIAL", "cg_c": "PARTIAL", "paired_historical_models": paired,
              "freshly_rechecked_property_scope": "Source/native historical reference normalization, not c01 or mapped core",
              "antecedents_closed": False, "state_equivalence_bits": 0, "proofs": {}}
    for name, selected, timeout in obligations:
        if not selected:
            raise ValueError("State diagnostic role has no source Q bits")
        def miter(ports, proof_context):
            local = deepcopy(proof_context)
            local["comparison"]["outputs"] = []
            plain = _miter(ports, local)
            text = alignment_miter(plain, ports, local).rsplit("endmodule", 1)[0]
            left = ", ".join(f"__seq_gold_{STATE_PORT}[{idx}]" for idx in selected)
            right = ", ".join(f"__seq_gate_{STATE_PORT}[{idx}]" for idx in selected)
            text += f"always @* if (__seq_ready) assert({{{left}}} == {{{right}}});\nendmodule\n"
            if assumption_record(text) != assumption_record(plain):
                raise ValueError("The local obligation altered assumptions")
            return text
        runner = EDARunner(SimpleNamespace(timeout_seconds=timeout, depth=24, proof_context=context), out)
        result = runner.verify_native_models(model_specs, "prove", relative=name, miter_builder=miter)
        report["proofs"][name] = {"q_bits": selected, "budget_seconds": timeout, "verdict": result}
        save_json(out / "results.json", report)
        print(name, len(selected), result["status"], flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("mode", choices=("composition", "state"))
    parser.add_argument("--tag")
    args = parser.parse_args()
    compose(args.directory.resolve(), args.tag) if args.mode == "composition" else state_diagnostics(args.directory.resolve())

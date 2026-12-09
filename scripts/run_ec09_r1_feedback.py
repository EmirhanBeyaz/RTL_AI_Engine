"""Split the historic source/native latch antecedent into individual Q obligations."""
import argparse
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from rtl_engine.alignment_partitions import load_alignment
from rtl_engine.cross_model_history import load_cross_history
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_preparation import _miter
from rtl_engine.proof_diagnostics import assumption_record
from rtl_engine.state_alignment import STATE_PORT, alignment_miter
from rtl_engine.state_implications import role_dependencies
from scripts.run_ec09_core import CONFIGS, read
from scripts.run_ec09_context import reachable


def run(ec09, out):
    out.mkdir(parents=True)
    setup = read(CONFIGS / "cv32e40p_role_implications.json")
    paired = {**setup["paired"], "path": str(PROJECT / setup["paired"]["path"])}
    plan = load_cross_history(paired)
    parent = load_alignment(plan["parent"])
    folder = Path(parent["plan_path"]).parent
    inventory = read(folder / "plan.json")
    top = read(folder / "source.json")["modules"][inventory["top"]]
    obligation_path = ec09 / "state-diagnostics/obligations.json"
    obligation = read(obligation_path)
    config_model = PROJECT / setup["normalized"]["path"]
    original = ec09 / "state-diagnostics"
    if sha256(config_model) != setup["normalized"]["sha256"]:
        raise ValueError("Historical source/native proof model changed")
    models = {}
    for role, module in setup["modules"].items():
        path = original / f"{role}.json"
        if read(path)["modules"] != {module: read(config_model)["modules"][module]}:
            raise ValueError(f"Effective {role} proof model differs")
        models[role] = {"path": str(path), "top": module, "sha256": sha256(path)}
    q = obligation["latch_data"]["dependencies"]["indices"]
    source = read(folder / "source.json")
    graph = {state["cell"]: {peer for role in top["cells"][state["cell"]]["connections"].keys() &
                            {"D", "CLK", "ARST", "EN"}
                            for peer in role_dependencies(source, inventory, state["cell"], role)["cells"]}
             for state in inventory["cells"]}
    selected = {name: [idx for idx in q if inventory["mapping"][idx]["cell"] == name]
                for name in obligation["owners"]}
    ordered = sorted(selected, key=lambda name: (len(selected[name]), name))
    closure = {name: sorted(reachable(graph, name) & set(selected)) for name in selected}
    context = plan["proof_context"]
    results = {}
    for index, name in enumerate(ordered, 1):
        indices = selected[name]
        def miter(ports, proof_context):
            local = deepcopy(proof_context)
            local["comparison"]["outputs"] = []
            plain = _miter(ports, local)
            text = alignment_miter(plain, ports, local).rsplit("endmodule", 1)[0]
            values = [", ".join(f"__seq_{role}_{STATE_PORT}[{idx}]" for idx in indices) for role in ("gold", "gate")]
            text += f"always @* if (__seq_ready) assert({{{values[0]}}} == {{{values[1]}}});\nendmodule\n"
            if assumption_record(plain) != assumption_record(text):
                raise ValueError("The partition introduced a state or environment assumption")
            return text
        cell = top["cells"][name]
        primary = top["ports"]
        domain = "root" if cell["connections"]["CLK"] == primary["clk_i"]["bits"] else "gated"
        runner = EDARunner(SimpleNamespace(timeout_seconds=24, depth=12, proof_context=context), out)
        proof = runner.verify_native_models(models, "prove", relative=f"role_{index:02}", miter_builder=miter)
        results[name] = {
            "source_location": cell["attributes"].get("src"), "state_indices": indices,
            "rtl_q_offsets": [cell["connections"]["Q"].index(inventory["mapping"][idx]["source_bit"]) for idx in indices],
            "clock_domain": domain, "clock_bits": cell["connections"]["CLK"],
            "reset": {k: v for k, v in cell["parameters"].items() if k.startswith("ARST")},
            "direct_predecessor_roles": obligation["owners"][name]["roles"],
            "structural_scc_size": obligation["owners"][name]["feedback_component_size"],
            "indirect_owner_edges_visible_at_direct_q_cuts": closure[name],
            "invariant": "This exact observable Q slice agrees across independently initialized source/native models after the ready boundary.",
            "method": "Native k-induction (depth12), independently timed at 24 seconds; no Q assumptions",
            "result": proof,
        }
        save_json(out / "results.json", {"status": "PARTIAL", "old_cgc": "PARTIAL",
                  "input_sha256": {str(p): sha256(p) for p in (obligation_path, folder / "plan.json", folder / "source.json", config_model)},
                  "role_results": results, "root_latch_Q": obligation["gated_clock"]})
        print(index, name, len(indices), proof["status"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ec09_directory", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.ec09_directory.resolve(), args.out.resolve())

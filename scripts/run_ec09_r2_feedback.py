"""Independent reset and latch lemmas on the exact historical source/native pair."""
import argparse
from copy import deepcopy
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

from rtl_engine.alignment_partitions import load_alignment
from rtl_engine.cross_model_history import load_cross_history
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_preparation import _miter
from rtl_engine.proof_diagnostics import assumption_record
from rtl_engine.state_alignment import STATE_PORT, alignment_miter
from scripts.run_ec09_core import CONFIGS, read


def run(history, stages, out):
    out.mkdir(parents=True)
    start = monotonic()
    r1_path = history / "feedback-v2/results.json"
    history_report = read(r1_path)
    contract = read(CONFIGS / "cv32e40p_role_implications.json")
    pair = {**contract["paired"], "path": str(PROJECT / contract["paired"]["path"])}
    prepared = load_cross_history(pair)
    parent = load_alignment(prepared["parent"])
    raw = Path(parent["plan_path"]).parent
    inventory = read(raw / "plan.json")
    context = prepared["proof_context"]
    old = next(iter(history_report["role_results"].values()))["result"]
    model_paths = {}
    models = {}
    for role, top in contract["modules"].items():
        path, = (Path(path) for path in old["expected_input_sha256"]
                 if Path(path).name == f"{role}.json" and Path(path).parent.name == "state-diagnostics")
        model_paths[role] = path
        digest = old["expected_input_sha256"][str(path)]
        if sha256(path) != digest:
            raise ValueError("R1 proof model changed")
        models[role] = {"path": str(path), "sha256": digest, "top": top}
    capture = read(stages / "results.json")
    if capture["status"] != "PASS" or not capture["generic_checkpoint_exact"]:
        raise ValueError("Physical synthesis chain was not bound independently")
    results, groups = {}, {}
    expected_bits = {}
    latch_offset, = history_report["root_latch_Q"]["dependencies"]["indices"]
    for name, prior in history_report["role_results"].items():
        offsets = prior["rtl_q_offsets"]
        indices = prior["state_indices"]
        reset = prior["reset"]["ARST_VALUE"]
        expected_bits.update({i: reset[-off-1] for i, off in zip(indices, offsets)})
        groups[name] = {
            "domain": prior["clock_domain"], "reset": prior["reset"], "q_bits": indices,
            "source_target": [inventory["mapping"][index] for index in indices],
            "dependencies": prior["direct_predecessor_roles"], "structural_scc_size": prior["structural_scc_size"],
            "r1_unconditional_Q_relation": {k: prior["result"][k] for k in
                                              ("status", "basecase_passed", "induction_passed", "log",
                                               "duration_seconds", "resources", "tools")},
            "r2_invariant": "Each side's Q reaches its precise asynchronous reset value on a stable low reset sample.",
        }
    if len(expected_bits) != 83 or set(expected_bits.values()) - {"0", "1"}:
        raise ValueError("Historical latch feedback list or reset values changed")
    checks = ("feedback_reset_values", "latch_reset_sample", "latch_hold_when_closed")
    clock = context["clock"]["port"]
    reset = context["reset"]["port"]
    region = sorted(expected_bits)
    reset_vector = "".join(expected_bits[index] for index in region)
    guard_low_reset = f"__seq_ready && __seq_past_valid && __seq_phase==1 && !{reset} && !__seq_previous_{reset}"

    for name in checks:
        def miter(ports, proof_context):
            local = deepcopy(proof_context)
            local["comparison"]["outputs"] = []
            plain = _miter(ports, local)
            text = alignment_miter(plain, ports, local).rsplit("endmodule", 1)[0]
            if name == "feedback_reset_values":
                values = [", ".join(f"__seq_{r}_{STATE_PORT}[{i}]" for i in region) for r in ("gold", "gate")]
                body = " && ".join(f"({{{value}}} == 83'b{reset_vector})" for value in values)
                expressions = [(guard_low_reset, body)]
            elif name == "latch_reset_sample":
                expressions = [(guard_low_reset, f"__seq_{r}_{STATE_PORT}[{latch_offset}] == scan_cg_en_i")
                               for r in ("gold", "gate")]
            else:
                expressions = [(f"__seq_ready && __seq_past_valid && __seq_phase==3 && {clock}",
                                f"__seq_{r}_{STATE_PORT}[{latch_offset}] == $past(__seq_{r}_{STATE_PORT}[{latch_offset}])")
                               for r in ("gold", "gate")]
            for index, (guard, predicate) in enumerate(expressions):
                text += (f"always @($global_clock) if ({guard}) assert ({predicate});\n"
                         f"always @($global_clock) check_cover_{index}: cover ({guard});\n")
            text += "endmodule\n"
            if assumption_record(plain) != assumption_record(text):
                raise ValueError("Historical environment assumptions changed")
            return text

        results[name] = {}
        for mode, limit in (("prove", 33), ("cover", 14)):
            remaining = 169 - (monotonic() - start)
            if remaining <= 0:
                results[name][mode] = {"status": "NOT_RUN_BUDGET"}
                continue
            runner = EDARunner(SimpleNamespace(timeout_seconds=min(limit, remaining), depth=15, proof_context=context), out)
            results[name][mode] = runner.verify_native_models(models, mode, relative=f"{name}_{mode}", miter_builder=miter)
        print(name, {mode: p["status"] for mode, p in results[name].items()}, flush=True)
        save_json(out / "results.json", {"status": "PARTIAL", "historical_CG_C": "PARTIAL",
                 "scope": "Local reset and latch properties on the historical source-native pair; no added assumptions",
                 "new_full_feedback_coverage": 0, "groups": groups, "results": results, "latch_state_index": latch_offset,
                 "model_files": {str(p): sha256(p) for p in model_paths.values()},
                 "input_sha256": {str(p): sha256(p) for p in (r1_path, raw / "plan.json", stages / "results.json")},
                 "relation_to_generic": ("The historical pair contains formal global-step FF and sampled observations. "
                    "The exact synthesis checkpoints have physical-clock RTL cells and an ASIC gate instance. "
                    "There is no shared bound intermediate artifact between these two proof pairs."),
                 "elapsed_seconds": round(monotonic() - start, 3)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    parser.add_argument("stages", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.history.resolve(), args.stages.resolve(), args.out.resolve())

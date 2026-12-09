"""Test the three native FSM encoding maps with an independently built SAT relation."""
import argparse
from pathlib import Path
import re
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import unchanged, ys
from scripts.run_ec09_r2_transition import build_cut, match_state, state_equations

SIGNALS = {"cv32e40p_alu_div": "State_SP", "cv32e40p_mult": "mulh_CS", "cv32e40p_aligner": "state"}


def recoding_map(log, module, signal):
    lines = log.splitlines()
    anchors = [i for i, line in enumerate(lines)
               if line.startswith("Recoding FSM ") and module in line and f"\\{signal}$" in line]
    if len(anchors) != 1:
        raise ValueError(f"No unique native FSM trace for {module}.{signal}")
    found = {}
    for line in lines[anchors[0] + 2:]:
        match = re.fullmatch(r"\s+([01]+) -> ([-1]+)", line)
        if not match:
            break
        old, new = match.groups()
        if new.count("1") != 1 or old in found:
            raise ValueError("Not a uniquely mapped one-hot encoding")
        found[old] = new.replace("-", "0")
    if not found or len(found) != len(set(found.values())) or len(found) != len(next(iter(found.values()))):
        raise ValueError("Incomplete native FSM table")
    return found


def extract_fsm(module, state, shared, fsm, hierarchy):
    cut, children = build_cut(module, state, [*shared, *fsm], hierarchy, {}, [])
    for role in ("q", "next", "clock", "reset"):
        name = "r2_" + role
        entry = cut["ports"].pop(name)
        cut["netnames"].pop(name)
        for suffix, bits in (("shared", entry["bits"][:len(shared)]), ("fsm", entry["bits"][len(shared):])):
            if bits:
                port = f"{name}_{suffix}"
                cut["ports"][port] = {**entry, "bits": bits}
                cut["netnames"][port] = {"hide_name": 0, "bits": bits, "attributes": {}}
    if [state[q]["clock"] for q in fsm].count(state[fsm[0]]["clock"]) != len(fsm) or (
            [state[q]["reset"] for q in fsm].count(state[fsm[0]]["reset"]) != len(fsm)):
        raise ValueError("FSM storage has more than one reset or clock")
    return cut, children


def model(a, b, table):
    wa, wb = map(len, (next(iter(table)), next(iter(table.values()))))
    ordinary = [n for n in a["ports"] if not n.endswith("_fsm")]
    if set(ordinary) != {n for n in b["ports"] if not n.endswith("_fsm")} or any(
            (a["ports"][n]["direction"], len(a["ports"][n]["bits"])) !=
            (b["ports"][n]["direction"], len(b["ports"][n]["bits"])) for n in ordinary):
        raise ValueError("Other module/child ports differ")
    inputs = [n for n in ordinary if a["ports"][n]["direction"] == "input"]
    outputs = [n for n in ordinary if a["ports"][n]["direction"] == "output"]
    def aliases(names, prefix):
        return {name: f"{prefix}_{index}" for index, name in enumerate(names)}
    in_names = aliases(inputs, "v")
    out_names = aliases(outputs, "w")
    lines = ["module relation(" + ", ".join([f"input [{wa-1}:0] fsm",
             *(f"input [{len(a['ports'][n]['bits'])-1}:0] {alias}" for n, alias in in_names.items()),
             "output good_fsm", "output good_module"]) + ");",
             f"function [{wb-1}:0] encoded(input [{wa-1}:0] value);",
             "case (value)"]
    lines += [f"{wa}'b{k}: encoded = {wb}'b{v};" for k, v in table.items()]
    lines += ["default: encoded = 'x;", "endcase", "endfunction"]
    def legal(expr):
        return " || ".join(f"({expr} === {wa}'b{k})" for k in table)

    for role, cut, state, width in (("gold", a, "fsm", wa), ("gate", b, "encoded(fsm)", wb)):
        out_ports = [*outputs, "r2_next_fsm", "r2_clock_fsm", "r2_reset_fsm"]
        aliases_for_role = {name: f"{role}_{out_names.get(name, name)}" for name in out_ports}
        lines += [f"wire [{len(cut['ports'][name]['bits'])-1}:0] {alias};"
                  for name, alias in aliases_for_role.items()]
        connections = {**in_names, **aliases_for_role, "r2_q_fsm": state}
        lines += [f"r2_{role} {role}(" + ", ".join(f".\\{name} ({signal})" for name, signal in connections.items()) + ");"]
    lines += [
        f"wire legal_now = {legal('fsm')};", f"wire legal_next = {legal('gold_r2_next_fsm')};",
        "wire same_clock_reset = (gold_r2_clock_fsm[0] === gate_r2_clock_fsm[0]) && "
        "(gold_r2_reset_fsm[0] === gate_r2_reset_fsm[0]);",
        "assign good_fsm = !legal_now || (legal_next && same_clock_reset && (encoded(gold_r2_next_fsm) === gate_r2_next_fsm));",
        "assign good_module = !legal_now || (" + " && ".join(f"(gold_{n} === gate_{n})" for n in out_names.values()) + ");",
        "endmodule", ""]
    return "\n".join(lines)


def run(stages, out):
    out.mkdir(parents=True)
    capture = read(stages / "results.json")
    if not unchanged(stages, capture["output_sha256"]):
        raise ValueError("Exact synthesis stage input changed")
    pre, post = [read(stages / f"{stage}.json")["modules"] for stage in ("pre_fsm", "width")]
    recode_log = stages / "staged_mapping.log"
    results = {}
    for name, signal in SIGNALS.items():
        module, = (key for key in pre if key.split("$")[0] == name)
        table = recoding_map(recode_log.read_text(), module, signal)
        gold, gate = pre[module], post[module]
        try:
            left, right = map(state_equations, (gold, gate))
            a_bits = gold["netnames"][signal]["bits"]
            b_bits = gate["netnames"][signal]["bits"]
            a_other = {q: s for q, s in left.items() if q not in a_bits}
            b_other = {q: s for q, s in right.items() if q not in b_bits}
            pairs, matches, _ = match_state(gold, gate, a_other, b_other)
            if any(left[x]["reset_value"] != right[y]["reset_value"] for x, y in pairs):
                raise ValueError("Non-FSM reset values differ")
            resets = ["".join(state[q]["reset_value"] for q in reversed(bits)) for state, bits in
                      ((left, a_bits), (right, b_bits))]
            if table.get(resets[0]) != resets[1]:
                raise ValueError("Reset does not establish FSM encoding relation")
            a, aa = extract_fsm(gold, left, [x for x, _ in pairs], a_bits, set(pre))
            b, bb = extract_fsm(gate, right, [y for _, y in pairs], b_bits, set(post))
            if aa != bb:
                raise ValueError("Instance/parameter boundary mismatch")
            bench = model(a, b, table)
        except (ValueError, KeyError) as error:
            results[name] = {"status": "OPEN_STATE_OR_INTERFACE", "reason": str(error), "native_map": table}
            continue
        net = f"{name}.json"
        save_json(out / net, {"modules": {"r2_gold": a, "r2_gate": b}})
        (out / f"{name}.sv").write_text(bench)
        receipts = {}
        for target in ("good_fsm", "good_module"):
            tag = f"{name}_{target}"
            runner = EDARunner(SimpleNamespace(timeout_seconds=13), out)
            process = ys(runner, tag, f"""read_json {net}
read_verilog -sv {name}.sv
hierarchy -check -top relation
proc
flatten
opt -full -keepdc
check -assert
sat -enable_undef -set-def-inputs -prove {target} 1 -show-inputs -show-outputs -dump_vcd {tag}.vcd
""")
            text = (out / f"{tag}.log").read_text()
            verdict = process["status"]
            if verdict == "PASS":
                verdict = ("PASS" if "no model found: SUCCESS" in text else
                           "ABSTRACT_MISMATCH" if "model found: FAIL" in text else "UNKNOWN")
            receipts[target] = {"status": verdict, "process": process, "log_sha256": sha256(out / f"{tag}.log")}
        results[name] = {"status": "PASS" if all(v["status"] == "PASS" for v in receipts.values()) else "PARTIAL",
                         "native_map": table, "reset_codes": resets, "matched_shared_state_count": len(matches),
                         "tool_checks": receipts, "inputs_sha256": {filename: sha256(out / filename)
                                                                    for filename in (net, f"{name}.sv")}}
    save_json(out / "results.json", {"scope": "Local reset establishes legal binary/one-hot pairs; prove encoding closure and ordinary module outputs separately.",
                                    "proofs": results, "native_recode_log_sha256": sha256(recode_log),
                                    "pre_fsm_sha256": sha256(stages / "pre_fsm.json"), "width_sha256": sha256(stages / "width.json")})
    print({k: {"status": v["status"], "bounds": {t: r["status"] for t, r in v.get("tool_checks", {}).items()},
               "reason": v.get("reason")} for k, v in results.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stages", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.stages.resolve(), args.out.resolve())

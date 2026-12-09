"""Verify the reached local historical cover frames independently of the cover batch verdict."""
import argparse
from pathlib import Path

from rtl_engine.execution import save_json, sha256
from rtl_engine.state_alignment import STATE_PORT
from scripts.run_ec09_core import read

TARGETS = {"__seq_ready", "__seq_past_valid", "__seq_phase", "__seq_previous_rst_ni",
           "rst_ni", "clk_i", "scan_cg_en_i", f"__seq_gold_{STATE_PORT}", f"__seq_gate_{STATE_PORT}"}


def read_frame(path, requested):
    scopes, signals, frame = [], {}, {}
    def complete():
        if "smt_step" not in frame or int(frame["smt_step"], 2) != requested:
            return None
        if set(frame) != TARGETS | {"smt_step"} or any(set(bits) - {"0", "1"} for bits in frame.values()):
            raise ValueError("Missing or undefined cover signals")
        return frame
    with path.open() as stream:
        for line in stream:
            tokens = line.split()
            if line.startswith("$scope"):
                scopes.append(tokens[2])
            elif line.startswith("$upscope"):
                scopes.pop()
            elif line.startswith("$var") and (
                    (scopes == ["rtl_engine_seq_miter"] and tokens[4] in TARGETS)
                    or (not scopes and tokens[4] == "smt_step")):
                signals[tokens[3]] = tokens[4]
            elif line.startswith("#"):
                result = complete()
                if result is not None:
                    return result
            elif len(tokens) == 2 and tokens[0].startswith("b") and tokens[1] in signals:
                frame[signals[tokens[1]]] = tokens[0][1:]
            elif len(tokens) == 1 and tokens[0][:1] in {"0", "1", "x", "z"} and tokens[0][1:] in signals:
                frame[signals[tokens[0][1:]]] = tokens[0][0]
    result = complete()
    if result is None:
        raise ValueError(f"Requested step {requested} is absent")
    return result


def verify(path):
    receipt = read(path / "results.json")
    role_models = {role: read(Path(model))["modules"] for model in receipt["model_files"]
                   for role in ("gold", "gate") if Path(model).stem == role}
    for model, digest in receipt["model_files"].items():
        if sha256(Path(model)) != digest:
            raise ValueError("Historical first model SHA differs")
    samples = {}
    for name, logical in receipt["results"].items():
        proof = logical["prove"]
        if proof["status"] != "PASS" or not proof["basecase_passed"] or not proof["induction_passed"]:
            raise ValueError("Local proof did not pass base and induction")
        native = path / f"{name}_cover/cover"
        witness = native / "engine_0/trace0.vcd"
        step = 11 if name == "latch_hold_when_closed" else 9
        frame = read_frame(witness, step)
        if frame["__seq_ready"] != "1" or frame["__seq_past_valid"] != "1":
            raise ValueError("Ready/past-valid guard absent at VCD frame")
        if step == 9:
            if [frame[key] for key in ("__seq_phase", "rst_ni", "__seq_previous_rst_ni", "clk_i")] != ["01", "0", "0", "0"]:
                raise ValueError("Witness does not exercise the reset low phase")
        elif frame["__seq_phase"] != "11" or frame["clk_i"] != "1":
            raise ValueError("Witness does not exercise the high phase")
        fields = {key: value for key, value in frame.items() if not key.endswith(STATE_PORT)}
        samples[name] = {"status": "REACHED", "step": step, "guard_values": fields, "trace_sha256": sha256(witness),
                         "cover_batch_status": logical["cover"]["status"], "native_log_sha256": sha256(native / "logfile.txt")}
    signals = {}
    wanted = set(index for spec in receipt["groups"].values() for index in spec["q_bits"]) | {receipt["latch_state_index"]}
    for role, model in role_models.items():
        top, = model.values()
        vector = top["ports"][STATE_PORT]["bits"]
        reverse = {}
        for index in sorted(wanted):
            key = vector[index]
            aliases = [[label, offset] for label, net in top["netnames"].items()
                       for offset, bit in enumerate(net["bits"]) if bit == key and not label.startswith("$") and label != STATE_PORT]
            reverse[str(index)] = {"model_bit": key, "observation": f"{STATE_PORT}[{index}]", "aliases": aliases}
        signals[role] = reverse
    save_json(path / "cover-and-state-audit.json", {"status": "PASS", "target_covers": samples,
                                                   "historical_source_target_signals": signals,
                                                   "historical_feedback_induction": "PARTIAL",
                                                   "input_receipt_sha256": sha256(path / "results.json")})
    print({k: v["step"] for k, v in samples.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feedback", type=Path)
    verify(parser.parse_args().feedback.resolve())

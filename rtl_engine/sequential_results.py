"""SBY proof evidence and complete primary-input trace parsing."""
from pathlib import Path
import re
from .asynchronous_timing import initial_steps, is_asynchronous, validate_samples


def classify_sby(directory, returncode, *, mode="prove", timed_out=False, engine="smtbmc bitwuzla"):
    directory = Path(directory)
    status_file = directory / "status"
    words = status_file.read_text().split() if status_file.is_file() else []
    status = words[0].upper() if words else None
    def read(name):
        path = directory / "engine_0" / name
        return path.read_text(errors="replace") if path.is_file() else ""
    base, induction = read("logfile_basecase.txt"), read("logfile_induction.txt")
    trace = directory / "engine_0/trace.vcd"
    evidence = {"sby_status": status, "mode": mode, "returncode": returncode,
                "basecase_passed": bool(re.search(r"Status: passed", base, re.I)),
                "induction_passed": "Temporal induction successful" in induction,
                "counterexamples": [str(trace)] if trace.is_file() and trace.stat().st_size else []}
    def result(value, reason):
        return {"status": value, "reason": reason, **evidence}
    if timed_out or status == "TIMEOUT":
        return result("TIMEOUT", "Proof process or solver time limit reached")
    if returncode is None or returncode < 0 or status not in {"PASS", "FAIL", "UNKNOWN", "ERROR"}:
        return result("ERROR", "Missing, abnormal or unrecognized SBY completion evidence")
    if status == "ERROR":
        return result("ERROR", "SBY reports an engine/tool error")
    if status == "PASS" and returncode == 0:
        if mode == "cover":
            log = read("logfile.txt")
            if "Reached cover statement" in log:
                return result("PASS", "Post-reset comparison is reachable")
            return result("ERROR", "Cover PASS lacks a reached cover statement")
        if mode == "prove" and engine == "abc pdr":
            logfile = directory / "logfile.txt"
            summary = logfile.read_text(errors="replace") if logfile.is_file() else ""
            if re.search(r"\bProperty proved\.", read("logfile.txt")) and "(abc pdr) returned PASS" in summary:
                evidence["pdr_invariant_proved"] = True
                evidence["method"] = "ABC PDR unbounded safety"
                return result("PASS", "Native PDR established the exact safety property")
            return result("UNKNOWN", "PDR completion lacks native invariant evidence")
        if mode == "prove" and evidence["basecase_passed"] and evidence["induction_passed"]:
            return result("PASS", "Base case and temporal induction establish the stated safety contract")
        return result("UNKNOWN", "Bounded success or missing induction does not establish unbounded equivalence")
    if status == "PASS" or returncode == 0:
        return result("ERROR", "Process completion disagrees with SBY status")
    if mode == "prove" and status == "FAIL" and evidence["counterexamples"] and "BMC failed!" in base and "Assert failed" in base:
        return result("FAIL", "Reachable base-case failure with a counterexample; original RTL replay is still required")
    return result("UNKNOWN", "Proof/cover incomplete; induction-only failures are not functional counterexamples")


def trace_samples(path, ports, context):
    """Only accept complete SMTBMC top inputs, not guessed cutpoint values."""
    path = Path(path)
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Trace exceeds the replay size limit")
    scope, names, widths, frames, changes = [], {}, {}, [], {}
    step_id = None
    def finish():
        if step_id in changes:
            frames.append(dict(changes))
    for line in path.read_text().splitlines():
        words = line.split()
        if line.startswith("$scope"):
            scope.append(words[2])
        elif line.startswith("$upscope"):
            scope.pop()
        elif line.startswith("$var"):
            code, name = words[3], words[4].lstrip("\\")
            if name == "smt_step" and not scope:
                step_id = code
            if scope == ["rtl_engine_seq_miter"]:
                names[name], widths[name] = code, int(words[2])
        elif line.startswith("#"):
            finish()
            changes = {}
        elif len(words) == 2 and line.startswith("b"):
            changes[words[1]] = words[0][1:]
        elif line and line[0] in "01xz" and not line.startswith("$"):
            changes[line[1:]] = line[0]
    finish()
    inputs = {name: p for name, p in ports.items() if p["direction"] == "input"
              and (is_asynchronous(context) or name != context["clock"]["port"])}
    outputs = context["comparison"]["outputs"]
    required = {**inputs, **{"__seq_gold_" + n: ports[n] for n in outputs},
                **{"__seq_gate_" + n: ports[n] for n in outputs}}
    if not frames or any(name not in names or widths[name] != port["width"] for name, port in required.items()):
        raise ValueError("Trace is missing a top-level input/output or has an inconsistent width")
    samples = []
    for index, frame in enumerate(frames):
        # SMTBMC appends a terminal clock marker without a new input/state sample.
        if index == len(frames) - 1 and not any(names[n] in frame for n in required):
            continue
        if int(frame[step_id], 2) != len(samples):
            raise ValueError("Trace steps are not contiguous from initialization")
        values = {}
        for name, port in required.items():
            bits = frame.get(names[name], "")
            if not bits or len(bits) > port["width"] or set(bits) - set("01xz"):
                raise ValueError("Incomplete or malformed trace sample")
            value = None if set(bits) - set("01") else int(bits, 2)
            if name in inputs and value is None:
                raise ValueError("Unknown primary inputs cannot be replayed")
            values[name] = value
        samples.append({"step": len(samples), "inputs": {n: values[n] for n in inputs},
                        "formal_outputs": {role: {n: values[f"__seq_{prefix}_{n}"] for n in outputs}
                                           for role, prefix in [("reference", "gold"), ("candidate", "gate")]}})
    initial = initial_steps(context)
    if len(samples) <= initial:
        raise ValueError("Trace has no post-reset comparison")
    for row in samples:
        if row["step"] < initial and row["inputs"][context["reset"]["port"]] != context["reset"]["active_level"]:
            raise ValueError("Trace violates the initial reset sequence")
        if any(row["inputs"].get(n) != v for n, v in context["environment"]["constant_inputs"].items()):
            raise ValueError("Trace violates the stated environment")
    if is_asynchronous(context):
        validate_samples(samples, context)
    return samples

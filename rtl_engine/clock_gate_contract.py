"""Versioned, deliberately small clock-gate event contract; no core/STA claim."""
from dataclasses import dataclass
import json
import math
from pathlib import Path

from .configuration import Candidate, identifier, source_set
from .sequential_contract import exact_fields
from .execution import sha256


EVENT_CONTEXT = {
    "schema_version": 1,
    "model": "transparent_low_clock_gate_four_phase",
    "clock_pattern": [0, 0, 1, 1],
    "enable_scan_changes": "stable_clock_only",
    "sampling": "after_settle_each_microstep",
    "comparison_start": "after_first_low_observation",
    "dut_initial_state": "unconstrained",
    "root_clock": "free_running",
    "fairness": "none",
    "latency_cycles": 0,
}


@dataclass(frozen=True)
class ClockGateConfig:
    path: Path
    name: str
    top: str
    reference: object
    candidates: tuple
    signals: dict
    proof_context: dict
    reference_lint_acceptance: object
    timeout_seconds: float
    formal_depth: int
    schema_version: int = 1
    frontend: str = "yosys"
    measurement: object = None
    lint_policy: object = None

    @property
    def parameters(self):
        return {}

    def as_dict(self):
        return {"schema_version": 1, "kind": "clock_gate_event_equivalence", "name": self.name,
                "top": self.top, "reference": self.reference.as_dict(), "signals": self.signals,
                "candidates": [{"name": c.name, "source_set": c.source_set.as_dict(),
                                "expected_equivalence": c.expected_equivalence} for c in self.candidates],
                "proof_context": self.proof_context,
                "reference_lint_acceptance": self.reference_lint_acceptance,
                "limits": {"timeout_seconds": self.timeout_seconds, "formal_depth": self.formal_depth}}


def load_clock_gate_config(path):
    path = Path(path).resolve()
    data = json.loads(path.read_text())
    exact_fields(data, {"schema_version", "kind", "name", "top", "reference", "candidates",
                        "signals", "proof_context", "reference_lint_acceptance", "limits"}, "clock gate experiment")
    if type(data["schema_version"]) is not int or data["schema_version"] != 1 or data["kind"] != "clock_gate_event_equivalence":
        raise ValueError("Expected clock_gate_event_equivalence schema_version=1")
    context = data["proof_context"]
    if (context != EVENT_CONTEXT or type(context.get("schema_version")) is not int
            or type(context.get("latency_cycles")) is not int
            or any(type(v) is not int for v in context.get("clock_pattern", []))):
        raise ValueError("The complete clock-gate event context must be explicit and unchanged")
    exact_fields(data["signals"], {"clock", "enable", "scan", "output"}, "signals")
    signals = {key: identifier(value, "signal") for key, value in data["signals"].items()}
    if len(set(signals.values())) != 4:
        raise ValueError("Clock, enable, scan and output must be distinct ports")
    exact_fields(data["limits"], {"timeout_seconds", "formal_depth"}, "limits")
    timeout, depth = data["limits"]["timeout_seconds"], data["limits"]["formal_depth"]
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 3600:
        raise ValueError("timeout_seconds must be finite and in (0, 3600]")
    if type(depth) is not int or not 20 <= depth <= 100:
        raise ValueError("formal_depth must allow stop/restart covers and be in [20, 100]")
    entries = data["candidates"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= 32:
        raise ValueError("Between 1 and 32 candidates are required")
    candidates, names = [], {"reference"}
    for entry in entries:
        exact_fields(entry, {"name", "source_set", "expected_equivalence"}, "candidate")
        name = identifier(entry["name"], "candidate name")
        if name in names or entry["expected_equivalence"] not in {"PASS", "FAIL"}:
            raise ValueError("Unique candidate names and PASS/FAIL expectations required")
        names.add(name)
        candidates.append(Candidate(name, source_set(entry["source_set"], path.parent), entry["expected_equivalence"]))
    reference = source_set(data["reference"], path.parent)
    acceptance = data["reference_lint_acceptance"]
    if acceptance is not None:
        exact_fields(acceptance, {"schema_version", "code", "file", "source_sha256", "max_count", "reason"}, "reference_lint_acceptance")
        members = {m.relative_path: m.path for m in reference.members}
        if (type(acceptance["schema_version"]) is not int or acceptance["schema_version"] != 1
                or acceptance["code"] != "COMBDLY" or not isinstance(acceptance["file"], str) or acceptance["file"] not in members
                or acceptance["source_sha256"] != sha256(members[acceptance["file"]])
                or type(acceptance["max_count"]) is not int or acceptance["max_count"] != 1
                or not isinstance(acceptance["reason"], str) or not acceptance["reason"].strip() or len(acceptance["reason"]) > 1000):
            raise ValueError("Only one source-pinned reference COMBDLY may be accepted in this event-proof flow")
    return ClockGateConfig(path, identifier(data["name"], "name"), identifier(data["top"], "top"),
                           reference, tuple(candidates), signals, context, acceptance, float(timeout), depth)


def validate_clock_gate_design(design, config, *, reference=False):
    module = design["modules"][config.top]
    ports = module["ports"]
    expected = {value: "output" if key == "output" else "input" for key, value in config.signals.items()}
    if set(ports) != set(expected) or any(len(p["bits"]) != 1 or p["direction"] != expected[n] for n, p in ports.items()):
        raise ValueError("Clock-gate scope requires exactly three scalar inputs and one scalar output")
    for item in [module, *module.get("netnames", {}).values()]:
        if any(k in item.get("attributes", {}) for k in ("init", "blackbox", "whitebox")):
            raise ValueError("Initial state or opaque clock-gate models are unsupported")
    allowed = {"$and", "$or", "$not", "$logic_not", "$logic_and", "$logic_or", "$dlatch"}
    clock = ports[config.signals["clock"]]["bits"]
    latches = []
    for cell in module.get("cells", {}).values():
        if cell["type"] not in allowed:
            raise ValueError("Only simple combinational logic and a scalar clock-controlled latch are supported")
        if cell["type"] == "$dlatch":
            if len(cell["connections"]["Q"]) != 1 or cell["connections"]["EN"] != clock:
                raise ValueError("Latch must be scalar and directly controlled by the declared clock")
            latches.append(cell)
    if len(latches) > 1 or (reference and (len(latches) != 1 or int(latches[0]["parameters"]["EN_POLARITY"], 2) != 0)):
        raise ValueError("Reference requires one uninitialized transparent-low latch")
    return {"ports": {n: {"direction": p["direction"], "width": 1} for n, p in ports.items()},
            "latch_count": len(latches), "state_bits": len(latches),
            "cell_types": sorted({c["type"] for c in module.get("cells", {}).values()})}

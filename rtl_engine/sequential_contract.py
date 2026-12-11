"""A deliberately bounded input language for single-clock proof contracts."""
from dataclasses import dataclass
import json
import math
from pathlib import Path

from .configuration import Candidate, SourceSet, identifier, keys, source_set
from .asynchronous_timing import TIMING_CONTRACT, initial_steps, is_asynchronous


@dataclass(frozen=True)
class SequentialConfig:
    path: Path
    name: str
    top: str
    reference: SourceSet
    candidates: tuple[Candidate, ...]
    parameters: dict
    proof_context: dict
    timeout_seconds: float
    depth: int
    frontend: str = "yosys"
    schema_version: int = 1
    measurement: object = None

    def as_dict(self):
        result = {"schema_version": self.schema_version, "kind": "sequential_equivalence", "name": self.name, "top": self.top,
                "reference": self.reference.as_dict(), "parameters": self.parameters,
                "candidates": [{"name": c.name, "source_set": c.source_set.as_dict(),
                                "expected_equivalence": c.expected_equivalence} for c in self.candidates],
                "proof_context": self.proof_context, "frontend": self.frontend,
                "limits": {"timeout_seconds": self.timeout_seconds, "depth": self.depth}}
        if self.measurement is not None:
            result["measurement"] = self.measurement.as_dict()
        return result


def exact_fields(value, fields, name):
    keys(value, fields, name)
    if set(value) != set(fields):
        raise ValueError(f"{name}: all fields must be explicit: {sorted(fields)}")


def load_sequential_config(path, *, allow_empty_candidates=False):
    path = Path(path).resolve()
    data = json.loads(path.read_text())
    measurement_data = data.pop("measurement", None)
    frontend = data.pop("frontend", "yosys")
    if frontend not in ("yosys", "slang"):
        raise ValueError("frontend must be yosys or slang")
    exact_fields(data, {"schema_version", "kind", "name", "top", "reference", "candidates", "parameters",
                        "proof_context", "limits"}, "sequential experiment")
    version = data["schema_version"]
    if type(version) is not int or version not in (1, 2) or data["kind"] != "sequential_equivalence":
        raise ValueError("Expected sequential_equivalence schema_version=1 or 2")
    context = data["proof_context"]
    fields = {"clock", "reset", "initial_state", "comparison", "environment"}
    if isinstance(context, dict) and "proof_engine" in context:
        if version != 1 or context["proof_engine"] != "abc_pdr":
            raise ValueError("ABC PDR requires the synchronous proof contract")
        fields.add("proof_engine")
    exact_fields(context, fields | ({"timing"} if version == 2 else set()), "proof_context")
    clock, reset, comparison, environment = (context[key] for key in ("clock", "reset", "comparison", "environment"))
    exact_fields(clock, {"port", "edge"}, "clock")
    exact_fields(reset, {"port", "kind", "active_level", "initial_cycles", "after_initial"}, "reset")
    exact_fields(comparison, {"outputs", "latency_cycles", "sampling", "start"}, "comparison")
    exact_fields(environment, {"constant_inputs", "other_inputs", "fairness"}, "environment")
    identifier(clock["port"], "clock port")
    identifier(reset["port"], "reset port")
    if clock["edge"] != "posedge" or clock["port"] == reset["port"]:
        raise ValueError("One distinct posedge clock and reset are required")
    if version == 1 and (reset["kind"] != "synchronous" or reset["after_initial"] != "unconstrained"):
        raise ValueError("Version 1 requires synchronous reset, unconstrained after the initial sequence")
    if version == 2:
        if reset["kind"] != "asynchronous" or reset["after_initial"] != "subject_to_timing":
            raise ValueError("Version 2 requires asynchronous reset and explicit timing constraints")
        if (context["timing"] != TIMING_CONTRACT
                or any(type(value) is not int for value in context["timing"]["clock_pattern"])):
            raise ValueError("The complete four-phase timing contract must be explicit and unchanged")
    if type(reset["active_level"]) is not int or reset["active_level"] not in (0, 1):
        raise ValueError("reset.active_level must be integer 0 or 1")
    if type(reset["initial_cycles"]) is not int or not 1 <= reset["initial_cycles"] <= 8:
        raise ValueError("reset.initial_cycles must be in [1, 8]")
    initial_state = context["initial_state"]
    if (initial_state != "unconstrained" and
            (version != 1 or initial_state != "declared_or_unconstrained")):
        raise ValueError("Unsupported initial-state policy for the versioned proof contract")
    if (type(comparison["latency_cycles"]) is not int or comparison["latency_cycles"] != 0
            or comparison["sampling"] != ("after_settle_each_microstep" if version == 2 else "before_rising_edge")
            or comparison["start"] != "after_initial_reset"):
        raise ValueError("Only zero-latency comparison under the versioned sampling contract is supported")
    outputs = comparison["outputs"]
    if not isinstance(outputs, list) or not outputs or any(not isinstance(p, str) for p in outputs) or len(set(outputs)) != len(outputs):
        raise ValueError("comparison.outputs must be a nonempty unique list")
    for name in outputs:
        identifier(name, "comparison output")
    if environment["other_inputs"] != "unconstrained_binary" or environment["fairness"] != "none":
        raise ValueError("Only binary inputs without fairness assumptions are supported")
    constants = environment["constant_inputs"]
    keys(constants, set(constants) if isinstance(constants, dict) else set(), "constant_inputs")
    for name, value in constants.items():
        identifier(name, "constant input")
        if name in {clock["port"], reset["port"]} or type(value) is not int or value < 0:
            raise ValueError("Only nonnegative data-input constants are supported; clock/reset are reserved")
    parameters = data["parameters"]
    keys(parameters, set(parameters) if isinstance(parameters, dict) else set(), "parameters")
    for name, value in parameters.items():
        identifier(name, "parameter")
        if type(value) is not int or not -(2**31) <= value < 2**31:
            raise ValueError("Parameters must be signed 32-bit integers")
    exact_fields(data["limits"], {"timeout_seconds", "depth"}, "limits")
    timeout, depth = data["limits"]["timeout_seconds"], data["limits"]["depth"]
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 3600:
        raise ValueError("timeout_seconds must be finite and in (0, 3600]")
    minimum_depth = initial_steps(context) + (8 if version == 2 else 2)
    if type(depth) is not int or not minimum_depth <= depth <= 100:
        raise ValueError("depth must allow reset and post-reset observation, and be at most 100")
    entries = data["candidates"]
    if not isinstance(entries, list) or len(entries) > 32 or (not allow_empty_candidates and not entries):
        raise ValueError("Between 1 and 32 candidates are required")
    candidates, names = [], {"reference"}
    for entry in entries:
        exact_fields(entry, {"name", "source_set", "expected_equivalence"}, "candidate")
        name = identifier(entry["name"], "candidate name")
        if name in names or entry["expected_equivalence"] not in {"PASS", "FAIL"}:
            raise ValueError("Candidate names must be unique and expectations PASS or FAIL")
        names.add(name)
        candidates.append(Candidate(name, source_set(entry["source_set"], path.parent), entry["expected_equivalence"]))
    from .technology_config import load_measurement
    measurement = load_measurement(measurement_data, path.parent) if measurement_data is not None else None
    if measurement is not None and (version != 1 or measurement.clock["port"] != clock["port"]):
        raise ValueError("Initial sequential STA requires the synchronous proof clock and version 1 contract")
    return SequentialConfig(path, identifier(data["name"], "name"), identifier(data["top"], "top"),
                            source_set(data["reference"], path.parent), tuple(candidates), dict(parameters),
                            context, float(timeout), depth, frontend=frontend, schema_version=version, measurement=measurement)


def validate_design(design, top, context):
    """Reject unsupported state/clock models instead of silently abstracting them."""
    module = design["modules"][top]
    ports = {name: {"direction": item["direction"], "width": len(item["bits"]), "signed": item.get("signed", 0)}
             for name, item in module["ports"].items()}
    for name, port in ports.items():
        identifier(name, "RTL port")
        if name.startswith("__seq_") or port["direction"] not in {"input", "output"} or not 1 <= port["width"] <= 256:
            raise ValueError("Unsupported port, reserved prefix, direction or width")
    clock, reset = context["clock"]["port"], context["reset"]["port"]
    for name in (clock, reset):
        if name not in ports or ports[name]["direction"] != "input" or ports[name]["width"] != 1:
            raise ValueError("Clock and reset must be scalar input ports")
    for name in context["comparison"]["outputs"]:
        if name not in ports or ports[name]["direction"] != "output":
            raise ValueError("Comparison target must be an output port")
    for name, value in context["environment"]["constant_inputs"].items():
        if name not in ports or ports[name]["direction"] != "input" or value >= 2**ports[name]["width"]:
            raise ValueError("Environment constant does not fit its input port")
    initialized = [wire for wire in module.get("netnames", {}).values() if "init" in wire.get("attributes", {})]
    if module.get("memories") or (initialized and context["initial_state"] != "declared_or_unconstrained"):
        raise ValueError("Memories and initialized DUT state are outside this proof contract")
    if any(not isinstance(wire["attributes"]["init"], str)
           or len(wire["attributes"]["init"]) != len(wire["bits"])
           or set(wire["attributes"]["init"]) - {"0", "1", "x"} for wire in initialized):
        raise ValueError("Unsupported initialized state representation")
    clock_bit = module["ports"][clock]["bits"]
    state = 0
    for cell in module.get("cells", {}).values():
        kind = cell["type"]
        if kind == "$scopeinfo":
            continue
        if kind == "$dff" or (kind == "$adff" and is_asynchronous(context)):
            if cell["connections"]["CLK"] != clock_bit or int(str(cell["parameters"]["CLK_POLARITY"]), 2) != 1:
                raise ValueError("Multiple, derived or falling-edge clocks are outside the proof contract")
            state += len(cell["connections"]["Q"])
            if kind == "$adff":
                if (cell["connections"]["ARST"] != module["ports"][reset]["bits"]
                        or int(str(cell["parameters"]["ARST_POLARITY"]), 2) != context["reset"]["active_level"]):
                    raise ValueError("Asynchronous reset source/polarity differs from the explicit contract")
        elif (not kind.startswith("$") or _unsupported_state_or_formal(kind)):
            raise ValueError(f"Unsupported state, memory, blackbox or DUT formal cell: {kind}")
        # In single-clock formal mode the clock must not be used as ordinary data.
        for port, bits in cell.get("connections", {}).items():
            if port == "CLK" and kind in {"$dff", "$adff"}:
                continue
            if any(bit in clock_bit for bit in bits):
                raise ValueError("Clock used as data or in gating logic is outside the proof contract")
    if any(any(bit in clock_bit for bit in module["ports"][p]["bits"])
           for p in ports if p != clock):
        raise ValueError("Clock aliases another top-level port")
    if not state:
        raise ValueError("Sequential validation requires at least one state bit")
    return ports, state


def _unsupported_state_or_formal(kind):
    return any(token in kind.lower() for token in ("ff", "latch", "mem", "any", "all", "assert", "assume", "cover", "initstate", "fair", "live", "$sr", "$check"))

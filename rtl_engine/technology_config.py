"""Pinned Liberty metadata and an optional post-synthesis measurement contract."""
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from functools import lru_cache

from .configuration import identifier, keys
from .execution import sha256


def groups(text, kind):
    pattern = re.compile(r"\b" + kind + r'\s*\(\s*"?([A-Za-z0-9_.$]+)"?\s*\)\s*\{')
    for match in pattern.finditer(text):
        start, depth, quoted, escaped = match.end(), 1, False, False
        index = start
        while index < len(text) and depth:
            char = text[index]
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
            elif char == '"':
                quoted = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
            index += 1
        if depth:
            raise ValueError("Unbalanced Liberty group")
        yield match[1], text[start:index-1]


def attribute(text, name):
    match = re.search(r"\b" + name + r'\s*:\s*"?([^;"\n]+)"?\s*;', text)
    if not match:
        raise ValueError(f"Liberty is missing {name}")
    return match[1].strip()


@lru_cache(maxsize=8)
def read_liberty(path, digest):
    text = Path(path).read_text()
    text = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
    cells = {}
    for name, body in groups(text, "cell"):
        area = float(attribute(body, "area"))
        if not math.isfinite(area) or area < 0 or name in cells:
            raise ValueError("Invalid/duplicate Liberty cell area")
        pins = {pin: attribute(pin_body, "direction") for pin, pin_body in groups(body, "pin")}
        if set(pins.values()) - {"input", "output", "inout", "internal"}:
            raise ValueError("Unsupported Liberty pin model")
        cells[name] = {"area_um2": area, "pins": {p: d for p, d in pins.items() if d != "internal"},
                       "has_three_state": bool(re.search(r'\bthree_state\s*:',body))}
    if not cells:
        raise ValueError("Liberty contains no supported cells")
    cap = re.search(r'capacitive_load_unit\s*\(\s*1\s*,\s*ff\s*\)', text)
    if attribute(text, "time_unit") != "1ns" or not cap:
        raise ValueError("Initial backend requires Liberty units 1ns and 1fF")
    return {"cells": cells, "revision": attribute(text, "revision"),
            "pvt": {"process": float(attribute(text, "nom_process")),
                    "voltage_v": float(attribute(text, "nom_voltage")),
                    "temperature_c": float(attribute(text, "nom_temperature"))}}


@dataclass(frozen=True)
class MeasurementSpec:
    technology_path: Path
    technology: dict
    liberty: Path
    liberty_data: dict
    sdc: Path
    sdc_sha256: str
    technology_sha256: str
    clock: dict
    mapping: dict
    objective: dict

    def as_dict(self):
        return {"schema_version": 1, "technology": self.technology, "technology_path": str(self.technology_path),
                "technology_sha256": self.technology_sha256, "sdc": str(self.sdc), "sdc_sha256": self.sdc_sha256,
                "clock": self.clock, "mapping": self.mapping, "objective": self.objective,
                "measurement_level": "post_synthesis_sta_no_parasitics", "power": None}

    def unchanged(self):
        return all(path.is_file() and sha256(path) == expected for path, expected in [
            (self.liberty, self.technology["liberty_sha256"]), (self.sdc, self.sdc_sha256),
            (self.technology_path, self.technology_sha256)])


def finite_number(value, name, *, positive=False):
    if type(value) not in (int, float) or not math.isfinite(value) or (positive and value <= 0):
        raise ValueError(f"{name} must be a finite {'positive ' if positive else ''}number")


def load_measurement(data, base):
    keys(data, {"technology", "sdc", "clock", "mapping", "objective"}, "measurement")
    if set(data) != {"technology", "sdc", "clock", "mapping", "objective"}:
        raise ValueError("All measurement contract fields must be explicit")
    if any(not isinstance(data[key], str) or not data[key] for key in ("technology", "sdc")):
        raise ValueError("Technology/SDC paths must be nonempty strings")
    technology_path, sdc = (base / data[key] for key in ("technology", "sdc"))
    if not technology_path.is_file() or not sdc.is_file() or not sdc.read_text().strip():
        raise ValueError("Technology configuration or SDC is missing/empty")
    allowed_sdc = {"create_clock", "set_input_delay", "set_output_delay", "set_input_transition", "set_load",
                   "set_clock_uncertainty", "set_clock_transition"}
    for line in sdc.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.split()[0] not in allowed_sdc or any(c in line for c in (";", "$", "\\")):
            raise ValueError("Initial SDC contract supports explicit clocks/IO/load/uncertainty only; no exceptions or scripts")
        for nested in re.findall(r"\[([^\[\]]*)\]", line):
            if not nested.split() or nested.split()[0] not in {"get_ports", "get_clocks", "all_inputs", "all_outputs"}:
                raise ValueError("Unsupported nested SDC command")
    technology = json.loads(technology_path.read_text())
    required = {"schema_version", "name", "version", "source_url", "source_revision", "liberty_path", "liberty_sha256", "pvt", "area_unit"}
    keys(technology, required, "technology")
    if set(technology) != required or type(technology["schema_version"]) is not int or technology["schema_version"] != 1:
        raise ValueError("Unsupported technology schema")
    if technology["area_unit"] != "um2" or not re.fullmatch(r"[0-9a-f]{64}", technology["liberty_sha256"]):
        raise ValueError("Technology requires a pinned Liberty SHA-256 and explicit um2 area unit")
    liberty = (technology_path.parent / technology["liberty_path"]).resolve()
    if not liberty.is_file() or sha256(liberty) != technology["liberty_sha256"]:
        raise ValueError("Liberty is missing or its SHA-256 differs from the technology lock")
    parsed = read_liberty(str(liberty), technology["liberty_sha256"])
    if technology["pvt"] != parsed["pvt"]:
        raise ValueError("Declared PVT differs from Liberty nominal conditions")
    clock, mapping, objective = (data[key] for key in ("clock", "mapping", "objective"))
    keys(clock, {"name", "port", "period_ns"}, "measurement.clock")
    if set(clock) != {"name", "port", "period_ns"}:
        raise ValueError("Clock name, port (or null for virtual) and period must be explicit")
    identifier(clock["name"], "measurement clock")
    if clock["port"] is not None:
        identifier(clock["port"], "measurement clock port")
    finite_number(clock["period_ns"], "Clock period", positive=True)
    keys(mapping, {"driving_cell", "load_ff", "target_delay_ps"}, "mapping")
    if set(mapping) != {"driving_cell", "load_ff", "target_delay_ps"} or mapping["driving_cell"] not in parsed["cells"]:
        raise ValueError("Mapping driver/load/delay must refer to the selected library")
    finite_number(mapping["load_ff"], "Mapping load", positive=True)
    finite_number(mapping["target_delay_ps"], "ABC target delay", positive=True)
    keys(objective, {"metric", "max_delay_ns", "min_worst_slack_ns", "min_hold_slack_ns"}, "objective")
    if set(objective) != {"metric", "max_delay_ns", "min_worst_slack_ns", "min_hold_slack_ns"} or objective["metric"] != "standard_cell_area_um2":
        raise ValueError("Initial objective is standard_cell_area_um2 with explicit timing limits")
    finite_number(objective["max_delay_ns"], "Maximum data arrival", positive=True)
    finite_number(objective["min_worst_slack_ns"], "Minimum setup slack")
    finite_number(objective["min_hold_slack_ns"], "Minimum hold slack")
    return MeasurementSpec(technology_path.resolve(), technology, liberty, parsed, sdc.resolve(), sha256(sdc),
                           sha256(technology_path), dict(clock), dict(mapping), dict(objective))

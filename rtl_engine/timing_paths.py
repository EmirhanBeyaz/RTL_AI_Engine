"""Versioned OpenSTA timing-path classes and a validated workbench report."""
from collections import defaultdict
from math import isfinite

PATH_CLASSES = {
    "input_output": ("$primary", "[all_outputs]"),
    "input_register": ("$primary", "[all_registers -data_pins]"),
    "register_output": ("[all_registers -clock_pins]", "[all_outputs]"),
    "register_register": ("[all_registers -clock_pins]", "[all_registers -data_pins]"),
}
SCHEMA = "rtl_timing_provenance_v1"


def path_commands(max_per_group, excluded_ports):
    if type(max_per_group) is not int or not 1 <= max_per_group <= 100:
        raise ValueError("Invalid paths per group")
    if not all(port.isidentifier() for port in excluded_ports):
        raise ValueError("Invalid clock/reset name")
    excluded = " ".join(sorted(excluded_ports))
    commands = [
        "set primary {}",
        "foreach pin [all_inputs] {",
        f"  if {{[get_full_name $pin] ni {{{excluded}}}}} {{lappend primary $pin}}",
        "}",
    ]
    for label, (start, end) in PATH_CLASSES.items():
        for side in ("max", "min"):
            commands.append(f"report_checks -from {start} -to {end} -path_delay {side} "
                            f"-group_path_count {max_per_group} -endpoint_path_count 1 -digits 6 "
                            f"-format json > {label}_{side}.json")
    return "\n".join(commands) + "\n"


def timing_rows(native, classification, analysis, slack_band_ns, max_per_group):
    if (classification not in PATH_CLASSES or analysis not in {"setup", "hold"}
            or not 0 <= slack_band_ns <= 20 or not isfinite(slack_band_ns)):
        raise ValueError("Invalid STA path selection")
    by_group = defaultdict(list)
    for record in native["checks"]:
        kind = "max" if analysis == "setup" else "min"
        if record.get("path_type") != kind or "slack" not in record:
            raise ValueError("STA path missing native slack or analysis type")
        value = record["slack"] * 1e9
        if not isfinite(value):
            raise ValueError("STA returned nonfinite slack")
        if record.get("path_group") == "asynchronous":
            continue
        data = record["source_path"]
        arcs = [
            {"from": start["pin"], "to": end["pin"],
             "kind": "cell" if start.get("instance") and start["instance"] == end.get("instance") else "net",
             "arrival_delta_ns": (end["arrival"] - start["arrival"]) * 1e9,
             "instance": end.get("instance"), "net": end.get("net") or start.get("net")}
            for start, end in zip(data, data[1:])
        ]
        group = record["path_group"]
        by_group[group].append({
            "path_class": classification, "analysis": analysis, "path_group": group, "slack_ns": value,
            "startpoint": record["startpoint"], "endpoint": record["endpoint"],
            "launch": {"clock": record.get("source_clock"), "edge": record.get("source_clock_edge"),
                       "path": record.get("source_clock_path", [])},
            "capture": {"clock": record.get("target_clock"), "edge": record.get("target_clock_edge"),
                        "path": record.get("target_clock_path", [])},
            "data_arrival_ns": record.get("data_arrival_time", 0) * 1e9 if "data_arrival_time" in record else None,
            "data_required_ns": record.get("required_time", 0) * 1e9 if "required_time" in record else None,
            "pins": data, "arcs": arcs, "instances": list(dict.fromkeys(n["instance"] for n in data if n.get("instance"))),
        })
    result = []
    if by_group:
        absolute_worst = min(p["slack_ns"] for paths in by_group.values() for p in paths)
        for group in sorted(by_group):
            paths = sorted(by_group[group], key=lambda p: (p["slack_ns"], p["endpoint"], p["startpoint"]))
            for row in paths:
                difference = row["slack_ns"] - absolute_worst
                if difference > slack_band_ns:
                    continue
                row["criticality"] = "CRITICAL" if difference <= 1e-9 else "NEAR_CRITICAL"
                result.append(row)
    return {"available_paths": sum(map(len, by_group.values())), "selected": result,
            "potential_truncation": any(len(paths) >= max_per_group for paths in by_group.values())}


def validate_report(report):
    if not isinstance(report, dict) or report.get("schema") != SCHEMA or report.get("schema_version") != 1:
        raise ValueError("Unsupported timing report schema")
    if not isinstance(report.get("measurement_stages"), dict) or not isinstance(report.get("mapping_coverage"), dict):
        raise ValueError("Missing timing/provenance result sections")
    return report

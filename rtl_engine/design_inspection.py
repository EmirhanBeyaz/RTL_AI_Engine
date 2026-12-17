"""Reference-only elaboration without evaluating optimization candidates."""
from datetime import datetime, timezone
from collections import Counter
import json
from pathlib import Path
from uuid import uuid4

from .configuration import relative_path
from .eda_runner import EDARunner
from .execution import ExecutionStopped, save_json, sha256
from .hardware_knowledge import build_plan, capture_knowledge, write_record
from .hierarchy import build_hierarchy
from .source_snapshot import create_snapshot


def structural_summary(design):
    """Report bit connectivity in elaborated module definitions."""
    modules = {}
    for name, module in sorted(design["modules"].items()):
        operators, drivers, loads = Counter(), Counter(), Counter()
        clock_reset = set()
        registers = latches = 0
        for cell in module.get("cells", {}).values():
            operator = cell["type"]
            if operator.startswith("$"):
                operators[operator] += 1
            connections = cell.get("connections", {})
            directions = cell.get("port_directions", {})
            for port, bits in connections.items():
                use = directions.get(port)
                numbered = [bit for bit in bits if type(bit) is int]
                if use in ("input", "inout"):
                    loads.update(numbered)
                if use in ("output", "inout"):
                    drivers.update(numbered)
            register = operator.startswith(("$dff", "$adff", "$sdff", "$aldff", "$dffe", "$ff"))
            latch = operator.startswith(("$dlatch", "$adlatch"))
            if register:
                registers += len(connections.get("Q", ()))
            if latch:
                latches += len(connections.get("Q", ()))
            if register or latch:
                for role in ("CLK", "ARST", "SRST", "ALOAD", "SET", "CLR", "EN"):
                    if role in connections:
                        clock_reset.add((role, tuple(connections[role])))
        modules[name] = {"operators": dict(operators), "register_bits": registers, "latch_bits": latches,
                         "memories": len(module.get("memories", {})),
                         "clock_reset_ports": [{"pin": role, "bits": bits} for role, bits in sorted(clock_reset, key=repr)],
                         "max_input_pin_loads": max(loads.values(), default=0),
                         "max_output_pin_drivers": max(drivers.values(), default=0)}
    return {"scope": "per_elaborated_module_definition", "modules": modules,
            "fsm": "UNKNOWN", "processor_architecture": "UNKNOWN", "cross_module_clock_domains": "UNKNOWN",
            "whole_design_equivalence": "NOT_RUN", "critical_timing_paths": "NOT_RUN"}


def inspect_design(config, output_root, *, target_file=None, env=None, summarize_structure=False):
    if target_file is not None:
        target_file = relative_path(target_file, "analysis target")
        if target_file not in config.reference.files:
            raise ValueError("Analysis target must be a compiled source file")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex
    directory = Path(output_root).resolve() / run_id
    directory.mkdir(parents=True)
    path = directory / "results.json"
    result = {"schema_version": 1, "kind": "design_inspection", "directory": str(directory),
              "result_path": str(path), "status": "ERROR", "proof": "NOT_RUN", "measurement": "NOT_RUN"}
    try:
        snapshot = create_snapshot(config.reference, directory, "reference")
        runner = EDARunner(config, directory, env=env)
        tool = runner.command(["yosys", "-V"], "yosys-version.log", timeout=15)
        tool["version"] = Path(tool["log"]).read_text().strip()
        recipe = directory / "elaboration.ys"
        recipe.write_text(runner.read_source(snapshot) + f"hierarchy -check -top {config.top}\n"
                          "proc\ncheck -assert\nwrite_json hierarchy.raw.json\n")
        result["elaboration"] = command = runner.command(["yosys", "-Q", "-T", "-s", recipe.name], "elaboration.log")
        result["status"] = command["status"]
        if command["status"] == "PASS":
            parameters = runner.check_top_parameters(snapshot)
            if parameters["status"] != "NOT_RUN":
                result["parameter_binding"] = parameters
            if parameters["status"] not in {"PASS", "NOT_RUN"}:
                result.update(status=parameters["status"], reason=parameters["reason"])
                save_json(path, result)
                return result
            raw = json.loads((directory / "hierarchy.raw.json").read_text())
            hierarchy = directory / "hierarchy.json"
            save_json(hierarchy, build_hierarchy(raw, config.top, top_parameters=config.parameters))
            sealed = {}
            knowledge = capture_knowledge(runner, snapshot, hierarchy, recipe, command, tool, sealed)
            if summarize_structure:
                knowledge["native_structure"] = structural_summary(raw)
            binding = write_record(directory, "hardware_knowledge.json", knowledge, sealed)
            result["hardware_knowledge"] = binding
            result["context_sha256"] = knowledge["context_sha256"]
            if target_file is not None:
                plan = build_plan(knowledge, target_file, evidence=binding)
                result["analysis_plan"] = write_record(directory, "analysis_plan.json", plan, sealed)
            if not snapshot.unchanged(directory) or any(sha256(Path(p)) != h for p, h in sealed.items()):
                raise ValueError("First-bound structural evidence changed during inspection")
            result["source_manifest"] = snapshot.as_dict()
    except ExecutionStopped as error:
        result.update(status=error.status, reason=error.status)
    except (OSError, ValueError, KeyError, TypeError) as error:
        result.update(status="ERROR", reason=str(error))
    save_json(path, result)
    return result

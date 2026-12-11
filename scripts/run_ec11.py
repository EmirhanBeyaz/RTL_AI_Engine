"""Bounded EC-11 system pilot. All reusable instance handling lives in rtl_engine."""
import argparse
import os
from collections import Counter
from datetime import datetime, timezone
from copy import deepcopy
from pathlib import Path
import re
import shlex
import shutil
from time import monotonic
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_manager import fingerprint
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.hierarchy import build_hierarchy
from rtl_engine.instance_optimization import SCHEMA, inspect_instances, specialize
from rtl_engine.rtl_regions import _walk, verify_region_type
from rtl_engine.source_provenance import Sources, _concrete_instances, catalog_instances
from rtl_engine.technology_config import read_liberty
from rtl_engine.technology_measurement import mapped_area
from rtl_engine.timing_paths import PATH_CLASSES, timing_rows
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import binding, require_pass, unchanged, ys
from scripts.run_ec09_r2_transition import local_transition, state_equations
from scripts.run_ec10_pilot import explicit_structure, prove_reset_basis
from scripts.run_ec10_timing import reports

CROSSBAR = "platforms/cv32e40p/cv32e40p_shared_data.sv"
CORE = "cv32e40p_top"
CLOCK_GATE = "CLKGATETST_X1"
EC09 = PROJECT / "artifacts/ec09/20261208-c01-core"
EC10 = PROJECT / "artifacts/ec10/20261209-cv32e40p"
HISTORIC = EC09 / "technology/reference-v2"
SOURCE = "inputs/technology/"
GENERIC_LIMIT = 100
STA_SLACK_BAND = 0.25


def runner(out, timeout=45):
    return EDARunner(SimpleNamespace(timeout_seconds=timeout), out)


def wrapper(top, count, core_ports, shared):
    common = {"clk_i", "rst_ni"}
    wiring = {name: {} for name in core_ports}
    ports, signals, instances = {}, {}, []
    for name, port in core_ports.items():
        shape = port["direction"], len(port["bits"])
        for index in range(count):
            if name in common:
                net = name
            elif name == "hart_id_i":
                net = f"32'd{index}"
            elif shared and name.startswith("data_"):
                signals[name] = shape
                net = f"{name}[{index}]"
            else:
                net = f"c{index}_{name}"
            wiring[name][index] = net
            if "[" not in net and "'" not in net:
                ports[net] = shape
    for index in range(count):
        connections = ", ".join(f".{name}({nets[index]})" for name, nets in wiring.items())
        instances.append(f"  {CORE} #(.COREV_CLUSTER(0), .COREV_PULP(0), .FPU(0), .NUM_MHPMCOUNTERS(1))"
                         f" cpu{index} ({connections});")
    declarations = []
    if shared:
        pins = [".clk_i(clk_i)", ".rst_ni(rst_ni)"]
        for name, (direction, width) in signals.items():
            external = "shared_" + name
            ports[external] = direction, width
            flag = "i" if direction == "output" else "o"
            prefix = name.removeprefix("data_").rsplit("_", 1)[0]
            pins += [f".{prefix}_{flag}({name})", f".{prefix}_{name[-1]}({external})"]
            bus = f" [{width-1}:0]" if width > 1 else ""
            declarations.append(f"  wire [1:0]{bus} {name};")
        instances.append("  cv32e40p_shared_data data_arbiter (" + ", ".join(pins) + ");")
    ports_sv = ",\n".join(f"  {direction} wire " + (f"[{width-1}:0] " if width > 1 else "") + name
                          for name, (direction, width) in ports.items())
    return f"module {top}(\n{ports_sv}\n);\n" + "\n".join(declarations + instances) + "\nendmodule\n"


def frontend(out, top, mode, patches, wrapper_text, shared):
    out.mkdir(parents=True)
    receipt = read(EC10 / "capture/receipt.json")
    base = EC10 / "capture/inputs" / mode
    dst = out / "inputs" / mode
    shutil.copytree(base, dst)
    manifest = read(dst / "source_manifest.json")
    hashes = {name: sha256(dst / name) for name in manifest["file_sha256"]}
    if hashes != manifest["file_sha256"]:
        raise ValueError("Frozen input snapshot differs from its manifest")
    (dst / "source_manifest.json").unlink()
    if mode == "technology" and hashes != receipt["source_files"]:
        raise ValueError("Historical source snapshot SHA differs")
    for patch in patches:
        file = dst / patch["file"]
        if sha256(file) != patch["base_sha256"]:
            raise ValueError("STALE_VARIANT_SOURCE")
        file.write_bytes(patch["bytes"])
        hashes[patch["file"]] = sha256(file)
    args = next(line for line in (HISTORIC / "mapping.ys").read_text().splitlines() if line.startswith("read_slang "))
    tokens = [arg.replace(SOURCE, f"inputs/{mode}/") for arg in shlex.split(args)[1:]
              if (not arg.startswith("-G") or top == CORE)
              and (mode == "technology" or arg != SOURCE + "technology/icg_stub.v")]
    tokens[tokens.index(CORE)] = top
    if wrapper_text:
        wrapper_source = f"platforms/{top}.sv"
        file = dst / wrapper_source
        file.write_text(wrapper_text)
        hashes[wrapper_source] = sha256(file)
        tokens.append(f"inputs/{mode}/{wrapper_source}")
    if shared:
        shutil.copyfile(PROJECT / CROSSBAR, dst / CROSSBAR)
        hashes[CROSSBAR] = sha256(dst / CROSSBAR)
        tokens.append(f"inputs/{mode}/{CROSSBAR}")
    job = runner(out, 45)
    sl = job.command(["slang", "--ast-json", "elaborated.json", "--ast-json-source-info",
                      "--ast-json-detailed-types", *(arg for arg in tokens if arg != "--keep-hierarchy")],
                     "slang.log", measure_resources=True)
    require_pass(sl)
    ast_path = out / "elaborated.json"
    ast = read(ast_path)
    data_sha = sha256(ast_path)
    ast_objects = {str(row["addr"]): row for row in _walk(ast) if "addr" in row}
    ast_sites = _concrete_instances(ast, ast_objects)
    parameters = {".".join(path): {entry["name"]: entry.get("value") for entry in body["members"]
                                  if entry["kind"] == "Parameter" and not entry["isLocal"]}
                  for path, (_, body) in ast_sites.items()}
    if len(parameters) != len(ast_sites):
        raise ValueError("Ambiguous Slang instance path")
    native = ys(job, "native", f"""plugin -i slang
read_slang {' '.join(tokens)}
hierarchy -check -top {top}
proc
opt_clean
check -assert
write_json native.json
""")
    require_pass(native)
    design = read(out / "native.json")
    design["modules"].pop(CLOCK_GATE, None)
    hierarchy = build_hierarchy(design, top)
    configs = {row["instance_path"]: parameters.get(row["instance_path"].replace("/", "."))
               for row in hierarchy["instances"]}
    region_data = catalog_instances(ast, top, design["modules"], Sources(out, f"inputs/{mode}", hashes), data_sha)
    cores = [f"{top}/cpu{i}" for i in range(4 if "quad" in top else 2)] if wrapper_text else []
    groups = {"cores": cores} if cores else {}
    inspection = inspect_instances(design, top, hashes, prefix=f"inputs/{mode}/", parameters=configs,
                                   cores=cores, groups=groups,
                                   regions={"/".join(path): row.get("regions", []) for path, row in region_data.items()})
    save_json(out / "frontend.json", {"source_sha256": hashes, "sources": tokens, "native": native,
                                     "slang": sl, "hashes": binding(out, ("native.json", "elaborated.json", "native.ys"))})
    return design, inspection, region_data


def frozen_candidates():
    reference = EC10 / "capture/inputs/original"
    historical = read(EC09 / "candidate-binding.json")
    decoder = EC09 / "c01.sv"
    if sha256(decoder) != historical["candidate_sha256"]:
        raise ValueError("EC09 compressed decoder SHA differs")
    file = "third_party/cv32e40p/rtl/cv32e40p_compressed_decoder.sv"
    patches = [{"id": "c01", "module": "cv32e40p_compressed_decoder", "file": file,
                "base_sha256": sha256(reference / file), "bytes": decoder.read_bytes()}]
    for row in read(EC10 / "pool.json")["pool"]:
        if row["module"] not in {"cv32e40p_prefetch_controller", "cv32e40p_register_file"}:
            continue
        edit, file = row["edit"], row["target_file"]
        raw = (reference / file).read_bytes()
        start, end = (edit["source"][key] for key in ("start_byte", "end_byte"))
        if sha256(reference / file) != edit["base_target_sha256"] or raw[start:end].decode() != edit["original"]:
            raise ValueError("EC10 source edit no longer matches")
        result = raw[:start] + f"({edit['replacement']})".encode("ascii") + raw[end:]
        patches.append({"id": "prefetch" if "prefetch" in file else "register-file", "file": file,
                        "module": row["module"], "bytes": result, "edit": edit, "sites": row["site_receipts"],
                        "base_sha256": edit["base_target_sha256"]})
    return patches


def bind_operations(gold, gate, patches):
    old, before, old_regions = gold
    new, after, new_regions = gate
    operations, variants = {}, {}
    for patch in patches:
        key = patch["id"]
        rows = [row for row in before["instances"].values()
                if row["file"] == patch["file"] and row["module"] == patch["module"]]
        if not rows or len({row["definition"] for row in rows}) != 1:
            raise ValueError(f"Missing or ambiguous prepared edit: {key}")
        by_path = {}
        for row in rows:
            path = row["instance_path"]
            other = after["instances"][path]
            if (row["parameters"] is None or other["parameters"] != row["parameters"]
                    or other["ports"] != row["ports"] or row["definition"] != other["definition"]
                    or row["sha256"] == other["sha256"] or other["file"] != row["file"]):
                raise ValueError(f"Candidate instance specialization differs: {path}")
            site = tuple(path.split("/"))
            if old_regions[site]["status"] != "EXACT" or new_regions[site]["status"] != "EXACT":
                raise ValueError(f"Unbound Slang instance: {path}")
            if "edit" in patch and not verify_region_type(
                {**patch["edit"], "types": patch["sites"][0]["types"]},
                {"target_sha256": other["sha256"], "regions": other["regions"]}
            ):
                raise ValueError(f"EC10 transformation no longer type-checks: {path}")
            by_path[path] = {"definition": other["definition"], "parameters": other["parameters"],
                             "source_sha256": other["sha256"], "body": new["modules"][other["elaborated_module"]]}
        variants[key] = by_path
        operations[key] = {"definition": rows[0]["definition"], "base_sha256": patch["base_sha256"],
                           "candidate_sha256": next(iter(by_path.values()))["source_sha256"],
                           "parameter_sha256": sorted({fingerprint(row["parameters"]) for row in rows})}
    return operations, variants


def request_for(case, catalog, operations):
    def edit(key, mode, kind="module-definition", core=0):
        location = operations[key]["definition"] if kind == "module-definition" else catalog["core_boundaries"][core]
        return {"operation": key, "scope": {"kind": kind, "id": location}, "policy": mode}
    if case == "D1":
        policy, edits = "shared", [edit("c01", "shared")]
    elif case in {"D2", "D3"}:
        index = int(case == "D3")
        policy, edits = "instance-specific", [edit("c01", "instance-specific", "selected-core", index)]
    elif case == "D4":
        policy = "hybrid"
        edits = [edit("c01", "shared"), edit("prefetch", "instance-specific", "selected-core", 0),
                 edit("register-file", "instance-specific", "selected-core", 1)]
    else:
        raise ValueError(f"Unknown pilot arm: {case}")
    return {"policy": policy, "scope": {"kind": "entire-design", "id": catalog["top"]}, "edits": edits}


def normalize_children(body, row, catalog):
    clone = deepcopy(body)
    for path in row["children"]:
        node = catalog["instances"][path]
        clone["cells"][node["cell"]]["type"] = node["elaborated_module"]
    return clone


def prove(out, old, new, catalog, impact, *, shared):
    job = runner(out)
    results, structural = {}, []
    for n, (path, row) in enumerate(catalog["instances"].items()):
        name = row["elaborated_module"]
        a = old["modules"][name]
        b = new["modules"][impact["materialized"][path]["module"]]
        b = normalize_children(b, row, catalog)
        if path in impact["direct"]:
            results[path] = local_transition(job, f"leaf_{n:02}", a, b, set(old["modules"]))
        else:
            explicit_structure(a, b)
            structural.append(path)
    top = catalog["top"]
    root = old["modules"][top]
    arbiter_reset_bits = None
    for core in catalog["core_boundaries"]:
        node = catalog["instances"][core]
        cell = root["cells"][node["cell"]]
        for pin in ("clk_i", "rst_ni"):
            if cell["connections"][pin] != root["ports"][pin]["bits"]:
                raise ValueError("Core root clock/reset binding differs")
    if shared:
        arbiter_name = root["cells"]["data_arbiter"]["type"]
        arbiter = old["modules"][arbiter_name]
        state = state_equations(arbiter)
        for pin in ("clk_i", "rst_ni"):
            if root["cells"]["data_arbiter"]["connections"][pin] != root["ports"][pin]["bits"]:
                raise ValueError("Arbiter root clock/reset binding differs")
        if not state or any(q["clock"] != arbiter["ports"]["clk_i"]["bits"][0]
                            or q["reset"] != arbiter["ports"]["rst_ni"]["bits"][0] for q in state.values()):
            raise ValueError("Arbiter reset state inventory differs")
        arbiter_reset_bits = len(state)
    reset = {}
    for label, design, key in (("reference", old, "native-reference.json"), ("candidate", new, "native-specialized.json")):
        save_json(out / key, design)
        for index, path in enumerate(catalog["core_boundaries"]):
            folder = out / f"reset-{label}-{index}"
            folder.mkdir()
            name = (impact["materialized"][path]["module"] if label == "candidate" else
                    catalog["instances"][path]["elaborated_module"])
            child_runner = runner(folder)
            reset_cmd = ys(child_runner, "basis", f"""read_json ../{key}
hierarchy -check -top {name}
flatten -noscopeinfo
opt_dff -nodffe
dffunmap
opt_clean
bwmuxmap
check -assert
write_json reset-basis.json
""")
            require_pass(reset_cmd)
            reset[f"{label}-{index}"] = prove_reset_basis(child_runner, reset_cmd, name, ("basis.ys",))
    passed = all(row["status"] == "PASS" for row in results.values())
    result = {"status": "PASS" if passed else "PARTIAL", "local": results, "structural": structural,
              "reset": reset, "arbiter_reset_bits": arbiter_reset_bits,
              "scope": "Bivalent root-low settled asynchronous reset, EC-09-R1 clock/latch profile. "
                       "All leaf outputs and next-state, unchanged parent pin graph, top interfaces and arbiter state."}
    save_json(out / "composition.json", result)
    return result


def arbitration(out):
    out.mkdir()
    checker = PROJECT / "platforms/cv32e40p/cv32e40p_shared_data_properties.sv"
    shutil.copyfile(checker, out / "arbiter_properties.sv")
    implementation = (PROJECT / CROSSBAR).read_text()
    (out / "arbiter.sv").write_text(implementation)
    (out / "bad_response.sv").write_text(implementation.replace(
        "owner ? 2'b10 : 2'b01", "owner ? 2'b01 : 2'b10", 1))
    (out / "bad_arbitration.sv").write_text(implementation.replace(
        "!req_i[0] || priority_q", "!req_i[0] || !priority_q", 1))
    results = {}
    for name, style, source in (("prove", "prove", "arbiter.sv"), ("cover", "cover", "arbiter.sv"),
                                ("negative_response", "bmc", "bad_response.sv"),
                                ("negative_arbitration", "bmc", "bad_arbitration.sv")):
        config = out / f"{name}.sby"
        config.write_text(f"""[options]
mode {style}
depth 12
[engines]
smtbmc bitwuzla
[script]
plugin -i slang
read_slang --top arbiter_properties {source} arbiter_properties.sv
prep -top arbiter_properties
[files]
{source}
arbiter_properties.sv
""")
        evidence = runner(out).command(["sby", "-d", name, config.name], f"{name}.log", measure_resources=True)
        folder = out / name
        native = (folder / "status").read_text().split()[0] if (folder / "status").is_file() else evidence["status"]
        witnesses = list(folder.rglob("trace*.vcd"))
        results[name] = {"status": native, "command": evidence,
                         "witness_sha256": {str(path.relative_to(out)): sha256(path) for path in witnesses}}
    save_json(out / "results.json", results)
    return results


def map_design(out, top, design, logical):
    out.mkdir()
    started = monotonic()
    save_json(out / "prepared.json", design)
    for name in ("library.lib", "abc.constr", "latch_map.v"):
        shutil.copyfile(EC10 / "capture" / name, out / name)
    native = ys(runner(out, GENERIC_LIMIT), "map", f"""read_liberty -lib library.lib
read_json prepared.json
hierarchy -check -top {top}
synth -top {top} -noabc
tee -o generic-stat.json stat -json
dfflibmap -liberty library.lib
techmap -map latch_map.v
abc -liberty library.lib -constr abc.constr -D 1000
write_json hierarchical-mapped.json
flatten -scopename -noscopeinfo
clean
hierarchy -check -top {top}
check -assert
tee -o stat.json stat -json -liberty library.lib
write_json netlist.json
write_verilog -noattr -norename netlist.v
""")
    require_pass(native)
    mapped = read(out / "netlist.json")
    module = mapped["modules"][top]
    gates = [name for name, cell in module["cells"].items() if cell["type"] == CLOCK_GATE]
    if len(gates) != len(logical["core_boundaries"]):
        raise ValueError("Unexpected number of generated clock sources")
    port_expr = " ".join(name + ("[*]" if len(item["bits"]) > 1 else "") for name, item in module["ports"].items()
                         if item["direction"] == "input" and name not in {"clk_i", "rst_ni"})
    reference_sdc = (HISTORIC / "constraints.sdc").read_text()
    lines = []
    for line in reference_sdc.splitlines():
        if line.startswith("create_generated_clock"):
            for index, gate in enumerate(sorted(gates)):
                lines.append(f"create_generated_clock -name core_clk{index} -source [get_ports clk_i] "
                             f"-divide_by 1 [get_pins {{{gate}/GCK}}]")
        elif "pulp_clock_en_i" in line:
            port_list = port_expr + (" rst_ni" if line.startswith("set_input_transition") else "")
            lines.append(re.sub(r"\{[^}]+\}", "{" + port_list + "}", line))
        else:
            lines.append(line)
    (out / "constraints.sdc").write_text("\n".join(lines) + "\n")
    lib = read_liberty(out / "library.lib", sha256(out / "library.lib"))
    area = mapped_area(mapped, read(out / "stat.json"), top, lib)
    seal = binding(out, ("netlist.v", "library.lib", "constraints.sdc", "netlist.json", "stat.json"))
    save_json(out / "results.json", {"status": "DIAGNOSTIC", "sta": {"input_sha256": seal},
                                    "native_mapping": native, "area": area})
    timing = out / "timing"
    reports(out, timing, mode="mapped", top=top, clock_ports={"clk_i", "rst_ni"}, count=6, worst_slack=True)
    timing_receipt = read(timing / "receipt.json")
    all_classes, counts = {}, Counter()
    for label in PATH_CLASSES:
        for analysis, side in (("setup", "max"), ("hold", "min")):
            path = timing / f"{label}_{side}.json"
            if not path.is_file():
                continue
            block = timing_rows(read(path), label, analysis, STA_SLACK_BAND, 6)
            for row in block["selected"]:
                origins = {}
                for cell in row["instances"]:
                    native_cell = module["cells"].get(cell)
                    attrs = native_cell.get("attributes", {}) if native_cell else {}
                    scopes = attrs.get("scopename") or attrs.get("hdlname") or ""
                    parts = scopes.split()
                    if not attrs.get("scopename") and parts:
                        parts = parts[:-1]
                    instance_path = "/".join((top, *parts))
                    site = logical["instances"].get(instance_path)
                    origins[cell] = {"instance": instance_path if site else None,
                                     "core": site.get("core") if site else None,
                                     "source_status": "UNRESOLVED"}
                    counts["UNRESOLVED"] += 1
                row["instance_provenance"] = origins
            all_classes[f"{label}_{analysis}"] = block
    native_log = (timing / "sta.log").read_text()
    totals = {f"{metric}_{side}": float(value) for metric, side, value in
              re.findall(r"(?m)^(wns|tns|worst slack) (max|min) (-?\d+\.\d+)$", native_log)}
    limits = {"setup": totals.get("worst slack_max"), "hold": totals.get("worst slack_min")}
    by_core = {}
    hierarchical = read(out / "hierarchical-mapped.json")["modules"]
    for role, node in logical["instances"].items():
        if role in logical["core_boundaries"] or role.endswith("/data_arbiter"):
            cell = hierarchical[top]["cells"][node["cell"]]
            def histogram(name):
                cells = Counter()
                for part in hierarchical[name]["cells"].values():
                    kind = part["type"]
                    if kind in lib["cells"]:
                        cells[kind] += 1
                    elif kind in hierarchical and "blackbox" not in hierarchical[kind]["attributes"]:
                        cells.update(histogram(kind))
                return cells
            cell_counts = histogram(cell["type"])
            by_core[role] = {"cells": sum(cell_counts.values()),
                             "area_um2": round(sum(lib["cells"][kind]["area_um2"] * n for kind, n in cell_counts.items()), 6)}
    result = {"status": "DIAGNOSTIC", "area": area, "area_by_instance": by_core, "native_sta": timing_receipt,
              "minimum_slack_ns": limits, "native_wns_tns": totals, "path_classes": all_classes,
              "provenance_counts": dict(counts), "rtl_to_mapped": "NOT_RUN",
              "seconds": round(monotonic() - started, 3), "input_sha256": seal}
    save_json(out / "timing-results.json", result)
    return result


def api_catalog(hierarchy, operations):
    compact = deepcopy(hierarchy)
    for node in compact["instances"].values():
        node["regions"] = [{"id": item.get("id", item.get("region_id")), "source": item.get("source")}
                           for item in node["regions"]]
    return {"schema": SCHEMA, "hierarchy": compact, "operations": operations}


def export_candidate(out, top, original):
    result = ys(runner(out), "export_rtl", f"""read_json native-specialized.json
hierarchy -check -top {top}
write_rtlil specialized.il
write_verilog -norename specialized.v
design -reset
read_rtlil specialized.il
hierarchy -check -top {top}
write_json native-reimported.json
""")
    require_pass(result)
    imported = read(out / "native-reimported.json")["modules"]
    if set(imported) != set(original["modules"]):
        raise ValueError("Serialized native RTL lost modules")
    for key, module in original["modules"].items():
        explicit_structure(module, imported[key])
    return {"status": "PASS", "process": result, "native_rtl_sha256": sha256(out / "specialized.il"),
            "generated_verilog_sha256": sha256(out / "specialized.v"),
            "validation": "Yosys RTLIL reimport terminal graph and initialization"}


def historical():
    outputs = {}
    for key, name in (("S0", "reference-v2"), ("S1", "candidate-v3")):
        folder = EC09 / "technology" / name
        file = folder / "results.json"
        result = read(file)
        check = result["sta"]["input_sha256"]
        if not unchanged(folder, check):
            raise ValueError("Historical single-core input SHA differs")
        outputs[key] = {"result": str(file), "result_sha256": sha256(file),
                        "area": result["mapping"]["area"], "sta": result["sta"],
                        "scope": "Sealed EC-09 historical baseline; independently EDA mapped before EC-11."}
    if outputs["S0"]["sta"]["input_sha256"]["constraints.sdc"] != outputs["S1"]["sta"]["input_sha256"]["constraints.sdc"]:
        raise ValueError("Historical single-core constraints differ")
    return outputs


def run_lane(root, top, count, shared, patches, core_ports, arbiter):
    root.mkdir()
    shell = wrapper(top, count, core_ports, shared)
    gold = frontend(root / "source-reference", top, "original", [], shell, shared)
    gate = frontend(root / "source-candidates", top, "original", patches, shell, shared)
    operations, variants = bind_operations(gold, gate, patches)
    hierarchy = gold[1]
    save_json(root / "instance-hierarchy.json", hierarchy)
    save_json(root / "instance-report.json", api_catalog(hierarchy, operations))
    save_json(root / "optimization-policies.json", operations)
    logical_queue = [("D0", {**gold[0]}, None)]
    roles, impacts, formal = {}, {}, {}
    for case in ("D1", "D2", "D3", "D4"):
        request = request_for(case, hierarchy, operations)
        new, impact = specialize(gold[0], hierarchy, operations, variants, request)
        impacts[case] = impact
        logical_queue.append((case, new, request))
    save_json(root / "change-impact.json", impacts)
    for case, new, request in logical_queue:
        role = {"case": case, "source_sha256": fingerprint([hierarchy["sources"], impacts.get(case, {}).get("direct", {}),
                                                            fingerprint(new)]),
                "equivalence": {"status": "REFERENCE"}, "mapped": {"status": "NOT_RUN"}}
        roles[case] = role
        if case != "D0":
            native = root / case
            native.mkdir()
            try:
                proof = prove(native, gold[0], new, hierarchy, impacts[case], shared=shared)
                roles[case]["equivalence"] = {"status": proof["status"], "record": str(native / "composition.json")}
                formal[case] = proof
                roles[case]["generated_rtl"] = export_candidate(native, top, new)
            except (OSError, KeyError, ValueError) as error:
                roles[case]["equivalence"] = {"status": "ERROR", "error": str(error)}
        print(root.name, case, roles[case]["equivalence"]["status"], roles[case]["equivalence"].get("error", ""), flush=True)
        save_json(root / "comparison.json", roles)
    del gold, gate, logical_queue, variants
    save_json(root / "formal-evidence-audit.json", formal)
    if shared and (arbiter["prove"]["status"] != "PASS" or arbiter["cover"]["status"] != "PASS"):
        save_json(root / "timing-results.json", {"status": "NOT_RUN", "reason": "Arbiter proof gate open"})
        return roles
    return measure_lane(root, top, shared, patches, shell, impacts, roles)


def measure_lane(root, top, shared, patches, shell, impacts, roles):
    tech_gold = frontend(root / "technology-reference", top, "technology", [], shell, shared)
    tech_gate = frontend(root / "technology-candidates", top, "technology", patches, shell, shared)
    tech_operations, tech_variants = bind_operations(tech_gold, tech_gate, patches)
    tech_hierarchy = tech_gold[1]
    for case, role in roles.items():
        if case != "D0" and role["equivalence"]["status"] != "PASS":
            continue
        try:
            new = tech_gold[0]
            if case != "D0":
                request = request_for(case, tech_hierarchy, tech_operations)
                new, tech_impact = specialize(new, tech_hierarchy, tech_operations, tech_variants, request)
                if tech_impact["direct"] != impacts[case]["direct"]:
                    raise ValueError("Functional and technology instance selection differ")
                save_json(root / case / "technology-impact.json", tech_impact)
            mapped_folder = root / case / "mapped"
            mapped_folder.parent.mkdir(exist_ok=True)
            measured = map_design(mapped_folder, top, new, tech_hierarchy)
            roles[case]["mapped"] = {k: v for k, v in measured.items()
                                     if k not in {"path_classes", "native_sta"}} | {
                                         "native_sta": measured["native_sta"]["status"],
                                         "report": str(mapped_folder / "timing-results.json")}
        except (OSError, KeyError, ValueError) as error:
            roles[case]["mapped"] = {"status": "ERROR", "error": str(error)}
        print(root.name, case, roles[case]["mapped"]["status"], roles[case]["mapped"].get("error", ""), flush=True)
        save_json(root / "comparison.json", roles)
    save_json(root / "timing-results.json", {case: result["mapped"] for case, result in roles.items()})
    return roles


def run(out, db):
    start = monotonic()
    free = shutil.disk_usage(PROJECT).free
    if free < 9 * 2**30:
        raise ValueError("EC-11 requires 9 GiB of available workspace")
    out.mkdir(parents=True)
    budget = {"initial_free_bytes": free, "available_memory": Path("/proc/meminfo").read_text().splitlines()[:3],
              "logical_cpus": len(os.sched_getaffinity(0)), "native_parallelism": 1,
              "mapping_timeout_seconds": GENERIC_LIMIT, "solver_timeout_seconds": 45,
              "solver_depth": 12, "placement_budget": 0,
              "placement_reason": "Concentrate on comparable mapped matrix; full source→mapped proof remains open.",
              "mapped_jobs": 10, "quad": "elaboration and impact only"}
    save_json(out / "resource-usage.json", budget)
    patches = frozen_candidates()
    core_ports = read(EC10 / "pilot-v2/reference/hierarchy.json")["modules"][CORE]["ports"]
    comparison = {"schema": SCHEMA, "single_core": historical(), "systems": {},
                  "selection": {"status": "KEEP_REFERENCE", "reason": "Full RTL→mapped proof is open"}}
    store = ExperimentStore(db)
    current = datetime.now(timezone.utc)
    result_file = out / "comparison.json"
    entry = {"name": "ec11_multicore_instance_optimization", "top": "cv32e40p_dual",
             "run_id": "ec11_" + fingerprint([str(out), current.isoformat()])[:20],
             "result_path": str(result_file), "started_utc": current.isoformat(), "trials": []}
    store.begin(entry)
    try:
        arbiter = arbitration(out / "interconnect")
        for name, top, shared in (("independent", "cv32e40p_dual", False), ("shared-data", "cv32e40p_shared", True)):
            comparison["systems"][name] = run_lane(out / name, top, 2, shared, patches, core_ports, arbiter)
            save_json(result_file, comparison)
        quad = "cv32e40p_quad"
        quad_shell = wrapper(quad, 4, core_ports, False)
        quad_ref = frontend(out / "quad-source", quad, "original", [], quad_shell, False)
        quad_gate = frontend(out / "quad-variants", quad, "original", patches, quad_shell, False)
        ops, variants = bind_operations(quad_ref, quad_gate, patches)
        updated, impact = specialize(quad_ref[0], quad_ref[1], ops, variants, request_for("D4", quad_ref[1], ops))
        if len(impact["direct"]) != 6 or len(quad_ref[1]["core_boundaries"]) != 4:
            raise ValueError("Quad-core hybrid scope differs")
        save_json(out / "quad-analysis.json", {"status": "PASS", "instance_count": len(quad_ref[1]["instances"]),
                                                "impact": impact, "hierarchy_sha256": fingerprint(quad_ref[1]),
                                                "specialized_sha256": fingerprint(updated), "physical": "NOT_RUN"})
        comparison["quad"] = {"status": "PASS", "record": "quad-analysis.json"}
    finally:
        entry["status"] = "PARTIAL" if len(comparison["systems"]) == 2 else "ERROR"
        entry["finished_utc"] = datetime.now(timezone.utc).isoformat()
        entry["trials"] = [
            {"name": f"{name}/{case}", "source_sha256": value["source_sha256"],
             "equivalence": value["equivalence"], "synthesis": value["mapped"], "eligible": False}
            for name, roles in comparison["systems"].items() for case, value in roles.items()
        ]
        comparison["run_id"] = entry["run_id"]
        save_json(result_file, comparison)
        store.finish(entry)
        save_json(out / "resource-usage.json", budget | {"elapsed_seconds": round(monotonic() - start, 3),
                   "free_after_experiment_bytes": shutil.disk_usage(PROJECT).free})
    return comparison


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--db", type=Path, default=PROJECT / "artifacts/experiments/index.sqlite3")
    args = parser.parse_args()
    run(args.output.resolve(), args.db.resolve())

"""Run EC-13 negative import tests and read timing on proof-bound snapshots."""
import argparse
from copy import deepcopy
from pathlib import Path
import re

from rtl_engine.configuration import load_config
from rtl_engine.design_inspection import inspect_design
from rtl_engine.execution import run_command, save_json, sha256
from rtl_engine.experiment_manager import evaluate
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.project_export import export_project, verify_export
from scripts.run_ec09_core import read


def verify_bound_inputs(directory, ledger):
    changed = [name for name, digest in ledger.items()
               if not (directory / name).is_file() or sha256(directory / name) != digest]
    if not ledger or changed:
        raise ValueError("Artifact binding differs: " + ", ".join(changed))


def wrong_binding(root):
    evidence = root / "negative-binding"
    evidence.mkdir()
    run = Path(read(root / "uart/pdr-receipt.json")["result"]).parent
    relative = "trials/reference/technology/netlist.v"
    digest = read((run / relative).with_name("results.json"))["postmap_verification"]["artifact_sha256"][relative]
    verify_bound_inputs(run, {relative: digest})
    proof_input = evidence / relative
    proof_input.parent.mkdir(parents=True)
    proof_input.write_bytes((run / relative).read_bytes() + b"\n// altered artifact for SHA boundary test\n")
    try:
        verify_bound_inputs(evidence, {relative: digest})
    except ValueError as error:
        result = {"status": "PASS", "binding": "ERROR", "reason": str(error),
                  "required_sha256": digest, "observed_sha256": sha256(proof_input), "path": str(proof_input)}
    else:
        result = {"status": "ERROR", "reason": "Altered proof input was accepted"}
    save_json(evidence / "results.json", result)
    return {"wrong-mapped-artifact": result}


def wrong_width(root):
    work = root / "negative-width"
    work.mkdir()
    data = read(root / "manifests/multifile.json")
    data.pop("measurement")
    member = "rtl/compare_array.sv"
    rtl = (Path(data["reference"]["root"]) / member).read_text()
    variant = work / "compare_array.sv"
    variant.write_text(rtl.replace("output logic [2*WIDTH-1:0] data_o", "output logic [2*WIDTH:0] data_o")
                       .replace("    for (genvar", "    assign data_o[2*WIDTH] = 1'b0;\n    for (genvar"))
    data["candidates"] = [{"name": "wrong_width", "expected_equivalence": "PASS", "overrides": {member: str(variant)}}]
    path = work / "manifest.json"
    save_json(path, data)
    run = evaluate(load_config(path), ExperimentStore(work / "index.sqlite3"), work / "runs")
    gold, gate = run["trials"]
    reason = gate["equivalence"].get("reason")
    ok = (gold["analysis"]["status"] == gate["analysis"]["status"] == "PASS"
          and gold["analysis"]["ports"]["data_o"]["width"] == 16 and gate["analysis"]["ports"]["data_o"]["width"] == 17
          and gate["equivalence"]["status"] == "ERROR" and reason == "Reference and candidate port interfaces differ")
    result = {"status": "PASS" if ok else "ERROR", "native_result": run["result_path"], "reason": reason,
              "expected_interface_width": 16, "actual_interface_width": gate["analysis"].get("ports", {}).get("data_o", {}).get("width")}
    save_json(work / "results.json", result)
    return {"wrong-interface-width": result}


def negative_imports(root, output_name="negative-imports"):
    out = root / output_name
    out.mkdir()
    base_path = root / "manifests/multifile.json"
    base = read(base_path)
    config = load_config(base_path, allow_empty_candidates=True)
    outcomes = {}
    cases = {
        "wrong-top": ({"top": "absent_top"}, {}, r"absent_top|top module"),
        "missing-source": ({}, {"files": ["rtl/absent.sv"]}, r"absent[.]sv"),
        "missing-include": ({}, {"dependencies": []}, r"compare_mode[.]svh"),
        "invalid-parameter": ({"parameters": {"NOT_A_PARAMETER": 8}}, {}, r"NOT_A_PARAMETER"),
    }
    defined = out / "define-input"
    defined.mkdir()
    (defined / "required.sv").write_text("module required(output wire ok); assign ok = `NEEDED_VALUE; endmodule\n")
    cases["missing-define"] = ({"top": "required", "parameters": {}},
                               {"root": str(defined), "files": ["required.sv"], "dependencies": [],
                                "include_dirs": [], "defines": {}}, r"NEEDED_VALUE")
    for name, (changes, sources, expected) in cases.items():
        test_path = out / name / "manifest.json"
        data = deepcopy(base)
        data.update(changes)
        data["reference"].update(sources)
        save_json(test_path, data)
        try:
            trial = load_config(test_path, allow_empty_candidates=True)
            result = inspect_design(trial, test_path.parent / "inspection")
            log = result.get("elaboration", {}).get("log")
            evidence = result.get("reason", "") + (Path(log).read_text() if log else "")
        except ValueError as error:
            evidence = str(error)
            result = {"status": "ERROR", "reason": evidence}
        outcomes[name] = {"status": "PASS" if result["status"] == "ERROR" and re.search(expected, evidence, re.I) else "ERROR",
                          "negative_result": result}
    for name, expected in (("stale-source", "source SHA"), ("missing-export-header", "compare_mode.svh"),
                           ("invalid-export-parameter-binding", "manifest SHA")):
        bundle = out / name / "bundle"
        binding = export_project(config, config.reference, bundle)
        header = bundle / binding["source_root"] / "include/compare_mode.svh"
        if name == "stale-source":
            header.write_text(header.read_text() + "// intentionally changed copy\n")
        elif name == "missing-export-header":
            header.unlink()
        else:
            data = read(bundle / "project.json")
            data["parameters"]["WIDTH"] = 7
            save_json(bundle / "project.json", data)
        try:
            verify_export(bundle, bundle.parent / "reimport")
        except ValueError as error:
            outcomes[name] = {"status": "PASS" if expected in str(error) else "ERROR", "reason": str(error)}
        else:
            outcomes[name] = {"status": "ERROR", "reason": "Corrupted export was accepted"}
    save_json(root / f"{output_name}.json", outcomes)
    return outcomes


def timing_audits(root, output_name="timing-audit"):
    output = root / output_name
    output.mkdir()
    fixture = root / "multifile/system-v6/receipt.json"
    uart = root / "uart/pdr-receipt.json"
    leaf = read(root / "study.json")["leaf"]["optimization"]
    projects = [("compare_array", Path(read(fixture)["evaluation"]).parent,
                 ("reference", "shared", "instance_specific")),
                ("compare_lane", Path(leaf).parent, ("reference", "c01")),
                ("txuartlite", Path(read(uart)["result"]).parent, ("reference",))]
    results = {}
    for top, directory, variants in projects:
        for variant in variants:
            work = output / f"{top}-{variant}"
            work.mkdir()
            tech = directory / "trials" / variant / "technology"
            native = read(tech / "results.json")
            measured = native["timing"]["metrics"]
            proofs = native["postmap_verification"]
            ledger = proofs["artifact_sha256"]
            netlist = tech / "netlist.v"
            liberty = directory / "inputs/measurement/library.lib"
            sdc = directory / "inputs/measurement/constraints.sdc"
            if native["status"] != "PASS" or proofs["status"] != "PASS" or native["artifact_binding"]["status"] != "PASS":
                raise ValueError(f"Unqualified STA artifact: {tech}")
            verify_bound_inputs(directory, ledger)
            original = {str(path): sha256(path) for path in (netlist, liberty, sdc)}
            script = work / "coverage.tcl"
            script.write_text(f"""if {{[catch {{
read_liberty {{{liberty}}}
read_verilog {{{netlist}}}
link_design {top}
read_sdc {{{sdc}}}
puts "CHECK_SETUP [check_setup -verbose]"
foreach analysis {{max min}} {{
  puts "ANALYSIS $analysis"
  report_wns -$analysis -digits 6
  report_tns -$analysis -digits 6
  report_checks -unconstrained -path_delay $analysis -group_path_count 100000 -endpoint_path_count 1 -format json > all_$analysis.json
}}
}} message]}} {{ puts stderr $message; exit 1 }}
exit 0
""")
            command = run_command(["sta", "-no_init", "-exit", script.name], work, work / "coverage.log", 30,
                                  measure_resources=True)
            log = (work / "coverage.log").read_text()
            metrics = re.findall(r"ANALYSIS (max|min)\s+wns \1\s+([-.0-9]+)\s+tns \1\s+([-.0-9]+)", log)
            if command["status"] != "PASS" or "CHECK_SETUP 1" not in log or len(metrics) != 2:
                raise ValueError(f"STA coverage was not measured: {work}")
            row = {"status": "PASS", "command": command, "critical_path": measured["critical_path"],
                   "source_expression_trace": "UNRESOLVED", "inputs_sha256": original,
                   "constrained_endpoint_count": measured["constrained_endpoint_count"],
                   "original_measurement": str(tech / "results.json")}
            for side, wns, tns in metrics:
                paths = read(work / f"all_{side}.json")["checks"]
                unclocked = [p["endpoint"] for p in paths if p.get("path_group") == "unconstrained"
                             or "slack" not in p]
                if len(paths) >= 100000:
                    raise ValueError(f"STA report reached its path limit: {work}")
                row["setup" if side == "max" else "hold"] = {"wns_ns": float(wns), "tns_ns": float(tns),
                    "paths_reported": len(paths), "unconstrained_endpoints": sorted(set(unclocked))}
            if any(sha256(Path(path)) != digest for path, digest in original.items()):
                raise ValueError(f"STA inputs changed: {tech}")
            save_json(work / "results.json", row)
            results[work.name] = row
    save_json(root / f"{output_name}.json", results)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("audit", choices=("negatives", "timing", "binding", "width"))
    parser.add_argument("--timing-output", default="timing-audit")
    parser.add_argument("--negative-output", default="negative-imports")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.audit == "negatives":
        results = negative_imports(root, args.negative_output)
    elif args.audit == "timing":
        results = timing_audits(root, args.timing_output)
    elif args.audit == "binding":
        results = wrong_binding(root)
    else:
        results = wrong_width(root)
    print({key: result["status"] for key, result in results.items()})
    if any(result["status"] != "PASS" for result in results.values()):
        raise SystemExit(1)

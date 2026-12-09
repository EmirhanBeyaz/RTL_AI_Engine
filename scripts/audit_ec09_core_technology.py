"""Compare EC-09 native measurements without promoting failed proof or timing gates."""
import argparse
import hashlib
import re
from pathlib import Path
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import TOP, unchanged

DECODER_OUTPUTS = {"instr_o": 32, "illegal_instr_o": 1, "is_compressed_o": 1}


def bit_of_net(net, nets):
    if net in nets:
        return nets[net]["bits"]
    match = re.fullmatch(r"(.+)\[(-?\d+)\]", net)
    if not match or match[1] not in nets:
        return []
    vector = nets[match[1]]
    offset = vector.get("offset", 0)
    bit = int(match[2]) - offset
    if vector.get("upto"):
        bit = len(vector["bits"]) - 1 - bit
    return [vector["bits"][bit]] if 0 <= bit < len(vector["bits"]) else []


def crosses_decoder_boundary(path, nets):
    decoder = set()
    for port, width in DECODER_OUTPUTS.items():
        matches = [value for key, value in nets.items() if key.endswith(".compressed_decoder_i." + port)]
        if len(matches) != 1 or len(matches[0]["bits"]) != width:
            return {"status": "UNKNOWN", "reason": f"No unique mapped boundary net for {port}"}
        decoder.update(bit for bit in matches[0]["bits"] if type(bit) is int)
    path_bits = [bit_of_net(node["net"], nets) for node in path["source_path"] if node.get("net")]
    if any(not bits for bits in path_bits):
        return {"status": "UNKNOWN", "reason": "Not all STA nets could be resolved to actual mapped bits"}
    return {"status": "PASS", "crosses_decoder_output": any(decoder.intersection(bits) for bits in path_bits),
            "decoder_output_bits_identified": len(decoder), "resolved_sta_nets": len(path_bits)}


def normalized_sta_program(text, ff_groups):
    """Ignore only generated concrete CK pin lists, after checking each list."""
    lines = iter(ff_groups.items())
    normalized = []
    matched = set()
    for line in text.splitlines():
        if line.startswith("set pins "):
            group, names = next(lines)
            if line != f"set pins {{{' '.join(name + '/CK' for name in names)}}}":
                raise ValueError("STA coverage script clock group differs from mapped topology")
            normalized.append(f"set pins {{<{group} count={len(names)}>}}")
            matched.add(group)
        else:
            normalized.append(line)
    if matched != ff_groups.keys():
        raise ValueError("STA coverage script is missing a mapped clock group")
    return "\n".join(normalized)


def supplemental_sta(out, source, expectation):
    """Read the identical recorded mapped netlist and SDC; only reports differ."""
    out, source = out.resolve(), source.resolve()
    out.mkdir()
    expected_hashes = expectation["sta"]["input_sha256"]
    if not unchanged(source, expected_hashes):
        raise ValueError("Recorded original STA inputs changed")
    from shutil import copyfile
    for name in ("library.lib", "netlist.v", "constraints.sdc"):
        copyfile(source / name, out / name)
        if sha256(out / name) != expected_hashes[name]:
            raise ValueError("Supplemental STA inputs differ")
    (out / "summary.tcl").write_text(f"""if {{[catch {{
read_liberty library.lib
read_verilog netlist.v
link_design {TOP}
read_sdc constraints.sdc
report_worst_slack -max -digits 6
report_worst_slack -min -digits 6
report_wns -max -digits 6
report_wns -min -digits 6
report_tns -max -digits 6
report_tns -min -digits 6
check_setup -verbose
set decoder_nets [get_nets -quiet {{core_i.if_stage_i.compressed_decoder_i.instr_o[*] core_i.if_stage_i.compressed_decoder_i.is_compressed_o core_i.if_stage_i.compressed_decoder_i.illegal_instr_o}}]
puts "EC09_DECODER_NETS [llength $decoder_nets]"
if {{[llength $decoder_nets] > 0}} {{
  report_checks -through $decoder_nets -path_delay max -format json -group_path_count 10 > through_decoder.json
}}
}} reason]}} {{puts stderr $reason; exit 1}}
exit 0
""")
    result = EDARunner(SimpleNamespace(timeout_seconds=75), out).command(
        ["sta", "-exit", "summary.tcl"], "summary.log", measure_resources=True)
    if result["status"] != "PASS":
        return {"status": result["status"], "process": result}
    log = (out / "summary.log").read_text()
    metrics = {f"{name.replace(' ', '_')}_{mode}_ns": float(value)
              for name, mode, value in re.findall(r"(?im)^(worst slack|wns|tns)\s+(max|min)\s+([-+0-9.]+)", log)}
    if len(metrics) != 6:
        raise ValueError("Expected separate setup and hold WNS/TNS/slack")
    count = re.search(r"(?m)^EC09_DECODER_NETS (\d+)", log)
    through = out / "through_decoder.json"
    paths = read(through)["checks"] if through.is_file() else []
    sensitized = [path for path in paths if "slack" in path and path.get("source_path")]
    return {"status": "PASS", "metrics": metrics, "process": result,
            "decoder_named_nets": int(count[1]) if count else None,
            "decoder_constrained_setup_paths_reported": len(sensitized),
            "decoder_worst_reported_setup_slack_ns": min((1e9 * path["slack"] for path in sensitized), default=None),
            "input_sha256": {key: sha256(out / key) for key in ("library.lib", "netlist.v", "constraints.sdc", "summary.tcl")}}


def run(root, tag=None):
    report = {"status": "PARTIAL", "scope": "Diagnostic identical-profile mapping/active-clock STA; not accepted PPA",
              "roles": {}}
    if tag is not None and not tag.isalnum():
        raise ValueError("Invalid comparison evidence tag")
    run_root = root / ("technology-comparison" if tag is None else f"technology-comparison-{tag}")
    run_root.mkdir()
    for role in ("reference", "candidate"):
        receipt = read(root / "technology" / (role + "-latest.json"))
        path = Path(receipt["result_path"])
        result = read(path)
        if sha256(path) != receipt["sha256"] or result["mapping"]["status"] != "PASS":
            raise ValueError("Expected first-bound native mapped result")
        out = path.parent
        if not unchanged(out, result["mapping_binding"]):
            raise ValueError("Original netlist or synthesis inputs changed")
        design = read(out / "exported.json")["modules"][TOP]
        rows = [x for x in read(out / "setup_paths.json")["checks"]
                if x.get("path_group") != "asynchronous" and "slack" in x and x.get("source_path")]
        critical = min(rows, key=lambda row: row["slack"])
        result_row = {"result_path": str(path), "first_inputs": result["first_config"],
                      "synthesis_seconds": result["mapping"]["duration_seconds"], **result["mapping"]["area"],
                      "postmap": result["postmap"]["status"], "proof_seconds": result["postmap"]["proof"]["process"]["duration_seconds"],
                      "sta": result["sta"]["status"], "setup": result["sta"]["critical_setup"],
                      "coverage": result["sta"]["coverage"], "warnings": result["sta"]["warnings"],
                      "decoder_boundary": crosses_decoder_boundary(critical, design["netnames"]),
                      "supplemental_sta": supplemental_sta(run_root / role, out, result)}
        result_row["tool_executable_sha256"] = {
            name: sha256(Path(item["executable"]).resolve())
            for name, item in result["tools"]["tools"].items()
        }
        result_row["same_recipe_inputs"] = {name: sha256(out / name)
                                              for name in ("mapping.ys", "constraints.sdc", "abc.constr",
                                                           "latch_map.v", "library.lib")}
        sta_program = normalized_sta_program((out / "sta.tcl").read_text(), result["clock_topology"]["ff_groups"])
        result_row["same_recipe_inputs"]["normalized_sta_tcl"] = hashlib.sha256(sta_program.encode()).hexdigest()
        report["roles"][role] = result_row
    a, b = (report["roles"][role] for role in ("reference", "candidate"))
    if (a["same_recipe_inputs"] != b["same_recipe_inputs"] or a["first_inputs"] != b["first_inputs"]
            or a["tool_executable_sha256"] != b["tool_executable_sha256"]):
        raise ValueError("Incomparable core technology profiles")
    report["delta_candidate_minus_reference"] = {
        "area_um2": b["standard_cell_area_um2"] - a["standard_cell_area_um2"],
        "cells": b["technology_cell_count"] - a["technology_cell_count"],
        "critical_setup_span_ns": b["setup"]["data_path_span_ns"] - a["setup"]["data_path_span_ns"],
        "critical_setup_arrival_ns": b["setup"]["arrival_ns"] - a["setup"]["arrival_ns"],
    }
    save_json(run_root / "results.json", report)
    print(run_root / "results.json", flush=True)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--tag")
    args = p.parse_args()
    run(args.directory.resolve(), args.tag)

"""Recheck frozen R1 chain identities, physical timing, and EC-10 path provenance."""
import argparse
from collections import Counter
from pathlib import Path
import re

from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import unchanged


def slack(path):
    found = []
    for raw in path.read_text().split("Startpoint: ")[1:]:
        lines = raw.splitlines()
        match = re.search(r"(?m)^\s*([-+\d.]+)\s+slack \((MET|VIOLATED)\)", raw)
        if match:
            found.append({"slack_ns": float(match[1]), "status": match[2], "startpoint": lines[0],
                          "endpoint": lines[1].removeprefix("Endpoint: "), "group": lines[2].removeprefix("Path Group: ")})
    if not found:
        raise ValueError(f"No native slack paths in {path}")
    by_group = {}
    for group in sorted({row["group"] for row in found}):
        by_group[group] = min((row for row in found if row["group"] == group), key=lambda row: row["slack_ns"])
    return {"path": str(path), "sha256": sha256(path), "reported_paths": len(found),
            "worst_reported": min(found, key=lambda row: row["slack_ns"]), "groups": by_group}


def main(r1, ec09, r2):
    out = {}
    for role, model, phys in (("reference", "reference-v2", "reference-v2"), ("candidate", "candidate", "candidate-v3")):
        model_dir = r1 / "proof" / model
        stage = read(model_dir / "capture.json")
        latest = ec09 / "technology" / phys
        realized = r1 / "physical" / f"{role}-reset"
        physical = read(realized / "results.json")
        audit = read(realized / "formal_and_timing_audit.json")
        if audit["status"] != audit["input_output_binding"] or audit["status"] != "PASS":
            raise ValueError("Physical chain receipt not accepted under R1 scope")
        if not unchanged(realized, physical["input_sha256"] | physical["output_sha256"] | audit["audit_input_sha256"]):
            raise ValueError("Physical snapshots/outputs changed")
        if not unchanged(model_dir, stage["input_sha256"] | stage["output_sha256"]):
            raise ValueError("Historical mapping stage changed")
        native = read(latest / "results.json")
        digest = sha256(model_dir / "netlist.v")
        if {digest, sha256(latest / "netlist.v"), sha256(realized / "netlist.v"),
                native["mapping_binding"]["netlist.v"], physical["input_sha256"]["netlist.v"]} != {digest}:
            raise ValueError("Mapped intermediate SHA-256 differs")
        tools = read(model_dir / "mapping-audit-v2/results.json")
        alternatives = read(model_dir / "partition-alternates/results.json")
        if (not all(tools["ff_liberty_contract"].values()) or tools["connectivity"]["flat_replay"]["status"] != "PASS"
                or not unchanged(model_dir / "mapping-audit-v2", tools["output_sha256"])):
            raise ValueError("Mapping replay or FF Liberty proof differs")
        local = {}
        for key in ("dff", "abc"):
            item = read(model_dir / f"{key}-proof/results.json")
            first = model_dir / f"{key}-proof"
            if not unchanged(model_dir, item["input_sha256"]):
                raise ValueError("Local mapping proof inputs changed")
            for number, (name, result) in enumerate(item["partitions"].items(), 1):
                tag = f"{key}_{number:02}"
                prove = alternatives.get(tag)
                if sha256(first / f"partition_{number:02}_cut.json") != result["cut_sha256"]:
                    raise ValueError("Local proof cut differs")
                for job in result["jobs"]:
                    loc = Path(job["process"]["log"])
                    if sha256(loc) != job["log_sha256"] or sha256(loc.with_suffix(".ys")) != job["recipe_sha256"]:
                        raise ValueError("Local native tool recipe or log differs")
                if result["status"] != "PASS" and (not prove or prove["name"] != name or prove["status"] != "PASS"
                                                    or prove["cut_sha256"] != result["cut_sha256"]):
                    raise ValueError("Missing bounded alternate proof")
            local[key] = len(item["partitions"])
        out[role] = {"mapped_sha256": digest, "sdc_sha256": physical["input_sha256"]["constraints.sdc"],
                     "before_dff_sha256": stage["output_sha256"]["before-dff.json"], "stage_cut_counts": local,
                     "placement_cts_setup": slack(realized / "repaired_setup.log"),
                     "placement_cts_hold": slack(realized / "repaired_hold.log"),
                     "binding": audit["input_output_binding"]}
    if out["reference"]["sdc_sha256"] != out["candidate"]["sdc_sha256"]:
        raise ValueError("Identical timing profile required")
    reference = ec09 / "technology/reference-v2"
    design = read(reference / "exported.json")["modules"]["cv32e40p_top"]
    timing = read(reference / "setup_paths.json")["checks"]
    path = min((row for row in timing if row["path_group"] != "asynchronous"), key=lambda row: row["slack"])
    instances = sorted({row["instance"] for row in path["source_path"] if row["instance"]})
    origins = {name: design["cells"][name]["attributes"].get("src") for name in instances}
    provenance = Counter("export_verilog" if value and value.startswith("netlist.v:") else
                         "other_src" if value else "missing" for value in origins.values())
    save_json(r2 / "scope-audit.json", {"status": "PASS", "chain_inputs": out, "ec10_provenance_observation": {
        "path": {"source": path["startpoint"], "endpoint": path["endpoint"], "nodes": len(path["source_path"])},
        "instance_source_fields": origins, "provenance_counts": dict(provenance),
        "native_timing_path_sha256": sha256(reference / "setup_paths.json"),
        "native_exported_json_sha256": sha256(reference / "exported.json")},
        "unproved_relation": "Full reference RTL -> generic identity; no end-to-end composition promoted."})
    print({role: {k: value[k]["worst_reported"]["slack_ns"] for k in ("placement_cts_setup", "placement_cts_hold")}
           for role, value in out.items()}, dict(provenance), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("r1", type=Path)
    parser.add_argument("ec09", type=Path)
    parser.add_argument("r2", type=Path)
    args = parser.parse_args()
    main(*(x.resolve() for x in (args.r1, args.ec09, args.r2)))

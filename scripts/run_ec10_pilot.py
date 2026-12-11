"""Run a bounded shared-pool experiment with native source composition and system STA."""
import argparse
from datetime import datetime, timezone
import gzip
from pathlib import Path
from shutil import copyfile, copyfileobj, copytree, disk_usage
import tempfile
from time import monotonic
from types import SimpleNamespace
import re

from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.technology_config import read_liberty
from rtl_engine.technology_measurement import mapped_area
from rtl_engine.source_provenance import Sources, catalog_instances, verify_terminal_graph
from rtl_engine.rtl_regions import verify_region_type
from rtl_engine.timing_paths import PATH_CLASSES, timing_rows
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import binding, require_pass, unchanged, ys
from scripts.run_ec09_r1_reset import reset_cone
from scripts.run_ec09_r2_transition import local_transition
from scripts.run_ec10_capture import read_capture_json, verified_artifact
from scripts.run_ec10_timing import reports


def explicit_structure(a, b):
    """Align automatic object numbering, then verify every terminal and init bit."""
    def identities(cells):
        groups = {}
        for name in cells:
            marker = re.fullmatch(r"(\$.*\$)(\d+)", name)
            label, ordinal = (marker[1], int(marker[2])) if marker else (name, -1)
            groups.setdefault(label, []).append((ordinal, name))
        return {key: [n for _, n in sorted(rows)] for key, rows in groups.items()}
    left, right = identities(a["cells"]), identities(b["cells"])
    if set(left) != set(right) or any(len(left[k]) != len(right[k]) for k in left):
        raise ValueError("Unchanged module changed its structural inventory")
    correspondence = {x: y for key in left for x, y in zip(left[key], right[key])}
    bit_map = verify_terminal_graph(a, b, correspondence)
    def inits(design, convert):
        seeded = set()
        for wire in design["netnames"].values():
            value = wire["attributes"].get("init")
            if value is not None:
                for bit, token in zip(wire["bits"], reversed(value)):
                    seeded.add((convert.get(bit, bit), token))
        return seeded
    if inits(a, bit_map) != inits(b, {}):
        raise ValueError("Initialization changed")


def collect_source(root, out, top, source_recipe):
    runner = EDARunner(SimpleNamespace(timeout_seconds=40), out)
    command = ys(runner, "source", source_recipe + f"""hierarchy -check -top {top}
design -save elaborated
proc
flatten -noscopeinfo
opt_dff
opt_clean
bwmuxmap
check -assert
write_json reset-basis.json
design -load elaborated
proc
opt_clean
write_json hierarchy.json
""")
    require_pass(command)
    return prove_reset_basis(runner, command, top, ("source.ys", "hierarchy.json"))


def prove_reset_basis(runner, command, top, inputs):
    out = runner.directory
    module = read(out / "reset-basis.json")["modules"][top]
    cone, state = reset_cone(module)
    save_json(out / "reset-cone.json", {"modules": {"reset_cone": cone}})
    ports = {k: len(v["bits"]) for k, v in cone["ports"].items() if v["direction"] == "input"}
    declarations = ", ".join(f"input [{w-1}:0] {n}" for n, w in ports.items())
    wiring = ", ".join(f".{n}({n})" for n in ports)
    (out / "reset.sv").write_text(f"module proof({declarations}, output proposition);\n"
                                  f"wire d; reset_cone gate({wiring}, .latch_d(d));\n"
                                  "assign proposition = d == scan_cg_en_i;\nendmodule\n")
    lemma = ys(runner, "reset_lemma", """read_json reset-cone.json
read_verilog reset.sv
hierarchy -check -top proof
flatten
opt_clean
check -assert
sat -verify -set-def-inputs -prove proposition 1
""")
    if lemma["status"] != "PASS" or "no model found: SUCCESS" not in (out / "reset_lemma.log").read_text():
        raise ValueError("Source reset convergence lemma unclosed")
    return {"status": "PASS", "process": command, "reset_lemma": lemma, "ff_bits": state["ff_bits"],
            "latch_pins": state["latch_pins"], "evidence_sha256": binding(out, (
                *inputs, "reset-basis.json", "reset-cone.json", "reset_lemma.log"))}


def render(root, out, patches, first):
    source = root / "capture"
    copytree(source / "inputs", out / "inputs")
    for name in ("library.lib", "abc.constr", "latch_map.v"):
        copyfile(source / name, out / name)
    grouped = {}
    for patch in patches:
        key = patch["target_file"]
        if key in grouped:
            raise ValueError("This pilot only combines distinct source definitions")
        grouped[key] = patch
    changed = {}
    for key, patch in grouped.items():
        edit = patch["edit"]
        start, end = (edit["source"][n] for n in ("start_byte", "end_byte"))
        for lane in ("technology", "original"):
            path = out / "inputs" / lane / key
            original = path.read_bytes()
            if sha256(path) != edit["base_target_sha256"] or original[start:end].decode() != edit["original"]:
                raise ValueError("Candidate base SHA or exact byte range differs")
            path.write_bytes(original[:start] + f"({edit['replacement']})".encode("ascii") + original[end:])
            if sha256(path) != edit["candidate_target_sha256"]:
                raise ValueError("Materialized candidate differs from preselected edit")
        changed[key] = edit["candidate_target_sha256"]
    for which in ("original", "technology"):
        refs = source / "inputs" / which
        files = {str(path.relative_to(refs)): sha256(path) for path in refs.rglob("*") if path.is_file()}
        expected = files | changed
        actual = {str(path.relative_to(out / "inputs" / which)): sha256(path)
                  for path in (out / "inputs" / which).rglob("*") if path.is_file()}
        if actual != expected:
            raise ValueError("Outside-span candidate input snapshot changed")
    hashes = first["source_files"] | changed
    return hashes


def recheck_types(root, out, top, patches, first, hashes):
    if not patches:
        return {"status": "PASS", "checks": []}
    runner = EDARunner(SimpleNamespace(timeout_seconds=40), out)
    with tempfile.TemporaryDirectory(prefix="ec10-slang-") as folder:
        ast = Path(folder) / "ast.json"
        args = [str(ast) if token == "slang.json" else token for token in first["slang_arguments"]]
        run = runner.command(args, "slang_candidate.log", measure_resources=True)
        require_pass(run)
        digest = sha256(ast)
        hierarchy = read_capture_json(verified_artifact(root, "after-abc.json", first["artifacts"]["after-abc.json"]))["modules"]
        catalog = catalog_instances(read(ast), top, hierarchy, Sources(out, first["source_prefix"], hashes), digest)
        with ast.open("rb") as file, gzip.open(out / "slang-candidate.json.gz", "wb", compresslevel=4) as archive:
            copyfileobj(file, archive)
    verification = []
    for patch in patches:
        for site in patch["site_receipts"]:
            instance = tuple(site["instance"])
            data = catalog.get(instance, {})
            success = data.get("status") == "EXACT" and verify_region_type(
                {**patch["edit"], "types": site["types"]},
                {"target_sha256": data["sha256"], "regions": data["regions"]})
            verification.append({"instance": list(instance), "status": "PASS" if success else "UNKNOWN"})
    if not all(row["status"] == "PASS" for row in verification):
        raise ValueError(f"Candidate Slang type/region binding failed: {verification}")
    return {"status": "PASS", "checks": verification, "slang": run, "ast_sha256": digest,
            "archive_sha256": sha256(out / "slang-candidate.json.gz")}


def compare_source(reference, candidate, patches, top):
    old = read(reference / "hierarchy.json")["modules"]
    new = read(candidate / "hierarchy.json")["modules"]
    if set(old) != set(new):
        raise ValueError("Candidate changed elaborated design hierarchy")
    modules = {patch["module"] for patch in patches}
    same, modified, errors = [], {}, {}
    runner = EDARunner(SimpleNamespace(timeout_seconds=40), candidate)
    for name in sorted(old):
        if int(old[name]["attributes"].get("blackbox", "0"), 2):
            if old[name] != new[name]:
                errors[name] = "Blackbox declaration changed"
            continue
        if name.split("$")[0] in modules:
            proof = local_transition(runner, f"module_{len(modified)}", old[name], new[name], set(old))
            modified[name] = proof
        else:
            try:
                explicit_structure(old[name], new[name])
                same.append(name)
            except ValueError as error:
                errors[name] = str(error)
    passed = bool(modified) and not errors and all(row["status"] == "PASS" for row in modified.values())
    return {"status": "PASS" if passed else "PARTIAL", "unchanged_module_pin_graphs": same,
            "changed_modules": modified, "context_errors": errors,
            "scope": "All module outputs, child inputs, and next-Q/clock/reset functions for aligned Q. "
                     "Independent initialization closed by candidate and reference low-phase asynchronous reset lemmas."}


def measurement(root, out, top, historic, stage_recipe):
    runner = EDARunner(SimpleNamespace(timeout_seconds=75), out)
    mapping = ys(runner, "map", stage_recipe)
    require_pass(mapping)
    original_sta = read(historic / "results.json")["sta"]["input_sha256"]
    if sha256(historic / "constraints.sdc") != original_sta["constraints.sdc"]:
        raise ValueError("Reference SDC changed")
    copyfile(historic / "constraints.sdc", out / "constraints.sdc")
    placed = binding(out, ("netlist.v", "library.lib", "constraints.sdc", "stat.json", "netlist.json"))
    lib = read_liberty(out / "library.lib", placed["library.lib"])
    area = mapped_area(read(out / "netlist.json"), read(out / "stat.json"), top, lib)
    save_json(out / "results.json", {"status": "DIAGNOSTIC", "sta": {"input_sha256": placed},
                                    "native_mapping": mapping, "area": area,
                                    "rtl_to_mapped": "NOT_RUN", "physical_signoff": "OPEN"})
    timing = out / "timing"
    reports(out, timing, mode="mapped", top=top, clock_ports={"clk_i", "rst_ni"}, count=4)
    data = {}
    for path in PATH_CLASSES:
        for role, suffix in (("setup", "max"), ("hold", "min")):
            file = timing / f"{path}_{suffix}.json"
            selected = timing_rows(read(file), path, role, 0.0, 4)["selected"]
            if selected:
                least = min(selected, key=lambda row: row["slack_ns"])
                data[f"{path}_{role}"] = {key: least[key] for key in ("slack_ns", "startpoint", "endpoint", "path_group")}
    if len(data) != 8:
        raise ValueError("Missing constrained native timing path class")
    return {"status": "DIAGNOSTIC", "timing": data, "area": area, "seconds": mapping["duration_seconds"],
            "netlist_sha256": placed["netlist.v"], "timing_sha256": sha256(timing / "receipt.json")}


def run(root, historic, db, tag=None):
    begin = monotonic()
    plan_file = root / "pool.json"
    plan = read(plan_file)
    first = read(root / "capture/receipt.json")
    top = plan["top"]
    for key, expected in first["artifacts"].items():
        verified_artifact(root, key, expected)
    if not unchanged(root, {"timing-provenance.json": plan["timing_report_sha256"],
                           "instance-catalog.json": plan["initial_catalog_sha256"]}):
        raise ValueError("Edit pool no longer matches frozen native report")
    fingerprint = sha256(plan_file)
    recipe = (historic / "mapping.ys").read_text()
    source_line = next(line for line in recipe.splitlines() if line.startswith("read_slang "))
    logical = source_line.replace("inputs/technology/", "inputs/original/").replace(
        " inputs/original/technology/icg_stub.v", "")
    source_recipe = "plugin -i slang\n" + logical + "\n"
    base = root / ("pilot" if tag is None else f"pilot-{tag}")
    base.mkdir()
    reference = base / "reference"
    reference.mkdir()
    ref_snapshot = render(root, reference, [], first)
    base_proof = collect_source(root, reference, top, source_recipe)
    # Only logical source is rebuilt. The physical and mapped reference stay sealed.
    if sha256(reference / "reset-basis.json") != sha256(historic / "original.json"):
        # The extra hierarchy checkpoint precedes flattening. Check the actual connectivity.
        signature = read(reference / "reset-basis.json")["modules"][top]
        original = read(historic / "original.json")["modules"][top]
        explicit_structure(original, signature)
    store = ExperimentStore(db)
    final_path = base / "study.json"
    summary = {"schema_version": 1, "kind": "system_timing_pilot", "name": "ec10_cv32e40p_fixed_pool",
               "top": top, "run_id": "ec10_" + fingerprint[:18], "result_path": str(final_path),
               "started_utc": datetime.now(timezone.utc).isoformat(), "status": "RUNNING", "trials": [],
               "pool_sha256": fingerprint, "arms": plan["arms"], "reference_reset": base_proof}
    store.begin(summary)
    vetted = {}
    batches = [(item["id"], [item]) for item in plan["pool"]]
    for name, patches in batches:
        if disk_usage(base).free < 320 * 1024 * 1024:
            raise ValueError("Budget has exhausted low-water disk space")
        out = base / name
        out.mkdir()
        trial = {"name": name, "source_sha256": "-".join(p["edit"]["candidate_target_sha256"] for p in patches),
                 "edits": patches, "module_equivalence": "UNKNOWN", "module_mapped": "NOT_RUN",
                 "core_source_equivalence": "UNKNOWN", "core_rtl_to_mapped": "NOT_RUN",
                 "placement_cts": "NOT_RUN", "physical_signoff": "OPEN", "synthesis": {"status": "NOT_RUN"}}
        started = monotonic()
        try:
            # Each changed file is an independent product of the predeclared region edit.
            hashes = render(root, out, patches, first)
            trial["candidate_sources"] = hashes
            trial["types"] = recheck_types(root, out, top, patches, first, hashes)
            trial["source_reset"] = collect_source(root, out, top, source_recipe)
            comp = compare_source(reference, out, patches, top)
            changed = comp["changed_modules"]
            all_local = changed and all(row["status"] == "PASS" for row in changed.values())
            trial["composition"] = comp
            trial["module_equivalence"] = "PASS" if all_local else "PARTIAL"
            trial["core_source_equivalence"] = comp["status"]
            if comp["status"] == "PASS":
                trial["synthesis"] = measurement(root, out, top, historic, recipe)
                vetted[name] = patches
        except (OSError, ValueError, KeyError) as error:
            trial["error"] = str(error)
        trial["elapsed_seconds"] = round(monotonic() - started, 3)
        summary["trials"].append(trial)
        save_json(out / "trial.json", trial)
        save_json(final_path, summary)
        print(name, trial["module_equivalence"], trial["core_source_equivalence"], trial["synthesis"]["status"],
              trial.get("error"), flush=True)
        if len(summary["trials"]) == len(plan["pool"]):
            eligible = [vetted[key][0] for key in plan["arms"].values() if key in vetted]
            if len(eligible) >= 2 and len({item["target_file"] for item in eligible}) >= 2:
                batches.append(("combined", eligible))
    if sha256(plan_file) != fingerprint or first["source_files"] != ref_snapshot:
        raise ValueError("The candidate pool or canonical source receipt changed")
    summary.update(status="PARTIAL", elapsed_seconds=round(monotonic() - begin, 3),
                   finished_utc=datetime.now(timezone.utc).isoformat(), algorithm_selected=False)
    save_json(final_path, summary)
    store.finish(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("historical_mapping", type=Path)
    parser.add_argument("--db", type=Path)
    parser.add_argument("--tag", choices=("v2", "v3"))
    args = parser.parse_args()
    run(args.root.resolve(), args.historical_mapping.resolve(), args.db or args.root.resolve() / "ec10.sqlite3", args.tag)

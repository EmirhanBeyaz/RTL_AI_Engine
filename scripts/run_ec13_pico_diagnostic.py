"""Run the sealed PicoRV32 sources through public native stages and upstream smoke."""
import argparse
from pathlib import Path

from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from rtl_engine.rtl_regions import verify_region_type
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.sequential_runner import prepare_design
from rtl_engine.source_snapshot import create_snapshot
from scripts.run_ec09_core import read
from scripts.run_ec13 import inspect_and_catalog


def run(root, tag="supplement"):
    folder = root / "picorv32" / tag
    folder.mkdir()
    source = Path(root / "upstream/picorv32")
    testbench = source / "testbench_ez.v"
    config = load_sequential_config(root / "manifests/picorv32-sequential.json")
    runner = EDARunner(config, folder)
    compiled = {"reference": config.reference, **{c.name: c.source_set for c in config.candidates}}
    snapshots = {name: create_snapshot(value, folder, name) for name, value in compiled.items()}
    smoke, structural, mapping, synthesis = {}, {}, {}, {}
    reference_ports = read(Path(read(root / "picorv32/inspection-receipt.json")["directory"]) /
                           "hierarchy.raw.json")["modules"][config.top]["ports"]
    signatures = {name: {"direction": pin["direction"], "width": len(pin["bits"]), "signed": pin.get("signed", 0)}
                  for name, pin in reference_ports.items()}
    for name, snapshot in snapshots.items():
        compile_log = runner.command(["iverilog", "-g2012", "-s", "testbench", "-o", f"{name}.vvp",
                                      str(testbench), *snapshot.compiled_files()], f"smoke-{name}-compile.log", timeout=25)
        smoke[name] = {"compile": compile_log, "status": compile_log["status"]}
        if compile_log["status"] == "PASS":
            simulation = runner.command(["vvp", f"{name}.vvp"], f"smoke-{name}.log", timeout=25)
            trace = [line for line in Path(simulation["log"]).read_text().splitlines()
                     if line.startswith(("ifetch", "write ", "read "))]
            smoke[name].update({"simulation": simulation, "status": simulation["status"], "transactions": trace})
        structural[name] = prepare_design(runner, name, snapshot, config.proof_context)
        synthesis[name] = runner.synthesize(name, snapshot)
        if name == "reference":
            mapping[name] = runner.measure_technology(name, snapshot, signatures)
    # Preserve the scope of this EQY diagnostic. It does not express the separate reset contract.
    formal = {}
    diagnostic = EDARunner(load_config(root / "manifests/picorv32.json", allow_empty_candidates=True), folder)
    for candidate in config.candidates:
        name = candidate.name
        old = read(root / "manifests/picorv32.json")
        old["reference"] = {"root": str(candidate.source_set.root), "files": list(candidate.source_set.files)}
        candidate_config = folder / f"{name}-source.json"
        save_json(candidate_config, old)
        evidence = folder / f"type-{name}"
        evidence.mkdir()
        inspect_and_catalog(load_config(candidate_config, allow_empty_candidates=True), evidence, config.reference.files[0])
        offer = next(row for row in read(root / "picorv32/pool.json")["selected"] if row["name"] == name)
        typed = verify_region_type(offer["receipt"], read(evidence / "catalog.json"))
        (folder / "trials" / name).mkdir(exist_ok=True)
        result = diagnostic.equivalent(name, snapshots["reference"], snapshots[name]) if typed else {"status": "ERROR"}
        formal[name] = {"type_admission": typed, "native_eqy": result,
                        "scope": "EQY partitioned RTL refinement under its native defined-value rules"}
        if result["status"] == "PASS":
            mapping[name] = runner.measure_technology(name, snapshots[name], signatures)
    trace = smoke["reference"].get("transactions", [])
    valid = bool(trace) and all(row["status"] == "PASS" and row["transactions"] == trace for row in smoke.values())
    save_json(folder / "results.json", {"status": "PARTIAL", "upstream_smoke": "PASS" if valid else "FAIL",
                                       "testbench_sha256": sha256(testbench),
                                       "smoke": smoke, "sequential_contract": structural,
                                       "rtl_native_diagnostic": formal, "generic_synthesis": synthesis, "mapped": mapping})
    print("Pico upstream smoke", valid, len(trace), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--tag", default="supplement")
    args = p.parse_args()
    run(args.root.resolve(),args.tag)

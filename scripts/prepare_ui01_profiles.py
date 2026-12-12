"""Prepare operator-owned profiles for the UI-01 academic demo."""
import argparse
import json
from pathlib import Path

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json
from scripts.demo_ec18 import model_profiles, parametric_profiles


def prepare(output, *, models=False):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    profiles = json.loads((PROJECT / "configs/demo_job_profiles.json").read_text())["profiles"]
    for spec in profiles.values():
        spec["manifest"] = str(PROJECT / "configs" / spec["manifest"])
    cases, _ = parametric_profiles(output, 70)
    for spec in cases.values():
        spec.update(operations=["inspect", "optimize_instance"], allow_objective_override=True)
    profiles.update(cases)
    profiles["deadline"] = {**profiles["cv32e40p_decoder_rv32imfc"], "timeout_seconds": 1}
    negative = json.loads((PROJECT / "configs/alu4_ppa_validation.json").read_text())
    negative["reference"] = str(PROJECT / "benchmarks/alu4/reference.sv")
    negative["candidates"] = [{**negative["candidates"][1], "path": str(PROJECT / "benchmarks/alu4/incorrect_shift.sv")}]
    for key in ("technology", "sdc"):
        negative["measurement"][key] = str(PROJECT / "configs" / negative["measurement"][key])
    save_json(output / "negative.json", negative)
    profiles["negative"] = {**profiles["alu4"], "manifest": "negative.json", "max_candidates": 1}
    if models:
        for device in ("cpu", "gpu"):
            folder = output / device
            folder.mkdir()
            routes = model_profiles(folder, device == "gpu", 150)
            sequential = routes["models_sequential"]
            profiles[f"sequential_{device}"] = {**sequential, "model_routes": f"{device}/sequential-routes.json"}
            base = json.loads((folder / "fallback-routes.json").read_text())
            single = base["providers"][device]
            save_json(folder / "single-routes.json", {
                "schema_version": 2, "providers": {device: single}, "budget": base["budget"],
                "roles": {"generate": [device]}, "orchestration": {"mode": "single_model"},
            })
            profiles[f"single_{device}"] = {**sequential, "model_routes": f"{device}/single-routes.json"}
        profiles["fallback"] = {**profiles["sequential_gpu"], "model_routes": "gpu/fallback-routes.json"}
    save_json(output / "profiles.json", {"schema_version": 1, "profiles": profiles})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--models", action="store_true")
    args = parser.parse_args()
    prepare(args.output, models=args.models)

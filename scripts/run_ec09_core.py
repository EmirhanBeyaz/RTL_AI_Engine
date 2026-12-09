"""EC-09 locked decoder requalification and core integration evidence."""
import argparse
import json
from pathlib import Path

from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_manager import evaluate
from rtl_engine.experiment_store import ExperimentStore
from scripts.run_cv32e40p_decoder import run_decoder_pilot
from scripts.run_cv32e40p_integration import run_integration

CONFIGS = PROJECT / "configs"
TARGET = "rtl/cv32e40p_compressed_decoder.sv"
CORE_TARGET = "third_party/cv32e40p/" + TARGET
INPUT_RESULT = PROJECT / "artifacts/ec08/20261208-ranking/comparison.json"


def read(path):
    return json.loads(Path(path).read_bytes())


def prepare(root, ec08):
    comparison = read(ec08)["modules"]["compressed_decoder"]
    arm = comparison["arms"]["structural"]
    if arm["k"]["1"]["best_id"] != "c01" or "c01" not in comparison["oracle_candidate_ids"]:
        raise ValueError("c01 is not the selected EC-08 region")
    result_file = Path(arm["result_path"])
    if sha256(result_file) != arm["result_sha256"]:
        raise ValueError("EC-08 native result differs from its recorded SHA")
    result = read(result_file)
    first = arm["rows"][0]
    if first["id"] != "c01" or first["eqy"] != "PASS" or first["mapped"] != first["binding"] or first["mapped"] != "PASS":
        raise ValueError("c01 lacks accepted EC-08 provenance")
    trial = next(row for row in result["trials"] if row["name"] == first["candidate"])
    selection = result_file.parent / trial["snapshot"] / TARGET
    if sha256(selection) != first["target_sha256"] or sha256(selection) != trial["source_manifest"]["file_sha256"][TARGET]:
        raise ValueError("EC-08 c01 source hash changed")
    root.mkdir(parents=True)
    candidate = root / "c01.sv"
    candidate.write_bytes(selection.read_bytes())
    block_path = CONFIGS / "cv32e40p_compressed_decoder_rv32imc.json"
    block = read(block_path)
    block["name"] = "cv32e40p_ec09_c01_fpu0"
    block["reference"]["root"] = str((CONFIGS / block["reference"]["root"]).resolve())
    for field in ("technology", "sdc"):
        block["measurement"][field] = str((CONFIGS / block["measurement"][field]).resolve())
    negative = next(item for item in block["candidates"] if item["expected_equivalence"] == "FAIL")
    negative["overrides"][TARGET] = str((CONFIGS / negative["overrides"][TARGET]).resolve())
    block["candidates"] = [
        {"name": "c01", "overrides": {TARGET: str(candidate)}, "expected_equivalence": "PASS"}, negative,
    ]
    save_json(root / "block-fpu0.json", block)
    pilot = read(CONFIGS / "cv32e40p_decoder_pilot.json")
    pilot.update(source_lock=str(CONFIGS / pilot["source_lock"]), core_manifest=str(CONFIGS / pilot["core_manifest"]),
                 integration_block="block-fpu0.json", block_manifests=["block-fpu0.json"], candidate="c01")
    save_json(root / "decoder-pilot.json", pilot)
    save_json(root / "candidate-binding.json", {
        "id": "c01", "ec08_comparison_sha256": sha256(ec08), "ec08_result_path": str(result_file),
        "ec08_result_sha256": sha256(result_file), "original_candidate_path": str(selection),
        "candidate_sha256": sha256(candidate), "block_config_sha256": sha256(root / "block-fpu0.json"),
        "decoder_pilot_sha256": sha256(root / "decoder-pilot.json"),
    })


def verify_inputs(root):
    binding = read(root / "candidate-binding.json")
    for file, key in (("c01.sv", "candidate_sha256"), ("block-fpu0.json", "block_config_sha256"),
                      ("decoder-pilot.json", "decoder_pilot_sha256")):
        if sha256(root / file) != binding[key]:
            raise ValueError(f"EC-09 input changed: {file}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "block", "integrate"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--ec08", type=Path, default=INPUT_RESULT)
    args = parser.parse_args()
    root = args.directory.resolve()
    if args.phase == "prepare":
        prepare(root, args.ec08)
        return 0
    verify_inputs(root)
    db = root / "experiments.sqlite3"
    if args.phase == "block":
        result = evaluate(load_config(root / "block-fpu0.json"), ExperimentStore(db), root / "block")
        save_json(root / "block-result.json", {"path": result["result_path"], "sha256": sha256(Path(result["result_path"])),
                                               "status": result["status"]})
        print(result["status"], result["result_path"], flush=True)
        return 0 if result["status"] == "PASS" else 2
    receipt = read(root / "technology/reference-latest.json")
    if sha256(Path(receipt["result_path"])) != receipt["sha256"]:
        raise ValueError("Reference technology receipt no longer matches")
    baseline = read(receipt["result_path"])
    if baseline.get("mapping", {}).get("status") != "PASS" or baseline.get("postmap", {}).get("status") == "NOT_RUN":
        raise ValueError("Record the unmodified technology baseline and postmap attempt first")
    block = read(root / "block-result.json")
    if block["status"] != "PASS" or sha256(Path(block["path"])) != block["sha256"]:
        raise ValueError("FPU=0 block requalification did not pass")
    pilot_path = root / "decoder-pilot.json"
    latest = root / "decoder-pilot/latest.json"
    decoder = read(read(latest)["result_path"]) if latest.exists() else {}
    if decoder.get("status") != "PASS_WITH_WARNINGS" or decoder.get("config_sha256") != sha256(pilot_path):
        decoder = run_decoder_pilot(pilot_path, root / "decoder-pilot", db)
    if decoder["status"] != "PASS_WITH_WARNINGS":
        return 2
    context = read(CONFIGS / "cv32e40p_core_integration.json")
    for field in ("source_lock", "decoder_pilot", "sleep_pilot"):
        context[field] = str(CONFIGS / context[field])
    context["decoder_pilot"] = str(pilot_path)
    context_path = root / "context-profile.json"
    if context_path.exists() and read(context_path) != context:
        raise ValueError("EC-09 context profile changed")
    if not context_path.exists():
        save_json(context_path, context)
    previous_sleep = read(PROJECT / "artifacts/platforms/cv32e40p_sleep/latest.json")["result_path"]
    result = run_integration(root / "integration", db, config_path=context_path,
                             decoder_result=Path(decoder["directory"]) / "results.json",
                             sleep_result=previous_sleep)
    return 0 if result["status"] == "PASS_WITH_WARNINGS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

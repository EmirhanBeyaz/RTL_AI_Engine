"""Recheck an EC-04 incomplete EQY witness with only top-level port matches."""
import argparse
from dataclasses import replace
import json
from pathlib import Path

from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.equivalence_results import classify_eqy
from rtl_engine.execution import save_json, sha256
from rtl_engine.source_snapshot import create_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, help="Native EC-04 popcount results.json")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    original = json.loads(args.original.read_text())
    config = load_config(PROJECT / "configs/cv32e40p_popcnt_ppa_validation.json")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    runner = EDARunner(config, output)
    reference = create_snapshot(config.reference, output, "reference")
    target = "rtl/cv32e40p_popcnt.sv"
    old = next(trial for trial in original["trials"] if trial.get("equivalence", {}).get("status") == "UNKNOWN"
               and trial["equivalence"].get("raw_status") == "FAIL")
    candidate_path = args.original.resolve().parent / old["snapshot"] / target
    if original["reference"]["digest"] != reference.digest or sha256(candidate_path) != old["source_manifest"]["file_sha256"][target]:
        raise ValueError("Control snapshots differ from EC-04")
    updated = replace(config.reference, members=tuple(
        replace(member, path=candidate_path) if member.relative_path == target else member
        for member in config.reference.members))
    candidate = create_snapshot(updated, output, "candidate")
    if candidate.digest != old["source_sha256"]:
        raise ValueError("Candidate snapshot digest changed")
    ref = runner.analyze("reference", reference)
    gate = runner.analyze("candidate", candidate)
    if ref["status"] != "PASS" or gate["status"] != "PASS" or ref["ports"] != gate["ports"]:
        raise ValueError("Proof interfaces do not match")
    ports = ref["ports"]
    trial = output / "trials/candidate"
    recipe = trial / "top-ports.eqy"
    matches = "".join(f"gold-match {port}\n" for port in sorted(ports))
    recipe.write_text(f"[gold]\n{runner.read_source(reference)}prep -top {config.top} -flatten\n\n"
                      f"[gate]\n{runner.read_source(candidate)}prep -top {config.top} -flatten\n\n"
                      f"[match {config.top}]\nnodefault\n{matches}\n"
                      f"[strategy simple]\nuse sat\ndepth {config.formal_depth}\n")
    workdir = trial / "eqy"
    command = runner.command(["eqy", "-d", str(workdir.relative_to(output)), str(recipe.relative_to(output))],
                             "trials/candidate/top-ports.log")
    proof = classify_eqy(workdir, command["returncode"], timed_out=command["status"] == "TIMEOUT")
    proof.update(workdir=str(workdir), config_sha256=sha256(recipe), log=command["log"])
    match_file = workdir / "matched.ids"
    actual = {tuple(line.split()) for line in match_file.read_text().splitlines()
              if line.strip() and not line.startswith("#")} if match_file.is_file() else set()
    if actual != {(config.top, port, port) for port in ports}:
        raise ValueError("EQY did not use the declared top-port matches")
    replay = runner.replay("candidate", reference, candidate, ports, proof) if proof["status"] == "FAIL" else None
    if not reference.unchanged(output) or not candidate.unchanged(output):
        raise ValueError("Replay changed a source snapshot")
    verdict = replay["status"] if replay and replay["status"] != "PASS" else proof["status"]
    save_json(output / "summary.json", {
        "schema_version": 1, "status": verdict, "original_status": old["equivalence"]["status"],
        "original_result_sha256": sha256(args.original), "original_replay": old["counterexample_replay"],
        "reference_sha256": reference.digest, "candidate_sha256": candidate.digest,
        "matched_ports": sorted(ports), "match_file_sha256": sha256(match_file), "proof": proof, "replay": replay,
    })
    print(verdict, replay)
    return 0 if verdict == "FAIL" and replay and replay["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

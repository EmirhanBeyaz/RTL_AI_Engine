"""Prove scoped stateless native partitions from Slang input to generic gates."""
import argparse
from pathlib import Path
from types import SimpleNamespace

from rtl_engine.eda_runner import EDARunner
from rtl_engine.execution import save_json, sha256
from scripts.run_ec09_core import read
from scripts.run_ec09_core_technology import unchanged, ys
from scripts.run_ec09_r1_mapping_stages import check_stage, is_real

PARTITIONS = {"cv32e40p_compressed_decoder", "cv32e40p_decoder", "cv32e40p_popcnt", "cv32e40p_ff_one"}


def certify(folder):
    capture = read(folder / "capture.json")
    if not unchanged(folder, capture["input_sha256"] | capture["output_sha256"]):
        raise ValueError("Exact captured synthesis inputs changed")
    ys_source = (folder / "capture.ys").read_text().split("read_liberty -lib -overwrite")[0]
    runner = EDARunner(SimpleNamespace(timeout_seconds=35), folder)
    status = ys(runner, "r1_slang_stateless", ys_source + "hierarchy -check -top cv32e40p_top\nproc\n"
                "write_json slang_before_synth.json\n")
    if status["status"] != "PASS":
        raise ValueError("Could not prepare the hierarchy before generic synthesis")
    for path, target in (("slang_before_synth.json", "stateless_source.json"),
                         ("before-dff.json", "stateless_generic.json")):
        all_modules = read(folder / path)["modules"]
        selected = {name: data for name, data in all_modules.items() if name.split("$")[0] in PARTITIONS and is_real(data)}
        if set(name.split("$")[0] for name in selected) != PARTITIONS:
            raise ValueError("The selected native stateless definitions were not present")
        for module in selected.values():
            if module.get("memories") or any(c["type"] in all_modules or any(word in c["type"].lower()
                   for word in ("dff", "latch", "mem")) for c in module["cells"].values()):
                raise ValueError("The selected partition contains hierarchy or state")
        save_json(folder / target, {"modules": selected})
    summary = check_stage(folder, "source-generic", "stateless_source.json", "stateless_generic.json", 25)
    summary["scope"] = "Four stateless native module definitions within the exact Slang and generic synthesis contexts."
    summary["bound_input_sha256"] = {name: sha256(folder / name) for name in
                                    ("capture.json", "slang_before_synth.json", "r1_slang_stateless.ys", "before-dff.json")}
    save_json(folder / "source-generic-proof/results.json", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    certify(parser.parse_args().folder.resolve())

"""Equal-budget placement/CTS diagnostics for EC-11 independent D0 and D4."""
import argparse
from pathlib import Path
import shutil

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json
from scripts.audit_ec09_r1_physical import check
from scripts.run_ec09_core import read
from scripts.run_ec09_r1_physical import run
from scripts.run_ec10_timing import reports


def place(root):
    target = root / "independent"
    paths = {}
    top = "cv32e40p_dual"
    tool = PROJECT / ".cache/ec09-r1-openroad"
    for case in ("D0", "D4"):
        if shutil.disk_usage(root).free < 6 * 2**30:
            paths[case] = {"status": "NOT_RUN", "reason": "Less than 6 GiB free"}
            continue
        out = target / case / "placement"
        try:
            run(target / case / "mapped", out, tool, True, True, top=top, die_size=570)
            result = read(out / "results.json")
            paths[case] = {"status": result["status"], "report": str(out / "results.json")}
            if result["status"] == "OBSERVED":
                check(out, top=top)
                audit = read(out / "formal_and_timing_audit.json")
                timing_dir = out / "timing"
                reports(out, timing_dir, mode="placement_cts", top=top, clock_ports={"clk_i", "rst_ni"},
                        count=6, openroad=tool, worst_slack=True)
                paths[case].update({"mapped_to_physical": audit["status"],
                                    "timing": str(timing_dir / "receipt.json"),
                                    "rtl_to_mapped": "NOT_RUN", "physical_signoff": "OPEN"})
        except (OSError, KeyError, ValueError) as error:
            paths[case] = {"status": "ERROR", "error": str(error)}
        save_json(root / "placement-cts.json", paths)
    return paths


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    place(args.root.resolve())

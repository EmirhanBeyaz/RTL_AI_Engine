"""Conservative classification of EQY evidence; a top-level FAIL is insufficient."""
from pathlib import Path
import re


def classify_eqy(workdir, returncode, *, timed_out=False):
    workdir = Path(workdir)
    statuses = []
    for path in sorted(workdir.glob("strategies/*/*/status")):
        words = path.read_text(errors="replace").split()
        statuses.append({"path": str(path.relative_to(workdir)),
                         "partition": path.parent.parent.name,
                         "status": words[0] if words else "EMPTY"})
    traces = [str(p.relative_to(workdir)) for p in sorted(workdir.rglob("trace*.vcd"))
              if p.stat().st_size > 0]
    groups = {}
    for item in statuses:
        groups.setdefault(item["partition"], set()).add(item["status"])
    unresolved = {name: values for name, values in groups.items() if "PASS" not in values}
    root_pass = (workdir / "PASS").is_file()
    root_fail = (workdir / "FAIL").is_file()
    partition_file = workdir / "partition.list"
    expected = set()
    if partition_file.exists():
        for line in partition_file.read_text().splitlines():
            words = line.split()
            if len(words) >= 3 and words[2] == ":":
                expected.add(words[1])
    evidence = {"returncode": returncode, "strategy_statuses": statuses,
                "counterexamples": traces, "expected_partitions": sorted(expected),
                "root_pass": root_pass, "root_fail": root_fail}

    def result(status, reason):
        return {"status": status, "reason": reason, **evidence}

    if timed_out:
        return result("TIMEOUT", "Runner wall-clock limit exceeded; process group terminated.")
    if returncode is None or returncode < 0 or (root_pass and root_fail):
        return result("ERROR", "Missing/abnormal exit or contradictory top-level markers.")
    if root_pass and returncode == 0 and expected and expected <= groups.keys() and not unresolved:
        return result("PASS", "EQY exit 0, top-level PASS and all observed partitions proven.")
    if root_pass or returncode == 0:
        return result("ERROR", "Successful exit/PASS disagrees with partition evidence.")
    if any(values - {"PASS", "FAIL", "UNKNOWN", "TIMEOUT", "ERROR"} for values in groups.values()):
        return result("ERROR", "Unrecognized or empty strategy status.")
    if any("ERROR" in values for values in unresolved.values()):
        return result("ERROR", "An unresolved partition reports an engine/tool error.")
    failed = {name for name, values in unresolved.items() if "FAIL" in values}
    # Require a trace from the failing partition, not an unrelated or stale trace.
    witnessed = False
    for trace in traces:
        parts = Path(trace).parts
        if len(parts) <= 2 or parts[0] != "strategies" or parts[1] not in failed:
            continue
        strategy = workdir.joinpath(*parts[:3])
        logs = "\n".join(p.read_text(errors="replace") for p in strategy.rglob("*.log"))
        if re.search(r"model found for base case: FAIL!|Assert failed|BMC failed", logs):
            witnessed = True
    if root_fail and failed and witnessed:
        return result("FAIL", "Failing strategy and nonempty counterexample trace in that partition.")
    if failed:
        return result("UNKNOWN", "Failure indication lacks a counterexample trace; not accepted as disproven.")
    if any("TIMEOUT" in values for values in unresolved.values()):
        return result("TIMEOUT", "An unresolved strategy explicitly reports TIMEOUT.")
    if unresolved and all("UNKNOWN" in values for values in unresolved.values()):
        logs = "\n".join(p.read_text(errors="replace")
                         for pattern in ("strategies/**/*.log", "strategies/**/logfile*.txt")
                         for p in workdir.glob(pattern))
        if re.search(r"timed out|timeout reached|reached timeout|Interrupted SAT solver: TIMEOUT", logs, re.I):
            return result("TIMEOUT", "Unresolved strategy explicitly reports a timeout.")
        return result("UNKNOWN", "Equivalence not proven; no failing strategy with counterexample.")
    return result("ERROR", "EQY did not produce sufficient completed strategy evidence.")

"""Bounded, source-pinned acceptance of unused package parameters; retain diagnostics."""
from collections import Counter
import re

from .configuration import keys, relative_path
from .execution import sha256


def load_lint_policy(data, sources):
    keys(data, {"schema_version", "waivers"}, "lint_policy")
    if set(data) != {"schema_version", "waivers"} or type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise ValueError("Unsupported lint_policy schema")
    rules = data["waivers"]
    if not isinstance(rules, list) or not 1 <= len(rules) <= 32:
        raise ValueError("lint_policy requires 1..32 explicit waivers")
    members = {m.relative_path: m.path for m in sources.members}
    seen = set()
    for rule in rules:
        fields = {"code", "file", "source_sha256", "max_count", "reason"}
        keys(rule, fields, "lint waiver")
        if set(rule) != fields or rule["code"] != "UNUSEDPARAM":
            raise ValueError("Initial lint waivers support UNUSEDPARAM only")
        name = relative_path(rule["file"], "lint waiver file")
        if name not in members or rule["source_sha256"] != sha256(members[name]):
            raise ValueError("Lint waiver source is missing or its SHA-256 changed")
        if type(rule["max_count"]) is not int or not 1 <= rule["max_count"] <= 10000:
            raise ValueError("Lint waiver max_count must be an integer in 1..10000")
        if not isinstance(rule["reason"], str) or not rule["reason"].strip() or len(rule["reason"]) > 1000:
            raise ValueError("Lint waiver requires a nonempty review reason")
        pair = rule["code"], name
        if pair in seen:
            raise ValueError("Duplicate lint waiver")
        seen.add(pair)
    return {"schema_version": 1, "waivers": [dict(r) for r in rules]}


def classify_lint(result, text, snapshot, policy=None):
    records, waived, rejected, counts = [], [], [], Counter()
    rules = {(r["code"], f'{snapshot.prefix}/{r["file"]}'): r for r in (policy or {}).get("waivers", [])}
    for line in text.splitlines():
        if not line.startswith("%Warning"):
            continue
        match = re.match(r"%Warning-([A-Z0-9_]+): (?:([^:\s]+):(\d+):(?:(\d+):)? )?", line)
        record = {"code": match[1] if match else "UNPARSED", "file": match[2] if match else None,
                  "line": int(match[3]) if match and match[3] else None, "diagnostic": line}
        records.append(record)
        # Preserve the pre-existing filename convention exception.
        if record["code"] == "DECLFILENAME":
            waived.append({**record, "reason": "Existing candidate filename convention"})
            continue
        rule = rules.get((record["code"], record["file"]))
        if rule:
            key = record["code"], record["file"]
            counts[key] += 1
            if snapshot.file_hashes.get(rule["file"]) == rule["source_sha256"] and counts[key] <= rule["max_count"]:
                waived.append({**record, "reason": rule["reason"]})
                continue
        rejected.append(record)
    result.update(process_status=result["status"], warning_types=[r["code"] for r in records],
                  warning_count=len(records), warnings_by_type=dict(Counter(r["code"] for r in records)),
                  lint_clean=result["status"] == "PASS" and not records,
                  diagnostics=records, accepted_warnings=waived, unaccepted_warnings=rejected)
    if result["status"] == "PASS":
        if rejected or re.search(r"^%Error", text, re.M):
            result.update(status="ERROR", reason="Unaccepted lint diagnostics; see retained raw log and source-pinned policy")
        elif policy and records:
            result.update(status="PASS_WITH_WARNINGS", reason="Only explicitly accepted diagnostics; not clean lint")
    return result


def lint_accepted(result):
    return result["status"] in {"PASS", "PASS_WITH_WARNINGS"}

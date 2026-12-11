"""Snapshot-bound expression regions from Slang's elaborated SystemVerilog AST."""
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from .experiment_manager import fingerprint
from .hardware_knowledge import bind_artifacts
from .region_transformations import common_offer, expression_shape, transformation_offer
from .execution import ExecutionStopped, sha256

REGION_EDITS = "region_edits_v1"
MAX_EXPRESSION_BYTES = 320
MAX_CONTEXT_REGIONS = 4
TOKEN = re.compile(
    r"\s+|(?:[0-9][0-9_]*'s?[bodh][0-9a-fA-F_]+|'[01]|[0-9][0-9_]*)"
    r"|[A-Za-z_][A-Za-z0-9_]*|===|!==|==|!=|&&|\|\||<<<|>>>|<<|>>|<=|>="
    r"|[()\[\]{}:,?~!&|^+*/%<>-]"
)
def _hash(data):
    return hashlib.sha256(data).hexdigest()


class RegionEditError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class RegionSchedule:
    """One distinct, transformation-eligible source region per independent attempt."""
    snapshot_sha256: str
    region_ids: tuple[str, ...]

    @classmethod
    def from_manifest(cls, value):
        if (not isinstance(value, dict) or set(value) != {"schema_version", "snapshot_sha256", "region_ids"}
                or type(value["schema_version"]) is not int or value["schema_version"] != 1):
            raise ValueError("Invalid region schedule manifest v1")
        snapshot, ids = value["snapshot_sha256"], value["region_ids"]
        if (not isinstance(snapshot, str) or not re.fullmatch(r"[a-f0-9]{64}", snapshot)
                or not isinstance(ids, list) or not 1 <= len(ids) <= 64
                or any(not isinstance(key, str) or not re.fullmatch(r"r_[a-f0-9]{24}", key) for key in ids)
                or len(ids) != len(set(ids))):
            raise ValueError("Region schedule requires a source SHA and distinct region IDs")
        return cls(snapshot, tuple(ids))

    def select(self, catalog, attempt):
        if catalog["snapshot_sha256"] != self.snapshot_sha256:
            raise RegionEditError("REGION_SNAPSHOT_MISMATCH")
        if not 1 <= attempt <= len(self.region_ids):
            raise RegionEditError("REGION_SCHEDULE_EXHAUSTED")
        catalog_by_id = {region["region_id"]: region for region in catalog["regions"]}
        selected = [catalog_by_id.get(key) for key in self.region_ids]
        if any(region is None or not common_offer(region) for region in selected):
            raise RegionEditError("REGION_SCHEDULE_INELIGIBLE")
        return [selected[attempt - 1]]


def _walk(node):
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        yield node
        for key, child in node.items():
            if key != "type":
                yield from _walk(child)


def _type(data, declarations=None, seen=frozenset()):
    if isinstance(data, str) and declarations is not None:
        address = data.partition(" ")[0]
        if address not in seen:
            return _type(declarations.get(address), declarations, seen | {address})
    if not isinstance(data, dict):
        return None
    kind = data.get("kind")
    if kind == "TypeAlias":
        return _type(data.get("target"), declarations, seen)
    if kind == "EnumType":
        return _type(data.get("baseType"), declarations, seen)
    if kind == "ScalarType":
        return {"width": 1, "signed": data.get("isSigned")}
    if kind == "PredefinedIntegerType":
        width = {"byte": 8, "shortint": 16, "int": 32, "integer": 32,
                 "longint": 64, "time": 64}.get(data.get("name"))
        if width is not None:
            # With detailed types Slang encodes unsigned integers as packed vectors.
            return {"width": width, "signed": data["name"] != "time"}
    if kind == "PackedArrayType":
        bounds = re.fullmatch(r"\[(-?\d+):(-?\d+)\]", data.get("range", ""))
        element = _type(data.get("elementType", {}), declarations, seen)
        if bounds and element:
            left, right = map(int, bounds.groups())
            return {"width": (abs(left - right) + 1) * element["width"], "signed": element["signed"]}
    return None


class SourceRanges:
    def __init__(self, path, source):
        self.path = path
        self.source = source
        self.lines = source.splitlines(keepends=True)
        self.offsets = [0]
        for line in self.lines:
            self.offsets.append(self.offsets[-1] + len(line))

    def span(self, node):
        # Slang reports one-based columns with an exclusive end.
        if any(node.get("source_file_" + key) != self.path for key in ("start", "end")):
            return None
        coords = [(node.get("source_line_" + key), node.get("source_column_" + key)) for key in ("start", "end")]
        offsets = []
        for line, column in coords:
            if not (type(line) is int and type(column) is int and 1 <= line <= len(self.lines)
                    and 1 <= column <= len(self.lines[line - 1].rstrip(b"\r\n")) + 1):
                return None
            offsets.append(self.offsets[line - 1] + column - 1)
        if offsets[0] < offsets[1]:
            return offsets, coords
        return None

    def text(self, node):
        span = self.span(node)
        if span:
            start, end = span[0]
            return self.source[start:end].decode("utf-8", errors="replace")
        return None


def _symbols(node, declarations):
    symbols = {}
    for item in _walk(node):
        if item.get("kind") != "NamedValue" or not isinstance(item.get("symbol"), str):
            continue
        address, _, name = item["symbol"].partition(" ")
        if not name:
            continue
        declaration = declarations.get(address, {})
        value_type = _type(declaration.get("type", item.get("type", {})))
        details = {"name": name, "type": value_type}
        if "constant" in item:
            details["elaborated_constant"] = item["constant"]
        symbols[name] = details
    return [symbols[name] for name in sorted(symbols)]


def _expressions(node, ranges, guards=(), combinational=False):
    """Walk only source-bearing procedural/continuous contexts of the selected top."""
    if isinstance(node, list):
        for item in node:
            yield from _expressions(item, ranges, guards, combinational)
        return
    if not isinstance(node, dict):
        return
    kind = node.get("kind")
    if kind == "Instance":
        return
    if kind == "ContinuousAssign":
        yield from _expressions(node["assignment"], ranges, guards, True)
        return
    if kind == "ProceduralBlock":
        if node.get("procedureKind") == "AlwaysComb":
            yield from _expressions(node.get("body"), ranges, guards, True)
        return
    if combinational and kind == "Assignment" and not node.get("isNonBlocking"):
        yield "assignment_rhs", node["right"], node["left"], guards
        return
    if combinational and kind == "Conditional":
        conditions = [entry["expr"] for entry in node.get("conditions", []) if "expr" in entry]
        if len(conditions) == 1:
            expr = conditions[0]
            yield "condition", expr, None, guards
            for branch, takes_branch in (("ifTrue", True), ("ifFalse", False)):
                yield from _expressions(node.get(branch), ranges, guards + (("if", expr, [], takes_branch),), True)
        return
    if combinational and kind == "Case":
        selector = node["expr"]
        yield "case_selector", selector, None, guards
        for item in node.get("items", []):
            labels = item.get("expressions", [])
            yield from _expressions(item.get("stmt"), ranges, guards + (("case", selector, labels, True),), True)
        default = node.get("defaultCase")
        yield from _expressions(default, ranges, guards + (("case_default", selector, [], True),), True)
        return
    for key in ("members", "body", "list", "expr"):
        if key in node:
            yield from _expressions(node[key], ranges, guards, combinational)


def _lexically_admitted(expression, allowed=None):
    if not expression or len(expression) > MAX_EXPRESSION_BYTES or not expression.isascii():
        return False
    if any(item in expression for item in ("//", "/*", "*/", "++", "--")):
        return False
    cursor = 0
    expected = []
    closing = {"(": ")", "[": "]", "{": "}"}
    for match in TOKEN.finditer(expression):
        if match.start() != cursor:
            return False
        cursor = match.end()
        token = match.group()
        if token in closing:
            expected.append(closing[token])
        elif token in closing.values():
            if not expected or token != expected.pop():
                return False
        if allowed is not None and (token[0].isalpha() or token.startswith("_")):
            if token not in allowed or re.match(r"\s*\(", expression[cursor:]):
                return False
    return cursor == len(expression) and not expected and bool(expression.strip())


def extract_regions(ast, source_path, source, *, target, snapshot_sha256, module, context_sha256, structural=False,
                    declarations=None):
    instances = [m for m in ast["design"]["members"] if m.get("kind") == "Instance" and m.get("name") == module]
    if len(instances) != 1 or instances[0].get("source_file") != source_path:
        raise ValueError("Region target must be the elaborated top definition")
    instance = instances[0]
    ranges = SourceRanges(source_path, source)
    if declarations is None:
        declarations = {str(item["addr"]): item for item in _walk(ast) if "addr" in item}
    groups = {}
    for role, expr, output, guards in _expressions(instance["body"], ranges):
        raw_span = ranges.span(expr)
        expression = ranges.text(expr)
        effective_type = _type(expr.get("type", {}))
        source_type = _type(expr.get("operand", {}).get("type", {})) if expr["kind"] == "Conversion" else effective_type
        if (not raw_span or not effective_type or not source_type or not _lexically_admitted(expression)
                or any(value["signed"] is None for value in (effective_type, source_type))):
            continue
        (start, end), positions = raw_span
        operators = sorted({item["op"] for item in _walk(expr) if isinstance(item.get("op"), str)})
        scope = groups.setdefault((start, end, role), {
            "region_id": "r_" + fingerprint([REGION_EDITS, snapshot_sha256, context_sha256, target, module,
                                              start, end, role, _hash(source[start:end])])[:24],
            "kind": role, "expression_kind": expr["kind"], "operators": operators,
            "file": target, "module": module, "instance": instance["name"], "original": expression,
            "original_sha256": _hash(source[start:end]),
            "source": {"start_byte": start, "end_byte": end,
                       "start": list(positions[0]), "end": list(positions[1])},
            "edit_scope": "replace_expression", "sites": [],
        })
        if not scope["operators"] and operators:
            scope["operators"] = operators
        scope["sites"].append({
            "type": effective_type, "source_type": source_type, "constant": expr.get("constant"),
            "reads": _symbols(expr, declarations),
            "writes": _symbols(output, declarations) if output else [],
            "enclosing_controls": [
                {"kind": family, "selector": ranges.text(control),
                 "labels": [ranges.text(label) for label in labels], "takes_branch": take,
                 "reads": _symbols(control, declarations)}
                for family, control, labels, take in guards
            ],
        })
        if structural:
            scope.setdefault("structural_sites", []).append(expression_shape(expr, _type))
            scope.setdefault("transformation_sites", []).append(transformation_offer(expr, ranges.text, _type))
    regions = [groups[key] for key in sorted(groups)]
    if len({entry["region_id"] for entry in regions}) != len(regions):
        raise ValueError("Region ID collision")
    occurrences = Counter(region["original_sha256"] for region in regions)
    for region in regions:
        region["same_text_regions"] = occurrences[region["original_sha256"]]
    return regions


def capture_regions(runner, snapshot, target, knowledge, sealed, label, *, structural=False):
    """Capture only elaborated expressions owned by the selected frozen target."""
    if not snapshot.unchanged(runner.directory):
        raise ValueError("Region source snapshot changed")
    path = f"{snapshot.prefix}/{target}"
    base = runner.directory / f"regions/{label}"
    base.mkdir(parents=True, exist_ok=False)
    ast_path = base / "slang.json"
    version = runner.command(["slang", "--version"], f"regions/{label}/slang-version.log", 15)
    if version["status"] != "PASS":
        raise ValueError("Slang version probe failed")
    executable = Path(version["executable"]).resolve()
    binary_digest = sha256(executable)
    if sealed.setdefault(str(executable), binary_digest) != binary_digest:
        raise ValueError("Slang executable changed")
    args = ["slang", "--top", runner.config.top, "--single-unit", "--ast-json",
            str(ast_path.relative_to(runner.directory)), "--ast-json-source-info", "--ast-json-detailed-types"]
    args += [f"-G{name}={value}" for name, value in sorted(runner.config.parameters.items())]
    args += ["-I" + item for item in snapshot.include_directories()]
    args += ["-D" + name + ("=" + str(value) if value is not None else "")
             for name, value in sorted(snapshot.sources.defines.items())]
    command = runner.command(args + snapshot.compiled_files(), f"regions/{label}/slang.log")
    if command["status"] in {"TIMEOUT", "CANCELLED"}:
        raise ExecutionStopped(command["status"])
    if command["status"] != "PASS" or not snapshot.unchanged(runner.directory):
        raise ValueError("Region elaboration failed or input changed")
    top = runner.config.top
    ast = json.loads(ast_path.read_text())
    root = next((item for item in ast["design"]["members"] if item.get("kind") == "Instance" and item.get("name") == top), None)
    if not root:
        raise ValueError("Slang top missing")
    declarations = {str(node["addr"]): node for node in _walk(ast) if "addr" in node}
    ports = {node["name"]: (_type(node.get("type", {}), declarations), node.get("direction")) for node in root["body"]["members"]
             if node.get("kind") == "Port"}
    expected_ports = knowledge["instances"][top]["ports"]
    direction = {"input": "In", "output": "Out"}
    if set(ports) != set(expected_ports) or any(
        shape is None or shape["width"] != expected_ports[name]["width"]
        or actual_direction != direction[expected_ports[name]["direction"]]
        or ("signed" in expected_ports[name] and shape["signed"] != bool(expected_ports[name]["signed"]))
        for name, (shape, actual_direction) in ports.items()
    ):
        raise ValueError("Slang interface differs from HKL")
    context = knowledge["context_sha256"]
    source = (runner.directory / path).read_bytes()
    if _hash(source) != snapshot.file_hashes[target]:
        raise ValueError("Region target source changed")
    regions = extract_regions(ast, path, source, target=target, snapshot_sha256=snapshot.digest,
                              module=top, context_sha256=context, structural=structural)
    return {"schema_version": 1, "kind": "rtl_expression_regions", "protocol": REGION_EDITS,
            "snapshot_sha256": snapshot.digest, "target_file": target, "target_sha256": _hash(source),
            "module": top, "knowledge_context_sha256": context, "regions": regions,
            "slang_port_types": {name: typed for name, (typed, _) in ports.items()},
            "parameters": dict(runner.config.parameters),
            "evidence": bind_artifacts(runner.directory, {"ast": ast_path, "log": Path(command["log"]),
                                                        "version": Path(version["log"])}, sealed)}


def prompt_regions(catalog, attempt, counterexample=None):
    def priority(region):
        signal_names = {signal["name"] for site in region["sites"] for signal in site["reads"]}
        outputs = {signal["name"] for site in region["sites"] for signal in site["writes"]}
        mismatch = bool(counterexample and outputs & set(counterexample.mismatched_outputs))
        return (not mismatch, not bool(signal_names), not bool(region["operators"]),
                region["kind"] == "case_selector", len(region["original"]), region["source"]["start_byte"])
    ranked = sorted(catalog["regions"], key=priority)
    if counterexample:
        return ranked[:MAX_CONTEXT_REGIONS]
    if not ranked:
        return []
    start = MAX_CONTEXT_REGIONS * (attempt - 1) % len(ranked)
    return (ranked + ranked)[start:start + min(MAX_CONTEXT_REGIONS, len(ranked))]


def apply_region_edit(source, catalog, snapshot_sha256, selected, edits):
    """Produce one candidate from one authorized expression and seal its exact span."""
    data = source.encode("utf-8")
    if snapshot_sha256 != catalog["snapshot_sha256"] or _hash(data) != catalog["target_sha256"]:
        raise RegionEditError("REGION_SNAPSHOT_MISMATCH")
    if not isinstance(edits, list) or len(edits) != 1:
        raise RegionEditError("INVALID_REGION_EDIT")
    edit, = edits
    if not isinstance(edit, dict) or set(edit) != {"region_id", "replacement"}:
        raise RegionEditError("INVALID_REGION_EDIT")
    region = next((item for item in selected if item["region_id"] == edit["region_id"]), None)
    if region is None or region not in catalog["regions"]:
        raise RegionEditError("REGION_NOT_OFFERED")
    start, end = (region["source"][key] for key in ("start_byte", "end_byte"))
    if not 0 <= start < end <= len(data) or _hash(data[start:end]) != region["original_sha256"]:
        raise RegionEditError("REGION_SOURCE_MISMATCH")
    replacement = edit["replacement"]
    allowed = {signal["name"] for site in region["sites"] for signal in site["reads"]}
    if not isinstance(replacement, str) or not _lexically_admitted(replacement, allowed):
        raise RegionEditError("REGION_EXPRESSION_OUT_OF_SCOPE")
    expression = replacement.strip().encode("ascii")
    # Group non-identical replacements to protect their enclosing expression boundary.
    inserted = expression if expression == data[start:end] else b"(" + expression + b")"
    candidate = data[:start] + inserted + data[end:]
    receipt = {"schema_version": 1, "protocol": REGION_EDITS, "application": "PASS",
               "region_id": region["region_id"], "base_snapshot_sha256": snapshot_sha256,
               "base_target_sha256": catalog["target_sha256"], "candidate_target_sha256": _hash(candidate),
               "original": region["original"], "replacement": expression.decode("ascii"),
               "source": region["source"], "kind": region["kind"],
               "candidate_byte_range": [start, start + len(inserted)],
               "types": [[site["type"], site["source_type"]] for site in region["sites"]]}
    return candidate.decode("utf-8"), receipt


def candidate_region(receipt, candidate_regions):
    if candidate_regions["target_sha256"] != receipt["candidate_target_sha256"]:
        return None
    lo, hi = receipt["candidate_byte_range"]
    matches = [region for region in candidate_regions["regions"]
               if region["kind"] == receipt["kind"] and lo <= region["source"]["start_byte"]
               and region["source"]["end_byte"] <= hi]
    return matches[0] if len(matches) == 1 else None


def verify_region_type(receipt, candidate_regions):
    match = candidate_region(receipt, candidate_regions)
    return match is not None and [[site["type"], site["source_type"]] for site in match["sites"]] == receipt["types"]


def surface_kind(original, replacement):
    if original == replacement:
        return "REFERENCE_REPEAT"
    # Remove trivia only for the explicit lexical no-op category. AST comparison is separate.
    stripped = re.sub(r"//[^\n]*|/\*.*?\*/", " ", replacement, flags=re.S)
    if _lexically_admitted(original) and _lexically_admitted(stripped):
        first = [token for token in TOKEN.findall(original) if not token.isspace()]
        second = [token for token in TOKEN.findall(stripped) if not token.isspace()]
        if first == second:
            return "TRIVIA_ONLY"
    return "TEXT_CHANGED"

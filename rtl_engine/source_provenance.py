"""Hash-bound source ranges, instance catalogs, and native netlist provenance."""
from collections import defaultdict, deque
from dataclasses import dataclass
import re
from pathlib import Path

from .execution import sha256
from .experiment_manager import fingerprint
from .rtl_regions import _type, _walk, extract_regions

LOCATION = re.compile(r"^(.+?):(\d+)\.(\d+)(?:-(\d+)\.(\d+))?$")


def native_location(value):
    match = LOCATION.fullmatch(value)
    if not match:
        return None
    path, line, column, last_line, last_column = match.groups()
    start = int(line), int(column)
    end = (int(last_line), int(last_column)) if last_line else None
    return path, start, end


@dataclass(frozen=True)
class Sources:
    root: Path
    prefix: str
    hashes: dict[str, str]

    def resolve(self, location):
        prefix = self.prefix.rstrip("/") + "/"
        if not location.startswith(prefix):
            return None
        logical = location.removeprefix(prefix)
        if logical not in self.hashes:
            return None
        folder = (self.root / self.prefix).resolve()
        path = (folder / logical).resolve()
        if not path.is_relative_to(folder) or sha256(path) != self.hashes[logical]:
            raise ValueError(f"Source SHA mismatch: {logical}")
        return logical, path


def verify_terminal_graph(left, right, cell_pairs):
    """Prove a bijection of all cell terminals and top ports, including constants."""
    if set(cell_pairs) != set(left["cells"]) or set(cell_pairs.values()) != set(right["cells"]) or (
            len(set(cell_pairs.values())) != len(cell_pairs)):
        raise ValueError("Terminal graph inventory differs")
    fwd, back = {}, {}

    def pairs(a, b):
        if len(a) != len(b):
            raise ValueError("Terminal width changed")
        for x, y in zip(a, b):
            if isinstance(x, str) or isinstance(y, str):
                if x != y:
                    raise ValueError("Terminal constant changed")
            elif fwd.setdefault(x, y) != y or back.setdefault(y, x) != x:
                raise ValueError("Pin connectivity differs")

    if set(left["ports"]) != set(right["ports"]):
        raise ValueError("Top port set changed")
    for name, p in left["ports"].items():
        q = right["ports"][name]
        if p["direction"] != q["direction"]:
            raise ValueError("Top port direction changed")
        pairs(p["bits"], q["bits"])
    for name, other in cell_pairs.items():
        a, b = left["cells"][name], right["cells"][other]
        if any(a[key] != b[key] for key in ("type", "parameters", "port_directions")) or (
                set(a["connections"]) != set(b["connections"])):
            raise ValueError(f"Cell model, parameters or interface changed: {name}")
        for pin, bits in a["connections"].items():
            pairs(bits, b["connections"][pin])
    return fwd


def export_names(canonical, long_named, short_export, long_export):
    def order(module, file):
        places = {}
        for name, cell in module["cells"].items():
            site = native_location(cell["attributes"].get("src", ""))
            if site is None or site[0] != file or site[1] in places:
                raise ValueError("Native Verilog instance source order unavailable")
            places[site[1]] = name
        return [places[k] for k in sorted(places)]
    old = order(short_export, "netlist.v")
    new = order(long_export, "fullnames.v")
    if len(old) != len(new):
        raise ValueError("Paired export has a different instance count")
    matches = dict(zip(old, new))
    verify_terminal_graph(short_export, long_export, matches)
    verify_terminal_graph(canonical, long_export, {name: name for name in canonical["cells"]})
    verify_terminal_graph(canonical, long_named, {name: name for name in canonical["cells"]})
    return matches


def _concrete_instances(ast, declarations):
    def children(body, prefix):
        for node in body.get("members", []):
            kind = node.get("kind")
            if kind == "GenerateBlockArray":
                scope = node.get("name")
                variable = (node.get("loopVariable") or "").split(" ")[-1]
                for entry in node.get("members", []):
                    if entry.get("kind") != "GenerateBlock" or entry.get("isUninstantiated"):
                        continue
                    indices = [item.get("value", "") for item in entry.get("members", [])
                               if item.get("kind") == "Parameter" and item.get("name") == variable]
                    if scope and len(indices) == 1 and re.fullmatch(r"-?\d+", indices[0]):
                        yield from children(entry, (*prefix, f"{scope}[{indices[0]}]"))
            elif kind == "GenerateBlock" and not node.get("isUninstantiated"):
                scope = node.get("name", "")
                yield from children(node, (*prefix, scope) if scope else prefix)
            elif kind == "Instance":
                shape = node.get("body")
                if isinstance(shape, str):
                    shape = declarations.get(shape.partition(" ")[0])
                if isinstance(shape, dict):
                    path = (*prefix, node["name"])
                    yield path, node, shape
                    yield from children(shape, path)
    return dict((path, (node, body)) for path, node, body in children(ast["design"], ()))


def catalog_instances(ast, top, hierarchical, sources, snapshot_sha256):
    declarations = {str(node["addr"]): node for node in _walk(ast) if "addr" in node}
    ast_instances = _concrete_instances(ast, declarations)
    by_dotted_path = defaultdict(list)
    for path, value in ast_instances.items():
        by_dotted_path[".".join(path)].append(value)
    results = {}

    def descend(module, path):
        design = hierarchical[module]
        matches = by_dotted_path[".".join(path)]
        ref = matches[0] if len(matches) == 1 else None
        origin = native_location(design["attributes"].get("src", ""))
        if not origin or ref is None:
            results[path] = {"status": "UNRESOLVED", "reason": "No exact Slang instance path or native origin"}
        else:
            node, body = ref
            source = sources.resolve(origin[0])
            slang_ports = {}
            for item in body.get("members", []):
                if item.get("kind") == "Port":
                    data = _type(item.get("type"), declarations)
                    slang_ports[item["name"]] = (item["direction"], data and data["width"])
            native_ports = {name: ({"input": "In", "output": "Out", "inout": "InOut"}[p["direction"]],
                                   len(p["bits"])) for name, p in design["ports"].items()}
            same_definition = body.get("source_file") == origin[0] and (
                body.get("source_line"), body.get("source_column")) == origin[1]
            if source is None or not same_definition or slang_ports != native_ports:
                results[path] = {"status": "UNRESOLVED", "reason": "Instance definition/ports do not bind"}
            else:
                logical, file = source
                shape = {**node, "name": body["name"], "source_file": origin[0], "body": body}
                instance_context = fingerprint([path, module, design["ports"], sources.hashes[logical]])
                regions = extract_regions({"design": {"members": [shape]}}, origin[0], file.read_bytes(),
                                          target=logical, snapshot_sha256=snapshot_sha256, module=body["name"],
                                          context_sha256=instance_context, structural=True, declarations=declarations)
                results[path] = {"status": "EXACT", "module": body["name"], "elaborated_module": module,
                                 "file": logical, "sha256": sources.hashes[logical], "instance": list(path),
                                 "definition": list(origin[1]), "regions": regions}
        for name, cell in design["cells"].items():
            child = hierarchical.get(cell["type"])
            if child and not int(child["attributes"].get("blackbox", "0"), 2):
                descend(cell["type"], (*path, name))
    descend(top, (top,))
    return results


def cell_pin_bits(cell, direction):
    return [(pin, index, bit) for pin, bits in cell["connections"].items()
            if cell["port_directions"][pin] == direction for index, bit in enumerate(bits)]


def scope_cell(top, raw_name, scoped, hier):
    """Use emitted scope metadata and the exact hierarchical/flat export, never fuzzy names."""
    cell = scoped["cells"][raw_name]
    attrs = cell["attributes"]
    if "scopename" in attrs:
        local_path = tuple(attrs["scopename"].split())
        prefix = "$flatten" + "".join("\\" + name + "." for name in local_path)
        if not raw_name.startswith(prefix):
            raise ValueError("Private object hierarchy is independent of the emitted scopename")
        leaf = raw_name.removeprefix(prefix)
    elif "hdlname" in attrs:
        fields = attrs["hdlname"].split()
        local_path, leaf = tuple(fields[:-1]), fields[-1]
    else:
        local_path, leaf = (), raw_name
    module = top
    for count, name in enumerate(local_path, 1):
        child = hier[module]["cells"].get(name)
        ref = scoped["cells"].get(".".join(local_path[:count]))
        if not child or not ref or ref["type"] != "$scopeinfo" or ref["attributes"]["module"] != child["type"]:
            return None
        module = child["type"]
    candidate = hier[module]["cells"].get(leaf)
    if not candidate or candidate["type"] != cell["type"] or candidate["port_directions"] != cell["port_directions"]:
        return None
    if any(len(pins) != len(cell["connections"].get(pin, [])) for pin, pins in candidate["connections"].items()):
        return None
    return (top, *local_path), module, leaf


class ConeProvenance:
    """ABC cones link through validated module/technology FF boundary terminals."""

    def __init__(self, before, after, hierarchy):
        self.before = before
        self.after = after
        self.hierarchy = hierarchy
        self.pre_cut = self.cut_pins(before)
        self.post_cut = self.cut_pins(after)
        self.drivers = defaultdict(list)
        self.sinks = defaultdict(list)
        for name, c in before["cells"].items():
            if not self.boundary(c):
                for _, _, bit in cell_pin_bits(c, "output"):
                    if isinstance(bit, int):
                        self.drivers[bit].append(name)
        for name, c in after["cells"].items():
            if not self.boundary(c):
                for _, _, bit in cell_pin_bits(c, "input"):
                    if isinstance(bit, int):
                        self.sinks[bit].append(name)

    def boundary(self, cell):
        return cell["type"] in self.hierarchy or cell["type"].startswith(("DFF", "DLH", "DLL"))

    def cut_pins(self, module):
        by_dir = {"start": {}, "end": {}}
        for name, port in module["ports"].items():
            side = "start" if port["direction"] == "input" else "end"
            for index, bit in enumerate(port["bits"]):
                by_dir[side][("port", name, index)] = bit
        for name, cell in module["cells"].items():
            if self.boundary(cell):
                for direction, side in (("input", "end"), ("output", "start")):
                    for pin, index, bit in cell_pin_bits(cell, direction):
                        by_dir[side][(name, pin, index)] = bit
        return by_dir

    def origins(self, name, limit=220, terminal_limit=12):
        post = self.after["cells"][name]
        before = self.before["cells"].get(name)
        if before and before["type"] == post["type"] and self.boundary(post):
            return {"method": "retained_boundary_cell", "generic_cells": [(name, before["attributes"].get("src", ""))],
                    "boundary_terms": [], "truncated": False}
        by_bit = defaultdict(list)
        for terminal, bit in self.post_cut["end"].items():
            if isinstance(bit, int) and terminal in self.pre_cut["end"]:
                by_bit[bit].append(terminal)
        todo = deque(bit for _, _, bit in cell_pin_bits(post, "output"))
        seen, terminals = set(), set()
        while todo and len(seen) < limit and len(terminals) < terminal_limit:
            signal = todo.popleft()
            if signal in seen or not isinstance(signal, int):
                continue
            seen.add(signal)
            terminals.update(by_bit[signal])
            if by_bit[signal]:
                continue
            for successor in self.sinks[signal]:
                todo.extend(bit for _, _, bit in cell_pin_bits(self.after["cells"][successor], "output"))
        cut_inputs = set(self.pre_cut["start"].values())
        pending = [self.pre_cut["end"][terminal] for terminal in sorted(terminals)]
        used, seen_pre = set(), set()
        while pending and len(seen_pre) < limit:
            bit = pending.pop()
            if bit in seen_pre or bit in cut_inputs or not isinstance(bit, int):
                continue
            seen_pre.add(bit)
            for source in self.drivers[bit]:
                used.add(source)
                pending.extend(value for _, _, value in cell_pin_bits(self.before["cells"][source], "input"))
        return {"method": "abc_boundary_cone", "generic_cells": [
            (source, self.before["cells"][source]["attributes"].get("src", "")) for source in sorted(used)],
                "boundary_terms": [list(t) for t in sorted(terminals)], "truncated": bool(todo or pending)}


def join_spans(locations, catalog, sources):
    if catalog.get("status") != "EXACT":
        return []
    joined = {}
    for raw in sorted(set(locations)):
        for item in raw.split("|"):
            mark = native_location(item)
            if mark is None:
                continue
            file, start, end = mark
            logical = file.removeprefix(sources.prefix + "/")
            if logical != catalog["file"]:
                continue
            for region in catalog["regions"]:
                lo, hi = (tuple(region["source"][key]) for key in ("start", "end"))
                if lo <= start < hi and (end is None or end <= hi):
                    digest = sources.hashes[logical]
                    row = joined.setdefault(region["region_id"], {
                        "file": logical, "sha256": digest, "region_id": region["region_id"],
                        "expression": region["original"], "span": region["source"], "native_spans": []})
                    row["native_spans"].append(item)
                    row["identical_range"] = row.get("identical_range", False) or (start == lo and end == hi)
    return sorted(joined.values(), key=lambda row: (row["span"]["end_byte"] - row["span"]["start_byte"], row["region_id"]))


def connect_hierarchy(top, scoped, hierarchy):
    """Validate scope associations using the hierarchy's actual port-bit connectivity."""
    roots = {}
    visited = {}
    mapping = {}

    def key(path, bit):
        return (path, bit) if isinstance(bit, int) else bit

    def find(net):
        pivot = roots.setdefault(net, net)
        if pivot != net:
            roots[net] = find(pivot)
        return roots[net]

    def merge(a, b):
        a, b = find(a), find(b)
        if a == b:
            return
        if isinstance(a, str) and isinstance(b, str):
            raise ValueError("Conflicting constants through hierarchical port")
        if isinstance(b, str):
            a, b = b, a
        roots[b] = a

    def visit(module, path):
        if path in visited:
            raise ValueError("Duplicate hierarchical instance")
        design = hierarchy[module]
        visited[path] = design
        for cell_name, cell in design["cells"].items():
            child = hierarchy.get(cell["type"])
            if child is None or int(child["attributes"].get("blackbox", "0"), 2):
                continue
            child_path = (*path, cell_name)
            for pin, bits in child["ports"].items():
                other = cell["connections"].get(pin)
                if other is None and bits["direction"] == "output":
                    continue
                if other is None:
                    raise ValueError(f"Unconnected hierarchical input: {cell_name}.{pin}")
                if len(other) != len(bits["bits"]):
                    raise ValueError("Elaborated child port width changed")
                for inner, outer in zip(bits["bits"], other):
                    merge(key(child_path, inner), key(path, outer))
            visit(cell["type"], child_path)
    visit(top, (top,))
    wiring = {}

    def project(path, bit):
        canonical = find(key(path, bit))
        return wiring.setdefault(canonical, len(wiring) + 2) if isinstance(canonical, tuple) else canonical

    cells = {}
    for name, cell in scoped["cells"].items():
        if cell["type"] == "$scopeinfo":
            continue
        location = scope_cell(top, name, scoped, hierarchy)
        if location is None:
            raise ValueError(f"Unbound native scope cell {name}")
        path, _, leaf = location
        existing = visited[path]["cells"][leaf]
        cells[name] = {**existing, "connections": {pin: [project(path, bit) for bit in bits]
                                                    for pin, bits in existing["connections"].items()}}
        mapping[name] = location
    projected_ports = {
        port: {**info, "bits": [project((top,), bit) for bit in info["bits"]]}
        for port, info in hierarchy[top]["ports"].items()
    }
    selected = {key: value for key, value in scoped["cells"].items() if value["type"] != "$scopeinfo"}
    verify_terminal_graph({"ports": projected_ports, "cells": cells},
                          {**scoped, "cells": selected}, {name: name for name in selected})
    return mapping


def provenance_status(regions, method, generated=False):
    if generated:
        if regions:
            raise ValueError("Generated cells cannot claim an RTL region")
        return "GENERATED"
    if not regions:
        return "UNRESOLVED"
    if len(regions) > 1:
        return "MULTIPLE"
    return "EXACT" if method == "retained_boundary_cell" and regions[0]["identical_range"] else "INFERRED"

"""Plan edits against a closed elaborated hierarchy and specialize its native RTL."""
from collections import defaultdict
from copy import deepcopy
from pathlib import PurePosixPath

from .experiment_manager import fingerprint
from .hierarchy import build_hierarchy
from .source_provenance import native_location

SCHEMA = "rtl_instance_optimization_v1"
POLICIES = {"shared", "instance-specific", "hybrid"}


def inspect_instances(design, top, source_hashes, *, prefix="", parameters=None, cores=(), groups=None,
                      regions=None):
    hierarchy = build_hierarchy(design, top)
    modules = design["modules"]
    instances = {}
    incoming = {edge["child"]: edge for edge in hierarchy["edges"]}
    definitions = defaultdict(list)
    files = defaultdict(list)
    parameters, regions = parameters or {}, regions or {}
    for node in hierarchy["instances"]:
        path = node["instance_path"]
        module = modules[node["elaborated_module"]]
        origin = native_location(node["module_source"] or "")
        if origin is None:
            raise ValueError(f"Unknown module source: {path}")
        source = origin[0].removeprefix(prefix)
        if source not in source_hashes or ".." in PurePosixPath(source).parts:
            raise ValueError(f"Source outside closed manifest: {source}")
        name = module["attributes"].get("hdlname", node["elaborated_module"]).split("$", 1)[0]
        identifier = f"{source}:{origin[1][0]}.{origin[1][1]}:{name}"
        edge = incoming.get(path)
        cell = modules[instances[edge["parent"]]["elaborated_module"]]["cells"][edge["cell_name"]] if edge else {}
        config = deepcopy(parameters.get(path, node["parameters"]))
        instances[path] = {**node, "definition": identifier, "module": name, "file": source,
                           "sha256": source_hashes[source], "parent": edge and edge["parent"],
                           "cell": edge and edge["cell_name"], "connections": deepcopy(cell.get("connections", {})),
                           "parameters": config, "parameter_metadata_available": config is not None,
                           "regions": regions.get(path, []), "children": []}
        definitions[identifier].append(path)
        files[source].append(path)
        if edge:
            instances[edge["parent"]]["children"].append(path)
    if len(set(cores)) != len(cores) or any(core not in instances for core in cores):
        raise ValueError("Unknown or repeated core boundary")
    for node in instances.values():
        owners = [core for core in cores if within(node["instance_path"], core)]
        if len(owners) > 1:
            raise ValueError("Overlapping core boundaries")
        node["core"] = owners[0] if owners else None
    groups = groups or {}
    if any(not name or not members or len(set(members)) != len(members)
           or not all(member in instances for member in members) for name, members in groups.items()):
        raise ValueError("Unknown or repeated group member")
    dependencies = {file: list(files.get(file, [])) for file in source_hashes}
    return {"schema": SCHEMA, "top": top, "instances": instances, "definitions": dict(definitions),
            "sources": source_hashes, "file_definition_sites": dependencies, "core_boundaries": list(cores),
            "groups": groups, "design_sha256": fingerprint(design)}


def within(path, boundary):
    return path == boundary or path.startswith(boundary + "/")


def scope_paths(catalog, scope):
    if not isinstance(scope, dict) or set(scope) != {"kind", "id"}:
        raise ValueError("INVALID_INSTANCE_SCOPE")
    kind, key = scope["kind"], scope["id"]
    if not isinstance(key, str):
        raise ValueError("INVALID_INSTANCE_SCOPE")
    instances = catalog["instances"]
    if kind == "entire-design" and key == catalog["top"]:
        return set(instances)
    if kind == "module-definition" and key in catalog["definitions"]:
        return set(catalog["definitions"][key])
    if kind == "single-instance" and key in instances:
        return {key}
    if kind == "instance-group" and key in catalog["groups"]:
        return set(catalog["groups"][key])
    if kind == "selected-core" and key in catalog["core_boundaries"]:
        return {path for path in instances if within(path, key)}
    raise ValueError("UNKNOWN_INSTANCE_SCOPE")


def preview(catalog, operations, request):
    if not isinstance(request, dict) or set(request) != {"policy", "scope", "edits"}:
        raise ValueError("INVALID_INSTANCE_REQUEST")
    policy = request["policy"]
    edits = request["edits"]
    if (not isinstance(policy, str) or policy not in POLICIES or not isinstance(edits, list)
            or not edits or len(edits) > 32):
        raise ValueError("INVALID_INSTANCE_POLICY")
    selected = scope_paths(catalog, request["scope"])
    direct, context, modes, warnings = {}, set(), set(), []
    instances = catalog["instances"]
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"operation", "scope", "policy"}:
            raise ValueError("INVALID_INSTANCE_EDIT")
        operation, mode = edit["operation"], edit["policy"]
        if not isinstance(operation, str) or operation not in operations:
            raise ValueError("UNKNOWN_INSTANCE_OPERATION")
        if mode not in ("shared", "instance-specific") or policy not in ("hybrid", mode):
            raise ValueError("INSTANCE_POLICY_MISMATCH")
        modes.add(mode)
        prepared = operations[operation]
        sites = set(catalog["definitions"][prepared["definition"]])
        target = sites & scope_paths(catalog, edit["scope"])
        if not target or not target <= selected or (mode == "shared" and target != sites):
            raise ValueError("INSTANCE_IMPACT_OUTSIDE_SCOPE")
        if any(path in direct for path in target):
            raise ValueError("OVERLAPPING_INSTANCE_EDITS")
        for path in sorted(target):
            row = instances[path]
            if row["sha256"] != prepared["base_sha256"]:
                raise ValueError("STALE_INSTANCE_SOURCE")
            if row["parameters"] is None or fingerprint(row["parameters"]) not in prepared["parameter_sha256"]:
                raise ValueError("INCOMPATIBLE_INSTANCE_PARAMETERS")
            direct[path] = operation
            parent = row["parent"]
            while parent is not None:
                context.add(parent)
                parent = instances[parent]["parent"]
    if policy == "hybrid" and modes != {"shared", "instance-specific"}:
        raise ValueError("HYBRID_REQUIRES_BOTH_POLICIES")
    context -= direct.keys()
    if context:
        warnings.append("Ancestor connections must be verified after specializing the hierarchy.")
    for path in direct:
        if any(other != path and within(other, path) for other in direct):
            raise ValueError("NESTED_INSTANCE_EDIT_CONFLICT")
    return {"schema": SCHEMA, "status": "PASS", "policy": policy, "scope": request["scope"],
            "design_sha256": catalog["design_sha256"], "operations_sha256": fingerprint(operations),
            "direct": direct, "indirect": sorted(context),
            "protected": sorted(set(instances) - context - direct.keys()), "warnings": warnings}


def specialize(reference, catalog, operations, variants, request):
    """Change only selected native module bodies and their ancestor instance types."""
    if fingerprint(reference) != catalog["design_sha256"]:
        raise ValueError("STALE_ELABORATED_DESIGN")
    plan = preview(catalog, operations, request)
    instances = catalog["instances"]
    mods = reference["modules"]
    generated, hashes = {}, {}

    def materialize(path):
        node = instances[path]
        name = node["elaborated_module"]
        base = mods[name]
        body = deepcopy(base)
        selection = plan["direct"].get(path)
        if selection:
            replacement = variants[selection][path]
            other = replacement["body"]
            if (replacement["definition"] != node["definition"]
                    or replacement["parameters"] != node["parameters"]
                    or replacement["source_sha256"] != operations[selection]["candidate_sha256"]):
                raise ValueError("INVALID_VARIANT_BINDING")
            if base["ports"].keys() != other["ports"].keys() or any(
                {k: v for k, v in item.items() if k != "bits"} !=
                {k: v for k, v in other["ports"][key].items() if k != "bits"} or
                len(item["bits"]) != len(other["ports"][key]["bits"]) for key, item in base["ports"].items()
            ):
                raise ValueError("VARIANT_INTERFACE_MISMATCH")
            body = deepcopy(other)
        for child_path in node["children"]:
            child = instances[child_path]
            cell = child["cell"]
            if cell not in body["cells"] or any(
                body["cells"][cell][key] != base["cells"][cell][key]
                for key in ("type", "parameters", "port_directions")
            ):
                raise ValueError("VARIANT_CHILD_INTERFACE_MISMATCH")
            body["cells"][cell]["type"] = materialize(child_path)
        if body == base or path == catalog["top"]:
            final_name = name
        else:
            token = fingerprint([name, body])[:24]
            final_name = f"rtl_specialized_{token}"
            if final_name in mods or (final_name in generated and generated[final_name] != body):
                raise ValueError("SPECIALIZATION_NAME_COLLISION")
        generated[final_name] = body
        hashes[path] = {"module": final_name, "body_sha256": fingerprint(body)}
        return final_name

    materialize(catalog["top"])
    for path in plan["protected"]:
        if hashes[path]["module"] != instances[path]["elaborated_module"]:
            raise ValueError("PROTECTED_INSTANCE_CHANGED")
    for path in plan["direct"]:
        if hashes[path]["body_sha256"] == fingerprint(mods[instances[path]["elaborated_module"]]):
            raise ValueError("INSTANCE_EDIT_HAS_NO_EFFECT")
    return {**reference, "modules": generated}, {**plan, "materialized": hashes}

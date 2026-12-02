"""Instance graph from elaborated Yosys JSON, before flattening or optimization."""


def build_hierarchy(design, top, *, top_parameters=None):
    modules = design["modules"]
    if top not in modules:
        raise ValueError(f"Top module not present in elaborated hierarchy: {top}")
    nodes, edges = [], []

    def visit(module_name, instance_path, depth, ancestry, parameters=None, source=None):
        if module_name in ancestry:
            raise ValueError("Recursive module hierarchy is unsupported")
        if depth > 256 or len(nodes) >= 10000:
            raise ValueError("Hierarchy exceeds analysis depth/instance limit")
        module = modules[module_name]
        attributes = module.get("attributes", {})
        if any(str(attributes.get(key, "0")).strip("0") for key in ("blackbox", "whitebox")):
            raise ValueError(f"Unresolved/blackbox module in hierarchy: {module_name}")
        parameter_values = parameters or module.get("parameter_default_values")
        if depth == 0 and top_parameters:
            parameter_values = top_parameters
        nodes.append({"instance_path": instance_path, "elaborated_module": module_name, "depth": depth,
                      "parameters": parameter_values, "parameter_metadata_available": parameter_values is not None,
                      "ports": {name: {"direction": p["direction"], "width": len(p["bits"])}
                                for name, p in module.get("ports", {}).items()},
                      "module_source": attributes.get("src"),
                      "source": source or attributes.get("src"), "is_top": depth == 0})
        for cell_name, cell in sorted(module.get("cells", {}).items()):
            if cell["type"] not in modules:
                continue
            child = instance_path + "/" + cell_name
            edges.append({"parent": instance_path, "child": child, "cell_name": cell_name})
            visit(cell["type"], child, depth + 1, ancestry | {module_name}, cell.get("parameters"),
                  cell.get("attributes", {}).get("src"))

    visit(top, top, 0, set())
    definitions = {n["elaborated_module"] for n in nodes}
    return {"top": top, "configured_top_parameters": top_parameters or {},
            "instance_count": len(nodes) - 1, "module_definition_count": len(definitions),
            "max_instance_depth": max(n["depth"] for n in nodes), "instances": nodes, "edges": edges,
            "modules": [{"elaborated_name": name, "source": modules[name].get("attributes", {}).get("src"),
                         "ports": sorted(modules[name].get("ports", {})),
                         "cell_count": len(modules[name].get("cells", {}))} for name in sorted(definitions)]}


def map_source_changes(hierarchy, changed_files):
    """Definition sites only: headers/packages and transitive functional impact are not inferred."""
    definitions, unresolved = {}, []
    for path in changed_files:
        instances = [node["instance_path"] for node in hierarchy["instances"]
                     if any(location.startswith(path + ":") or ("/" + path + ":") in location
                            for location in (node.get("module_source") or "").split("|"))]
        if instances:
            definitions[path] = sorted(instances)
        else:
            unresolved.append(path)
    return {"definition_instances": definitions, "unresolved_files": sorted(unresolved),
            "scope": "file definition sites; not a transitive impact analysis"}

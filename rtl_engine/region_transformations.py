"""Source-level structure and bounded combinational rewrite offers."""
import re

UNIQUE_REGIONS = "region_unique_v1"
GUIDED_REGIONS = "region_guided_v1"
TYPED_REGIONS = "region_operation_v1"
DETERMINISTIC_REGIONS = "region_deterministic_v1"
STRUCTURED_REGION_FORMATS = (UNIQUE_REGIONS, GUIDED_REGIONS, TYPED_REGIONS)
DIVERSITY_FORMATS = (*STRUCTURED_REGION_FORMATS, DETERMINISTIC_REGIONS)
FAMILY_GUIDANCE = {
    "comparison_reduction": "Use a reduction operator for a comparison with an explicitly sized all-zero or all-one constant. Preserve the predicate on every binary input.",
    "boolean_factoring": "Factor the repeated 1-bit operand out of the two AND terms. Keep the original bitwise operators.",
    "mux_polarity_swap": "Negate the one-bit selector and swap the two arms while preserving arm widths.",
    "one_bit_half_adder": "Expand two explicitly zero-extended one-bit inputs into a carry and sum using AND and XOR.",
    "zero_extended_add_commutation": "Swap the two equally sized unsigned zero-extended addends. Preserve the addition width.",
}


def _conditions(node):
    entries = node.get("conditions", [])
    if len(entries) == 1 and set(entries[0]) == {"expr"}:
        return entries[0]["expr"]
    return None


def expression_shape(node, type_of):
    """Project supported elaborated AST nodes without evaluating or reordering them."""
    kind = node.get("kind")
    value_type = type_of(node.get("type", {}))
    if not value_type or value_type["signed"] is None:
        return None
    attributes = []
    children = []
    if kind == "NamedValue":
        name = node.get("symbol", "").partition(" ")[2]
        if not name:
            return None
        attributes = [name]
    elif kind in {"IntegerLiteral", "UnbasedUnsizedIntegerLiteral"}:
        value = node.get("value", node.get("constant"))
        if not isinstance(value, str):
            return None
        attributes = [value]
    elif kind in {"UnaryOp", "BinaryOp"}:
        if not isinstance(node.get("op"), str):
            return None
        attributes = [node["op"]]
        children = [node["operand"]] if kind == "UnaryOp" else [node["left"], node["right"]]
    elif kind == "Conversion":
        children = [node["operand"]]
    elif kind == "ElementSelect":
        children = [node["value"], node["selector"]]
    elif kind == "RangeSelect":
        attributes = [node.get("selectionKind")]
        children = [node["value"], node["left"], node["right"]]
    elif kind == "Concatenation":
        children = node["operands"]
    elif kind == "Replication":
        children = [node["count"], node["concat"]]
    elif kind == "ConditionalOp" and _conditions(node) is not None:
        children = [_conditions(node), node["left"], node["right"]]
    else:
        return None
    child_shapes = [expression_shape(child, type_of) for child in children]
    if any(shape is None for shape in child_shapes):
        return None
    return [kind, value_type, attributes, child_shapes]


def _sized_extreme(text, width):
    match = re.fullmatch(r"([1-9][0-9]*)'([bBdDhHoO])([0-9a-fA-F_]+)", (text or "").strip())
    if not match or int(match[1]) != width:
        return None
    radix = {"b": 2, "d": 10, "h": 16, "o": 8}[match[2].lower()]
    try:
        value = int(match[3].replace("_", ""), radix)
    except ValueError:
        return None
    return value if value in {0, (1 << width) - 1} else None


def _zero_extended_value(node, text_of):
    operands = node.get("operands", [])
    if node["kind"] == "Concatenation" and len(operands) == 2 and _sized_extreme(text_of(operands[0]), 1) == 0:
        return operands[1]
    return None


def transformation_offer(node, text_of, type_of):
    def unsigned(node, width=None):
        value_type = type_of(node.get("type", {}))
        return (value_type and value_type["signed"] is False
                and (width is None or value_type["width"] == width))

    if expression_shape(node, type_of) is None:
        return None
    if node["kind"] == "BinaryOp" and node.get("op") in {"Equality", "Inequality"}:
        left, right = node["left"], node["right"]
        for signal, literal in ((left, right), (right, left)):
            if signal["kind"] not in {"NamedValue", "ElementSelect", "RangeSelect"} or not unsigned(signal):
                continue
            width = type_of(signal["type"])["width"]
            if not 1 <= width <= 64 or not unsigned(literal, width) or not text_of(signal):
                continue
            extreme = _sized_extreme(text_of(literal), width)
            if extreme is not None:
                reduction = ("~|" if extreme == 0 else "&") if node["op"] == "Equality" else (
                    "|" if extreme == 0 else "~&")
                return {"family": "comparison_reduction", "replacement": f"{reduction}({text_of(signal)})"}
    if node["kind"] == "BinaryOp" and node.get("op") == "BinaryOr" and unsigned(node, 1):
        left, right = node["left"], node["right"]
        if all(child["kind"] == "BinaryOp" and child.get("op") == "BinaryAnd" and unsigned(child, 1)
               for child in (left, right)):
            common, b, c = left["left"], left["right"], right["right"]
            if (all(unsigned(child, 1) and text_of(child) for child in (common, b, c))
                    and expression_shape(common, type_of) == expression_shape(right["left"], type_of)):
                return {"family": "boolean_factoring",
                        "replacement": f"({text_of(common)}) & (({text_of(b)}) | ({text_of(c)}))"}
    if node["kind"] == "ConditionalOp" and unsigned(node):
        select = _conditions(node)
        left, right = node["left"], node["right"]
        width = type_of(node["type"])["width"]
        if select and unsigned(select, 1) and unsigned(left, width) and unsigned(right, width):
            if all(text_of(child) for child in (select, left, right)):
                return {"family": "mux_polarity_swap",
                        "replacement": f"!({text_of(select)}) ? ({text_of(right)}) : ({text_of(left)})"}
    if node["kind"] == "BinaryOp" and node.get("op") == "Add" and unsigned(node):
        left, right = node["left"], node["right"]
        width = type_of(node["type"])["width"]
        if not 2 <= width <= 64 or not all(unsigned(operand, width) for operand in (left, right)):
            return None
        a, b = (_zero_extended_value(operand, text_of) for operand in (left, right))
        if not (a and b and unsigned(a, width - 1) and unsigned(b, width - 1)):
            return None
        a_text, b_text = text_of(a), text_of(b)
        if a_text and b_text and a_text != b_text:
            if width == 2:
                return {"family": "one_bit_half_adder",
                        "replacement": f"{{({a_text}) & ({b_text}), ({a_text}) ^ ({b_text})}}"}
            left_text, right_text = text_of(left), text_of(right)
            if left_text and right_text:
                return {"family": "zero_extended_add_commutation", "replacement": f"({right_text}) + ({left_text})"}
    return None


def common_offer(region):
    """One rewrite can edit a shared source span only if all elaborated sites agree."""
    offers = region.get("transformation_sites", [])
    return offers[0] if offers and offers[0] and all(offer == offers[0] for offer in offers) else None

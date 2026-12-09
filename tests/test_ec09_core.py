import pytest

from scripts.audit_ec09_core_technology import bit_of_net, crosses_decoder_boundary, normalized_sta_program
from scripts.run_ec09_context import reachable, without_source_locations
from scripts.run_ec09_core_technology import clock_topology


def test_native_context_ignores_only_src_attributes():
    data = {"cells": {"src": {"connections": {"I": [1]}, "attributes": {"src": "source.sv", "init": "0"}}}}
    expected = {"cells": {"src": {"connections": {"I": [1]}, "attributes": {"init": "0"}}}}
    assert without_source_locations(data) == expected


def test_decoder_timing_boundary_resolves_aliased_mapped_bits():
    nets = {"core_i.if_stage_i.compressed_decoder_i.instr_o": {"bits": list(range(32))},
            "core_i.if_stage_i.compressed_decoder_i.illegal_instr_o": {"bits": [34]},
            "core_i.if_stage_i.compressed_decoder_i.is_compressed_o": {"bits": [35]},
            "aliased": {"bits": [40, 1], "offset": 1, "upto": 1}, "outside": {"bits": [40]}}
    assert bit_of_net("aliased[1]", nets) == [1]
    assert crosses_decoder_boundary({"source_path": [{"net": "aliased[1]"}]}, nets)["crosses_decoder_output"]
    assert not crosses_decoder_boundary({"source_path": [{"net": "outside"}]}, nets)["crosses_decoder_output"]
    assert crosses_decoder_boundary({"source_path": [{"net": "missing"}]}, nets)["status"] == "UNKNOWN"


def test_clock_topology_requires_real_root_and_scan_connection():
    design = {"modules": {"cv32e40p_top": {
        "ports": {"clk_i": {"bits": [1]}, "rst_ni": {"bits": [2]}, "scan_cg_en_i": {"bits": [3]}},
        "cells": {"gate": {"type": "CLKGATETST_X1", "connections": {"CK": [1], "SE": [3], "GCK": [4]}},
                  "capture": {"type": "DFFR_X1", "connections": {"CK": [4], "RN": [2]}},
                  "ungated": {"type": "DFF_X1", "connections": {"CK": [1]}},
                  "other": {"type": "DFF_X1", "connections": {"CK": [5]}}},
        "netnames": {},
    }}}
    result = clock_topology(design)
    assert result["ff_groups"] == {"root_clk": ["ungated"], "core_clk": ["capture"]}
    assert result["ff_other_clocks"] == ["other"]
    assert result["ff_async_pin_counts"] == {"direct": 1, "other": 0, "none": 2}
    design["modules"]["cv32e40p_top"]["cells"]["gate"]["connections"]["SE"] = [5]
    with pytest.raises(ValueError, match="expected single root/scan"):
        clock_topology(design)


def test_closed_feedback_traversal_retains_cycles_and_leaves():
    graph = {"a": {"a", "b"}, "b": {"c"}, "c": {"a", "sink"}, "sink": set(), "unrelated": set()}
    assert reachable(graph, "a") == {"a", "b", "c", "sink"}
    assert reachable(graph, "sink") == {"sink"}


def test_sta_normalization_checks_pin_lists_and_leaves_sta_commands_intact():
    first = normalized_sta_program("set pins {a/CK}\ncheck_setup -verbose", {"root_clk": ["a"]})
    second = normalized_sta_program("set pins {b/CK}\ncheck_setup -verbose", {"root_clk": ["b"]})
    assert first == second == "set pins {<root_clk count=1>}\ncheck_setup -verbose"
    with pytest.raises(ValueError, match="differs from mapped topology"):
        normalized_sta_program("set pins {c/CK}\ncheck_setup -verbose", {"root_clk": ["b"]})

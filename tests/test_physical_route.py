from types import SimpleNamespace

import pytest

from rtl_engine.execution import sha256
from rtl_engine.physical_route import (
    SCHEMA, assess_timing, check_annotation, route_commands, validate_physical_report, verify_seal,
)


@pytest.fixture
def spef(tmp_path):
    path = tmp_path / "routed.spef"
    path.write_text('''*SPEF "IEEE 1481-1998"
*DESIGN "chip"
*T_UNIT 1 NS
*C_UNIT 1 PF
*R_UNIT 1 OHM
*NAME_MAP
*1 core/data
*2 port\\[1\\]
*D_NET *1 0.1
*END
*D_NET *2 0.2
*END
''')
    return path


def test_extracted_inventory_matches_escaped_net_names(spef):
    outcome = check_annotation(spef, {"core/data", "port[1]"}, "chip")
    assert outcome["status"] == "PASS" and outcome["annotated_routed_nets"] == 2


def test_wrong_design_spef_is_rejected(spef):
    with pytest.raises(ValueError, match="SPEF design"):
        check_annotation(spef, {"core/data"}, "other_chip")


def test_missing_annotation_has_its_own_result(spef):
    outcome = check_annotation(spef, {"core/data", "port[1]", "clk"}, "chip")
    assert outcome["status"] == "FAIL" and outcome["missing"] == ["clk"]


def test_replaced_spef_rejected_even_if_top_and_pins_match(spef):
    expected = {spef.name: sha256(spef)}
    verify_seal(spef.parent, expected, (spef.name,))
    spef.write_text(spef.read_text().replace("0.1", "0.9"))
    with pytest.raises(ValueError, match="artifact SHA mismatch"):
        verify_seal(spef.parent, expected, (spef.name,))


@pytest.mark.parametrize("fault,status", [
    ("none", "PASS"), ("coverage", "PARTIAL"), ("hold", "FAIL"), ("recovery", "FAIL"), ("truncated", "ERROR"),
])
def test_native_timing_acceptance_does_not_hide_violations(fault, status):
    log = ("Found 0 unannotated drivers.\nFound 0 partially unannotated drivers.\n"
           "EC12_SETUP_COVERAGE 1\nworst slack max 0.391\nworst slack min 0.018\n"
           "wns max 0.000\nwns min 0.000\ntns max 0.000\ntns min 0.000\nEC12_STA_COMPLETE\n")
    if fault == "hold":
        log = log.replace("0.018", "-0.018")
    if fault == "truncated":
        log = log.removesuffix("EC12_STA_COMPLETE\n")
    violations = "reset_pin -0.1 (VIOLATED)" if fault == "recovery" else ""
    annotation = {"status": "FAIL" if fault == "coverage" else "PASS"}
    assert assess_timing(log, violations, annotation)["status"] == status


def test_routing_limits_and_empty_alias_guard():
    tcl = route_commands("metal2-metal10", "metal4-metal10", 16, 42)
    assert "getITerms" in tcl and "getSWires" in tcl
    assert "Connected nonspecial supply net" in tcl
    with pytest.raises(ValueError):
        route_commands("metal2;exit-metal10", "metal4-metal10", 16, 42)


def test_api_separates_measurement_stages():
    from test_job_api import TOKEN, http

    stages = {"mapped": {}, "placement_cts": {}, "post_route": {}}
    report = {"schema": SCHEMA, "schema_version": 1, "designs": {"good": stages}, "comparisons": {}}
    assert validate_physical_report(report) == report
    import json
    body = json.dumps(report).encode()
    service = SimpleNamespace(server_port=8765, token=TOKEN, queue=None, physical_report=body)
    assert http(service, "GET", "/v1/physical-evaluation", token=None)[0] == 401
    assert http(service, "GET", "/v1/physical-evaluation") == (200, report)
    del stages["post_route"]
    with pytest.raises(ValueError, match="separate measurement stages"):
        validate_physical_report(report)

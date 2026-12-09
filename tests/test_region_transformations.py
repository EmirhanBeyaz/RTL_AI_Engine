"""Contracts and real EDA controls for structured EC-05 transformations."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from threading import Event
from time import monotonic

import pytest

from rtl_engine.candidate_providers import (Abstention, CandidateRequest, CandidateSeed, ChatProvider,
                                           DeterministicRegionProvider, Location, ProviderError, _completion,
                                           _decision_proposal, _decision_schema, _region_prompt)
from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT, tool_environment
from rtl_engine.execution import ExecutionBudget
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.model_routes import ModelRoutes, describe_provider, load_model_routes
from rtl_engine.optimization import ConstrainedMinimum, Limits, optimize
from rtl_engine.region_transformations import GUIDED_REGIONS, TYPED_REGIONS, UNIQUE_REGIONS, common_offer
from rtl_engine.rtl_regions import RegionSchedule, extract_regions, surface_kind


@pytest.mark.parametrize("replacement,expected", [
    ("x | y", "REFERENCE_REPEAT"), ("x| y", "TRIVIA_ONLY"),
    ("x /* keep */ | y", "TRIVIA_ONLY"), ("y | x", "TEXT_CHANGED"),
    ("x || y", "TEXT_CHANGED"),
])
def test_trivia_is_separate_from_structure(replacement, expected):
    assert surface_kind("x | y", replacement) == expected


@pytest.mark.parametrize("response", [
    {"decision": "ABSTAIN", "reason": "CUSTOM"},
    {"decision": "ABSTAIN", "reason": "UNSURE_SEMANTICS", "replacement": "a"},
    {"decision": "PROPOSE", "region_id": "r_only", "replacement": 12},
    {"decision": "PROPOSE", "region_id": "r_only"},
])
def test_strict_decision_envelope(response):
    with pytest.raises(ValueError, match="Invalid region decision"):
        _completion(response, (None, None), False, decision=True)


def _ast(tmp_path, rtl):
    source = tmp_path / "test.sv"
    result = tmp_path / "ast.json"
    source.write_text(rtl)
    subprocess.run(["slang", "--top", "dut", "--ast-json", "ast.json", "--ast-json-source-info",
                    "--ast-json-detailed-types", "test.sv"], cwd=tmp_path,
                   env=tool_environment(), check=True, capture_output=True)
    return extract_regions(json.loads(result.read_text()), "test.sv", source.read_bytes(), target="test.sv",
                           snapshot_sha256="ref", context_sha256="scope", module="dut", structural=True)


def test_elaborated_shape_ignores_grouping_and_keeps_operand_order(tmp_path):
    regions = _ast(tmp_path, "module dut(input logic a,b, output logic x,y,z); "
                   "assign x = a | b; assign y = (a | b); assign z = b | a; endmodule\n")
    assert len(regions) == 3
    assert regions[0]["structural_sites"] == regions[1]["structural_sites"]
    assert regions[0]["structural_sites"] != regions[2]["structural_sites"]


def test_guided_prompt_has_a_family_without_deterministic_replacement(tmp_path):
    rtl = "module dut(input logic [2:0] a, output logic y); assign y = a == 3'b0; endmodule\n"
    regions = _ast(tmp_path, rtl)
    catalog = {"snapshot_sha256": "ref", "regions": regions}
    offer = common_offer(regions[0])
    assert offer == {"family": "comparison_reduction", "replacement": "~|(a)"}
    request = CandidateRequest("dut", "test.sv", rtl, "ref", "area", 1, (), region_catalog=catalog)
    body, offered = _region_prompt(request, GUIDED_REGIONS)
    assert json.loads(body)["regions"][0]["guidance"]["family"] == offer["family"]
    assert offer["replacement"] not in body
    abstain, inputs, outputs = _completion({"decision": "ABSTAIN", "reason": "UNSURE_SEMANTICS"},
                                          (25, 10), False, decision=True)
    assert _decision_proposal(request, offered, abstain, inputs, outputs, UNIQUE_REGIONS) == Abstention("UNSURE_SEMANTICS", 25, 10)
    with pytest.raises(ProviderError, match="TRIVIA_ONLY"):
        _decision_proposal(request, offered, {"decision": "PROPOSE", "region_id": regions[0]["region_id"],
                                              "replacement": "a/* note */ == 3'b0"}, 25, 10, UNIQUE_REGIONS)


@pytest.mark.parametrize("fields", [
    {"replacement": "a == 3'b1"},
    {"operation": "comparison_reduction", "replacement": "a == 3'b1"},
    {"operation": {"family": "comparison_reduction"}},
])
def test_typed_completion_rejects_rtl_and_nonstring_operations(fields):
    with pytest.raises(ValueError, match="Invalid region decision"):
        _completion({"decision": "PROPOSE", "region_id": "r_only", **fields},
                    (None, None), False, decision=True, operation=True)


def test_typed_selection_materializes_only_the_eligible_snapshot_edit(tmp_path):
    rtl = "module dut(input logic [2:0] a, output logic y); assign y = a == 3'b0; endmodule\n"
    regions = _ast(tmp_path, rtl)
    region_id = regions[0]["region_id"]
    schedule = RegionSchedule("ref", (region_id,))
    catalog = {"snapshot_sha256": "ref", "target_sha256": sha256(rtl.encode()).hexdigest(), "regions": regions}
    request = CandidateRequest("dut", "test.sv", rtl, "ref", "area", 1, (), region_catalog=catalog)
    body, offered = _region_prompt(request, TYPED_REGIONS, schedule)
    assert body == _region_prompt(request, GUIDED_REGIONS, schedule)[0]
    assert "~|(a)" not in body
    proposal, _ = _decision_schema(offered, operation=True)["anyOf"]
    assert proposal["properties"]["operation"]["enum"] == ["comparison_reduction"]
    answer = {"decision": "PROPOSE", "region_id": region_id, "operation": "comparison_reduction"}
    selected = _decision_proposal(request, offered, answer, 30, 12, TYPED_REGIONS)
    control = DeterministicRegionProvider(region_schedule=schedule).propose(request, ExecutionBudget(monotonic() + 5, Event()))
    assert selected.rtl == control.rtl and selected.region_edit == control.region_edit
    with pytest.raises(ProviderError, match="UNSUPPORTED_TRANSFORMATION"):
        _decision_proposal(request, offered, {**answer, "operation": "mux_polarity_swap"}, 30, 12, TYPED_REGIONS)
    with pytest.raises(ProviderError, match="REGION_NOT_OFFERED"):
        _decision_proposal(request, offered, {**answer, "region_id": "unoffered"}, 30, 12, TYPED_REGIONS)
    abstain, *usage = _completion({"decision": "ABSTAIN", "reason": "UNSURE_SEMANTICS"},
                                   (24, 9), False, decision=True, operation=True)
    assert _decision_proposal(request, offered, abstain, *usage, TYPED_REGIONS) == Abstention("UNSURE_SEMANTICS", 24, 9)


@pytest.mark.parametrize("mismatch,status", [
    ("snapshot", "REGION_SNAPSHOT_MISMATCH"),
    ("ineligible", "REGION_SCHEDULE_INELIGIBLE"),
    ("unknown", "REGION_SCHEDULE_INELIGIBLE"),
    ("attempt", "REGION_SCHEDULE_EXHAUSTED"),
    ("seed", "REGION_SCHEDULE_REQUIRES_INDEPENDENT_ATTEMPT"),
])
def test_locked_region_schedule_has_no_fallback(tmp_path, mismatch, status):
    rtl = "module dut(input logic [2:0] a, output logic x,y); assign x=a==3'b0; assign y=a==3'b1; endmodule\n"
    eligible, unsupported = _ast(tmp_path, rtl)
    catalog = {"snapshot_sha256": "ref", "regions": [eligible, unsupported]}
    selected = unsupported["region_id"] if mismatch == "ineligible" else eligible["region_id"]
    if mismatch == "unknown":
        selected = "r_" + "a" * 24
    schedule = RegionSchedule("other" if mismatch == "snapshot" else "ref", (selected,))
    request = CandidateRequest("dut", "test.sv", rtl, "ref", "area", 2 if mismatch == "attempt" else 1, (),
                               seed=CandidateSeed("candidate_0001", "ref", rtl, "refine") if mismatch == "seed" else None,
                               region_catalog=catalog)
    with pytest.raises(ProviderError, match=status):
        _region_prompt(request, GUIDED_REGIONS, schedule)


def test_all_ec06_profiles_share_the_locked_schedule(tmp_path):
    from scripts.run_workbench_models import write_profiles

    model = ChatProvider("local", Location.LOCAL)
    profiles_path = write_profiles(tmp_path, model, model, ec05=True, ec06=True, ec07=True)
    profiles = json.loads(profiles_path.read_text())["profiles"]
    lock = PROJECT / "configs/cv32e40p_ec06_region_schedule.json"
    assert (tmp_path / "ec06-region-schedule.json").read_bytes() == lock.read_bytes()
    assert (tmp_path / "ec07-region-schedule.json").read_bytes() == lock.read_bytes()
    digests = set()
    for arm in ("free", "unique", "guided", "deterministic"):
        profile = profiles[f"cv32e40p_ec06_{arm}"]
        generator, _ = load_model_routes(tmp_path / profile["model_routes"])
        digests.add(describe_provider(generator)["region_schedule_sha256"])
        assert len(generator.region_schedule.region_ids) == profile["max_candidates"] == 6
        original, _ = load_model_routes(tmp_path / profiles[f"cv32e40p_ec05_{arm}"]["model_routes"])
        assert original.region_schedule is None
    assert len(digests) == 1
    typed, _ = load_model_routes(tmp_path / profiles["cv32e40p_ec07_typed"]["model_routes"])
    assert typed.proposal_format == TYPED_REGIONS
    assert describe_provider(typed)["region_schedule_sha256"] in digests


@pytest.mark.parametrize("family", [
    "mux_polarity_swap", "boolean_factoring", "comparison_reduction",
    "one_bit_half_adder", "zero_extended_add_commutation",
])
def test_deterministic_rewrites_are_real_eqy_and_mapped_candidates(tmp_path, family):
    config = load_config(PROJECT / "configs/mux8_ppa_validation.json")
    if family != "mux_polarity_swap":
        top = "dut"
        stub = tmp_path / "reference.sv"
        inputs, output, expression = {
            "boolean_factoring": ("a,b,c", "y", "(a & b) | (a & c)"),
            "comparison_reduction": ("[2:0] a", "y", "a == 3'b0"),
            "one_bit_half_adder": ("a,b", "[1:0] y", "{1'b0,a} + {1'b0,b}"),
            "zero_extended_add_commutation": ("[2:0] a,b", "[3:0] y", "{1'b0,a} + {1'b0,b}"),
        }[family]
        stub.write_text(f"module dut(input logic {inputs}, output logic {output}); assign y = {expression}; endmodule\n")
        sources = replace(config.reference, members=tuple(replace(member, path=stub) for member in config.reference.members))
        config = replace(config, top=top, parameters={}, reference=sources)
    result = optimize(config, "reference.sv", DeterministicRegionProvider(), ConstrainedMinimum(), Limits(1, 90, 45),
                      ExperimentStore(tmp_path / "db.sqlite"), tmp_path / "runs", model_routes=ModelRoutes())
    attempt, = result["attempts"]
    assert attempt["transformation_family"] == family and attempt["candidate_origin"] == "deterministic"
    assert attempt["structural_kind"] == "STRUCTURALLY_DIFFERENT"
    assert attempt["model_call"]["provider"]["model"] is None
    trial = result["trials"][1]
    assert trial["equivalence"]["status"] == "PASS"
    assert trial["technology_measurement"]["postmap_verification"]["status"] == "PASS"
    assert trial["technology_measurement"]["artifact_binding"]["status"] == "PASS"


def test_engine_accounts_for_abstention_without_creating_a_trial(tmp_path):
    class Decline(ChatProvider):
        def propose(self, request, budget):
            return Abstention("NO_MEANINGFUL_CHANGE", 42, 10)

    config = load_config(PROJECT / "configs/alu4_ppa_validation.json")
    provider = Decline("test-decision", Location.LOCAL, proposal_format=UNIQUE_REGIONS)
    result = optimize(config, "reference.sv", provider, ConstrainedMinimum(), Limits(2, 90, 45),
                      ExperimentStore(tmp_path / "db.sqlite"), tmp_path / "runs", model_routes=ModelRoutes())
    assert result["status"] == "NO_IMPROVEMENT" and result["best"]["name"] == "reference"
    assert len(result["attempts"]) == 2 and len(result["trials"]) == 1
    for attempt in result["attempts"]:
        assert attempt["status"] == attempt["model_call"]["decision"] == "ABSTAIN"
        assert attempt["model_call"]["token_usage"] == {"input": 42, "output": 10}
        assert "scope_validation" not in attempt and "eda_seconds" not in attempt


def test_grouping_only_does_not_reach_eqy_in_unique_mode(tmp_path):
    class Grouping(ChatProvider):
        def propose(self, request, budget):
            _, offered = _region_prompt(request, self.proposal_format)
            region = next(item for item in offered if item["original"] == "a + b")
            reply = {"decision": "PROPOSE", "region_id": region["region_id"], "replacement": "((a + b))"}
            return _decision_proposal(request, offered, reply, 30, 10, self.proposal_format)

    config = load_config(PROJECT / "configs/alu4_ppa_validation.json")
    result = optimize(config, "reference.sv", Grouping("test-decision", Location.LOCAL, proposal_format=UNIQUE_REGIONS),
                      ConstrainedMinimum(), Limits(1, 90, 45), ExperimentStore(tmp_path / "db.sqlite"),
                      tmp_path / "runs", model_routes=ModelRoutes())
    attempt, = result["attempts"]
    assert attempt["status"] == attempt["structural_kind"] == "STRUCTURALLY_SAME"
    assert attempt["surface_kind"] == "TEXT_CHANGED" and attempt["scope_validation"] == "PASS"
    assert "equivalence" not in result["trials"][1]

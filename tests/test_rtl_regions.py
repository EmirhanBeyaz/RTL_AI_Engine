"""Native controls for snapshot-bound region extraction, application and proof."""
from pathlib import Path

import pytest

from rtl_engine.candidate_providers import CandidateRequest, ChatProvider, Location, Proposal, _region_prompt
from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.model_routes import ModelRoutes
from rtl_engine.optimization import ConstrainedMinimum, Limits, optimize
from rtl_engine.rtl_regions import REGION_EDITS, RegionEditError, apply_region_edit, prompt_regions, verify_region_type

CONTROLS = [
    ("alu4_ppa_validation", "reference.sv", "a + b", "b + a", "a - b", "FAIL"),
    ("mux8_ppa_validation", "reference.sv", "sel ? b : a", "!sel ? a : b", "sel ? a : b", "FAIL"),
    ("cv32e40p_popcnt_ppa_validation", "rtl/cv32e40p_popcnt.sv",
     "{1'b0, cnt_l4[0]} + {1'b0, cnt_l4[1]}", "{1'b0, cnt_l4[1]} + {1'b0, cnt_l4[0]}",
     "{1'b0, cnt_l4[0]} - {1'b0, cnt_l4[1]}", "UNKNOWN"),
]


class RegionControl(ChatProvider):
    def __init__(self, original, alternatives):
        super().__init__("native-control", Location.LOCAL, proposal_format=REGION_EDITS)
        self.original = original
        self.alternatives = alternatives

    def propose(self, request, budget):
        budget.check()
        catalog = request.region_catalog
        target, = [region for region in catalog["regions"] if region["original"] == self.original]
        answer = [{"region_id": target["region_id"], "replacement": self.alternatives[request.attempt - 1]}]
        rtl, proof = apply_region_edit(request.reference_rtl, catalog, request.reference_sha256, [target], answer)
        return Proposal(request.target_file, rtl, "region_native_control", region_edit=proof)


@pytest.mark.parametrize("manifest,target,original,positive,negative,verdict", CONTROLS, ids=["alu", "mux", "popcount"])
def test_region_edits_go_through_real_eda(tmp_path, manifest, target, original, positive, negative, verdict):
    config = load_config(PROJECT / "configs" / (manifest + ".json"))
    provider = RegionControl(original, (positive, negative))
    result = optimize(config, target, provider, ConstrainedMinimum(), Limits(2, 120, 40),
                      ExperimentStore(tmp_path / "experiments.sqlite"), tmp_path / "runs", model_routes=ModelRoutes())
    assert [t["equivalence"]["status"] for t in result["trials"][1:]] == ["PASS", verdict], result.get("reason") or result["attempts"]
    negative_trial = result["trials"][2]
    if verdict == "UNKNOWN":
        assert negative_trial["equivalence"]["raw_status"] == "FAIL"
        assert negative_trial["counterexample_replay"]["status"] == "UNKNOWN"
    else:
        assert negative_trial["counterexample_replay"]["status"] == "PASS"
    assert all(t["region_validation"]["status"] == "PASS" for t in result["trials"][1:])
    measurement = result["trials"][1]["technology_measurement"]
    assert measurement["postmap_verification"]["status"] == measurement["artifact_binding"]["status"] == "PASS"
    assert result["attempts"][0]["region_edit"]["original"] == original
    assert Path(result["run_directory"], result["region_catalogs"]["reference"]["path"]).is_file()


def region_fixture():
    import hashlib
    data = "x & y"
    digest = hashlib.sha256(data.encode()).hexdigest()
    region = {"region_id": "r_fixture", "kind": "assignment_rhs", "original": data, "original_sha256": digest,
              "operators": ["BinaryAnd"], "source": {"start_byte": 0, "end_byte": 5}, "sites": [
                  {"reads": [{"name": "x"}, {"name": "y"}], "writes": [], "type": {"width": 1},
                   "source_type": {"width": 1}}]}
    return data, {"snapshot_sha256": "ref", "target_sha256": digest, "regions": [region]}, region


@pytest.mark.parametrize("variant,error", [
    ("wrong_snapshot", "REGION_SNAPSHOT_MISMATCH"), ("modified_file", "REGION_SNAPSHOT_MISMATCH"),
    ("modified_fragment", "REGION_SOURCE_MISMATCH"), ("unknown_id", "REGION_NOT_OFFERED"),
    ("multiple", "INVALID_REGION_EDIT"), ("statement", "REGION_EXPRESSION_OUT_OF_SCOPE"),
    ("comment", "REGION_EXPRESSION_OUT_OF_SCOPE"), ("other_signal", "REGION_EXPRESSION_OUT_OF_SCOPE"),
    ("increment", "REGION_EXPRESSION_OUT_OF_SCOPE"),
])
def test_region_edits_fail_closed(variant, error):
    data, catalog, region = region_fixture()
    snapshot = "ref"
    edits = [{"region_id": "r_fixture", "replacement": "y & x"}]
    if variant == "wrong_snapshot":
        snapshot = "prior"
    if variant == "modified_file":
        data += " "
    if variant == "modified_fragment":
        region["source"]["end_byte"] = 4
    if variant == "unknown_id":
        edits[0]["region_id"] = "r_unoffered"
    if variant == "multiple":
        edits *= 2
    if variant in {"statement", "comment", "other_signal", "increment"}:
        edits[0]["replacement"] = {"statement": "x; endmodule", "comment": "x // y",
                                   "other_signal": "x & z", "increment": "x++"}[variant]
    with pytest.raises(RegionEditError, match=error):
        apply_region_edit(data, catalog, snapshot, [region], edits)


def test_region_prompt_is_bounded_and_width_change_is_rejected():
    original, catalog, region = region_fixture()
    request = CandidateRequest("dut", "dut.sv", "PRIVATE COMPLETE MODULE", "ref", "area", 1, (), region_catalog=catalog)
    prompt, offered = _region_prompt(request)
    assert "PRIVATE COMPLETE MODULE" not in prompt and region["region_id"] in prompt
    assert prompt_regions(catalog, 1) == offered
    candidate, receipt = apply_region_edit(original, catalog, "ref", offered,
                                           [{"region_id": region["region_id"], "replacement": "y & x"}])
    assert candidate == "(y & x)"
    after = {**catalog, "target_sha256": receipt["candidate_target_sha256"]}
    assert verify_region_type(receipt, after)
    after["regions"][0]["sites"][0]["source_type"] = {"width": 2}
    assert not verify_region_type(receipt, after)

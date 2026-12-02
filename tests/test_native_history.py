"""Real assert-only history proofs and fail-closed bridge strengthening."""
from copy import deepcopy
import json
from pathlib import Path
import shutil

import pytest

from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_history import (COVERS, FAMILIES, observe_native_history,
    load_history_plan, history_miter, bridge_strengthener)
from rtl_engine.native_preparation import _bridge_formal, _miter
from rtl_engine.proof_diagnostics import assumption_record
from rtl_engine.source_snapshot import create_snapshot
from scripts.cv32e40p_sleep_profile import load_profile


@pytest.fixture(scope='module')
def history(tmp_path_factory):
    if not all(shutil.which(t, path=tool_environment()['PATH']) for t in ('yosys', 'sby', 'bitwuzla')):
        pytest.skip('Real native history tools unavailable')
    root = tmp_path_factory.mktemp('native_history')
    config, _, _ = load_profile(PROJECT / 'configs/cv32e40p_sleep_pilot.json')
    runner = EDARunner(config, root)
    snapshot = create_snapshot(config.reference, root, 'reference')
    prepared = runner.prepare_native_model(snapshot, relative='preparation')
    assert prepared['status'] == 'PASS', prepared
    aliases = {n: 'core_clock_gate_i.' + v for n, v in dict(root='clk_i', gated='clk_o',
        latch='clk_en', enable='en_i', scan='scan_cg_en_i').items()}
    receipt = observe_native_history(prepared['model'], aliases, root / 'observations')
    plan = load_history_plan(receipt)
    specs = dict(gold=plan['observed'], gate=plan['observed'])
    proofs = {family: runner.verify_native_models(specs, 'prove', relative='lemmas/' + family,
        miter_builder=history_miter(plan, family=family)) for family in FAMILIES}
    cover = runner.verify_native_models(specs, 'cover', relative='cover', miter_builder=history_miter(plan), cover_names=COVERS)
    return dict(runner=runner, prepared=prepared, aliases=aliases, receipt=receipt, plan=plan, proofs=proofs, cover=cover)


def test_real_single_model_history_base_and_induction_without_assumptions(history):
    for family, result in history['proofs'].items():
        assert result['status'] == 'PASS', (family, result)
        assert result['basecase_passed'] and result['induction_passed']
        assert result['artifact_binding']['status'] == 'PASS'
        text = (Path(result['input_binding']['path']).parent / 'miter.sv').read_text()
        assert assumption_record(text)['statements'] == []
        assert 'gate_dut gate(' not in text and 'force ' not in text
    assert history['cover']['status'] == 'PASS'
    assert history['cover']['reached_covers'] == list(COVERS)


def test_observation_ports_leave_all_native_logic_and_init_unchanged(history):
    plan = load_history_plan(history['receipt'])
    original = json.loads(Path(plan['original']['path']).read_text())['modules'][plan['original']['top']]
    observed = json.loads(Path(plan['observed']['path']).read_text())['modules'][plan['observed']['top']]
    assert original['cells'] == observed['cells']
    assert all(observed['netnames'][n] == v for n, v in original['netnames'].items())
    assert all(observed['ports'][n] == v for n, v in original['ports'].items())
    assert all(plan['samples'][n] for n in ('root', 'latch'))
    assert plan['samples']['gated'] == []  # Isolated sleep has no downstream FFs.


def test_real_sleep_bridge_keeps_physical_comparisons_and_environment(history):
    h = history; p = h['prepared'];runner = h['runner']
    extension = bridge_strengthener(h['receipt'], h['proofs'])
    proof = _bridge_formal(runner, p, h['plan']['observed'], p['native_model']['ports'], 'prove',
        runner.directory / 'strengthened_bridge', miter_extension=extension)
    assert proof['status'] == 'PASS', proof
    assert proof['basecase_passed'] and proof['induction_passed']
    assert proof['artifact_binding']['status'] == 'PASS'
    text = (runner.directory / 'strengthened_bridge/miter.sv').read_text()
    original = _miter(p['native_model']['ports'], runner.config.proof_context)
    assert assumption_record(original) == assumption_record(text)
    assert text.count('if (__seq_ready) assert(') == len(runner.config.proof_context['comparison']['outputs'])
    assert proof['source_equivalence']['status'] == 'NOT_RUN'


def test_real_corrupted_sample_transition_is_native_invariant_fail(history):
    h = history;plan = h['plan'];runner = h['runner']
    design = json.loads(Path(plan['observed']['path']).read_text())
    cell = plan['samples']['root'][0]['cell']
    design['modules'][plan['observed']['top']]['cells'][cell]['connections']['D'] = ['0']
    path = runner.directory / 'wrong_sample.json';save_json(path, design)
    model = dict(path=str(path), sha256=sha256(path), top=plan['observed']['top'])
    proof = runner.verify_native_models(dict(gold=model, gate=model), 'prove', relative='negative',
        miter_builder=history_miter(plan, family='samples'))
    assert proof['status'] == 'FAIL' and proof['counterexamples']
    assert proof['artifact_binding']['status'] == 'PASS'
    assert proof['source_equivalence']['status'] == 'NOT_RUN'


def test_real_corrupted_latch_history_breaks_high_phase_hold(history):
    h = history;plan = h['plan'];runner = h['runner']
    design = json.loads(Path(plan['observed']['path']).read_text())
    module = design['modules'][plan['observed']['top']]
    cell = plan['samples']['latch'][0]['cell']
    module['cells'][cell]['connections']['D'] = module['ports']['rtl_history_scan_o']['bits'][:]
    path = runner.directory / 'wrong_hold.json';save_json(path, design)
    model = dict(path=str(path), sha256=sha256(path), top=plan['observed']['top'])
    proof = runner.verify_native_models(dict(gold=model, gate=model), 'prove', relative='negative_hold',
        miter_builder=history_miter(plan, family='hold'))
    assert proof['status'] == 'FAIL' and proof['counterexamples']
    assert proof['artifact_binding']['status'] == 'PASS'
    assert proof['source_equivalence']['status'] == 'NOT_RUN'


@pytest.mark.parametrize('fault', ['missing', 'not_bit', 'same_role', 'no_samples', 'reserved'])
def test_reject_unsupported_history_aliases_before_creating_evidence(history, tmp_path, fault):
    h = history;aliases = dict(h['aliases']);model = h['prepared']['model']
    if fault == 'missing': aliases.pop('scan')
    elif fault == 'not_bit': aliases['root'] = 'absent_alias'
    elif fault == 'same_role': aliases['root'] = aliases['gated']
    elif fault == 'no_samples': aliases['latch'] = aliases['enable']; aliases['enable'] = 'fetch_enable_i'
    else:
        design = json.loads(Path(model['path']).read_text())
        design['modules'][model['top']]['netnames']['rtl_history_collision'] = dict(bits=[2], attributes={})
        path = tmp_path / 'collision.json';save_json(path, design)
        model = dict(path=str(path), sha256=sha256(path), top=model['top'])
    with pytest.raises(ValueError): observe_native_history(model, aliases, tmp_path / 'observations')
    assert not (tmp_path / 'observations').exists()


@pytest.mark.parametrize('fault', ['missing', 'timeout', 'induction', 'wrong_family', 'wrong_model'])
def test_unproved_or_unrelated_lemmas_cannot_strengthen_bridge(history, fault):
    proofs = deepcopy(history['proofs'])
    if fault == 'missing': proofs.pop('hold')
    elif fault == 'timeout': proofs['hold']['status'] = 'TIMEOUT'
    elif fault == 'induction': proofs['hold']['induction_passed'] = False
    elif fault == 'wrong_family': proofs['hold'] = proofs['gate']
    else: proofs['hold']['expected_input_sha256']['unbound.json'] = '0' * 64
    with pytest.raises(ValueError): bridge_strengthener(history['receipt'], proofs)


def test_history_receipt_and_native_bytes_are_bound(history, tmp_path):
    receipt = dict(history['receipt']);receipt['sha256'] = '0' * 64
    with pytest.raises(ValueError): load_history_plan(receipt)
    # Test an altered private copy, preserving the real proof's first inputs.
    plan = deepcopy(history['plan']);model = json.loads(Path(plan['observed']['path']).read_text())
    next(iter(model['modules'][plan['observed']['top']]['cells'].values()))['attributes']['test_change'] = '1'
    path = tmp_path / 'altered.json';save_json(path, model)
    plan['observed'] = dict(path=str(path), sha256=sha256(path), top=plan['observed']['top'])
    path = tmp_path / 'plan.json';save_json(path, plan)
    with pytest.raises(ValueError): load_history_plan(dict(path=str(path), sha256=sha256(path)))


def test_existing_observation_directory_is_never_overwritten(history):
    h = history;path = Path(h['receipt']['path']);before = sha256(path)
    with pytest.raises(FileExistsError):
        observe_native_history(h['prepared']['model'], h['aliases'], path.parent)
    assert sha256(path) == before


def test_unsupported_history_family_is_rejected(history):
    with pytest.raises(ValueError, match='Unknown native history'):
        history_miter(history['plan'], family='missing')(history['proofs']['hold']['models']['gold']['ports'], {})


@pytest.mark.parametrize('fault', ['assume', 'drop_assertion', 'cover'])
def test_bridge_extension_cannot_silently_weaken_existing_contract(history, fault, tmp_path):
    h = history;runner = h['runner'];p = h['prepared']
    def extension(text, ports):
        if fault == 'assume': return text.replace('endmodule', 'always @* assume(clk_i == 0);\nendmodule')
        return text.replace('assert(', 'cover(', 1)
    message = {'assume': 'environmental assumptions', 'drop_assertion': 'required physical-output assertion',
               'cover': 'full-output prove request'}[fault]
    with pytest.raises(ValueError, match=message):
        _bridge_formal(runner, p, p['model'], p['native_model']['ports'], 'cover' if fault == 'cover' else 'prove',
            runner.directory / ('bad_bridge_' + fault), miter_extension=extension)

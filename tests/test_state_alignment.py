"""Complete Q observations, real reset proofs and original-source negatives."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import shutil

import pytest

from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_formal import verify_native_binding
from rtl_engine.native_preparation import replay_normalization
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.state_alignment import STATE_PORT, build_alignment, verify_state_alignment, verify_alignment_binding
from scripts.cv32e40p_sleep_profile import load_profile


@pytest.fixture(scope='module', params=['counter', 'sleep'])
def aligned(request, tmp_path_factory):
    if not all(shutil.which(t, path=tool_environment()['PATH']) for t in ('yosys', 'sby', 'bitwuzla', 'iverilog', 'vvp')):
        pytest.skip('Real state-alignment tools unavailable')
    config = (load_sequential_config(PROJECT / 'configs/asynchronous_counter_validation.json') if request.param == 'counter'
              else load_profile(PROJECT / 'configs/cv32e40p_sleep_pilot.json')[0])
    config = replace(config, timeout_seconds=30)
    folder = tmp_path_factory.mktemp('alignment_' + request.param)
    runner = EDARunner(config, folder);snapshot = create_snapshot(config.reference, folder, 'reference')
    prepared = runner.prepare_native_model(snapshot, relative='preparation')
    assert prepared['status'] == 'PASS', prepared
    positive = verify_state_alignment(runner, prepared, relative='positive')
    return dict(runner=runner, prepared=prepared, positive=positive, snapshot=snapshot)


def test_all_state_and_physical_outputs_are_asserted_without_new_assumptions(aligned):
    p = aligned['positive'];runner = aligned['runner']
    assert p['status'] == 'PASS', p
    assert p['proof']['basecase_passed'] and p['proof']['induction_passed']
    assert verify_alignment_binding(p)['status'] == 'PASS'
    assert p['cover']['status'] == 'PASS' and len(p['cover']['cover_traces']) == 2
    assert p['state_bits'] == aligned['prepared']['inventory']['state_bit_count']
    plan = json.loads(Path(p['plan_path']).read_text())
    assert len(plan['mapping']) == p['state_bits'] and all(x['aliases'] for x in plan['mapping'])
    text = (runner.directory / 'positive/proof/miter.sv').read_text()
    assert f'if (__seq_ready) assert(__seq_gold_{STATE_PORT} == __seq_gate_{STATE_PORT})' in text
    assert 'assume(__seq_gold_' not in text and 'assume(__seq_gate_' not in text
    for phase in ['proof', 'cover']:
        assert verify_native_binding(p[phase])['status'] == 'PASS'


def test_alignment_does_not_promote_model_result_to_original_rtl_acceptance(aligned):
    p = aligned['positive']
    assert p['normalization_equivalence']['status'] == p['source_equivalence']['status'] == 'NOT_RUN'
    assert not p['optimization_success'] and p['best'] is p['comparison_key'] is None


def test_real_reset_cover_witnesses_replay_in_original_source(aligned):
    h = aligned;p = h['positive'];runner = h['runner']
    for i, trace in enumerate(p['cover']['cover_traces']):
        assert trace in p['evidence_sha256']
        replay = replay_normalization(runner, h['snapshot'], p['observed_model'], h['prepared']['native_model']['ports'],
            trace, runner.directory / ('positive_replay_' + str(i)), require_mismatch=False)
        assert replay['status'] == 'PASS' and not replay['internal_state_forced'], replay


def test_observations_preserve_both_models_and_all_init_attributes(aligned):
    p = aligned['prepared'];folder = aligned['runner'].directory / 'positive';top = p['model']['top']
    for observed, original in [('source.json', Path(p['model']['path']).parent / 'processed.json'), ('native.json', Path(p['model']['path']))]:
        d = json.loads((folder / observed).read_text());m = d['modules'][top]
        del m['ports'][STATE_PORT];del m['netnames'][STATE_PORT]
        assert d == json.loads(original.read_text())
    assert aligned['snapshot'].unchanged(aligned['runner'].directory)


def test_real_physical_fault_has_alignment_fail_and_original_source_replay(aligned):
    p = aligned['prepared'];runner = aligned['runner']
    d = json.loads(Path(p['model']['path']).read_text());m = d['modules'][p['model']['top']]
    port = next(n for n, v in m['ports'].items() if v['direction'] == 'output')
    used = [b for c in m['cells'].values() for bs in c['connections'].values() for b in bs if type(b) is int]
    bit = max(used) + 1;old = m['ports'][port]['bits'][0]
    m['ports'][port]['bits'][0] = bit;m['netnames'][port]['bits'] = m['ports'][port]['bits'][:]
    m['cells']['alignment_fault'] = dict(type='$not', parameters=dict(A_SIGNED='0', A_WIDTH='1', Y_WIDTH='1'),
        attributes={},port_directions=dict(A='input',Y='output'),connections=dict(A=[old],Y=[bit]))
    path = runner.directory / 'bad.json';save_json(path, d)
    model = dict(path=str(path), sha256=sha256(path), top=p['model']['top'])
    negative = verify_state_alignment(runner, p, relative='negative', target_model=model)
    assert negative['status'] == 'FAIL', negative
    replay = replay_normalization(runner, aligned['snapshot'], model, p['native_model']['ports'],
        negative['proof']['counterexamples'][0], runner.directory / 'negative_replay', require_mismatch=True)
    assert replay['status'] == 'PASS' and replay['mismatches'], replay
    assert not replay['internal_state_forced']


def test_existing_alignment_evidence_cannot_be_overwritten(aligned):
    path = aligned['runner'].directory / 'positive/result.json';first = sha256(path)
    with pytest.raises(FileExistsError):verify_state_alignment(aligned['runner'], aligned['prepared'], relative='positive')
    assert sha256(path) == first


def test_changed_preparation_receipt_is_rejected(aligned):
    p = deepcopy(aligned['prepared']);p['model']['sha256'] = '0' * 64
    result = verify_state_alignment(aligned['runner'], p, relative='bad_origin')
    assert result['status'] == 'ERROR'


def test_returned_alignment_ledger_cannot_replace_the_first_seal(aligned):
    result = deepcopy(aligned['positive']);result['input_sha256'] = {}
    assert verify_alignment_binding(result)['status'] == 'ERROR'


def test_returned_evidence_ledger_cannot_hide_a_different_witness(aligned):
    result = deepcopy(aligned['positive']);result['evidence_sha256'] = {}
    assert verify_alignment_binding(result)['status'] == 'ERROR'
    result = deepcopy(aligned['positive']);result['derivation_binding']['sha256'] = '0' * 64
    assert verify_alignment_binding(result)['status'] == 'ERROR'


def tiny_models():
    raw = {'modules': {'dut': {'attributes': {}, 'ports': {
        'clk': dict(direction='input', bits=[2]), 'd': dict(direction='input', bits=[3]),
        'q': dict(direction='output', bits=[4])}, 'netnames': {
        'q': dict(hide_name=0, bits=[4], attributes={}), 'bus': dict(hide_name=0, bits=[3, 4], attributes={})},
        'cells': {'ff': dict(type='$dff', parameters=dict(WIDTH='1', CLK_POLARITY='1'), attributes={},
            port_directions=dict(CLK='input', D='input', Q='output'), connections=dict(CLK=[2], D=[3], Q=[4]))}}}}
    native = deepcopy(raw)
    return raw, native


@pytest.mark.parametrize('fault', ['missing', 'ambiguous', 'unknown', 'width', 'reserved', 'init', 'primitive'])
def test_missing_ambiguous_or_unsupported_observations_fail_closed(fault):
    raw, native = tiny_models();a = raw['modules']['dut'];b = native['modules']['dut']
    if fault == 'missing':b['netnames'] = {}
    elif fault == 'ambiguous':b['netnames']['bus']['bits'][1] = 8
    elif fault == 'unknown':
        b['netnames']['q']['bits'] = ['x'];b['netnames']['bus']['bits'][1] = 'x'
    elif fault == 'width':b['ports']['q']['bits'].append(8)
    elif fault == 'reserved':a['netnames'][STATE_PORT] = dict(bits=[4],attributes={})
    elif fault == 'init':a['netnames']['q']['attributes']['init'] = '0'
    else:a['cells']['ff']['type'] = '$unsupported'
    with pytest.raises(ValueError):build_alignment(raw, native, 'dut')


def test_bitwise_mapping_includes_state_inside_a_wider_bus():
    raw, native = tiny_models();del raw['modules']['dut']['netnames']['q'];del native['modules']['dut']['netnames']['q']
    plan = build_alignment(raw, native, 'dut')
    assert plan['state_bits'] == 1 and plan['mapping'][0]['aliases'] == [['bus', 1]]

"""Closed RTL origin, real normalization bridges and independent model-step replay."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import shutil

import pytest

from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_preparation import verify_preparation, replay_normalization
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.source_snapshot import create_snapshot
from scripts.cv32e40p_sleep_profile import load_profile


def broken_output(prepared, folder):
    design = json.loads(Path(prepared['model']['path']).read_text())
    module = design['modules'][prepared['model']['top']]
    port = next(n for n, p in module['ports'].items() if p['direction'] == 'output')
    used = [b for n in [*module['netnames'].values(), *module['ports'].values()] for b in n['bits'] if type(b) is int]
    bit = max(used) + 1
    previous = module['ports'][port]['bits'][0]
    module['ports'][port]['bits'][0] = bit
    if port in module['netnames']:
        module['netnames'][port]['bits'] = module['ports'][port]['bits'][:]
    module['cells']['test_output_inversion'] = {'type': '$not', 'parameters': {'A_SIGNED': '0', 'A_WIDTH': '1', 'Y_WIDTH': '1'},
        'attributes': {}, 'port_directions': {'A': 'input', 'Y': 'output'}, 'connections': {'A': [previous], 'Y': [bit]}}
    path = folder / 'broken.json';save_json(path, design)
    return {'path': str(path), 'sha256': sha256(path), 'top': prepared['model']['top']}


@pytest.fixture(scope='module', params=['counter', 'sleep'])
def real_origin(request, tmp_path_factory):
    if not all(shutil.which(t, path=tool_environment()['PATH']) for t in ('yosys', 'sby', 'bitwuzla', 'iverilog', 'vvp')):
        pytest.skip('Real source/native tools unavailable')
    folder = tmp_path_factory.mktemp('native_origin_' + request.param)
    if request.param == 'counter':
        config = load_sequential_config(PROJECT / 'configs/asynchronous_counter_validation.json')
    else:
        config, _, _ = load_profile(PROJECT / 'configs/cv32e40p_sleep_pilot.json')
    config = replace(config, timeout_seconds=30)
    runner = EDARunner(config, folder)
    snapshot = create_snapshot(config.reference, folder, 'reference')
    prepared = runner.prepare_native_model(snapshot, relative='preparation')
    assert prepared['status'] == 'PASS', prepared.get('reason')
    positive = runner.qualify_native_model(prepared, snapshot, relative='positive')
    assert positive['status'] == 'PASS', positive
    target = broken_output(prepared, folder)
    negative = runner.qualify_native_model(prepared, snapshot, relative='negative', target_model=target)
    assert negative['status'] == 'FAIL', negative
    return {'runner': runner, 'snapshot': snapshot, 'prepared': prepared, 'positive': positive, 'negative': negative, 'broken': target}


def test_real_closed_source_to_native_origin_is_separate_from_equivalence(real_origin):
    p = real_origin['prepared']
    assert p['origin_binding']['status'] == 'PASS' and verify_preparation(p)['status'] == 'PASS'
    assert p['normalization_equivalence']['status'] == p['source_equivalence']['status'] == 'NOT_RUN'
    assert p['native_model']['state_bits'] > 0
    assert real_origin['snapshot'].unchanged(real_origin['runner'].directory)
    assert p['model']['sha256'] == sha256(Path(p['model']['path']))


def test_real_behavioral_bridge_requires_base_induction_and_original_replays(real_origin):
    p = real_origin['positive']
    assert p['proof']['basecase_passed'] and p['proof']['induction_passed']
    assert p['proof']['artifact_binding']['status'] == p['cover']['artifact_binding']['status'] == 'PASS'
    assert p['cover']['status'] == 'PASS' and len(p['cover_replays']) == 2
    assert all(r['status'] == 'PASS' and r['internal_state_forced'] is False for r in p['cover_replays'])
    assert p['normalization_equivalence']['status'] == 'PASS' and p['source_equivalence']['status'] == 'NOT_RUN'
    assert p['best'] is None and p['comparison_key'] is None and not p['optimization_success']


def test_real_bad_native_model_has_original_source_mismatch(real_origin):
    p = real_origin['negative'];replay = p['counterexample_replay']
    assert p['proof']['status'] == 'FAIL' and replay['status'] == 'PASS' and replay['mismatches']
    assert p['normalization_equivalence']['status'] == 'FAIL' and not p['target_is_generated_model']
    assert replay['internal_state_forced'] is False and p['source_equivalence']['status'] == 'NOT_RUN'


def test_model_step_clock_is_not_a_hardware_port_or_state_force(real_origin):
    p = real_origin['prepared']
    assert 'rtl_engine_step_i' not in p['native_model']['ports']
    folder = real_origin['runner'].directory / 'positive/cover_replay_0'
    tb = (folder / 'replay_tb.sv').read_text()
    assert 'rtl_engine_step_i=1' in tb and 'force ' not in tb
    native = json.loads((folder / 'native_step.json').read_text())['modules'][p['model']['top']]
    assert all(c['type'] != '$ff' for c in native['cells'].values())
    original = json.loads(Path(p['model']['path']).read_text())['modules'][p['model']['top']]
    assert {n:v.get('attributes',{}).get('init') for n,v in original['netnames'].items()} == {
        n:v.get('attributes',{}).get('init') for n,v in native['netnames'].items() if n != 'rtl_engine_step_i'}


def test_preparation_metadata_cannot_replace_the_first_model_hash(real_origin):
    p = deepcopy(real_origin['prepared']);p['model']['sha256'] = '0' * 64
    assert verify_preparation(p)['status'] == 'ERROR'


def test_preparation_interface_and_inventory_metadata_are_checked_against_files(real_origin):
    p = deepcopy(real_origin['prepared']);p['native_model']['ports'].pop(next(iter(p['native_model']['ports'])))
    assert verify_preparation(p)['status'] == 'ERROR'
    p = deepcopy(real_origin['prepared']);p['inventory']['state_bit_count'] += 1
    assert verify_preparation(p)['status'] == 'ERROR'


def test_existing_preparation_and_qualification_records_are_immutable(real_origin):
    runner = real_origin['runner'];p = real_origin['prepared']
    record = runner.directory / 'preparation/preparation_result.json';first = sha256(record)
    r = runner.prepare_native_model(real_origin['snapshot'], relative='preparation')
    assert r['status'] == 'ERROR' and sha256(record) == first
    record = runner.directory / 'positive/qualification_result.json';first = sha256(record)
    r = runner.qualify_native_model(p, real_origin['snapshot'], relative='positive')
    assert r['status'] == 'ERROR' and sha256(record) == first


def test_a_different_proof_context_cannot_qualify_an_existing_model(real_origin, tmp_path):
    # Use a new directory but retain the exact generation snapshot/prefix.
    runner = real_origin['runner'];p = real_origin['prepared']
    config = replace(runner.config, proof_context={**runner.config.proof_context, 'initial_state': 'zero'})
    other = EDARunner(config, runner.directory)
    r = other.qualify_native_model(p, real_origin['snapshot'], relative='wrong_context')
    assert r['status'] == 'ERROR'


def test_unknown_trace_input_is_not_filled_for_normalization_replay(real_origin, tmp_path):
    trace = Path(real_origin['negative']['proof']['counterexamples'][0]);text = trace.read_text()
    port = real_origin['runner'].config.proof_context['clock']['port']
    text = text.replace(' '+port+' $end', ' missing_clock $end')
    changed = real_origin['runner'].directory / 'missing_clock.vcd';changed.write_text(text)
    result = replay_normalization(real_origin['runner'], real_origin['snapshot'], real_origin['broken'],
        real_origin['prepared']['native_model']['ports'], str(changed), real_origin['runner'].directory / 'missing_trace_replay')
    assert result['status'] == 'UNKNOWN'


@pytest.mark.parametrize('case', ['original', 'copied', 'manifest', 'undeclared_file', 'missing_member'])
def test_changed_closed_snapshot_stops_before_generation(tmp_path, case):
    config = load_sequential_config(PROJECT / 'configs/asynchronous_counter_validation.json')
    # Closed source clone prevents changes to a project reference file.
    from rtl_engine.configuration import source_set
    source = tmp_path / 'source';source.mkdir();(source / 'reference.sv').write_text('module enabled_counter(input clk_i,rst_ni,en_i,output [3:0] count_o); assign count_o=0; endmodule')
    sources = source_set({'root': str(source), 'files': ['reference.sv']}, tmp_path)
    snapshot = create_snapshot(sources, tmp_path, 'reference')
    if case == 'original':(source / 'reference.sv').write_text('changed')
    elif case == 'copied':(tmp_path / snapshot.prefix / 'reference.sv').write_text('changed')
    elif case == 'manifest':(tmp_path / snapshot.prefix / 'source_manifest.json').write_text('{}')
    elif case == 'undeclared_file':(tmp_path / snapshot.prefix / 'shadow.svh').write_text('untracked include shadow')
    else:snapshot=replace(snapshot,sources=replace(snapshot.sources,members=()))
    r = EDARunner(config,tmp_path).prepare_native_model(snapshot,relative='rejected')
    assert r['status'] == 'ERROR' and not (tmp_path / 'rejected/prepare.command.json').exists()


@pytest.mark.parametrize('kind', ['initialized', 'memory_file'])
def test_unsupported_source_initialization_or_external_input_is_not_normalized(tmp_path, kind):
    from rtl_engine.configuration import source_set
    config = load_sequential_config(PROJECT / 'configs/asynchronous_counter_validation.json')
    path = tmp_path / 'source.sv'
    if kind == 'initialized':
        path.write_text('module enabled_counter(input clk_i,rst_ni,en_i,output reg[3:0] count_o=0); always @(posedge clk_i) if(en_i) count_o<=count_o+1; endmodule')
    else:
        path.write_text('module enabled_counter(input clk_i,rst_ni,en_i,output [3:0] count_o); reg[3:0] m[0:1]; initial $readmemh("untracked.hex",m); assign count_o=m[en_i]; endmodule')
    sources=source_set({'root':str(tmp_path),'files':['source.sv']},tmp_path)
    s=create_snapshot(sources,tmp_path,'reference')
    result=EDARunner(config,tmp_path).prepare_native_model(s,relative='rejected')
    assert result['status']=='ERROR'


def test_real_output_obligations_preserve_assumptions_and_report_coverage(real_origin):
    runner=real_origin['runner'];outputs=runner.config.proof_context['comparison']['outputs']
    r=runner.qualify_native_model(real_origin['prepared'],real_origin['snapshot'],relative='diagnostic_positive',diagnostic_outputs=outputs[:1])
    assert r['status']=='PASS',r
    d=r['output_diagnostics'];row=d['obligations'][0]
    # Dropping the other asserted outputs can lose useful induction hypotheses.
    # A completed global proof need not make every isolated output inductive.
    assert row['status'] in {'PASS','UNKNOWN','TIMEOUT'}
    proven=outputs[:1] if row['status']=='PASS' else []
    assert d['proven_outputs']==proven
    assert d['unresolved_outputs']==[n for n in outputs if n not in proven]
    assert d['status']==('PASS' if proven==outputs else row['status'] if row['status']=='TIMEOUT' else 'UNKNOWN')
    assert not d['affects_parent_acceptance']
    assert d['full_core_acceptance']=='NOT_RUN'
    p=d['obligations'][0]['formal']
    assert p['assumptions']==r['proof']['assumptions'] and p['compared_outputs']==outputs[:1]
    assert p['basecase_passed'] and p['progress']['native_status']==row['status']
    if row['status']=='PASS':assert p['induction_passed']
    assert d['source_cones']['outputs'][outputs[0]]['state_bits']>0


def test_real_output_fault_remains_replayed_failure_in_diagnostics(real_origin):
    runner=real_origin['runner'];outputs=runner.config.proof_context['comparison']['outputs']
    r=runner.qualify_native_model(real_origin['prepared'],real_origin['snapshot'],relative='diagnostic_negative',
                                 target_model=real_origin['broken'],diagnostic_outputs=outputs[:1])
    assert r['status']=='FAIL',r
    d=r['output_diagnostics'];assert d['status']=='FAIL' and d['failed_outputs']==outputs[:1]
    row=d['obligations'][0];assert row['formal']['status']=='FAIL'
    assert row['counterexample_replay']['status']=='PASS' and row['counterexample_replay']['mismatches']
    assert not row['counterexample_replay']['internal_state_forced']


def test_real_diagnostic_timeout_is_not_a_disproof(real_origin):
    original=real_origin['runner'];cfg=replace(original.config,timeout_seconds=0.001)
    r=EDARunner(cfg,original.directory).qualify_native_model(real_origin['prepared'],real_origin['snapshot'],
            relative='diagnostic_timeout',diagnostic_outputs=True)
    assert r['status']=='TIMEOUT',r
    assert r['output_diagnostics']['status']=='TIMEOUT' and not r['output_diagnostics']['all_obligations_proven']
    assert not r['output_diagnostics']['failed_outputs']
    assert r['proof']['progress']['basecase_verified_prefix_steps'] is None


@pytest.mark.parametrize('outputs', [[],['missing'],False,1])
def test_invalid_diagnostic_projection_cannot_produce_pass(real_origin,outputs):
    r=real_origin['runner'].qualify_native_model(real_origin['prepared'],real_origin['snapshot'],
          relative='invalid_diagnostic_'+str(type(outputs).__name__)+'_'+str(len(str(outputs))),diagnostic_outputs=outputs)
    assert r['status']=='ERROR'


@pytest.mark.parametrize('field', ['clock','environment'])
def test_unrecognized_assumption_in_bound_source_contract_is_rejected(tmp_path,field):
    cfg=load_sequential_config(PROJECT/'configs/asynchronous_counter_validation.json')
    ctx=deepcopy(cfg.proof_context);ctx[field]['assume_internal_states_equal']=True
    cfg=replace(cfg,proof_context=ctx)
    runner=EDARunner(cfg,tmp_path);snapshot=create_snapshot(cfg.reference,tmp_path,'reference')
    prepared=runner.prepare_native_model(snapshot,relative='preparation')
    assert prepared['status']=='PASS'
    result=runner.qualify_native_model(prepared,snapshot,relative='rejected',diagnostic_outputs=True)
    assert result['status']=='ERROR' and 'Unsupported assumption' in result['reason']
    assert not (tmp_path/'rejected/proof/prove.sby').exists()

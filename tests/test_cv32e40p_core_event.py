"""Full original-source core probes; incomplete proof is never promoted to PASS."""
import json
from pathlib import Path
import shutil

import pytest

from rtl_engine.eda_runner import PROJECT,tool_environment
from rtl_engine.execution import sha256
from rtl_engine.experiment_store import ExperimentStore
from scripts import cv32e40p_core_event_profile as profile
from scripts.run_cv32e40p_core_event import run_core_event


def manifest(tmp_path, **changes):
    base=PROJECT/'configs/cv32e40p_core_event_validation.json'
    data=json.loads(base.read_text())
    for field in ('integration_manifest','source_lock','sv2v_lock'):data[field]=str((base.parent/data[field]).resolve())
    data.update(changes);path=tmp_path/'core_event.json';path.write_text(json.dumps(data))
    return path


@pytest.fixture(scope='module')
def real_event(tmp_path_factory):
    if not all(shutil.which(t,path=tool_environment()['PATH']) for t in ('yosys','sby','bitwuzla','iverilog','vvp')):
        pytest.skip('Real core event tools unavailable')
    root=tmp_path_factory.mktemp('core_event')
    # Reuse only an explicitly recorded, hash-verified prerequisite. The new
    # event source/model/proof/replay run is always real and fresh. Clean trees
    # without this evidence run fresh prerequisites through the public entry.
    latest=PROJECT/'artifacts/validation/latest.json';dependency=None
    if latest.is_file():dependency=json.loads(latest.read_text()).get('core_integration_pilot',{}).get('result_path')
    config=manifest(root,run_plain_diagnostics=False)
    result=run_core_event(root/'runs',root/'experiments.sqlite3',config_path=config,integration_result=dependency)
    assert result['integrity_status'] in {'PASS','UNKNOWN'},result.get('reason',result.get('trials'))
    assert result['trials'][1]['equivalence']['status']=='FAIL'
    return result,root/'experiments.sqlite3',config


def test_full_core_all_physical_outputs_and_time_grid_are_explicit(real_event):
    result,_,_=real_event
    assert len(result['physical_outputs'])==13 and result['physical_output_bits']==113
    context=result['proof_context']
    assert set(context['comparison']['outputs'])==set(result['physical_outputs'])|set(profile.MONITORS)
    assert context['initial_state']=='unconstrained' and not result['initial_state_forced']
    assert context['environment']['fairness']=='none' and context['timing']['clock_pattern']==[0,0,1,1]
    assert context['environment']['constant_inputs']==profile.CONSTANTS
    for prepared in result['preparation'].values():
        assert prepared['status']=='PASS' and prepared['state_bits']==2388
        design=json.loads(Path(prepared['native_json']).read_text())['modules'][profile.TOP]
        assert not any('init' in n.get('attributes',{}) for n in design['netnames'].values())


def test_actual_cover_and_independent_source_conversion_replays(real_event):
    result,_,_=real_event;positive=result['trials'][0]
    assert positive['reachability']['status'] in {'PASS','TIMEOUT','UNKNOWN'}
    assert set(positive['reachability']['reached_covers'])<=set(profile.COVERS)
    if positive['reachability']['status']=='PASS':assert set(positive['reachability']['reached_covers'])==set(profile.COVERS)
    assert positive['cover_replays'] and all(x['status']=='PASS' and not x['mismatches'] for x in positive['cover_replays'])
    assert result['direct_iverilog_probe']['status']=='ERROR'  # actual pinned frontend limitation, retained
    assert all(x['status']=='PASS' for x in result['conversion'].values())
    assert all(not x['internal_state_forced'] for x in positive['cover_replays'])


def test_normal_fetch_is_witnessed_without_any_earlier_scan(real_event):
    result,_,_=real_event;validation=result['normal_fetch_validation'];positive=result['trials'][0]
    assert result['schema_version']==result['profile_contract_version']==2
    assert validation['status']=='PASS',validation
    assert validation['scan_zero_from_step']==0 and validation['fetch_latched_before_edge']
    replay=positive['cover_replays'][validation['replay_index']]
    row=validation['step'];samples=replay['samples']
    assert all(x['inputs']['scan_cg_en_i']==0 for x in samples[:row+1])
    assert all(samples[row-2]['rtl_outputs'][role]['event_fetch_o']==1 for role in ('reference','candidate'))
    assert all(samples[row-2]['rtl_outputs'][role]['event_gated_o']==0 and samples[row-1]['rtl_outputs'][role]['event_gated_o']==1 for role in ('reference','candidate'))


def test_scan_assisted_history_is_not_accepted_as_normal_fetch(real_event):
    from copy import deepcopy
    result,_,_=real_event;validation=result['normal_fetch_validation']
    replay=deepcopy(result['trials'][0]['cover_replays'][validation['replay_index']])
    replay['samples'][0]['inputs']['scan_cg_en_i']=1
    assert profile.validate_normal_fetch([replay],result['proof_context'])['status']=='UNKNOWN'


def test_normal_fetch_cover_does_not_restrict_safety_inputs(real_event):
    result,_,_=real_event;ports=result['preparation']['reference']['ports'];ctx=result['proof_context']
    current=profile.miter(ports,ctx,version=2);legacy=profile.miter(ports,ctx,version=1)
    assumptions=lambda text:[line.strip() for line in text.splitlines() if 'assume(' in line]
    assert assumptions(current)==assumptions(legacy)
    assert 'normal_fetch_no_scan' in current and '__event_scan_seen = 0' in current
    assert 'normal_fetch_no_scan' not in legacy and '__event_scan_seen' not in legacy
    # The existing edge-stability assumption is required by both contracts.
    # Reject constant-zero scan assumptions, not that unchanged timing rule.
    import re
    assert not re.search(r"assume\(scan_cg_en_i\s*==\s*(?:1'[bdh]0|0)\s*\)",current)
    assert 'assume(!scan_cg_en_i)' not in current


def test_legacy_v1_profile_keeps_its_original_cover_contract(tmp_path):
    path=manifest(tmp_path,schema_version=1,required_covers=list(profile.COVERS_V1))
    assert profile.load_profile(path)['schema_version']==1
    assert profile.covers_for_version(1)==profile.COVERS_V1 and len(profile.covers_for_version(2))==7


def test_v2_cannot_omit_the_scan_independent_cover(tmp_path):
    path=manifest(tmp_path,required_covers=list(profile.COVERS_V1))
    with pytest.raises(ValueError,match='weakened'):profile.load_profile(path)


def test_native_progress_is_evidence_and_never_changes_verdict(real_event):
    result,_,_=real_event;proof=result['trials'][0]['strengthened_equivalence'];progress=proof['progress']
    assert progress['formal_status_unchanged']==proof['status']
    assert progress['basecase_passed']==proof['basecase_passed']
    assert progress['basecase_last_reported_step'] is not None
    assert all(sha256(Path(p))==h for p,h in progress['evidence_sha256'].items())
    if proof['status']=='TIMEOUT' and proof['basecase_passed']:assert progress['stage']=='induction'


def test_real_negative_counterexample_changes_a_physical_output(real_event):
    result,_,_=real_event;negative=result['trials'][1]
    assert negative['equivalence']['status']=='FAIL'
    replay=negative['counterexample_replay']
    assert replay['status']=='PASS' and replay['mismatches'][0]['outputs']==['core_sleep_o']
    assert not replay['internal_state_forced']
    assert replay['samples'][8]['rtl_outputs']['reference']['core_sleep_o']==0
    assert replay['samples'][8]['rtl_outputs']['candidate']['core_sleep_o']==1


def test_incomplete_proof_and_successful_controls_remain_separate(real_event):
    result,database,_=real_event;positive=result['trials'][0]['equivalence']
    assert positive['status'] in {'PASS','UNKNOWN','TIMEOUT'}
    assert result['core_equivalence']['status']==positive['status']
    assert result['status']==positive['status']
    if positive['status']!='PASS':assert result['gates']['CG-C']['status']=='PARTIAL'
    assert result['comparison_key'] is result['best'] is None and not result['optimization_success']
    store=ExperimentStore(database)
    assert store.get(result['run_id'])['kind']==result['kind']
    with pytest.raises(ValueError):store.compare(result['run_id'],result['run_id'])


def test_auxiliary_state_relation_is_asserted_never_assumed(real_event):
    result,_,_=real_event
    for trial in result['trials']:
        relation=json.loads(Path(trial['state_relation']['mapping']).read_text())
        assert relation['kind']=='asserted_auxiliary_invariant' and relation['assumed'] is False and relation['state_bits']==2388
        assert all(row['common_named_aliases'] for row in relation['mapping'])
        text=(Path(result['directory'])/'proofs'/trial['name']/'strengthened/miter.sv').read_text()
        assert 'assert(__seq_gold_event_state_o == __seq_gate_event_state_o)' in text
        assert 'assume(__seq_gold' not in text and 'assume(__seq_gate' not in text
        assert all('assert(__seq_gold_'+name+' == __seq_gate_'+name+')' in text for name in result['physical_outputs'])


def test_first_source_proof_converter_and_replay_inputs_are_preserved(real_event):
    result,_,_=real_event
    assert result['sources_unchanged'] and result['inputs_unchanged']
    assert all(sha256(Path(p))==h for p,h in result['input_sha256'].items())
    assert result['source_before']['verified_files']==result['source_after']['verified_files']==341
    assert all(x['equivalence']['artifact_binding']['status']=='PASS' for x in result['trials'])


@pytest.mark.parametrize('field,value', [('initial_reset_cycles',1),('depth',4),('constant_inputs',{}),('required_covers',[]),
                                        ('parameters',{'FPU':1}),('run_plain_diagnostics','false')])
def test_weakened_contract_or_scope_is_rejected(tmp_path,field,value):
    path=manifest(tmp_path,**{field:value})
    with pytest.raises(ValueError):profile.load_profile(path)


def test_internal_feedback_is_not_a_phase_constrained_input(real_event):
    result,_,_=real_event;ports=result['preparation']['reference']['ports']
    text=profile.miter(ports,result['proof_context'])
    assert all(ports[n]['direction']=='output' for n in profile.MONITORS)
    assert not any('assume('+n in text for n in profile.MONITORS)
    assert 'event_wake_o == __seq_previous' not in text


def test_unknown_source_converter_cannot_produce_acceptance(real_event,tmp_path):
    result,_,_=real_event;lock=json.loads((PROJECT/'configs/sv2v_source.lock.json').read_text());lock['binary_sha256']='0'*64
    bad_lock=tmp_path/'bad_lock.json';bad_lock.write_text(json.dumps(lock));path=manifest(tmp_path,sv2v_lock=str(bad_lock),run_plain_diagnostics=False)
    failed=run_core_event(tmp_path/'runs',tmp_path/'history.sqlite3',config_path=path,integration_result=result['integration_dependency'])
    assert failed['status']=='ERROR' and failed['integrity_status']=='ERROR'
    assert 'binary SHA differs' in failed['reason'] and not failed['trials']


def test_actual_missing_native_tools_is_error(real_event,tmp_path):
    result,_,_=real_event;path=manifest(tmp_path,run_plain_diagnostics=False)
    failed=run_core_event(tmp_path/'runs',tmp_path/'history.sqlite3',config_path=path,integration_result=result['integration_dependency'],env={'PATH':'/nonexistent'})
    assert failed['status']=='ERROR' and failed['native_failure_status']=='ERROR'
    assert failed['core_equivalence']['status']=='NOT_RUN' and not failed['trials']


def test_actual_submillisecond_proof_timeout_is_not_fail(real_event,tmp_path):
    from types import SimpleNamespace
    from rtl_engine.eda_runner import EDARunner
    from rtl_engine.sequential_runner import run_formal
    result,_,_=real_event;root=Path(result['directory']);(tmp_path/'tiny').mkdir()
    config=SimpleNamespace(proof_context=result['proof_context'],depth=24,timeout_seconds=.001)
    runner=EDARunner(config,tmp_path)
    proof=run_formal(runner,'tiny',result['preparation']['reference']['ports'],'prove',relative='tiny',
        gold_path=str(root/'trials/reference/gold.v'),gate_path=str(root/'trials/candidate/gate.v'),miter_builder=profile.miter)
    assert proof['status']=='TIMEOUT'


def test_unknown_original_source_trace_input_is_not_filled(real_event,tmp_path):
    from rtl_engine.sequential_results import trace_samples
    result,_,_=real_event;trace=Path(result['trials'][1]['equivalence']['counterexamples'][0]).read_text();scope=[];code=None
    for line in trace.splitlines():
        words=line.split()
        if line.startswith('$scope'):scope.append(words[2])
        elif line.startswith('$upscope'):scope.pop()
        elif line.startswith('$var') and scope==['rtl_engine_seq_miter'] and words[4]=='instr_rdata_i':code=words[3]
    assert code
    import re
    changed=re.sub(r'(?m)^b[01]+ '+re.escape(code)+r'$', 'b'+'x'*32+' '+code,trace)
    assert changed!=trace;path=tmp_path/'unknown.vcd';path.write_text(changed)
    with pytest.raises(ValueError,match='Unknown primary inputs'):
        trace_samples(path,result['preparation']['reference']['ports'],result['proof_context'])


@pytest.mark.parametrize('name',['gold.v','miter.sv'])
def test_real_native_src_change_cannot_replace_first_hash(real_event,tmp_path,name):
    result,_,_=real_event
    proof=result['trials'][0]['reachability'];root=Path(result['directory'])
    mapped={}
    for path,digest in proof['input_sha256'].items():
        destination=tmp_path/Path(path).relative_to(root);destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,destination);mapped[str(destination)]=digest
    relocated={**proof,'input_sha256':mapped}
    src=tmp_path/proof['command'][2]/'src'/name;src.write_text(src.read_text()+'\n// Changed native input after cover\n')
    # Even replacing the native-copy digest in a returned record must fail:
    # the preserved original model/miter digest remains authoritative.
    relocated['input_sha256'][str(src)]=sha256(src)
    with pytest.raises(ValueError,match='First native'):
        profile.formal_inputs(relocated,tmp_path)

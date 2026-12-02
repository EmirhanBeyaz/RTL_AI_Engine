"""Observed progress, invariant assumptions and complete output coverage."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from rtl_engine.proof_diagnostics import (assumption_record, output_cones, projected_context,
                                          proof_progress, summarize_obligations)
from rtl_engine.sequential_runner import build_miter
from scripts.cv32e40p_sleep_profile import load_profile
from rtl_engine.eda_runner import PROJECT


def row(name, status='PASS'):
    return {'output': name, 'status': status, 'formal': {'status': status,
            'basecase_passed': True, 'induction_passed': True, 'artifact_binding': {'status':'PASS'}}}


def test_partial_success_cannot_be_reported_as_complete_equivalence():
    r = summarize_obligations(['a','b'], [row('a')])
    assert r['status']=='UNKNOWN' and r['unresolved_outputs']==['b'] and not r['all_obligations_proven']
    assert r['full_core_acceptance']=='NOT_RUN' and not r['affects_parent_acceptance']


@pytest.mark.parametrize('status', ['TIMEOUT','UNKNOWN','ERROR'])
def test_unfinished_or_errored_output_remains_unresolved(status):
    r = summarize_obligations(['a','b'], [row('a'),row('b',status)])
    assert r['status']==status and r['proven_outputs']==['a'] and r['unresolved_outputs']==['b']


def test_complete_conjunction_requires_every_native_induction():
    assert summarize_obligations(['a','b'], [row('a'),row('b')])['all_obligations_proven']
    broken=row('a');broken['formal']['induction_passed']=False
    with pytest.raises(ValueError,match='induction'):summarize_obligations(['a'],[broken])


def test_unreplayed_native_failure_is_not_a_functional_failure():
    broken=row('a','FAIL')
    with pytest.raises(ValueError,match='replay'):summarize_obligations(['a'],[broken])
    broken['counterexample_replay']={'status':'PASS'}
    assert summarize_obligations(['a'],[broken])['status']=='FAIL'


@pytest.mark.parametrize('names', [['a','a'],['other']])
def test_duplicate_and_unknown_obligations_are_rejected(names):
    with pytest.raises(ValueError):summarize_obligations(['a'],[row(n) for n in names])


@pytest.mark.parametrize('outputs', [[],['missing'],['clk_gated_o','clk_gated_o'],'clk_gated_o'])
def test_unsupported_output_projection_is_rejected(outputs):
    cfg,_,_=load_profile(PROJECT/'configs/cv32e40p_sleep_pilot.json')
    with pytest.raises(ValueError):projected_context(cfg.proof_context,outputs)


def test_projection_changes_only_assertions_not_clock_reset_or_environment():
    cfg,_,_=load_profile(PROJECT/'configs/cv32e40p_sleep_pilot.json')
    # Complete physical ports are not needed to inspect assertion/assumption text.
    ports={n:{'direction':'input','width':1} for n in ['clk_i','rst_ni','scan_cg_en_i','fetch_enable_i','core_busy_i','wake_from_sleep_i',*cfg.proof_context['environment']['constant_inputs']]}
    ports.update({n:{'direction':'output','width':1} for n in cfg.proof_context['comparison']['outputs']})
    original=deepcopy(cfg.proof_context);selected=original['comparison']['outputs'][:1]
    projected=projected_context(original,selected)
    full=build_miter(ports,original);single=build_miter(ports,projected)
    assert assumption_record(full)==assumption_record(single)
    assert single.count('assert(')==1 and full.count('assert(')==3
    assert cfg.proof_context==original


@pytest.mark.parametrize('complete', [False,True])
def test_checking_step_is_not_a_completed_query(tmp_path,complete):
    folder=tmp_path/'engine_0';folder.mkdir()
    (folder/'logfile_basecase.txt').write_text('##   0:00:03  Checking assertions in step 23..\n'+('##   0:00:04  Status: passed\n' if complete else ''))
    (folder/'logfile_induction.txt').write_text('##   0:00:01  Trying induction in step 24..\n##   0:00:08  Trying induction in step 14..\n')
    result={'status':'TIMEOUT','duration_seconds':60.1,'resources':{'status':'UNAVAILABLE'}}
    p=proof_progress(result,tmp_path,24)
    assert p['native_status']=='TIMEOUT' and p['basecase_last_reported_assertion_step']==23
    assert p['basecase_verified_prefix_steps']==(24 if complete else None)
    assert p['induction_attempted_steps']==[24,14] and not p['induction_passed']
    assert p['stage']==('induction' if complete else 'basecase_and_induction')
    assert p['memory_max_rss_kib'] is None and len(p['evidence_sha256'])==2


def test_missing_solver_logs_are_preparation_stage_not_solver_timeout_diagnosis(tmp_path):
    p=proof_progress({'status':'TIMEOUT'},tmp_path,24)
    assert p['stage']=='model_preparation' and p['basecase_verified_prefix_steps'] is None


def test_sequential_cone_follows_feedback_and_control_without_making_a_cut(tmp_path):
    module={'ports':{'clk':{'direction':'input','bits':[2]},'data':{'direction':'input','bits':[3]},
                     'out':{'direction':'output','bits':[4]},'other':{'direction':'output','bits':[3]}},
            'cells':{'state':{'type':'$dff','connections':{'CLK':[2],'D':[5],'Q':[4]},'port_directions':{'CLK':'input','D':'input','Q':'output'}},
                     'feedback':{'type':'$xor','connections':{'A':[3],'B':[4],'Y':[5]},'port_directions':{'A':'input','B':'input','Y':'output'}}}}
    p=tmp_path/'model.json';p.write_text(json.dumps({'modules':{'top':module}}));original=p.read_bytes()
    c=output_cones(p,'top',['out','other'])
    assert c['outputs']['out']['state_bits']==1 and c['outputs']['out']['cell_count']==2
    assert c['outputs']['out']['primary_input_bits']==2 and c['outputs']['other']['state_bits']==0
    assert p.read_bytes()==original


def test_exhausted_induction_is_distinct_from_timeout_and_reachable_failure(tmp_path):
    folder=tmp_path/'engine_0';folder.mkdir()
    (folder/'logfile_basecase.txt').write_text('Status: passed\n')
    (folder/'logfile_induction.txt').write_text('Temporal induction failed!\nStatus: failed\n')
    p=proof_progress({'status':'UNKNOWN'},tmp_path,24)
    assert p['induction_exhausted'] and p['native_status']=='UNKNOWN'
    assert p['diagnosis']=='induction_exhausted_without_reachable_basecase_counterexample'

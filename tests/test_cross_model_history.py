"""Real two-model observation proofs; inactive-latch guards and first seals."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.execution import save_json,sha256
from rtl_engine.cross_model_history import (build_cross_observations,prepare_cross_history,
    load_cross_history,cross_miter,prove_cross_history,verify_cross_phase)
from rtl_engine.native_preparation import _bridge_formal,_miter
from rtl_engine.postmap_verification import port_signature
from rtl_engine.proof_diagnostics import assumption_record
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.state_alignment import verify_state_alignment,STATE_PORT
from scripts.cv32e40p_sleep_profile import load_profile


def require_tools():
    if not all(shutil.which(t,path=tool_environment()['PATH']) for t in ('yosys','sby','bitwuzla')):
        pytest.skip('Real cross-model history tools unavailable')


@pytest.fixture(scope='module',params=['counter','sleep'])
def cross(request,tmp_path_factory):
    require_tools()
    config=(load_sequential_config(PROJECT/'configs/asynchronous_counter_validation.json') if request.param=='counter'
        else load_profile(PROJECT/'configs/cv32e40p_sleep_pilot.json')[0])
    config=replace(config,timeout_seconds=30);root=tmp_path_factory.mktemp('cross_'+request.param)
    runner=EDARunner(config,root);snapshot=create_snapshot(config.reference,root,'reference')
    prepared=runner.prepare_native_model(snapshot,relative='preparation')
    aligned=verify_state_alignment(runner,prepared,relative='alignment');assert aligned['status']=='PASS',aligned
    parent=dict(path=str(root/'alignment/result.json'),sha256=sha256(root/'alignment/result.json'))
    local=EDARunner(SimpleNamespace(**{**vars(config),'proof_context':aligned['proof_context']}),root)
    paired=prepare_cross_history(local,parent,relative='paired');plan=load_cross_history(paired)
    phases={g['id']:prove_cross_history(local,paired,g['id'],relative='groups/'+g['id']) for g in plan['groups']}
    phases['joint']=prove_cross_history(local,paired,'joint',relative='joint')
    cover=prove_cross_history(local,paired,'joint',relative='cover',mode='cover')
    return dict(runner=local,paired=paired,plan=plan,phases=phases,cover=cover,aligned=aligned)


def test_real_current_and_past_obligations_close_on_small_controls(cross):
    for name,phase in cross['phases'].items():
        assert phase['status']=='PASS',(name,phase)
        assert phase['proof']['basecase_passed'] and phase['proof']['induction_passed']
        assert verify_cross_phase(phase)['status']=='PASS'
        assert phase['source_equivalence']['status']==phase['normalization_equivalence']['status']=='NOT_RUN'
        assert phase['full_core_acceptance']=='NOT_RUN' and not phase['affects_parent_acceptance']
        assert not phase['optimization_success']
    assert cross['cover']['status']=='PASS'
    assert len(cross['cover']['proof']['cover_traces'])==2


def test_full_models_and_init_unchanged_by_observers(cross):
    plan=cross['plan'];parent=cross['aligned'];folder=Path(cross['paired']['path']).parent
    for role,oldpath in [('source',Path(parent['plan_path']).parent/'source.json'),('native',Path(parent['observed_model']['path']))]:
        d=json.loads((folder/(role+'.json')).read_text());m=d['modules'][plan['top']]
        for name in plan['event_observations']:del m['ports'][name];del m['netnames'][name]
        assert d==json.loads(oldpath.read_text())


def test_projection_and_joint_scopes_keep_environment_and_original_assertions(cross):
    plan=cross['plan'];base=_miter(plan['ports'],plan['proof_context'])
    for name,phase in cross['phases'].items():
        text=(Path(phase['first_binding']['path']).parent/'proof/miter.sv').read_text()
        assert text==cross_miter(plan,name)
        assert assumption_record(text)==assumption_record(base)
        assert 'assert($past(partition_gold) == $past(partition_gate))' in text
        assert not any('partition_' in line for line in text.splitlines() if 'assume(' in line)
        if name=='joint':
            for port in plan['proof_context']['comparison']['outputs']:
                assert f'if (__seq_ready) assert(__seq_gold_{port} == __seq_gate_{port});' in text
        else:assert phase['proof']['compared_outputs']==[]


@pytest.fixture(scope='module')
def cross_negative(cross):
    plan=cross['plan'];model=plan['model'];d=json.loads(Path(model['path']).read_text());m=d['modules'][model['top']]
    group=next(g for g in plan['groups'] if g['observations'][0]['role']=='ARST');port=group['observations'][0]['port']
    used=[b for c in m['cells'].values() for bits in c['connections'].values() for b in bits if type(b) is int]
    bit=max(used)+1;old=m['ports'][port]['bits'][0];m['ports'][port]['bits'][0]=bit;m['netnames'][port]['bits'][0]=bit
    m['cells']['cross_observer_fault']=dict(type='$not',parameters=dict(A_SIGNED='0',A_WIDTH='1',Y_WIDTH='1'),attributes={},
        port_directions=dict(A='input',Y='output'),connections=dict(A=[old],Y=[bit]))
    path=cross['runner'].directory/'fault.json';save_json(path,d)
    return prove_cross_history(cross['runner'],cross['paired'],group['id'],relative='negative',
        target_model=dict(path=str(path),sha256=sha256(path),top=model['top']))


def test_observer_fault_is_real_post_reset_native_fail_without_rtl_claim(cross_negative):
    p=cross_negative;assert p['status']=='FAIL',p
    assert p['witness']['status']=='PASS' and p['witness']['mismatches'][0]['step']>=8
    assert p['witness']['original_rtl_replay']=='NOT_RUN' and not p['witness']['functional_rtl_disproof']
    assert verify_cross_phase(p)['status']=='PASS'


@pytest.mark.parametrize('fault',['status','group','model','proof_metadata','evidence','scope','origin'])
def test_mutable_metadata_cannot_override_first_request_or_native_results(cross,fault):
    p=deepcopy(cross['phases']['data'])
    if fault=='status':p['status']='TIMEOUT'
    elif fault=='group':p['group_id']='joint'
    elif fault=='model':p['target_model']['sha256']='0'*64
    elif fault=='proof_metadata':p['proof']['compared_outputs']=['forged']
    elif fault=='scope':p['source_equivalence']['status']='PASS'
    elif fault=='origin':p['original_model']=False
    else:p['input_sha256']={}
    assert verify_cross_phase(p)['status']=='ERROR'


def test_old_directories_stale_plans_and_unknown_groups_rejected(cross):
    p=cross['phases']['joint'];seal=Path(p['first_binding']['path']);h=sha256(seal)
    with pytest.raises(FileExistsError):prove_cross_history(cross['runner'],cross['paired'],'joint',relative='joint')
    assert sha256(seal)==h
    bad=deepcopy(cross['paired']);bad['sha256']='0'*64
    with pytest.raises(ValueError):load_cross_history(bad)
    p=prove_cross_history(cross['runner'],cross['paired'],'absent',relative='absent')
    assert p['status']=='ERROR' and 'proof' not in p


@pytest.mark.parametrize('polarity',[0,1])
@pytest.mark.parametrize('fault',['closed','open','one_open'])
def test_actual_latch_data_guard_ignores_closed_difference_but_detects_open_difference(tmp_path,polarity,fault):
    require_tools();ctx=deepcopy(load_sequential_config(PROJECT/'configs/asynchronous_counter_validation.json').proof_context)
    ctx['environment']['constant_inputs']={};ctx['comparison']['outputs']=['q_o',STATE_PORT]
    r=EDARunner(SimpleNamespace(proof_context=ctx,depth=12,timeout_seconds=30),tmp_path)
    (tmp_path/'dut.sv').write_text('module dut(input clk_i,rst_ni,en_i,d_i,output reg q_o);always @* if ('+
        ('' if polarity else '!')+'en_i) q_o <= d_i;endmodule\n')
    (tmp_path/'generate.ys').write_text('read_verilog dut.sv\nproc\nopt_clean\nwrite_json raw.json\nclk2fflogic\nopt_clean\nwrite_json native.json\n')
    assert r.command(['yosys','-Q','-T','-s','generate.ys'],'generate.log')['status']=='PASS'
    raw=json.loads((tmp_path/'raw.json').read_text());native=json.loads((tmp_path/'native.json').read_text())
    for d in (raw,native):
        m=d['modules']['dut'];bits=m['ports']['q_o']['bits'][:]
        m['ports'][STATE_PORT]=dict(direction='output',bits=bits);m['netnames'][STATE_PORT]=dict(hide_name=0,bits=bits,attributes={})
    plan=build_cross_observations(raw,native,'dut');source=plan.pop('source');target=plan.pop('native')
    m=target['modules']['dut'];port=plan['groups'][-1]['observations'][0]['port'];old=m['ports'][port]['bits'][0]
    en=m['ports']['en_i']['bits'][0];used=[b for c in m['cells'].values() for bs in c['connections'].values() for b in bs if type(b) is int];bit=max(used)+1
    invert=(polarity==1) if fault=='closed' else (polarity==0)
    toggle=en
    if invert:
        toggle=bit;bit+=1;m['cells']['invert_toggle']=dict(type='$not',parameters=dict(A_SIGNED='0',A_WIDTH='1',Y_WIDTH='1'),attributes={},port_directions=dict(A='input',Y='output'),connections=dict(A=[en],Y=[toggle]))
    m['cells']['observer_toggle']=dict(type='$xor',parameters=dict(A_SIGNED='0',B_SIGNED='0',A_WIDTH='1',B_WIDTH='1',Y_WIDTH='1'),attributes={},port_directions=dict(A='input',B='input',Y='output'),connections=dict(A=[old],B=[toggle],Y=[bit]))
    m['ports'][port]['bits']=[bit];m['netnames'][port]['bits']=[bit]
    if fault=='one_open':
        bit+=1;en_port=plan['groups'][-1]['observations'][0]['guard']['enable']
        m['cells']['wrong_enable_observer']=dict(type='$not',parameters=dict(A_SIGNED='0',A_WIDTH='1',Y_WIDTH='1'),attributes={},
            port_directions=dict(A='input',Y='output'),connections=dict(A=[en],Y=[bit]))
        m['ports'][en_port]['bits']=[bit];m['netnames'][en_port]['bits']=[bit]
    save_json(tmp_path/'source.json',source);save_json(tmp_path/'target.json',target)
    (tmp_path/'export.ys').write_text('read_json source.json\nrename dut gold_dut\nwrite_verilog -noattr source.v\n')
    assert r.command(['yosys','-Q','-T','-s','export.ys'],'export.log')['status']=='PASS'
    plan.update(ports=port_signature(source['modules']['dut']),proof_context=ctx)
    local=EDARunner(SimpleNamespace(**{**vars(r.config),'proof_context':{**ctx,'comparison':{**ctx['comparison'],'outputs':[]}}}),tmp_path)
    proof=_bridge_formal(local,dict(processed_verilog=str(tmp_path/'source.v'),artifact_sha256={str(tmp_path/'source.v'):sha256(tmp_path/'source.v')}),
        dict(path=str(tmp_path/'target.json'),sha256=sha256(tmp_path/'target.json'),top='dut'),plan['ports'],'prove',tmp_path/'proof',
        miter_extension=lambda text,ports:cross_miter(plan,'data'))
    assert proof['status']==('PASS' if fault=='closed' else 'FAIL'),proof

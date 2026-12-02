"""Real conditional proofs and rejection of changed antecedents/evidence."""
from copy import deepcopy
import json
from pathlib import Path
import shutil

import pytest

from rtl_engine.eda_runner import PROJECT, tool_environment
from rtl_engine.execution import sha256
from rtl_engine.native_preparation import _miter
from rtl_engine.proof_diagnostics import assumption_record
from rtl_engine.state_implications import (role_dependencies, role_implication_miter,
    verify_role_proof, COVER_NAMES)
from scripts.run_cv32e40p_role_implications import run


def small_source():
    def ff(q,d):
        return dict(type='$adff',parameters={},port_directions={'Q':'output','D':'input','CLK':'input','ARST':'input'},
                    connections=dict(Q=q,D=d,CLK=[3],ARST=[4]))
    cells=dict(a=ff([10,11],[20,21]),b=ff([12,13],[2,2]))
    cells['mux']=dict(type='$mux',parameters={},port_directions={'A':'input','B':'input','S':'input','Y':'output'},
                      connections=dict(A=[10,11],B=[2,12],S=[5],Y=[20,21]))
    source=dict(modules={'top':dict(ports={'x':dict(direction='input',bits=[2,3,4,5])},cells=cells)})
    plan=dict(top='top',cells=[dict(cell='a'),dict(cell='b')],mapping=[dict(cell=c,source_bit=b) for c,bs in [('a',[10,11]),('b',[12,13])] for b in bs])
    return source,plan


def test_fanin_stops_at_real_source_q_and_is_specific_to_one_role():
    source,plan=small_source()
    assert role_dependencies(source,plan,'a','D')==dict(indices=[0,1,2],cells=['a','b'],unknown_literals=False)
    assert role_dependencies(source,plan,'a','CLK')==dict(indices=[],cells=[],unknown_literals=False)


@pytest.mark.parametrize('fault',['role','cell','undriven','multiple','duplicate_q'])
def test_invalid_role_or_driver_inventory_is_rejected(fault):
    source,plan=small_source();cell,role='a','D'
    if fault=='role':role='Q'
    elif fault=='cell':cell='absent'
    elif fault=='undriven':source['modules']['top']['cells'].pop('mux')
    elif fault=='multiple':source['modules']['top']['cells']['duplicate']=deepcopy(source['modules']['top']['cells']['mux'])
    else:plan['mapping'][1]['source_bit']=10
    with pytest.raises(ValueError):role_dependencies(source,plan,cell,role)


def test_unknown_literal_is_recorded_without_becoming_a_known_zero():
    source,plan=small_source();source['modules']['top']['cells']['mux']['connections']['B'][0]='x'
    assert role_dependencies(source,plan,'a','D')['unknown_literals']
    assert source['modules']['top']['cells']['mux']['connections']['B'][0]=='x'


def test_wide_primitive_keeps_every_input_dependency():
    source,plan=small_source();cells=source['modules']['top']['cells'];cells.pop('mux')
    cells['reduce']=dict(type='$reduce_or',parameters={},port_directions={'A':'input','Y':'output'},connections=dict(A=[10,11,12,13],Y=[20]))
    cells['wire']=dict(type='$pos',parameters={},port_directions={'A':'input','Y':'output'},connections=dict(A=[2],Y=[21]))
    assert role_dependencies(source,plan,'a','D')['indices']==[0,1,2,3]


@pytest.fixture(scope='module')
def real_pilot():
    if not all(shutil.which(t,path=tool_environment()['PATH']) for t in ('yosys','sby','bitwuzla')):
        pytest.skip('Actual native formal tools required')
    return run(PROJECT/'artifacts/transition_closure/tests')


def test_real_role_proofs_and_active_zero_nonzero_covers(real_pilot):
    r=real_pilot;assert r['status']=='PASS',r
    assert r['CG_C']=='PARTIAL' and r['state_equivalence_bits']==0 and not r['antecedents_closed']
    assert r['source_equivalence']==r['full_core_acceptance']=='NOT_RUN'
    for name,target in r['targets'].items():
        proof=target['proof'];assert proof['basecase_passed'] and proof['induction_passed']
        assert set(target['cover']['reached_covers'])==set(COVER_NAMES)
        assert target['proof_binding']['status']==target['cover_binding']['status']=='PASS'
        deps=target['obligation']['dependencies']
        assert len(deps['indices'])==(83 if name=='latch_data' else 1)
        assert len(deps['cells'])==(9 if name=='latch_data' else 1)


def test_conditional_miter_adds_no_internal_assumption_or_full_state_comparison(real_pilot):
    for t in real_pilot['targets'].values():
        proof=t['proof'];folder=Path(proof['input_binding']['path']).parent
        text=(folder/'miter.sv').read_text()
        assert assumption_record(text)==assumption_record(_miter(proof['models']['gold']['ports'],proof['proof_context']))
        assert 'wire role_active = __seq_ready &&' in text
        assert 'assume(role_' not in text
        assert 'if (__seq_ready) assert(__seq_gold_rtl_alignment_state_o' not in text


def test_real_fault_is_a_known_conditional_observation_witness(real_pilot):
    for t in real_pilot['targets'].values():
        assert t['negative']['status']=='FAIL'
        w=t['negative_binding']['witness'];assert w['status']=='PASS' and w['mismatches']
        assert w['original_rtl_replay']=='NOT_RUN' and not w['functional_rtl_disproof']


@pytest.mark.parametrize('fault',['indices','guard','target','closed','scope'])
def test_changed_proposition_cannot_reuse_a_bound_proof(real_pilot,fault):
    o=deepcopy(real_pilot['targets']['latch_data']['obligation'])
    if fault=='indices':o['dependencies']['indices']=[]
    elif fault=='guard':o['observation']['guard']=None
    elif fault=='target':o['observation']['port']='fetch_enable_i'
    elif fault=='closed':o['antecedents_closed']=True
    else:o['full_core_acceptance']='PASS'
    with pytest.raises(ValueError):role_implication_miter(o)


@pytest.mark.parametrize('fault',['verdict','induction','evidence','source_scope'])
def test_changed_native_metadata_is_rejected(real_pilot,fault):
    t=real_pilot['targets']['latch_data'];proof=deepcopy(t['proof'])
    if fault=='verdict':proof['status']='FAIL'
    elif fault=='induction':proof['induction_passed']=False
    elif fault=='evidence':proof['evidence_sha256']={}
    else:proof['source_equivalence']={'status':'PASS'}
    folder=Path(real_pilot['directory'])
    models={r:dict(path=str(folder/'models'/(r+'.json')),sha256=sha256(folder/'models'/(r+'.json')),top=r+'_dut') for r in ('gold','gate')}
    assert verify_role_proof(t['obligation'],models,proof)['status']=='ERROR'


@pytest.mark.parametrize('fault',['empty','path','duplicate'])
def test_invalid_pilot_target_list_is_rejected_before_tools(tmp_path,fault):
    p=json.loads((PROJECT/'configs/cv32e40p_role_implications.json').read_text())
    if fault=='empty':p['targets']=[]
    elif fault=='path':p['targets'][0]['name']='../outside'
    else:p['targets'].append(deepcopy(p['targets'][0]))
    path=tmp_path/'profile.json';path.write_text(json.dumps(p))
    with pytest.raises(ValueError,match='Invalid pilot'):run(tmp_path/'runs',path)

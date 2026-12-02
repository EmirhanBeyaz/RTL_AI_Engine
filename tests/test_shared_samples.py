"""Shared-input sampler proofs are scoped, immutable and independent of names."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from rtl_engine.eda_runner import EDARunner, tool_environment
from rtl_engine.execution import save_json, sha256
from rtl_engine.shared_samples import PREFIX, build_projection, prepare_projection, load_projection
from rtl_engine.sequential_results import classify_sby


def cell(kind, con, directions, **params):
    return dict(type=kind, connections=con, port_directions=directions, parameters=params, attributes={})


def toy():
    def dut(base):
        return dict(attributes={}, ports=dict(x=dict(direction='input',bits=[base]),
            out=dict(direction='output',bits=[base+1])), netnames={}, cells=dict(
            f=cell('$ff',dict(D=[base],Q=[base+1]),dict(D='input',Q='output'),WIDTH='1')))
    modules=dict(left=dut(10), right=dut(30))
    modules['harness']=dict(attributes=dict(top='1'), ports=dict(
        incoming=dict(direction='input',bits=[2]), other=dict(direction='input',bits=[3])),
        netnames={},cells=dict(
            ref=cell('left',dict(x=[2],out=[4]),dict(x='input',out='output')),
            cand=cell('right',dict(x=[2],out=[5]),dict(x='input',out='output')),
            old_property=cell('$assert',dict(A=['0'],EN=['1']),dict(A='input',EN='input')),
            environment=cell('$assume',dict(A=['1'],EN=['1']),dict(A='input',EN='input'))))
    return dict(modules=modules)


def test_mapping_uses_actual_parent_connectivity_and_preserves_dut_state():
    d=toy();frozen=deepcopy(d);observed,plan=build_projection(d,'harness',['ref','cand'])
    assert d==frozen and plan['comparisons']==1
    for name in ('left','right'):
        assert observed['modules'][name]['cells']==d['modules'][name]['cells']
    root=observed['modules']['harness']
    assert root['cells']['environment']==d['modules']['harness']['cells']['environment']
    assert set(plan['removed_properties'])=={'old_property'}
    assert plan['affects_parent_acceptance'] is False
    assert plan['source_equivalence']==plan['full_core_acceptance']=='NOT_RUN'
    assert plan['state_equivalence_bits']==0


def test_different_primary_wires_are_never_matched_by_child_port_name():
    d=toy();d['modules']['harness']['cells']['cand']['connections']['x']=[3]
    with pytest.raises(ValueError,match='No shared'):build_projection(d,'harness',['ref','cand'])


def test_child_wires_not_connected_to_primary_inputs_are_not_proof_premises():
    d=toy()
    for name in ('ref','cand'):d['modules']['harness']['cells'][name]['connections']['x']=[99]
    with pytest.raises(ValueError,match='No shared'):build_projection(d,'harness',['ref','cand'])


def test_independent_dut_init_values_are_preserved():
    d=toy()
    for name,base,initial in [('left',10,'0'),('right',30,'1')]:
        d['modules'][name]['netnames']['q']=dict(hide_name=0,bits=[base+1],attributes=dict(init=initial))
    observed,_=build_projection(d,'harness',['ref','cand'])
    for name in ('left','right'):assert observed['modules'][name]['netnames']['q']==d['modules'][name]['netnames']['q']


def test_not_input_samples_match_without_name_or_width_guesses():
    d=toy()
    for name,base in [('left',10),('right',30)]:
        m=d['modules'][name];m['cells']['inv']=cell('$not',dict(A=[base],Y=[base+2]),
            dict(A='input',Y='output'),A_WIDTH='1',Y_WIDTH='1',A_SIGNED='0')
        m['cells']['f']['connections']['D']=[base+2]
    _,plan=build_projection(d,'harness',['ref','cand'])
    assert plan['groups'][0]['expression']==['not',2]


@pytest.mark.parametrize('fault',['instances','namespace','hierarchy','clocked_state','width','driven_input','multiple_drivers'])
def test_unsupported_or_ambiguous_inputs_are_rejected(fault):
    d=toy();instances=['ref','cand'];m=d['modules']['left']
    if fault=='instances':instances=['ref','ref']
    elif fault=='namespace':m['ports'][PREFIX+'collision']=dict(direction='output',bits=[11])
    elif fault=='hierarchy':m['cells']['f']['type']='right'
    elif fault=='clocked_state':m['cells']['f']['type']='$dff'
    elif fault=='width':m['cells']['f']['parameters']['WIDTH']='10'
    elif fault=='driven_input':m['cells']['f']['connections']['Q']=[10]
    else:m['cells']['duplicate']=deepcopy(m['cells']['f'])
    with pytest.raises(ValueError):build_projection(d,'harness',instances)


def test_first_seal_detects_projection_plan_or_input_changes(tmp_path):
    p=tmp_path/'source.json';save_json(p,toy());model=dict(path=str(p),sha256=sha256(p))
    receipt=prepare_projection(model,'harness',['ref','cand'],tmp_path/'bound')
    plan=load_projection(receipt)
    private=Path(plan['input_model']['path']);private.write_text('{}')
    with pytest.raises(ValueError,match='input_model'):load_projection(receipt)
    with pytest.raises(FileExistsError):prepare_projection(model,'harness',['ref','cand'],tmp_path/'bound')


def test_forged_acceptance_metadata_rejected_even_with_new_plan_hash(tmp_path):
    p=tmp_path/'source.json';save_json(p,toy());receipt=prepare_projection(dict(path=str(p),sha256=sha256(p)),
        'harness',['ref','cand'],tmp_path/'bound')
    plan=load_projection(receipt);plan['full_core_acceptance']='PASS';save_json(Path(receipt['path']),plan)
    with pytest.raises(ValueError,match='derivation'):load_projection(dict(path=receipt['path'],sha256=sha256(Path(receipt['path']))))


@pytest.mark.parametrize('mode,negative,expected',[('prove',False,'PASS'),('cover',False,'PASS'),('prove',True,'FAIL')])
def test_real_sby_independent_initials_and_observer_failure(tmp_path,mode,negative,expected):
    if not all(shutil.which(t,path=tool_environment()['PATH']) for t in ('yosys','sby','bitwuzla')):
        pytest.skip('Real sampler proof tools unavailable')
    d=toy()
    for name,base,initial in [('left',10,'0'),('right',30,'1')]:
        d['modules'][name]['netnames']['q']=dict(hide_name=0,bits=[base+1],attributes=dict(init=initial))
    p=tmp_path/'source.json';save_json(p,d)
    receipt=prepare_projection(dict(path=str(p),sha256=sha256(p)),'harness',['ref','cand'],tmp_path/'bound',negative=negative)
    plan=load_projection(receipt);(tmp_path/'projection.json').write_bytes(Path(plan['projection']['path']).read_bytes())
    (tmp_path/'check.sby').write_text(f'[options]\nmode {mode}\ndepth 4\nmulticlock on\n[engines]\nsmtbmc bitwuzla\n[script]\nread_json projection.json\nprep -top harness\n[files]\nprojection.json\n')
    runner=EDARunner(SimpleNamespace(timeout_seconds=20),tmp_path)
    proc=runner.command(['sby','-d','check','check.sby'],'check.log')
    result=classify_sby(tmp_path/'check',proc['returncode'],mode=mode,timed_out=proc['status']=='TIMEOUT')
    assert result['status']==expected,result
    if mode=='prove' and not negative:assert result['basecase_passed'] and result['induction_passed']
    if negative:assert result['counterexamples']
    assert load_projection(receipt)==plan

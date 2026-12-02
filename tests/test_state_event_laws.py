"""Actual native proofs for reset/edge/hold/latch laws and evidence rejection."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import shutil
import re
from types import SimpleNamespace

import pytest

from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_preparation import _bridge_formal, _miter
from rtl_engine.proof_diagnostics import assumption_record
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.state_alignment import verify_state_alignment, alignment_miter
from rtl_engine.state_event_laws import (build_event_observations, observe_event_laws,
    load_event_plan, event_miter, event_cover_names, verify_event_bank, event_strengthener, read_reset_witness)
from scripts.cv32e40p_sleep_profile import load_profile


def require_tools():
    if not all(shutil.which(t, path=tool_environment()['PATH']) for t in ('yosys', 'sby', 'bitwuzla')):
        pytest.skip('Real event-law tools unavailable')


@pytest.fixture(scope='module', params=['counter', 'sleep'])
def laws(request, tmp_path_factory):
    require_tools()
    config = (load_sequential_config(PROJECT / 'configs/asynchronous_counter_validation.json')
        if request.param == 'counter' else load_profile(PROJECT / 'configs/cv32e40p_sleep_pilot.json')[0])
    config = replace(config, timeout_seconds=30)
    root = tmp_path_factory.mktemp('event_' + request.param);runner = EDARunner(config, root)
    snapshot = create_snapshot(config.reference, root, 'reference')
    prepared = runner.prepare_native_model(snapshot, relative='preparation')
    aligned = verify_state_alignment(runner, prepared, relative='alignment')
    assert aligned['status'] == 'PASS', aligned
    receipt = observe_event_laws(dict(path=str(root / 'alignment/result.json'), sha256=sha256(root / 'alignment/result.json')), root / 'observations')
    plan = load_event_plan(receipt);specs = dict(gold=plan['observed'], gate=plan['observed'])
    proofs = {f: runner.verify_native_models(specs, 'prove', relative='laws/' + f, miter_builder=event_miter(plan, family=f))
              for f in plan['families']}
    cover = runner.verify_native_models(specs, 'cover', relative='cover', miter_builder=event_miter(plan), cover_names=event_cover_names(plan))
    return dict(runner=runner, aligned=aligned, receipt=receipt, plan=plan, proofs=proofs, cover=cover)


def test_real_event_families_have_base_induction_and_activation_covers(laws):
    assert laws['cover']['status'] == 'PASS', laws['cover']
    assert laws['cover']['reached_covers'] == event_cover_names(laws['plan'])
    for f, proof in laws['proofs'].items():
        assert proof['status'] == 'PASS', (f, proof)
        assert proof['basecase_passed'] and proof['induction_passed']
        text = (Path(proof['input_binding']['path']).parent / 'miter.sv').read_text()
        assert assumption_record(text)['statements'] == []
        assert 'gate_dut gate(' not in text
    assert verify_event_bank(laws['receipt'], laws['proofs']) == laws['plan']


def test_all_state_and_logic_init_are_preserved(laws):
    plan = laws['plan'];d = json.loads(Path(plan['observed']['path']).read_text());m = d['modules'][plan['top']]
    for port in plan['observations']:del m['ports'][port];del m['netnames'][port]
    assert d == json.loads(Path(plan['original']['path']).read_text())
    assert plan['state_bits'] == laws['aligned']['state_bits']


def test_assert_only_strengthening_keeps_every_state_and_physical_comparison(laws):
    h = laws;runner = h['runner'];p = h['aligned'];f = Path(p['plan_path']).parent
    ctx = p['proof_context']
    local = EDARunner(SimpleNamespace(top=runner.config.top, parameters=runner.config.parameters,
        frontend=runner.config.frontend, proof_context=ctx, depth=runner.config.depth, timeout_seconds=30), runner.directory)
    source = f / 'source.v';prepared = dict(processed_verilog=str(source), artifact_sha256={str(source):sha256(source)})
    strengthen = event_strengthener(h['receipt'], h['proofs'])
    extension = lambda text, ports: strengthen(alignment_miter(text, ports, ctx), ports)
    proof = _bridge_formal(local, prepared, h['plan']['observed'], p['ports'], 'prove', runner.directory/'strengthened', miter_extension=extension)
    assert proof['status'] == 'PASS', proof
    text = (runner.directory/'strengthened/miter.sv').read_text()
    assert assumption_record(text) == assumption_record(_miter(p['ports'], ctx))
    for port in ctx['comparison']['outputs']:
        assert f'if (__seq_ready) assert(__seq_gold_{port} == __seq_gate_{port});' in text
    assert proof['source_equivalence']['status'] == 'NOT_RUN'


@pytest.mark.parametrize('fault', ['missing','timeout','induction','family','model','evidence'])
def test_unproved_or_tampered_bank_is_rejected(laws, fault):
    proofs = deepcopy(laws['proofs']);f = next(iter(proofs))
    if fault == 'missing':proofs.pop(f)
    elif fault == 'timeout':proofs[f]['status'] = 'TIMEOUT'
    elif fault == 'induction':proofs[f]['induction_passed'] = False
    elif fault == 'family':proofs[f] = proofs['hold']
    elif fault == 'model':proofs[f]['native_copy_sources'] = {}
    else:proofs[f]['evidence_sha256'] = {}
    with pytest.raises(ValueError):event_strengthener(laws['receipt'], proofs)


def test_existing_plan_and_changed_metadata_are_rejected(laws, tmp_path):
    receipt = deepcopy(laws['receipt']);path = Path(receipt['path']);before = sha256(path)
    with pytest.raises(FileExistsError):observe_event_laws(laws['plan']['parent'],path.parent)
    assert sha256(path) == before
    receipt['sha256'] = '0'*64
    with pytest.raises(ValueError):load_event_plan(receipt)
    plan = deepcopy(laws['plan']);plan['cells'] = plan['cells'][:-1]
    path = tmp_path/'plan.json';save_json(path,plan)
    with pytest.raises(ValueError):load_event_plan(dict(path=str(path),sha256=sha256(path)))


@pytest.fixture(scope='module')
def negative_law(laws):
    h = laws;plan = h['plan'];d = json.loads(Path(plan['observed']['path']).read_text());m = d['modules'][plan['top']]
    row = next(r for r in plan['cells'] if r['type'] == '$adff');port = row['ports']['Q'];old = m['ports'][port]['bits'][0]
    bits = [b for c in m['cells'].values() for bs in c['connections'].values() for b in bs if type(b) is int]
    bit = max(bits)+1;m['ports'][port]['bits'][0] = bit;m['netnames'][port]['bits'][0] = bit
    m['cells']['event_observer_fault'] = dict(type='$not', parameters=dict(A_SIGNED='0',A_WIDTH='1',Y_WIDTH='1'),
        attributes={},port_directions=dict(A='input',Y='output'),connections=dict(A=[old],Y=[bit]))
    path = h['runner'].directory/'fault.json';save_json(path,d);spec=dict(path=str(path),sha256=sha256(path),top=plan['top'])
    proof = h['runner'].verify_native_models(dict(gold=spec,gate=spec),'prove',relative='negative',miter_builder=event_miter(plan,family='reset'))
    return dict(proof=proof,row=row)


def test_real_inverted_q_observer_breaks_native_reset_law(negative_law):
    proof=negative_law['proof'];row=negative_law['row']
    assert proof['status'] == 'FAIL' and proof['counterexamples'],proof
    assert proof['source_equivalence']['status'] == 'NOT_RUN'
    witness=read_reset_witness(proof['counterexamples'][0],row)
    assert witness['status']=='PASS' and not witness['functional_rtl_disproof'],witness
    assert witness['original_rtl_replay']=='NOT_RUN'


@pytest.mark.parametrize('fault',['unknown','partial','width','gap'])
def test_missing_or_unknown_native_witness_values_are_never_filled(negative_law,tmp_path,fault):
    row=negative_law['row'];text=Path(negative_law['proof']['counterexamples'][0]).read_text()
    name='e_'+row['ports']['Q'];match=re.search(r'\$var wire (\d+) (\S+) '+re.escape(name)+r' \$end',text)
    width,code=match.groups()
    if fault=='width':text=text.replace(match[0],match[0].replace('wire '+width+' ','wire '+str(int(width)+1)+' '))
    elif fault=='partial':text=re.sub(r'(?m)^b[01]+ '+re.escape(code)+r'\n','',text)
    elif fault=='unknown':text=re.sub(r'(?m)^b[01]+ '+re.escape(code)+r'$', 'b'+'x'*int(width)+' '+code,text,count=1)
    else:text=text.replace('b00000000000000000000000000000001 t','b00000000000000000000000000000011 t')
    path=tmp_path/'trace.vcd';path.write_text(text)
    assert read_reset_witness(path,row)['status']=='UNKNOWN'


def test_real_corrupted_data_sample_breaks_edge_law(laws):
    h=laws;plan=h['plan'];d=json.loads(Path(plan['observed']['path']).read_text());m=d['modules'][plan['top']]
    row=next(r for r in plan['cells'] if r['type']=='$adff' and any(
        c['type']=='$ff' and c['connections']['D']==m['ports'][r['ports']['D']]['bits'] for c in m['cells'].values()))
    cell=next(c for c in m['cells'].values() if c['type']=='$ff' and c['connections']['D']==m['ports'][row['ports']['D']]['bits'])
    cell['connections']['D'][0]='0'
    path=h['runner'].directory/'bad_sample.json';save_json(path,d);spec=dict(path=str(path),sha256=sha256(path),top=plan['top'])
    proof=h['runner'].verify_native_models(dict(gold=spec,gate=spec),'prove',relative='negative_sample',miter_builder=event_miter(plan,family='sample'))
    assert proof['status']=='FAIL' and proof['counterexamples'],proof
    assert proof['artifact_binding']['status']=='PASS' and proof['source_equivalence']['status']=='NOT_RUN'


@pytest.mark.parametrize('kind,cp,rp', [('dff',0,0),('dff',1,0),('adff',0,0),('adff',1,1),('latch',0,0),('latch',1,0)])
def test_real_primitive_polarities_and_nonzero_reset(tmp_path,kind,cp,rp):
    require_tools();r=EDARunner(SimpleNamespace(proof_context={'reset':{'kind':'synchronous'}},depth=6,timeout_seconds=20),tmp_path)
    statement=(f'always @({"posedge" if cp else "negedge"} clk) q <= d;' if kind=='dff' else
        f'always @({"posedge" if cp else "negedge"} clk or {"posedge" if rp else "negedge"} rst) if ({"rst" if rp else "!rst"}) q <= 2\'b10; else q <= d;' if kind=='adff' else
        f'always @* if ({"en" if cp else "!en"}) q <= d;')
    (tmp_path/'dut.sv').write_text('module dut(input clk,rst,en,input [1:0] d,output reg [1:0] q);'+statement+'endmodule\n')
    (tmp_path/'generate.ys').write_text('read_verilog -sv dut.sv\nproc\nopt_clean\nwrite_json raw.json\nclk2fflogic\nopt_clean\nwrite_json native.json\n')
    assert r.command(['yosys','-Q','-T','-s','generate.ys'],'generate.log')['status']=='PASS'
    raw=json.loads((tmp_path/'raw.json').read_text());native=json.loads((tmp_path/'native.json').read_text())
    plan=build_event_observations(raw,native,'dut');path=tmp_path/'observed.json';save_json(path,plan.pop('observed'))
    spec=dict(path=str(path),sha256=sha256(path),top='dut')
    proof=r.verify_native_models(dict(gold=spec,gate=spec),'prove',relative='proof',miter_builder=event_miter(plan))
    assert proof['status']=='PASS',proof
    cover=r.verify_native_models(dict(gold=spec,gate=spec),'cover',relative='cover',miter_builder=event_miter(plan),cover_names=event_cover_names(plan))
    assert cover['status']=='PASS',cover


@pytest.mark.parametrize('fault',['missing','ambiguous','unknown','collision'])
def test_bad_aliases_and_reserved_ports_fail_closed(laws,fault):
    parent=laws['aligned'];raw=json.loads((Path(parent['plan_path']).parent/'source.json').read_text())
    native=json.loads(Path(parent['observed_model']['path']).read_text());top=parent['observed_model']['top'];a=raw['modules'][top];b=native['modules'][top]
    row=next(c for c in a['cells'].values() if c['type']=='$adff');bit=row['connections']['Q'][0]
    names=[(n,i) for n,v in a['netnames'].items() for i,x in enumerate(v['bits']) if x==bit]
    if fault=='collision':b['netnames']['rtl_state_event_collision']=dict(bits=[bit],attributes={})
    elif fault=='missing':
        for n,i in names:b['netnames'].pop(n,None)
    else:
        for n,i in names:b['netnames'][n]['bits'][i]='x' if fault=='unknown' else 99999
        if fault=='ambiguous':
            a['netnames']['conflict']=dict(bits=[bit],attributes={});b['netnames']['conflict']=dict(bits=[99998],attributes={})
    with pytest.raises(ValueError):build_event_observations(raw,native,top)

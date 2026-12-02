"""Actual Nangate45 mapping/STA, acceptance policy, and invalid-condition controls."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import shutil
import re

import pytest

from rtl_engine.configuration import load_config, source_set
from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.experiment_manager import evaluate
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.sequential_runner import evaluate_sequential
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.technology_measurement import delta, mapped_area
from rtl_engine.postmap_verification import verify_postmap,check_models


def manifest(tmp_path):
    path = tmp_path / 'experiment.json'
    data = json.loads((PROJECT/'configs/alu4_ppa_validation.json').read_text())
    data['reference'] = str((PROJECT/'configs'/data['reference']).resolve())
    for candidate in data['candidates']:
        candidate['path'] = str((PROJECT/'configs'/candidate['path']).resolve())
    technology = json.loads((PROJECT/'configs/technology/nangate45_typical.json').read_text())
    technology['liberty_path'] = str(PROJECT/'.tools/nangate45/NangateOpenCellLibrary_typical.lib')
    tech = tmp_path/'technology.json';tech.write_text(json.dumps(technology))
    sdc = tmp_path/'constraints.sdc';sdc.write_text((PROJECT/'configs/constraints/combinational_10ns.sdc').read_text())
    data['measurement'].update(technology=str(tech),sdc=str(sdc))
    path.write_text(json.dumps(data))
    return path,data,tech,sdc


EXPERIMENTS = ['alu4_ppa_validation', 'mux8_ppa_validation',
               'sequential_counter_ppa_validation', 'cv32e40p_popcnt_ppa_validation']


@pytest.fixture(scope='module')
def all_results(tmp_path_factory):
    env=tool_environment()
    if not all(shutil.which(t,path=env['PATH']) for t in ['yosys','eqy','sta','verilator','sby','bitwuzla','iverilog','vvp']):
        pytest.skip('Real technology mapping/STA/proof tools unavailable')
    results = {}
    for name in EXPERIMENTS:
        folder=tmp_path_factory.mktemp('technology_real')
        path=PROJECT/'configs'/f'{name}.json'
        sequential=name.startswith('sequential_')
        config=(load_sequential_config if sequential else load_config)(path)
        store=ExperimentStore(folder/'experiments.sqlite3')
        result=(evaluate_sequential if sequential else evaluate)(config,store,folder/'runs',env=env)
        results[name] = result,config,store
    return results


@pytest.fixture(scope='module', params=EXPERIMENTS)
def real_result(request, all_results):
    return all_results[request.param]


def test_actual_mapping_sta_and_formal_gate(real_result):
    result,config,store=real_result
    assert result['status']=='PASS',result.get('reason',result['trials'])
    assert result['schema_version']==6 and result['measurement_inputs_unchanged'] and result['sources_unchanged']
    reference,positive,negative=result['trials']
    for trial in [reference,positive]:
        measured=trial['technology_measurement']
        assert measured['status']=='PASS' and measured['feasible']
        assert measured['postmap_verification']['status']=='PASS' and measured['postmap_verification']['inputs_unchanged']
        assert measured['artifact_binding']['status']=='PASS'
        assert measured['metrics']['standard_cell_area_um2']>0
        assert measured['metrics']['delay_ns']>0 and measured['metrics']['worst_slack_ns']>=0
        assert measured['timing']['metrics']['constrained_endpoint_count']>0
        assert measured['timing']['metrics']['setup_path_count']==len(measured['timing']['metrics']['setup_paths'])
        for phase in ('mapping','timing'):
            assert measured[phase]['returncode']==0
            assert measured[phase]['resources']['max_rss_kib']>0
    assert positive['equivalence']['status']=='PASS'
    assert negative['equivalence']['status']=='FAIL' and not negative['eligible']
    assert negative['technology_measurement']['status']=='SKIPPED'
    assert not (Path(result['run_directory'])/'trials'/negative['name']/'technology').exists()
    assert store.get(result['run_id'])['measurement_context']==result['measurement_context']
    assert store.compare(result['run_id'],result['run_id'])['area_delta_um2']==0
    if config.name=='alu4_ppa_validation':
        assert result['optimization_success'] and result['best']['name']=='shared_arithmetic'
        assert positive['measurement_delta']['standard_cell_area_um2_change_percent']<0
    if config.name=='sequential_counter_ppa_validation':
        assert reference['technology_measurement']['metrics']['cells_by_type']['DFF_X1']==4
        assert positive['technology_measurement']['metrics']['standard_cell_area_um2']>reference['technology_measurement']['metrics']['standard_cell_area_um2']
        assert result['best']['name']=='reference' and not result['optimization_success']


def test_unsupported_mapped_cell_is_rejected_even_with_successful_statistics(real_result):
    result,config,_=real_result
    directory=Path(result['run_directory'])/'trials/reference/technology'
    design=json.loads((directory/'netlist.json').read_text())
    statistics=json.loads((directory/'stat.json').read_text())
    next(iter(design['modules'][config.top]['cells'].values()))['type']='NO_MODEL_X1'
    with pytest.raises(ValueError,match='Unsupported/unmapped'):
        mapped_area(design,statistics,config.top,config.measurement.liberty_data)


@pytest.mark.parametrize('missing',['liberty','sdc'])
def test_missing_technology_input_cannot_start_experiment(tmp_path,missing):
    path,data,tech,sdc=manifest(tmp_path)
    if missing=='sdc':sdc.unlink()
    else:
        metadata=json.loads(tech.read_text());metadata['liberty_path']=str(tmp_path/'absent.lib');tech.write_text(json.dumps(metadata))
    with pytest.raises(ValueError,match='missing'):
        load_config(path)


@pytest.mark.parametrize('case',['invalid_sdc','unconstrained'])
def test_actual_sta_rejects_invalid_or_unconstrained_sdc(tmp_path,case):
    path,data,_,sdc=manifest(tmp_path)
    data['candidates']=data['candidates'][:1];path.write_text(json.dumps(data))
    sdc.write_text('create_clock -name virtual_io -period '+('invalid' if case=='invalid_sdc' else '10.0')+'\n')
    config=load_config(path)
    result=evaluate(config,ExperimentStore(tmp_path/'db.sqlite3'),tmp_path/'runs')
    reference=result['trials'][0]['technology_measurement']
    assert result['status']=='ERROR' and not result['optimization_success']
    assert reference['status']=='ERROR' and reference['timing']['status']=='ERROR'
    assert 'PPA_ERROR' in Path(reference['timing']['log']).read_text()


@pytest.mark.parametrize('case',['mapping_failure','no_paths'])
def test_real_backend_failure_has_no_valid_timing_metric(tmp_path,case):
    config=load_config(PROJECT/'configs/alu4_ppa_validation.json')
    text=('module broken(input a, output y); missing_cell u(.a(a),.y(y)); endmodule\n' if case=='mapping_failure'
          else 'module broken(input a, output y); assign y=1\'b0; endmodule\n')
    (tmp_path/'broken.sv').write_text(text)
    sources=source_set({'root':'.','files':['broken.sv']},tmp_path)
    config=replace(config,top='broken')
    directory=tmp_path/'run';directory.mkdir()
    snapshot=create_snapshot(sources,directory,'reference')
    measured=EDARunner(config,directory).measure_technology('reference',snapshot,{'a':{'direction':'input','width':1},'y':{'direction':'output','width':1}})
    assert measured['status']=='ERROR' and not measured['feasible'] and 'metrics' not in measured
    if case=='mapping_failure':
        assert measured['mapping']['status']=='ERROR' and measured['timing']['status']=='SKIPPED'
    else:
        assert measured['mapping']['status']=='PASS'
        assert 'No constrained' in Path(measured['timing']['log']).read_text()


def test_mismatched_measurement_context_is_not_comparable(real_result):
    result,_,_=real_result
    reference=result['trials'][0]['technology_measurement']
    candidate=deepcopy(result['trials'][1]['technology_measurement']);candidate['context_sha256']='different_corner'
    with pytest.raises(ValueError,match='Incompatible'):
        delta(reference,candidate)


def test_real_valid_measurement_outside_objective_keeps_reference(tmp_path):
    path,data,_,_=manifest(tmp_path)
    data['measurement']['objective']['max_delay_ns']=0.0001
    data['candidates']=data['candidates'][:1];path.write_text(json.dumps(data))
    result=evaluate(load_config(path),ExperimentStore(tmp_path/'db.sqlite3'),tmp_path/'runs')
    assert result['status']=='PASS' and not result['optimization_success']
    assert result['best']['name']=='reference' and not result['best']['feasible']
    candidate=result['trials'][1]
    assert candidate['equivalence']['status']=='PASS' and candidate['technology_measurement']['status']=='PASS'
    assert not candidate['eligible'] and not candidate['technology_measurement']['feasible']


def test_changed_sdc_conditions_are_rejected_by_history_comparison(tmp_path,all_results):
    old,_,store=all_results['alu4_ppa_validation']
    path,data,_,sdc=manifest(tmp_path)
    data['candidates']=data['candidates'][:1]
    data['measurement']['clock']['period_ns']=11.0
    sdc.write_text(sdc.read_text().replace('-period 10.0','-period 11.0'));path.write_text(json.dumps(data))
    new=evaluate(load_config(path),store,tmp_path/'runs')
    assert new['status']=='PASS'
    with pytest.raises(ValueError,match='Incompatible'):
        store.compare(old['run_id'],new['run_id'])


def isolated_mapped_input(tmp_path,all_results,job):
    result,config,_=all_results[job]
    assert result['status']=='PASS'
    directory=tmp_path/'run';directory.mkdir()
    snapshot=create_snapshot(config.reference,directory,'reference')
    runner=EDARunner(config,directory)
    backend=runner.technology_backend()
    relative='trials/reference/technology'
    target=directory/relative;target.mkdir(parents=True)
    original=Path(result['run_directory'])/relative
    for name in ('netlist.v','netlist.json','stat.json'):
        shutil.copyfile(original/name,target/name)
    return runner,backend,snapshot,result['trials'][0]['analysis']['ports'],relative


def corrupt_mux(path):
    text=path.read_text()
    assert text.count('.A(a[0])')==1 and text.count('.B(b[0])')==1
    path.write_text(text.replace('.A(a[0])','.A(b[0])').replace('.B(b[0])','.B(a[0])'))


@pytest.mark.parametrize('kind',['combinational','sequential'])
def test_real_postmap_corruption_has_counterexample_and_original_mapped_replay(tmp_path,all_results,kind):
    job='mux8_ppa_validation' if kind=='combinational' else 'sequential_counter_ppa_validation'
    runner,_,snapshot,ports,relative=isolated_mapped_input(tmp_path,all_results,job)
    netlist=runner.directory/relative/'netlist.v'
    if kind=='combinational':corrupt_mux(netlist)
    else:
        text=netlist.read_text();match=re.search(r'DFF_X1\s+\S+\s*\([^;]*?\.D\(([^)]*)\)',text,re.S)
        assert match is not None
        netlist.write_text(text[:match.start(1)]+"1'b0"+text[match.end(1):])
    result=verify_postmap(runner,'reference',snapshot,ports,relative)
    assert result['representation_check']['status']=='PASS'
    assert result['model_coverage']['status']=='PASS'
    assert result['status']=='FAIL' and result['proof']['status']=='FAIL',result
    assert result['counterexample_replay']['status']=='PASS'
    assert result['inputs_unchanged']
    if kind=='sequential':
        assert result['proof']['basecase_passed'] is False
        assert result['counterexample_replay']['internal_state_forced'] is False
        assert result['counterexample_replay']['mismatches']
    else:assert result['counterexample_replay']['mismatched_outputs']==['y']


@pytest.mark.parametrize('case',['absent','blackbox'])
def test_used_functional_cell_must_have_a_complete_model(all_results,case):
    result,config,_=all_results['mux8_ppa_validation']
    folder=Path(result['run_directory'])/'trials/reference/technology/postmap'
    models=json.loads((folder/'models.json').read_text())
    design=json.loads((folder/'parsed_netlist.json').read_text())
    if case=='absent':del models['modules']['MUX2_X1']
    else:models['modules']['MUX2_X1']['attributes']['blackbox']='1'
    with pytest.raises(ValueError,match='Missing functional model'):
        check_models(design,config.top,models)


def test_actual_library_tristate_model_is_outside_binary_proof_scope(all_results):
    result,config,_=all_results['mux8_ppa_validation']
    folder=Path(result['run_directory'])/'trials/reference/technology/postmap'
    models=json.loads((folder/'models.json').read_text());design=json.loads((folder/'parsed_netlist.json').read_text())
    assert config.measurement.liberty_data['cells']['TINV_X1']['has_three_state']
    next(iter(design['modules'][config.top]['cells'].values()))['type']='TINV_X1'
    with pytest.raises(ValueError,match='Tri-state'):
        check_models(design,config.top,models,config.measurement.liberty_data)


def test_undefined_mapped_output_remains_unknown_without_valid_ppa(tmp_path):
    (tmp_path/'undefined.sv').write_text("module undefined_output(input a,output y); assign y=1'bx; endmodule\n")
    sources=source_set({'root':'.','files':['undefined.sv']},tmp_path)
    config=replace(load_config(PROJECT/'configs/alu4_ppa_validation.json'),top='undefined_output')
    directory=tmp_path/'run';directory.mkdir();snapshot=create_snapshot(sources,directory,'reference')
    measured=EDARunner(config,directory).measure_technology('reference',snapshot,{'a':{'direction':'input','width':1},'y':{'direction':'output','width':1}})
    assert measured['status']=='UNKNOWN' and measured['postmap_verification']['status']=='UNKNOWN'
    assert measured['timing']['status']=='SKIPPED' and 'metrics' not in measured and not measured['feasible']


@pytest.mark.parametrize('case',['ERROR','TIMEOUT'])
def test_real_postmap_tool_failure_or_timeout_cannot_produce_pass(tmp_path,all_results,case):
    runner,_,snapshot,ports,relative=isolated_mapped_input(tmp_path,all_results,'mux8_ppa_validation')
    if case=='ERROR':runner.env={'PATH':'/nonexistent'}
    else:runner.config=replace(runner.config,timeout_seconds=0.001)
    result=verify_postmap(runner,'reference',snapshot,ports,relative)
    assert result['status']==case and result['proof']['status']=='SKIPPED'
    assert result['representation_check']['status']==case


def test_failed_mapping_equivalence_blocks_sta_and_candidate_selection(tmp_path,monkeypatch):
    config=load_config(PROJECT/'configs/mux8_ppa_validation.json')
    original=EDARunner.command
    def execute(self,arguments,relative_log,*args,**kwargs):
        result=original(self,arguments,relative_log,*args,**kwargs)
        if arguments[-1]=='trials/bitmask/technology/mapping.ys' and result['status']=='PASS':
            corrupt_mux(self.directory/'trials/bitmask/technology/netlist.v')
        return result
    monkeypatch.setattr(EDARunner,'command',execute)
    result=evaluate(config,ExperimentStore(tmp_path/'db.sqlite3'),tmp_path/'runs')
    candidate=result['trials'][1];measured=candidate['technology_measurement']
    assert candidate['equivalence']['status']=='PASS'
    assert measured['postmap_verification']['status']=='FAIL' and measured['status']=='FAIL'
    assert measured['postmap_verification']['counterexample_replay']['status']=='PASS'
    assert measured['timing']['status']=='SKIPPED' and 'metrics' not in measured
    assert result['status']=='ERROR' and not candidate['eligible'] and not result['optimization_success']
    assert result['best']['name']=='reference'


@pytest.mark.parametrize('artifact',['netlist.v','postmap/models.v','postmap/proof.sby'])
def test_proven_measurement_artifacts_cannot_change_silently(tmp_path,all_results,artifact):
    runner,backend,snapshot,ports,relative=isolated_mapped_input(tmp_path,all_results,'mux8_ppa_validation')
    measured=backend.run('reference',snapshot,ports)
    assert measured['status']=='PASS' and backend.unchanged()
    path=runner.directory/relative/artifact
    path.write_text(path.read_text()+'\n')
    assert not backend.unchanged()


def test_proof_cannot_replace_the_original_mapping_fingerprint(tmp_path,all_results,monkeypatch):
    import rtl_engine.postmap_verification as verifier
    runner,backend,snapshot,ports,relative=isolated_mapped_input(tmp_path,all_results,'mux8_ppa_validation')
    original=verifier.verify_postmap
    def change_before_proof(runner,name,snapshot,ports,mapped_relative,**kwargs):
        path=runner.directory/mapped_relative/'netlist.v'
        path.write_text(path.read_text()+'\n')
        return original(runner,name,snapshot,ports,mapped_relative,**kwargs)
    monkeypatch.setattr(verifier,'verify_postmap',change_before_proof)
    measured=backend.run('reference',snapshot,ports)
    assert measured['postmap_verification']['status']=='PASS'  # same function, different bytes
    assert measured['artifact_binding']['status']=='ERROR' and measured['status']=='ERROR'
    assert measured['artifact_binding']['changed_inputs']
    assert measured['timing']['status']=='SKIPPED' and 'metrics' not in measured
    assert not backend.unchanged()

"""Real multi-configuration decoder proof/STA and core binding feasibility."""
import json
from pathlib import Path
import shutil

import pytest

from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import PROJECT,tool_environment
from rtl_engine.experiment_store import ExperimentStore
from scripts.run_cv32e40p_decoder import run_decoder_pilot,verify_proof_binding


@pytest.fixture(scope='module')
def real_pilot(tmp_path_factory):
    env=tool_environment()
    if not all(shutil.which(t,path=env['PATH']) for t in ['yosys','eqy','verilator','sta','sby','bitwuzla']):
        pytest.skip('Real decoder proof/STA/core tools unavailable')
    root=tmp_path_factory.mktemp('decoder_pilot')
    database=root/'experiments.sqlite3'
    result=run_decoder_pilot(PROJECT/'configs/cv32e40p_decoder_pilot.json',root/'runs',database,env=env)
    return result,ExperimentStore(database)


@pytest.mark.parametrize('index',[0,1,2])
def test_real_decoder_parameter_proofs_and_metrics(real_pilot,index):
    pilot,store=real_pilot
    assert pilot['status']=='PASS_WITH_WARNINGS',pilot.get('reason')
    record=pilot['block_runs'][index]
    result=store.get(record['run_id'])
    assert result['status']=='PASS' and result['schema_version']==6
    reference,positive,negative=result['trials']
    assert positive['equivalence']['status']=='PASS'
    assert negative['equivalence']['status']=='FAIL' and negative['counterexample_replay']['status']=='PASS'
    replay=negative['counterexample_replay']
    assert replay['input_vector_sources']=={'instr_i':'matching_complete_gold_gate_port_vectors'}
    assert replay['mismatched_outputs']==['is_compressed_o']
    assert 'instr_i' in replay['inputs'] and 0<=replay['inputs']['instr_i']<2**32
    assert negative['technology_measurement']['status']=='SKIPPED'
    assert not (Path(result['run_directory'])/'trials/incorrect_flag/technology').exists()
    for trial in (reference,positive):
        assert trial['lint']['status']=='PASS_WITH_WARNINGS' and not trial['lint']['lint_clean']
        assert trial['lint']['warnings_by_type']=={'UNUSEDPARAM':145}
        measure=trial['technology_measurement']
        assert measure['status']=='PASS' and measure['feasible']
        assert measure['postmap_verification']['status']=='PASS'
        assert measure['metrics']['standard_cell_area_um2']>0 and measure['metrics']['delay_ns']>0
    assert result['best']['name']=='reference' and not result['optimization_success']


def test_only_proven_file_changes_and_named_core_wiring_matches(real_pilot):
    pilot,_=real_pilot
    assert pilot['source_before']['verified_files']==341 and pilot['source_after']['status']=='PASS'
    evidence=pilot['integration']
    assert evidence['status']=='PASS' and evidence['unchanged_file_count']==28
    assert evidence['changed_files']==['third_party/cv32e40p/rtl/cv32e40p_compressed_decoder.sv']
    assert evidence['instance_signatures']['reference']==evidence['instance_signatures']['candidate']
    assert evidence['candidate_target_sha256']==evidence['proven_block_target_sha256']['candidate']
    assert pilot['core_equivalence']['status']=='NOT_RUN' and pilot['core_technology_ppa']['status']=='NOT_RUN'
    assert not pilot['optimization_claim']
    for role,core in pilot['core_runs'].items():
        assert core['stages']['elaboration']['status']=='PASS' and core['stages']['synthesis']['status']=='PASS'
        assert core['stages']['lint']['warning_count']==236
        assert core['sources_unchanged'] and core['source_verification_after']['status']=='PASS'


@pytest.mark.parametrize('role',['reference','candidate'])
def test_core_target_must_match_the_actual_proven_snapshot(real_pilot,role):
    pilot,store=real_pilot
    ref=pilot['core_runs']['reference']['source_manifest']['file_sha256']
    alt=pilot['core_runs']['candidate']['source_manifest']['file_sha256']
    evidence=pilot['integration'];target=evidence['changed_files'][0]
    # A real incorrect-control hash is still a one-file substitution, but has no
    # positive proof. The source-to-proof binding must reject either role.
    negative=store.get(pilot['block_runs'][0]['run_id'])['trials'][2]
    unproven=negative['source_manifest']['file_sha256']['rtl/cv32e40p_compressed_decoder.sv']
    bad_ref={**ref,target:unproven} if role=='reference' else ref
    bad_alt={**alt,target:unproven} if role=='candidate' else alt
    with pytest.raises(ValueError,match='formally proven block snapshot'):
        verify_proof_binding(bad_ref,bad_alt,target,evidence['proven_block_target_sha256'])


def test_different_decoder_parameters_cannot_be_compared_as_same_conditions(real_pilot):
    pilot,store=real_pilot
    with pytest.raises(ValueError,match='Incompatible'):
        store.compare(pilot['block_runs'][0]['run_id'],pilot['block_runs'][1]['run_id'])


def test_failed_positive_proof_prevents_core_integration(tmp_path):
    if not all(shutil.which(t,path=tool_environment()['PATH']) for t in ['yosys','eqy','verilator','sta','sby','bitwuzla']):
        pytest.skip('Real proof/measurement tools unavailable')
    path=PROJECT/'configs/cv32e40p_compressed_decoder_rv32imc.json'
    block=json.loads(path.read_text())
    block['reference']['root']=str((path.parent/block['reference']['root']).resolve())
    bad=str(PROJECT/'platforms/cv32e40p/variants/compressed_decoder_incorrect.sv')
    for candidate in block['candidates']:
        candidate['overrides']['rtl/cv32e40p_compressed_decoder.sv']=bad
    for field in ('technology','sdc'):
        block['measurement'][field]=str(path.parent/block['measurement'][field])
    block_path=tmp_path/'failing_block.json';block_path.write_text(json.dumps(block))
    plan=json.loads((PROJECT/'configs/cv32e40p_decoder_pilot.json').read_text())
    for field in ('source_lock','core_manifest'):plan[field]=str(PROJECT/'configs'/plan[field])
    plan.update(block_manifests=[str(block_path)],integration_block=str(block_path))
    plan_path=tmp_path/'pilot.json';plan_path.write_text(json.dumps(plan))
    result=run_decoder_pilot(plan_path,tmp_path/'runs',tmp_path/'history.sqlite3')
    assert result['status']=='ERROR' and 'controls failed' in result['reason']
    assert result['core_runs']=={} and result['core_equivalence']['status']=='NOT_RUN'
    assert result['source_after']['status']=='PASS'
    failed=ExperimentStore(tmp_path/'history.sqlite3').get(result['block_runs'][0]['run_id'])['trials'][1]
    assert failed['equivalence']['status']=='FAIL' and failed['counterexample_replay']['status']=='PASS'

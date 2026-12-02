"""Independent native transition laws, then an assert-only alignment attempt."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.alignment_partitions import load_alignment
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_preparation import verify_preparation, _bridge_formal
from rtl_engine.state_alignment import STATE_PORT, alignment_miter
from rtl_engine.state_event_laws import (observe_event_laws, load_event_plan, event_miter,
    event_cover_names, verify_event_bank, event_strengthener, read_reset_witness)
from scripts.run_cv32e40p_pilot import verify_checkout


def run_event_laws(alignment_result, output_root, *, timeout_seconds=60, depth=24, lemma_depth=4):
    if any(type(n) is not int or n < 1 for n in (timeout_seconds, depth, lemma_depth)) or depth < 9 or lemma_depth < 2:
        raise ValueError('Positive integer budgets, bridge depth >=9 and lemma depth >=2 required')
    outer_path = Path(alignment_result).resolve();outer = json.loads(outer_path.read_text());prepared = outer['preparation']
    if verify_preparation(prepared)['status'] != 'PASS':raise ValueError('Original source preparation differs')
    path = Path(outer['directory'])/'positive/result.json';parent_receipt=dict(path=str(path),sha256=sha256(path))
    parent=load_alignment(parent_receipt)
    expected_ctx=deepcopy(prepared['config']['proof_context']);expected_ctx['comparison']['outputs'].append(STATE_PORT)
    if parent != outer['positive'] or parent['proof_context'] != expected_ctx:raise ValueError('Parent differs from source preparation')
    out=Path(output_root).resolve()/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8]);out.mkdir(parents=True)
    report=dict(schema_version=1,kind='cv32e40p_native_state_event_laws',status='RUNNING',directory=str(out),parent=parent_receipt,
        alignment_result=str(outer_path),started_utc=datetime.now(timezone.utc).isoformat(),
        limits=dict(timeout_seconds=timeout_seconds,depth=depth,lemma_depth=lemma_depth),gates=deepcopy(outer['gates']),
        source_equivalence={'status':'NOT_RUN'},normalization_equivalence={'status':'NOT_RUN'},
        full_core_acceptance='NOT_RUN',physical_output_proof='NOT_RUN',optimization_success=False,
        best=None,comparison_key=None,measurement={'status':'NOT_RUN'},
        input_sha256={str(outer_path):sha256(outer_path),path.as_posix():parent_receipt['sha256']})
    automation=out/'automation';automation.mkdir()
    for source in [Path(__file__).resolve(),*sorted((PROJECT/'rtl_engine').glob('*.py'))]:
        dest=automation/source.name;dest.write_bytes(source.read_bytes());report['input_sha256'][str(dest)]=sha256(dest)
    save_json(out/'results.json',report)
    try:
        lockpath=PROJECT/'configs/cv32e40p_source.lock.json';lock=json.loads(lockpath.read_text())
        report['input_sha256'][str(lockpath)]=sha256(lockpath)
        report['upstream_before']=verify_checkout(PROJECT/'third_party/cv32e40p',lock,out/'upstream_before')
        receipt=observe_event_laws(parent_receipt,out/'observations');plan=load_event_plan(receipt)
        report['event_plan']=receipt;report['state_bits']=plan['state_bits'];report['state_cells']=plan['state_cells']
        report['input_sha256'].update({receipt['path']:receipt['sha256'],plan['observed']['path']:plan['observed']['sha256']})
        save_json(out/'request_binding.json',report['input_sha256'])
        report['input_sha256'][str(out/'request_binding.json')]=sha256(out/'request_binding.json')
        runner=EDARunner(SimpleNamespace(**{n:deepcopy(prepared['config'][n]) for n in ('top','frontend','parameters')},
            proof_context=parent['proof_context'],timeout_seconds=timeout_seconds,depth=depth),out)
        law_runner=EDARunner(SimpleNamespace(**{**vars(runner.config),'depth':lemma_depth}),out)
        specs=dict(gold=plan['observed'],gate=plan['observed']);proofs={}
        for family in plan['families']:
            proof=law_runner.verify_native_models(specs,'prove',relative='laws/'+family,miter_builder=event_miter(plan,family=family))
            proofs[family]=proof;report['laws']=proofs;save_json(out/'results.json',report)
            print(family,proof['status'],flush=True)
            if proof['status']=='ERROR':raise ValueError('Native event infrastructure error: '+family)
        report['cover']=law_runner.verify_native_models(specs,'cover',relative='cover',miter_builder=event_miter(plan),cover_names=event_cover_names(plan))
        report['local_law_status']='PASS' if all(p['status']=='PASS' for p in proofs.values()) else next(
            (s for s in ('ERROR','FAIL','TIMEOUT','UNKNOWN') if any(p['status']==s for p in proofs.values())),'UNKNOWN')
        # Fault changes only one observation, leaving native hardware behavior intact.
        row=next(r for r in plan['cells'] if r['type']=='$adff');model=plan['observed']
        design=json.loads(Path(model['path']).read_text());m=design['modules'][model['top']];port=row['ports']['Q'];old=m['ports'][port]['bits'][0]
        used=[b for c in m['cells'].values() for bs in c['connections'].values() for b in bs if type(b) is int]
        bit=max(used)+1;m['ports'][port]['bits'][0]=bit;m['netnames'][port]['bits'][0]=bit
        m['cells']['event_observer_fault']=dict(type='$not',parameters=dict(A_SIGNED='0',A_WIDTH='1',Y_WIDTH='1'),attributes={},
            port_directions=dict(A='input',Y='output'),connections=dict(A=[old],Y=[bit]))
        mutant=out/'observer_fault.json';save_json(mutant,design)
        report['input_sha256'][str(mutant)]=sha256(mutant)
        spec=dict(path=str(mutant),sha256=sha256(mutant),top=model['top'])
        negative=law_runner.verify_native_models(dict(gold=spec,gate=spec),'prove',relative='negative',miter_builder=event_miter(plan,family='reset'))
        report['negative']=negative
        report['negative_witness']=(read_reset_witness(negative['counterexamples'][0],row)
            if negative['status']=='FAIL' and negative.get('counterexamples') else {'status':'UNKNOWN'})
        if negative['status']!='FAIL' or report['negative_witness']['status']!='PASS':raise ValueError('Native observer negative lacks independently checked reset witness')
        report['negative_scope']='Observer-only fault; no functional RTL disproof, original RTL replay NOT_RUN'
        report['strengthened_alignment']={'status':'NOT_RUN','reason':'Independent event laws or activation covers incomplete'}
        if report['local_law_status']=='PASS' and report['cover']['status']=='PASS':
            verify_event_bank(receipt,proofs);strengthen=event_strengthener(receipt,proofs)
            source=Path(parent['plan_path']).parent/'source.v'
            local_prepared=dict(processed_verilog=str(source),artifact_sha256={str(source):sha256(source)})
            extension=lambda text,ports:strengthen(alignment_miter(text,ports,parent['proof_context']),ports)
            report['strengthened_alignment']=_bridge_formal(runner,local_prepared,model,parent['ports'],'prove',out/'strengthened_alignment',miter_extension=extension)
            print('strengthened alignment',report['strengthened_alignment']['status'],flush=True)
        for phase in [*proofs.values(),report['cover'],negative,report['strengthened_alignment']]:
            report['input_sha256'].update(phase.get('expected_input_sha256',{}));report['input_sha256'].update(phase.get('evidence_sha256',{}))
            report['input_sha256'].update({p:sha256(Path(p)) for p in phase.get('cover_traces',[])})
        report['upstream_after']=verify_checkout(PROJECT/'third_party/cv32e40p',lock,out/'upstream_after')
        load_event_plan(receipt)
        if verify_preparation(prepared)['status']!='PASS':raise ValueError('Original preparation changed')
        if any(not Path(p).is_file() or sha256(Path(p))!=h for p,h in report['input_sha256'].items()):raise ValueError('First event inputs/evidence changed')
        save_json(out/'first_binding.json',report['input_sha256'])
        report['first_binding']=dict(path=str(out/'first_binding.json'),sha256=sha256(out/'first_binding.json'))
        statuses=[report['local_law_status'],report['cover']['status'],report['strengthened_alignment']['status']]
        report['status']=next((s for s in ('ERROR','FAIL','TIMEOUT','UNKNOWN','NOT_RUN') if s in statuses),'PASS')
        # Even a full state+output model PASS would still require source replay/qualification.
    except (ValueError,KeyError,OSError,TypeError) as error:report.update(status='ERROR',reason=f'{type(error).__name__}: {error}')
    report['finished_utc']=datetime.now(timezone.utc).isoformat();save_json(out/'results.json',report)
    save_json(Path(output_root).resolve()/'latest.json',dict(status=report['status'],result_path=str(out/'results.json')))
    print('Event laws recorded:',report['status'],out,flush=True)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--alignment-result',required=True)
    p.add_argument('--output-root',default='artifacts/state_event_laws/runs');p.add_argument('--timeout-seconds',type=int,default=60);p.add_argument('--depth',type=int,default=24)
    p.add_argument('--lemma-depth',type=int,default=4)
    a=p.parse_args();r=run_event_laws(a.alignment_result,a.output_root,timeout_seconds=a.timeout_seconds,depth=a.depth,lemma_depth=a.lemma_depth)
    return 0 if r['status']=='PASS' else 2 if r['status'] in {'TIMEOUT','UNKNOWN','NOT_RUN'} else 1


if __name__=='__main__':raise SystemExit(main())

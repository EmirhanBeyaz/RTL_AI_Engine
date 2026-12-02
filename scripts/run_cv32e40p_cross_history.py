"""Fixed source/native control/data history obligations; no state assumptions."""
import argparse
from copy import deepcopy
from datetime import datetime,timezone
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.alignment_partitions import load_alignment
from rtl_engine.cross_model_history import prepare_cross_history,load_cross_history,prove_cross_history,verify_cross_phase
from rtl_engine.eda_runner import EDARunner,PROJECT
from rtl_engine.execution import save_json,sha256
from rtl_engine.native_preparation import verify_preparation
from rtl_engine.state_alignment import STATE_PORT
from scripts.run_cv32e40p_pilot import verify_checkout


def run_cross_history(alignment_result,output_root,*,timeout_seconds=60,joint_timeout_seconds=120,depth=24):
    if any(type(n) is not int or n<1 for n in (timeout_seconds,joint_timeout_seconds,depth)) or depth<9:
        raise ValueError('Positive integer budgets and depth >=9 required')
    path=Path(alignment_result).resolve();outer=json.loads(path.read_text());prepared=outer['preparation']
    if verify_preparation(prepared)['status']!='PASS':raise ValueError('Original source preparation differs')
    phase_path=Path(outer['directory'])/'positive/result.json';parent_receipt=dict(path=str(phase_path),sha256=sha256(phase_path))
    parent=load_alignment(parent_receipt);ctx=deepcopy(prepared['config']['proof_context']);ctx['comparison']['outputs'].append(STATE_PORT)
    if parent!=outer['positive'] or ctx!=parent['proof_context']:raise ValueError('Parent source/context binding differs')
    out=Path(output_root).resolve()/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8]);out.mkdir(parents=True)
    report=dict(schema_version=1,kind='cv32e40p_source_native_cross_history',status='RUNNING',directory=str(out),
        parent=parent_receipt,alignment_result=str(path),started_utc=datetime.now(timezone.utc).isoformat(),
        limits=dict(timeout_seconds=timeout_seconds,joint_timeout_seconds=joint_timeout_seconds,depth=depth),gates=deepcopy(outer['gates']),
        source_equivalence={'status':'NOT_RUN'},normalization_equivalence={'status':'NOT_RUN'},
        full_core_acceptance='NOT_RUN',optimization_success=False,best=None,comparison_key=None,measurement={'status':'NOT_RUN'},
        input_sha256={str(path):sha256(path),parent_receipt['path']:parent_receipt['sha256']})
    archive=out/'automation';archive.mkdir()
    for source in [Path(__file__).resolve(),*sorted((PROJECT/'rtl_engine').glob('*.py'))]:
        dest=archive/source.name;dest.write_bytes(source.read_bytes());report['input_sha256'][str(dest)]=sha256(dest)
    save_json(out/'results.json',report)
    try:
        lock_path=PROJECT/'configs/cv32e40p_source.lock.json';lock=json.loads(lock_path.read_text());report['input_sha256'][str(lock_path)]=sha256(lock_path)
        report['upstream_before']=verify_checkout(PROJECT/'third_party/cv32e40p',lock,out/'upstream_before')
        runner=EDARunner(SimpleNamespace(**{k:deepcopy(prepared['config'][k]) for k in ('top','frontend','parameters')},
            proof_context=ctx,depth=depth,timeout_seconds=timeout_seconds),out)
        paired=prepare_cross_history(runner,parent_receipt,relative='paired');plan=load_cross_history(paired)
        report['paired']=paired;report['state_cells']=plan['state_cells'];report['state_bits']=plan['state_bits']
        report['groups']=plan['groups'];report['obligations']={};report['input_sha256'][paired['path']]=paired['sha256']
        save_json(out/'request_binding.json',report['input_sha256']);report['input_sha256'][str(out/'request_binding.json')]=sha256(out/'request_binding.json')
        for group in plan['groups']:
            phase=prove_cross_history(runner,paired,group['id'],relative='obligations/'+group['id'])
            report['obligations'][group['id']]=phase;save_json(out/'results.json',report)
            print(group['id'],phase['status'],flush=True)
            if phase['status']=='ERROR':raise ValueError(phase.get('reason','Cross projection infrastructure error'))
        joint_runner=EDARunner(SimpleNamespace(**{**vars(runner.config),'timeout_seconds':joint_timeout_seconds}),out)
        report['joint']=prove_cross_history(joint_runner,paired,'joint',relative='joint')
        print('joint',report['joint']['status'],flush=True)
        report['cover']=prove_cross_history(runner,paired,'joint',relative='cover',mode='cover')
        # Invert only the added reset observation; actual native reset stays intact.
        reset=next(g for g in plan['groups'] if g['observations'][0]['role']=='ARST');port=reset['observations'][0]['port']
        design=json.loads(Path(plan['model']['path']).read_text());m=design['modules'][plan['top']]
        used=[b for c in m['cells'].values() for bits in c['connections'].values() for b in bits if type(b) is int]
        bit=max(used)+1;old=m['ports'][port]['bits'][0];m['ports'][port]['bits'][0]=bit;m['netnames'][port]['bits'][0]=bit
        m['cells']['cross_observer_fault']=dict(type='$not',parameters=dict(A_SIGNED='0',A_WIDTH='1',Y_WIDTH='1'),attributes={},
            port_directions=dict(A='input',Y='output'),connections=dict(A=[old],Y=[bit]))
        fault=out/'observer_fault.json';save_json(fault,design);report['input_sha256'][str(fault)]=sha256(fault)
        report['negative']=prove_cross_history(runner,paired,reset['id'],relative='negative',
            target_model=dict(path=str(fault),sha256=sha256(fault),top=plan['top']))
        if report['negative']['status']!='FAIL' or report['negative'].get('witness',{}).get('status')!='PASS':
            raise ValueError('Reset-observer negative lacks known native post-reset mismatch')
        report['negative_scope']='Observer-only fault; original RTL functional replay NOT_RUN'
        phases=[*report['obligations'].values(),report['joint'],report['cover'],report['negative']]
        for phase in phases:
            if verify_cross_phase(phase)['status']!='PASS':raise ValueError('Cross phase first binding differs')
            report['input_sha256'].update(phase['input_sha256']);report['input_sha256'][phase['first_binding']['path']]=phase['first_binding']['sha256']
            result_path=Path(phase['first_binding']['path']).parent/'result.json';report['input_sha256'][str(result_path)]=sha256(result_path)
        report['upstream_after']=verify_checkout(PROJECT/'third_party/cv32e40p',lock,out/'upstream_after')
        if verify_preparation(prepared)['status']!='PASS':raise ValueError('Original source preparation changed')
        load_cross_history(paired)
        if any(not Path(p).is_file() or sha256(Path(p))!=h for p,h in report['input_sha256'].items()):
            raise ValueError('First cross history inputs/evidence changed')
        save_json(out/'first_binding.json',report['input_sha256']);report['first_binding']=dict(path=str(out/'first_binding.json'),sha256=sha256(out/'first_binding.json'))
        report['status']=report['joint']['status']
        if any(p['status']=='ERROR' for p in phases):report['status']='ERROR'
        if report['status']=='PASS' and report['cover']['status']!='PASS':report['status']=report['cover']['status']
        report['diagnostic_statuses']={k:v['status'] for k,v in report['obligations'].items()}
    except (ValueError,OSError,KeyError,TypeError) as error:report.update(status='ERROR',reason=f'{type(error).__name__}: {error}')
    report['finished_utc']=datetime.now(timezone.utc).isoformat();save_json(out/'results.json',report)
    save_json(Path(output_root).resolve()/'latest.json',dict(status=report['status'],result_path=str(out/'results.json')))
    print('Cross history recorded:',report['status'],out,flush=True)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--alignment-result',required=True)
    p.add_argument('--output-root',default='artifacts/cross_model_history/runs');p.add_argument('--timeout-seconds',type=int,default=60)
    p.add_argument('--joint-timeout-seconds',type=int,default=120);p.add_argument('--depth',type=int,default=24)
    a=p.parse_args();r=run_cross_history(a.alignment_result,a.output_root,timeout_seconds=a.timeout_seconds,joint_timeout_seconds=a.joint_timeout_seconds,depth=a.depth)
    return 0 if r['status']=='PASS' else 2 if r['status'] in ('TIMEOUT','UNKNOWN') else 1


if __name__=='__main__':raise SystemExit(main())

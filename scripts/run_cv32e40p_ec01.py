"""EC-01 fixed-budget source/native proof and independent output diagnostics."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.configuration import source_set
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_preparation import verify_preparation
from rtl_engine.proof_diagnostics import assumption_record, proof_progress
from rtl_engine.source_snapshot import create_snapshot
from scripts.run_cv32e40p_pilot import verify_checkout


def run_ec01(baseline_result, output_root, *, timeout_seconds=60, depth=24):
    if type(timeout_seconds) is not int or timeout_seconds<1 or type(depth) is not int or depth<9:
        raise ValueError('EC-01 needs a positive integer budget and depth >=9 for the reset prefix')
    baseline_path=Path(baseline_result).resolve();baseline=json.loads(baseline_path.read_text())
    old=baseline['positive'];bound=baseline['preparation']
    if verify_preparation(bound)['status']!='PASS':raise ValueError('Baseline origin binding is not intact')
    out=Path(output_root).resolve()/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8]);out.mkdir(parents=True)
    config_path=PROJECT/'configs/cv32e40p_pilot.json';config=json.loads(config_path.read_text())
    lock_path=PROJECT/'configs/cv32e40p_source.lock.json';lock=json.loads(lock_path.read_text())
    converter_path=PROJECT/'configs/sv2v_source.lock.json';converter_lock=json.loads(converter_path.read_text())
    converter={'path':str(PROJECT/converter_lock['binary_path']),'sha256':converter_lock['binary_sha256']}
    context=deepcopy(bound['config']['proof_context'])
    expected={n:config[n] for n in ['top','frontend','parameters']}
    if expected!={n:bound['config'][n] for n in expected}:raise ValueError('EC-01 platform differs from baseline')
    report={'schema_version':1,'kind':'cv32e40p_ec01','directory':str(out),'status':'RUNNING',
            'started_utc':datetime.now(timezone.utc).isoformat(),'baseline_result':str(baseline_path),
            'proof_context':context,'timeout_seconds':timeout_seconds,'depth':depth,
            'gates':{'CG-A':'PASS','CG-B':'PASS','CG-C':'PARTIAL','CG-D':'NOT_RUN','CG-E':'NOT_RUN'},
            'gate_note':'A/B inherited accepted scopes; this experiment does not reclassify any integration gate',
            'source_equivalence':{'status':'NOT_RUN'},'measurement':{'status':'NOT_RUN'},'optimization_success':False,
            'best':None,'comparison_key':None,
            'input_sha256':{str(p):sha256(p) for p in [baseline_path,config_path,lock_path,converter_path]}}
    automation=out/'automation';automation.mkdir()
    for p in [Path(__file__).resolve(),*sorted((PROJECT/'rtl_engine').glob('*.py'))]:
        dest=automation/p.name;dest.write_bytes(p.read_bytes());report['input_sha256'][str(dest)]=sha256(dest)
    save_json(out/'results.json',report)
    try:
        report['upstream_before']=verify_checkout(PROJECT/'third_party/cv32e40p',lock,out/'upstream_before')
        runner=EDARunner(SimpleNamespace(**expected,proof_context=context,depth=depth,timeout_seconds=timeout_seconds),out)
        snapshot=create_snapshot(source_set(config['source_set'],config_path.parent),out,'reference')
        if snapshot.file_hashes!=bound['source_manifest']['file_sha256']:raise ValueError('Source files differ from baseline')
        prepared=runner.prepare_native_model(snapshot,relative='preparation');report['preparation']=prepared
        if prepared['status']!='PASS':raise ValueError(prepared.get('reason','Preparation failed'))
        ports=prepared['native_model']['ports'];outputs=[n for n,p in ports.items() if p['direction']=='output']
        if len(outputs)!=13 or sum(ports[n]['width'] for n in outputs)!=113:raise ValueError('Unexpected physical core outputs')
        old_work=Path(baseline['directory'])/old['proof']['command'][2]
        report['baseline_progress']=proof_progress(old['proof'],old_work,24)
        report['baseline_assumptions']=assumption_record((old_work.parent/'miter.sv').read_text())
        print('Preparation PASS; starting monolithic plus all 13 independent output obligations',out,flush=True)
        positive=runner.qualify_native_model(prepared,snapshot,relative='positive',converter=converter,diagnostic_outputs=True)
        report['positive']=positive;save_json(out/'results.json',report)
        print('Monolithic:',positive['status'],'output diagnostics:',positive.get('output_diagnostics',{}).get('status_counts'),flush=True)
        if positive['proof']['assumptions']!=report['baseline_assumptions']:raise ValueError('Environmental assumptions changed')
        mutant=json.loads(Path(prepared['model']['path']).read_text());module=mutant['modules'][config['top']]
        used=[b for n in [*module['netnames'].values(),*module['ports'].values()] for b in n['bits'] if type(b) is int]
        used += [b for c in module['cells'].values() for bits in c['connections'].values() for b in bits if type(b) is int]
        bit=max(used)+1;previous=module['ports']['core_sleep_o']['bits'][:]
        module['ports']['core_sleep_o']['bits']=[bit];module['netnames']['core_sleep_o']['bits']=[bit]
        module['cells']['ec01_physical_output_control']={'type':'$not','parameters':{'A_SIGNED':'0','A_WIDTH':'1','Y_WIDTH':'1'},
            'attributes':{},'port_directions':{'A':'input','Y':'output'},'connections':{'A':previous,'Y':[bit]}}
        fault=out/'physical_output_fault.json';save_json(fault,mutant)
        negative=runner.qualify_native_model(prepared,snapshot,relative='negative',converter=converter,
            target_model={'path':str(fault),'sha256':sha256(fault),'top':config['top']},diagnostic_outputs=['core_sleep_o'])
        report['negative']=negative
        report['upstream_after']=verify_checkout(PROJECT/'third_party/cv32e40p',lock,out/'upstream_after')
        if verify_preparation(prepared)['status']!='PASS' or not snapshot.unchanged(out):raise ValueError('EC-01 origin changed')
        if any(sha256(Path(p))!=h for p,h in report['input_sha256'].items()):raise ValueError('EC-01 first input changed')
        if negative['status']!='FAIL' or negative.get('counterexample_replay',{}).get('status')!='PASS':raise ValueError('Physical negative control lacks genuine replay')
        report['status']=positive['status']
    except (OSError,ValueError,KeyError,TypeError) as error:
        report.update(status='ERROR',reason=f'{type(error).__name__}: {error}')
    report['finished_utc']=datetime.now(timezone.utc).isoformat();save_json(out/'results.json',report)
    save_json(Path(output_root).resolve()/'latest.json',{'status':report['status'],'result_path':str(out/'results.json')})
    print('EC-01 recorded:',report['status'],out,flush=True)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-result',required=True)
    parser.add_argument('--output-root',default='artifacts/ec01/runs')
    parser.add_argument('--timeout-seconds',type=int,default=60)
    parser.add_argument('--depth',type=int,default=24)
    args=parser.parse_args();report=run_ec01(args.baseline_result,args.output_root,timeout_seconds=args.timeout_seconds,depth=args.depth)
    return 0 if report['status']=='PASS' else 2 if report['status'] in {'TIMEOUT','UNKNOWN'} else 1


if __name__=='__main__':
    raise SystemExit(main())

"""Conditional proof pilot; a passing antecedent is not a proved dependency."""
from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.cross_model_history import load_cross_history
from rtl_engine.state_implications import derive_role_obligation, role_implication_miter, verify_role_proof, COVER_NAMES
from scripts.run_cv32e40p_pilot import verify_checkout


def run(output_root, profile=PROJECT/'configs/cv32e40p_role_implications.json'):
    out=Path(output_root).resolve()/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8])
    out.mkdir(parents=True)
    report=dict(schema_version=1,kind='cv32e40p_conditional_role_pilot',directory=str(out),status='ERROR',
                started_utc=datetime.now(timezone.utc).isoformat(),
                CG_C='PARTIAL',antecedents_closed=False,state_equivalence_bits=0,full_core_acceptance='NOT_RUN',
                source_equivalence='NOT_RUN',normalization_equivalence='NOT_RUN',measurement={'status':'NOT_RUN'},
                optimization_success=False,best=None,comparison_key=None,targets={})
    save_json(out/'results.json',report)
    try:
        profile=Path(profile).resolve();p=json.loads(profile.read_text())
        if p['schema_version']!=1 or p['kind']!='cv32e40p_conditional_role_pilot':raise ValueError('Unsupported pilot profile')
        if (set(p['modules'])!={'gold','gate'} or not p['targets']
                or any(type(p[k]) is not int or p[k]<1 for k in ('depth','cover_depth','timeout_seconds'))
                or any(not re.fullmatch('[A-Za-z][A-Za-z0-9_]*',t['name']) for t in p['targets'])
                or len({t['name'] for t in p['targets']})!=len(p['targets'])):
            raise ValueError('Invalid pilot targets, model roles or budgets')
        def resolve(spec):return dict(path=str((PROJECT/spec['path']).resolve()),sha256=spec['sha256'])
        normalized=resolve(p['normalized']);receipt=resolve(p['paired']);binding=resolve(p['normalization_binding'])
        for spec in (normalized,receipt,binding):
            if sha256(Path(spec['path']))!=spec['sha256']:raise ValueError('Frozen input SHA differs')
        frozen=json.loads(Path(binding['path']).read_text())
        if frozen.get(normalized['path'])!=normalized['sha256'] or any(sha256(Path(f))!=h for f,h in frozen.items()):
            raise ValueError('Original normalization first ledger differs')
        plan=load_cross_history(receipt);design=json.loads(Path(normalized['path']).read_text())
        lock=json.loads((PROJECT/'configs/cv32e40p_source.lock.json').read_text())
        report['upstream_before']=verify_checkout(PROJECT/lock['directory'],lock,out/'provenance/before')
        first={str(profile):sha256(profile),normalized['path']:normalized['sha256'],receipt['path']:receipt['sha256'],binding['path']:binding['sha256']}
        for name,source in [('state_implications.py',PROJECT/'rtl_engine/state_implications.py'),('pilot.py',Path(__file__).resolve())]:
            dst=out/'automation'/name;dst.parent.mkdir(exist_ok=True);dst.write_bytes(source.read_bytes());first[str(dst)]=sha256(dst)
        models={}
        for role,module in p['modules'].items():
            dst=out/'models'/(role+'.json');save_json(dst,dict(modules={module:design['modules'][module]}))
            models[role]=dict(path=str(dst),sha256=sha256(dst),top=module);first[str(dst)]=sha256(dst)
        save_json(out/'first_binding.json',first);report['first_binding']=dict(path=str(out/'first_binding.json'),sha256=sha256(out/'first_binding.json'))
        runner=EDARunner(SimpleNamespace(proof_context=plan['proof_context'],depth=p['depth'],timeout_seconds=p['timeout_seconds']),out)
        cover_runner=EDARunner(SimpleNamespace(**{**vars(runner.config),'depth':p['cover_depth']}),out)
        for target in p['targets']:
            name=target['name'];obligation=derive_role_obligation(receipt,target['cell'],target['role'])
            save_json(out/'targets'/name/'obligation.json',obligation)
            builder=role_implication_miter(obligation)
            proof=runner.verify_native_models(models,'prove',relative='targets/'+name+'/positive',miter_builder=builder)
            checked=verify_role_proof(obligation,models,proof)
            cover=cover_runner.verify_native_models(models,'cover',relative='targets/'+name+'/cover',miter_builder=builder,cover_names=COVER_NAMES)
            cover_checked=verify_role_proof(obligation,models,cover)
            # Negative observation only: actual DUT cells/Q/clock/reset/init stay.
            bad=deepcopy(json.loads(Path(models['gate']['path']).read_text()));m=bad['modules'][models['gate']['top']]
            port=obligation['observation']['port'];old=m['ports'][port]['bits'][0]
            new=max(b for c in m['cells'].values() for bs in c['connections'].values() for b in bs if type(b)is int)+1
            m['ports'][port]['bits'][0]=new;m['netnames'][port]['bits'][0]=new
            m['cells']['role_observation_fault']=dict(type='$not',parameters=dict(A_WIDTH='1',A_SIGNED='0',Y_WIDTH='1'),
                  attributes={},port_directions=dict(A='input',Y='output'),connections=dict(A=[old],Y=[new]))
            path=out/'targets'/name/'observation_fault.json';save_json(path,bad)
            bad_models={**models,'gate':dict(path=str(path),sha256=sha256(path),top=models['gate']['top'])}
            negative=runner.verify_native_models(bad_models,'prove',relative='targets/'+name+'/negative',miter_builder=builder)
            negative_checked=verify_role_proof(obligation,bad_models,negative)
            accepted=(proof['status']==cover['status']=='PASS' and checked['status']==cover_checked['status']=='PASS'
                      and negative['status']=='FAIL' and negative_checked['status']=='PASS')
            report['targets'][name]=dict(status='PASS' if accepted else 'ERROR',obligation=obligation,proof=proof,
                proof_binding=checked,cover=cover,cover_binding=cover_checked,negative=negative,negative_binding=negative_checked,
                negative_scope='Observation fault, not an upstream RTL functional disproof',antecedents_closed=False)
            save_json(out/'results.json',report);print(name,report['targets'][name]['status'],checked,cover_checked,negative_checked,flush=True)
        report['upstream_after']=verify_checkout(PROJECT/lock['directory'],lock,out/'provenance/after')
        if any(sha256(Path(f))!=h for f,h in first.items()):raise ValueError('First pilot input changed')
        report['status']='PASS' if all(t['status']=='PASS' for t in report['targets'].values()) else 'ERROR'
    except Exception as exc:
        report.update(status='ERROR',reason=f'{type(exc).__name__}: {exc}')
        save_json(out/'results.json',report)
        raise
    report['finished_utc']=datetime.now(timezone.utc).isoformat();save_json(out/'results.json',report)
    print(out,report['status'],flush=True);return report


if __name__=='__main__':
    result=run(PROJECT/'artifacts/transition_closure/pilot')
    raise SystemExit(0 if result['status']=='PASS' else 2)

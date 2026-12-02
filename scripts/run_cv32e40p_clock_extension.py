"""CG-D/E isolated sleep + capture probe. Never a full-core acceptance."""
import argparse
from copy import deepcopy
from datetime import datetime,timezone
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.configuration import source_set
from rtl_engine.eda_runner import EDARunner,PROJECT
from rtl_engine.execution import save_json,sha256
from rtl_engine.event_validation import event_proof,replay_root,read_root_trace
from rtl_engine.liberty_icg import icg_model
from rtl_engine.postmap_verification import port_signature
from rtl_engine.root_clock_events import build_root_miter,ROOT_TIMING
from rtl_engine.source_snapshot import create_snapshot
from scripts.cv32e40p_sleep_profile import load_profile
from scripts.run_cv32e40p_pilot import verify_checkout

F='__seq_gold_fetch_enable_o';S='__seq_gold_core_sleep_o';G='__seq_gold_clk_gated_o'
COVERS={
 'park_low':'__root_parked>=8 && !clk_ungated_i && rst_n',
 'park_high':'__root_parked>=8 && clk_ungated_i && rst_n',
 'sleep_park_low':f'__root_parked>=8 && !clk_ungated_i && rst_n && {S} && !scan_cg_en_i',
 'wake_park_low':f'__root_parked>=8 && !clk_ungated_i && rst_n && __probe_prev_sleep && wake_from_sleep_i && !{S} && {F}',
 'resume_after_wake':f'__probe_wake_seen && rst_n && clk_ungated_i && !__root_prev_clock && {G} && !scan_cg_en_i',
 'reset_park_low':f'__root_parked>=8 && !clk_ungated_i && !rst_n && __root_previous_rst_n && __probe_prev_fetch && !{F}',
 'reset_park_high':f'__root_parked>=8 && clk_ungated_i && !rst_n && __root_previous_rst_n && __probe_prev_fetch && !{F}',
 'scan_park_high':f'__root_parked>=8 && clk_ungated_i && rst_n && scan_cg_en_i!=__root_previous_scan_cg_en_i',
}
MONITORS=f'''reg __probe_prev_sleep, __probe_prev_fetch; reg __probe_wake_seen=0;
always @($global_clock) begin
 __probe_prev_sleep<={S}; __probe_prev_fetch<={F};
 if (__root_ready && ({COVERS['wake_park_low']})) __probe_wake_seen<=1;
end
'''

def prepare(runner,snapshot,role,relative):
 folder=runner.directory/relative;folder.mkdir(parents=True,exist_ok=False)
 # This local passive observer crosses the sleep instance boundary. General
 # EDARunner/measurement recipes retain their existing hierarchy policy.
 script=runner.read_source(snapshot).replace(' --keep-hierarchy','')+f'hierarchy -check -top {runner.config.top}\nproc\nflatten -noscopeinfo\nopt_clean\ncheck -assert\nwrite_json {relative}/design.json\nrename {runner.config.top} {role}_dut\nwrite_verilog -noattr {relative}/{role}.v\n'
 (folder/'prepare.ys').write_text(script)
 process=runner.command(['yosys','-Q','-T','-s',relative+'/prepare.ys'],relative+'/prepare.log')
 if process['status']!='PASS':raise ValueError('Source preparation failed: '+str(process))
 design=json.loads((folder/'design.json').read_text());ports=port_signature(design['modules'][runner.config.top])
 return folder/(role+'.v'),ports


def _run(out, *, root_only=False, timeout=90):
 report=dict(schema_version=1,kind='cv32e40p_clock_extension_probe',status='RUNNING',directory=str(out),
   CG_C='PARTIAL',full_core_acceptance='NOT_RUN',source_equivalence='NOT_RUN',CG_D={'status':'NOT_RUN'},CG_E={'status':'NOT_RUN'},
   scope='COREV_CLUSTER=0 isolated sleep plus 8-bit gated capture probe; no full-core/ISA/liveness/signoff/power claim')
 save_json(out/'results.json',report)
 automation=out/'automation';automation.mkdir()
 for rel in ('rtl_engine/root_clock_events.py','rtl_engine/liberty_icg.py','rtl_engine/event_validation.py',
             'scripts/run_cv32e40p_clock_extension.py','scripts/cv32e40p_icg_measurement.py'):
  target=automation/Path(rel).name;target.write_bytes((PROJECT/rel).read_bytes())
 report['automation_sha256']={str(p):sha256(p) for p in automation.iterdir()}
 lock=json.loads((PROJECT/'configs/cv32e40p_source.lock.json').read_text());report['source_before']=verify_checkout(PROJECT/lock['directory'],lock,out/'provenance/before')
 config,_,_=load_profile(PROJECT/'configs/cv32e40p_sleep_pilot.json');context=deepcopy(config.proof_context);context['comparison']['outputs'].extend(['probe_q_o','probe_busy_o'])
 context['timing']=deepcopy(ROOT_TIMING)
 cfg=SimpleNamespace(frontend='slang',top='cv32e40p_clock_probe',parameters={'COREV_CLUSTER':0},timeout_seconds=timeout,measurement=None,proof_context=context)
 runner=EDARunner(cfg,out);pkg='third_party/cv32e40p/rtl/include/cv32e40p_pkg.sv';sleep='third_party/cv32e40p/rtl/cv32e40p_sleep_unit.sv';probe='platforms/cv32e40p/cv32e40p_clock_probe.sv'
 files=dict(reference=[pkg,sleep,'third_party/cv32e40p/bhv/cv32e40p_sim_clock_gate.sv',probe],
   generic=[pkg,sleep,'platforms/cv32e40p/cv32e40p_clock_gate.sv',probe],
   synchronous_reset=[pkg,'platforms/cv32e40p/variants/sleep_synchronous_reset.sv','platforms/cv32e40p/cv32e40p_clock_gate.sv',probe],
   wake_requires_busy=[pkg,'platforms/cv32e40p/variants/sleep_wake_requires_busy.sv','platforms/cv32e40p/cv32e40p_clock_gate.sv',probe])
 model_info=None
 if not root_only:
  tech_path=PROJECT/'configs/technology/nangate45_typical.json';tech=json.loads(tech_path.read_text());lib=(tech_path.parent/tech['liberty_path']).resolve();sv,model_info=icg_model(lib,tech['liberty_sha256'],'CLKGATETST_X1')
  (out/'icg.v').write_text(sv);save_json(out/'icg_model.json',model_info);(out/'library.lib').write_bytes(lib.read_bytes())
  files['technology']=[pkg,sleep,'platforms/cv32e40p/technology/nangate45_clock_gate.sv',str((out/'icg.v').relative_to(PROJECT)),probe]
 snapshots={};prepared={};ports=None
 for name,paths in files.items():
  sources=source_set(dict(root=str(PROJECT),files=paths),PROJECT)
  snapshots[name]=create_snapshot(sources,out,name)
  model,sig=prepare(runner,snapshots[name],'gold' if name=='reference' else 'gate','prepared/'+name)
  if ports is not None and sig!=ports:raise ValueError('Clock probe interface differs')
  ports=sig;prepared[name]=model
 body=MONITORS+'\n'+ '\n'.join(f'always @* cover_{n}: cover(__root_ready && ({condition}));' for n,condition in COVERS.items())
 miter=build_root_miter(ports,context,extra_body=body)
 report['proof_context']=context;report['timing_context']=dict(schema_version=1,root='pausable stable-low or stable-high, unbounded pause after reset',data_changes='only when actual root is stable',reset_release='stable-low',fairness='none',initial_reset_steps=8)
 report['snapshots']={n:s.as_dict() for n,s in snapshots.items()};report['ports']=ports;report['phases']={}
 manifest=out/'first_manifest.json';save_json(manifest,{k:report[k] for k in ('automation_sha256','snapshots','ports','proof_context','timing_context')})
 report['manifest_binding']={'path':str(manifest),'sha256':sha256(manifest)}
 for name in ['generic','technology']:
  if name not in prepared:continue
  proof=event_proof(runner,prepared['reference'],prepared[name],miter,'proof/'+name,depth=48)
  cover=event_proof(runner,prepared['reference'],prepared[name],miter,'cover/'+name,mode='cover',depth=64)
  replays=[]
  if cover['status']=='PASS':
   log=Path(cover['process']['log']).read_text();reached={n for n in COVERS if 'cover_'+n in log}
   if reached!=set(COVERS):cover['status']='ERROR'
   for i,trace in enumerate(cover['cover_traces']):
    replays.append(replay_root(runner,{'reference':snapshots['reference'],'candidate':snapshots[name]},ports,context,trace,'replay/'+name+'/'+str(i)))
  accepted=proof['status']=='PASS' and cover['status']=='PASS' and replays and all(r['status']=='PASS' for r in replays)
  report['phases'][name]=dict(status='PASS' if accepted else proof['status'] if proof['status']!='PASS' else 'ERROR',proof=proof,cover=cover,replays=replays)
  save_json(out/'results.json',report);print(name,report['phases'][name]['status'],out,flush=True)
 for name,guard in [('synchronous_reset','__root_parked>=8 && !rst_n && __root_previous_rst_n && __probe_prev_fetch'),('wake_requires_busy',f'__root_parked>=8 && rst_n && wake_from_sleep_i && !{S} && {F}')]:
  neg=build_root_miter(ports,context,extra_body=MONITORS,comparison_guard=guard)
  proof=event_proof(runner,prepared['reference'],prepared[name],neg,'negative/'+name,depth=64)
  replay=None
  if proof['status']=='FAIL':replay=replay_root(runner,{'reference':snapshots['reference'],'candidate':snapshots[name]},ports,context,proof['counterexamples'][0],'negative_replay/'+name,require_mismatch=True)
  report['phases'][name]=dict(status='PASS' if proof['status']=='FAIL' and replay and replay['status']=='PASS' else 'ERROR',expected_native='FAIL',proof=proof,replay=replay)
  save_json(out/'results.json',report);print(name,proof['status'],replay and replay['status'],flush=True)
 report['CG_D']={'status':'PASS' if report['phases']['generic']['status']=='PASS' and all(report['phases'][n]['status']=='PASS' for n in ('synchronous_reset','wake_requires_busy')) else 'ERROR','scope':report['scope']}
 if not root_only:
  from scripts.cv32e40p_icg_measurement import measure,run_sta
  report['CG_E']={'status':'PARTIAL' if report['phases']['technology']['status']=='PASS' else 'ERROR','functional_model':model_info,'STA':{'status':'NOT_RUN'}}
  if report['phases']['technology']['status']=='PASS':
   measurement=measure(runner,report,snapshots,ports,context,model_info,prepare,body)
   if measurement['status']=='PARTIAL':
    measurement['STA']=run_sta(runner,measurement)
    measurement['status']='PASS' if measurement['STA']['status']=='PASS' else measurement['STA']['status']
    save_json(out/'technology_measurement/result.json',measurement)
   report['CG_E']['measurement']=measurement;report['CG_E']['status']=measurement['status']
 report['source_after']=verify_checkout(PROJECT/lock['directory'],lock,out/'provenance/after')
 assert all(s.unchanged(out) for s in snapshots.values())
 assert sha256(manifest)==report['manifest_binding']['sha256']
 assert all(sha256(Path(p))==h for p,h in report['automation_sha256'].items())
 report['status']='PASS' if report['CG_D']['status']=='PASS' and (root_only or report['CG_E']['status']=='PASS') else 'PARTIAL'
 report['finished_utc']=datetime.now(timezone.utc).isoformat();save_json(out/'results.json',report);return report


def run(output_root, *, root_only=False, timeout=90):
 out=Path(output_root).resolve()/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8]);out.mkdir(parents=True)
 try:return _run(out,root_only=root_only,timeout=timeout)
 except Exception as exc:
  path=out/'results.json';report=json.loads(path.read_text()) if path.exists() else {}
  report.update(status='ERROR',error=f'{type(exc).__name__}: {exc}',finished_utc=datetime.now(timezone.utc).isoformat())
  save_json(path,report)
  raise

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--output-root',default='artifacts/clock_extension/runs');parser.add_argument('--root-only',action='store_true');parser.add_argument('--timeout',type=int,default=90);args=parser.parse_args()
 r=run(args.output_root,root_only=args.root_only,timeout=args.timeout);print('RESULT',r['status'],r['directory']);raise SystemExit(0 if r['status']=='PASS' else 2)

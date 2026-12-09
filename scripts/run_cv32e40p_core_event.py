"""Budgeted full-top event proof with original-source sv2v/Icarus replay."""
import argparse
from datetime import datetime, timezone
from functools import partial
import json
from pathlib import Path
import time
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.configuration import source_set, overridden_sources
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.experiment_manager import fingerprint
from rtl_engine.postmap_verification import port_signature
from rtl_engine.sequential_runner import run_formal, replay_counterexample
from rtl_engine.source_snapshot import create_snapshot
from . import cv32e40p_core_event_profile as profile
from .run_cv32e40p_integration import run_integration
from .run_cv32e40p_pilot import verify_checkout


def run_core_event(output_root, database, *, config_path=None, integration_result=None, env=None):
    started=time.monotonic();path=Path(config_path or PROJECT/'configs/cv32e40p_core_event_validation.json').resolve()
    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8]
    directory=Path(output_root).resolve()/run_id;directory.mkdir(parents=True)
    report={'schema_version':2,'kind':'cv32e40p_core_event_feasibility','name':'cv32e40p_core_event_feasibility',
            'run_id':run_id,'top':'cv32e40p_top','directory':str(directory),'result_path':str(directory/'results.json'),
            'started_utc':datetime.now(timezone.utc).isoformat(),'status':'RUNNING','integrity_status':'NOT_RUN',
            'core_equivalence':{'status':'NOT_RUN'},'gates':{'CG-C':{'status':'PARTIAL'},'CG-D':{'status':'NOT_RUN'},'CG-E':{'status':'NOT_RUN'}},
            'isa_verification':{'status':'NOT_RUN'},'technology_ppa':{'status':'NOT_RUN'},'best':None,'comparison_key':None,
            'optimization_success':False,'input_sha256':{},'trials':[],
            'automation_sha256':{str(p.relative_to(PROJECT)):sha256(p) for p in [Path(__file__),Path(profile.__file__),*sorted((PROJECT/'rtl_engine').glob('*.py'))]}}
    store=ExperimentStore(database);store.begin(report);save_json(directory/'results.json',report)
    originals={};converted={};lock=None

    def remember(paths):
        for item in paths:
            p=Path(item).resolve();digest=sha256(p)
            if isinstance(paths,dict) and digest!=paths[item]:raise ValueError('First captured event input hash changed')
            if report['input_sha256'].setdefault(str(p),digest)!=digest:raise ValueError('First event-proof input changed')

    def required(result,stage):
        if result['status']!='PASS':
            report['native_failure_status']=result['status']
            raise ValueError(stage+': '+result['status'])

    def record_formal(result):
        remember(profile.formal_inputs(result,directory))
        result['progress']=profile.proof_progress(result,directory)
        remember(result['progress'].get('evidence_sha256',{}))
        # Native copies must retain the expected first model/miter hashes.
        if result.get('artifact_binding',{}).get('status')=='ERROR' and result['status'] not in {'TIMEOUT','ERROR'}:
            raise ValueError('Native SBY input binding not established')

    try:
        spec=profile.load_profile(path);remember([path]);save_json(directory/'manifest.json',spec)
        report['schema_version']=spec['schema_version'];report['profile_contract_version']=spec['schema_version']
        raw_manifest=directory/'input_manifest.json';raw_manifest.write_bytes(path.read_bytes());remember({str(raw_manifest):sha256(path)})
        report['input_manifest_snapshot_sha256']=sha256(raw_manifest)
        build_miter=partial(profile.miter,version=spec['schema_version'])
        build_strengthened_miter=partial(profile.miter,version=spec['schema_version'],strengthened=True)
        required_covers=profile.covers_for_version(spec['schema_version'])
        lock_path=(path.parent/spec['source_lock']).resolve();lock=json.loads(lock_path.read_text());remember([lock_path])
        report['source_before']=verify_checkout(PROJECT/lock['directory'],lock,directory/'provenance/before')
        if integration_result is None:
            dependency=run_integration(directory/'integration_dependency',database,config_path=path.parent/spec['integration_manifest'],env=env)
            integration_result=dependency['result_path']
        integration_result=Path(integration_result).resolve();remember([integration_result]);dependency=json.loads(integration_result.read_text())
        if dependency['kind']!='cv32e40p_core_integration_feasibility' or dependency['status']!='PASS_WITH_WARNINGS' or not dependency['inputs_unchanged']:
            raise ValueError('CG-C inventory prerequisite not accepted')
        if any(not Path(p).is_file() or sha256(Path(p))!=h for p,h in dependency['input_sha256'].items()):
            raise ValueError('CG-C first input hash no longer matches')
        remember(dependency['input_sha256']);report['integration_dependency']=str(integration_result)
        core_path=PROJECT/'configs/cv32e40p_pilot.json';core=json.loads(core_path.read_text());remember([core_path])
        if core['parameters']!=spec['parameters'] or core.get('source_overrides'):raise ValueError('Core scope differs')
        native=Path(dependency['directory'])/'contexts/reference/hierarchy.raw.json';remember([native])
        physical=port_signature(json.loads(native.read_text())['modules']['cv32e40p_top'])
        probe_ports={**physical,**{n:{'direction':'output','width':1,'signed':0} for n in profile.MONITORS}}
        ctx=profile.context(spec,probe_ports)
        report.update(proof_context=ctx,parameters=spec['parameters'],physical_outputs=[n for n,p in physical.items() if p['direction']=='output'],
                      physical_output_bits=sum(p['width'] for p in physical.values() if p['direction']=='output'),
                      monitor_outputs=profile.MONITORS,initial_state_forced=False,
                      proof_scope='Full top binary zero-delay safety on free-running parent 0011 grid; all physical outputs plus four observed signals; not ISA/protocol/root-clock-stop/ICG/STA')
        report['proof_context_sha256']=fingerprint({'context':ctx,'parameters':spec['parameters'],'physical_ports':physical,
                    'profile_sha256':sha256(Path(profile.__file__)),'state_relation':'asserted, never assumed'})
        converter_lock_path=(path.parent/spec['sv2v_lock']).resolve();converter_lock=json.loads(converter_lock_path.read_text())
        converter=PROJECT/converter_lock['binary_path'];remember([converter_lock_path,converter])
        if sha256(converter)!=converter_lock['binary_sha256']:raise ValueError('Pinned sv2v binary SHA differs')
        config=SimpleNamespace(top=profile.TOP,frontend='slang',parameters=spec['parameters'],proof_context=ctx,
                               timeout_seconds=spec['timeout_seconds'],depth=spec['depth'])
        runner=EDARunner(config,directory,env=env);report['tools']=runner.inspect_tools();required(report['tools'],'tools')
        for name,command in {'sby':['sby','--version'],'bitwuzla':['bitwuzla','--version'],'iverilog':['iverilog','-V'],'vvp':['vvp','-V'],'sv2v':[str(converter),'--version']}.items():
            report['tools'][name]=runner.command(command,'tools/'+name+'.log',15);required(report['tools'][name],name)
        wrappers=directory/'wrappers';wrappers.mkdir()
        normal=wrappers/'probe.sv';normal.write_text(profile.wrapper(physical,spec['parameters']))
        faulty=wrappers/'output_fault.sv';faulty.write_text(profile.wrapper(physical,spec['parameters'],output_fault=True));remember([normal,faulty])
        base=source_set(core['source_set'],core_path.parent)
        target='third_party/cv32e40p/rtl/cv32e40p_compressed_decoder.sv'
        candidate_manifest=dependency['contexts']['candidate']['source_manifest']
        candidate_path=(Path(dependency['directory'])/candidate_manifest['prefix']/target).resolve()
        candidate_path.relative_to(Path(dependency['directory']).resolve())
        remember({str(candidate_path):candidate_manifest['file_sha256'][target]})
        alternate=overridden_sources(base,{target:str(candidate_path)},PROJECT)
        sources={'reference':profile.with_wrapper(base,normal),'candidate':profile.with_wrapper(alternate,normal),'output_fault':profile.with_wrapper(base,faulty)}
        prepared={};report['preparation']={};report['conversion']={}
        for name,source in sources.items():
            snapshot=create_snapshot(source,directory,name);originals[name]=snapshot
            remember([directory/snapshot.prefix/m.relative_path for m in source.members])
            # Exact original core snapshot binding excludes only the added observer.
            role='candidate' if name=='candidate' else 'reference';expected=dependency['contexts'][role]['source_manifest']['file_sha256']
            if {k:h for k,h in snapshot.file_hashes.items() if k!='verification/event_probe.sv'}!=expected:
                raise ValueError('Event core source differs from actual integration snapshot')
            prepared[name]=profile.prepare(runner,name,snapshot);report['preparation'][name]=prepared[name];required(prepared[name],name+' preparation')
            remember(prepared[name]['input_sha256'])
            if prepared[name]['ports']!=probe_ports:raise ValueError('Observer/core port signature changed')
            # Preserve the failed direct compiler probe without suppressing its diagnostics.
            if name=='reference':
                report['direct_iverilog_probe']=runner.command(['iverilog','-g2012','-s',profile.TOP,'-o','direct_original.vvp',
                                                                 *['-I'+p for p in snapshot.include_directories()],*snapshot.compiled_files()],
                                                                 'direct_iverilog.log',measure_resources=True)
            replay_runner=EDARunner(replace_namespace(config,timeout_seconds=spec['replay_timeout_seconds']),directory,env=runner.env)
            conversion,converted[name]=profile.convert_original(replay_runner,snapshot,name,converter);report['conversion'][name]=conversion;required(conversion,name+' source conversion')
            remember(conversion['input_sha256']);remember([directory/converted[name].prefix/m.relative_path for m in converted[name].sources.members])
        for name in ('candidate','output_fault'):
            trial={'name':name,'source_sha256':originals[name].digest,'source_manifest':originals[name].as_dict(),
                   'eligible':False,'synthesis':{'status':'NOT_RUN'}};report['trials'].append(trial)
            relation=profile.strengthen(runner,prepared['reference'],prepared[name],name);remember(relation['input_sha256'])
            formal_ports={**probe_ports,'event_state_o':{'direction':'output','width':relation['width'],'signed':0}}
            trial['state_relation']={'kind':'asserted_not_assumed','state_bits':relation['width'],'mapping':str(directory/'state_models'/name/'relation.json')}
            folder=directory/'proofs'/name;folder.mkdir(parents=True)
            if name=='candidate' and spec['run_plain_diagnostics']:
                for diagnostic,gate_path in [('output_only',str(Path(prepared[name]['verilog']).relative_to(directory))),
                                             ('reflexive_output_only',None)]:
                    relative='diagnostics/'+diagnostic;(directory/relative).mkdir(parents=True)
                    if gate_path is None:
                        model=directory/relative/'gate.v';model.write_text(Path(prepared['reference']['verilog']).read_text().replace('module gold_dut(', 'module gate_dut('));remember([model]);gate_path=str(model.relative_to(directory))
                    result=run_formal(runner,name,probe_ports,'prove',relative=relative,gold_path='trials/reference/gold.v',gate_path=gate_path,
                                      miter_builder=build_miter,measure_resources=True);record_formal(result);trial.setdefault('diagnostics',{})[diagnostic]=result
            cover_runner=EDARunner(replace_namespace(config,timeout_seconds=spec['cover_timeout_seconds']),directory,env=runner.env)
            cover=run_formal(cover_runner,name,probe_ports,'cover',relative='proofs/'+name,gold_path='trials/reference/gold.v',gate_path='trials/'+name+'/gate.v',
                             miter_builder=build_miter,cover_names=required_covers,measure_resources=True);record_formal(cover);trial['reachability']=cover
            (folder/'strengthened').mkdir()
            proof=run_formal(runner,name,formal_ports,'prove',relative='proofs/'+name+'/strengthened',gold_path=relation['paths']['gold'],gate_path=relation['paths']['gate'],
                             miter_builder=build_strengthened_miter,measure_resources=True)
            record_formal(proof);trial['strengthened_equivalence']=proof
            # A separately reachable all-output negative remains useful even if
            # the stronger auxiliary relation times out. It never proves a positive.
            if name=='output_fault':
                (folder/'output_only').mkdir()
                proof=run_formal(runner,name,probe_ports,'prove',relative='proofs/'+name+'/output_only',gold_path='trials/reference/gold.v',gate_path='trials/'+name+'/gate.v',miter_builder=build_miter,measure_resources=True)
                record_formal(proof)
            trial['equivalence']={**proof}
            replay_runner=EDARunner(replace_namespace(config,timeout_seconds=spec['replay_timeout_seconds']),directory,env=runner.env)
            if proof['status']=='FAIL':
                relative='replays/'+name;(directory/relative).mkdir(parents=True)
                replay=replay_counterexample(replay_runner,name,converted,probe_ports,proof,relative=relative,capture_inputs=True,measure_resources=True)
                replay['source_frontend']='Pinned sv2v original-source conversion; four-state Icarus, no DUT init forcing'
                trial['counterexample_replay']=replay;remember(replay.get('input_sha256',{}))
                physical_difference=any(set(m['outputs']) & set(report['physical_outputs']) for m in replay.get('mismatches',[]))
                if replay['status']!='PASS' or not physical_difference:
                    trial['equivalence'].update(raw_formal_status='FAIL',status='UNKNOWN',reason='No confirmed physical-output mismatch in original-source replay')
            if name=='candidate' and cover.get('cover_traces'):
                trial['cover_replays']=[]
                for index,trace in enumerate(cover['cover_traces']):
                    relative='replays/candidate_cover_'+str(index);(directory/relative).mkdir(parents=True)
                    replay=replay_counterexample(replay_runner,name,converted,probe_ports,{'counterexamples':[trace]},relative=relative,
                                                 require_mismatch=False,capture_inputs=True,measure_resources=True)
                    remember(replay.get('input_sha256',{}));trial['cover_replays'].append(replay)
            if name=='candidate':
                trial['normal_fetch_validation']=(profile.validate_normal_fetch(trial.get('cover_replays',[]),ctx) if spec['schema_version']==2
                    else {'status':'NOT_RUN','reason':'Legacy v1 does not claim scan-independent normal fetch coverage'})
            if trial['equivalence']['status']=='PASS' and (cover['status']!='PASS' or not trial.get('cover_replays') or any(x['status']!='PASS' for x in trial['cover_replays'])):
                trial['equivalence'].update(raw_formal_status='PASS',status='UNKNOWN',reason='Required reachability/original-source replay incomplete')
            if name=='candidate' and spec['schema_version']==2 and trial['equivalence']['status']=='PASS' and trial['normal_fetch_validation']['status']!='PASS':
                trial['equivalence'].update(raw_formal_status='PASS',status='UNKNOWN',reason='No independently replayed scan-independent normal fetch edge')
        positive,negative=report['trials']
        controls=(negative['equivalence']['status']=='FAIL' and negative.get('counterexample_replay',{}).get('status')=='PASS')
        coverage=(positive['reachability']['status']=='PASS' and bool(positive.get('cover_replays')) and all(x['status']=='PASS' for x in positive['cover_replays']))
        if spec['schema_version']==2:coverage=coverage and positive['normal_fetch_validation']['status']=='PASS'
        report['normal_fetch_validation']=positive['normal_fetch_validation']
        report['integrity_status']='PASS' if controls and coverage else 'UNKNOWN'
        report['core_equivalence']={**positive['equivalence'],'scope':report['proof_scope']}
        report['status']=(positive['equivalence']['status'] if controls and positive['equivalence']['status']!='PASS'
                          else 'PASS' if controls and coverage else 'UNKNOWN')
        report['gates']['CG-C']={'status':'PASS' if report['status']=='PASS' else 'PARTIAL','all_physical_outputs_compared':True,
                                'original_source_cover_replay':coverage,'negative_physical_output_replay':controls,
                                'normal_fetch_no_scan_replay':positive['normal_fetch_validation']['status'],
                                'method':'Direct monolithic event proof with asserted auxiliary state relation; no CG-B phase assumption on internal feedback'}
    except (OSError,ValueError,KeyError,TypeError) as error:
        report.update(status='ERROR',integrity_status='ERROR',reason=f'{type(error).__name__}: {error}')
    finally:
        if lock is not None and report.get('source_before',{}).get('status')=='PASS':
            try:report['source_after']=verify_checkout(PROJECT/lock['directory'],lock,directory/'provenance/after')
            except (OSError,ValueError) as error:report.update(status='ERROR',integrity_status='ERROR',finalization_error=str(error))
        report['sources_unchanged']=all(x.unchanged(directory) for x in [*originals.values(),*[s for s in converted.values() if s]])
        report['inputs_unchanged']=all(Path(p).is_file() and sha256(Path(p))==h for p,h in report['input_sha256'].items())
        if not report['sources_unchanged'] or not report['inputs_unchanged']:report.update(status='ERROR',integrity_status='ERROR',integrity_error='First core-event source/proof input changed')
        report['observed_wall_seconds']=round(time.monotonic()-started,6)
        commands=[json.loads(p.read_text()) for p in directory.rglob('*.command.json') if 'integration_dependency' not in p.parts and 'provenance' not in p.parts]
        resources=[c['resources'] for c in commands if all(k in c.get('resources',{}) for k in ('user_seconds','system_seconds','max_rss_kib'))]
        report['resource_summary']={'command_count':len(commands),'monitored_commands':len(resources),'user_seconds':sum(x['user_seconds'] for x in resources),
                'system_seconds':sum(x['system_seconds'] for x in resources),'max_command_rss_kib':max((x['max_rss_kib'] for x in resources),default=None),
                'scope':'Native monitored child commands only; dependency/Git/Python/unmonitored CPU/RAM excluded; max RSS, not sum'}
        report['finished_utc']=datetime.now(timezone.utc).isoformat();save_json(directory/'results.json',report);store.finish(report)
        lines=['# CV32E40P full-top event feasibility','',f"Native core status: **{report['status']}**. CG-C: **{report['gates']['CG-C']['status']}**.",
               '', 'Test/control success is separate from core equivalence; no optimization, ISA or technology PPA claim.', '',
               '| Trial | Cover | Native strengthened proof | Accepted equivalence | Original-source replay |', '|---|---|---|---|---|']
        for trial in report['trials']:
            lines.append(f"| {trial['name']} | {trial.get('reachability',{}).get('status','NOT_RUN')} | {trial.get('strengthened_equivalence',{}).get('status','NOT_RUN')} | {trial.get('equivalence',{}).get('status','NOT_RUN')} | {trial.get('counterexample_replay',{}).get('status','covers: '+str(len(trial.get('cover_replays',[]))))} |")
        lines.extend(['','Original-source replay uses pinned sv2v -> Icarus; no DUT initial-state forcing. See results.json for every native command, scope, budget, source/proof/replay SHA and incomplete result.',''])
        (directory/'REPORT.md').write_text('\n'.join(lines))
        save_json(Path(output_root)/'latest.json',{'status':report['status'],'integrity_status':report['integrity_status'],'result_path':report['result_path']})
    print(f"Core event: {report['status']}; probe integrity {report['integrity_status']}; CG-C {report['gates']['CG-C']['status']}; {report['result_path']}",flush=True)
    return report


def replace_namespace(value,**changes):return SimpleNamespace(**{**vars(value),**changes})


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-root',type=Path,default=PROJECT/'artifacts/platforms/cv32e40p_core_event')
    parser.add_argument('--db',type=Path,default=PROJECT/'artifacts/experiments/index.sqlite3')
    parser.add_argument('--config',type=Path,default=PROJECT/'configs/cv32e40p_core_event_validation.json')
    parser.add_argument('--integration-result',type=Path,help='Explicit immutable CG-C prerequisite; omitted means fresh prerequisite runs')
    args=parser.parse_args(argv);r=run_core_event(args.output_root,args.db,config_path=args.config,integration_result=args.integration_result)
    return 0 if r['status']=='PASS' else 2 if r['status'] in {'TIMEOUT','UNKNOWN'} else 1


if __name__=='__main__':raise SystemExit(main())

"""Explicit full-top CV32E40P event probe; no generic clock-policy extension."""
from dataclasses import replace
import json
from pathlib import Path
import re

from rtl_engine.asynchronous_timing import TIMING_CONTRACT
from rtl_engine.clock_inventory import build_clock_inventory
from rtl_engine.configuration import SourceSet, SourceMember
from rtl_engine.execution import save_json, sha256
from rtl_engine.postmap_verification import port_signature
from rtl_engine.sequential_runner import build_miter

TOP = 'rtl_engine_core_event_probe'
MONITORS = {'event_gated_o': 'core_i.clk', 'event_fetch_o': 'core_i.fetch_enable',
            'event_wake_o': 'core_i.wake_from_sleep', 'event_debug_o': 'core_i.id_stage_i.controller_i.debug_req_q'}
COVERS_V1 = ('post_reset_observation', 'async_reassert_high', 'startup_stopped', 'fetch_clock', 'scan_startup', 'sticky_debug_stopped')
COVERS = COVERS_V1 + ('normal_fetch_no_scan',)
CONSTANTS = {n: 0 for n in ('pulp_clock_en_i', 'boot_addr_i', 'mtvec_addr_i', 'dm_halt_addr_i', 'hart_id_i', 'dm_exception_addr_i')}


def formal_inputs(result, directory):
    """Bind native src to first model hashes, including a timed-out attempt."""
    expected=dict(result.get('input_sha256',{}))
    command=result.get('command',[])
    if len(command)<3:return expected
    native=(Path(directory)/command[2]/'src').resolve()
    for name in ('gold.v','gate.v','miter.sv'):
        originals=[(Path(p),h) for p,h in expected.items() if Path(p).name==name and Path(p).parent.resolve()!=native]
        if len(originals)!=1:raise ValueError('Ambiguous first native model input')
        copied=native/name
        if copied.is_file():expected[str(copied)]=originals[0][1]
        elif result['status'] not in {'TIMEOUT','ERROR'}:raise ValueError('Missing actual native src input')
    if any(not Path(p).is_file() or sha256(Path(p))!=h for p,h in expected.items()):
        raise ValueError('First native model/miter/src input changed')
    return expected


def load_profile(path):
    path = Path(path).resolve()
    data = json.loads(path.read_text())
    fields = {'schema_version', 'kind', 'integration_manifest', 'source_lock', 'sv2v_lock', 'parameters', 'constant_inputs',
              'timing', 'initial_reset_cycles', 'depth', 'timeout_seconds', 'cover_timeout_seconds', 'replay_timeout_seconds', 'run_plain_diagnostics', 'required_covers'}
    if (set(data) != fields or type(data['schema_version']) is not int or data['schema_version'] not in (1, 2)
            or data['kind'] != 'cv32e40p_core_event_feasibility' or data['timing'] != TIMING_CONTRACT
            or any(type(x) is not int for x in data['timing']['clock_pattern'])
            or data['initial_reset_cycles'] != 2 or type(data['initial_reset_cycles']) is not int
            or data['constant_inputs'] != CONSTANTS or any(type(x) is not int for x in data['constant_inputs'].values())
            or data['required_covers'] != list(covers_for_version(data['schema_version'])) or type(data['run_plain_diagnostics']) is not bool):
        raise ValueError('Unsupported or weakened full-core event profile')
    for key, lower, upper in [('depth', 16, 48), ('timeout_seconds', .001, 180), ('cover_timeout_seconds', .001, 180), ('replay_timeout_seconds', .001, 180)]:
        value = data[key]
        if type(value) not in (int, float) or not lower <= value <= upper or (key == 'depth' and type(value) is not int):
            raise ValueError('Invalid explicit core-event budget')
    expected = {'FPU': 0, 'COREV_PULP': 0, 'COREV_CLUSTER': 0, 'ZFINX': 0, 'NUM_MHPMCOUNTERS': 1, 'FPU_ADDMUL_LAT': 0, 'FPU_OTHERS_LAT': 0}
    if data['parameters'] != expected or any(type(x) is not int for x in data['parameters'].values()):
        raise ValueError('Core event parameter scope differs')
    return data


def covers_for_version(version):
    if type(version) is not int or version not in (1, 2):raise ValueError('Unsupported core-event contract version')
    return COVERS_V1 if version == 1 else COVERS


def wrapper(ports, parameters, *, output_fault=False):
    if len([n for n,p in ports.items() if p['direction']=='output']) != 13 or sum(p['width'] for p in ports.values() if p['direction']=='output') != 113:
        raise ValueError('Unexpected physical core interface')
    lines = ['module '+TOP+' #('+', '.join(f'parameter integer {n}={v}' for n,v in parameters.items())+')('+', '.join([*ports, *MONITORS])+');']
    for n,p in ports.items():
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',n) or p['direction'] not in {'input','output'}:
            raise ValueError('Unsupported core port identifier/direction')
        lines.append(f"{p['direction']} wire [{p['width']-1}:0] {n};")
    lines.extend('output wire '+n+';' for n in MONITORS)
    lines.extend(['wire internal_core_sleep;', 'cv32e40p_top #('+', '.join('.'+n+'('+n+')' for n in parameters)+') dut('
                  +', '.join('.'+n+'('+(n if n!='core_sleep_o' else 'internal_core_sleep')+')' for n in ports)+');',
                  'assign core_sleep_o = '+('~' if output_fault else '')+'internal_core_sleep;'])
    lines.extend('assign '+n+' = dut.'+signal+';' for n,signal in MONITORS.items())
    return '\n'.join([*lines, 'endmodule', ''])


def with_wrapper(sources, path):
    logical = 'verification/event_probe.sv'
    return replace(sources, files=sources.files+(logical,), members=sources.members+(SourceMember(logical,Path(path),'source'),))


def context(spec, ports):
    return {'clock': {'port':'clk_i','edge':'posedge'},
            'reset': {'port':'rst_ni','kind':'asynchronous','active_level':0,'initial_cycles':2,'after_initial':'subject_to_timing'},
            'initial_state':'unconstrained',
            'comparison': {'outputs':[n for n,p in ports.items() if p['direction']=='output'], 'latency_cycles':0,
                           'sampling':'after_settle_each_microstep','start':'after_initial_reset'},
            'environment': {'constant_inputs':spec['constant_inputs'],'other_inputs':'unconstrained_binary','fairness':'none'},
            'timing':spec['timing']}


def miter(ports, proof_context, *, strengthened=False, version=2):
    text = build_miter(ports,proof_context).rsplit('endmodule',1)[0]
    names = iter(COVERS_V1[:2])
    text = re.sub(r'(?m)^(\s*)cover\(', lambda m:m[1]+'cover_'+next(names)+': cover(',text)
    tests = {
      'startup_stopped':'!fetch_enable_i && !__seq_gold_event_fetch_o && !scan_cg_en_i && !__seq_gold_event_gated_o',
      'fetch_clock':'fetch_enable_i && __seq_gold_event_fetch_o && !scan_cg_en_i && __seq_gold_event_gated_o',
      'scan_startup':'!__seq_gold_event_fetch_o && scan_cg_en_i && __seq_gold_event_gated_o',
      'sticky_debug_stopped':'!fetch_enable_i && !__seq_gold_event_fetch_o && !scan_cg_en_i && !__seq_gold_event_gated_o && __seq_gold_event_debug_o && !debug_req_i',
    }
    covers_for_version(version)
    if version == 2:
        # This is monitor history for a cover, not an environment assumption.
        # Never clear on reset: a scan pulse at ANY earlier sample excludes
        # this normal-fetch witness, including pulses during startup reset.
        text+='reg __event_scan_seen = 0;\nalways @($global_clock) if (scan_cg_en_i) __event_scan_seen <= 1;\n'
        tests['normal_fetch_no_scan']='!__event_scan_seen && !scan_cg_en_i && fetch_enable_i && __seq_gold_event_fetch_o && __seq_gold_event_gated_o'
    for name,test in tests.items():
        text+='always @* begin cover_'+name+': cover(__seq_ready && rst_ni && __seq_phase==3 && ('+test+')); end\n'
    if strengthened:
        # Assert, never assume, the candidate/reference state relation.
        text+='always @* if (__seq_ready) assert(__seq_gold_event_state_o == __seq_gate_event_state_o);\n'
    return text+'endmodule\n'


def validate_normal_fetch(replays, proof_context):
    """Check the original-source samples independently of the formal cover bit."""
    initial = proof_context['reset']['initial_cycles'] * 4
    for replay_index, replay in enumerate(replays):
        if replay.get('status') != 'PASS' or replay.get('internal_state_forced') is not False:continue
        rows = replay.get('samples', [])
        scan_seen = False
        for index, row in enumerate(rows):
            inputs = row.get('inputs', {})
            if inputs.get('scan_cg_en_i') not in (0, 1):break
            scan_seen = scan_seen or inputs['scan_cg_en_i'] == 1
            if scan_seen or index < max(initial, 2) or row.get('step') != index or index % 4 != 3:continue
            current, edge, low = (r.get('rtl_outputs', {}) for r in (row, rows[index-1], rows[index-2]))
            if inputs.get('rst_ni') != 1 or inputs.get('fetch_enable_i') != 1:continue
            if rows[index-1].get('inputs', {}).get('clk_i') != 1 or rows[index-2].get('inputs', {}).get('clk_i') != 0:continue
            valid = True
            for role in ('reference', 'candidate'):
                now, rise, before = current.get(role, {}), edge.get(role, {}), low.get(role, {})
                valid = valid and now.get('event_fetch_o') == now.get('event_gated_o') == 1
                valid = valid and rise.get('event_gated_o') == 1 and before.get('event_gated_o') == 0 and before.get('event_fetch_o') == 1
            if valid:
                return {'status':'PASS','trace':replay.get('trace'),'replay_index':replay_index,'step':index,'rising_step':index-1,
                        'scan_zero_from_step':0,'scan_zero_through_step':index,'fetch_latched_before_edge':True,
                        'scope':'Reachable scan-never-enabled startup fetch/gated edge in both original-source replays; not ISA/liveness'}
    return {'status':'UNKNOWN','reason':'No independently replayed normal fetch edge with scan=0 throughout the entire input prefix'}


def proof_progress(result, directory):
    """Report observed native progress without changing any formal verdict."""
    command=result.get('command', [])
    if len(command)<3:return {'stage':'UNKNOWN','formal_status_unchanged':result.get('status')}
    work=Path(directory)/command[2]
    evidence={}
    def read(relative):
        path=work/relative
        if not path.is_file() or path.stat().st_size>32*1024*1024:return ''
        evidence[str(path)]=sha256(path)
        return path.read_text(errors='replace')
    base=read('engine_0/logfile_basecase.txt');induction=read('engine_0/logfile_induction.txt');engine=read('engine_0/logfile.txt')
    checked=[int(n) for n in re.findall(r'Checking assertions in step (\d+)',base)]
    attempted=[int(n) for n in re.findall(r'Trying induction in step (\d+)',induction)]
    if result.get('status') in {'PASS','FAIL'}:stage='completed'
    elif base or induction:
        stage='induction' if re.search(r'Status: passed',base) and not result.get('induction_passed') else 'basecase_and_induction'
    elif engine:stage='solver'
    else:stage='model_preparation'
    return {'stage':stage,'formal_status_unchanged':result.get('status'), 'basecase_last_reported_step':max(checked,default=None),
            'basecase_passed':bool(re.search(r'Status: passed',base)), 'induction_attempted_steps':attempted,
            'native_work_directory':str(work),'evidence_sha256':evidence,
            'scope':'Observed progress only; a reported Checking step is not completion of that query; no proof acceptance or inferred root cause'}


def prepare(runner, name, snapshot):
    folder = runner.directory/'trials'/name
    folder.mkdir(parents=True,exist_ok=True)
    role = 'gold' if name=='reference' else 'gate'
    relative = str(folder.relative_to(runner.directory))
    script = folder/'prepare.ys'
    # Slang must resolve probe hierarchical references. This local recipe does
    # not change EDARunner's preserved-hierarchy default used by accepted flows.
    script.write_text(runner.read_source(snapshot).replace(' --keep-hierarchy','')
                      +f'hierarchy -check -top {TOP}\nproc\nflatten -noscopeinfo\nopt_dff\nopt_clean\nbwmuxmap\n'
                      +f'check -assert\nwrite_json {relative}/design.json\nrename {TOP} {role}_dut\nwrite_verilog -noattr {relative}/{role}.v\n')
    process = runner.command(['yosys','-Q','-T','-s',str(script.relative_to(runner.directory))],relative+'/prepare.log',measure_resources=True)
    if process['status']!='PASS': return process
    design=json.loads((folder/'design.json').read_text());module=design['modules'][TOP]
    inventory=build_clock_inventory(design,TOP)
    root=module['ports']['clk_i']['bits'];gated=module['ports']['event_gated_o']['bits'];reset=module['ports']['rst_ni']['bits']
    if root==gated or module.get('memories') or any('init' in n.get('attributes',{}) for n in module['netnames'].values()):
        raise ValueError('Core state/clock model outside the explicit event contract')
    state={n:c for n,c in module['cells'].items() if c['type'] in {'$adff','$dlatch'}}
    for c in state.values():
        if c['type']=='$adff':
            if c['connections']['CLK'] not in (root,gated) or int(c['parameters']['CLK_POLARITY'],2)!=1 or c['connections']['ARST']!=reset or int(c['parameters']['ARST_POLARITY'],2)!=0:
                raise ValueError('Uncovered core FF clock/reset')
        elif c['connections']['EN']!=root or int(c['parameters']['EN_POLARITY'],2)!=0:
            raise ValueError('Uncovered core latch phase')
    if inventory['state_cell_count']!=len(state) or sum(c['type']=='$dlatch' for c in state.values())!=1:
        raise ValueError('Unsupported additional core state')
    save_json(folder/'inventory.json',inventory)
    return {**process,'ports':port_signature(module),'state_bits':inventory['state_bit_count'],
            'state_cells':len(state),'state_names':sorted(state), 'native_json':str(folder/'design.json'),
            'verilog':str(folder/(role+'.v')), 'input_sha256':{str(p):sha256(p) for p in (script,folder/'design.json',folder/(role+'.v'),folder/'inventory.json')}}


def strengthen(runner, reference, candidate, name):
    designs=[json.loads(Path(x['native_json']).read_text()) for x in (reference,candidate)]
    modules=[d['modules'][TOP] for d in designs]
    states=[{n:c for n,c in m['cells'].items() if c['type'] in {'$adff','$dlatch'}} for m in modules]
    if set(states[0])!=set(states[1]):raise ValueError('Cannot match the actual core state cells')
    aliases=[]
    for module in modules:
        bits={}
        for net,n in module['netnames'].items():
            if not n.get('hide_name'):
                for index,bit in enumerate(n['bits']):bits.setdefault(bit,set()).add((net,index))
        aliases.append(bits)
    relation=[];vectors=[[],[]]
    for cell in sorted(states[0]):
        a,b=states[0][cell],states[1][cell]
        if a['type']!=b['type'] or len(a['connections']['Q'])!=len(b['connections']['Q']):
            raise ValueError('State relation changes cell type/width')
        for left,right in zip(a['connections']['Q'],b['connections']['Q']):
            common=aliases[0].get(left,set()) & aliases[1].get(right,set())
            if not common:raise ValueError('State relation lacks matching original named Q aliases')
            relation.append({'cell':cell,'reference_bit':left,'candidate_bit':right,'common_named_aliases':[list(x) for x in sorted(common)]})
            vectors[0].append(left);vectors[1].append(right)
    paths={};hashes={}
    for role,design,module,bits in zip(('gold','gate'),designs,modules,vectors):
        module['ports']['event_state_o']={'direction':'output','bits':bits}
        module['netnames']['event_state_o']={'hide_name':0,'bits':bits,'attributes':{}}
        folder=runner.directory/'state_models'/name/role;folder.mkdir(parents=True,exist_ok=True)
        save_json(folder/'instrumented.json',design)
        script=folder/'export.ys';rel=str(folder.relative_to(runner.directory))
        script.write_text(f'read_json {rel}/instrumented.json\nrename {TOP} {role}_dut\nwrite_verilog -noattr {rel}/{role}.v\n')
        process=runner.command(['yosys','-Q','-T','-s',str(script.relative_to(runner.directory))],rel+'/export.log',measure_resources=True)
        if process['status']!='PASS':raise ValueError('State-relation Verilog export failed')
        paths[role]=str((folder/(role+'.v')).relative_to(runner.directory))
        hashes.update({str(p):sha256(p) for p in (folder/'instrumented.json',script,folder/(role+'.v'))})
    target=runner.directory/'state_models'/name/'relation.json';save_json(target,{'kind':'asserted_auxiliary_invariant','assumed':False,'state_bits':len(relation),'mapping':relation});hashes[str(target)]=sha256(target)
    return {'paths':paths,'width':len(relation),'input_sha256':hashes}


def convert_original(runner, snapshot, name, converter):
    folder=runner.directory/'conversion'/name;folder.mkdir(parents=True,exist_ok=True)
    relative=str(folder.relative_to(runner.directory));converted=folder/'source.v'
    command=[str(converter), '--top='+TOP, '--write='+relative+'/source.v']
    command.extend('-I'+p for p in snapshot.include_directories())
    command.extend('-D'+k+('='+str(v) if v is not None else '') for k,v in snapshot.sources.defines.items())
    command.extend(snapshot.compiled_files())
    process=runner.command(command,relative+'/conversion.log',measure_resources=True)
    if process['status']!='PASS':return process,None
    members=tuple(SourceMember('original/'+m.relative_path,runner.directory/snapshot.prefix/m.relative_path,'dependency') for m in snapshot.sources.members)
    members+=(SourceMember('converted.v',converted,'source'),)
    sources=SourceSet(runner.directory,('converted.v',),tuple(m.relative_path for m in members[:-1]),(),{},members,snapshot.sources.revision)
    from rtl_engine.source_snapshot import create_snapshot
    result=create_snapshot(sources,runner.directory,'sv2v_'+name)
    return {**process,'original_snapshot_digest':snapshot.digest,'converted_sha256':sha256(converted),
            'input_sha256':{str(runner.directory/snapshot.prefix/m.relative_path):snapshot.file_hashes[m.relative_path] for m in snapshot.sources.members}
                            | {str(converter):sha256(converter),str(converted):sha256(converted)},
            'scope':'Pinned sv2v conversion of original full-source snapshots for four-state Icarus replay; no DUT init values inserted'},result

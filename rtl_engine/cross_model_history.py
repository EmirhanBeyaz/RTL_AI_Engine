"""Bound source/native D/control observations and assert-only history checks.

Inactive latch data is unobservable: compare it when either corresponding latch
is open. Q, enable, clock, reset and physical-output acceptance are not weakened.
This phase never promotes a local property to source/core equivalence.
"""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

from .alignment_partitions import load_alignment, read_state_witness
from .eda_runner import EDARunner
from .execution import save_json, sha256
from .native_formal import inspect_native_model, verify_native_binding
from .native_preparation import _folder, _miter, _bridge_formal
from .postmap_verification import port_signature
from .proof_diagnostics import assumption_record
from .sequential_results import classify_sby
from .state_alignment import alignment_miter
from .state_event_laws import build_event_observations


def build_cross_observations(raw, native, top):
    event = build_event_observations(raw, native, top)
    source = deepcopy(raw);target = event.pop('observed')
    controls = [];seen = {};data = []
    for row in event['cells']:
        con = raw['modules'][top]['cells'][row['cell']]['connections']
        for role, port in row['ports'].items():
            bits = con[role]
            source['modules'][top]['ports'][port] = dict(direction='output', bits=bits[:])
            source['modules'][top]['netnames'][port] = dict(hide_name=0, bits=bits[:], attributes={})
            if role == 'Q':continue  # Existing complete Q vector stays separate.
            item = dict(port=port, width=len(bits), cell=row['cell'], role=role, guard=None)
            if role == 'D':
                if row['type'] == '$dlatch':
                    item['guard'] = dict(enable=row['ports']['EN'], polarity=int(row['parameters']['EN_POLARITY'], 2))
                data.append(item)
            else:
                key = (role, tuple(bits), tuple(target['modules'][top]['ports'][port]['bits']))
                if key not in seen:
                    seen[key] = len(controls)
                    controls.append(dict(id=f'control_{len(controls):03d}', observations=[item], consumers=[]))
                controls[seen[key]]['consumers'].append(dict(cell=row['cell'], role=role, port=port))
    groups = [*controls, dict(id='data', observations=data, consumers=[])]
    if port_signature(source['modules'][top]) != port_signature(target['modules'][top]):
        raise ValueError('Cross observation interfaces differ')
    return dict(schema_version=1, kind='source_native_cross_history_observations', top=top,
                state_bits=event['state_bits'], state_cells=event['state_cells'], groups=groups,
                event_observations=event['observations'], source=source, native=target)


def prepare_cross_history(runner, parent_receipt, *, relative):
    folder = _folder(runner, relative);parent = load_alignment(parent_receipt)
    if runner.config.proof_context != parent['proof_context']:
        raise ValueError('Cross history environment differs from parent')
    top = parent['observed_model']['top'];original = Path(parent['plan_path']).parent
    plan = build_cross_observations(json.loads((original/'source.json').read_text()),
        json.loads(Path(parent['observed_model']['path']).read_text()), top)
    for role in ('source', 'native'):save_json(folder/(role+'.json'), plan.pop(role))
    model = dict(path=str(folder/'native.json'), sha256=sha256(folder/'native.json'), top=top)
    inspect_native_model(model['path'], model['sha256'], top)
    script = folder/'export.ys';rel = str(folder.relative_to(runner.directory.resolve()))
    script.write_text(f'read_json {rel}/source.json\nrename {top} gold_dut\nwrite_verilog -noattr {rel}/source.v\n')
    plan.update(parent=deepcopy(parent_receipt), model=model, source_verilog=str(folder/'source.v'),
                ports=port_signature(json.loads((folder/'source.json').read_text())['modules'][top]),
                proof_context=deepcopy(parent['proof_context']))
    save_json(folder/'plan.json', plan)
    automation=folder/'cross_model_history.py';automation.write_bytes(Path(__file__).read_bytes())
    inputs = {parent_receipt['path']: parent_receipt['sha256'],
              **{str(p):sha256(p) for p in (folder/'source.json',folder/'native.json',folder/'plan.json',script,automation)}}
    save_json(folder/'derivation_binding.json', inputs)
    export = runner.command(['yosys','-Q','-T','-s',rel+'/export.ys'],rel+'/export.log')
    if export['status'] != 'PASS':raise ValueError('Cross source export failed: '+export['status'])
    if any(sha256(Path(p))!=h for p,h in inputs.items()):raise ValueError('Cross first derivation input changed')
    inputs[str(folder/'derivation_binding.json')] = sha256(folder/'derivation_binding.json')
    inputs[str(folder/'source.v')] = sha256(folder/'source.v')
    for path in [folder/'export.log',folder/'export.command.json',Path(export['executable'])]:
        inputs[str(path)]=sha256(path)
    save_json(folder/'first_binding.json',inputs)
    receipt = dict(path=str(folder/'first_binding.json'), sha256=sha256(folder/'first_binding.json'))
    load_cross_history(receipt)
    return receipt


def load_cross_history(receipt):
    seal=Path(receipt['path'])
    if sha256(seal) != receipt['sha256']:raise ValueError('Cross first binding SHA differs')
    inputs=json.loads(seal.read_text())
    if not inputs or any(not Path(p).is_file() or sha256(Path(p))!=h for p,h in inputs.items()):
        raise ValueError('Cross first input/export changed')
    folder=seal.parent;plan=json.loads((folder/'plan.json').read_text());parent=load_alignment(plan['parent'])
    top=parent['observed_model']['top'];original=Path(parent['plan_path']).parent
    expected=build_cross_observations(json.loads((original/'source.json').read_text()),
        json.loads(Path(parent['observed_model']['path']).read_text()),top)
    for role in ('source','native'):
        if json.loads((folder/(role+'.json')).read_text())!=expected.pop(role):
            raise ValueError('Cross observations changed source/native logic, init or ports')
    if any(plan[k]!=v for k,v in expected.items()):raise ValueError('Cross observation metadata differs')
    model=dict(path=str(folder/'native.json'),sha256=sha256(folder/'native.json'),top=top)
    if (plan['model']!=model or plan['source_verilog']!=str(folder/'source.v')
            or plan['proof_context']!=parent['proof_context']
            or plan['ports']!=port_signature(json.loads((folder/'source.json').read_text())['modules'][top])):
        raise ValueError('Cross model, interface or environment binding differs')
    return plan


def _selection(plan, group_id):
    if group_id=='joint':return [x for g in plan['groups'] for x in g['observations']]
    group=next((g for g in plan['groups'] if g['id']==group_id),None)
    if group is None:raise ValueError('Unknown cross history obligation')
    return group['observations']


def cross_miter(plan, group_id, *, mode='prove'):
    if mode not in ('prove','cover'):raise ValueError('Unsupported cross history mode')
    ctx=deepcopy(plan['proof_context'])
    if group_id!='joint':ctx['comparison']['outputs']=[]
    text=alignment_miter(_miter(plan['ports'],ctx),plan['ports'],ctx)
    if mode=='cover':return _miter(plan['ports'],ctx)
    selection=_selection(plan,group_id);width=sum(x['width'] for x in selection)
    if width<1:raise ValueError('Empty cross history obligation')
    expressions={role:[] for role in ('gold','gate')}
    for item in selection:
        guard=item['guard']
        condition=None
        if guard:
            op='' if guard['polarity'] else '!'
            condition=' || '.join(op+'__seq_'+role+'_'+guard['enable'] for role in expressions)
        for role in expressions:
            signal='__seq_'+role+'_'+item['port']
            expressions[role].append(f"(({condition}) ? {signal} : {item['width']}'d0)" if condition else signal)
    lines=[]
    for role in expressions:
        lines.append(f'wire [{width-1}:0] partition_{role} = {{'+', '.join(reversed(expressions[role]))+'};')
    lines += ['reg __cross_valid = 0;', 'always @($global_clock) __cross_valid <= 1;',
        'always @* if (__seq_ready) assert(partition_gold == partition_gate);',
        'always @($global_clock) if (__cross_valid && __seq_ready && $past(__seq_ready))',
        '  assert($past(partition_gold) == $past(partition_gate));']
    return text[:-len('endmodule\n')]+'\n'.join(lines)+'\nendmodule\n'


def verify_cross_phase(result):
    try:
        seal=Path(result['first_binding']['path'])
        if sha256(seal)!=result['first_binding']['sha256'] or json.loads(seal.read_text())!=result['input_sha256']:
            raise ValueError('Cross phase first ledger differs')
        if any(not Path(p).is_file() or sha256(Path(p))!=h for p,h in result['input_sha256'].items()):
            raise ValueError('Cross phase first input/evidence changed')
        request=json.loads((seal.parent/'request.json').read_text())
        for key in ('paired','group_id','target_model','mode'):
            if request[key]!=result[key]:raise ValueError('Cross phase metadata differs from first request')
        plan=load_cross_history(request['paired']);proof=result['proof']
        if (result['source_equivalence']!={'status':'NOT_RUN'} or result['normalization_equivalence']!={'status':'NOT_RUN'}
                or result['full_core_acceptance']!='NOT_RUN' or result['affects_parent_acceptance']
                or result['optimization_success'] or result['best'] is not None or result['comparison_key'] is not None
                or result['measurement']!={'status':'NOT_RUN'}
                or result['original_model']!=(request['target_model']==plan['model'])):
            raise ValueError('Cross phase cannot promote its scope or model identity')
        if verify_native_binding(proof)['status']!='PASS':raise ValueError('Cross native binding differs')
        if json.loads((seal.parent/'proof/formal_result.json').read_text())!=proof:
            raise ValueError('Cross proof metadata differs from first native result')
        if (seal.parent/'proof/miter.sv').read_text()!=cross_miter(plan,request['group_id'],mode=request['mode']):
            raise ValueError('Cross canonical miter differs')
        model=request['target_model'];work=seal.parent/'proof'/request['mode']
        if (proof['mode']!=request['mode'] or proof['expected_input_sha256'].get(model['path'])!=model['sha256']
                or proof['native_copy_sources'].get(str(work/'src/gate.json'))!=str(seal.parent/'proof/gate.json')
                or proof['expected_input_sha256'].get(str(seal.parent/'proof/gate.json'))!=model['sha256']
                or proof['expected_input_sha256'].get(plan['source_verilog'])!=sha256(Path(plan['source_verilog']))):
            raise ValueError('Cross native proof uses a different source, target or mode')
        native=classify_sby(seal.parent/'proof'/request['mode'],proof['returncode'],mode=request['mode'],timed_out=proof['status']=='TIMEOUT')
        if native['status']!=proof['status']:raise ValueError('Cross native verdict differs')
        if result['status']=='PASS' and request['mode']=='prove' and not (native['basecase_passed'] and native['induction_passed']):
            raise ValueError('Cross PASS lacks base/induction')
        if result['status']!=proof['status'] and not (result['status']=='UNKNOWN' and proof['status']=='FAIL'):
            raise ValueError('Cross returned status differs from native evidence')
        if proof['status']=='FAIL':
            width=sum(x['width'] for x in _selection(plan,request['group_id']))
            witness=read_state_witness(proof['counterexamples'][0],width)
            if result.get('witness')!=witness or (result['status']=='FAIL' and witness['status']!='PASS'):
                raise ValueError('Cross FAIL lacks a bound known post-reset observation witness')
        return dict(status='PASS')
    except (ValueError,OSError,KeyError,TypeError) as error:return dict(status='ERROR',reason=str(error))


def prove_cross_history(runner, paired, group_id, *, relative, target_model=None, mode='prove'):
    folder=_folder(runner,relative)
    result=dict(schema_version=1,kind='source_native_cross_history_obligation',status='ERROR',
        source_equivalence={'status':'NOT_RUN'},normalization_equivalence={'status':'NOT_RUN'},
        full_core_acceptance='NOT_RUN',affects_parent_acceptance=False,optimization_success=False,
        best=None,comparison_key=None,measurement={'status':'NOT_RUN'},
        counterexample_scope='Observed source/native internal relation; original RTL functional replay NOT_RUN')
    try:
        plan=load_cross_history(paired);_selection(plan,group_id)
        if mode=='cover' and group_id!='joint':raise ValueError('Reset covers use the complete joint context')
        if runner.config.proof_context!=plan['proof_context']:raise ValueError('Cross runner environment differs')
        model=target_model or plan['model']
        if model['top']!=plan['model']['top'] or inspect_native_model(model['path'],model['sha256'],model['top'])['ports']!=plan['ports']:
            raise ValueError('Cross target interface differs')
        ctx=deepcopy(plan['proof_context'])
        if group_id!='joint':ctx['comparison']['outputs']=[]
        local=EDARunner(SimpleNamespace(**{**vars(runner.config),'proof_context':ctx}),runner.directory)
        source=Path(plan['source_verilog']);prepared=dict(processed_verilog=str(source),artifact_sha256={str(source):sha256(source)})
        expected=cross_miter(plan,group_id,mode=mode)
        if assumption_record(expected)!=assumption_record(_miter(plan['ports'],plan['proof_context'])):
            raise ValueError('Cross history changed environmental assumptions')
        automation=folder/'cross_model_history.py';automation.write_bytes(Path(__file__).read_bytes())
        request=dict(paired=deepcopy(paired),group_id=group_id,target_model=deepcopy(model),mode=mode)
        save_json(folder/'request.json',request)
        first={paired['path']:paired['sha256'],str(automation):sha256(automation),str(folder/'request.json'):sha256(folder/'request.json')}
        save_json(folder/'request_binding.json',first);first[str(folder/'request_binding.json')]=sha256(folder/'request_binding.json')
        proof=_bridge_formal(local,prepared,model,plan['ports'],mode,folder/'proof',
            miter_extension=(lambda text,ports:expected) if mode=='prove' else None)
        first.update(proof['expected_input_sha256']);first.update(proof['evidence_sha256'])
        first.update({p:sha256(Path(p)) for p in [*proof.get('counterexamples',[]),*proof.get('cover_traces',[])]})
        first[str(folder/'proof/formal_result.json')]=sha256(folder/'proof/formal_result.json')
        save_json(folder/'first_binding.json',first)
        result.update(**request,status=proof['status'],proof=proof,input_sha256=first,
            first_binding=dict(path=str(folder/'first_binding.json'),sha256=sha256(folder/'first_binding.json')),
            original_model=model==plan['model'])
        if proof['status']=='FAIL':
            result['witness']=read_state_witness(proof['counterexamples'][0],sum(x['width'] for x in _selection(plan,group_id)))
            if result['witness']['status']!='PASS':result['status']='UNKNOWN'
        result['artifact_binding']=verify_cross_phase(result)
        if result['artifact_binding']['status']!='PASS':raise ValueError(result['artifact_binding']['reason'])
    except (ValueError,OSError,KeyError,TypeError) as error:result.update(status='ERROR',reason=f'{type(error).__name__}: {error}')
    save_json(folder/'result.json',result)
    return result

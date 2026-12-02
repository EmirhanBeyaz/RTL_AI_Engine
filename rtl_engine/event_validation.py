"""Bound event proofs and source replay for the pausable-root pilot."""
from pathlib import Path
import json
import re
from .execution import sha256,save_json
from .sequential_results import classify_sby
from .root_clock_events import validate_root_samples


def event_proof(runner, gold, gate, miter, relative, *, mode='prove', depth=48):
    folder=runner.directory/relative;folder.mkdir(parents=True,exist_ok=False)
    for source,name in [(Path(gold),'gold.v'),(Path(gate),'gate.v')]:
        (folder/name).write_bytes(source.read_bytes())
    (folder/'miter.sv').write_text(miter)
    (folder/'check.sby').write_text(f'[options]\nmode {mode}\ndepth {depth}\nmulticlock on\n[engines]\nsmtbmc bitwuzla\n[script]\nread_verilog -formal -sv gold.v gate.v miter.sv\nprep -top rtl_engine_root_miter\n[files]\n{relative}/gold.v\n{relative}/gate.v\n{relative}/miter.sv\n')
    first={str(p):sha256(p) for p in [Path(gold),Path(gate),folder/'gold.v',folder/'gate.v',folder/'miter.sv',folder/'check.sby']}
    save_json(folder/'input_binding.json',first)
    proc=runner.command(['sby','-d',str((folder/'check').relative_to(runner.directory)),str((folder/'check.sby').relative_to(runner.directory))],str((folder/'check.log').relative_to(runner.directory)),measure_resources=True)
    native=classify_sby(folder/'check',proc['returncode'],mode=mode,timed_out=proc['status']=='TIMEOUT')
    binding=all(sha256(Path(p))==h for p,h in first.items()) and all((folder/'check/src'/n).is_file() and sha256(folder/'check/src'/n)==sha256(folder/n) for n in ('gold.v','gate.v','miter.sv'))
    evidence={str(p):sha256(p) for p in (folder/'check').rglob('*') if p.is_file()}
    save_json(folder/'evidence_binding.json',evidence)
    result=dict(**native,process=proc,artifact_binding={'status':'PASS' if binding else 'ERROR'},
        input_binding=dict(path=str(folder/'input_binding.json'),sha256=sha256(folder/'input_binding.json')),
        evidence_binding=dict(path=str(folder/'evidence_binding.json'),sha256=sha256(folder/'evidence_binding.json')),
        cover_traces=[str(p) for p in sorted((folder/'check/engine_0').glob('trace*.vcd'))] if mode=='cover' else [],
        source_equivalence='NOT_RUN',full_core_acceptance='NOT_RUN')
    if not binding:result['status']='ERROR'
    save_json(folder/'result.json',result)
    return result


def read_root_trace(path, ports, context):
    path=Path(path)
    if path.stat().st_size>32*1024*1024:raise ValueError('Event trace too large')
    required={n:p['width'] for n,p in ports.items() if p['direction']=='input'}
    required.update({'__root_advance':1,'__root_phase':2,'__root_ready':1})
    outputs=[n for n,p in ports.items() if p['direction']=='output']
    for role in ('gold','gate'):
        required.update({'__seq_'+role+'_'+n:ports[n]['width'] for n in outputs})
    names={};scope=[];step=None;values={};rows=[]
    def finish():
        if step not in values or not any(code in values for code,_ in names.values()):return
        row={}
        for n,w in required.items():
            code,width=names.get(n,(None,None));bits=values.get(code,'')
            if width!=w or len(bits)!=w or set(bits)-set('01'):raise ValueError('Missing/unknown event signal '+n)
            row[n]=int(bits,2)
        bits=values[step]
        if not bits or set(bits)-set('01') or int(bits,2)!=len(rows):raise ValueError('Non-contiguous event trace')
        rows.append(dict(step=len(rows),phase=row['__root_phase'],ready=row['__root_ready'],
            inputs={n:row[n] for n in required if n in ports and ports[n]['direction']=='input'}|{'__root_advance':row['__root_advance']},
            formal_outputs={r:{n:row['__seq_'+r+'_'+n] for n in outputs} for r in ('gold','gate')}))
    for line in path.read_text().splitlines():
        words=line.split()
        if line.startswith('$scope'):scope.append(words[2])
        elif line.startswith('$upscope'):scope.pop()
        elif line.startswith('$var'):
            if words[4]=='smt_step' and not scope:step=words[3]
            if scope==['rtl_engine_root_miter'] and words[4] in required:
                if words[4] in names:raise ValueError('Duplicate trace signal')
                names[words[4]]=(words[3],int(words[2]))
        elif line.startswith('#'):finish();values={}
        elif len(words)==2 and line.startswith('b'):values[words[1]]=words[0][1:]
    finish();validate_root_samples(rows,context)
    if not rows:raise ValueError('No event samples')
    return rows


def replay_root(runner, snapshots, ports, context, trace, relative, *, require_mismatch=False, concrete_candidate=False):
    folder=runner.directory/relative;folder.mkdir(parents=True,exist_ok=False)
    try:rows=read_root_trace(trace,ports,context)
    except (ValueError,OSError) as exc:return dict(status='UNKNOWN',reason=str(exc))
    inputs=[n for n,p in ports.items() if p['direction']=='input'];outputs=[n for n,p in ports.items() if p['direction']=='output']
    lines=['`timescale 1ns/1ps','module replay_tb;']
    for n in inputs:lines.append(f'reg [{ports[n]["width"]-1}:0] {n};')
    for n in outputs:lines.append(f'wire [{ports[n]["width"]-1}:0] {n};')
    params=','.join(f'.{n}({v})' for n,v in sorted(runner.config.parameters.items()))
    lines.append(runner.config.top+(f' #({params})' if params else '')+' dut('+','.join(f'.{n}({n})' for n in [*inputs,*outputs])+');')
    lines.append('initial begin')
    for row in rows:
        for n in inputs:lines.append(f"  {n}={ports[n]['width']}'d{row['inputs'][n]};")
        lines += ['  #2;',f'  $display("EVENT {row["step"]} '+' '.join('%b' for _ in outputs)+'",'+','.join(outputs)+');','  #1;']
    lines+=['$finish; end','endmodule',''];(folder/'replay_tb.sv').write_text('\n'.join(lines))
    first={str(Path(trace)):sha256(Path(trace)),str(folder/'replay_tb.sv'):sha256(folder/'replay_tb.sv')};observed={}
    for role,snapshot in snapshots.items():
        tb=folder/'replay_tb.sv'
        if concrete_candidate and role=='candidate' and params:
            tb=folder/'candidate_tb.sv'
            original=(folder/'replay_tb.sv').read_text()
            old=runner.config.top+f' #({params}) dut('
            if original.count(old)!=1:raise ValueError('Mapped replay instantiation is ambiguous')
            tb.write_text(original.replace(old,runner.config.top+' dut(',1))
            first[str(tb)]=sha256(tb)
        first.update({str(runner.directory/snapshot.prefix/n):h for n,h in snapshot.file_hashes.items()})
        binary=folder/(role+'.vvp');args=['iverilog','-g2012','-s','replay_tb','-o',str(binary)]
        args += ['-I'+n for n in snapshot.include_directories()]
        args += ['-D'+k+('='+str(v) if v is not None else '') for k,v in snapshot.sources.defines.items()]
        args += [*snapshot.compiled_files(),str(tb)]
        compiled=runner.command(args,str((folder/(role+'_compile.log')).relative_to(runner.directory)))
        if compiled['status']!='PASS':return dict(status=compiled['status'],reason='Original-source compilation failed')
        first[str(binary)]=sha256(binary)
        executed=runner.command(['vvp',str(binary)],str((folder/(role+'.log')).relative_to(runner.directory)))
        if executed['status']!='PASS':return dict(status=executed['status'],reason='Original-source replay failed')
        samples={}
        for line in Path(executed['log']).read_text().splitlines():
            if not line.startswith('EVENT '):continue
            fields=line.split();i=int(fields[1]);tokens=fields[2:]
            if len(tokens)!=len(outputs) or i in samples:raise ValueError('Malformed replay row')
            sample={}
            for n,t in zip(outputs,tokens):
                if len(t)!=ports[n]['width'] or set(t)-set('01xz'):return dict(status='UNKNOWN',reason='Malformed original-source output')
                if set(t)-set('01'):
                    if rows[i]['ready']:return dict(status='UNKNOWN',reason='Unknown original-source output after comparison start')
                    sample[n]=None  # Preserve unknown startup; never force a DUT initial value.
                else:sample[n]=int(t,2)
            samples[i]=sample
        if set(samples)!=set(range(len(rows))):return dict(status='ERROR',reason='Replay sample count differs')
        observed[role]=samples
    mismatches=[]
    for row in rows:
        i=row['step']
        if not row['ready']:continue
        for role,native in [('reference','gold'),('candidate','gate')]:
            if observed[role][i]!=row['formal_outputs'][native]:return dict(status='ERROR',reason='Native/source outputs disagree',step=i,role=role)
        if row['ready'] and observed['reference'][i]!=observed['candidate'][i]:mismatches.append(i)
    unchanged=all(sha256(Path(p))==h for p,h in first.items())
    status='PASS' if unchanged and (bool(mismatches) if require_mismatch else not mismatches) else 'UNKNOWN'
    result=dict(status=status,trace=str(trace),input_sha256=first,samples=rows,observed_outputs=observed,mismatch_steps=mismatches,
        internal_state_forced=False,scope='Original source snapshots under recorded binary root/reset/data events')
    save_json(folder/'result.json',result);return result

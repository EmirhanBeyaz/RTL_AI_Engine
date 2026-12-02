"""Verify the measured mapped Verilog against its own source RTL snapshot."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import re

from .execution import save_json, sha256

MODEL_RECIPE = """read_liberty -ignore_miss_func inputs/measurement/library.lib
write_json {output}/models.json
write_verilog -noattr {output}/models.v
"""

def contract(config):
    return {"schema_version": 1, "implementation_sha256": sha256(Path(__file__)),
            "scope": "each RTL snapshot versus its measured mapped Verilog; all output bits; zero-delay functional cells",
            "model_recipe": MODEL_RECIPE, "comb_backend": "SBY prove depth=1, smtbmc bitwuzla, stateless all-output equality",
            "semantics": "Yosys formal binary functional semantics; not four-state/timing simulation equivalence",
            "sequential_context": getattr(config, "proof_context", None),
            "missing_used_model": "ERROR", "sequential_backend": "SBY base case and induction plus cover; original RTL/mapped replay on FAIL"}


def port_signature(module):
    return {n:{"direction":p["direction"], "width":len(p["bits"]), "signed":p.get("signed",0)}
            for n,p in module.get("ports",{}).items()}


def check_models(design, top, models, library=None):
    used = sorted({c['type'] for c in design['modules'][top].get('cells',{}).values()})
    for kind in used:
        if library is not None and library['cells'][kind].get('has_three_state'):
            raise ValueError(f'Tri-state functional models are outside this proof contract: {kind}')
        model = models['modules'].get(kind)
        if model is None or any(str(model.get('attributes',{}).get(k,'0')).strip('0') for k in ('blackbox','whitebox')):
            raise ValueError(f'Missing functional model for used cell: {kind}')
        for cell in design['modules'][top]['cells'].values():
            if cell['type'] != kind:
                continue
            for pin,bits in cell['connections'].items():
                port=model.get('ports',{}).get(pin)
                if port is None or len(port['bits']) != len(bits) or port['direction'] not in {'input','output'}:
                    # Yosys may omit an unconnected output pin in the Verilog.
                    if port and port['direction']=='output' and not bits:
                        continue
                    raise ValueError(f'Unsupported functional pin/width: {kind}.{pin}')
    return {'status':'PASS','used_cell_types':used,'covered_cell_types':used,
            'policy':'Unused cells without functions may be omitted; every used model must exist and flatten without blackboxes'}


def comb_miter(ports):
    inputs=[n for n,p in ports.items() if p['direction']=='input']
    outputs=[n for n,p in ports.items() if p['direction']=='output']
    lines=['module rtl_engine_postmap_miter('+', '.join('in_'+n for n in inputs)+');']
    for n in inputs:lines.append(f"input wire [{ports[n]['width']-1}:0] in_{n};")
    for role in ('gold','gate'):
        for n in outputs:lines.append(f"wire [{ports[n]['width']-1}:0] {role}_{n};")
        wires=[f'.{n}(in_{n})' for n in inputs]+[f'.{n}({role}_{n})' for n in outputs]
        lines.append(f'{role}_dut {role}('+', '.join(wires)+');')
    lhs=', '.join('gold_'+n for n in outputs);rhs=', '.join('gate_'+n for n in outputs)
    lines.extend([f'always @* assert({{{lhs}}} == {{{rhs}}});','endmodule',''])
    return '\n'.join(lines)


def witness_inputs(trace, ports):
    names,widths,values={},{},{}
    for line in trace.read_text().splitlines():
        words=line.split()
        if line.startswith('$var'):
            names[words[3]],widths[words[3]]=words[4].lstrip('\\'),int(words[2])
        elif line.startswith('b') and len(words)==2:
            values[words[1]]=words[0][1:]
        elif line and line[0] in '01xzXZ' and line[1:] in names:
            values[line[1:]]=line[0]
    signals={names[k]:(widths[k],v) for k,v in values.items() if k in names}
    inputs={}
    for name,p in ports.items():
        if p['direction']!='input':continue
        item=signals.get('in_'+name)
        if item is None or item[0]!=p['width'] or not item[1] or len(item[1])>p['width'] or set(item[1])-set('01'):
            raise ValueError('Post-map witness lacks a complete defined primary-input vector')
        inputs[name]=int(item[1],2)
    return inputs


def replay_comb(runner, snapshot, ports, relative, trace, mapped_read):
    from .eda_runner import parse_eval_outputs
    try:
        inputs=witness_inputs(trace,ports)
    except ValueError as error:
        return {'status':'UNKNOWN','reason':str(error),'trace':str(trace)}
    outputs=sorted(n for n,p in ports.items() if p['direction']=='output')
    settings=' '.join(f"-set {n} {ports[n]['width']}'d{v}" for n,v in sorted(inputs.items()))
    show=' '.join('-show '+n for n in outputs)
    observed={}
    for role,read in [('reference',runner.read_source(snapshot)),('candidate',mapped_read)]:
        script=runner.directory/relative/f'replay_{role}.ys'
        script.write_text(read+f'prep -top {runner.config.top} -flatten\neval {settings} {show}\n')
        process=runner.command(['yosys','-Q','-T','-s',str(script.relative_to(runner.directory))],f'{relative}/replay_{role}.log')
        if process['status']!='PASS':
            return {'status':process['status'],'reason':'Post-map witness replay tool failed','trace':str(trace)}
        try:
            observed[role]=parse_eval_outputs(Path(process['log']).read_text(),ports,outputs)
        except ValueError as error:
            return {'status':'UNKNOWN','reason':str(error),'trace':str(trace)}
    mismatches=[n for n in outputs if observed['reference'][n]!=observed['candidate'][n]]
    result={'status':'PASS' if mismatches else 'UNKNOWN','inputs':inputs,'outputs':observed,
            'mismatched_outputs':mismatches,'trace':str(trace),
            'replay_scope':'original RTL snapshot versus measured mapped Verilog and Liberty-derived functional models'}
    save_json(runner.directory/relative/'counterexample.json',result)
    return result


def verify_postmap(runner, name, snapshot, ports, mapped_relative, *, output_relative=None):
    from .technology_measurement import mapped_area
    relative=output_relative or f'{mapped_relative}/postmap'
    folder=runner.directory/relative;folder.mkdir(parents=True,exist_ok=True)
    mapped=runner.directory/mapped_relative
    spec=runner.config.measurement
    ports={n:{**p,'signed':p.get('signed',0)} for n,p in ports.items()}
    result={'schema_version':1,'status':'ERROR','scope':contract(runner.config)['scope'],
            'source_snapshot_sha256':snapshot.digest,'library_sha256':spec.technology['liberty_sha256'],
            'model_import':{'status':'SKIPPED'},'representation_check':{'status':'SKIPPED'},
            'preparation':{'status':'SKIPPED'},'proof':{'status':'SKIPPED'},'artifact_sha256':{}}
    inputs=[mapped/'netlist.v',mapped/'netlist.json',mapped/'stat.json',runner.directory/'inputs/measurement/library.lib']

    def record(paths):
        for p in paths:
            result['artifact_sha256'][str(p.relative_to(runner.directory))]=sha256(p)

    def unchanged():
        return (snapshot.unchanged(runner.directory) and spec.unchanged()
                and sha256(runner.directory/'inputs/measurement/library.lib')==spec.technology['liberty_sha256'] and all(
            (runner.directory/p).is_file() and sha256(runner.directory/p)==h for p,h in result['artifact_sha256'].items())
                )

    def command(script_name,text,log_name):
        script=folder/script_name;script.write_text(text)
        record([script])
        return runner.command(['yosys','-Q','-T','-s',str(script.relative_to(runner.directory))],f'{relative}/{log_name}')

    try:
        if sha256(runner.directory/'inputs/measurement/library.lib')!=spec.technology['liberty_sha256']:
            raise ValueError('Post-map Liberty snapshot differs from the pinned source')
        record(inputs)
        original=json.loads((mapped/'netlist.json').read_text())
        original_stat=json.loads((mapped/'stat.json').read_text())
        import_text=(f'read_liberty -lib inputs/measurement/library.lib\nread_verilog {mapped_relative}/netlist.v\n'
                     f'hierarchy -check -top {runner.config.top}\ncheck -assert\n'
                     f'tee -o {relative}/parsed_stat.json stat -json -liberty inputs/measurement/library.lib\n'
                     f'write_json {relative}/parsed_netlist.json\n')
        parsed=command('representation.ys',import_text,'representation.log');result['representation_check']=parsed
        if parsed['status']!='PASS':
            result.update(status=parsed['status'],reason='Measured Verilog could not be imported');return result
        actual=json.loads((folder/'parsed_netlist.json').read_text())
        actual_stat=json.loads((folder/'parsed_stat.json').read_text())
        expected_area=mapped_area(original,original_stat,runner.config.top,spec.liberty_data)
        if mapped_area(actual,actual_stat,runner.config.top,spec.liberty_data)!=expected_area or port_signature(actual['modules'][runner.config.top])!=ports:
            raise ValueError('Measured Verilog cell inventory/area/ports disagree with mapping JSON')
        if any(b in ('x','z') for p in actual['modules'][runner.config.top]['ports'].values()
               if p['direction']=='output' for b in p['bits']):
            result.update(status='UNKNOWN',reason='Undefined top-level mapped output is outside the binary proof contract');return result
        models=command('models.ys',MODEL_RECIPE.format(output=relative),'models.log');result['model_import']=models
        if models['status']!='PASS':
            result.update(status=models['status'],reason='Functional Liberty import failed');return result
        result['model_coverage']=check_models(actual,runner.config.top,json.loads((folder/'models.json').read_text()),spec.liberty_data)
        record([folder/'models.v',folder/'models.json'])
        mapped_read=f'read_verilog {relative}/models.v {mapped_relative}/netlist.v\n'
        clean='proc\nflatten -noscopeinfo\nopt_clean\ncheck -assert\n'
        read=runner.read_source(snapshot)+f'hierarchy -check -top {runner.config.top}\n'+clean
        read+=f'write_json {relative}/gold.json\nrename {runner.config.top} gold_dut\nwrite_verilog -noattr {relative}/gold.v\ndesign -stash original\n'
        read+=mapped_read+f'hierarchy -check -top {runner.config.top}\n'+clean
        read+=f'write_json {relative}/gate.json\nrename {runner.config.top} gate_dut\nwrite_verilog -noattr {relative}/gate.v\n'
        prepared=command('prepare.ys',read,'prepare.log');result['preparation']=prepared
        if prepared['status']!='PASS':
            result.update(status=prepared['status'],reason='Post-map formal preparation failed');return result
        gold=json.loads((folder/'gold.json').read_text());gate=json.loads((folder/'gate.json').read_text())
        if port_signature(gold['modules'][runner.config.top])!=ports or port_signature(gate['modules'][runner.config.top])!=ports:
            raise ValueError('Prepared post-map interfaces differ from original RTL')
        if any(b in ('x','z') for p in gold['modules'][runner.config.top]['ports'].values()
               if p['direction']=='output' for b in p['bits']):
            result.update(status='UNKNOWN',reason='Undefined top-level RTL output is outside the binary proof contract');return result
        record([folder/'gold.v',folder/'gate.v'])
        if hasattr(runner.config,'proof_context'):
            from .eda_runner import EDARunner
            from .sequential_contract import validate_design
            from .sequential_runner import run_formal,replay_counterexample
            context=deepcopy(runner.config.proof_context)
            context['comparison']['outputs']=sorted(n for n,p in ports.items() if p['direction']=='output')
            validate_design(gold,runner.config.top,context);validate_design(gate,runner.config.top,context)
            proxy=EDARunner(replace(runner.config,proof_context=context),runner.directory,env=runner.env)
            result['proof_context']=context
            result['reachability']=run_formal(proxy,name,ports,'cover',relative=relative,gold_path=f'{relative}/gold.v',gate_path=f'{relative}/gate.v')
            if result['reachability']['status']!='PASS':
                result.update(status=result['reachability']['status'],reason='Post-reset mapped comparison was not reachable');return result
            proof=run_formal(proxy,name,ports,'prove',relative=relative,gold_path=f'{relative}/gold.v',gate_path=f'{relative}/gate.v')
            result['proof']=proof
            if proof['status']=='FAIL':
                result['counterexample_replay']=replay_counterexample(proxy,name,{'reference':snapshot,name:snapshot},ports,proof,
                    relative=relative,gate_files=[f'{relative}/models.v',f'{mapped_relative}/netlist.v'])
            record([folder/'miter.sv',folder/'cover.sby',folder/'prove.sby'])
        else:
            for module in (gold['modules'][runner.config.top],gate['modules'][runner.config.top]):
                if module.get('memories') or any(not c['type'].startswith('$') or re.search(r'ff|latch|mem|any|assert|assume',c['type'],re.I) for c in module.get('cells',{}).values()):
                    raise ValueError('State, memory, blackbox or formal cells outside combinational post-map scope')
            from .sequential_results import classify_sby
            (folder/'comb_miter.sv').write_text(comb_miter(ports))
            config=folder/'proof.sby'
            config.write_text('[options]\nmode prove\ndepth 1\n[engines]\nsmtbmc bitwuzla\n[script]\n'
                              'read_verilog -formal -sv gold.v gate.v comb_miter.sv\nprep -top rtl_engine_postmap_miter\n'
                              f'[files]\n{relative}/gold.v\n{relative}/gate.v\n{relative}/comb_miter.sv\n')
            record([config,folder/'comb_miter.sv'])
            process=runner.command(['sby','-d',f'{relative}/proof',str(config.relative_to(runner.directory))],f'{relative}/proof.log')
            proof={**process,**classify_sby(folder/'proof',process['returncode'],timed_out=process['status']=='TIMEOUT')}
            proof['method']='Stateless all-output SMT equality; no clock/reset assumptions'
            result['proof']=proof
            if proof['status']=='FAIL':
                result['counterexample_replay']=replay_comb(runner,snapshot,ports,relative,Path(proof['counterexamples'][0]),mapped_read)
        status=proof['status']
        if status=='FAIL' and result.get('counterexample_replay',{}).get('status')!='PASS':
            status=result.get('counterexample_replay',{}).get('status','UNKNOWN')
        result.update(status=status,reason=('Mapped Verilog equivalence proven under the recorded functional contract' if status=='PASS'
                                          else 'Mapped proof did not establish equivalence; see native verdict and replay'))
    except (OSError,ValueError,KeyError,TypeError) as error:
        result.update(status='ERROR',reason=f'{type(error).__name__}: {error}')
    finally:
        try:
            result['inputs_unchanged']=unchanged()
            if not result['inputs_unchanged']:
                result.update(status='ERROR',reason='Post-map proof source/netlist/library/model inputs changed')
        except OSError as error:
            result.update(status='ERROR',inputs_unchanged=False,reason=str(error))
        save_json(folder/'results.json',result)
    return result

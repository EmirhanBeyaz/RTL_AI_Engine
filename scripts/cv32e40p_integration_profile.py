"""CG-C connectivity acceptance and context-local decoder proof.

Platform names stay here; the generic inventory has no CV32E40P assumptions.
No cutpoint theorem or full-core event-equivalence acceptance is implemented.
"""
from collections import Counter
import json
from pathlib import Path

from rtl_engine.execution import save_json, sha256
from rtl_engine.hierarchy import build_hierarchy
from rtl_engine.postmap_verification import comb_miter, port_signature
from rtl_engine.sequential_results import classify_sby
from rtl_engine.eda_runner import parse_eval_outputs


def accept_inventory(inventory, spec):
    bindings = inventory['port_bindings']
    root = bindings[spec['top']][spec['root_clock']][0]
    reset = bindings[spec['top']][spec['reset']][0]
    sleep = bindings[spec['sleep_instance']]
    gated = sleep['clk_gated_o'][0]
    if ('signal' not in root or 'signal' not in reset or 'signal' not in gated
            or root['signal'] == gated['signal'] or sleep['clk_ungated_i'] != [root] or sleep['rst_n'] != [reset]):
        raise ValueError('Clock/reset/sleep binding differs from the explicit contract')
    groups = {'root_ff': [], 'gated_ff': [], 'gate_latch': []}
    for cell in inventory['state_cells']:
        clock = cell['clock_or_enable']
        if cell['cell_type'] == '$dlatch':
            if clock != root or cell['polarity'] != 0 or cell['width'] != 1 or cell['instance_path'] != spec['sleep_instance'] + '/core_clock_gate_i':
                raise ValueError('Unexpected latch/phase/clock in core')
            groups['gate_latch'].append(cell)
        else:
            if cell['cell_type'] not in {'$aldff', '$adff'} or cell['polarity'] != 1:
                raise ValueError('Unexpected FF type/edge or missing asynchronous reset')
            control = cell['reset']
            if not control or control['signal'] != reset or control['active_level'] != 0 or control.get('constant_load') is False:
                raise ValueError('Unexpected asynchronous reset/control source, polarity or nonconstant load')
            if clock == root:
                groups['root_ff'].append(cell)
            elif clock == gated:
                groups['gated_ff'].append(cell)
            else:
                raise ValueError('Unclassified clock consumer')
    if len(groups['gate_latch']) != 1 or not groups['gated_ff']:
        raise ValueError('Core clock domains are incomplete')
    debug_path = spec['top'] + '/core_i/id_stage_i/controller_i'
    if not any(c['instance_path'] == debug_path and any('/debug_req_q[' in x['signal'] for x in c['q']) for c in groups['root_ff']):
        raise ValueError('Ungated sticky debug consumer is absent')
    return {'status': 'PASS', 'root_clock': root['signal'], 'gated_clock': gated['signal'], 'reset': reset['signal'],
            'groups': {name: {'cell_count': len(rows), 'bit_count': sum(c['width'] for c in rows),
                              'consumers_by_instance': dict(Counter(c['instance_path'] for c in rows))}
                       for name, rows in groups.items()},
            'scope': 'Structural clock/reset consumers including cells before dead-code cleanup; no reachability/CDC/RDC/core equivalence'}


def extract_decoder(runner, raw, top, instance, relative, role):
    """Use the actual elaborated module, without reconstructing child parameters."""
    design = json.loads(raw.read_text())
    graph = build_hierarchy(design, top)
    matches = [n for n in graph['instances'] if n['instance_path'] == instance]
    if len(matches) != 1:
        raise ValueError('Selected decoder instance is absent or ambiguous')
    node = matches[0]
    module = design['modules'][node['elaborated_module']]
    ports = port_signature(module)
    expected = {'instr_i': {'direction': 'input', 'width': 32, 'signed': 0},
                'instr_o': {'direction': 'output', 'width': 32, 'signed': 0},
                'is_compressed_o': {'direction': 'output', 'width': 1, 'signed': 0},
                'illegal_instr_o': {'direction': 'output', 'width': 1, 'signed': 0}}
    if ports != expected:
        raise ValueError('Decoder extraction interface differs')
    folder = runner.directory / relative
    folder.mkdir(parents=True, exist_ok=True)
    # Module names originate in pinned elaboration, not untrusted command text.
    if any(c in node['elaborated_module'] for c in '\n\r \t;'):
        raise ValueError('Unsupported elaborated module identifier')
    script = folder / 'extract.ys'
    script.write_text(f'read_json {raw}\nhierarchy -check -top {node["elaborated_module"]}\n'
                      f'rename {node["elaborated_module"]} {role}_dut\nprep -top {role}_dut -flatten\n'
                      f'check -assert\nwrite_json {relative}/leaf.json\nwrite_verilog -noattr {relative}/{role}.v\n')
    result = runner.command(['yosys', '-Q', '-T', '-s', str(script.relative_to(runner.directory))], relative + '/extract.log', measure_resources=True)
    if result['status'] != 'PASS':
        return {**result, 'ports': ports}
    leaf = json.loads((folder / 'leaf.json').read_text())['modules'][role + '_dut']
    from rtl_engine.clock_inventory import COMBINATIONAL
    if (leaf.get('memories') or leaf.get('processes') or port_signature(leaf) != ports
            or any(c['type'] not in COMBINATIONAL for c in leaf['cells'].values())
            or any('init' in n.get('attributes', {}) for n in leaf.get('netnames', {}).values())):
        raise ValueError('Context leaf is not a closed, stateless combinational cone')
    return {**result, 'ports': ports, 'elaborated_module': node['elaborated_module'],
            'child_parameter_metadata': node['parameters'], 'source': node['source'],
            'verilog': str(folder / (role + '.v')), 'raw_sha256': sha256(raw),
            'input_sha256': {str(p): sha256(p) for p in (raw, script, folder/'leaf.json', folder/(role+'.v'))},
            'scope': 'Actual selected leaf after full-core elaboration; all 32 input bits free; all 34 output bits checked'}


def prove_leaf(runner, reference, candidate, relative):
    folder = runner.directory / relative
    folder.mkdir(parents=True, exist_ok=True)
    if reference['ports'] != candidate['ports']:
        raise ValueError('Context proof port mismatch')
    ports = reference['ports']
    for role, leaf in [('gold', reference), ('gate', candidate)]:
        (folder/(role+'.v')).write_bytes(Path(leaf['verilog']).read_bytes())
    (folder/'miter.sv').write_text(comb_miter(ports))
    sby = folder / 'proof.sby'
    sby.write_text('[options]\nmode prove\ndepth 1\n[engines]\nsmtbmc bitwuzla\n'
                   '[script]\nread_verilog -formal -sv gold.v gate.v miter.sv\n'
                   'prep -top rtl_engine_postmap_miter\n[files]\n'
                   + ''.join(f'{relative}/{n}\n' for n in ('gold.v', 'gate.v', 'miter.sv')))
    first = {str(p): sha256(p) for p in [sby, folder/'gold.v', folder/'gate.v', folder/'miter.sv']}
    native = runner.command(['sby', '-d', relative+'/proof', str(sby.relative_to(runner.directory))], relative+'/proof.log', measure_resources=True)
    proof = {**native, **classify_sby(folder/'proof', native['returncode'], timed_out=native['status']=='TIMEOUT')}
    unchanged = all(sha256(Path(p)) == h for p, h in first.items())
    if native['status'] != 'TIMEOUT':
        unchanged = unchanged and all((folder/'proof/src'/name).is_file()
                                     and sha256(folder/'proof/src'/name) == first[str(folder/name)]
                                     for name in ('gold.v', 'gate.v', 'miter.sv'))
    for name in ('gold.v', 'gate.v', 'miter.sv'):
        copied = folder/'proof/src'/name
        if copied.is_file():
            first[str(copied)] = first[str(folder/name)]
    proof.update(input_sha256=first, inputs_unchanged=unchanged, all_input_bits=32, all_output_bits=34,
                 assumptions=[], scope='Stateless extracted leaf, binary combinational equality; not core event equivalence')
    if not unchanged:
        proof.update(status='ERROR', reason='Context proof input changed or native SBY src differs')
    return proof


def replay_negative(runner, proof, ports, snapshots, block_config, relative):
    """Re-evaluate the original negative RTL, not only its extracted Verilog."""
    if proof['status'] != 'FAIL' or len(proof['counterexamples']) != 1:
        return {'status': 'UNKNOWN', 'reason': 'No unique reachable base-case trace'}
    trace = Path(proof['counterexamples'][0])
    first = {str(trace): sha256(trace)}
    try:
        values = context_witness_inputs(trace, ports)
    except ValueError as error:
        return {'status': 'UNKNOWN', 'reason': str(error)}
    outputs = sorted(n for n, p in ports.items() if p['direction'] == 'output')
    settings = ' '.join(f"-set {n} {ports[n]['width']}'d{v}" for n, v in values.items())
    observed = {}
    folder = runner.directory / relative
    folder.mkdir(parents=True, exist_ok=True)
    for role, snapshot in snapshots.items():
        from rtl_engine.eda_runner import EDARunner
        local = EDARunner(block_config, runner.directory, env=runner.env)
        first.update({str(runner.directory/snapshot.prefix/m.relative_path): snapshot.file_hashes[m.relative_path]
                      for m in snapshot.sources.members})
        script = folder/(role+'.ys')
        script.write_text(local.read_source(snapshot) + f'prep -top {block_config.top} -flatten\neval {settings} '
                          + ' '.join('-show '+n for n in outputs)+'\n')
        first[str(script)] = sha256(script)
        result = runner.command(['yosys', '-Q', '-T', '-s', str(script.relative_to(runner.directory))], relative+'/'+role+'.log', measure_resources=True)
        if result['status'] != 'PASS':
            return result
        try:
            observed[role] = parse_eval_outputs(Path(result['log']).read_text(), ports, outputs)
        except ValueError as error:
            return {'status': 'UNKNOWN', 'reason': str(error)}
    differences = [n for n in outputs if observed['reference'][n] != observed['candidate'][n]]
    unchanged = all(sha256(Path(p)) == h for p, h in first.items())
    result = {'status': ('PASS' if differences else 'UNKNOWN') if unchanged else 'ERROR',
              'inputs': values, 'outputs': observed, 'mismatched_outputs': differences,
              'input_sha256': first, 'inputs_unchanged': unchanged, 'trace': str(trace),
              'scope': 'Original package/RTL at all inputs from native context-leaf counterexample; not a reachable whole-core trace'}
    save_json(folder/'counterexample.json', result)
    return result


def context_witness_inputs(trace, ports):
    """Read only complete known vectors in the actual top miter scope."""
    scope, names, frames, values = [], {}, [], {}
    step_code = None
    for line in Path(trace).read_text().splitlines():
        words = line.split()
        if line.startswith('$scope'):
            scope.append(words[2])
        elif line.startswith('$upscope'):
            scope.pop()
        elif line.startswith('$var'):
            if not scope and words[4] == 'smt_step':
                step_code = words[3]
            if scope == ['rtl_engine_postmap_miter'] and words[4].startswith('in_'):
                name = words[4][3:]
                if name in names:
                    raise ValueError('Ambiguous primary input declaration')
                names[name] = (words[3], int(words[2]))
        elif line.startswith('#'):
            if step_code in values:
                frames.append(values)
            values = {}
        elif line.startswith('b') and len(words) == 2:
            values[words[1]] = words[0][1:]
        elif line and line[0] in '01xzXZ' and not line.startswith('$'):
            values[line[1:]] = line[0]
    if step_code in values:
        frames.append(values)
    if not frames or step_code is None or frames[0].get(step_code) != '0'*32:
        raise ValueError('No initial base-case sample')
    required = {n: p for n, p in ports.items() if p['direction'] == 'input'}
    result = {}
    for name, port in required.items():
        code, width = names.get(name, (None, None))
        bits = frames[0].get(code, '')
        if width != port['width'] or len(bits) != width or set(bits)-set('01'):
            raise ValueError('Counterexample lacks a complete known top-level primary input')
        result[name] = int(bits, 2)
    return result

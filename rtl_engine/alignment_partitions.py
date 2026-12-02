"""Dependency-aware source/native state obligations, without state cutpoints.

The graph is conservative source-state fan-in, not a composition theorem.
Proofs retain both full models; previously proved relations are re-asserted.
"""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

from .eda_runner import EDARunner
from .execution import save_json, sha256
from .native_formal import inspect_native_model, verify_native_binding
from .native_preparation import _folder, _miter, _bridge_formal
from .postmap_verification import port_signature
from .proof_diagnostics import assumption_record
from .state_alignment import STATE_PORT, alignment_miter, verify_alignment_binding
from .state_boundary import _inspect
from .sequential_results import classify_sby


def partition_states(design, plan):
    module, states, _ = _inspect(design, plan['top'])
    expected = [];indices = {};domains = {};bit_offset = 0
    for name, cell in sorted(states.items()):
        width = len(cell['connections']['Q'])
        expected.append({'cell': name, 'type': cell['type'], 'offset': bit_offset,
                         'width': width, 'parameters': deepcopy(cell['parameters'])})
        indices[name] = list(range(expected[-1]['offset'], expected[-1]['offset'] + width))
        bit_offset += width
        controls = {p: cell['connections'][p] for p in sorted(cell['connections']) if p not in {'D', 'Q'}}
        polarity = {p: v for p, v in cell['parameters'].items() if p.endswith('POLARITY')}
        key = json.dumps([cell['type'], controls, polarity], sort_keys=True)
        domains.setdefault(key, []).append(name)
    if expected != plan['cells'] or sum(x['width'] for x in expected) != plan['state_bits']:
        raise ValueError('Partition inventory differs from the complete alignment plan')
    rows = [(name, b) for name, cell in sorted(states.items()) for b in cell['connections']['Q']]
    if rows != [(r['cell'], r['source_bit']) for r in plan['mapping']]:
        raise ValueError('Partition state order is missing, overlapping or changed')
    q_owner = {b: n for n, c in states.items() for b in c['connections']['Q']}
    inputs = {b for p in module['ports'].values() if p['direction'] == 'input' for b in p['bits']}
    drivers = {}
    for name, cell in module['cells'].items():
        for port, bits in cell['connections'].items():
            if cell['port_directions'][port] == 'output':
                for bit in bits:
                    if type(bit) is int:drivers.setdefault(bit, set()).add(name)
    graph = {}
    for name, cell in states.items():
        todo = [b for p, bs in cell['connections'].items() if p != 'Q' for b in bs]
        seen = set();seen_cells = set();dependencies = set()
        while todo:
            bit = todo.pop()
            if type(bit) is not int or bit in seen:continue
            seen.add(bit)
            if bit in q_owner:
                dependencies.add(q_owner[bit]);continue
            if bit in inputs:continue
            owners = drivers.get(bit, set())
            if len(owners) != 1:raise ValueError('Undriven or multiply driven dependency bit')
            cn = next(iter(owners));c = module['cells'][cn];con = c['connections']
            y = con.get('Y', [])
            # Exact equal-width routing only; every other primitive uses all
            # inputs conservatively. No signed-extension or arithmetic guess.
            if bit in y and len(set(y)) == len(y):
                i = y.index(bit);kind = c['type']
                if kind == '$mux' and len(con['A']) == len(con['B']) == len(y) and len(con['S']) == 1:
                    todo.extend([con['A'][i], con['B'][i], con['S'][0]]);continue
                if kind in {'$and', '$or', '$xor', '$xnor'} and len(con['A']) == len(con['B']) == len(y):
                    todo.extend([con['A'][i], con['B'][i]]);continue
                if kind in {'$not', '$pos'} and len(con['A']) == len(y):
                    todo.append(con['A'][i]);continue
            if cn not in seen_cells:
                seen_cells.add(cn)
                todo.extend(b for p, bs in con.items() if c['port_directions'][p] == 'input' for b in bs)
        graph[name] = sorted(dependencies)
    # Iterative Kosaraju: deterministic SCCs, no recursion limit for large IPs.
    visited = set();order = []
    for start in sorted(graph):
        if start in visited:continue
        stack = [(start, False)]
        while stack:
            node, done = stack.pop()
            if done:order.append(node);continue
            if node in visited:continue
            visited.add(node);stack.append((node, True))
            stack.extend((n, False) for n in reversed(graph[node]) if n not in visited)
    reverse = {n: [] for n in graph}
    for n, deps in graph.items():
        for d in deps:reverse[d].append(n)
    visited = set();components = []
    for start in reversed(order):
        if start in visited:continue
        stack = [start];members = []
        while stack:
            node = stack.pop()
            if node in visited:continue
            visited.add(node);members.append(node);stack.extend(reverse[node])
        components.append(sorted(members))
    components.sort();owner = {n: f'scc_{i:03d}' for i, ns in enumerate(components) for n in ns}
    groups = []
    for i, members in enumerate(components):
        deps = sorted({owner[d] for n in members for d in graph[n]} - {f'scc_{i:03d}'})
        groups.append({'id': f'scc_{i:03d}', 'cells': members, 'indices': sorted(b for n in members for b in indices[n]),
                       'dependencies': deps, 'structurally_closed': not deps})
    domain_rows = [{'id': f'domain_{i:03d}', 'controls': json.loads(key), 'cells': ns,
                    'state_bits': sum(len(indices[n]) for n in ns),
                    'external_dependencies': sorted({d for n in ns for d in graph[n]} - set(ns))}
                   for i, (key, ns) in enumerate(sorted(domains.items()))]
    return {'schema_version': 1, 'kind': 'source_state_dependency_partitions', 'state_bits': plan['state_bits'],
            'state_cells': len(states), 'domains': domain_rows, 'groups': groups, 'dependencies': graph,
            'scope': 'Conservative next-data AND clock/reset state fan-in; no native-history closure or core proof implied'}


def load_alignment(receipt):
    path = Path(receipt['path'])
    if sha256(path) != receipt['sha256']:raise ValueError('First alignment result SHA differs')
    result = json.loads(path.read_text())
    if verify_alignment_binding(result)['status'] != 'PASS':raise ValueError('Parent alignment binding differs')
    folder = Path(result['plan_path']).parent
    source = folder / 'source.v'
    if result['proof']['expected_input_sha256'].get(str(source)) != sha256(source):
        raise ValueError('Observed source Verilog is not first-bound')
    if result['cover']['status'] != 'PASS' or len(result['cover']['cover_traces']) != 2:
        raise ValueError('Partition obligations require both bound reset covers')
    return result


def partition_miter(ports, context, indices):
    if (not indices or indices != sorted(set(indices)) or any(type(i) is not int or i < 0 or
            i >= ports[STATE_PORT]['width'] for i in indices)):
        raise ValueError('Partition indices must be a nonempty unique ordered subset')
    local = deepcopy(context);local['comparison']['outputs'] = []
    text = alignment_miter(_miter(ports, local), ports, local)[:-len('endmodule\n')]
    for role in ('gold', 'gate'):
        vector = ', '.join(f'__seq_{role}_{STATE_PORT}[{i}]' for i in reversed(indices))
        text += f'wire [{len(indices)-1}:0] partition_{role} = {{{vector}}};\n'
    return text + 'always @* if (__seq_ready) assert(partition_gold == partition_gate);\nendmodule\n'


def verify_partition_binding(result):
    try:
        seal = result['first_binding'];path = Path(seal['path'])
        if sha256(path) != seal['sha256'] or json.loads(path.read_text()) != result['input_sha256']:
            raise ValueError('First partition ledger differs')
        if any(not Path(p).is_file() or sha256(Path(p)) != h for p, h in result['input_sha256'].items()):
            raise ValueError('Partition input or evidence changed')
        if verify_native_binding(result['proof'])['status'] != 'PASS':raise ValueError('Native partition binding differs')
        request = json.loads((path.parent / 'request.json').read_text())
        for key in ('parent', 'group_id', 'support_ids', 'target_model', 'group_indices'):
            if result[key] != request[key]:raise ValueError('Returned partition metadata differs from first request')
        if result['asserted_indices'] != request['indices']:
            raise ValueError('Returned assertion indices differ from first request')
        parent = load_alignment(request['parent'])
        miter = path.parent / 'proof/miter.sv'
        if miter.read_text() != partition_miter(parent['ports'], parent['proof_context'], request['indices']):
            raise ValueError('Partition miter differs from its canonical assertion projection')
        native = classify_sby(path.parent / 'proof/prove', result['proof']['returncode'],
                              timed_out=result['proof']['status'] == 'TIMEOUT')
        if native['status'] != result['proof']['status']:
            raise ValueError('Returned native verdict differs from native evidence')
        if result['status'] == 'PASS':
            if (native['status'] != 'PASS' or not native['basecase_passed'] or not native['induction_passed']
                    or result['proven_indices'] != request['indices']):
                raise ValueError('Partition PASS lacks native base/induction closure')
        elif result['proven_indices']:
            raise ValueError('Unfinished partition cannot claim proven indices')
        if result['status'] != native['status'] and not (native['status'] == 'FAIL' and result['status'] == 'UNKNOWN'):
            raise ValueError('Returned partition status differs from native verdict')
        if native['status'] == 'FAIL':
            witness = read_state_witness(result['proof']['counterexamples'][0], len(request['indices']))
            if result.get('state_witness') != witness or (result['status'] == 'FAIL' and witness['status'] != 'PASS'):
                raise ValueError('State failure lacks a known bound witness')
        return {'status': 'PASS'}
    except (ValueError, OSError, KeyError, TypeError) as error:
        return {'status': 'ERROR', 'reason': str(error)}


def read_state_witness(path, width):
    """Only known, complete top observation vectors; never fill a missing bit."""
    try:
        path = Path(path)
        if path.stat().st_size > 16 * 1024 * 1024:raise ValueError('Witness exceeds size limit')
        scopes = [];names = {};widths = {};values = {};frames = [];step_code = None
        def finish():
            if step_code not in values:return
            required = ('partition_gold', 'partition_gate', '__seq_ready')
            if not any(names.get(n) in values for n in required):return
            row = {}
            for name in required:
                bits = values.get(names.get(name), '')
                if len(bits) != widths.get(name) or not bits or set(bits) - set('01'):
                    raise ValueError('Missing or unknown state witness vector: ' + name)
                row[name] = int(bits, 2)
            step = int(values[step_code], 2)
            if step != len(frames):raise ValueError('State witness is not contiguous from initialization')
            frames.append({'step': step, **row})
        for line in path.read_text().splitlines():
            words = line.split()
            if line.startswith('$scope'):scopes.append(words[2])
            elif line.startswith('$upscope'):scopes.pop()
            elif line.startswith('$var'):
                code, name = words[3], words[4].lstrip('\\')
                if name == 'smt_step' and not scopes:step_code = code
                if scopes == ['rtl_engine_seq_miter']:names[name] = code;widths[name] = int(words[2])
            elif line.startswith('#'):finish();values = {}
            elif len(words) == 2 and line.startswith('b'):values[words[1]] = words[0][1:]
            elif line and line[0] in '01xz':values[line[1:]] = line[0]
        finish()
        if widths.get('partition_gold') != width or widths.get('partition_gate') != width or widths.get('__seq_ready') != 1:
            raise ValueError('State witness width differs')
        bad = [r for r in frames if r['__seq_ready'] and r['partition_gold'] != r['partition_gate']]
        if not bad:raise ValueError('No reachable post-reset state relation mismatch')
        return {'status': 'PASS', 'mismatches': bad, 'trace_sha256': sha256(path),
                'original_rtl_replay': 'NOT_RUN', 'functional_rtl_disproof': False}
    except (ValueError, OSError, KeyError, IndexError) as error:
        return {'status': 'UNKNOWN', 'reason': str(error)}


def prove_partition(runner, receipt, group_id, *, relative, supports=(), target_model=None):
    folder = _folder(runner, relative)
    result = {'schema_version': 1, 'kind': 'source_native_state_partition', 'status': 'ERROR',
              'source_equivalence': {'status': 'NOT_RUN'}, 'normalization_equivalence': {'status': 'NOT_RUN'},
              'full_core_acceptance': 'NOT_RUN', 'affects_parent_acceptance': False,
              'optimization_success': False, 'comparison_key': None, 'best': None}
    try:
        parent = load_alignment(receipt);ctx = parent['proof_context']
        if runner.config.proof_context != ctx:raise ValueError('Partition environment differs from parent alignment')
        parent_folder = Path(parent['plan_path']).parent
        graph = partition_states(json.loads((parent_folder / 'source.json').read_text()), json.loads(Path(parent['plan_path']).read_text()))
        groups = {g['id']: g for g in graph['groups']}
        if group_id not in groups:raise ValueError('Unknown partition id')
        selected = set(groups[group_id]['indices']);support_ids = set()
        for support in supports:
            if (support['status'] != 'PASS' or not support['proof'].get('basecase_passed') or not support['proof'].get('induction_passed')
                    or support['parent'] != receipt or verify_partition_binding(support)['status'] != 'PASS'
                    or support['target_model'] != parent['observed_model']):
                raise ValueError('Support needs bound native base/induction PASS on the identical model')
            selected.update(support['proven_indices']);support_ids.add(support['group_id']);support_ids.update(support['support_ids'])
        if not set(groups[group_id]['dependencies']) <= support_ids:
            raise ValueError('Partition state dependencies are not closed by proved supports')
        indices = sorted(selected);model = target_model or parent['observed_model']
        inspect_native_model(model['path'], model['sha256'], model['top'])
        ports = parent['ports'];source = parent_folder / 'source.v'
        if inspect_native_model(model['path'], model['sha256'], model['top'])['ports'] != ports:
            raise ValueError('Partition target interface differs')
        local_ctx = deepcopy(ctx);local_ctx['comparison']['outputs'] = []
        local = EDARunner(SimpleNamespace(**{n: deepcopy(getattr(runner.config, n)) for n in
            ('top', 'parameters', 'frontend', 'depth', 'timeout_seconds')}, proof_context=local_ctx), runner.directory.resolve())
        prepared = {'processed_verilog': str(source), 'artifact_sha256': {str(source): sha256(source)}}
        expected = partition_miter(ports, ctx, indices)
        if assumption_record(expected) != assumption_record(_miter(ports, ctx)):
            raise ValueError('Partition changed environmental assumptions')
        automation = folder / 'alignment_partitions.py';automation.write_bytes(Path(__file__).read_bytes())
        request = folder / 'request.json';save_json(request, {'parent': receipt, 'group_id': group_id,
            'indices': indices, 'group_indices': groups[group_id]['indices'],
            'support_ids': sorted(support_ids), 'target_model': model, 'proof_context': ctx})
        first = {receipt['path']: receipt['sha256'], str(automation): sha256(automation), str(request): sha256(request)}
        for support in supports:
            first[support['first_binding']['path']] = support['first_binding']['sha256'];first.update(support['input_sha256'])
        # Request is frozen before invoking SBY; final ledger adds first phase
        # input hashes and generated logs/witnesses without rewriting this seal.
        save_json(folder / 'request_binding.json', first)
        first[str(folder / 'request_binding.json')] = sha256(folder / 'request_binding.json')
        proof = _bridge_formal(local, prepared, model, ports, 'prove', folder / 'proof',
            miter_extension=lambda text, p: expected)
        first.update(proof['expected_input_sha256']);first.update(proof['evidence_sha256'])
        first.update({p: sha256(Path(p)) for p in proof.get('counterexamples', [])})
        seal = folder / 'first_binding.json';save_json(seal, first)
        result.update(status=proof['status'], proof=proof, parent=deepcopy(receipt), group_id=group_id,
            group_indices=groups[group_id]['indices'], asserted_indices=indices,
            proven_indices=indices if proof['status'] == 'PASS' else [], support_ids=sorted(support_ids),
            target_model=deepcopy(model), input_sha256=first, first_binding={'path': str(seal), 'sha256': sha256(seal)},
            inherited_reset_covers=deepcopy(parent['cover']['cover_traces']),
            counterexample_scope='Native/processed-source Q relation only; original RTL functional replay NOT_RUN')
        if proof['status'] == 'FAIL':
            result['state_witness'] = read_state_witness(proof['counterexamples'][0], len(indices))
            if result['state_witness']['status'] != 'PASS':result['status'] = 'UNKNOWN'
        result['artifact_binding'] = verify_partition_binding(result)
        if result['artifact_binding']['status'] != 'PASS':raise ValueError(result['artifact_binding']['reason'])
    except (ValueError, KeyError, OSError, TypeError) as error:
        result.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
    save_json(folder / 'result.json', result)
    return result


def summarize_partitions(graph, results):
    if results:
        parent_receipt = results[0]['parent'];parent = load_alignment(parent_receipt)
        folder = Path(parent['plan_path']).parent
        canonical = partition_states(json.loads((folder / 'source.json').read_text()), json.loads(Path(parent['plan_path']).read_text()))
        if graph != canonical:
            raise ValueError('Aggregate scope differs from the complete parent dependency graph')
        if any(r['parent'] != parent_receipt or r['target_model'] != parent['observed_model'] for r in results):
            raise ValueError('Aggregate requires the identical parent and original observed model')
    groups = {g['id']: g for g in graph['groups']}
    if len({r['group_id'] for r in results}) != len(results):raise ValueError('Duplicate partition result')
    statuses = {n: 'NOT_RUN' for n in groups};proven = set()
    for result in results:
        name = result['group_id']
        if name not in groups or verify_partition_binding(result)['status'] != 'PASS':
            raise ValueError('Unknown or unbound partition result')
        if result['group_indices'] != groups[name]['indices']:raise ValueError('Partition coverage differs')
        statuses[name] = result['status']
        if result['status'] == 'PASS':proven.update(result['group_indices'])
    complete = len(proven) == graph['state_bits'] and all(s == 'PASS' for s in statuses.values())
    counts = {s: list(statuses.values()).count(s) for s in sorted(set(statuses.values()))}
    status = 'PASS' if complete else next((s for s in ('ERROR', 'FAIL', 'TIMEOUT', 'UNKNOWN') if s in counts), 'UNKNOWN')
    return {'status': status, 'status_counts': counts, 'groups': statuses, 'proven_state_bits': len(proven),
            'unresolved_state_bits': graph['state_bits'] - len(proven), 'all_state_obligations_proven': complete,
            'full_core_acceptance': 'NOT_RUN', 'affects_parent_acceptance': False, 'physical_output_proof': 'NOT_RUN'}

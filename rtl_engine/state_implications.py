"""Conditional D/control obligations derived from a bound source inventory.

State equality is an assertion antecedent, never an input assumption. A PASS
establishes only that implication; it closes no dependency or core acceptance.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from .alignment_partitions import load_alignment, read_state_witness
from .cross_model_history import load_cross_history
from .execution import sha256
from .native_formal import inspect_native_model, verify_native_binding
from .native_preparation import _miter, COVERS as RESET_COVERS
from .proof_diagnostics import assumption_record
from .sequential_results import classify_sby
from .state_alignment import STATE_PORT, alignment_miter


ROLE_COVERS = ('role_active', 'role_zero', 'role_nonzero')
COVER_NAMES = (*RESET_COVERS, *ROLE_COVERS)


def role_dependencies(source, inventory, cell_name, role):
    """Conservative bit fan-in of one source state port, stopped at source Q.

    Only equal-width bit routing is exact. Other combinational cells contribute
    all their inputs. Unknown literals remain model inputs to formal, not zeros.
    """
    if role not in {'D', 'CLK', 'ARST', 'EN'}:
        raise ValueError('Only source state data/control roles are supported')
    module = source['modules'][inventory['top']]
    states = {r['cell']: r for r in inventory['cells']}
    if cell_name not in states or role not in module['cells'][cell_name]['connections']:
        raise ValueError('Absent state cell or role')
    owner = {}
    for i, row in enumerate(inventory['mapping']):
        bit = row['source_bit']
        if type(bit) is not int or bit in owner:
            raise ValueError('Source Q mapping must be unique and nonconstant')
        owner[bit] = (i, row['cell'])
    inputs = {b for p in module['ports'].values() if p['direction'] == 'input' for b in p['bits']}
    drivers = {}
    for name, cell in module['cells'].items():
        for port, bits in cell['connections'].items():
            if cell['port_directions'][port] == 'output':
                for bit in bits:
                    if type(bit) is int: drivers.setdefault(bit, set()).add(name)
    todo = list(module['cells'][cell_name]['connections'][role])
    seen = set(); expanded = set(); indices = set(); cells = set(); unknown = False
    while todo:
        bit = todo.pop()
        if type(bit) is not int:
            if bit not in ('0', '1', 'x', 'z'): raise ValueError('Invalid literal')
            unknown |= bit in ('x', 'z')
            continue
        if bit in seen: continue
        seen.add(bit)
        if bit in owner:
            index, name = owner[bit]; indices.add(index); cells.add(name)
            continue
        if bit in inputs: continue
        names = drivers.get(bit, set())
        if len(names) != 1: raise ValueError('Undriven or ambiguous role fan-in')
        name = next(iter(names)); cell = module['cells'][name]; con = cell['connections']
        if name in states: raise ValueError('State output is missing from Q inventory')
        y = con.get('Y', [])
        if bit in y and len(set(y)) == len(y):
            i = y.index(bit); kind = cell['type']
            if kind == '$mux' and len(con['A']) == len(con['B']) == len(y) and len(con['S']) == 1:
                todo.extend((con['A'][i], con['B'][i], con['S'][0])); continue
            if kind in {'$and', '$or', '$xor', '$xnor'} and len(con['A']) == len(con['B']) == len(y):
                todo.extend((con['A'][i], con['B'][i])); continue
            if kind in {'$not', '$pos'} and len(con['A']) == len(y):
                todo.append(con['A'][i]); continue
        if name not in expanded:
            expanded.add(name)
            todo.extend(b for p, bs in con.items() if cell['port_directions'][p] == 'input' for b in bs)
    return dict(indices=sorted(indices), cells=sorted(cells), unknown_literals=unknown)


def derive_role_obligation(paired, cell_name, role):
    """Load the first-bound source/cross history before deriving a proposition."""
    plan = load_cross_history(paired); parent = load_alignment(plan['parent'])
    folder = Path(parent['plan_path']).parent
    inventory = json.loads((folder / 'plan.json').read_text())
    source = json.loads((folder / 'source.json').read_text())
    dependencies = role_dependencies(source, inventory, cell_name, role)
    matches = [item for group in plan['groups'] for item in group['observations']
               if item['cell'] == cell_name and item['role'] == role]
    # Shared control observations retain one representative plus consumers.
    if not matches:
        matches = [dict(item, cell=cell_name, port=consumer['port'])
                   for group in plan['groups'] for consumer in group['consumers']
                   if consumer['cell'] == cell_name and consumer['role'] == role
                   for item in group['observations']]
    if len(matches) != 1: raise ValueError('Role observation is missing or ambiguous')
    item = matches[0]
    if item['width'] != len(source['modules'][inventory['top']]['cells'][cell_name]['connections'][role]):
        raise ValueError('Role observation width differs from source')
    return dict(schema_version=1, kind='conditional_state_role_obligation', paired=deepcopy(paired),
                cell=cell_name, role=role, observation=deepcopy(item), dependencies=dependencies,
                state_bits=inventory['state_bits'], antecedents_closed=False, state_equivalence_bits=0,
                source_equivalence='NOT_RUN', full_core_acceptance='NOT_RUN')


def role_implication_miter(obligation):
    obligation = deepcopy(obligation)
    expected = derive_role_obligation(obligation['paired'], obligation['cell'], obligation['role'])
    if obligation != expected: raise ValueError('Role proposition differs from first-bound derivation')
    plan = load_cross_history(obligation['paired'])
    def build(ports, context):
        if context != plan['proof_context'] or ports != plan['ports']:
            raise ValueError('Role proof interface or environment differs from bound parent')
        # Recheck at invocation; mutable caller metadata cannot change indices.
        if derive_role_obligation(obligation['paired'], obligation['cell'], obligation['role']) != obligation:
            raise ValueError('Role derivation changed before miter construction')
        ctx = deepcopy(context); ctx['comparison']['outputs'] = []
        text = alignment_miter(_miter(ports, ctx), ports, ctx)[:-len('endmodule\n')]
        digest = hashlib.sha256(json.dumps(obligation, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        lines = [f'// conditional role proposition SHA256 {digest}']
        indices = obligation['dependencies']['indices']
        equal = "1'b1"
        if indices:
            for role in ('gold', 'gate'):
                vector = ', '.join(f'__seq_{role}_{STATE_PORT}[{i}]' for i in reversed(indices))
                lines.append(f'wire [{len(indices)-1}:0] role_dependencies_{role} = {{{vector}}};')
            equal = '(role_dependencies_gold == role_dependencies_gate)'
        item = obligation['observation']; guard = item['guard']
        active = "1'b1"
        if guard:
            op = '' if guard['polarity'] else '!'
            active = '(' + ' || '.join(op + '__seq_' + r + '_' + guard['enable'] for r in ('gold', 'gate')) + ')'
        lines.append(f'wire role_active = __seq_ready && {equal} && {active};')
        width = item['width']
        for role in ('gold', 'gate'):
            lines.append(f"wire [{width-1}:0] partition_{role} = role_active ? __seq_{role}_{item['port']} : {width}'d0;")
        lines += ['always @* if (__seq_ready) assert(partition_gold == partition_gate);',
                  'always @* cover_role_active: cover(role_active);',
                  f"always @* cover_role_zero: cover(role_active && __seq_gold_{item['port']} == {width}'d0);",
                  f"always @* cover_role_nonzero: cover(role_active && __seq_gold_{item['port']} != {width}'d0);"]
        result = text + '\n'.join(lines) + '\nendmodule\n'
        if assumption_record(result) != assumption_record(_miter(ports, context)):
            raise ValueError('Role implication changed environmental assumptions')
        return result
    return build


def verify_role_proof(obligation, models, proof):
    """Verify the exact proposition/models/native evidence, not parent acceptance."""
    try:
        if set(models) != {'gold', 'gate'}: raise ValueError('Both explicit models are required')
        if verify_native_binding(proof)['status'] != 'PASS': raise ValueError('Native first binding differs')
        folder = Path(proof['input_binding']['path']).parent
        if json.loads((folder / 'native_result.json').read_text()) != proof:
            raise ValueError('Native verdict metadata differs from its first saved result')
        plan = load_cross_history(obligation['paired'])
        parent = load_alignment(plan['parent'])
        inventory = json.loads(Path(parent['plan_path']).read_text())
        if (proof['proof_context'] != plan['proof_context'] or proof['source_equivalence'] != {'status':'NOT_RUN'}
                or proof['optimization_success']):
            raise ValueError('Conditional proof cannot promote its scope or change context')
        for role, model in models.items():
            inspection = inspect_native_model(model['path'], model['sha256'], model['top'])
            module = json.loads(Path(model['path']).read_text())['modules'][model['top']]
            for i, row in enumerate(inventory['cells']):
                q = module['ports'][f'rtl_state_event_{i:04d}_Q_o']['bits']
                packed = module['ports'][STATE_PORT]['bits'][row['offset']:row['offset']+row['width']]
                if q != packed: raise ValueError('Packed state and per-cell Q observations disagree')
            source = str(Path(model['path']).resolve())
            if (inspection['ports'] != plan['ports'] or proof['models'][role] != inspection
                    or proof['expected_input_sha256'].get(source) != model['sha256']
                    or proof['native_copy_sources'].get(str(folder / proof['mode'] / 'src' / (role+'.json'))) != source):
                raise ValueError('Role proof uses a different model or observation interface')
        text = role_implication_miter(obligation)(plan['ports'], plan['proof_context'])
        if (folder / 'miter.sv').read_text() != text: raise ValueError('Native miter is a different proposition')
        if not proof['evidence_sha256'] or any(sha256(Path(p)) != h for p,h in proof['evidence_sha256'].items()):
            raise ValueError('Native evidence changed')
        native = classify_sby(folder / proof['mode'], proof['returncode'], mode=proof['mode'], timed_out=proof['status']=='TIMEOUT')
        if native['status'] != proof['status']: raise ValueError('Returned native status differs')
        if proof['status']=='PASS' and proof['mode']=='prove' and not (native['basecase_passed'] and native['induction_passed']):
            raise ValueError('PASS lacks base case and induction')
        if proof['mode']=='cover' and proof['status']=='PASS' and set(proof.get('reached_covers',[])) != set(COVER_NAMES):
            raise ValueError('Conditional antecedent/value/reset covers are incomplete')
        witness = None
        if proof['status']=='FAIL':
            witness = read_state_witness(proof['counterexamples'][0], obligation['observation']['width'])
            if witness['status']!='PASS': raise ValueError('No known post-reset conditional observation witness')
        return dict(status='PASS', native_status=proof['status'], witness=witness,
                    antecedents_closed=False, state_equivalence_bits=0, full_core_acceptance='NOT_RUN', source_equivalence='NOT_RUN')
    except (ValueError, OSError, KeyError, IndexError, TypeError) as error:
        return dict(status='ERROR', reason=str(error))

"""Scoped cross-model proofs of global FFs sampling shared primary inputs.

This is a projection, never a source/native qualification or core proof.
No internal D/Q correspondence is assumed. Original DUT state stays intact.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from .execution import save_json, sha256


PREFIX = 'rtl_shared_sample_'


def _used(module):
    vectors = [v['bits'] for field in ('ports', 'netnames') for v in module[field].values()]
    vectors += [bs for c in module['cells'].values() for bs in c['connections'].values()]
    return [b for bs in vectors for b in bs if type(b) is int]


def build_projection(original, top, instances, *, negative=False):
    """Relate only input or bitwise-not(input) samples wired to identical inputs.

    Matching uses parent connectivity, not child net names or generated FF IDs.
    Other properties are explicitly removed for this independent projection.
    Every environmental assumption, DUT cell/connection/init and old port stays.
    """
    if len(instances) != 2 or len(set(instances)) != 2:
        raise ValueError('Two distinct reference/candidate instances required')
    design = deepcopy(original)
    root = design['modules'][top]
    if any(n.startswith(PREFIX) for n in [*root['cells'], *root['netnames'], *root['ports']]):
        raise ValueError('Reserved sample projection namespace already exists')
    primary = {b for p in root['ports'].values() if p['direction'] == 'input'
               for b in p['bits'] if type(b) is int}
    banks, modules = [], []
    for instance in instances:
        inst = root['cells'][instance]
        module = design['modules'][inst['type']]
        if module is root or any(module is previous for previous in modules):
            raise ValueError('Separate flat DUT modules required')
        if any(n.startswith(PREFIX) for n in [*module['ports'], *module['netnames']]):
            raise ValueError('Reserved sample observer port already exists')
        modules.append(module)
        anchors, drivers = {}, {}
        for port, p in module['ports'].items():
            if (inst['port_directions'][port] != p['direction']
                    or len(inst['connections'][port]) != len(p['bits'])):
                raise ValueError('Instance interface differs from its module')
            if p['direction'] != 'input':
                continue
            for b, parent in zip(p['bits'], inst['connections'][port]):
                if type(b) is int and type(parent) is int and parent in primary:
                    if b in anchors and anchors[b] != parent:
                        raise ValueError('Ambiguous child input alias')
                    anchors[b] = parent
        for cell in module['cells'].values():
            if cell['type'] in design['modules']:
                raise ValueError('DUT module must be flat')
            if 'Q' in cell['connections'] and cell['type'] != '$ff':
                raise ValueError('DUT state must use normalized global FFs')
            for port, bs in cell['connections'].items():
                if cell['port_directions'][port] == 'output':
                    for b in bs:
                        if type(b) is int:
                            drivers.setdefault(b, []).append(cell)
        if any(b in drivers for b in anchors):
            raise ValueError('DUT input is also internally driven')
        if any(len(owners) != 1 for owners in drivers.values()):
            raise ValueError('DUT signal has multiple drivers')
        def expression(b):
            if b in anchors:
                return ('input', anchors[b])
            owners = drivers.get(b, [])
            if len(owners) != 1:
                return None
            cell = owners[0]
            con = cell['connections']
            if (cell['type'] not in ('$not', '$pos')
                    or len(con['A']) != len(con['Y']) or b not in con['Y']):
                return None
            bit = con['A'][con['Y'].index(b)]
            if bit not in anchors:
                return None
            return ('not' if cell['type'] == '$not' else 'input', anchors[bit])
        bank = {}
        for name, cell in sorted(module['cells'].items()):
            if cell['type'] != '$ff':
                continue
            con = cell['connections']
            if (len(con['D']) != len(con['Q'])
                    or int(cell['parameters']['WIDTH'], 2) != len(con['Q'])
                    or any(type(b) is not int for b in con['Q'])):
                raise ValueError('Malformed global FF')
            for i, (d, q) in enumerate(zip(con['D'], con['Q'])):
                key = expression(d)
                if key is not None:
                    bank.setdefault(key, []).append(dict(cell=name, index=i, D=d, Q=q))
        banks.append(bank)
    groups, vectors = [], [[], []]
    for key in sorted(set(banks[0]) & set(banks[1])):
        a, b = banks[0][key], banks[1][key]
        left = [x['Q'] for x in a] + [a[0]['Q']] * (len(b) - 1)
        right = [b[0]['Q']] * len(a) + [y['Q'] for y in b[1:]]
        groups.append(dict(expression=list(key), source=a, candidate=b,
                           offset=len(vectors[0]), comparisons=len(left)))
        vectors[0] += left
        vectors[1] += right
    if not groups:
        raise ValueError('No shared primary-input sample correspondences found')
    removed = {}
    for name, cell in list(root['cells'].items()):
        if cell['type'] in ('$assert', '$cover'):
            removed[name] = deepcopy(cell)
            del root['cells'][name]
    bit = max(_used(root)) + 1
    outputs = []
    port = PREFIX + 'q_o'
    for instance, module, vector in zip(instances, modules, vectors):
        module['ports'][port] = dict(direction='output', bits=vector[:])
        module['netnames'][port] = dict(hide_name=0, bits=vector[:], attributes={})
        ids = list(range(bit, bit + len(vector)))
        bit += len(vector)
        root['cells'][instance]['connections'][port] = ids
        root['cells'][instance]['port_directions'][port] = 'output'
        root['netnames'][PREFIX + instance + '_q'] = dict(hide_name=0, bits=ids[:], attributes={})
        outputs.append(ids[:])
    def add(name, kind, con, params=None):
        root['cells'][PREFIX + name] = dict(type=kind, parameters=params or {}, attributes={},
            port_directions={k: ('output' if k in ('Q', 'Y') else 'input') for k in con}, connections=con)
    valid, equal = bit, bit + 1
    bit += 2
    add('valid_ff', '$ff', dict(D=['1'], Q=[valid]), dict(WIDTH='1'))
    root['netnames'][PREFIX + 'valid'] = dict(hide_name=0, bits=[valid], attributes=dict(init='0'))
    if negative:
        bad = bit
        bit += 1
        add('observer_fault', '$not', dict(A=[outputs[1][0]], Y=[bad]),
            dict(A_WIDTH='1', Y_WIDTH='1', A_SIGNED='0'))
        outputs[1][0] = bad
    for role, vector in zip(('reference', 'candidate'), outputs):
        root['netnames'][PREFIX + 'comparison_' + role] = dict(
            hide_name=0, bits=vector[:], attributes={})
    width = format(len(vectors[0]), 'b')
    add('eq', '$eq', dict(A=outputs[0], B=outputs[1], Y=[equal]),
        dict(A_WIDTH=width, B_WIDTH=width, Y_WIDTH='1', A_SIGNED='0', B_SIGNED='0'))
    add('assert', '$assert', dict(A=[equal], EN=[valid]))
    # Witnesses that the compared sample is observed at both binary levels.
    inverse = bit
    add('not_sample', '$not', dict(A=[outputs[0][0]], Y=[inverse]),
        dict(A_WIDTH='1', Y_WIDTH='1', A_SIGNED='0'))
    add('cover_low', '$cover', dict(A=[inverse], EN=[valid]))
    add('cover_high', '$cover', dict(A=[outputs[0][0]], EN=[valid]))
    plan = dict(schema_version=1, kind='shared_primary_input_sample_projection', top=top,
        instances=list(instances), groups=groups, comparisons=len(vectors[0]), negative=negative,
        removed_properties=removed, source_equivalence='NOT_RUN', full_core_acceptance='NOT_RUN',
        affects_parent_acceptance=False, state_equivalence_bits=0,
        scope='Only normalized FF samples of identically wired shared primary inputs')
    return design, plan


def prepare_projection(model, top, instances, directory, *, negative=False):
    """Freeze input, implementation and deterministic projection before EDA."""
    path = Path(model['path']).resolve()
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != model['sha256']:
        raise ValueError('First input model SHA differs')
    design, plan = build_projection(json.loads(payload), top, instances, negative=negative)
    folder = Path(directory).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    (folder / 'input.json').write_bytes(payload)
    automation = folder / 'shared_samples.py'
    automation.write_bytes(Path(__file__).read_bytes())
    save_json(folder / 'projection.json', design)
    plan['input_model'] = dict(path=str(folder / 'input.json'), sha256=sha256(folder / 'input.json'))
    plan['projection'] = dict(path=str(folder / 'projection.json'), sha256=sha256(folder / 'projection.json'))
    plan['automation'] = dict(path=str(automation), sha256=sha256(automation))
    save_json(folder / 'plan.json', plan)
    return dict(path=str(folder / 'plan.json'), sha256=sha256(folder / 'plan.json'))


def load_projection(receipt):
    path = Path(receipt['path'])
    if sha256(path) != receipt['sha256']:
        raise ValueError('First projection plan SHA differs')
    plan = json.loads(path.read_text())
    for key in ('input_model', 'projection', 'automation'):
        if sha256(Path(plan[key]['path'])) != plan[key]['sha256']:
            raise ValueError('Bound sample projection input changed: ' + key)
    design, expected = build_projection(json.loads(Path(plan['input_model']['path']).read_text()),
        plan['top'], plan['instances'], negative=plan['negative'])
    if ({k: v for k, v in plan.items() if k not in ('input_model', 'projection', 'automation')} != expected
            or json.loads(Path(plan['projection']['path']).read_text()) != design):
        raise ValueError('Sample projection differs from its deterministic derivation')
    return plan

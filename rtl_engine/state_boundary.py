"""Conditional, stateless obligations at an explicit RTL state boundary.

Shared Q inputs are a premise of these local lemmas, never an initialization
assumption for a sequential DUT. No result from this module proves reachability
or discharges composition of independently initialized event models.
"""
from copy import deepcopy
import re

from .clock_inventory import COMBINATIONAL, build_clock_inventory


PREFIX = 'boundary_'
STATE_PORT = PREFIX + 'state_i'
DATA_PORT = PREFIX + 'data_o'
CONTROL_PORT = PREFIX + 'control_o'
OBSERVED_STATE = PREFIX + 'state_o'
SUPPORTED = {'$adff', '$dff', '$dlatch'}


def _inspect(design, top):
    module = design['modules'][top]
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', top) or any(not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', n) for n in module['ports']):
        raise ValueError('Boundary export requires plain module/port identifiers')
    inventory = build_clock_inventory(design, top)
    if any(n.startswith(PREFIX) for n in [*module['ports'], *module['netnames'], *module['cells']]):
        raise ValueError('Reserved boundary identifier collision')
    if any('init' in n.get('attributes', {}) for n in module['netnames'].values()):
        raise ValueError('Initialized RTL needs an explicit initialization policy')
    states = {}
    drivers = {}
    for name, cell in module['cells'].items():
        if cell['type'] in SUPPORTED:
            states[name] = cell
            expected = {'D', 'Q', 'EN'} if cell['type'] == '$dlatch' else {'D', 'Q', 'CLK'} | ({'ARST'} if cell['type'] == '$adff' else set())
            if set(cell['connections']) != expected:
                raise ValueError('Unsupported state primitive interface')
            width = len(cell['connections']['Q'])
            if width == 0 or len(cell['connections']['D']) != width or int(cell['parameters']['WIDTH'], 2) != width:
                raise ValueError('Invalid state width')
            if any(len(cell['connections'][p]) != 1 for p in expected - {'D', 'Q'}):
                raise ValueError('Invalid state control width')
            if cell['port_directions'] != {p: 'output' if p == 'Q' else 'input' for p in expected}:
                raise ValueError('Invalid state primitive directions')
            parameters = {'WIDTH', 'EN_POLARITY'} if cell['type'] == '$dlatch' else {'WIDTH', 'CLK_POLARITY'} | ({'ARST_POLARITY', 'ARST_VALUE'} if cell['type'] == '$adff' else set())
            if set(cell['parameters']) != parameters or any(set(v) - set('01') for v in cell['parameters'].values()):
                raise ValueError('Unknown state semantics/reset value')
            for p in parameters - {'WIDTH', 'ARST_VALUE'}:
                if int(cell['parameters'][p], 2) not in (0, 1):
                    raise ValueError('Invalid state polarity')
            if 'ARST_VALUE' in parameters and len(cell['parameters']['ARST_VALUE']) != width:
                raise ValueError('Reset value width differs')
        elif cell['type'] not in COMBINATIONAL:
            raise ValueError('Unsupported boundary primitive: ' + cell['type'])
        for port, direction in cell['port_directions'].items():
            if direction == 'output':
                for bit in cell['connections'][port]:
                    drivers.setdefault(bit, []).append((name, port))
    if not states or len(states) != inventory['state_cell_count']:
        raise ValueError('Boundary must exhaustively account for supported state')
    inputs = {b for p in module['ports'].values() if p['direction'] == 'input' for b in p['bits']}
    seen = set()
    for name, cell in states.items():
        for bit in cell['connections']['Q']:
            if type(bit) is not int or bit in inputs or bit in seen or drivers.get(bit) != [(name, 'Q')]:
                raise ValueError('State Q is aliased to an input or has ambiguous drivers')
            seen.add(bit)
    aliases = {}
    for name, net in module['netnames'].items():
        if not net.get('hide_name'):
            for index, bit in enumerate(net['bits']):
                aliases.setdefault(bit, set()).add((name, index))
    if any(p['direction'] not in {'input', 'output'} for p in module['ports'].values()):
        raise ValueError('Unsupported boundary port direction')
    return module, states, aliases


def build_state_boundary(reference, candidate, top):
    """Return exact native projections and an exhaustive, named Q relation."""
    inspected = [_inspect(d, top) for d in (reference, candidate)]
    modules, states, aliases = zip(*inspected)
    signature = lambda m: {n: (p['direction'], len(p['bits']), p.get('signed', 0)) for n, p in m['ports'].items()}
    if signature(modules[0]) != signature(modules[1]) or set(states[0]) != set(states[1]):
        raise ValueError('Boundary interface/state inventory differs')
    relation = []
    cells = []
    vectors = [[], []]
    for name in sorted(states[0]):
        a, b = (s[name] for s in states)
        if a['type'] != b['type'] or a['parameters'] != b['parameters']:
            raise ValueError('State primitive type, width, polarity or reset value differs')
        offset = len(relation)
        for left, right in zip(a['connections']['Q'], b['connections']['Q']):
            common = aliases[0].get(left, set()) & aliases[1].get(right, set())
            if not common:
                raise ValueError('State relation lacks a common original named Q alias')
            relation.append({'cell': name, 'reference_bit': left, 'candidate_bit': right,
                             'common_named_aliases': [list(x) for x in sorted(common)]})
            vectors[0].append(left)
            vectors[1].append(right)
        cells.append({'cell': name, 'type': a['type'], 'parameters': a['parameters'], 'offset': offset,
                      'width': len(a['connections']['Q']),
                      'data_guard': 'transparent_enable_only' if a['type'] == '$dlatch' else 'always',
                      'control_ports': sorted(set(a['connections']) - {'D', 'Q'})})
    cuts, observed = [], []
    for design, module, state, vector in zip((reference, candidate), modules, states, vectors):
        cut = deepcopy(design)
        target = cut['modules'][top]
        controls, data = [], []
        integer_bits = [b for n in module['netnames'].values() for b in n['bits'] if type(b) is int]
        integer_bits += [b for p in module['ports'].values() for b in p['bits'] if type(b) is int]
        integer_bits += [b for c in module['cells'].values() for bits in c['connections'].values() for b in bits if type(b) is int]
        next_bit = max(integer_bits, default=1) + 1
        for index, entry in enumerate(cells):
            cell = state[entry['cell']]
            d = cell['connections']['D']
            if cell['type'] == '$dlatch':
                # A closed latch does not observe D. proc/clk2fflogic may put
                # X there, even for identical RTL. Mask only the proof endpoint;
                # the native DUT and its arbitrary initial Q are untouched.
                width = len(d)
                bits = list(range(next_bit, next_bit + width))
                next_bit += width
                active = int(cell['parameters']['EN_POLARITY'], 2)
                target['cells'][PREFIX + 'care_' + str(index)] = {
                    'hide_name': 0, 'type': '$mux', 'parameters': {'WIDTH': format(width, '032b')},
                    'attributes': {}, 'port_directions': {'A': 'input', 'B': 'input', 'S': 'input', 'Y': 'output'},
                    'connections': {'A': ['0'] * width if active else d,
                                    'B': d if active else ['0'] * width, 'S': cell['connections']['EN'], 'Y': bits}}
                d = bits
            data.extend(d)
            for port in entry['control_ports']:
                controls.extend(cell['connections'][port])
            del target['cells'][entry['cell']]
        for name, direction, bits in [(STATE_PORT, 'input', vector), (DATA_PORT, 'output', data), (CONTROL_PORT, 'output', controls)]:
            target['ports'][name] = {'direction': direction, 'bits': bits}
            target['netnames'][name] = {'hide_name': 0, 'bits': bits, 'attributes': {}}
        cuts.append(cut)
        original = deepcopy(design)
        target = original['modules'][top]
        for name, bits in [(OBSERVED_STATE, vector), (CONTROL_PORT, controls)]:
            target['ports'][name] = {'direction': 'output', 'bits': bits}
            target['netnames'][name] = {'hide_name': 0, 'bits': bits, 'attributes': {}}
        observed.append(original)
    return {'schema_version': 1, 'kind': 'conditional_state_boundary', 'top': top,
            'cuts': cuts, 'observed': observed, 'mapping': relation, 'cells': cells,
            'state_bits': len(relation), 'data_bits': len(data), 'control_bits': len(controls),
            'premise': 'Same current Q vector and same primary inputs in both cut models; not an initial-state assumption',
            'scope': 'Local combinational data/control/output lemmas; no reachable counterexample or unbounded event composition claim'}


def boundary_miter(ports, _context):
    """No cutpoint assumptions: one explicit, shared input vector on both DUTs."""
    inputs = [n for n, p in ports.items() if p['direction'] == 'input']
    outputs = [n for n, p in ports.items() if p['direction'] == 'output']
    lines = ['module rtl_engine_seq_miter(' + ', '.join(inputs) + ');']
    for name in inputs:
        lines.append(f"input wire [{ports[name]['width'] - 1}:0] {name};")
    for role in ('gold', 'gate'):
        for name in outputs:
            lines.append(f"wire [{ports[name]['width'] - 1}:0] __seq_{role}_{name};")
        connections = [f'.{n}({n})' for n in inputs] + [f'.{n}(__seq_{role}_{n})' for n in outputs]
        lines.append(f'{role}_dut {role}(' + ', '.join(connections) + ');')
    for index, name in enumerate(outputs):
        lines.append(f'always @* begin obligation_{index}: assert(__seq_gold_{name} == __seq_gate_{name}); end')
    return '\n'.join([*lines, 'endmodule', ''])

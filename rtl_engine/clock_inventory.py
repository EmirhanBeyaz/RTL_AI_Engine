"""Structural clock/reset inventory from unflattened, processed Yosys JSON.

Only module ports and equal-width $buf connections are aliases. Logic is never
treated as wiring. This is connectivity evidence, not CDC/RDC or a proof.
"""
from collections import Counter

from .hierarchy import build_hierarchy


# Fail closed when a new primitive appears: a guessed cell class can hide state.
COMBINATIONAL = frozenset({
    '$buf', '$not', '$pos', '$neg', '$and', '$or', '$xor', '$xnor',
    '$reduce_and', '$reduce_or', '$reduce_xor', '$reduce_xnor', '$reduce_bool',
    '$logic_not', '$logic_and', '$logic_or', '$shl', '$shr', '$sshl', '$sshr',
    '$shift', '$shiftx', '$lt', '$le', '$eq', '$ne', '$eqx', '$nex', '$ge', '$gt',
    '$add', '$sub', '$mul', '$div', '$mod', '$pow', '$mux', '$pmux', '$bmux',
    '$demux', '$bwmux', '$concat', '$slice',
})
STATE = {'$dff': ('CLK', None), '$adff': ('CLK', 'ARST'),
         '$aldff': ('CLK', 'ALOAD'), '$dlatch': ('EN', None)}


def build_clock_inventory(design, top):
    graph = build_hierarchy(design, top)
    modules = design['modules']
    parents, labels, nodes, unconnected = {}, {}, {}, []

    def key(path, bit):
        if isinstance(bit, str):
            if bit not in {'0', '1', 'x', 'z'}:
                raise ValueError('Unsupported Yosys constant')
            return ('constant', bit)
        if type(bit) is not int:
            raise ValueError('Invalid Yosys signal bit')
        return (path, bit)

    def find(k):
        parents.setdefault(k, k)
        root = k
        while parents[root] != root:
            root = parents[root]
        while parents[k] != k:
            previous = parents[k]
            parents[k] = root
            k = previous
        return root

    def join(a, b):
        a, b = find(a), find(b)
        if a != b:
            # Constants are handled after all unions, including indirect aliases.
            parents[b] = a

    for node in graph['instances']:
        path, module = node['instance_path'], modules[node['elaborated_module']]
        nodes[path] = module
        if module.get('memories') or module.get('processes'):
            raise ValueError('Inventory requires processed cells; memories need an explicit policy')
        for name, net in {**module.get('netnames', {}), **module.get('ports', {})}.items():
            for index, bit in enumerate(net['bits']):
                k = key(path, bit)
                find(k)
                if not net.get('hide_name', 0):
                    labels.setdefault(k, set()).add(f'{path}/{name}[{index}]')
        for cell_name, cell in module.get('cells', {}).items():
            kind = cell['type']
            if kind not in modules and kind not in STATE and kind not in COMBINATIONAL:
                raise ValueError(f'Unsupported inventory primitive: {kind}')
            if kind == '$buf':
                a, y = cell['connections']['A'], cell['connections']['Y']
                if len(a) != len(y):
                    raise ValueError('Width-changing buffer is not an alias')
                for left, right in zip(a, y):
                    join(key(path, left), key(path, right))
            elif kind in modules:
                child_path = path + '/' + cell_name
                child = modules[kind]
                if set(cell['connections']) - set(child.get('ports', {})):
                    raise ValueError('Unexpected instance port binding')
                for port, spec in child['ports'].items():
                    bits = cell['connections'].get(port, [])
                    if not bits and spec['direction'] == 'output':
                        unconnected.append({'instance_path': child_path, 'port': port, 'width': len(spec['bits'])})
                        continue  # Unconnected outputs do not alias parent nets.
                    if spec['direction'] not in {'input', 'output'} or len(bits) != len(spec['bits']):
                        raise ValueError('Unsupported instance direction or width')
                    for parent_bit, child_bit in zip(bits, spec['bits']):
                        join(key(path, parent_bit), key(child_path, child_bit))
    aliases, constants = {}, {}
    for k, names in labels.items():
        aliases.setdefault(find(k), set()).update(names)
    for k in list(parents):
        if k[0] == 'constant':
            constants.setdefault(find(k), set()).add(k[1])
    if any(len(values) != 1 for values in constants.values()):
        raise ValueError('Conflicting constants on aliased nets')

    resolved = {}

    def signal(path, bit):
        root = find(key(path, bit))
        if root in resolved:
            return resolved[root]
        if root in constants:
            return {'constant': next(iter(constants[root]))}
        names = sorted(aliases.get(root, []), key=lambda n: (len(n), n))
        if not names:
            raise ValueError('Unresolved signal without a named alias')
        resolved[root] = {'signal': names[0], 'aliases': names}
        return resolved[root]

    def vector(path, bits):
        return [signal(path, bit) for bit in bits]

    records, bindings = [], {}
    for path, module in nodes.items():
        bindings[path] = {name: vector(path, port['bits']) for name, port in module['ports'].items()}
        for name, cell in sorted(module.get('cells', {}).items()):
            kind = cell['type']
            if kind not in STATE:
                continue
            clock_port, reset_port = STATE[kind]
            connections, parameters = cell['connections'], cell['parameters']
            if len(connections[clock_port]) != 1:
                raise ValueError('State clock/latch enable must be scalar')
            polarity = int(parameters['EN_POLARITY' if kind == '$dlatch' else 'CLK_POLARITY'], 2)
            record = {'instance_path': path, 'cell_name': name, 'cell_type': kind,
                      'width': len(connections['Q']), 'clock_or_enable': signal(path, connections[clock_port][0]),
                      'polarity': polarity, 'source': cell.get('attributes', {}).get('src'),
                      'q': vector(path, connections['Q']), 'reset': None}
            if reset_port:
                if len(connections[reset_port]) != 1:
                    raise ValueError('Asynchronous control must be scalar')
                reset = {'port': reset_port, 'signal': signal(path, connections[reset_port][0]),
                         'active_level': int(parameters['ARST_POLARITY' if kind == '$adff' else 'ALOAD_POLARITY'], 2)}
                if kind == '$aldff':
                    reset['load_values'] = vector(path, connections['AD'])
                    reset['constant_load'] = all('constant' in x and x['constant'] in {'0', '1'} for x in reset['load_values'])
                else:
                    reset['value_binary'] = parameters['ARST_VALUE']
                record['reset'] = reset
            records.append(record)
    return {'schema_version': 1, 'kind': 'structural_clock_reset_inventory', 'status': 'PASS',
            'top': top, 'instance_count_including_top': len(nodes), 'port_bindings': bindings,
            'unconnected_instance_outputs': unconnected,
            'state_cell_count': len(records), 'state_bit_count': sum(r['width'] for r in records),
            'state_cells_by_type': dict(Counter(r['cell_type'] for r in records)), 'state_cells': records,
            'scope': 'Processed hierarchy port/buffer aliases and supported state cells; not CDC/RDC, reachability, timing or equivalence'}

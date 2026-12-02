"""Assert-only sample/transparent-latch lemmas on unchanged native models.

These are single-model transition lemmas, not a source/native equivalence
theorem or an assume-guarantee composition rule. IP aliases belong to callers.
"""
from copy import deepcopy
import json
from pathlib import Path
import re

from .execution import save_json, sha256
from .native_formal import inspect_native_model, verify_native_binding
from .sequential_results import classify_sby


FAMILIES = ('samples', 'gate', 'transparent', 'hold')
COVERS = ('root_low', 'root_high', 'gate_high', 'hold_high', 'scan_low')
SIGNALS = ('root', 'gated', 'latch', 'enable', 'scan')
PREFIX = 'rtl_history_'


def observe_native_history(model, aliases, directory):
    """Add output aliases only; keep every cell, connection and init byte-value.

    Sample registers are found by their D connectivity, never generated names
    or bit numbers borrowed from another elaboration. Every matching FF is used.
    """
    inspect_native_model(model['path'], model['sha256'], model['top'])
    if set(aliases) != set(SIGNALS):
        raise ValueError('History needs exactly root/gated/latch/enable/scan aliases')
    design = json.loads(Path(model['path']).read_text())
    module = design['modules'][model['top']]
    if any(n.startswith(PREFIX) for n in [*module['ports'], *module['netnames']]):
        raise ValueError('Reserved history observation name already exists')
    bits = {}
    for name in SIGNALS:
        net = module['netnames'].get(aliases[name])
        if net is None or len(net['bits']) != 1 or type(net['bits'][0]) is not int:
            raise ValueError('History alias must resolve to one nonconstant bit: ' + name)
        bits[name] = net['bits'][:]
    if len({b[0] for b in bits.values()}) != len(bits):
        raise ValueError('History signal roles must be distinct')
    samples = {}
    for name in ('root', 'gated', 'latch'):
        rows = [{'cell': n, 'D': c['connections']['D'][:], 'Q': c['connections']['Q'][:]}
                for n, c in sorted(module['cells'].items())
                if c['type'] == '$ff' and c['connections']['D'] == bits[name]]
        if not rows and name != 'gated':
            raise ValueError('No native sample FF for ' + name)
        samples[name] = rows
        if rows:
            bits[name + '_samples'] = [b for r in rows for b in r['Q']]
    observations = {}
    for name, vector in bits.items():
        port = PREFIX + name + '_o'
        module['ports'][port] = {'direction': 'output', 'bits': vector[:]}
        module['netnames'][port] = {'hide_name': 0, 'bits': vector[:], 'attributes': {}}
        observations[port] = len(vector)
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    path = directory / 'observed.json'
    save_json(path, design)
    observed = {'path': str(path), 'sha256': sha256(path), 'top': model['top']}
    inspect_native_model(path, observed['sha256'], model['top'])
    plan = {'schema_version': 1, 'kind': 'native_history_observations',
            'original': deepcopy(model), 'observed': observed, 'aliases': dict(aliases),
            'observations': observations, 'samples': samples,
            'scope': 'Single native model; no internal equality, source equivalence or composition assumed'}
    save_json(directory / 'plan.json', plan)
    return {'path': str(directory / 'plan.json'), 'sha256': sha256(directory / 'plan.json')}


def load_history_plan(receipt):
    path = Path(receipt['path'])
    if sha256(path) != receipt['sha256']:
        raise ValueError('First history plan SHA differs')
    plan = json.loads(path.read_text())
    for key in ('original', 'observed'):
        model = plan[key]
        inspect_native_model(model['path'], model['sha256'], model['top'])
    original = json.loads(Path(plan['original']['path']).read_text())
    observed = json.loads(Path(plan['observed']['path']).read_text())
    module = observed['modules'][plan['observed']['top']]
    for port, width in plan['observations'].items():
        if module['ports'][port]['direction'] != 'output' or len(module['ports'][port]['bits']) != width:
            raise ValueError('History observation metadata differs')
        del module['ports'][port]
        del module['netnames'][port]
    if observed != original:
        raise ValueError('History observations changed native logic, interface or initialization')
    return plan


def assertion_body(widths, *, namespace, family=None):
    if family is not None and family not in FAMILIES:
        raise ValueError('Unknown native history lemma family')
    if not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', namespace):
        raise ValueError('Plain history namespace required')
    def signal(name):
        return namespace + PREFIX + name + '_o'
    root, gated, latch, enable, scan = [signal(n) for n in SIGNALS]
    valid = namespace + 'history_valid'
    seen_low = namespace + 'history_seen_low'
    lines = [f'reg {valid} = 0;', f'always @($global_clock) {valid} <= 1;',
             f'reg {seen_low} = 0;', f'always @($global_clock) if (!{root}) {seen_low} <= 1;']
    if family in (None, 'samples'):
        lines += ['always @($global_clock) begin', f'  if ({valid}) begin']
        for name in ('root', 'gated', 'latch'):
            port = PREFIX + name + '_samples_o'
            if port not in widths:
                continue  # An isolated gate output may have no state consumers.
            width = widths[port]
            lines.append(f'    assert({namespace + port} == {{{width}{{$past({signal(name)})}}}});')
        lines += ['  end', 'end']
    if family in (None, 'gate'):
        # clk2fflogic may replace the clock consumer with a separate sampled
        # enable. Its arbitrary startup value need not equal the retained latch
        # alias before a low sample. A history guard is a premise of this lemma,
        # never an input constraint or an initialization of either DUT record.
        lines.append(f'always @* if (!{root} || {seen_low}) assert({gated} == ({root} & {latch}));')
    if family in (None, 'transparent'):
        lines.append(f'always @* if (!{root}) assert({latch} == ({enable} | {scan}));')
    if family in (None, 'hold'):
        lines.append(f'always @($global_clock) if ({valid} && {root}) assert({latch} == $past({latch}));')
    return '\n'.join(lines) + '\n'


def history_miter(plan, *, family=None):
    """No environmental assumptions: clocks/reset/data may change every step."""
    def build(ports, context):
        inputs = [n for n, p in ports.items() if p['direction'] == 'input']
        outputs = list(plan['observations'])
        lines = ['module rtl_engine_seq_miter(' + ', '.join(inputs) + ');']
        lines += [f'input wire [{ports[n]["width"]-1}:0] {n};' for n in inputs]
        lines += [f'wire [{ports[n]["width"]-1}:0] h_{n};' for n in outputs]
        connections = [f'.{n}({n})' for n in inputs] + [f'.{n}(h_{n})' for n in outputs]
        lines.append('gold_dut gold(' + ', '.join(connections) + ');')
        lines.append(assertion_body(plan['observations'], namespace='h_', family=family))
        r, g, s = ['h_' + PREFIX + n + '_o' for n in ('root', 'gated', 'scan')]
        conditions = [f'!{r}', r, g, f'{r} && $past({r})', f'!{r} && {s}']
        for name, condition in zip(COVERS, conditions):
            lines.append(f'always @($global_clock) cover_{name}: cover(h_history_valid && ({condition}));')
        return '\n'.join(lines + ['endmodule', ''])
    return build


def bridge_strengthener(receipt, proofs):
    """Use independently proved lemmas as ASSERTS, never as assumptions.

    This does not close cross-model state alignment or qualify a source bridge.
    Every physical-output assertion and environmental assumption is retained.
    """
    plan = load_history_plan(receipt)
    proofs = deepcopy(proofs)
    if set(proofs) != set(FAMILIES):
        raise ValueError('All independent history lemma families are required')
    for family, proof in proofs.items():
        work = Path(proof['input_binding']['path']).parent / 'prove'
        native = classify_sby(work, proof['returncode'])
        if (proof['status'] != 'PASS' or not proof.get('basecase_passed') or not proof.get('induction_passed')
                or verify_native_binding(proof)['status'] != 'PASS'
                or not proof.get('evidence_sha256')
                or any(not Path(p).is_file() or sha256(Path(p)) != h for p, h in proof['evidence_sha256'].items())
                or native['status'] != 'PASS' or not native['basecase_passed'] or not native['induction_passed']
                or proof['native_copy_sources'].get(str(work / 'src/gold.json')) != plan['observed']['path']
                or proof['expected_input_sha256'].get(plan['observed']['path']) != plan['observed']['sha256']):
            raise ValueError('History lemma lacks bound native base/induction PASS: ' + family)
        miter = Path(proof['input_binding']['path']).parent / 'miter.sv'
        expected = history_miter(plan, family=family)(proof['models']['gold']['ports'], proof['proof_context'])
        if miter.read_text() != expected:
            raise ValueError('History proof does not assert the requested lemma: ' + family)

    def extend(text, ports):
        # Checks also run at invocation so changed evidence is never reused.
        load_history_plan(receipt)
        if any(verify_native_binding(p)['status'] != 'PASS' or any(
                not Path(path).is_file() or sha256(Path(path)) != h for path, h in p['evidence_sha256'].items())
                for p in proofs.values()):
            raise ValueError('History proof binding changed before bridge construction')
        if set(plan['observations']) & set(ports):
            raise ValueError('Physical interface collides with history observations')
        lines = [f'wire [{width-1}:0] h_{n};' for n, width in plan['observations'].items()]
        connections = ''.join(f', .{n}(h_{n})' for n in plan['observations'])
        text, count = re.subn(r'(gate_dut gate\([^\n]*)(\);)', lambda m: m[1] + connections + m[2], text)
        if count != 1 or not text.endswith('endmodule\n'):
            raise ValueError('Unexpected canonical source/native miter structure')
        return text[:-len('endmodule\n')] + '\n'.join(lines) + '\n' + assertion_body(
            plan['observations'], namespace='h_') + 'endmodule\n'
    return extend

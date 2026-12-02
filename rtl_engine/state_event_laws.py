"""Single-native-model event laws; no source/native equality is assumed.

The original source state inventory specifies the laws. Observations are resolved
through shared per-bit aliases in the bound preparation, never copied bit IDs or
generated FF names. These local transition laws do not close core equivalence.
"""
from copy import deepcopy
import json
from pathlib import Path
import re

from .alignment_partitions import load_alignment
from .execution import save_json, sha256
from .native_formal import inspect_native_model, verify_native_binding
from .sequential_results import classify_sby
from .state_boundary import _inspect


PREFIX = 'rtl_state_event_'
FAMILIES = ('reset', 'sample', 'hold', 'latch')


def build_event_observations(raw, native, top):
    source, states, _ = _inspect(raw, top)
    if set(native['modules']) != {top}:
        raise ValueError('Event laws require one flat native model')
    target = native['modules'][top]
    if any(n.startswith(PREFIX) for n in [*target['ports'], *target['netnames']]):
        raise ValueError('Reserved event observation collision')
    # Hidden aliases are allowed within this same first-bound normalization.
    # Every surviving alias for a source bit must agree on the native target.
    aliases = {}
    for name, net in source['netnames'].items():
        other = target['netnames'].get(name)
        if other is not None and len(other['bits']) == len(net['bits']):
            for i, bit in enumerate(net['bits']):
                aliases.setdefault(bit, set()).add(other['bits'][i])
    observed = deepcopy(native);module = observed['modules'][top]
    rows = [];observations = {}
    for i, (name, cell) in enumerate(sorted(states.items())):
        ports = {}
        for role, bits in sorted(cell['connections'].items()):
            vector = []
            for bit in bits:
                resolved = {bit} if type(bit) is str and bit in ('0', '1') else aliases.get(bit, set())
                if len(resolved) != 1 or any(type(b) is not int and b not in ('0', '1') for b in resolved):
                    raise ValueError('Missing/ambiguous/unknown event alias: ' + name + '/' + role)
                vector.append(next(iter(resolved)))
            port = f'{PREFIX}{i:04d}_{role}_o'
            module['ports'][port] = dict(direction='output', bits=vector[:])
            module['netnames'][port] = dict(hide_name=0, bits=vector[:], attributes={})
            observations[port] = len(vector);ports[role] = port
        rows.append(dict(cell=name, type=cell['type'], parameters=deepcopy(cell['parameters']),
                         width=len(cell['connections']['Q']), ports=ports))
    families = [f for f in FAMILIES if any(_applies(r, f) for r in rows)]
    return dict(schema_version=1, kind='native_state_event_observations', top=top,
                state_cells=len(rows), state_bits=sum(r['width'] for r in rows),
                cells=rows, observations=observations, families=families, observed=observed)


def _applies(row, family):
    return row['type'] == '$dlatch' if family == 'latch' else (
        row['type'] == '$adff' if family == 'reset' else row['type'] in {'$adff', '$dff'})


def observe_event_laws(parent_receipt, directory):
    parent = load_alignment(parent_receipt)
    folder = Path(parent['plan_path']).parent
    raw = json.loads((folder / 'source.json').read_text())
    model = parent['observed_model']
    native = json.loads(Path(model['path']).read_text())
    plan = build_event_observations(raw, native, model['top'])
    directory = Path(directory).resolve();directory.mkdir(parents=True, exist_ok=False)
    path = directory / 'observed.json';save_json(path, plan.pop('observed'))
    observed = dict(path=str(path), sha256=sha256(path), top=model['top'])
    inspect_native_model(path, observed['sha256'], model['top'])
    plan.update(parent=deepcopy(parent_receipt), original=deepcopy(model), observed=observed,
                scope='Single native transition laws; cross-model state and physical output proof NOT_RUN')
    save_json(directory / 'plan.json', plan)
    return dict(path=str(directory / 'plan.json'), sha256=sha256(directory / 'plan.json'))


def load_event_plan(receipt):
    path = Path(receipt['path'])
    if sha256(path) != receipt['sha256']:raise ValueError('First event plan SHA differs')
    plan = json.loads(path.read_text());parent = load_alignment(plan['parent'])
    if plan['original'] != parent['observed_model']:raise ValueError('Event model differs from parent')
    model = plan['observed'];inspect_native_model(model['path'], model['sha256'], model['top'])
    expected = build_event_observations(json.loads((Path(parent['plan_path']).parent / 'source.json').read_text()),
        json.loads(Path(plan['original']['path']).read_text()), model['top'])
    if json.loads(Path(model['path']).read_text()) != expected.pop('observed'):
        raise ValueError('Event observations changed original logic or initialization')
    if any(plan[k] != v for k, v in expected.items()):raise ValueError('Event plan coverage/semantics differs')
    return plan


def _terms(row, namespace):
    p = row['parameters'];s = {role: namespace + port for role, port in row['ports'].items()}
    terms = dict(q=s['Q'], d=s['D'])
    if row['type'] == '$dlatch':
        terms['open'] = s['EN'] if int(p['EN_POLARITY'], 2) else '!' + s['EN']
    else:
        active = s['CLK'] if int(p['CLK_POLARITY'], 2) else '!' + s['CLK']
        terms['edge'] = f'({active} && !$past({active}))'
        terms['reset'] = '1\'b0'
        if row['type'] == '$adff':
            reset = s['ARST'] if int(p['ARST_POLARITY'], 2) else '!' + s['ARST']
            terms['reset'] = f'({reset} || $past({reset}))'
            terms['value'] = f"{row['width']}'b{p['ARST_VALUE']}"
    return terms


def event_assertions(plan, *, namespace, family=None):
    if not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', namespace):raise ValueError('Plain event namespace required')
    if family is not None and family not in plan['families']:raise ValueError('Absent event law family')
    valid = namespace + 'event_valid'
    lines = [f'reg {valid} = 0;', f'always @($global_clock) {valid} <= 1;']
    for row in plan['cells']:
        t = _terms(row, namespace)
        for f in ([family] if family else plan['families']):
            if not _applies(row, f):continue
            if f == 'reset':condition, expected = t['reset'], t['value']
            elif f == 'sample':condition, expected = f"!{t['reset']} && {t['edge']}", f"$past({t['d']})"
            elif f == 'hold':condition, expected = f"!{t['reset']} && !{t['edge']}", f"$past({t['q']})"
            else:condition, expected = "1'b1", f"({t['open']} ? {t['d']} : $past({t['q']}))"
            lines.append(f"always @($global_clock) if ({valid} && ({condition})) assert({t['q']} == {expected});")
    return '\n'.join(lines) + '\n'


def event_miter(plan, *, family=None):
    def build(ports, context):
        inputs = [n for n, p in ports.items() if p['direction'] == 'input']
        lines = ['module rtl_engine_seq_miter(' + ', '.join(inputs) + ');']
        lines += [f'input wire [{ports[n]["width"]-1}:0] {n};' for n in inputs]
        lines += [f'wire [{w-1}:0] e_{n};' for n, w in plan['observations'].items()]
        con = [f'.{n}({n})' for n in inputs] + [f'.{n}(e_{n})' for n in plan['observations']]
        lines.append('gold_dut gold(' + ', '.join(con) + ');')
        lines.append(event_assertions(plan, namespace='e_', family=family))
        # Aggregate activation covers are separate from universal law acceptance.
        conditions = {}
        for f in plan['families']:
            row = next(r for r in plan['cells'] if _applies(r, f));t = _terms(row, 'e_')
            if f == 'reset':conditions['reset'] = t['reset'];conditions['reset_release'] = '!' + t['reset']
            elif f == 'sample':conditions[f] = f"!{t['reset']} && {t['edge']}"
            elif f == 'hold':conditions[f] = f"!{t['reset']} && !{t['edge']}"
            else:conditions['latch_open'] = t['open'];conditions['latch_closed'] = '!(' + t['open'] + ')'
        for name, condition in conditions.items():
            lines.append(f'always @($global_clock) cover_{name}: cover(e_event_valid && ({condition}));')
        return '\n'.join(lines + ['endmodule', ''])
    return build


def event_cover_names(plan):
    return [n for f in plan['families'] for n in
            (['reset', 'reset_release'] if f == 'reset' else ['latch_open', 'latch_closed'] if f == 'latch' else [f])]


def read_reset_witness(path, row):
    """Check a native reset-law trace independently; never imply RTL replay."""
    try:
        path = Path(path)
        if row['type'] != '$adff' or path.stat().st_size > 16*1024*1024:
            raise ValueError('Unsupported reset witness or trace size')
        required = {'e_event_valid': 1, 'e_' + row['ports']['ARST']: 1,
                    'e_' + row['ports']['Q']: row['width']}
        scopes = [];names = {};values = {};frames = [];step_code = None
        def finish():
            if step_code not in values:return
            # SMTBMC appends a terminal step marker without a value frame.
            # Partial frames are still rejected; no signal is carried forward.
            if not any(names.get(n, (None, None))[0] in values for n in required):return
            sample = {}
            for name, width in required.items():
                code, actual_width = names.get(name, (None, None));bits = values.get(code, '')
                if actual_width != width or len(bits) != width or set(bits)-set('01'):
                    raise ValueError('Missing or unknown reset witness value: ' + name)
                sample[name] = int(bits, 2)
            step_bits = values[step_code]
            if not step_bits or set(step_bits)-set('01'):raise ValueError('Unknown reset witness step')
            step = int(step_bits, 2)
            if step != len(frames):raise ValueError('Reset witness must start at zero without gaps')
            frames.append(dict(step=step, **sample))
        for line in path.read_text().splitlines():
            words = line.split()
            if line.startswith('$scope'):scopes.append(words[2])
            elif line.startswith('$upscope'):scopes.pop()
            elif line.startswith('$var'):
                code, name = words[3], words[4].lstrip('\\')
                if name == 'smt_step' and not scopes:step_code = code
                if scopes == ['rtl_engine_seq_miter'] and name in required:names[name] = (code, int(words[2]))
            elif line.startswith('#'):finish();values = {}
            elif len(words) == 2 and line.startswith('b'):values[words[1]] = words[0][1:]
            elif line and line[0] in '01xz':values[line[1:]] = line[0]
        finish();mismatches = [];rp = int(row['parameters']['ARST_POLARITY'], 2)
        reset_value = int(row['parameters']['ARST_VALUE'], 2)
        for previous, sample in zip(frames, frames[1:]):
            active = sample['e_' + row['ports']['ARST']] == rp or previous['e_' + row['ports']['ARST']] == rp
            if sample['e_event_valid'] and active and sample['e_' + row['ports']['Q']] != reset_value:
                mismatches.append(dict(step=sample['step'], observed=sample['e_' + row['ports']['Q']], expected=reset_value))
        if not mismatches:raise ValueError('No known reachable native reset-law mismatch')
        return dict(status='PASS', trace_sha256=sha256(path), mismatches=mismatches,
                    original_rtl_replay='NOT_RUN', functional_rtl_disproof=False)
    except (ValueError, OSError, KeyError, IndexError) as error:
        return dict(status='UNKNOWN', reason=str(error))


def verify_event_bank(receipt, proofs):
    """Require actual base+induction and exact model, property and first evidence."""
    plan = load_event_plan(receipt)
    if set(proofs) != set(plan['families']):raise ValueError('Incomplete event law bank')
    for family, proof in proofs.items():
        if verify_native_binding(proof)['status'] != 'PASS':raise ValueError('Event native binding differs')
        folder = Path(proof['input_binding']['path']).parent
        if json.loads((folder / 'native_result.json').read_text()) != proof:
            raise ValueError('Event proof metadata differs from its first native result')
        expected = event_miter(plan, family=family)(proof['models']['gold']['ports'], proof['proof_context'])
        native = classify_sby(folder / 'prove', proof['returncode'], timed_out=proof['status'] == 'TIMEOUT')
        if (proof['status'] != 'PASS' or not proof.get('basecase_passed') or not proof.get('induction_passed')
                or native['status'] != 'PASS' or not native['basecase_passed'] or not native['induction_passed']
                or not proof.get('evidence_sha256')
                or any(not Path(p).is_file() or sha256(Path(p)) != h for p, h in proof['evidence_sha256'].items())
                or proof['native_copy_sources'].get(str(folder / 'prove/src/gold.json')) != plan['observed']['path']
                or proof['expected_input_sha256'].get(plan['observed']['path']) != plan['observed']['sha256']
                or (folder / 'miter.sv').read_text() != expected):
            raise ValueError('Event law lacks identical-model canonical native base/induction PASS: ' + family)
    return plan


def event_strengthener(receipt, proofs):
    """Reassert independent local laws; do not assume them or alter original assertions."""
    frozen = deepcopy(proofs);verify_event_bank(receipt, frozen)
    def extend(text, ports):
        plan = verify_event_bank(receipt, frozen)
        if set(ports) & set(plan['observations']):raise ValueError('Event/physical interface collision')
        wires = [f'wire [{w-1}:0] e_{n};' for n, w in plan['observations'].items()]
        con = ''.join(f', .{n}(e_{n})' for n in plan['observations'])
        text, count = re.subn(r'(gate_dut gate\([^\n]*)(\);)', lambda m: m[1] + con + m[2], text)
        if count != 1 or not text.endswith('endmodule\n'):raise ValueError('Unexpected canonical bridge')
        return text[:-len('endmodule\n')] + '\n'.join(wires) + '\n' + event_assertions(plan, namespace='e_') + 'endmodule\n'
    return extend

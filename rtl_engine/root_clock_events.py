"""Explicit pausable-root event model. Separate from the free-running F4-B.

Pauses can be arbitrarily long and at either stable level. No fairness or
internal enable/state assumption is introduced. Initial reset runs two cycles.
"""
from .asynchronous_timing import initial_steps

ROOT_TIMING = dict(model='pausable_four_phase_global_clock', initial_phase=0,
    parked_phases=[0,2], advance_input='__root_advance',
    startup='forced_advance_for_two_reset_cycles', data_changes='actual_root_stable',
    reset_assertion='actual_root_stable', reset_deassertion='stable_low', fairness='none')


def build_root_miter(ports, context, *, extra_body='', comparison_guard=None):
    clock = context['clock']['port']
    reset = context['reset']['port']
    if context['reset']['kind'] != 'asynchronous' or initial_steps(context) != 8:
        raise ValueError('Root event v1 requires two asynchronous reset cycles')
    if context['environment']['fairness'] != 'none':
        raise ValueError('No root-clock fairness is supported')
    if context.get('timing') != ROOT_TIMING:
        raise ValueError('Explicit pausable-root timing v1 required; F4-B is unchanged')
    if any(n.startswith('__root_') for n in ports):
        raise ValueError('Reserved root harness name')
    inputs = [n for n,p in ports.items() if p['direction']=='input']
    outputs = [n for n,p in ports.items() if p['direction']=='output']
    if set(context['comparison']['outputs']) != set(outputs):
        raise ValueError('Every output must be compared')
    lines = ['module rtl_engine_root_miter('+','.join([*inputs,'__root_advance'])+');',
             'input wire __root_advance;']
    for n in inputs: lines.append(f'input wire [{ports[n]["width"]-1}:0] {n};')
    for role in ('gold','gate'):
        for n in outputs: lines.append(f'wire [{ports[n]["width"]-1}:0] __seq_{role}_{n};')
        con = [f'.{n}({n})' for n in inputs]+[f'.{n}(__seq_{role}_{n})' for n in outputs]
        lines.append(f'{role}_dut {role}('+','.join(con)+');')
    lines += ['reg [1:0] __root_phase=0;', 'reg [3:0] __root_ticks=0;',
        'reg __root_ready=0, __root_valid=0;', f'reg __root_prev_clock;',
        'reg [4:0] __root_parked=0;']
    for n in inputs:
        if n!=clock:lines.append(f'reg [{ports[n]["width"]-1}:0] __root_previous_{n};')
    lines += ['always @($global_clock) begin',
        '  __root_valid <= 1;',f'  __root_prev_clock <= {clock};',
        '  if (!__root_ready || __root_phase[0] || __root_advance) __root_phase <= __root_phase+1;',
        '  if (!__root_ready) begin',
        '    if (__root_ticks==7) __root_ready<=1; else __root_ticks<=__root_ticks+1;',
        '  end',
        f'  if (__root_ready && __root_valid && !__root_phase[0] && !__root_advance && {clock}==__root_prev_clock) begin',
        '    if (__root_parked<16) __root_parked<=__root_parked+1;',
        '  end else __root_parked<=0;']
    for n in inputs:
        if n!=clock:lines.append(f'  __root_previous_{n}<={n};')
    lines += ['end','always @* begin', f'  assume({clock}==__root_phase[1]);',
        f'  if (!__root_ready) assume({reset}==1\'b{context["reset"]["active_level"]});',
        f'  if (__root_valid && {clock}!=__root_prev_clock) begin']
    for n in inputs:
        if n!=clock:lines.append(f'    assume({n}==__root_previous_{n});')
    active=context['reset']['active_level']
    lines += ['  end',
        f"  if (__root_valid && __root_previous_{reset}==1'b{active} && {reset}!=1'b{active})",
        f'    assume(!{clock} && {clock}==__root_prev_clock);',
        "  assert(__root_ticks<=7);",
        "  if (!__root_ready) assert(__root_phase==__root_ticks[1:0]);"]
    for n,v in sorted(context['environment']['constant_inputs'].items()):
        lines.append(f"  assume({n}=={ports[n]['width']}'d{v});")
    guard='__root_ready'+(f' && ({comparison_guard})' if comparison_guard else '')
    for n in outputs: lines.append(f'  if ({guard}) assert(__seq_gold_{n}==__seq_gate_{n});')
    lines += ['end',extra_body,'endmodule','']
    return '\n'.join(lines)


def validate_root_samples(samples, context):
    if not samples:raise ValueError('Empty root event trace')
    clock,reset=context['clock']['port'],context['reset']['port']
    active=context['reset']['active_level']
    for i,row in enumerate(samples):
        values=row['inputs'];phase=row['phase']
        if (row['step']!=i or row['ready']!=int(i>=8) or phase not in range(4)
                or values[clock]!=(phase>>1) or values['__root_advance'] not in (0,1)):
            raise ValueError('Invalid root event sample')
        if i<8 and (phase!=i%4 or values[reset]!=active):
            raise ValueError('Initial root/reset prefix differs')
        for n,v in context['environment']['constant_inputs'].items():
            if values[n]!=v:raise ValueError('Root environment constants differ')
        if not i:continue
        previous=samples[i-1];p=previous['inputs'];prior=previous['phase']
        expected=(prior+1)%4 if not previous['ready'] or prior%2 or p['__root_advance'] else prior
        if phase!=expected:raise ValueError('Root phase advance differs from recorded input')
        if values[clock]!=p[clock] and any(values[n]!=p[n] for n in values if n not in (clock,'__root_advance')):
            raise ValueError('External data/reset changed on a root edge')
        if p[reset]==active and values[reset]!=active and (values[clock] or values[clock]!=p[clock]):
            raise ValueError('Reset release is not stable-low')

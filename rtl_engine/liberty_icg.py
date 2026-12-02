"""Fail-closed binary models from a bounded Liberty ICG statetable subset.

No missing cell function is guessed. Each input valuation must have one row;
only L/H/- input symbols, don't-care current state and L/H/N next state exist.
"""
from itertools import product
from pathlib import Path
import re

from .execution import sha256
from .technology_config import groups,attribute


def icg_model(path, digest, cell_name):
    path=Path(path)
    payload=path.read_bytes()
    import hashlib
    if hashlib.sha256(payload).hexdigest()!=digest:raise ValueError('Liberty SHA differs')
    text=re.sub(r'/\*.*?\*/|//[^\n]*','',payload.decode(),flags=re.S)
    bodies=[body for name,body in groups(text,'cell') if name==cell_name]
    if len(bodies)!=1:raise ValueError('One unique Liberty ICG cell required')
    body=bodies[0]
    if attribute(body,'clock_gating_integrated_cell')!='latch_posedge_precontrol':
        raise ValueError('Only explicit precontrol positive-edge ICG tables supported')
    pins=dict(groups(body,'pin'));roles={}
    for role,attr in [('clock','clock_gate_clock_pin'),('enable','clock_gate_enable_pin'),
                      ('scan','clock_gate_test_pin'),('output','clock_gate_out_pin')]:
        found=[p for p,b in pins.items() if re.search(r'\b'+attr+r'\s*:\s*true\s*;',b)]
        if len(found)!=1:raise ValueError('Missing/ambiguous ICG pin role '+role)
        roles[role]=found[0]
    if len(set(roles.values()))!=4:raise ValueError('ICG roles must be distinct')
    for role,p in roles.items():
        if attribute(pins[p],'direction')!=('output' if role=='output' else 'input'):
            raise ValueError('ICG pin direction differs')
    tables=re.findall(r'statetable\s*\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)\s*\{\s*table\s*:\s*"((?:\\.|[^"\\])*)"\s*;\s*\}',body,re.S)
    # Backslash-newline is a Liberty string continuation.
    if not tables:
        cleaned=re.sub(r'\\\r?\n','',body)
        tables=re.findall(r'statetable\s*\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)\s*\{\s*table\s*:\s*"([^"]*)"\s*;\s*\}',cleaned,re.S)
    if len(tables)!=1:raise ValueError('One supported state table required')
    inputs,state,table=tables[0];inputs=inputs.split();state=state.split()
    if (len(inputs)!=3 or set(inputs)!=set(roles[k] for k in ('clock','enable','scan'))
            or len(state)!=1 or state[0] not in pins or attribute(pins[state[0]],'direction')!='internal'):
        raise ValueError('Unexpected ICG state/input interface')
    if set(pins)!=set(inputs)|{state[0],roles['output']}:raise ValueError('Additional ICG pins unsupported')
    table=re.sub(r'\\\r?\n','',table);rows=[]
    for raw in table.split(','):
        fields=[x.strip() for x in raw.split(':')]
        if len(fields)!=3:raise ValueError('Malformed ICG state row')
        pattern=fields[0].split();current=fields[1];nxt=fields[2]
        if len(pattern)!=3 or set(pattern)-set(('L','H','-')) or current!='-' or nxt not in ('L','H','N'):
            raise ValueError('Unsupported ICG state-table semantics')
        rows.append((pattern,nxt))
    truth=[]
    for values in product((0,1),repeat=3):
        matches=[n for pattern,n in rows if all(t=='-' or v==int(t=='H') for t,v in zip(pattern,values))]
        if len(matches)!=1:raise ValueError('ICG table must cover each input once')
        # This initial subset is a transparent-low, hold-high ICG.
        clock=values[inputs.index(roles['clock'])]
        if (clock and matches[0]!='N') or (not clock and matches[0]=='N'):
            raise ValueError('State table disagrees with declared latch topology')
        truth.append(dict(inputs=list(values),next_state=matches[0]))
    function=attribute(pins[roles['output']],'state_function')
    normalized=re.sub(r'[\s()]','',function)
    if normalized not in (state[0]+'&'+roles['clock'],roles['clock']+'&'+state[0]):
        raise ValueError('Unsupported ICG output state function')
    # Generate from the actual table, including its data truth values.
    lines=[f'// Binary functional model from Liberty SHA256 {digest}',
        '(* keep_hierarchy = 1 *)',f'module {cell_name}('+','.join([*inputs,roles['output']])+');',
        'input wire '+','.join(inputs)+';',f'output wire {roles["output"]};',f'reg {state[0]};',
        'always @* begin','  case ({'+','.join(inputs)+'})']
    for row in truth:
        if row['next_state']=='N':continue
        bits=''.join(map(str,row['inputs']));value=int(row['next_state']=='H')
        lines.append(f"    3'b{bits}: {state[0]} = 1'b{value};")
    lines += ['  endcase','end',f'assign {roles["output"]}={roles["clock"]} & {state[0]};','endmodule','']
    return '\n'.join(lines),dict(schema_version=1,cell=cell_name,liberty_sha256=digest,
        roles=roles,state=state[0],truth_table=truth,output_state_function=function,
        semantics='Binary zero-delay Liberty table; no four-state/timing qualification',area_um2=float(attribute(body,'area')))

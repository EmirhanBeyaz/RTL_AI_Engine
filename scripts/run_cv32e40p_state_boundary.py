"""Explicit CG-C local lemmas and bounded reset closure, never full-core PASS."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.postmap_verification import port_signature
from rtl_engine.sequential_runner import build_miter, run_formal
from rtl_engine.state_boundary import build_state_boundary, boundary_miter, DATA_PORT, CONTROL_PORT, OBSERVED_STATE
from . import cv32e40p_core_event_profile as event_profile
from .run_cv32e40p_core_event import run_core_event
from .run_cv32e40p_pilot import verify_checkout


def check_ledger(ledger):
    if not ledger or any(not Path(p).is_file() or sha256(Path(p)) != digest for p, digest in ledger.items()):
        raise ValueError('First captured boundary prerequisite/input changed or is missing')


def classify_bounded(directory, process, depth):
    """Only the finite prefix is certified; this is deliberately not classify_sby."""
    directory = Path(directory)
    log = directory / 'engine_0/logfile.txt'
    text = log.read_text(errors='replace') if log.is_file() else ''
    status = directory / 'status'
    words = status.read_text().split() if status.is_file() else []
    native = words[0] if words else None
    steps = sorted({int(x) for x in re.findall(r'Checking assertions in step (\d+)', text)})
    evidence = {'native_status': native, 'checked_steps': steps, 'depth': depth,
                'scope': 'Finite prefix only; no induction or unbounded equivalence', 'unbounded': False}
    if process['status'] == 'TIMEOUT' or native == 'TIMEOUT':
        return {**evidence, 'status': 'TIMEOUT'}
    if (process['returncode'] == 0 and native == 'PASS' and 'Status: passed' in text
            and steps == list(range(depth))):
        return {**evidence, 'status': 'PASS'}
    return {**evidence, 'status': 'ERROR' if native == 'ERROR' or process['returncode'] is None else 'UNKNOWN',
            'reason': 'Bounded prefix not established; failure is not a replayed physical counterexample'}


def export(runner, designs, top, relative):
    folder = runner.directory / relative
    folder.mkdir(parents=True)
    paths = {}
    inputs = {}
    for role, design in zip(('gold', 'gate'), designs):
        raw = folder / (role + '.json')
        save_json(raw, design)
        ys = folder / (role + '.ys')
        ys.write_text(f'read_json {relative}/{role}.json\nrename {top} {role}_dut\ncheck -assert\nwrite_verilog -noattr {relative}/{role}.v\n')
        process = runner.command(['yosys', '-Q', '-T', '-s', str(ys.relative_to(runner.directory))], relative + '/' + role + '.log', measure_resources=True)
        if process['status'] != 'PASS':
            raise ValueError('Boundary export: ' + process['status'])
        paths[role] = relative + '/' + role + '.v'
        inputs.update({str(p): sha256(p) for p in (raw, ys, folder / (role + '.v'))})
    return paths, inputs


def replay_local(runner, result, ports, paths, relative):
    """Replay the cut-input witness, not a reachable original RTL counterexample."""
    trace = Path(result['counterexamples'][0])
    if trace.stat().st_size > 16 * 1024 * 1024:
        return {'status': 'UNKNOWN', 'reason': 'Local witness exceeds limit'}
    scope, names, values = [], {}, {}
    step_code = None
    for line in trace.read_text().splitlines():
        words = line.split()
        if line.startswith('$scope'):
            scope.append(words[2])
        elif line.startswith('$upscope'):
            scope.pop()
        elif line.startswith('$var'):
            if not scope and words[4] == 'smt_step':
                step_code = words[3]
            elif scope == ['rtl_engine_seq_miter']:
                names[words[4].lstrip('\\')] = (words[3], int(words[2]))
        elif line.startswith('#') and step_code in values:
            break
        elif len(words) == 2 and line.startswith('b'):
            # All controls fail at combinational step 0. Stop before later
            # samples; do not fill missing VCD bits or infer a core prefix.
            values[words[1]] = words[0][1:]
    if step_code is None or values.get(step_code) != '0' * len(values.get(step_code, '')) or not values.get(step_code):
        return {'status': 'UNKNOWN', 'reason': 'No complete local step-zero sample'}
    inputs = {n: p for n, p in ports.items() if p['direction'] == 'input'}
    outputs = {n: p for n, p in ports.items() if p['direction'] == 'output'}
    expected = {**inputs, **{f'__seq_{r}_{n}': p for r in ('gold', 'gate') for n, p in outputs.items()}}
    parsed = {}
    for n, p in expected.items():
        if n not in names or names[n][1] != p['width']:
            return {'status': 'UNKNOWN', 'reason': 'Missing local witness vector'}
        bits = values.get(names[n][0], '')
        if len(bits) != p['width'] or set(bits) - set('01'):
            return {'status': 'UNKNOWN', 'reason': 'Unknown/incomplete local witness; no bits filled'}
        parsed[n] = bits
    folder = runner.directory / relative
    folder.mkdir(parents=True)
    tb = folder / 'replay_tb.sv'
    lines = ['module replay_tb;']
    lines += [f"reg [{p['width']-1}:0] {n};" for n, p in inputs.items()]
    for r in ('gold', 'gate'):
        lines += [f"wire [{p['width']-1}:0] {r}_{n};" for n, p in outputs.items()]
        lines += [r + '_dut ' + r + '(' + ', '.join([f'.{n}({n})' for n in inputs] + [f'.{n}({r}_{n})' for n in outputs]) + ');']
    lines += ['initial begin'] + [f"{n} = {p['width']}'b{parsed[n]};" for n, p in inputs.items()] + ['#2;']
    for r in ('gold', 'gate'):
        for n in outputs:
            lines += [f'$display("LOCAL {r} {n}=%b", {r}_{n});']
    lines += ['$finish; end', 'endmodule', '']
    tb.write_text('\n'.join(lines))
    executable = folder / 'replay.vvp'
    ledger = {str(p): sha256(p) for p in [trace, tb, *[runner.directory / p for p in paths.values()]]}
    compile_result = runner.command(['iverilog', '-g2012', '-s', 'replay_tb', '-o', str(executable.relative_to(runner.directory)),
                                     *paths.values(), str(tb.relative_to(runner.directory))], relative + '/compile.log', measure_resources=True)
    if compile_result['status'] != 'PASS':
        return {'status': compile_result['status'], 'reason': 'Local replay compilation failed'}
    ledger[str(executable)] = sha256(executable)
    simulation = runner.command(['vvp', str(executable.relative_to(runner.directory))], relative + '/simulation.log', measure_resources=True)
    actual = {}
    for line in Path(simulation['log']).read_text().splitlines():
        match = re.fullmatch(r'LOCAL (gold|gate) ([A-Za-z0-9_]+)=([01xz]+)', line)
        if match:
            key = '__seq_' + match[1] + '_' + match[2]
            if key in actual:
                return {'status': 'ERROR', 'reason': 'Duplicate replay value'}
            actual[key] = match[3]
    wanted = {n: v for n, v in parsed.items() if n not in inputs}
    mismatch = [n for n in outputs if actual.get('__seq_gold_' + n) != actual.get('__seq_gate_' + n)]
    status = ('PASS' if simulation['status'] == 'PASS' and actual == wanted and mismatch else 'UNKNOWN')
    check_ledger(ledger)
    return {'status': status, 'trace': str(trace), 'mismatching_ports': mismatch, 'input_sha256': ledger,
            'cut_state_forced': True, 'original_rtl_replay': False, 'core_reachability': 'NOT_RUN',
            'scope': 'Only stateless cut-model Icarus replay of an arbitrary shared-Q witness; never functional core FAIL'}


def mutate(design, top, fault):
    design = deepcopy(design)
    module = design['modules'][top]
    cells = module['cells']
    selected = next(c for n, c in sorted(cells.items()) if c['type'] == '$adff' and c['connections']['CLK'] != module['ports']['clk_i']['bits'])
    if fault == 'clock':
        selected['connections']['CLK'] = module['ports']['clk_i']['bits'][:]
    elif fault == 'polarity':
        selected['parameters']['ARST_POLARITY'] = format(1 - int(selected['parameters']['ARST_POLARITY'], 2), '032b')
    elif fault == 'data':
        bit = max(b for net in module['netnames'].values() for b in net['bits'] if type(b) is int) + 1
        old = selected['connections']['D'][0]
        selected['connections']['D'][0] = bit
        cells['local_negative_data_inverter'] = {'hide_name': 0, 'type': '$not', 'attributes': {},
            'parameters': {'A_SIGNED': format(0, '032b'), 'A_WIDTH': format(1, '032b'), 'Y_WIDTH': format(1, '032b')},
            'port_directions': {'A': 'input', 'Y': 'output'}, 'connections': {'A': [old], 'Y': [bit]}}
    else:
        raise ValueError('Unknown local control')
    return design


def run_state_boundary(output_root, database, *, event_result=None, timeout=60, env=None):
    started = time.monotonic()
    directory = Path(output_root).resolve() / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex[:8])
    directory.mkdir(parents=True)
    report = {'schema_version': 1, 'kind': 'cv32e40p_state_boundary_feasibility', 'name': 'cv32e40p_state_boundary_feasibility',
              'run_id': directory.name, 'top': 'cv32e40p_top', 'directory': str(directory), 'result_path': str(directory / 'results.json'),
              'status': 'RUNNING', 'input_sha256': {}, 'trials': [], 'best': None, 'comparison_key': None,
              'optimization_success': False, 'core_equivalence': {'status': 'NOT_RUN'},
              'gates': {'CG-C': {'status': 'PARTIAL'}, 'CG-D': {'status': 'NOT_RUN'}, 'CG-E': {'status': 'NOT_RUN'}},
              'measurement': {'status': 'NOT_RUN'}, 'started_utc': datetime.now(timezone.utc).isoformat()}
    store = ExperimentStore(database)
    store.begin(report)

    def remember(ledger):
        check_ledger(ledger)
        for p, h in ledger.items():
            if report['input_sha256'].setdefault(p, h) != h:
                raise ValueError('First boundary input hash changed')

    try:
        if type(timeout) not in (int, float) or not 1 <= timeout <= 180:
            raise ValueError('Invalid native boundary budget')
        if event_result is None:
            event_result = run_core_event(directory / 'event_dependency', database, env=env)['result_path']
        event_result = Path(event_result).resolve()
        dep = json.loads(event_result.read_text())
        if (dep['kind'] != 'cv32e40p_core_event_feasibility' or dep['schema_version'] != 2 or dep['integrity_status'] != 'PASS'
                or dep['status'] not in {'PASS', 'TIMEOUT', 'UNKNOWN'} or dep['normal_fetch_validation']['status'] != 'PASS'):
            raise ValueError('Explicit v2 core event prerequisite is incomplete or unsupported')
        remember({str(event_result): sha256(event_result), **dep['input_sha256']})
        report['event_dependency'] = str(event_result)
        report['inherited_core_status'] = dep['status']
        report['dependency_scope'] = 'Existing evidence revalidated by first hashes; only boundary proofs below are new runs'
        top = event_profile.TOP
        designs = {n: json.loads(Path(p['native_json']).read_text()) for n, p in dep['preparation'].items()}
        lock_path = PROJECT / 'configs/cv32e40p_source.lock.json'
        lock = json.loads(lock_path.read_text())
        remember({str(lock_path): sha256(lock_path)})
        report['source_before'] = verify_checkout(PROJECT / lock['directory'], lock, directory / 'provenance/before')
        automation = [Path(__file__), PROJECT / 'rtl_engine/state_boundary.py', PROJECT / 'rtl_engine/sequential_runner.py']
        for p in automation:
            target = directory / 'automation' / p.name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(p.read_bytes())
            remember({str(target): sha256(p)})
        config = SimpleNamespace(top=top, frontend='slang', parameters={}, proof_context={'reset': {'kind': 'synchronous'}}, timeout_seconds=timeout, depth=1)
        runner = EDARunner(config, directory, env=env)
        report['tools'] = runner.inspect_tools()
        for tool, command in {'sby': ['sby', '--version'], 'bitwuzla': ['bitwuzla', '--version'], 'iverilog': ['iverilog', '-V'], 'vvp': ['vvp', '-V']}.items():
            report['tools'][tool] = runner.command(command, 'tools/' + tool + '.log', 15)
        if any(v.get('status') != 'PASS' for k, v in report['tools'].items() if isinstance(v, dict) and 'status' in v) or report['tools']['status'] != 'PASS':
            raise ValueError('Required native boundary tool unavailable')
        positive = None
        for name, candidate in [('candidate', designs['candidate']), ('reflexive', designs['reference']),
                                ('physical_output_fault', designs['output_fault']),
                                ('clock_fault', mutate(designs['candidate'], top, 'clock')),
                                ('data_fault', mutate(designs['candidate'], top, 'data'))]:
            boundary = build_state_boundary(designs['reference'], candidate, top)
            if name == 'candidate':
                positive = boundary
                metadata = {k: v for k, v in boundary.items() if k not in {'cuts', 'observed'}}
                save_json(directory / 'boundary.json', metadata)
                remember({str(directory / 'boundary.json'): sha256(directory / 'boundary.json')})
            paths, inputs = export(runner, boundary['cuts'], top, 'models/' + name)
            remember(inputs)
            ports = port_signature(boundary['cuts'][0]['modules'][top])
            folder = directory / 'proofs' / name
            folder.mkdir(parents=True)
            proof = run_formal(runner, name, ports, 'prove', relative='proofs/' + name,
                               gold_path=paths['gold'], gate_path=paths['gate'], miter_builder=boundary_miter,
                               measure_resources=True, flatten=name in {'candidate', 'reflexive'})
            remember(event_profile.formal_inputs(proof, directory))
            proof['evidence_sha256'] = {str(p): sha256(p) for p in [folder / 'prove/status', folder / 'prove.log',
                folder / 'prove/engine_0/logfile_basecase.txt', folder / 'prove/engine_0/logfile_induction.txt'] if p.is_file()}
            remember(proof['evidence_sha256'])
            trial = {'name': name, 'source_sha256': sha256(directory / 'models' / name / 'gate.json'),
                     'synthesis': {'status': 'NOT_RUN'}, 'eligible': False,
                     'local_equivalence': proof, 'equivalence': {'status': 'NOT_RUN', 'reason': 'Conditional lemma is not a full-core verdict'}}
            report['trials'].append(trial)
            if proof['status'] == 'FAIL':
                trial['cut_replay'] = replay_local(runner, proof, ports, paths, 'replays/' + name)
                if trial['cut_replay']['status'] != 'PASS':
                    proof.update(raw_formal_status='FAIL', status='UNKNOWN', reason='Local witness lacks independent cut-model replay')
                else:
                    remember(trial['cut_replay']['input_sha256'])
            proof['counterexample_scope'] = 'Arbitrary shared current Q; not reachable original RTL'
            print('State boundary:', name, proof['status'], flush=True)
        # A changed primitive reset semantics must be rejected before cutting.
        try:
            build_state_boundary(designs['reference'], mutate(designs['candidate'], top, 'polarity'), top)
        except ValueError as error:
            report['reset_polarity_control'] = {'status': 'PASS', 'observed_status': 'ERROR', 'reason': str(error)}
        else:
            raise ValueError('Changed reset polarity was silently accepted')
        paths, inputs = export(runner, positive['observed'], top, 'models/reset_prefix')
        remember(inputs)
        ports = port_signature(positive['observed'][0]['modules'][top])
        ctx = deepcopy(dep['proof_context'])
        ctx['comparison']['outputs'] += [OBSERVED_STATE, CONTROL_PORT]
        folder = directory / 'reset_prefix'
        folder.mkdir()
        miter = folder / 'miter.sv'
        miter.write_text(build_miter(ports, ctx))
        depth = 12
        sby = folder / 'prefix.sby'
        sby.write_text('[options]\nmode bmc\ndepth 12\nmulticlock on\n[engines]\nsmtbmc bitwuzla\n[script]\n'
                       'read_verilog -formal -sv gold.v gate.v miter.sv\nprep -top rtl_engine_seq_miter\n[files]\n'
                       + paths['gold'] + '\n' + paths['gate'] + '\nreset_prefix/miter.sv\n')
        first = {str(p): sha256(p) for p in [miter, sby, *[directory / p for p in paths.values()]]}
        remember(first)
        process = runner.command(['sby', '-d', 'reset_prefix/native', 'reset_prefix/prefix.sby'], 'reset_prefix/prefix.log', measure_resources=True)
        bounded = {**process, **classify_bounded(folder / 'native', process, depth), 'context': ctx,
                   'relation_assumed': False, 'state_and_control_asserted': True, 'comparison_steps': [8, 9, 10, 11]}
        copies = {str(folder / 'native/src' / n): first[str(p)] for n, p in [('gold.v', directory / paths['gold']), ('gate.v', directory / paths['gate']), ('miter.sv', miter)]}
        remember(copies)
        report['reset_prefix'] = bounded
        bounded['evidence_sha256'] = {str(p): sha256(p) for p in [folder / 'native/status', folder / 'prefix.log', folder / 'native/engine_0/logfile.txt'] if p.is_file()}
        remember(bounded['evidence_sha256'])
        positives = all(t['local_equivalence']['status'] == 'PASS' for t in report['trials'][:2])
        negatives = all(t['local_equivalence']['status'] == 'FAIL' and t.get('cut_replay', {}).get('status') == 'PASS' for t in report['trials'][2:])
        report['obligations'] = {'shared_state_local_data': report['trials'][0]['local_equivalence']['status'],
            'shared_state_local_control': report['trials'][0]['local_equivalence']['status'],
            'shared_state_local_outputs': report['trials'][0]['local_equivalence']['status'],
            'bounded_reset_relation': bounded['status'], 'unbounded_event_composition': 'NOT_RUN',
            'open_premises': ['Mechanized event-history/transparent-latch composition from the reset prefix into an unbounded invariant; local shared-Q premise is not discharged globally'],
            'scope': 'All local assertions share one native proof; no separate per-cell runtime or independent certificate claim'}
        observed = [t['local_equivalence']['status'] for t in report['trials']] + [bounded['status']]
        report['status'] = ('PASS' if positives and negatives and bounded['status'] == 'PASS' else
                            'ERROR' if 'ERROR' in observed else 'TIMEOUT' if 'TIMEOUT' in observed else 'UNKNOWN')
        report['acceptance_scope'] = 'Boundary engineering/controls only; CG-C remains PARTIAL even when this package passes'
    except (OSError, ValueError, KeyError, TypeError) as error:
        report.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
    finally:
        try:
            check_ledger(report['input_sha256'])
            report['inputs_unchanged'] = True
            if report.get('source_before', {}).get('status') == 'PASS':
                report['source_after'] = verify_checkout(PROJECT / lock['directory'], lock, directory / 'provenance/after')
        except (OSError, ValueError) as error:
            report.update(status='ERROR', inputs_unchanged=False, reason=str(error))
        report['observed_wall_seconds'] = round(time.monotonic() - started, 6)
        commands = [json.loads(p.read_text()) for p in directory.rglob('*.command.json') if 'event_dependency' not in p.parts and 'provenance' not in p.parts]
        resources = [c['resources'] for c in commands if all(k in c.get('resources', {}) for k in ('user_seconds', 'system_seconds', 'max_rss_kib'))]
        report['resource_summary'] = {'command_count': len(commands), 'monitored_commands': len(resources),
            'user_seconds': sum(x['user_seconds'] for x in resources), 'system_seconds': sum(x['system_seconds'] for x in resources),
            'max_command_rss_kib': max((x['max_rss_kib'] for x in resources), default=None),
            'scope': 'Monitored child commands only; dependency/Git/Python/unmonitored costs excluded; RSS maximum is not a sum'}
        report['finished_utc'] = datetime.now(timezone.utc).isoformat()
        save_json(directory / 'results.json', report)
        store.finish(report)
        lines = ['# CV32E40P state-boundary obligations', '', 'Package: **' + report['status'] + '**. CG-C: **PARTIAL**.', '',
                 'Local shared-Q lemmas and bounded reset closure do not establish unbounded core equivalence.', '',
                 '| Control | Local native proof | Cut-only replay |', '|---|---|---|']
        lines += ['| ' + t['name'] + ' | ' + t['local_equivalence']['status'] + ' | ' + t.get('cut_replay', {}).get('status', 'NOT_RUN') + ' |' for t in report['trials']]
        lines += ['', 'Reset prefix: ' + report.get('reset_prefix', {}).get('status', 'NOT_RUN'), '', 'See results.json and boundary.json for explicit premises, bindings and native commands.', '']
        (directory / 'REPORT.md').write_text('\n'.join(lines))
        save_json(Path(output_root) / 'latest.json', {'status': report['status'], 'result_path': report['result_path']})
    print('State-boundary package:', report['status'], '; CG-C PARTIAL;', report['result_path'], flush=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--event-result', type=Path, help='Explicit immutable v2 event evidence; omission runs fresh prerequisites')
    parser.add_argument('--output-root', type=Path, default=PROJECT / 'artifacts/platforms/cv32e40p_state_boundary')
    parser.add_argument('--db', type=Path, default=PROJECT / 'artifacts/experiments/index.sqlite3')
    parser.add_argument('--timeout', type=float, default=60)
    args = parser.parse_args(argv)
    r = run_state_boundary(args.output_root, args.db, event_result=args.event_result, timeout=args.timeout)
    return 0 if r['status'] == 'PASS' else 2 if r['status'] in {'UNKNOWN', 'TIMEOUT'} else 1


if __name__ == '__main__':
    raise SystemExit(main())

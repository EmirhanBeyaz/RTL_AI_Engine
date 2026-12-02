"""Evidence-based SBY progress and output-obligation diagnostics, not proof rules."""
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from .execution import sha256


def projected_context(context, outputs):
    required = context['comparison']['outputs']
    if (type(outputs) is not list or not outputs or any(type(n) is not str for n in outputs)
            or len(set(outputs)) != len(outputs) or not set(outputs) <= set(required)):
        raise ValueError('Output obligations must be a nonempty unique subset of the physical outputs')
    result = deepcopy(context)
    result['comparison']['outputs'] = outputs[:]
    return result


def assumption_record(miter):
    lines = [line.strip() for line in miter.splitlines() if 'assume(' in line]
    return {'statements': lines, 'sha256': hashlib.sha256('\n'.join(lines).encode()).hexdigest()}


def proof_progress(result, work, depth):
    """A Checking/Trying line is an attempt, never a completed SMT query."""
    work = Path(work);evidence = {}
    def read(path):
        if not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
            return ''
        evidence[str(path)] = sha256(path)
        return path.read_text(errors='replace')
    base = read(work/'engine_0/logfile_basecase.txt')
    induction = read(work/'engine_0/logfile_induction.txt')
    engine = read(work/'engine_0/logfile.txt')
    read(work/'logfile.txt')
    checked = [int(n) for n in re.findall(r'Checking assertions in step (\d+)', base)]
    attempts = [int(n) for n in re.findall(r'Trying induction in step (\d+)', induction)]
    base_pass = bool(re.search(r'Status: passed', base, re.I))
    induction_pass = 'Temporal induction successful' in induction
    exhausted = 'Temporal induction failed!' in induction
    if result['status'] == 'TIMEOUT':
        diagnosis = 'resource_timeout'
    elif result['status'] == 'FAIL':
        diagnosis = 'reachable_basecase_counterexample_requires_source_replay'
    elif exhausted and base_pass:
        diagnosis = 'induction_exhausted_without_reachable_basecase_counterexample'
    elif result['status'] == 'ERROR':
        diagnosis = 'tool_or_evidence_error'
    else:
        diagnosis = 'completed' if result['status'] == 'PASS' else 'incomplete_proof'
    if result['status'] in {'PASS', 'FAIL'}:
        stage = 'completed'
    elif base or induction:
        stage = 'induction' if base_pass and not induction_pass else 'basecase_and_induction'
    else:
        stage = 'solver' if engine else 'model_preparation'
    elapsed = {}
    for name, text in [('basecase', base), ('induction', induction), ('engine', engine)]:
        times = re.findall(r'##\s+(\d+):(\d+):(\d+)', text)
        elapsed[name] = max((int(h)*3600+int(m)*60+int(s) for h,m,s in times), default=None)
    resources = result.get('resources', {})
    return {'schema_version': 1, 'native_status': result['status'], 'stage': stage,
            'native_work_directory': str(work),
            'diagnosis': diagnosis, 'induction_exhausted': exhausted,
            'depth': depth, 'basecase_passed': base_pass, 'induction_passed': induction_pass,
            'basecase_last_reported_assertion_step': max(checked, default=None),
            'basecase_verified_prefix_steps': depth if base_pass else None,
            'induction_attempted_steps': attempts, 'last_reported_elapsed_seconds': elapsed,
            'wall_seconds': result.get('duration_seconds'), 'resources': deepcopy(resources),
            'memory_max_rss_kib': resources.get('max_rss_kib'),
            'memory_note': 'GNU time child accounting; null means unavailable, including interrupted monitors',
            'evidence_sha256': evidence,
            'scope': 'Observed logs only; Checking/Trying is not completion; no verdict or reachability inference'}


def output_cones(path, top, outputs):
    """Conservative whole-cell sequential fan-in; no cutpoint is introduced."""
    module = json.loads(Path(path).read_text())['modules'][top]
    drivers = defaultdict(set)
    for name, cell in module['cells'].items():
        for port, bits in cell['connections'].items():
            if cell['port_directions'][port] == 'output':
                for bit in bits:
                    if type(bit) is int:drivers[bit].add(name)
    inputs = {b for p in module['ports'].values() if p['direction']=='input' for b in p['bits']}
    results = {}
    for output in outputs:
        todo = list(module['ports'][output]['bits']);bits = set();cells = set()
        while todo:
            bit = todo.pop()
            if type(bit) is not int or bit in bits:continue
            bits.add(bit)
            for name in drivers[bit]:
                if name in cells:continue
                cells.add(name);cell = module['cells'][name]
                todo.extend(b for n, bs in cell['connections'].items() if cell['port_directions'][n]=='input' for b in bs)
        state = [module['cells'][n] for n in cells if module['cells'][n]['type'] in {'$ff','$dff','$adff','$dlatch'}]
        results[output] = {'output_bits': len(module['ports'][output]['bits']), 'cell_count': len(cells),
                           'state_cell_count': len(state), 'state_bits': sum(len(c['connections']['Q']) for c in state),
                           'state_types': dict(Counter(c['type'] for c in state)), 'primary_input_bits': len(bits & inputs)}
    return {'scope': 'Conservative whole-cell sequential fan-in, including D/control feedback; not exact optimized SBY partitions',
            'model_path': str(path), 'model_sha256': sha256(Path(path)), 'outputs': results}


def summarize_obligations(required, obligations):
    """Report a conjunction only when every physical output has an obligation."""
    names = [x['output'] for x in obligations]
    if len(names) != len(set(names)) or not set(names) <= set(required):
        raise ValueError('Duplicate or unsupported output obligations')
    for row in obligations:
        if row['status'] not in {'PASS', 'FAIL', 'UNKNOWN', 'TIMEOUT', 'ERROR'}:
            raise ValueError('Unsupported obligation verdict')
        if row['status'] == 'PASS':
            proof = row['formal']
            if not (proof['status'] == 'PASS' and proof['basecase_passed'] and proof['induction_passed']
                    and proof['artifact_binding']['status'] == 'PASS'):
                raise ValueError('An output PASS requires native base, induction and first-input binding')
        if row['status'] == 'FAIL' and row.get('counterexample_replay', {}).get('status') != 'PASS':
            raise ValueError('An output FAIL requires an original-source/native counterexample replay')
    by_name = {x['output']: x for x in obligations}
    proven = [n for n in required if n in by_name and by_name[n]['status']=='PASS']
    unresolved = [n for n in required if n not in proven]
    counts = dict(Counter(x['status'] for x in obligations))
    if 'ERROR' in counts:status = 'ERROR'
    elif 'FAIL' in counts:status = 'FAIL'
    elif 'TIMEOUT' in counts:status = 'TIMEOUT'
    elif not unresolved:status = 'PASS'
    else:status = 'UNKNOWN'
    return {'status': status, 'required_outputs': list(required), 'executed_outputs': names,
            'proven_outputs': proven, 'failed_outputs': [n for n in names if by_name[n]['status']=='FAIL'],
            'timed_out_outputs': [n for n in names if by_name[n]['status']=='TIMEOUT'],
            'unresolved_outputs': unresolved, 'status_counts': counts, 'all_obligations_proven': not unresolved,
            'full_core_acceptance': 'NOT_RUN', 'affects_parent_acceptance': False,
            'scope': 'Independent full-design output obligations; no assumed cuts or state correspondence; parent acceptance is unchanged'}

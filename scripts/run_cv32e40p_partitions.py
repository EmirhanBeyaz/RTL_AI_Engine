"""Budgeted dependency-closed state obligations on unchanged CV32E40P models."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_preparation import verify_preparation
from rtl_engine.alignment_partitions import (load_alignment, partition_states, prove_partition,
                                            summarize_partitions, verify_partition_binding)
from rtl_engine.state_alignment import STATE_PORT
from scripts.run_cv32e40p_pilot import verify_checkout


def run_partitions(alignment_result, output_root, *, timeout_seconds=60, depth=24, max_proofs=2):
    if any(type(n) is not int or n < 1 for n in (timeout_seconds, depth, max_proofs)) or depth < 9:
        raise ValueError('Positive integer budgets and depth >=9 required')
    outer_path = Path(alignment_result).resolve();outer = json.loads(outer_path.read_text());prepared = outer['preparation']
    if verify_preparation(prepared)['status'] != 'PASS':raise ValueError('Original source/native preparation differs')
    path = Path(outer['directory']) / 'positive/result.json';receipt = dict(path=str(path), sha256=sha256(path))
    parent = load_alignment(receipt)
    if parent != outer['positive']:raise ValueError('Parent phase differs from outer experiment record')
    expected_ctx = deepcopy(prepared['config']['proof_context']);expected_ctx['comparison']['outputs'].append(STATE_PORT)
    if parent['proof_context'] != expected_ctx:raise ValueError('Parent assumptions differ from source preparation')
    out = Path(output_root).resolve() / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex[:8])
    out.mkdir(parents=True)
    report = dict(schema_version=1, kind='cv32e40p_alignment_partitions', status='RUNNING', directory=str(out),
        alignment_result=str(outer_path), parent=receipt, started_utc=datetime.now(timezone.utc).isoformat(),
        limits=dict(timeout_seconds=timeout_seconds, depth=depth, max_proofs=max_proofs),
        source_equivalence={'status': 'NOT_RUN'}, normalization_equivalence={'status': 'NOT_RUN'},
        full_core_acceptance='NOT_RUN', optimization_success=False, measurement={'status': 'NOT_RUN'},
        best=None, comparison_key=None, gates=deepcopy(outer['gates']),
        input_sha256={str(outer_path): sha256(outer_path), receipt['path']: receipt['sha256']})
    automation = out / 'automation';automation.mkdir()
    for source in [Path(__file__).resolve(), *sorted((PROJECT / 'rtl_engine').glob('*.py'))]:
        dest = automation / source.name;dest.write_bytes(source.read_bytes());report['input_sha256'][str(dest)] = sha256(dest)
    save_json(out / 'results.json', report)
    try:
        lockpath = PROJECT / 'configs/cv32e40p_source.lock.json';lock = json.loads(lockpath.read_text())
        report['input_sha256'][str(lockpath)] = sha256(lockpath)
        report['upstream_before'] = verify_checkout(PROJECT / 'third_party/cv32e40p', lock, out / 'upstream_before')
        folder = Path(parent['plan_path']).parent
        graph = partition_states(json.loads((folder / 'source.json').read_text()), json.loads(Path(parent['plan_path']).read_text()))
        graphpath = out / 'partitions.json';save_json(graphpath, graph);report['input_sha256'][str(graphpath)] = sha256(graphpath)
        report['graph_path'] = str(graphpath)
        runner = EDARunner(SimpleNamespace(**{n: deepcopy(prepared['config'][n]) for n in ('top', 'frontend', 'parameters')},
            proof_context=parent['proof_context'], timeout_seconds=timeout_seconds, depth=depth), out)
        pending = graph['groups'][:];results = []
        while pending and len(results) < max_proofs:
            proven = [r for r in results if r['status'] == 'PASS']
            ids = {r['group_id'] for r in proven}
            eligible = [g for g in pending if set(g['dependencies']) <= ids]
            if not eligible:break
            group = sorted(eligible, key=lambda g: (-len(g['indices']), g['id']))[0]
            result = prove_partition(runner, receipt, group['id'], relative='obligations/' + group['id'], supports=proven)
            results.append(result);pending.remove(group);report['obligations'] = results
            save_json(out / 'results.json', report)
            print(group['id'], len(group['indices']), 'bits:', result['status'], flush=True)
            if result['status'] == 'ERROR':raise ValueError(result.get('reason', 'Partition infrastructure ERROR'))
        report['summary'] = summarize_partitions(graph, results)
        ids = {r['group_id'] for r in results if r['status'] == 'PASS'}
        report['not_run'] = [{'id': g['id'], 'state_bits': len(g['indices']),
            'reason': 'unclosed_state_dependencies' if not set(g['dependencies']) <= ids else 'proof_budget',
            'unclosed_dependencies': sorted(set(g['dependencies']) - ids)} for g in pending]
        closed = next((r for r in results if r['status'] == 'PASS' and not r['support_ids']), None)
        if closed:
            model = parent['observed_model'];design = json.loads(Path(model['path']).read_text());m = design['modules'][model['top']]
            index = closed['group_indices'][0];old = m['ports'][STATE_PORT]['bits'][index]
            used = [b for c in m['cells'].values() for bs in c['connections'].values() for b in bs if type(b) is int]
            bit = max(used) + 1;m['ports'][STATE_PORT]['bits'][index] = bit;m['netnames'][STATE_PORT]['bits'][index] = bit
            m['cells']['partition_observation_negative'] = dict(type='$not', parameters=dict(A_SIGNED='0', A_WIDTH='1', Y_WIDTH='1'),
                attributes={},port_directions=dict(A='input',Y='output'),connections=dict(A=[old],Y=[bit]))
            mutant = out / 'observation_fault.json';save_json(mutant, design)
            report['negative'] = prove_partition(runner, receipt, closed['group_id'], relative='negative',
                target_model=dict(path=str(mutant), sha256=sha256(mutant), top=model['top']))
            if report['negative']['status'] != 'FAIL' or report['negative'].get('state_witness', {}).get('status') != 'PASS':
                raise ValueError('Observation negative lacks a known reachable state mismatch')
            report['negative_scope'] = 'Deliberately corrupted observer only; DUT behavior unchanged; not a functional RTL failure'
        else:report['negative'] = {'status': 'NOT_RUN', 'reason': 'No independently proved closed group'}
        report['upstream_after'] = verify_checkout(PROJECT / 'third_party/cv32e40p', lock, out / 'upstream_after')
        load_alignment(receipt)
        if verify_preparation(prepared)['status'] != 'PASS':raise ValueError('Original source preparation changed')
        if any(sha256(Path(p)) != h for p, h in report['input_sha256'].items()):raise ValueError('First partition driver inputs changed')
        report['status'] = report['summary']['status']
    except (ValueError, KeyError, OSError, TypeError) as error:
        report.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
    report['finished_utc'] = datetime.now(timezone.utc).isoformat();save_json(out / 'results.json', report)
    save_json(Path(output_root).resolve() / 'latest.json', {'status': report['status'], 'result_path': str(out / 'results.json')})
    print('Partitions recorded:', report['status'], out, flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--alignment-result', required=True)
    parser.add_argument('--output-root', default='artifacts/alignment_partitions/runs')
    parser.add_argument('--timeout-seconds', type=int, default=60)
    parser.add_argument('--depth', type=int, default=24)
    parser.add_argument('--max-proofs', type=int, default=2)
    args = parser.parse_args()
    r = run_partitions(args.alignment_result, args.output_root, timeout_seconds=args.timeout_seconds,
                       depth=args.depth, max_proofs=args.max_proofs)
    return 0 if r['status'] == 'PASS' else 2 if r['status'] in {'TIMEOUT', 'UNKNOWN'} else 1


if __name__ == '__main__':raise SystemExit(main())

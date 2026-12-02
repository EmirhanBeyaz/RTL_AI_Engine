"""Independent native clock/latch lemmas, then an assert-only core bridge trial."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_formal import verify_native_binding
from rtl_engine.native_history import (COVERS, FAMILIES, observe_native_history,
    load_history_plan, history_miter, bridge_strengthener)
from rtl_engine.native_preparation import _bridge_formal, verify_preparation
from scripts.run_cv32e40p_pilot import verify_checkout


def run_history(baseline_result, output_root, *, timeout_seconds=60, depth=24):
    if type(timeout_seconds) is not int or timeout_seconds < 1 or type(depth) is not int or depth < 9:
        raise ValueError('Positive integer timeout and depth >=9 required')
    baseline_path = Path(baseline_result).resolve()
    baseline = json.loads(baseline_path.read_text());prepared = baseline['preparation']
    if verify_preparation(prepared)['status'] != 'PASS':
        raise ValueError('Baseline native origin binding differs')
    out = Path(output_root).resolve() / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex[:8])
    out.mkdir(parents=True)
    report = {'schema_version': 1, 'kind': 'cv32e40p_native_history', 'directory': str(out), 'status': 'RUNNING',
        'baseline_result': str(baseline_path), 'baseline_status': baseline['positive']['proof']['status'],
        'lemma_status': 'NOT_RUN', 'source_equivalence': {'status': 'NOT_RUN'},
        'gates': {'CG-A': 'PASS', 'CG-B': 'PASS', 'CG-C': 'PARTIAL', 'CG-D': 'NOT_RUN', 'CG-E': 'NOT_RUN'},
        'measurement': {'status': 'NOT_RUN'}, 'optimization_success': False, 'best': None, 'comparison_key': None,
        'scope': 'Independent within-native transition lemmas; cross-model state alignment/composition remains open',
        'input_sha256': {str(baseline_path): sha256(baseline_path)},
        'started_utc': datetime.now(timezone.utc).isoformat()}
    automation = out / 'automation';automation.mkdir()
    for path in [Path(__file__).resolve(), *sorted((PROJECT / 'rtl_engine').glob('*.py'))]:
        copied = automation / path.name;copied.write_bytes(path.read_bytes())
        report['input_sha256'][str(copied)] = sha256(copied)
    lock_path = PROJECT / 'configs/cv32e40p_source.lock.json'
    lock = json.loads(lock_path.read_text());report['input_sha256'][str(lock_path)] = sha256(lock_path)
    save_json(out / 'results.json', report)
    try:
        report['upstream_before'] = verify_checkout(PROJECT / 'third_party/cv32e40p', lock, out / 'upstream_before')
        runner = EDARunner(SimpleNamespace(**deepcopy(prepared['config']), depth=depth, timeout_seconds=timeout_seconds), out)
        aliases = {n: 'core_i.sleep_unit_i.core_clock_gate_i.' + v for n, v in dict(
            root='clk_i', gated='clk_o', latch='enable_latched', enable='en_i', scan='scan_cg_en_i').items()}
        receipt = observe_native_history(prepared['model'], aliases, out / 'observation')
        plan = load_history_plan(receipt);report['observation_plan'] = receipt
        report['input_sha256'][receipt['path']] = receipt['sha256']
        specs = dict(gold=plan['observed'], gate=plan['observed'])
        proofs = {}
        for family in FAMILIES:
            proof = runner.verify_native_models(specs, 'prove', relative='lemmas/' + family,
                miter_builder=history_miter(plan, family=family))
            proofs[family] = proof;report['lemmas'] = proofs;save_json(out / 'results.json', report)
            print(family, proof['status'], 'base=', proof.get('basecase_passed'),
                'induction=', proof.get('induction_passed'), flush=True)
        report['cover'] = runner.verify_native_models(specs, 'cover', relative='cover',
            miter_builder=history_miter(plan), cover_names=COVERS)
        extension = bridge_strengthener(receipt, proofs)
        if report['cover']['status'] != 'PASS':
            raise ValueError('History witness goals incomplete')
        report['lemma_status'] = 'PASS'
        negatives = {}
        for family, sample, replacement in [('samples', 'root', ['0']), ('hold', 'latch', None)]:
            design = json.loads(Path(plan['observed']['path']).read_text())
            module = design['modules'][plan['observed']['top']]
            cell = plan['samples'][sample][0]['cell']
            module['cells'][cell]['connections']['D'] = (replacement if replacement is not None
                else module['ports']['rtl_history_scan_o']['bits'][:])
            path = out / (family + '_fault.json');save_json(path, design)
            model = dict(path=str(path), sha256=sha256(path), top=plan['observed']['top'])
            negative = runner.verify_native_models(dict(gold=model, gate=model), 'prove', relative='negatives/' + family,
                miter_builder=history_miter(plan, family=family))
            negatives[family] = negative
            print('negative', family, negative['status'], flush=True)
            if negative['status'] != 'FAIL' or not negative['counterexamples'] or verify_native_binding(negative)['status'] != 'PASS':
                raise ValueError('Native invariant negative lacks reachable native trace: ' + family)
        report['negative_controls'] = negatives
        report['negative_scope'] = 'Corrupted native helper transitions only; not original RTL/core functional counterexamples'
        save_json(out / 'results.json', report)
        print('All four native lemmas PASS; full-source/native assert-only bridge starting', out, flush=True)
        report['strengthened_bridge'] = _bridge_formal(runner, prepared, plan['observed'], prepared['native_model']['ports'],
            'prove', out / 'strengthened_bridge', miter_extension=extension)
        report['status'] = report['strengthened_bridge']['status']
        report['bridge_acceptance'] = 'NOT_RUN'  # No new original-source cover/replay qualification here.
        report['upstream_after'] = verify_checkout(PROJECT / 'third_party/cv32e40p', lock, out / 'upstream_after')
        if verify_preparation(prepared)['status'] != 'PASS' or any(sha256(Path(p)) != h for p, h in report['input_sha256'].items()):
            raise ValueError('History experiment first input or source origin changed')
        load_history_plan(receipt)
    except (ValueError, OSError, KeyError, TypeError) as error:
        report.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
    report['finished_utc'] = datetime.now(timezone.utc).isoformat()
    save_json(out / 'results.json', report)
    save_json(Path(output_root).resolve() / 'latest.json', {'status': report['status'], 'result_path': str(out / 'results.json')})
    print('History recorded:', report['status'], out, flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-result', required=True)
    parser.add_argument('--output-root', default='artifacts/native_history/runs')
    parser.add_argument('--timeout-seconds', type=int, default=60)
    parser.add_argument('--depth', type=int, default=24)
    args = parser.parse_args()
    report = run_history(args.baseline_result, args.output_root, timeout_seconds=args.timeout_seconds, depth=args.depth)
    return 0 if report['status'] == 'PASS' else 2 if report['status'] in {'TIMEOUT', 'UNKNOWN'} else 1


if __name__ == '__main__':
    raise SystemExit(main())

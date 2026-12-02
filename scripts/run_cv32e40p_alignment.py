"""Full-state source/native alignment trial with original-source replay controls."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.configuration import source_set
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_preparation import verify_preparation, replay_normalization
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.state_alignment import verify_state_alignment, verify_alignment_binding
from scripts.run_cv32e40p_pilot import verify_checkout


def run_alignment(baseline_result, output_root, *, timeout_seconds=120, depth=24):
    if type(timeout_seconds) is not int or timeout_seconds < 1 or type(depth) is not int or depth < 9:
        raise ValueError('Positive integer timeout and depth >=9 required')
    basepath = Path(baseline_result).resolve();baseline = json.loads(basepath.read_text());p = baseline['preparation']
    if verify_preparation(p)['status'] != 'PASS':raise ValueError('Baseline source/native origin differs')
    out = Path(output_root).resolve() / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex[:8])
    out.mkdir(parents=True)
    report = dict(schema_version=1, kind='cv32e40p_state_alignment', directory=str(out), status='RUNNING',
        baseline_result=str(basepath), preparation=p, started_utc=datetime.now(timezone.utc).isoformat(),
        source_equivalence={'status': 'NOT_RUN'}, normalization_equivalence={'status': 'NOT_RUN'},
        measurement={'status': 'NOT_RUN'}, optimization_success=False, best=None, comparison_key=None,
        gates={'CG-A': 'PASS', 'CG-B': 'PASS', 'CG-C': 'PARTIAL', 'CG-D': 'NOT_RUN', 'CG-E': 'NOT_RUN'},
        input_sha256={str(basepath): sha256(basepath)})
    automation = out / 'automation';automation.mkdir()
    for path in [Path(__file__).resolve(), *sorted((PROJECT / 'rtl_engine').glob('*.py'))]:
        copy = automation / path.name;copy.write_bytes(path.read_bytes());report['input_sha256'][str(copy)] = sha256(copy)
    save_json(out / 'results.json', report)
    try:
        config_path = PROJECT / 'configs/cv32e40p_pilot.json';config = json.loads(config_path.read_text())
        for name in ('top', 'parameters', 'frontend'):
            if config[name] != p['config'][name]:raise ValueError('Current platform differs from the first source preparation')
        lock_path = PROJECT / 'configs/cv32e40p_source.lock.json';lock = json.loads(lock_path.read_text())
        conv_path = PROJECT / 'configs/sv2v_source.lock.json';conv = json.loads(conv_path.read_text())
        converter = dict(path=str(PROJECT / conv['binary_path']), sha256=conv['binary_sha256'])
        for path in (config_path, lock_path, conv_path):report['input_sha256'][str(path)] = sha256(path)
        report['upstream_before'] = verify_checkout(PROJECT / 'third_party/cv32e40p', lock, out / 'upstream_before')
        runner = EDARunner(SimpleNamespace(**deepcopy(p['config']), timeout_seconds=timeout_seconds, depth=depth), out)
        snapshot = create_snapshot(source_set(config['source_set'], config_path.parent), out, 'reference')
        if snapshot.file_hashes != p['source_manifest']['file_sha256']:raise ValueError('Original source files differ')
        positive = verify_state_alignment(runner, p, relative='positive');report['positive'] = positive
        print('Full state:', positive['status'], positive.get('state_cells'), positive.get('state_bits'), flush=True)
        if positive['status'] == 'ERROR':raise ValueError(positive.get('reason', 'Alignment phase ERROR'))
        ports = p['native_model']['ports']
        if positive['cover']['status'] != 'PASS':raise ValueError('Original reset covers incomplete')
        report['cover_replays'] = [replay_normalization(runner, snapshot, positive['observed_model'], ports,
            trace, out / ('cover_replay_' + str(i)), converter=converter, require_mismatch=False)
            for i, trace in enumerate(positive['cover']['cover_traces'])]
        if len(report['cover_replays']) != 2 or any(r['status'] != 'PASS' for r in report['cover_replays']):
            raise ValueError('Original-source/native cover replay incomplete')
        save_json(out / 'results.json', report)
        design = json.loads(Path(p['model']['path']).read_text());m = design['modules'][p['model']['top']]
        used = [b for c in m['cells'].values() for bs in c['connections'].values() for b in bs if type(b) is int]
        bit = max(used) + 1;previous = m['ports']['core_sleep_o']['bits'][:]
        m['ports']['core_sleep_o']['bits'] = [bit];m['netnames']['core_sleep_o']['bits'] = [bit]
        m['cells']['alignment_physical_negative'] = dict(type='$not', parameters=dict(A_SIGNED='0', A_WIDTH='1', Y_WIDTH='1'),
            attributes={}, port_directions=dict(A='input', Y='output'), connections=dict(A=previous, Y=[bit]))
        path = out / 'physical_fault.json';save_json(path, design)
        model = dict(path=str(path), sha256=sha256(path), top=p['model']['top'])
        negative = verify_state_alignment(runner, p, relative='negative', target_model=model);report['negative'] = negative
        if negative['status'] != 'FAIL':raise ValueError('Physical negative did not produce native FAIL')
        report['negative_replay'] = replay_normalization(runner, snapshot, model, ports,
            negative['proof']['counterexamples'][0], out / 'negative_replay', converter=converter, require_mismatch=True)
        if report['negative_replay']['status'] != 'PASS':raise ValueError('Physical negative original-source replay incomplete')
        for phase in (positive, negative):
            if verify_alignment_binding(phase)['status'] != 'PASS':raise ValueError('Alignment first-input binding differs')
        report['upstream_after'] = verify_checkout(PROJECT / 'third_party/cv32e40p', lock, out / 'upstream_after')
        if not snapshot.unchanged(out) or verify_preparation(p)['status'] != 'PASS':raise ValueError('Original source/preparation changed')
        if any(sha256(Path(path)) != h for path, h in report['input_sha256'].items()):raise ValueError('First driver inputs changed')
        report['status'] = positive['status']
        # A Q-observation failure alone need not refute physical-output equivalence.
        report['normalization_equivalence']['status'] = ('UNKNOWN' if positive['status'] == 'FAIL' else positive['status'])
        print('Physical negative FAIL with original-source replay PASS', flush=True)
    except (ValueError, OSError, KeyError, TypeError) as error:
        report.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
    report['finished_utc'] = datetime.now(timezone.utc).isoformat();save_json(out / 'results.json', report)
    save_json(Path(output_root).resolve() / 'latest.json', {'status': report['status'], 'result_path': str(out / 'results.json')})
    print('Alignment recorded:', report['status'], out, flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-result', required=True)
    parser.add_argument('--output-root', default='artifacts/state_alignment/runs')
    parser.add_argument('--timeout-seconds', type=int, default=120)
    parser.add_argument('--depth', type=int, default=24)
    args = parser.parse_args()
    result = run_alignment(args.baseline_result, args.output_root, timeout_seconds=args.timeout_seconds, depth=args.depth)
    return 0 if result['status'] == 'PASS' else 2 if result['status'] in {'TIMEOUT', 'UNKNOWN'} else 1


if __name__ == '__main__':raise SystemExit(main())

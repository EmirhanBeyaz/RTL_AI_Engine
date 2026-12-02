"""Source-locked CG-B sleep/gate pilot; core/ICG/STA remain separate gates."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.sequential_runner import evaluate_sequential
from .cv32e40p_sleep_profile import load_profile
from .run_cv32e40p_pilot import verify_checkout
from .run_cv32e40p_clock_gate import run_pilot as run_gate_pilot


def run_pilot(output_root, database, *, config_path=None, experiment_root=None, env=None, lock_path=None):
    config_path = Path(config_path or PROJECT / 'configs/cv32e40p_sleep_pilot.json').resolve()
    directory = Path(output_root).resolve() / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex[:8])
    directory.mkdir(parents=True)
    report = {'schema_version': 1, 'kind': 'cv32e40p_sleep_event_pilot', 'status': 'RUNNING',
              'started_utc': datetime.now(timezone.utc).isoformat(), 'directory': str(directory),
              'stages': {n: {'status': 'SKIPPED'} for n in ('source_before', 'gate_dependency', 'sleep', 'source_after')},
              'gates': {n: {'status': 'NOT_RUN'} for n in ('CG-B', 'CG-C', 'CG-D', 'CG-E')},
              'core_equivalence': {'status': 'NOT_RUN'}, 'technology_ppa': {'status': 'NOT_RUN'},
              'automation_sha256': {'pilot': sha256(Path(__file__)), 'profile': sha256(PROJECT / 'scripts/cv32e40p_sleep_profile.py'),
                                    'source_verifier': sha256(PROJECT / 'scripts/run_cv32e40p_pilot.py')}}
    save_json(directory / 'results.json', report)
    lock = repository = None
    try:
        config, adapter, data = load_profile(config_path)
        source_lock = Path(lock_path).resolve() if lock_path else config_path.parent / data['source_lock']
        lock = json.loads(source_lock.read_text())
        repository = (PROJECT / lock['directory']).resolve()
        report['stages']['source_before'] = verify_checkout(repository, lock, directory / 'provenance/before')
        if config.reference.revision != lock['commit']:
            raise ValueError('Reference revision differs from source lock')
        for member in config.reference.members:
            if not member.path.is_relative_to(repository) or lock['file_sha256'].get(member.path.relative_to(repository).as_posix()) != sha256(member.path):
                raise ValueError('Reference source is outside pinned upstream content')
        positive = next((c for c in config.candidates if c.name == 'generic_gate'), None)
        generic = PROJECT / 'platforms/cv32e40p/cv32e40p_clock_gate.sv'
        expected_paths = {(repository / 'rtl/include/cv32e40p_pkg.sv').resolve(),
                          (repository / 'rtl/cv32e40p_sleep_unit.sv').resolve(), generic}
        if positive is None or {m.path for m in positive.source_set.members} != expected_paths:
            raise ValueError('Positive composition must use pinned original sleep/package and actual generic gate')
        report.update(pilot_manifest_sha256=sha256(config_path), model_manifest_sha256=sha256(config.path), source_lock_sha256=sha256(source_lock))
        (directory / 'pilot_manifest.json').write_bytes(config_path.read_bytes())
        (directory / 'model_manifest.json').write_bytes(config.path.read_bytes())
        (directory / 'source.lock.json').write_bytes(source_lock.read_bytes())
        dependency = run_gate_pilot(directory / 'gate_dependency', database,
                                    config_path=config_path.parent / data['clock_gate_manifest'], lock_path=source_lock,
                                    experiment_root=experiment_root, env=env)
        report['stages']['gate_dependency'] = {'status': dependency['status'], 'result_path': str(Path(dependency['directory']) / 'results.json')}
        if dependency['status'] not in {'PASS', 'PASS_WITH_WARNINGS'} or dependency['generic_model_sha256'] != sha256(generic):
            raise ValueError('CG-A gate model dependency did not pass/bind')
        result = evaluate_sequential(config, ExperimentStore(database), experiment_root or PROJECT / 'artifacts/experiments/runs', env=env, adapter=adapter)
        report['stages']['sleep'] = {'status': result['status'], 'run_id': result['run_id'], 'result_path': result['result_path'],
                                     'proof_context_sha256': result['proof_context_sha256']}
        pos = next(t for t in result['trials'] if t['name'] == 'generic_gate')
        binding = pos['source_manifest']['file_sha256'].get('platforms/cv32e40p/cv32e40p_clock_gate.sv') == dependency['generic_model_sha256'] == sha256(generic)
        report['generic_model_binding'] = {'status': 'PASS' if binding else 'ERROR', 'sha256': sha256(generic)}
        report['gates']['CG-B'] = {'status': 'PASS' if result['status'] == 'PASS' and binding else 'ERROR'}
        report['lint_clean'] = result.get('lint_clean', False)
    except Exception as error:
        report['reason'] = f'{type(error).__name__}: {error}'
    finally:
        if repository is not None and report['stages']['source_before']['status'] == 'PASS':
            try:
                report['stages']['source_after'] = verify_checkout(repository, lock, directory / 'provenance/after')
            except Exception as error:
                report['stages']['source_after'] = {'status': 'ERROR', 'reason': str(error)}
    accepted = (not report.get('reason') and report['gates']['CG-B']['status'] == 'PASS'
                and report['stages']['source_after']['status'] == 'PASS')
    report['status'] = ('PASS' if report.get('lint_clean') else 'PASS_WITH_WARNINGS') if accepted else 'ERROR'
    if not accepted and report['gates']['CG-B']['status'] == 'PASS':
        report['gates']['CG-B'] = {'status': 'ERROR', 'reason': 'Provenance/binding acceptance failed'}
    report['finished_utc'] = datetime.now(timezone.utc).isoformat()
    save_json(directory / 'results.json', report)
    save_json(Path(output_root) / 'latest.json', {'status': report['status'], 'result_path': str(directory / 'results.json')})
    print(f"CV32E40P CG-B pilot: {report['status']}; sonuç: {directory / 'results.json'}", flush=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-root', type=Path, default=PROJECT / 'artifacts/platforms/cv32e40p_sleep')
    parser.add_argument('--db', type=Path, default=PROJECT / 'artifacts/experiments/index.sqlite3')
    args = parser.parse_args(argv)
    return 0 if run_pilot(args.output_root, args.db)['status'] in {'PASS', 'PASS_WITH_WARNINGS'} else 1


if __name__ == '__main__':
    raise SystemExit(main())

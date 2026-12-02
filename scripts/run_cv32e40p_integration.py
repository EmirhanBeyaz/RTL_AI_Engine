"""CG-C inventory and actual core-elaborated decoder feasibility, not core proof."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from types import SimpleNamespace
from uuid import uuid4

from rtl_engine.clock_inventory import build_clock_inventory
from rtl_engine.configuration import load_config, source_set, overridden_sources
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.source_snapshot import create_snapshot
from .cv32e40p_integration_profile import accept_inventory, extract_decoder, prove_leaf, replay_negative
from .run_cv32e40p_decoder import run_decoder_pilot, connection_signature, verify_proof_binding
from .run_cv32e40p_pilot import verify_checkout
from .run_cv32e40p_sleep import run_pilot as run_sleep_pilot


def run_integration(output_root, database, *, config_path=None, decoder_result=None, sleep_result=None, env=None):
    started = time.monotonic()
    config_path = Path(config_path or PROJECT/'configs/cv32e40p_core_integration.json').resolve()
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex[:8]
    directory = Path(output_root).resolve()/run_id
    directory.mkdir(parents=True)
    report = {'schema_version': 1, 'kind': 'cv32e40p_core_integration_feasibility', 'run_id': run_id,
              'name': 'cv32e40p_core_integration_feasibility', 'top': 'cv32e40p_top',
              'started_utc': datetime.now(timezone.utc).isoformat(), 'status': 'RUNNING',
              'directory': str(directory), 'result_path': str(directory/'results.json'),
              'gates': {'CG-C': {'status': 'PARTIAL'}, 'CG-D': {'status': 'NOT_RUN'}, 'CG-E': {'status': 'NOT_RUN'}},
              'core_equivalence': {'status': 'NOT_RUN'}, 'core_technology_ppa': {'status': 'NOT_RUN'},
              'isa_verification': {'status': 'NOT_RUN'}, 'best': None, 'comparison_key': None,
              'optimization_success': False, 'trials': [], 'input_sha256': {},
              'automation_sha256': {str(p.relative_to(PROJECT)): sha256(p) for p in
                  [Path(__file__), Path(__file__).with_name('cv32e40p_integration_profile.py'), *sorted((PROJECT/'rtl_engine').glob('*.py'))]}}
    store = ExperimentStore(database)
    store.begin(report)
    save_json(directory/'results.json', report)
    snapshots, lock = [], None

    def remember(paths):
        for item in paths:
            path = Path(item).resolve()
            digest = sha256(path)
            previous = report['input_sha256'].setdefault(str(path), digest)
            if previous != digest:
                raise ValueError('Previously bound CG-C input changed')

    def require(process, stage):
        if process['status'] != 'PASS':
            report['failed_stage'] = stage
            report['native_failure_status'] = process['status']
            raise ValueError(f'{stage}: {process["status"]}; see native log')

    try:
        spec = json.loads(config_path.read_text())
        expected = {'schema_version', 'kind', 'source_lock', 'decoder_pilot', 'sleep_pilot', 'timeout_seconds',
                    'top', 'root_clock', 'reset', 'sleep_instance', 'decoder_instance', 'parameters'}
        if (set(spec) != expected or type(spec['schema_version']) is not int or spec['schema_version'] != 1
                or spec['kind'] != report['kind'] or type(spec['timeout_seconds']) is not int
                or not 1 <= spec['timeout_seconds'] <= 180):
            raise ValueError('Unsupported CG-C feasibility manifest')
        canonical = json.loads((PROJECT/'configs/cv32e40p_core_integration.json').read_text())
        for name in ('top', 'root_clock', 'reset', 'sleep_instance', 'decoder_instance', 'parameters'):
            if spec[name] != canonical[name]:
                raise ValueError('CG-C pilot scope differs from supported pinned profile')
        remember([config_path])
        save_json(directory/'pilot_manifest.json', spec)
        lock_path = (config_path.parent/spec['source_lock']).resolve()
        lock = json.loads(lock_path.read_text())
        remember([lock_path])
        repository = PROJECT/lock['directory']
        report['source_before'] = verify_checkout(repository, lock, directory/'provenance/before')
        if decoder_result is None:
            dependency = run_decoder_pilot(config_path.parent/spec['decoder_pilot'], directory/'decoder_dependency', database, env=env)
            decoder_result = Path(dependency['directory'])/'results.json'
        if sleep_result is None:
            dependency = run_sleep_pilot(directory/'sleep_dependency', database, config_path=config_path.parent/spec['sleep_pilot'], env=env)
            sleep_result = Path(dependency['directory'])/'results.json'
        decoder_result, sleep_result = Path(decoder_result).resolve(), Path(sleep_result).resolve()
        remember([decoder_result, sleep_result])
        decoder, sleep = (json.loads(p.read_text()) for p in (decoder_result, sleep_result))
        if (decoder['kind'] != 'cv32e40p_decoder_integration_pilot' or decoder['status'] not in {'PASS', 'PASS_WITH_WARNINGS'}
                or decoder['integration']['status'] != 'PASS'
                or sleep['kind'] != 'cv32e40p_sleep_event_pilot' or sleep['status'] not in {'PASS', 'PASS_WITH_WARNINGS'}
                or sleep['gates']['CG-B']['status'] != 'PASS'):
            raise ValueError('Decoder or sleep prerequisite lacks accepted native evidence')
        report['dependencies'] = {'decoder': str(decoder_result), 'sleep': str(sleep_result)}
        block_path = Path(decoder['config']['integration_block'])
        if not block_path.is_absolute():
            block_path = config_path.parent/block_path
        block = load_config(block_path)
        core_manifest = Path(decoder['config']['core_manifest'])
        if not core_manifest.is_absolute():
            core_manifest = config_path.parent/core_manifest
        core = json.loads(core_manifest.read_text())
        if core.get('source_overrides') or core['parameters'] != spec['parameters'] or core['top'] != spec['top']:
            raise ValueError('Baseline core scope or overrides differ')
        remember([block_path, core_manifest])
        base = source_set(core['source_set'], core_manifest.parent)
        target = decoder['config']['target_file']
        logical = next(m.relative_path for m in block.reference.members if m.path == next(m.path for m in base.members if m.relative_path == target))
        positive = next(c for c in block.candidates if c.name == decoder['config']['candidate'])
        negative = next(c for c in block.candidates if c.expected_equivalence == 'FAIL')
        alternate = next(m.path for m in positive.source_set.members if m.relative_path == logical)
        bad = next(m.path for m in negative.source_set.members if m.relative_path == logical)
        sources = {'reference': base, 'candidate': overridden_sources(base, {target: str(alternate)}, core_manifest.parent),
                   'negative': overridden_sources(base, {target: str(bad)}, core_manifest.parent)}
        config = SimpleNamespace(top=spec['top'], frontend='slang', parameters=spec['parameters'], timeout_seconds=spec['timeout_seconds'])
        runner = EDARunner(config, directory, env=env)
        report['tools'] = runner.inspect_tools()
        require(report['tools'], 'tools')
        for tool in ('sby', 'bitwuzla'):
            report['tools'][tool] = runner.command([tool, '--version'], 'tools/'+tool+'.log', 15)
            require(report['tools'][tool], tool)
        contexts, leaves = {}, {}
        for role, src in sources.items():
            snapshot = create_snapshot(src, directory, role)
            snapshots.append(snapshot)
            remember([directory/snapshot.prefix/m.relative_path for m in src.members])
            if role != 'negative':
                dependency = decoder['core_runs'][role]
                if dependency['config']['parameters'] != spec['parameters'] or snapshot.file_hashes != dependency['source_manifest']['file_sha256']:
                    raise ValueError('Actual core snapshot differs from the proven decoder integration dependency')
            relative = 'contexts/'+role
            folder = directory/relative
            folder.mkdir(parents=True)
            script = folder/'elaboration.ys'
            script.write_text(runner.read_source(snapshot)+f'hierarchy -check -top {spec["top"]}\nproc\ncheck -assert\n'
                              f'write_json {relative}/hierarchy.raw.json\nopt_dff\nopt_clean\n'
                              f'write_json {relative}/normalized.json\n')
            remember([script])
            process = runner.command(['yosys', '-Q', '-T', '-s', str(script.relative_to(directory))], relative+'/elaboration.log', measure_resources=True)
            report.setdefault('elaborations', {})[role] = process
            require(process, role+' core elaboration')
            raw = folder/'hierarchy.raw.json'
            remember([raw, folder/'normalized.json'])
            # connection_signature uses the same native hierarchy filenames as F3.
            (folder/'core').mkdir()
            (folder/'core/hierarchy.raw.json').write_bytes(raw.read_bytes())
            from rtl_engine.hierarchy import build_hierarchy
            save_json(folder/'core/hierarchy.json', build_hierarchy(json.loads(raw.read_text()), spec['top']))
            remember([folder/'core/hierarchy.raw.json', folder/'core/hierarchy.json'])
            for phase, filename in [('processed', 'hierarchy.raw.json'), ('normalized', 'normalized.json')]:
                inventory = build_clock_inventory(json.loads((folder/filename).read_text()), spec['top'])
                accepted = accept_inventory(inventory, spec)
                save_json(folder/(phase+'_inventory.json'), inventory)
                report.setdefault('inventories', {}).setdefault(role, {})[phase] = {
                    **accepted, 'path': str(folder/(phase+'_inventory.json')),
                    'state_cell_count': inventory['state_cell_count'], 'state_bit_count': inventory['state_bit_count']}
                remember([folder/(phase+'_inventory.json')])
            contexts[role] = {'source_manifest': snapshot.as_dict(), 'decoder_connection': connection_signature(folder, spec['decoder_instance']),
                              'sleep_connection': connection_signature(folder, spec['sleep_instance'])}
            leaf_role = 'gold' if role == 'reference' else 'gate'
            leaves[role] = extract_decoder(runner, raw, spec['top'], spec['decoder_instance'], relative+'/leaf', leaf_role)
            require(leaves[role], role+' leaf extraction')
            remember(leaves[role]['input_sha256'])
        reference_hashes = contexts['reference']['source_manifest']['file_sha256']
        verify_proof_binding(reference_hashes, contexts['candidate']['source_manifest']['file_sha256'], target,
                             decoder['integration']['proven_block_target_sha256'])
        for role in ('candidate', 'negative'):
            if (contexts[role]['decoder_connection'] != contexts['reference']['decoder_connection']
                    or contexts[role]['sleep_connection'] != contexts['reference']['sleep_connection']):
                raise ValueError('Actual parent decoder/sleep wiring changed')
            if [f for f in reference_hashes if reference_hashes[f] != contexts[role]['source_manifest']['file_sha256'][f]] != [target]:
                raise ValueError('Context changed outside target file')
        report['contexts'] = contexts
        sleep_model_path = Path(sleep['stages']['sleep']['result_path'])
        remember([sleep_model_path])
        sleep_model = json.loads(sleep_model_path.read_text())
        if sleep_model['status'] != 'PASS' or not sleep_model['proof_inputs_unchanged']:
            raise ValueError('CG-B native model not accepted')
        remember(sleep_model['proof_input_sha256'])
        if any(sha256(Path(p)) != h for p, h in sleep_model['proof_input_sha256'].items()):
            raise ValueError('CG-B native input no longer matches original proof')
        sleep_positive = next(t for t in sleep_model['trials'] if t['name'] == 'generic_gate')
        bound_files = ['third_party/cv32e40p/rtl/include/cv32e40p_pkg.sv', 'third_party/cv32e40p/rtl/cv32e40p_sleep_unit.sv', 'platforms/cv32e40p/cv32e40p_clock_gate.sv']
        if any(reference_hashes[f] != sleep_positive['source_manifest']['file_sha256'][f] for f in bound_files):
            raise ValueError('Core sleep/gate files differ from CG-B proof')
        report['sleep_source_binding'] = {'status': 'PASS', 'files': {f: reference_hashes[f] for f in bound_files},
                'proof_run_id': sleep_model['run_id'], 'assumption_closure': 'NOT_PROVEN',
                'reason': 'Core wake/busy depend on gated/ungated state and may change at edges; CG-B external phase constraints are not inherited as a core theorem'}
        replay_snapshots = {'reference': create_snapshot(block.reference, directory, 'replay_reference'),
                            'candidate': create_snapshot(negative.source_set, directory, 'replay_negative')}
        snapshots.extend(replay_snapshots.values())
        for snapshot in replay_snapshots.values():
            remember([directory/snapshot.prefix/m.relative_path for m in snapshot.sources.members])
        if replay_snapshots['candidate'].file_hashes[logical] != contexts['negative']['source_manifest']['file_sha256'][target]:
            raise ValueError('Negative original replay is not the actual context RTL')
        for role, expected_status in [('candidate', 'PASS'), ('negative', 'FAIL')]:
            proof = prove_leaf(runner, leaves['reference'], leaves[role], 'proofs/'+role)
            remember(proof['input_sha256'])
            trial = {'name': role, 'source_sha256': next(s.digest for s in snapshots if s.prefix == 'inputs/'+role),
                     'equivalence': proof, 'eligible': False, 'synthesis': {'status': 'NOT_RUN'}}
            report['trials'].append(trial)
            if role == 'negative':
                trial['counterexample_replay'] = replay_negative(runner, proof, leaves['reference']['ports'], replay_snapshots, block, 'proofs/negative/replay')
                remember(trial['counterexample_replay'].get('input_sha256', {}))
                if trial['counterexample_replay']['status'] != 'PASS':
                    raise ValueError('Context-negative original RTL replay not established')
            if proof['status'] != expected_status:
                report['native_failure_status'] = proof['status']
                raise ValueError(f'Context {role} expected {expected_status}, observed {proof["status"]}')
        report['gates']['CG-C'] = {'status': 'PARTIAL', 'inventory': 'PASS', 'context_leaf_equivalence': 'PASS',
                'source_instance_binding': 'PASS', 'whole_core_event_equivalence': 'NOT_RUN',
                'reason': 'No whole-core all-output proof or closed compositional assumptions; local leaf proof does not close the gated state/feedback contract'}
        report['status'] = 'PASS_WITH_WARNINGS'
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
        report.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
    finally:
        if lock is not None and report.get('source_before', {}).get('status') == 'PASS':
            try:
                report['source_after'] = verify_checkout(PROJECT/lock['directory'], lock, directory/'provenance/after')
            except (OSError, ValueError) as error:
                report.update(status='ERROR', finalization_error=str(error))
        report['sources_unchanged'] = all(s.unchanged(directory) for s in snapshots)
        report['inputs_unchanged'] = all(Path(p).is_file() and sha256(Path(p)) == h for p, h in report['input_sha256'].items())
        if not report['sources_unchanged'] or not report['inputs_unchanged']:
            report.update(status='ERROR', integrity_error='CG-C first source/proof inputs changed')
        commands = [json.loads(p.read_text()) for name in ('tools', 'contexts', 'proofs')
                    for p in (directory/name).rglob('*.command.json')]
        resources = [c['resources'] for c in commands if all(k in c.get('resources', {})
                     for k in ('user_seconds', 'system_seconds', 'max_rss_kib'))]
        report['resource_summary'] = {'observed_wall_seconds': round(time.monotonic()-started, 6),
                    'command_count': len(commands), 'monitored_commands': len(resources),
                    'user_seconds': sum(r['user_seconds'] for r in resources),
                    'system_seconds': sum(r['system_seconds'] for r in resources),
                    'max_command_rss_kib': max((r['max_rss_kib'] for r in resources), default=None),
                    'scope': 'Only native CG-C tools/contexts/proofs commands; dependency runs, Git, Python and unmonitored CPU/RAM excluded; RSS max, not sum'}
        report['finished_utc'] = datetime.now(timezone.utc).isoformat()
        save_json(directory/'results.json', report)
        store.finish(report)
        save_json(Path(output_root)/'latest.json', {'status': report['status'], 'result_path': report['result_path']})
    print(f"CV32E40P CG-C feasibility: {report['status']}; CG-C {report['gates']['CG-C']['status']}; {report['result_path']}", flush=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-root', type=Path, default=PROJECT/'artifacts/platforms/cv32e40p_integration')
    parser.add_argument('--db', type=Path, default=PROJECT/'artifacts/experiments/index.sqlite3')
    parser.add_argument('--config', type=Path, default=PROJECT/'configs/cv32e40p_core_integration.json')
    parser.add_argument('--decoder-result', type=Path, help='Explicit immutable prerequisite result; omitted means a fresh decoder pilot')
    parser.add_argument('--sleep-result', type=Path, help='Explicit immutable prerequisite result; omitted means a fresh sleep pilot')
    args = parser.parse_args(argv)
    report = run_integration(args.output_root, args.db, config_path=args.config, decoder_result=args.decoder_result, sleep_result=args.sleep_result)
    return 0 if report['status'] == 'PASS_WITH_WARNINGS' else 1


if __name__ == '__main__':
    raise SystemExit(main())

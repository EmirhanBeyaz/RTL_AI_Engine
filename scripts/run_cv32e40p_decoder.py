"""Real decoder block proof/STA and controlled core source-substitution feasibility."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from rtl_engine.configuration import load_config, keys, relative_path, identifier, source_set
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_manager import evaluate
from rtl_engine.experiment_store import ExperimentStore
from .run_cv32e40p_pilot import run_pilot, verify_checkout


def connection_signature(directory, instance_path):
    """Resolve parent wires to names, without assuming Yosys numeric net IDs match."""
    graph = json.loads((directory / 'core/hierarchy.json').read_text())
    nodes = {n['instance_path']: n for n in graph['instances']}
    child = nodes[instance_path]
    parent_path, cell_name = instance_path.rsplit('/', 1)
    design = json.loads((directory / 'core/hierarchy.raw.json').read_text())
    parent = design['modules'][nodes[parent_path]['elaborated_module']]
    cell = parent['cells'][cell_name]
    aliases = {}
    for name, net in parent['netnames'].items():
        if net.get('hide_name', 0):
            continue
        for bit_index, bit in enumerate(net['bits']):
            if isinstance(bit, int):
                aliases.setdefault(bit, []).append(f'{name}[{bit_index}]')
    connections = {}
    for port, bits in cell['connections'].items():
        connections[port] = []
        for bit in bits:
            if isinstance(bit, str):
                connections[port].append({'constant': bit})
            elif bit in aliases:
                connections[port].append({'parent_signals': sorted(aliases[bit])})
            else:
                raise ValueError('Unresolved named connection in integration target')
    return {'instance_path': instance_path, 'ports': child['ports'], 'connections': connections}


def verify_proof_binding(reference_hashes, candidate_hashes, target, proven_hashes):
    if (set(reference_hashes) != set(candidate_hashes)
            or [f for f in reference_hashes if reference_hashes[f] != candidate_hashes[f]] != [target]):
        raise ValueError('Core snapshot changed outside the proven target file')
    if (reference_hashes[target] != proven_hashes['reference']
            or candidate_hashes[target] != proven_hashes['candidate']):
        raise ValueError('Core target SHA-256 differs from the formally proven block snapshot')


def run_decoder_pilot(config_path, output_root, database, *, env=None):
    path = Path(config_path).resolve()
    directory = Path(output_root).resolve() / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid4().hex[:8])
    directory.mkdir(parents=True)
    report = {'schema_version': 1, 'kind': 'cv32e40p_decoder_integration_pilot', 'status': 'RUNNING',
              'directory': str(directory), 'started_utc': datetime.now(timezone.utc).isoformat(),
              'block_runs': [], 'core_runs': {}, 'core_equivalence': {'status': 'NOT_RUN'},
              'core_technology_ppa': {'status': 'NOT_RUN'}, 'isa_verification': {'status': 'NOT_RUN'},
              'optimization_claim': False, 'automation_sha256': {'workflow': sha256(Path(__file__)),
                  'core_adapter': sha256(Path(__file__).with_name('run_cv32e40p_pilot.py')),
                  **{p.name: sha256(p) for p in sorted((PROJECT/'rtl_engine').glob('*.py'))}}}
    lines = ['# CV32E40P compressed decoder and integration feasibility', '',
             'Core equivalence, ISA verification and core technology PPA are NOT_RUN. No optimization claim.', '',
             '| Parameters | Formal positive / negative | Ref / candidate area um2 | Ref / candidate arrival ns |',
             '|---|---|---:|---:|']
    save_json(directory/'results.json', report)
    lock = None
    try:
        data = json.loads(path.read_text())
        fields = {'schema_version', 'kind', 'source_lock', 'block_manifests', 'integration_block',
                  'core_manifest', 'candidate', 'target_file', 'instance_path'}
        keys(data, fields, 'decoder pilot')
        if set(data) != fields or type(data['schema_version']) is not int or data['schema_version'] != 1 or data['kind'] != report['kind']:
            raise ValueError('Unsupported decoder pilot manifest')
        if not isinstance(data['block_manifests'], list) or not 1 <= len(data['block_manifests']) <= 16:
            raise ValueError('Decoder pilot requires 1..16 block manifests')
        lock_path = path.parent/data['source_lock']
        lock = json.loads(lock_path.read_text())
        report.update(config=data, config_sha256=sha256(path), source_lock_sha256=sha256(lock_path))
        save_json(directory/'source.lock.json', lock)
        save_json(directory/'pilot_manifest.json', data)
        report['source_before'] = verify_checkout(PROJECT/lock['directory'], lock, directory/'provenance/before')
        store = ExperimentStore(database)
        blocks = {}
        for manifest in data['block_manifests']:
            block_path = (path.parent/manifest).resolve()
            if block_path in blocks:
                raise ValueError('Duplicate decoder block manifest')
            config = load_config(block_path)
            result = evaluate(config, store, PROJECT/'artifacts/experiments/runs', env=env)
            blocks[block_path] = config, result
            report['block_runs'].append({'name':result['name'], 'parameters':config.parameters,
                                        'run_id':result['run_id'], 'status':result['status'], 'result_path':result['result_path']})
            positive = next(t for t in result['trials'] if t['name'] == data['candidate'])
            negative = [t for t in result['trials'][1:] if t.get('expected_equivalence') == 'FAIL']
            if (result['status'] != 'PASS' or positive.get('equivalence',{}).get('status') != 'PASS'
                    or positive.get('technology_measurement',{}).get('status') != 'PASS'
                    or not negative or any(t.get('equivalence',{}).get('status') != 'FAIL' for t in negative)):
                raise ValueError('Block formal/measurement controls failed; core integration not authorized by evidence')
            a,b = (t['technology_measurement']['metrics'] for t in (result['trials'][0],positive))
            lines.append(f"| {config.parameters} | PASS / FAIL | {a['standard_cell_area_um2']:.3f} / {b['standard_cell_area_um2']:.3f} | {a['delay_ns']:.6f} / {b['delay_ns']:.6f} |")
        config, block = blocks[(path.parent/data['integration_block']).resolve()]
        candidate = next(c for c in config.candidates if c.name == identifier(data['candidate'], 'candidate'))
        core_manifest = (path.parent/data['core_manifest']).resolve()
        core_data = json.loads(core_manifest.read_text())
        if core_data.get('source_overrides'):
            raise ValueError('Core baseline must not contain source overrides')
        sources = source_set(core_data['source_set'], core_manifest.parent)
        core_paths = {m.path for m in sources.members}
        if any(m.path not in core_paths for m in config.reference.members):
            raise ValueError('Block proof dependencies do not match the core source context')
        target = relative_path(data['target_file'], 'target_file')
        original = next(m for m in sources.members if m.relative_path == target)
        logical = next(m.relative_path for m in config.reference.members if m.path == original.path)
        replacements = {m.relative_path:m.path for m in candidate.source_set.members}
        differences = [m.relative_path for m in config.reference.members if sha256(m.path) != sha256(replacements[m.relative_path])]
        if differences != [logical] or any(core_data['parameters'].get(k) != v for k,v in config.parameters.items()):
            raise ValueError('Integration requires one proven file change and matching core parameters')
        positive = next(t for t in block['trials'] if t['name'] == candidate.name)
        proven_hashes = {'reference':block['trials'][0]['source_manifest']['file_sha256'][logical],
                         'candidate':positive['source_manifest']['file_sha256'][logical]}
        for member in config.reference.members:
            if sha256(member.path) != block['trials'][0]['source_manifest']['file_sha256'][member.relative_path]:
                raise ValueError('Block proof source context changed before core integration')
        current_hashes = {m.relative_path:sha256(m.path) for m in sources.members}
        proposed_hashes = {**current_hashes,target:sha256(replacements[logical])}
        verify_proof_binding(current_hashes,proposed_hashes,target,proven_hashes)
        core_data['source_lock'] = str(lock_path.resolve())
        core_data['block_manifest'] = str(config.path)
        core_data['source_set']['root'] = str(sources.root)
        for role in ('reference', 'candidate'):
            current = json.loads(json.dumps(core_data))
            if role == 'candidate':
                current['source_overrides'] = {target:str(replacements[logical])}
            manifest = directory/f'core_{role}.json'
            save_json(manifest, current)
            result = run_pilot(manifest, directory/f'core_{role}', database, env=env)
            report['core_runs'][role] = result
            if result['status'] not in {'PASS', 'PASS_WITH_WARNINGS'}:
                raise ValueError(f'{role} core lint/elaboration/synthesis feasibility failed')
            if data['instance_path'] not in result['block_instance_paths'] or len(result['block_instance_paths']) != 1:
                raise ValueError('Unexpected number/location of target core instances')
        ref,alt = (report['core_runs'][k] for k in ('reference','candidate'))
        rh,ah = (r['source_manifest']['file_sha256'] for r in (ref,alt))
        verify_proof_binding(rh,ah,target,proven_hashes)
        signatures = {k:connection_signature(Path(r['directory']),data['instance_path']) for k,r in report['core_runs'].items()}
        if signatures['reference'] != signatures['candidate']:
            raise ValueError('Target instance ports or named parent wiring changed')
        if ref['stages']['lint']['warnings_by_type'] != alt['stages']['lint']['warnings_by_type']:
            raise ValueError('Core candidate changed baseline lint diagnostic counts')
        report['integration'] = {'status':'PASS', 'scope':'source substitution, instance binding, named wiring, lint/elaboration/generic synthesis; not core equivalence',
                                 'changed_files':[target], 'unchanged_file_count':len(rh)-1,
                                 'reference_target_sha256':rh[target], 'candidate_target_sha256':ah[target],
                                 'proven_block_target_sha256':proven_hashes,
                                 'block_proof_run_id':block['run_id'], 'instance_signatures':signatures,
                                 'parameters':config.parameters, 'child_parameter_metadata':'not exported by frontend; locked parent RTL forwards top parameters'}
        report['status'] = 'PASS_WITH_WARNINGS'
        lines.extend(['', f"Integration PASS: one proven file replaced; {len(rh)-1} other files unchanged. Instance `{data['instance_path']}` and named parent wiring match.",
                      '', 'Both core lint warning inventories are retained; clean lint and full-core proof are not claimed.'])
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
        report.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
        lines.extend(['', f"ERROR: {report['reason']}"])
    finally:
        if lock is not None:
            try:
                report['source_after'] = verify_checkout(PROJECT/lock['directory'],lock,directory/'provenance/after')
            except (OSError,ValueError,KeyError) as error:
                report.update(status='ERROR', reason=f'Final source verification: {error}')
    report['finished_utc'] = datetime.now(timezone.utc).isoformat()
    save_json(directory/'results.json', report)
    (directory/'REPORT.md').write_text('\n'.join(lines)+'\n')
    save_json(Path(output_root)/'latest.json',{'status':report['status'],'result_path':str(directory/'results.json')})
    print(f"Decoder pilot: {report['status']}; {directory/'REPORT.md'}",flush=True)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=PROJECT/'configs/cv32e40p_decoder_pilot.json')
    parser.add_argument('--output-root',type=Path,default=PROJECT/'artifacts/platforms/cv32e40p_decoder')
    parser.add_argument('--db',type=Path,default=PROJECT/'artifacts/experiments/index.sqlite3')
    args=parser.parse_args(argv)
    result=run_decoder_pilot(args.config,args.output_root,args.db)
    return 0 if result['status'] in {'PASS','PASS_WITH_WARNINGS'} else 1


if __name__=='__main__':
    raise SystemExit(main())

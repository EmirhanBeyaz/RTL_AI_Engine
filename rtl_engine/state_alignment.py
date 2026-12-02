"""Observe and assert the complete processed-source/native Q relation.

No cutpoints, shared state inputs, assumed Q equality or DUT initialization are
introduced. A native alignment result alone is not source qualification or ISA
acceptance. The original preparation recipe and all historical models stay fixed.
"""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

from .asynchronous_timing import initial_steps
from .eda_runner import EDARunner
from .execution import save_json, sha256
from .native_formal import inspect_native_model, verify_native_binding
from .native_preparation import (_folder, _context, _miter, _bridge_formal,
                                 verify_preparation)
from .postmap_verification import port_signature
from .proof_diagnostics import assumption_record
from .state_boundary import _inspect


STATE_PORT = 'rtl_alignment_state_o'


def verify_alignment_binding(result):
    """Recheck the sealed first derivation, not a mutable returned hash list."""
    try:
        binding = result['derivation_binding'];path = Path(binding['path'])
        if sha256(path) != binding['sha256']:
            raise ValueError('First alignment derivation ledger changed')
        first = json.loads(path.read_text())
        if not first or first != result['input_sha256']:
            raise ValueError('Returned alignment ledger differs from the first seal')
        if any(not Path(p).is_file() or sha256(Path(p)) != h for p, h in first.items()):
            raise ValueError('First alignment derivation input changed')
        evidence = result['evidence_binding'];path = Path(evidence['path'])
        if sha256(path) != evidence['sha256'] or json.loads(path.read_text()) != result['evidence_sha256']:
            raise ValueError('First alignment evidence ledger changed')
        if not result['evidence_sha256'] or any(not Path(p).is_file() or sha256(Path(p)) != h
                for p, h in result['evidence_sha256'].items()):
            raise ValueError('First alignment evidence or witness changed')
        for name in ('proof', 'cover'):
            phase = result[name]
            if verify_native_binding(phase)['status'] != 'PASS' or not phase.get('evidence_sha256'):
                raise ValueError('Native alignment phase binding missing or changed')
            if any(not Path(p).is_file() or sha256(Path(p)) != h for p, h in phase['evidence_sha256'].items()):
                raise ValueError('Native alignment phase evidence changed')
        return {'status': 'PASS', 'checked_derivation_files': len(first)}
    except (ValueError, KeyError, OSError, TypeError) as error:
        return {'status': 'ERROR', 'reason': str(error)}


def build_alignment(raw, native, top):
    """Exhaustive per-bit alias relation; bit IDs are local to each JSON.

    Every visible alias available on both sides must resolve to the same native
    target. A missing/ambiguous/unknown target is rejected, never guessed.
    """
    source, states, aliases = _inspect(raw, top)
    if set(native['modules']) != {top}:
        raise ValueError('Alignment needs one flat native module')
    target = native['modules'][top]
    if port_signature(source) != port_signature(target):
        raise ValueError('Alignment physical interfaces differ')
    for module in (source, target):
        if STATE_PORT in module['ports'] or STATE_PORT in module['netnames']:
            raise ValueError('Reserved alignment observation already exists')
    vectors = [[], []];rows = [];cells = []
    for name, cell in sorted(states.items()):
        cells.append({'cell': name, 'type': cell['type'], 'offset': len(rows),
                      'width': len(cell['connections']['Q']), 'parameters': deepcopy(cell['parameters'])})
        for bit in cell['connections']['Q']:
            common = [(n, i) for n, i in sorted(aliases.get(bit, set())) if n in target['netnames']
                      and len(source['netnames'][n]['bits']) == len(target['netnames'][n]['bits'])]
            resolved = {target['netnames'][n]['bits'][i] for n, i in common}
            if len(resolved) != 1:
                raise ValueError('Missing or ambiguous native Q observation: ' + name)
            other = next(iter(resolved))
            if type(other) is not int and other not in ('0', '1'):
                raise ValueError('Unknown native Q observation: ' + name)
            rows.append({'cell': name, 'source_bit': bit, 'native_bit': other,
                         'aliases': [list(x) for x in common]})
            vectors[0].append(bit);vectors[1].append(other)
    observed = []
    for design, vector in zip((raw, native), vectors):
        copy = deepcopy(design);module = copy['modules'][top]
        module['ports'][STATE_PORT] = {'direction': 'output', 'bits': vector}
        module['netnames'][STATE_PORT] = {'hide_name': 0, 'bits': vector[:], 'attributes': {}}
        observed.append(copy)
    return {'schema_version': 1, 'kind': 'source_native_state_alignment', 'top': top,
            'state_bits': len(rows), 'state_cells': len(cells), 'cells': cells, 'mapping': rows,
            'source': observed[0], 'native': observed[1]}


def alignment_miter(text, ports, context):
    """Canonical full-output miter plus independently checkable harness ASSERTS.

    Counter bounds are obligations in this proof, not assumed induction facts.
    They prevent arbitrary induction states from hiding outside the reset prefix.
    """
    bound = initial_steps(context) - 1
    if STATE_PORT not in ports or not text.endswith('endmodule\n'):
        raise ValueError('Alignment miter requires the complete state observation')
    return text[:-len('endmodule\n')] + ('always @* begin\n'
        f'  assert(__seq_initial_ticks <= 6\'d{bound});\n'
        f'  if (__seq_ready) assert(__seq_initial_ticks == 6\'d{bound});\n'
        'end\nendmodule\n')


def verify_state_alignment(runner, prepared, *, relative, target_model=None):
    """Prove all physical outputs AND all observed source-Q bits after reset.

    target_model is an explicit path/SHA/top negative-control input. Even a FAIL
    here is a state/native property failure until original-source replay closes
    a physical mismatch. Source equivalence/qualification are not reclassified.
    """
    folder = _folder(runner, relative)
    result = {'schema_version': 1, 'kind': 'source_native_state_alignment', 'status': 'ERROR',
              'normalization_equivalence': {'status': 'NOT_RUN'}, 'source_equivalence': {'status': 'NOT_RUN'},
              'optimization_success': False, 'best': None, 'comparison_key': None,
              'input_sha256': {}, 'measurement': {'status': 'NOT_RUN'},
              'scope': 'Processed-source/native Q and physical-output safety under the original F4-B context',
              'counterexample_scope': 'Alignment/native assertion; original source functional replay NOT_RUN'}
    try:
        if verify_preparation(prepared)['status'] != 'PASS':
            raise ValueError('Original preparation first binding differs')
        physical = _context(prepared, runner)
        raw_path = Path(prepared['model']['path']).parent / 'processed.json'
        if prepared['artifact_sha256'].get(str(raw_path)) != sha256(raw_path):
            raise ValueError('Original processed JSON is not first-bound')
        native_spec = target_model or prepared['model']
        if set(native_spec) != {'path', 'sha256', 'top'} or native_spec['top'] != prepared['model']['top']:
            raise ValueError('Explicit native path/SHA/top required')
        inspect_native_model(native_spec['path'], native_spec['sha256'], native_spec['top'])
        result['target_is_generated_model'] = native_spec == prepared['model']
        result['input_sha256'] = {str(raw_path): sha256(raw_path), native_spec['path']: native_spec['sha256']}
        automation = folder / 'state_alignment.py';automation.write_bytes(Path(__file__).read_bytes())
        result['input_sha256'][str(automation)] = sha256(automation)
        plan = build_alignment(json.loads(raw_path.read_text()), json.loads(Path(native_spec['path']).read_text()), native_spec['top'])
        paths = [folder / 'source.json', folder / 'native.json']
        for key, path in zip(('source', 'native'), paths):
            save_json(path, plan.pop(key));result['input_sha256'][str(path)] = sha256(path)
        plan_path = folder / 'plan.json';save_json(plan_path, plan)
        result['input_sha256'][str(plan_path)] = sha256(plan_path)
        result.update(state_bits=plan['state_bits'], state_cells=plan['state_cells'], plan_path=str(plan_path))
        for path, source_path in zip(paths, (raw_path, Path(native_spec['path']))):
            observed = json.loads(path.read_text());module = observed['modules'][native_spec['top']]
            del module['ports'][STATE_PORT];del module['netnames'][STATE_PORT]
            if observed != json.loads(source_path.read_text()):
                raise ValueError('Alignment observation changed original logic or initialization')
        rel = str(folder.relative_to(runner.directory.resolve()))
        script = folder / 'export.ys'
        script.write_text(f'read_json {rel}/source.json\nrename {native_spec["top"]} gold_dut\nwrite_verilog -noattr {rel}/source.v\n')
        result['input_sha256'][str(script)] = sha256(script)
        # Seal all derivation inputs before invoking any transformation or proof.
        derivation = folder / 'derivation_binding.json';save_json(derivation, result['input_sha256'])
        result['derivation_binding'] = {'path': str(derivation), 'sha256': sha256(derivation)}
        result['export'] = runner.command(['yosys', '-Q', '-T', '-s', rel + '/export.ys'], rel + '/export.log')
        if result['export']['status'] != 'PASS':
            result['status'] = result['export']['status'];raise ValueError('Observed source export failed')
        view = folder / 'source.v'
        local_prepared = deepcopy(prepared);local_prepared['processed_verilog'] = str(view)
        local_prepared['artifact_sha256'][str(view)] = sha256(view)
        context = deepcopy(runner.config.proof_context)
        context['comparison']['outputs'].append(STATE_PORT)
        local = EDARunner(SimpleNamespace(**{n: deepcopy(getattr(runner.config, n)) for n in
            ('top', 'parameters', 'frontend', 'depth', 'timeout_seconds')}, proof_context=context), runner.directory.resolve())
        ports = port_signature(json.loads(paths[0].read_text())['modules'][native_spec['top']])
        spec = dict(path=str(paths[1]), sha256=sha256(paths[1]), top=native_spec['top'])
        extension = lambda text, p: alignment_miter(text, p, context)
        if assumption_record(extension(_miter(ports, context), ports)) != assumption_record(_miter(physical, runner.config.proof_context)):
            raise ValueError('Alignment changed the original environmental assumptions')
        result['proof'] = _bridge_formal(local, local_prepared, spec, ports, 'prove', folder / 'proof', miter_extension=extension)
        result['cover'] = _bridge_formal(local, local_prepared, spec, ports, 'cover', folder / 'cover')
        traces = [*result['proof'].get('counterexamples', []), *result['cover'].get('cover_traces', [])]
        result['evidence_sha256'] = {**result['proof']['evidence_sha256'], **result['cover']['evidence_sha256'],
                                     **{p: sha256(Path(p)) for p in traces}}
        evidence = folder / 'evidence_binding.json';save_json(evidence, result['evidence_sha256'])
        result['evidence_binding'] = {'path': str(evidence), 'sha256': sha256(evidence)}
        result.update(status=result['proof']['status'], physical_outputs=list(runner.config.proof_context['comparison']['outputs']),
                      observed_model=spec, ports=ports, proof_context=context)
        if result['status'] == 'PASS' and result['cover']['status'] != 'PASS':
            result['status'] = result['cover']['status']
        if verify_preparation(prepared)['status'] != 'PASS':
            raise ValueError('Original source/native preparation changed')
        if (sha256(derivation) != result['derivation_binding']['sha256'] or
                any(not Path(p).is_file() or sha256(Path(p)) != h for p, h in result['input_sha256'].items())):
            raise ValueError('Alignment first derivation inputs changed')
        for name in ('proof', 'cover'):
            if verify_native_binding(result[name])['status'] != 'PASS':
                raise ValueError('Alignment native proof binding differs')
        result['artifact_binding'] = verify_alignment_binding(result)
        if result['artifact_binding']['status'] != 'PASS':
            raise ValueError(result['artifact_binding']['reason'])
    except (ValueError, OSError, KeyError, TypeError) as error:
        result.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
    save_json(folder / 'result.json', result)
    return result

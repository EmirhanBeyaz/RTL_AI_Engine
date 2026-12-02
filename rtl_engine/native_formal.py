"""Native Yosys JSON proof inputs, including implicit-global-clock $ff cells.

This low-level engine API certifies the supplied models and harness only. It
does not certify their RTL origin, discharge a composition premise, or select
an optimization candidate. Callers retain those separate obligations.
"""
from copy import deepcopy
import json
from pathlib import Path
import re

from .clock_inventory import COMBINATIONAL
from .execution import save_json, sha256
from .postmap_verification import port_signature
from .sequential_results import classify_sby


def inspect_native_model(path, expected_sha256, top):
    path = Path(path).resolve()
    if not isinstance(expected_sha256, str) or not re.fullmatch('[0-9a-f]{64}', expected_sha256):
        raise ValueError('Native model requires its explicit first SHA-256')
    if path.stat().st_size > 64 * 1024 * 1024 or sha256(path) != expected_sha256:
        raise ValueError('Native model size or first SHA differs')
    if not isinstance(top, str) or not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', top):
        raise ValueError('Native model top must be a plain identifier')
    design = json.loads(path.read_text())
    if set(design['modules']) != {top}:
        raise ValueError('Native backend requires exactly one flattened module')
    module = design['modules'][top]
    if module.get('memories') or module.get('processes'):
        raise ValueError('Native models must be processed and memory-free')
    if any(int(module.get('attributes', {}).get(n, '0'), 2) for n in ('blackbox', 'whitebox')):
        raise ValueError('Native DUT cannot be a blackbox/whitebox')
    ports = port_signature(module)
    for name, p in ports.items():
        if (not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', name) or name.startswith('__seq_')
                or p['direction'] not in {'input', 'output'} or not 1 <= p['width'] <= 65536):
            raise ValueError('Unsupported native model port')
        net = module.get('netnames', {}).get(name)
        if net is not None and net['bits'] != module['ports'][name]['bits']:
            raise ValueError('Native port and same-named net disagree')
    if not any(p['direction'] == 'output' for p in ports.values()):
        raise ValueError('Native model has no observable output')
    state_cells, state_bits = 0, 0
    q_bits = set()
    input_bits = {b for p in module['ports'].values() if p['direction'] == 'input' for b in p['bits']}
    for cell in module['cells'].values():
        kind = cell['type']
        if kind == '$ff':
            if (set(cell['parameters']) != {'WIDTH'} or set(cell['connections']) != {'D', 'Q'}
                    or cell['port_directions'] != {'D': 'input', 'Q': 'output'}):
                raise ValueError('Unsupported native global FF interface')
            width = int(cell['parameters']['WIDTH'], 2)
            if width < 1 or any(len(cell['connections'][p]) != width for p in ('D', 'Q')):
                raise ValueError('Invalid native global FF width')
            if (len(set(cell['connections']['Q'])) != width
                    or any(type(b) is not int or b in input_bits or b in q_bits for b in cell['connections']['Q'])):
                raise ValueError('Native FF Q is not independent state')
            q_bits.update(cell['connections']['Q'])
            state_cells += 1
            state_bits += width
        elif kind not in COMBINATIONAL:
            raise ValueError('Unsupported native primitive or DUT formal constraint: ' + kind)
    initial = {}
    for net in module.get('netnames', {}).values():
        value = net.get('attributes', {}).get('init')
        if value is None:
            continue
        if not isinstance(value, str) or len(value) != len(net['bits']) or set(value) - set('01x'):
            raise ValueError('Unsupported native initial-state encoding')
        for bit, literal in zip(net['bits'], reversed(value)):
            if type(bit) is not int or bit not in q_bits or (bit in initial and initial[bit] != literal):
                raise ValueError('Conflicting native initial-state aliases')
            initial[bit] = literal
    literal_unknown = [name for name, p in module['ports'].items()
                       if p['direction'] == 'output' and any(b in ('x', 'z') for b in p['bits'])]
    # This check is performed again on the byte-identical private copy before
    # invocation; the caller's expected hash is never replaced by a later hash.
    if sha256(path) != expected_sha256:
        raise ValueError('Native model changed during inspection')
    return {'ports': ports, 'state_cells': state_cells, 'state_bits': state_bits,
            'initialized_bits': len(initial), 'initial_values': {str(b): v for b, v in sorted(initial.items())},
            'literal_unknown_outputs': literal_unknown}


def verify_native_binding(result):
    expected = result.get('expected_input_sha256', {})
    copies = result.get('native_copy_sources', {})
    ledger_changed = {}
    binding = result.get('input_binding')
    if binding:
        path = Path(binding['path'])
        if not path.is_file() or sha256(path) != binding['sha256']:
            return {'status': 'ERROR', 'changed_or_missing': {str(path): binding['sha256']}}
        first = json.loads(path.read_text())
        canonical = {**first['expected_input_sha256'], str(path): binding['sha256']}
        if expected != canonical or copies != first['native_copy_sources']:
            ledger_changed['returned_ledger'] = 'Differs from the sealed first-input ledger'
        expected, copies = canonical, first['native_copy_sources']
    changed = {p: h for p, h in expected.items() if not Path(p).is_file() or sha256(Path(p)) != h}
    changed.update(ledger_changed)
    for copied, source in copies.items():
        if source not in expected or expected.get(copied) != expected[source]:
            changed[copied] = expected.get(source)
    return {'status': 'PASS' if expected and not changed else 'ERROR', 'changed_or_missing': changed}


def run_native_formal(runner, models, mode, *, relative, miter_builder, cover_names=None, flatten=False):
    """Run SMTBMC on explicit, hash-bound global-clock models without Verilog export.

models: gold/gate -> {path, sha256, top}. The caller supplies a validated timing
context and a trusted Python miter builder, just as for run_formal. Native FAIL
still needs original-source replay before any RTL-level disproof is accepted.
"""
    from .asynchronous_timing import is_asynchronous
    folder = (runner.directory / relative).resolve()
    result = {'schema_version': 1, 'kind': 'native_model_formal', 'status': 'ERROR', 'mode': mode,
              'proof_scope': 'native_yosys_json_models_and_explicit_harness',
              'initialization_policy': 'Preserve native init attributes exactly; context.initial_state does not override the supplied model',
              'source_equivalence': {'status': 'NOT_RUN'}, 'optimization_success': False,
              'expected_input_sha256': {}, 'native_copy_sources': {}, 'evidence_sha256': {}}
    created = False
    try:
        folder.relative_to(runner.directory.resolve())
        if (not isinstance(relative, str) or not re.fullmatch('[A-Za-z0-9_./-]+', relative)
                or Path(relative).is_absolute() or '..' in Path(relative).parts):
            raise ValueError('Native proof directory must be a plain relative logical path')
        if mode not in {'prove', 'cover'} or set(models) != {'gold', 'gate'} or type(flatten) is not bool:
            raise ValueError('Unsupported native proof request')
        if not callable(miter_builder):
            raise ValueError('Native proof requires an explicit trusted miter builder')
        folder.mkdir(parents=True, exist_ok=False)
        created = True
        inspection = {}
        for role in ('gold', 'gate'):
            spec = models[role]
            if set(spec) != {'path', 'sha256', 'top'}:
                raise ValueError('Native model path/SHA/top must all be explicit')
            source = Path(spec['path']).resolve()
            inspection[role] = inspect_native_model(source, spec['sha256'], spec['top'])
            result['expected_input_sha256'][str(source)] = spec['sha256']
            private = folder / 'inputs' / (role + '.json')
            private.parent.mkdir(exist_ok=True)
            private.write_bytes(source.read_bytes())
            inspect_native_model(private, spec['sha256'], spec['top'])
            result['expected_input_sha256'][str(private)] = spec['sha256']
        if inspection['gold']['ports'] != inspection['gate']['ports']:
            raise ValueError('Native model interfaces differ')
        ports = inspection['gold']['ports']
        result['models'] = inspection
        result['proof_context'] = deepcopy(runner.config.proof_context)
        result['limits'] = {'depth': runner.config.depth, 'timeout_seconds': runner.config.timeout_seconds}
        result['flatten'] = flatten
        result['tools'] = {}
        for name, command in [('yosys', ['yosys', '-V']), ('sby', ['sby', '--version']), ('bitwuzla', ['bitwuzla', '--version'])]:
            tool = runner.command(command, str((folder / 'tools' / (name + '.log')).relative_to(runner.directory.resolve())), 15)
            result['tools'][name] = tool
            if tool['status'] != 'PASS':
                raise ValueError('Required native tool version command failed: ' + name)
        automation = folder / 'automation/native_formal.py'
        automation.parent.mkdir()
        automation.write_bytes(Path(__file__).read_bytes())
        result['expected_input_sha256'][str(automation)] = sha256(automation)
        miter = folder / 'miter.sv'
        miter.write_text(miter_builder(ports, runner.config.proof_context))
        config = folder / (mode + '.sby')
        script = '\n'.join(f'read_json {role}.json\nrename {models[role]["top"]} {role}_dut' for role in ('gold', 'gate'))
        script += '\nread_verilog -formal -sv miter.sv\nhierarchy -check -top rtl_engine_seq_miter\ncheck -assert\nprep -top rtl_engine_seq_miter'
        script += ' -flatten\nopt_merge -share_all\nopt_clean\n' if flatten else '\n'
        timing = 'multiclock on\n' if is_asynchronous(runner.config.proof_context) else ''
        files = [folder / 'inputs/gold.json', folder / 'inputs/gate.json', miter]
        config.write_text(f'[options]\nmode {mode}\ndepth {runner.config.depth}\n{timing}[engines]\nsmtbmc bitwuzla\n[script]\n'
                          + script + '[files]\n' + '\n'.join(str(p.relative_to(runner.directory.resolve())) for p in files) + '\n')
        result['expected_input_sha256'].update({str(p): sha256(p) for p in (miter, config)})
        work = folder / mode
        native = {str(work / 'src' / p.name): result['expected_input_sha256'][str(p)] for p in files}
        # Freeze expected native copy hashes before SBY, including TIMEOUT.
        result['expected_input_sha256'].update(native)
        result['native_copy_sources'] = {str(work / 'src' / (role + '.json')): str(Path(models[role]['path']).resolve()) for role in ('gold', 'gate')}
        result['native_copy_sources'][str(work / 'src/miter.sv')] = str(miter)
        binding = folder / 'input_binding.json'
        save_json(binding, {'expected_input_sha256': result['expected_input_sha256'], 'native_copy_sources': result['native_copy_sources']})
        result['input_binding'] = {'path': str(binding), 'sha256': sha256(binding)}
        result['expected_input_sha256'][str(binding)] = sha256(binding)
        process = runner.command(['sby', '-d', str(work.relative_to(runner.directory.resolve())), str(config.relative_to(runner.directory.resolve()))],
                                 str((folder / (mode + '.log')).relative_to(runner.directory.resolve())), measure_resources=True)
        result.update(process)
        result.update(classify_sby(work, process['returncode'], mode=mode, timed_out=process['status'] == 'TIMEOUT'))
        result['artifact_binding'] = verify_native_binding(result)
        evidence = [work / 'status', folder / (mode + '.log'), *sorted((work / 'engine_0').glob('logfile*.txt')),
                    *[Path(p) for p in result.get('counterexamples', [])]]
        result['evidence_sha256'] = {str(p): sha256(p) for p in evidence if p.is_file()}
        if result['artifact_binding']['status'] != 'PASS' and result['status'] not in {'TIMEOUT', 'ERROR'}:
            result.update(raw_formal_status=result['status'], status='ERROR', reason='Native JSON/source/miter/config binding failed')
        if mode == 'cover':
            log = work / 'engine_0/logfile.txt'
            text = log.read_text(errors='replace') if log.is_file() else ''
            result['cover_traces'] = [str(p) for p in sorted((work / 'engine_0').glob('trace*.vcd'))]
            if cover_names is not None:
                reached = set(re.findall(r'Reached cover statement.*?(cover_[A-Za-z_]+)', text))
                result['required_covers'] = list(cover_names)
                result['reached_covers'] = [n for n in cover_names if 'cover_' + n in reached]
                if result['status'] == 'PASS' and set(result['reached_covers']) != set(cover_names):
                    result.update(raw_formal_status='PASS', status='ERROR', reason='Native cover lacks all required named goals')
        if result['status'] in {'PASS', 'FAIL'} and any(x['literal_unknown_outputs'] for x in inspection.values()):
            result.update(raw_formal_status=result['status'], status='UNKNOWN', reason='Literal unknown native top output is not accepted as equality or functional disproof')
    except (OSError, ValueError, KeyError, TypeError) as error:
        result.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
    result['counterexample_scope'] = 'Native model and harness only; original RTL reachability/replay not established'
    # A failed validation may precede directory creation (e.g. an outside path).
    if created:
        save_json(folder / 'native_result.json', result)
    return result

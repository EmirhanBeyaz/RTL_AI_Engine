"""Closed-source native-model generation and a separate behavioral bridge.

Origin binding is provenance, not functional equivalence. The bridge compares
the processed RTL view with the normalized model under the same explicit event
contract; it never compares two alternative RTL implementations for selection.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from .asynchronous_timing import TIMING_CONTRACT
from .clock_inventory import COMBINATIONAL, build_clock_inventory
from .configuration import relative_path, validate_includes
from .execution import save_json, sha256
from .native_formal import inspect_native_model, verify_native_binding
from .postmap_verification import port_signature
from .proof_diagnostics import (assumption_record, output_cones, projected_context,
                                proof_progress, summarize_obligations)
from .sequential_results import classify_sby, trace_samples


RAW_RECIPE = ('hierarchy -check -top {top}\nproc\nflatten -noscopeinfo\ncheck -assert\nwrite_json {initial_json}\n'
              'opt_dff -nodffe -nosdff -keepdc\nopt_clean\nbwmuxmap\ncheck -assert\n')
NORMALIZE_RECIPE = 'clk2fflogic\nopt_clean\ncheck -assert\n'
STEP_PORT = 'rtl_engine_step_i'
COVERS = ('origin_post_reset', 'origin_reset_reassert')


def _folder(runner, relative):
    if (not isinstance(relative, str) or not re.fullmatch('[A-Za-z0-9_./-]+', relative)
            or Path(relative).is_absolute() or '..' in Path(relative).parts):
        raise ValueError('Expected a plain relative output path')
    folder = (runner.directory / relative).resolve()
    folder.relative_to(runner.directory.resolve())
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def _snapshot_inputs(snapshot, directory):
    relative_path(snapshot.prefix, 'snapshot prefix')
    declared = snapshot.sources.files + snapshot.sources.dependencies
    members = snapshot.sources.members
    if (len(set(declared)) != len(declared) or len(members) != len(declared)
            or {m.relative_path for m in members} != set(declared) or set(snapshot.file_hashes) != set(declared)
            or any(m.role != ('source' if m.relative_path in snapshot.sources.files else 'dependency') for m in members)):
        raise ValueError('Snapshot files, dependencies, members and hashes are not a closed set')
    prefix = (directory / snapshot.prefix).resolve();prefix.relative_to(directory.resolve())
    actual_files = {str(p.relative_to(prefix)) for p in prefix.rglob('*') if p.is_file()}
    if actual_files != set(declared) | {'source_manifest.json'}:
        raise ValueError('Undeclared file in copied source snapshot/include search tree')
    for name, value in snapshot.sources.defines.items():
        if (not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', name)
                or value is not None and (type(value) not in (str, int) or not re.fullmatch("[A-Za-z0-9_'.+-]+", str(value)))):
            raise ValueError('Unsupported source define token')
    for include in snapshot.sources.include_dirs:
        relative_path(include, 'include directory', directory=True)
        (prefix / include).resolve().relative_to(prefix)
    validate_includes(snapshot.sources)
    expected = {}
    for member in snapshot.sources.members:
        relative_path(member.relative_path, 'source member')
        copied = (directory / snapshot.prefix / member.relative_path).resolve()
        copied.relative_to(directory.resolve())
        if re.search(rb'\$(?:readmem[hb]|fopen|fread|fscanf|system|value\$plusargs|test\$plusargs)\b', copied.read_bytes()):
            raise ValueError('External file/process/runtime input is outside closed native preparation')
        expected[str(copied)] = expected[str(member.path.resolve())] = snapshot.file_hashes[member.relative_path]
    identity = {'files': snapshot.sources.files, 'dependencies': snapshot.sources.dependencies,
                'include_dirs': snapshot.sources.include_dirs, 'defines': snapshot.sources.defines,
                'sha256': snapshot.file_hashes}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    manifest = directory / snapshot.prefix / 'source_manifest.json'
    if digest != snapshot.digest or json.loads(manifest.read_text()) != snapshot.as_dict():
        raise ValueError('Snapshot manifest/digest differs from its closed source set')
    expected[str(manifest.resolve())] = sha256(manifest)
    _unchanged(expected)
    return expected


def _unchanged(expected):
    if not expected or any(not Path(p).is_file() or sha256(Path(p)) != h for p, h in expected.items()):
        raise ValueError('First source/model/recipe input changed or is missing')


def verify_preparation(result):
    try:
        seal = result['origin_record']
        _unchanged({seal['path']: seal['sha256']})
        original = json.loads(Path(seal['path']).read_text())
        for key in ('model', 'processed_json', 'processed_verilog', 'source_manifest', 'config'):
            if result[key] != original[key]:
                raise ValueError('Returned preparation metadata differs from the first origin record')
        expected = {**original['input_sha256'], **original['artifact_sha256']}
        if result['input_sha256'] != original['input_sha256'] or result['artifact_sha256'] != original['artifact_sha256']:
            raise ValueError('Returned preparation hash ledger was replaced')
        _unchanged(expected)
        if result['native_model'] != inspect_native_model(original['model']['path'], original['model']['sha256'], original['model']['top']):
            raise ValueError('Returned native interface/init metadata differs from the bound model')
        raw = json.loads(Path(original['processed_json']).read_text())
        if result['inventory'] != build_clock_inventory(raw, original['model']['top']):
            raise ValueError('Returned source inventory differs from the bound elaboration')
        return {'status': 'PASS', 'checked_files': len(expected) + 1}
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {'status': 'ERROR', 'reason': str(error)}


def prepare_native_model(runner, snapshot, *, relative):
    result = {'schema_version': 1, 'kind': 'source_native_preparation', 'status': 'ERROR',
              'origin_binding': {'status': 'NOT_RUN'}, 'normalization_equivalence': {'status': 'NOT_RUN'},
              'source_equivalence': {'status': 'NOT_RUN'}, 'optimization_success': False,
              'input_sha256': {}, 'artifact_sha256': {}}
    created = False
    try:
        folder = _folder(runner, relative);created = True
        result['directory'] = str(folder)
        if not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', runner.config.top):
            raise ValueError('Unsupported native preparation top identifier')
        result['input_sha256'] = _snapshot_inputs(snapshot, runner.directory)
        result['source_manifest'] = snapshot.as_dict()
        result['config'] = deepcopy({n: getattr(runner.config, n) for n in ('top', 'frontend', 'parameters', 'proof_context')})
        if any(not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', n) or type(v) is not int or not -(2**31) <= v < 2**31 for n, v in runner.config.parameters.items()):
            raise ValueError('Unsupported source parameter')
        config_path = folder / 'preparation_config.json';save_json(config_path, result['config'])
        result['input_sha256'][str(config_path)] = sha256(config_path)
        automation = folder / 'automation/native_preparation.py';automation.parent.mkdir()
        automation.write_bytes(Path(__file__).read_bytes())
        result['input_sha256'][str(automation)] = sha256(automation)
        version = runner.command(['yosys', '-V'], relative + '/tools/yosys.log', 15)
        result['tool'] = version
        if version['status'] != 'PASS' or not version.get('executable'):
            raise ValueError('Yosys unavailable for native generation')
        binary = Path(version['executable']).resolve()
        result['input_sha256'][str(binary)] = sha256(binary)
        read = runner.read_source(snapshot)
        if runner.config.frontend == 'slang':
            plugin = binary.parent.parent / 'share/yosys/plugins/slang.so'
            if not plugin.is_file() or not read.startswith('plugin -i slang\n'):
                raise ValueError('Native preparation requires an explicitly bound Slang plugin')
            result['input_sha256'][str(plugin)] = sha256(plugin)
            read = read.replace('plugin -i slang\n', 'plugin -i ' + json.dumps(str(plugin)) + '\n', 1)
        elif runner.config.frontend != 'yosys':
            raise ValueError('Unsupported native source frontend')
        raw, view, model = (folder / n for n in ('processed.json', 'processed.v', 'native.json'))
        preparation = folder / 'prepare.ys'
        preparation.write_text(read + RAW_RECIPE.format(top=runner.config.top, initial_json=relative+'/elaborated.json')
            + f'write_json {relative}/processed.json\nrename {runner.config.top} gold_dut\nwrite_verilog -noattr {relative}/processed.v\n')
        normalization = folder / 'normalize.ys'
        normalization.write_text(f'read_json {relative}/processed.json\n' + NORMALIZE_RECIPE + f'write_json {relative}/native.json\n')
        result['input_sha256'].update({str(p): sha256(p) for p in (preparation, normalization)})
        _unchanged(result['input_sha256'])
        process = runner.command(['yosys', '-Q', '-T', '-s', str(preparation.relative_to(runner.directory))], relative + '/prepare.log', measure_resources=True)
        result['preparation'] = process
        if process['status'] != 'PASS':
            result['native_failure_status'] = process['status'];raise ValueError('Source preparation failed')
        elaborated = folder / 'elaborated.json'
        result['artifact_sha256'].update({str(p): sha256(p) for p in (elaborated, raw, view)})
        for m in json.loads(elaborated.read_text())['modules'].values():
            if (m.get('memories') or m.get('processes') or any('init' in n.get('attributes', {}) for n in m['netnames'].values())
                    or any(c['type'] not in COMBINATIONAL | {'$adff', '$dff', '$dlatch', '$aldff'} for c in m['cells'].values())):
                raise ValueError('Initialized state, memory or formal/unsupported cell in the source elaboration')
        design = json.loads(raw.read_text());module = design['modules'][runner.config.top]
        inventory = build_clock_inventory(design, runner.config.top)
        if set(design['modules']) != {runner.config.top} or any('init' in n.get('attributes', {}) for n in module['netnames'].values()):
            raise ValueError('Native source origin requires flat, unconstrained-initial-state RTL')
        if any(c['type'] not in COMBINATIONAL | {'$adff', '$dff', '$dlatch'} for c in module['cells'].values()):
            raise ValueError('Unsupported pre-normalization primitive')
        _unchanged({**result['input_sha256'], **result['artifact_sha256']})
        process = runner.command(['yosys', '-Q', '-T', '-s', str(normalization.relative_to(runner.directory))], relative + '/normalize.log', measure_resources=True)
        result['normalization'] = process
        if process['status'] != 'PASS':
            result['native_failure_status'] = process['status'];raise ValueError('Clock/reset normalization failed')
        model_sha = sha256(model)
        info = inspect_native_model(model, model_sha, runner.config.top)
        if info['ports'] != port_signature(module):
            raise ValueError('Normalization changed the physical interface')
        result.update(model={'path': str(model), 'sha256': model_sha, 'top': runner.config.top},
                      processed_json=str(raw), processed_verilog=str(view), inventory=inventory, native_model=info)
        result['artifact_sha256'][str(model)] = model_sha
        for p in (folder / 'prepare.log', folder / 'normalize.log', Path(version['log'])):
            result['artifact_sha256'][str(p)] = sha256(p)
        seal = folder / 'origin_binding.json'
        save_json(seal, {k: result[k] for k in ('input_sha256', 'artifact_sha256', 'model', 'processed_json', 'processed_verilog', 'source_manifest', 'config')})
        result['origin_record'] = {'path': str(seal), 'sha256': sha256(seal)}
        result['origin_binding'] = verify_preparation(result)
        result['status'] = result['origin_binding']['status']
    except (OSError, ValueError, KeyError, TypeError) as error:
        result.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
    if created:
        save_json(folder / 'preparation_result.json', result)
    return result


def _context(prepared, runner):
    config = {n: getattr(runner.config, n) for n in ('top', 'frontend', 'parameters', 'proof_context')}
    if config != prepared['config']:
        raise ValueError('Bridge config differs from the source-bound generation context')
    ctx = config['proof_context'];ports = prepared['native_model']['ports']
    fields = {'clock': {'port', 'edge'},
              'reset': {'port', 'kind', 'active_level', 'initial_cycles', 'after_initial'},
              'comparison': {'outputs', 'latency_cycles', 'sampling', 'start'},
              'environment': {'constant_inputs', 'other_inputs', 'fairness'},
              'timing': set(TIMING_CONTRACT)}
    if (set(ctx) != set(fields) | {'initial_state'}
            or any(set(ctx[name]) != names for name, names in fields.items())):
        raise ValueError('Unsupported assumption/context field in native qualification')
    if (ctx['timing'] != TIMING_CONTRACT or ctx['reset']['kind'] != 'asynchronous'
            or any(type(x) is not int for x in ctx['timing']['clock_pattern'])
            or ctx['clock']['edge'] != 'posedge' or ctx['clock']['port'] == ctx['reset']['port']
            or type(ctx['reset']['initial_cycles']) is not int or not 1 <= ctx['reset']['initial_cycles'] <= 8
            or type(ctx['reset']['active_level']) is not int or ctx['reset']['active_level'] not in (0, 1)
            or ctx['reset']['after_initial'] != 'subject_to_timing'
            or ctx['initial_state'] != 'unconstrained' or ctx['comparison']['sampling'] != 'after_settle_each_microstep'
            or ctx['comparison']['latency_cycles'] != 0 or ctx['comparison']['start'] != 'after_initial_reset'
            or ctx['environment']['fairness'] != 'none' or ctx['environment']['other_inputs'] != 'unconstrained_binary'):
        raise ValueError('Bridge requires the explicit F4-B zero-latency event contract')
    if (type(ctx['comparison']['outputs']) is not list
            or len(ctx['comparison']['outputs']) != len(set(ctx['comparison']['outputs']))
            or set(ctx['comparison']['outputs']) != {n for n, p in ports.items() if p['direction'] == 'output'}):
        raise ValueError('Bridge must compare every physical output')
    for n in (ctx['clock']['port'], ctx['reset']['port']):
        if n not in ports or ports[n]['direction'] != 'input' or ports[n]['width'] != 1:
            raise ValueError('Bridge clock/reset must be scalar inputs')
    for n, value in ctx['environment']['constant_inputs'].items():
        if (n not in ports or ports[n]['direction'] != 'input' or n in (ctx['clock']['port'], ctx['reset']['port'])
                or type(value) is not int or not 0 <= value < 2**ports[n]['width']):
            raise ValueError('Invalid bridge data-input constant')
    return ports


def _miter(ports, context):
    from .sequential_runner import build_miter
    labels = iter(COVERS)
    return re.sub(r'(?m)^(\s*)cover\(', lambda m: m[1] + 'cover_' + next(labels) + ': cover(', build_miter(ports, context))


def _bridge_formal(runner, prepared, target, ports, mode, folder, *, outputs=None, miter_extension=None):
    relative = str(folder.relative_to(runner.directory.resolve()))
    folder.mkdir()
    result = {'schema_version': 1, 'kind': 'normalization_bridge_formal', 'mode': mode,
              'expected_input_sha256': {}, 'native_copy_sources': {}, 'source_equivalence': {'status': 'NOT_RUN'}}
    sources = {'gold.v': Path(prepared['processed_verilog']), 'gate.json': Path(target['path'])}
    expected = {str(sources['gold.v']): prepared['artifact_sha256'][str(sources['gold.v'])], str(sources['gate.json']): target['sha256']}
    _unchanged(expected)
    for local, source in list(sources.items()):
        copied = folder / local;copied.write_bytes(source.read_bytes())
        expected[str(copied)] = expected[str(source)]
        sources[local] = copied
    context = runner.config.proof_context
    full_miter = _miter(ports, context)
    selected = projected_context(context, outputs) if outputs is not None else context
    text = _miter(ports, selected)
    if miter_extension is not None:
        if mode != 'prove' or outputs is not None or not callable(miter_extension):
            raise ValueError('Bridge assertion extension requires a full-output prove request')
        original_assertions = re.findall(r'assert\([^;]+;', text)
        text = miter_extension(text, ports)
        if any(text.count(a) < original_assertions.count(a) for a in original_assertions):
            raise ValueError('Bridge extension removed a required physical-output assertion')
    if assumption_record(text) != assumption_record(full_miter):
        raise ValueError('Bridge construction changed the environmental assumptions')
    result.update(compared_outputs=list(selected['comparison']['outputs']),
                  assumptions=assumption_record(text), depth=runner.config.depth,
                  engine='smtbmc', solver='bitwuzla', partition_kind='full_design_output_projection' if outputs else 'monolithic')
    result['assertion_extension'] = miter_extension is not None
    miter = folder / 'miter.sv';miter.write_text(text);sources['miter.sv'] = miter
    config = folder / (mode + '.sby')
    config.write_text(f'[options]\nmode {mode}\ndepth {runner.config.depth}\nmulticlock on\n[engines]\nsmtbmc bitwuzla\n[script]\n'
        'read_verilog -formal -sv gold.v\nread_json gate.json\n' + f'rename {target["top"]} gate_dut\n'
        'read_verilog -formal -sv miter.sv\nprep -top rtl_engine_seq_miter\n[files]\n'
        + '\n'.join(str(p.relative_to(runner.directory.resolve())) for p in sources.values()) + '\n')
    expected.update({str(p): sha256(p) for p in (miter, config)})
    work = folder / mode
    copies = {str(work / 'src' / n): str(p) for n, p in sources.items()}
    expected.update({p: expected[source] for p, source in copies.items()})
    seal = folder / 'input_binding.json'
    save_json(seal, {'expected_input_sha256': expected, 'native_copy_sources': copies})
    result.update(expected_input_sha256={**expected, str(seal): sha256(seal)}, native_copy_sources=copies,
                  input_binding={'path': str(seal), 'sha256': sha256(seal)})
    process = runner.command(['sby', '-d', relative + '/' + mode, relative + '/' + mode + '.sby'], relative + '/' + mode + '.log', measure_resources=True)
    result.update(process);result.update(classify_sby(work, process['returncode'], mode=mode, timed_out=process['status'] == 'TIMEOUT'))
    result['artifact_binding'] = verify_native_binding(result)
    if result['artifact_binding']['status'] != 'PASS' and result['status'] not in {'TIMEOUT', 'ERROR'}:
        result.update(raw_formal_status=result['status'], status='ERROR', reason='Bridge first-input binding failed')
    if mode == 'cover':
        log = work / 'engine_0/logfile.txt';text = log.read_text() if log.exists() else ''
        result['reached_covers'] = [n for n in COVERS if re.search(r'Reached cover statement.*?cover_' + n + r'\b', text)]
        result['cover_traces'] = [str(p) for p in sorted((work / 'engine_0').glob('trace*.vcd'))]
        if result['status'] == 'PASS' and set(result['reached_covers']) != set(COVERS):
            result.update(status='ERROR', reason='Bridge lacks all required reset/reassert covers')
    result['evidence_sha256'] = {str(p): sha256(p) for p in [work / 'status', folder / (mode + '.log'), *sorted((work / 'engine_0').glob('logfile*.txt'))] if p.is_file()}
    result['progress'] = proof_progress(result, work, runner.config.depth)
    save_json(folder / 'formal_result.json', result)
    return result


def replay_normalization(runner, snapshot, target, ports, trace, folder, *, converter=None, require_mismatch=True,
                         comparison_outputs=None):
    """Four-state source versus native-model replay with an explicit model step.

SMT frame t+1 takes global FF data from frame t. The simulation step pulse is
therefore AFTER observing frame t and BEFORE applying frame t+1 inputs. It is
not a new clock on the hardware source and never forces internal DUT state.
"""
    folder.mkdir()
    result = {'status': 'UNKNOWN', 'trace': str(trace), 'internal_state_forced': False,
              'model_step_clock': 'after previous observation, before next physical input sample',
              'input_sha256': {}, 'artifact_sha256': {}}
    before = _snapshot_inputs(snapshot, runner.directory)
    before[str(Path(trace))] = sha256(Path(trace))
    before[str(Path(target['path']))] = target['sha256']
    result['input_sha256'] = before
    context = (projected_context(runner.config.proof_context, comparison_outputs)
               if comparison_outputs is not None else runner.config.proof_context)
    try:
        samples = trace_samples(trace, ports, context)
    except ValueError as error:
        return {**result, 'status': 'UNKNOWN', 'reason': str(error)}
    design = json.loads(Path(target['path']).read_text());module = design['modules'][target['top']]
    if STEP_PORT in module['ports']:
        raise ValueError('Native replay step-port name collision')
    used = [b for n in [*module['netnames'].values(), *module['ports'].values()] for b in n['bits'] if type(b) is int]
    used += [b for c in module['cells'].values() for bits in c['connections'].values() for b in bits if type(b) is int]
    step = max(used, default=1) + 1
    original_init = {n: deepcopy(v['attributes']['init']) for n, v in module['netnames'].items() if 'init' in v.get('attributes', {})}
    for cell in module['cells'].values():
        if cell['type'] == '$ff':
            cell['type'] = '$dff';cell['parameters']['CLK_POLARITY'] = '1'
            cell['connections']['CLK'] = [step];cell['port_directions']['CLK'] = 'input'
    module['ports'][STEP_PORT] = {'direction': 'input', 'bits': [step]}
    module['netnames'][STEP_PORT] = {'hide_name': 0, 'bits': [step], 'attributes': {}}
    assert original_init == {n: v['attributes']['init'] for n, v in module['netnames'].items() if 'init' in v.get('attributes', {})}
    simulation = folder / 'native_step.json';save_json(simulation, design)
    relative = str(folder.relative_to(runner.directory.resolve()))
    ys = folder / 'export.ys';ys.write_text(f'read_json {relative}/native_step.json\nrename {target["top"]} rtl_engine_native_replay\nwrite_verilog -noattr {relative}/native_step.v\n')
    result['artifact_sha256'].update({str(p): sha256(p) for p in (simulation, ys)})
    command = runner.command(['yosys', '-Q', '-T', '-s', relative + '/export.ys'], relative + '/export.log', measure_resources=True)
    if command['status'] != 'PASS':
        return {**result, 'status': command['status'], 'reason': 'Native global-FF simulation export failed'}
    native_v = folder / 'native_step.v';result['artifact_sha256'][str(native_v)] = sha256(native_v)
    inputs = [n for n, p in ports.items() if p['direction'] == 'input']
    outputs = context['comparison']['outputs']
    lines = ['`timescale 1ns/1ps', 'module replay_tb;', f'reg {STEP_PORT} = 0;']
    lines += [f"reg [{ports[n]['width']-1}:0] {n};" for n in inputs]
    for role in ('source', 'native'):
        lines += [f"wire [{ports[n]['width']-1}:0] {role}_{n};" for n in outputs]
        parameters = ', '.join('.'+n+'('+str(v)+')' for n, v in sorted(runner.config.parameters.items())) if role == 'source' else ''
        name = runner.config.top if role == 'source' else 'rtl_engine_native_replay'
        conns = [f'.{n}({n})' for n in inputs] + [f'.{n}({role}_{n})' for n in outputs]
        if role == 'native':conns += [f'.{STEP_PORT}({STEP_PORT})']
        lines += [name + (' #('+parameters+')' if parameters else '')+' '+role+'('+', '.join(conns)+');']
    lines += ['initial begin']
    for row in samples:
        lines += [f"{n} = {ports[n]['width']}'d{row['inputs'][n]};" for n in inputs]
        lines += ['#2;']
        for role in ('source', 'native'):
            fmt = ' '.join(n+'=%b' for n in outputs)
            lines += [f'$display("BRIDGE {role} {row["step"]} {fmt}", '+', '.join(role+'_'+n for n in outputs)+');']
        lines += [f'#1; {STEP_PORT}=1; #1; {STEP_PORT}=0; #1;']
    lines += ['$finish; end', 'endmodule', '']
    tb = folder / 'replay_tb.sv';tb.write_text('\n'.join(lines));result['artifact_sha256'][str(tb)] = sha256(tb)
    source_files = snapshot.compiled_files()
    include_args = ['-I'+p for p in snapshot.include_directories()]
    define_args = ['-D'+k+('='+str(v) if v is not None else '') for k, v in snapshot.sources.defines.items()]
    if converter is not None:
        if set(converter) != {'path', 'sha256'}:
            raise ValueError('Source converter path/SHA must be explicit')
        binary = Path(converter['path']).resolve();_unchanged({str(binary): converter['sha256']})
        result['input_sha256'][str(binary)] = converter['sha256']
        converted = folder / 'original_source.v'
        command = runner.command([str(binary), '--top='+runner.config.top, '--write='+relative+'/original_source.v', *include_args, *define_args, *source_files], relative+'/source_conversion.log', measure_resources=True)
        if command['status'] != 'PASS':
            return {**result, 'status': command['status'], 'reason': 'Explicit original-source conversion failed'}
        result['artifact_sha256'][str(converted)] = sha256(converted)
        source_files = [str(converted.relative_to(runner.directory.resolve()))];include_args = [];define_args = []
    exe = folder / 'replay.vvp'
    command = runner.command(['iverilog', '-g2012', '-s', 'replay_tb', '-o', relative+'/replay.vvp', *include_args, *define_args, *source_files, relative+'/native_step.v', relative+'/replay_tb.sv'], relative+'/compile.log', measure_resources=True)
    if command['status'] != 'PASS':
        return {**result, 'status': command['status'], 'reason': 'Source/native replay compilation failed'}
    result['artifact_sha256'][str(exe)] = sha256(exe)
    command = runner.command(['vvp', relative+'/replay.vvp'], relative+'/simulation.log', measure_resources=True)
    if command['status'] != 'PASS':
        return {**result, 'status': command['status'], 'reason': 'Source/native replay execution failed'}
    seen = {}
    for line in Path(command['log']).read_text().splitlines():
        match = re.fullmatch(r'BRIDGE (source|native) (\d+) (.*)', line)
        if not match:continue
        values = {}
        for token in match[3].split():
            n, bits = token.split('=')
            if n not in outputs or n in values or len(bits) != ports[n]['width'] or set(bits) - set('01xz'):
                raise ValueError('Invalid replay output sample')
            values[n] = int(bits, 2) if set(bits) <= set('01') else None
        key = (match[1], int(match[2]))
        if key in seen or set(values) != set(outputs):raise ValueError('Duplicate/incomplete replay sample')
        seen[key] = values
    if set(seen) != {(r, i) for r in ('source', 'native') for i in range(len(samples))}:
        raise ValueError('Source/native replay prefix is incomplete')
    mismatches = []
    initial = runner.config.proof_context['reset']['initial_cycles'] * 4
    for row in samples:
        i = row['step'];row['replay_outputs'] = {r: seen[(r, i)] for r in ('source', 'native')}
        if i < initial:continue
        if any(v is None for r in row['replay_outputs'].values() for v in r.values()):
            return {**result, 'status': 'UNKNOWN', 'reason': 'Unknown post-reset output; no state/input values filled'}
        actual = {'reference': seen[('source', i)], 'candidate': seen[('native', i)]}
        if actual != row['formal_outputs']:
            return {**result, 'status': 'ERROR', 'reason': 'Independent source/native replay disagrees with formal trace'}
        diff = [n for n in outputs if actual['reference'][n] != actual['candidate'][n]]
        if diff:mismatches.append({'step': i, 'phase': i % 4, 'outputs': diff})
    _unchanged({**result['input_sha256'], **result['artifact_sha256']})
    result.update(status='PASS' if mismatches or not require_mismatch else 'UNKNOWN', samples=samples, mismatches=mismatches)
    save_json(folder / 'replay_result.json', result)
    return result


def _diagnose_outputs(runner, prepared, snapshot, target, ports, outputs, folder, converter):
    folder.mkdir()
    obligations = []
    for name in outputs:
        current = folder / name;current.mkdir()
        proof = _bridge_formal(runner, prepared, target, ports, 'prove', current / 'proof', outputs=[name])
        row = {'output': name, 'bits': ports[name]['width'], 'formal': proof, 'status': proof['status']}
        if proof['status'] == 'FAIL':
            replay = replay_normalization(runner, snapshot, target, ports, proof['counterexamples'][0],
                current / 'failure_replay', converter=converter, comparison_outputs=[name])
            row['counterexample_replay'] = replay
            if replay['status'] != 'PASS' or not any(name in x['outputs'] for x in replay.get('mismatches', [])):
                row.update(status='UNKNOWN', reason='No independently replayed physical-output mismatch')
        if name in inspect_native_model(target['path'], target['sha256'], target['top'])['literal_unknown_outputs']:
            row.update(status='UNKNOWN', reason='Literal unknown physical output')
        obligations.append(row)
        save_json(current / 'obligation_result.json', row)
    summary = summarize_obligations(runner.config.proof_context['comparison']['outputs'], obligations)
    summary.update(schema_version=1, kind='native_output_obligation_diagnostics', obligations=obligations,
                   required_output_bits=sum(ports[n]['width'] for n in summary['required_outputs']),
                   proven_output_bits=sum(ports[n]['width'] for n in summary['proven_outputs']),
                   formal_partitioning='output_assertion_projection_without_state_cutpoints',
                   source_cones=output_cones(prepared['processed_json'], target['top'], outputs),
                   native_cones=output_cones(target['path'], target['top'], outputs),
                   wall_seconds=sum(x['formal']['duration_seconds'] for x in obligations),
                   budget_note='Each output has the full declared per-command budget; total cost is cumulative, not a same-budget speedup')
    save_json(folder / 'diagnostics.json', summary)
    return summary


def qualify_native_model(runner, prepared, snapshot, *, relative, target_model=None, converter=None,
                         diagnostic_outputs=None):
    result = {'schema_version': 1, 'kind': 'source_native_qualification', 'status': 'ERROR',
              'normalization_equivalence': {'status': 'NOT_RUN'}, 'source_equivalence': {'status': 'NOT_RUN'},
              'optimization_success': False, 'best': None, 'comparison_key': None}
    created = False
    try:
        folder = _folder(runner, relative);created = True
        if prepared['status'] != 'PASS' or verify_preparation(prepared)['status'] != 'PASS':
            raise ValueError('Source-bound preparation is not intact')
        if snapshot.as_dict() != prepared['source_manifest']:
            raise ValueError('Bridge replay snapshot differs from the exact generation source')
        _snapshot_inputs(snapshot, runner.directory)
        ports = _context(prepared, runner)
        outputs = (list(runner.config.proof_context['comparison']['outputs']) if diagnostic_outputs is True
                   else projected_context(runner.config.proof_context, diagnostic_outputs)['comparison']['outputs']
                   if diagnostic_outputs is not None else None)
        target = deepcopy(target_model or prepared['model'])
        info = inspect_native_model(target['path'], target['sha256'], target['top'])
        if info['ports'] != ports:
            raise ValueError('Target native model interface differs')
        result.update(origin_binding=verify_preparation(prepared), target_model=target, proof_context=deepcopy(runner.config.proof_context),
                      origin_record=deepcopy(prepared['origin_record']),
                      target_is_generated_model=target['sha256'] == prepared['model']['sha256'])
        inputs = {**prepared['input_sha256'], **prepared['artifact_sha256'],
                  prepared['origin_record']['path']: prepared['origin_record']['sha256'], str(Path(target['path']).resolve()): target['sha256']}
        result['tools'] = {}
        for name, command in [('yosys', ['yosys', '-V']), ('sby', ['sby', '--version']), ('bitwuzla', ['bitwuzla', '--version']),
                              ('iverilog', ['iverilog', '-V']), ('vvp', ['vvp', '-V'])]:
            relative_log = str((folder / 'tools' / (name+'.log')).relative_to(runner.directory.resolve()))
            tool = runner.command(command, relative_log, 15);result['tools'][name] = tool
            if tool['status'] != 'PASS' or not tool.get('executable'):
                raise ValueError('Required normalization qualification tool unavailable: '+name)
            binary = Path(tool['executable']).resolve();inputs[str(binary)] = sha256(binary)
            tool['version'] = Path(tool['log']).read_text().strip()
        automation = folder / 'automation/native_preparation.py';automation.parent.mkdir()
        automation.write_bytes(Path(__file__).read_bytes());inputs[str(automation)] = sha256(automation)
        diagnostics_code = folder / 'automation/proof_diagnostics.py'
        diagnostics_code.write_bytes(Path(__file__).with_name('proof_diagnostics.py').read_bytes())
        inputs[str(diagnostics_code)] = sha256(diagnostics_code)
        if outputs is not None:
            plan = folder / 'diagnostic_plan.json'
            save_json(plan, {'schema_version': 1, 'required_outputs': runner.config.proof_context['comparison']['outputs'],
                'requested_outputs': outputs, 'depth': runner.config.depth, 'per_command_timeout_seconds': runner.config.timeout_seconds,
                'assumptions': assumption_record(_miter(ports, runner.config.proof_context)), 'affects_parent_acceptance': False})
            inputs[str(plan)] = sha256(plan)
        if converter is not None:
            if set(converter) != {'path', 'sha256'}:raise ValueError('Explicit converter path/SHA required')
            inputs[str(Path(converter['path']).resolve())] = converter['sha256']
        _unchanged(inputs)
        first = folder / 'qualification_binding.json';save_json(first, inputs)
        result['qualification_binding'] = {'path': str(first), 'sha256': sha256(first)}
        result['cover'] = _bridge_formal(runner, prepared, target, ports, 'cover', folder / 'cover')
        result['proof'] = _bridge_formal(runner, prepared, target, ports, 'prove', folder / 'proof')
        proof = result['proof'];replays = []
        if proof['status'] == 'FAIL':
            replays.append(replay_normalization(runner, snapshot, target, ports, proof['counterexamples'][0], folder / 'failure_replay', converter=converter))
            result['counterexample_replay'] = replays[-1]
            status = 'FAIL' if replays[-1]['status'] == 'PASS' else 'UNKNOWN'
        else:
            for i, trace in enumerate(result['cover'].get('cover_traces', [])):
                replays.append(replay_normalization(runner, snapshot, target, ports, trace, folder / ('cover_replay_' + str(i)), converter=converter, require_mismatch=False))
            result['cover_replays'] = replays
            status = proof['status']
            if status == 'PASS' and (result['cover']['status'] != 'PASS' or not replays or any(r['status'] != 'PASS' for r in replays)):
                incomplete = [result['cover']['status'], *[r['status'] for r in replays]]
                status = 'ERROR' if 'ERROR' in incomplete else 'TIMEOUT' if 'TIMEOUT' in incomplete else 'UNKNOWN'
        if info['literal_unknown_outputs'] and status in {'PASS', 'FAIL'}:
            status = 'UNKNOWN'
        result['normalization_equivalence'] = {'status': status, 'scope': 'Processed source RTL versus supplied native model under the explicit F4-B contract; not reference/candidate RTL equivalence'}
        result['status'] = status
        if outputs is not None:
            result['output_diagnostics'] = _diagnose_outputs(runner, prepared, snapshot, target, ports,
                                                            outputs, folder / 'output_diagnostics', converter)
        result['origin_binding'] = verify_preparation(prepared)
        _unchanged({**inputs, str(first): result['qualification_binding']['sha256']})
        if result['origin_binding']['status'] != 'PASS' or not snapshot.unchanged(runner.directory):
            raise ValueError('Source/model binding changed during qualification')
    except (OSError, ValueError, KeyError, TypeError) as error:
        result.update(status='ERROR', reason=f'{type(error).__name__}: {error}')
    if created:
        save_json(folder / 'qualification_result.json', result)
    return result

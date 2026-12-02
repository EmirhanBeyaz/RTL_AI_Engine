"""Real native-JSON/global-FF proofs, original RTL replay and fail-closed inputs."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.execution import save_json, sha256
from rtl_engine.native_formal import inspect_native_model, verify_native_binding
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.sequential_runner import build_miter, replay_counterexample
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.state_boundary import boundary_miter


def global_model(initial='0'):
    return {'modules': {'dut': {'attributes': {}, 'ports': {
        'a': {'direction': 'input', 'bits': [2]}, 'q': {'direction': 'output', 'bits': [3]}},
        'netnames': {'q': {'hide_name': 0, 'bits': [3], 'attributes': {'init': initial}}},
        'cells': {'state': {'type': '$ff', 'parameters': {'WIDTH': '1'}, 'attributes': {},
            'port_directions': {'D': 'input', 'Q': 'output'}, 'connections': {'D': [2], 'Q': [3]}}}}}}


def write_model(path, data):
    save_json(path, data)
    return {'path': str(path), 'sha256': sha256(path), 'top': 'dut'}


@pytest.mark.parametrize('fault', ['sha', 'top', 'blackbox', 'hierarchy', 'memory', 'process', 'formal', 'width', 'input_init', 'conflicting_init', 'unknown_cell', 'port_alias'])
def test_native_input_validation_rejects_hidden_constraints_and_stale_models(tmp_path, fault):
    model = global_model()
    module = model['modules']['dut']
    if fault == 'blackbox': module['attributes']['blackbox'] = '1'
    elif fault == 'hierarchy': model['modules']['other'] = deepcopy(module)
    elif fault == 'memory': module['memories'] = {'ram': {}}
    elif fault == 'process': module['processes'] = {'process': {}}
    elif fault == 'formal': module['cells']['state']['type'] = '$assume'
    elif fault == 'unknown_cell': module['cells']['state']['type'] = '$future_ff'
    elif fault == 'width': module['cells']['state']['parameters']['WIDTH'] = '10'
    elif fault == 'input_init': module['netnames']['input_init'] = {'bits': [2], 'attributes': {'init': '0'}}
    elif fault == 'conflicting_init': module['netnames']['other_q'] = {'bits': [3], 'attributes': {'init': '1'}}
    elif fault == 'port_alias': module['ports']['q']['bits'] = [4]
    spec = write_model(tmp_path / 'model.json', model)
    if fault == 'sha': spec['sha256'] = '0' * 64
    if fault == 'top': spec['top'] = 'dut; delete *'
    with pytest.raises(ValueError): inspect_native_model(spec['path'], spec['sha256'], spec['top'])


def test_native_initial_values_are_preserved_without_zero_filling(tmp_path):
    spec = write_model(tmp_path / 'model.json', global_model('x'))
    info = inspect_native_model(spec['path'], spec['sha256'], spec['top'])
    assert info['state_cells'] == info['state_bits'] == info['initialized_bits'] == 1
    assert info['initial_values'] == {'3': 'x'}


@pytest.fixture(scope='module')
def native_real(tmp_path_factory):
    if not all(shutil.which(t, path=tool_environment()['PATH']) for t in ('yosys', 'sby', 'bitwuzla', 'iverilog', 'vvp')):
        pytest.skip('Real native JSON tools unavailable')
    root = tmp_path_factory.mktemp('native_formal')
    config = load_sequential_config(PROJECT / 'configs/asynchronous_counter_validation.json')
    runner = EDARunner(config, root)
    sources = {'reference': config.reference, **{c.name: c.source_set for c in config.candidates}}
    snapshots, specs = {}, {}
    for name, sourceset in sources.items():
        snapshot = create_snapshot(sourceset, root, name)
        snapshots[name] = snapshot
        folder = root / 'models' / name
        folder.mkdir(parents=True)
        rel = str(folder.relative_to(root))
        ys = folder / 'normalize.ys'
        ys.write_text(runner.read_source(snapshot) + f'hierarchy -check -top {config.top}\nproc\nflatten -noscopeinfo\nopt_clean\nclk2fflogic\nopt_clean\ncheck -assert\nwrite_json {rel}/native.json\n')
        result = runner.command(['yosys', '-Q', '-T', '-s', rel + '/normalize.ys'], rel + '/normalize.log')
        assert result['status'] == 'PASS', result
        path = folder / 'native.json'
        specs[name] = {'path': str(path), 'sha256': sha256(path), 'top': config.top}
    proofs = {}
    for candidate in config.candidates:
        models = {'gold': specs['reference'], 'gate': specs[candidate.name]}
        prove = runner.verify_native_models(models, 'prove', relative='proofs/' + candidate.name, miter_builder=build_miter)
        assert prove['status'] == candidate.expected_equivalence, prove
        proofs[candidate.name] = prove
    positive = config.candidates[0].name
    cover = runner.verify_native_models({'gold': specs['reference'], 'gate': specs[positive]}, 'cover',
        relative='cover', miter_builder=build_miter)
    assert cover['status'] == 'PASS', cover
    negative = config.candidates[1].name
    (root / 'replay').mkdir()
    ports = proofs[negative]['models']['gold']['ports']
    replay = replay_counterexample(runner, negative, snapshots, ports, proofs[negative], relative='replay', capture_inputs=True)
    assert replay['status'] == 'PASS', replay
    return {'runner': runner, 'specs': specs, 'proofs': proofs, 'cover': cover, 'replay': replay,
            'snapshots': snapshots, 'positive': positive, 'negative': negative}


def test_native_global_clock_ff_model_has_real_base_induction_and_cover(native_real):
    result = native_real['proofs'][native_real['positive']]
    assert result['basecase_passed'] and result['induction_passed']
    assert result['models']['gold']['state_bits'] > 0 and result['models']['gold']['initialized_bits'] > 0
    assert result['artifact_binding']['status'] == 'PASS' and verify_native_binding(result)['status'] == 'PASS'
    assert len(native_real['cover']['cover_traces']) == 2
    script = (Path(result['cwd']) / result['command'][3]).read_text()
    assert 'read_json gold.json' in script and 'read_verilog -formal -sv miter.sv' in script
    assert 'read_verilog -formal -sv gold.v' not in script


def test_native_fail_is_reachable_in_original_rtl_only_after_independent_replay(native_real):
    result = native_real['proofs'][native_real['negative']]
    assert result['status'] == 'FAIL' and result['counterexamples']
    assert result['source_equivalence']['status'] == 'NOT_RUN' and not result['optimization_success']
    replay = native_real['replay']
    assert not replay['internal_state_forced'] and any(not m['clock_edge'] for m in replay['mismatches'])
    assert all(s.unchanged(native_real['runner'].directory) for s in native_real['snapshots'].values())


def test_existing_proof_directory_is_never_overwritten(native_real):
    runner = native_real['runner'];name = native_real['positive']
    result_path = runner.directory / 'proofs' / name / 'native_result.json'
    first = sha256(result_path)
    result = runner.verify_native_models({'gold': native_real['specs']['reference'], 'gate': native_real['specs'][name]},
        'prove', relative='proofs/' + name, miter_builder=build_miter)
    assert result['status'] == 'ERROR' and sha256(result_path) == first


def test_native_copy_hash_replacement_cannot_override_the_first_source_hash(native_real, tmp_path):
    result = deepcopy(native_real['proofs'][native_real['positive']])
    copied, source = next(iter(result['native_copy_sources'].items()))
    # Use a new copy of the ledger and input to keep the real proof immutable.
    bad = tmp_path / 'native_copy.json';bad.write_text('modified')
    result['expected_input_sha256'].pop(copied)
    result['expected_input_sha256'][str(bad)] = sha256(bad)
    result['native_copy_sources'].pop(copied)
    result['native_copy_sources'][str(bad)] = source
    assert verify_native_binding(result)['status'] == 'ERROR'


def test_native_actual_timeout_is_not_a_functional_failure(native_real, tmp_path):
    config = SimpleNamespace(**{**vars(native_real['runner'].config), 'timeout_seconds': .001})
    runner = EDARunner(config, tmp_path)
    result = runner.verify_native_models({'gold': native_real['specs']['reference'], 'gate': native_real['specs'][native_real['positive']]},
        'prove', relative='timeout', miter_builder=build_miter)
    assert result['status'] == 'TIMEOUT' and result['source_equivalence']['status'] == 'NOT_RUN'


def test_native_actual_missing_sby_is_error(native_real, tmp_path):
    runner = EDARunner(native_real['runner'].config, tmp_path, env={'PATH': '/nonexistent'})
    result = runner.verify_native_models({'gold': native_real['specs']['reference'], 'gate': native_real['specs'][native_real['positive']]},
        'prove', relative='missing', miter_builder=build_miter)
    assert result['status'] == 'ERROR'


def test_native_output_directory_cannot_escape_the_run(tmp_path):
    runner = EDARunner(SimpleNamespace(), tmp_path / 'run')
    result = runner.verify_native_models({}, 'prove', relative='../outside', miter_builder=build_miter)
    assert result['status'] == 'ERROR' and not (tmp_path / 'outside').exists()


def test_native_global_ff_initialization_difference_is_observed(tmp_path):
    if not all(shutil.which(t, path=tool_environment()['PATH']) for t in ('yosys', 'sby', 'bitwuzla')):
        pytest.skip('Real native tools unavailable')
    a = write_model(tmp_path / 'zero.json', global_model('0'))
    b = write_model(tmp_path / 'one.json', global_model('1'))
    runner = EDARunner(SimpleNamespace(proof_context={'reset': {'kind': 'synchronous'}}, depth=2, timeout_seconds=15), tmp_path)
    result = runner.verify_native_models({'gold': a, 'gate': b}, 'prove', relative='initial', miter_builder=boundary_miter)
    assert result['status'] == 'FAIL' and result['source_equivalence']['status'] == 'NOT_RUN'
    copied = json.loads((tmp_path / 'initial/prove/src/gate.json').read_text())
    assert copied['modules']['dut']['netnames']['q']['attributes']['init'] == '1'


def test_native_literal_unknown_output_cannot_pass_or_disprove_rtl(tmp_path):
    if not all(shutil.which(t, path=tool_environment()['PATH']) for t in ('yosys', 'sby', 'bitwuzla')):
        pytest.skip('Real native tools unavailable')
    model = global_model();module = model['modules']['dut']
    module['cells'] = {};module['netnames'] = {};module['ports']['q']['bits'] = ['x']
    spec = write_model(tmp_path / 'unknown.json', model)
    runner = EDARunner(SimpleNamespace(proof_context={'reset': {'kind': 'synchronous'}}, depth=2, timeout_seconds=15), tmp_path)
    result = runner.verify_native_models({'gold': spec, 'gate': spec}, 'prove', relative='unknown', miter_builder=boundary_miter)
    assert result['status'] == 'UNKNOWN' and result['raw_formal_status'] in {'PASS', 'FAIL'}


def test_native_cover_pass_cannot_satisfy_a_missing_named_goal(native_real, tmp_path):
    runner = EDARunner(native_real['runner'].config, tmp_path)
    result = runner.verify_native_models({'gold': native_real['specs']['reference'], 'gate': native_real['specs'][native_real['positive']]},
        'cover', relative='cover', miter_builder=build_miter, cover_names=['missing_goal'])
    assert result['status'] == 'ERROR' and result['raw_formal_status'] == 'PASS'


def test_native_first_ledger_is_written_before_timed_out_sby(native_real, tmp_path):
    config = SimpleNamespace(**{**vars(native_real['runner'].config), 'timeout_seconds': .001})
    runner = EDARunner(config, tmp_path)
    result = runner.verify_native_models({'gold': native_real['specs']['reference'], 'gate': native_real['specs'][native_real['positive']]},
        'prove', relative='timed', miter_builder=build_miter)
    assert result['status'] == 'TIMEOUT'
    ledger = Path(result['input_binding']['path'])
    assert sha256(ledger) == result['input_binding']['sha256']
    first = json.loads(ledger.read_text())
    assert len(first['native_copy_sources']) == 3


def test_native_stale_source_is_error_before_prover_invocation(native_real, tmp_path):
    spec = {**native_real['specs']['reference'], 'sha256': '0' * 64}
    runner = EDARunner(native_real['runner'].config, tmp_path)
    result = runner.verify_native_models({'gold': spec, 'gate': native_real['specs'][native_real['positive']]},
        'prove', relative='stale', miter_builder=build_miter)
    assert result['status'] == 'ERROR' and not list((tmp_path / 'stale').glob('*.command.json'))


def test_legacy_verilog_roundtrip_cannot_load_the_same_global_ff(native_real, tmp_path):
    runner = EDARunner(native_real['runner'].config, tmp_path)
    script = tmp_path / 'roundtrip.ys'
    spec = native_real['specs']['reference']
    script.write_text('read_json '+spec['path']+'\nwrite_verilog -noattr global.v\ndesign -reset\n'
                      'read_verilog -formal -sv global.v\nhierarchy -check -top '+spec['top']+'\n')
    result = runner.command(['yosys', '-Q', '-T', '-s', 'roundtrip.ys'], 'roundtrip.log')
    assert result['status'] == 'ERROR' and '$ff' in Path(result['log']).read_text()

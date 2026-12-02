"""Real CG-B safety, cover replay and source/reset/clock-boundary controls."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import re
import shutil

import pytest

from rtl_engine.eda_runner import PROJECT, EDARunner, tool_environment
from rtl_engine.execution import sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.sequential_contract import validate_design
from rtl_engine.sequential_results import trace_samples
from rtl_engine.sequential_runner import evaluate_sequential, run_formal, replay_counterexample
from rtl_engine.source_snapshot import SourceSnapshot
from scripts.cv32e40p_sleep_profile import COVERS, OUTPUTS, build_sleep_miter, load_profile, SleepAdapter
from scripts.run_cv32e40p_sleep import run_pilot


CONFIG = PROJECT / 'configs/cv32e40p_sleep_pilot.json'


@pytest.fixture(scope='module')
def real_result(tmp_path_factory):
    env = tool_environment()
    if not all(shutil.which(t, path=env['PATH']) for t in ('yosys', 'verilator', 'sby', 'bitwuzla', 'iverilog', 'vvp')):
        pytest.skip('Real sleep/gate proof and replay tools unavailable')
    folder = tmp_path_factory.mktemp('sleep_real')
    pilot = run_pilot(folder / 'pilot', folder / 'db.sqlite3', experiment_root=folder / 'runs', env=env)
    assert 'result_path' in pilot['stages']['sleep'], pilot
    result = json.loads(Path(pilot['stages']['sleep']['result_path']).read_text())
    return pilot, result


def test_real_sleep_composition_pass_and_provenance(real_result):
    pilot, result = real_result
    assert pilot['status'] == 'PASS_WITH_WARNINGS', (pilot, result.get('reason'))
    assert pilot['gates']['CG-B']['status'] == 'PASS'
    assert all(pilot['gates'][n]['status'] == 'NOT_RUN' for n in ('CG-C', 'CG-D', 'CG-E'))
    assert pilot['stages']['source_before']['verified_files'] == pilot['stages']['source_after']['verified_files'] == 341
    assert pilot['stages']['gate_dependency']['status'] == 'PASS_WITH_WARNINGS'
    assert pilot['generic_model_binding']['status'] == 'PASS'
    assert result['status'] == 'PASS' and result['kind'] == 'gated_control_event_equivalence' and result['schema_version'] == 1
    assert result['best'] is None and result['comparison_key'] is None and not result['optimization_success']
    positive = result['trials'][1]
    assert positive['equivalence']['status'] == 'PASS'
    assert positive['equivalence']['basecase_passed'] and positive['equivalence']['induction_passed']
    assert result['trials'][0]['analysis']['state_bits_by_type'] == {'$adff': 2, '$dlatch': 1}
    assert positive['analysis']['state_bits'] == 3
    assert all(t['synthesis']['status'] == 'NOT_RUN' for t in result['trials'])
    assert result['proof_inputs_unchanged'] and result['sources_unchanged']
    assert all(sha256(Path(p)) == h for p, h in result['proof_input_sha256'].items())
    assert result['validation_adapter']['slang_plugin_sha256'] == result['tools']['slang']['plugin_sha256']


def test_all_required_cover_traces_replay_original_full_sources(real_result):
    _, result = real_result
    positive = result['trials'][1]
    assert set(positive['reachability']['reached_covers']) == set(COVERS)
    assert positive['cover_replays'] and len(positive['cover_replays']) == len(positive['reachability']['cover_traces'])
    for replay in positive['cover_replays']:
        assert replay['status'] == 'PASS' and replay['evidence_kind'] == 'cover_replay'
        assert not replay['internal_state_forced'] and not replay['mismatches']
        assert all(row['rtl_outputs'] == row['formal_outputs'] for row in replay['samples'] if row['step'] >= 8)


def test_async_reset_after_two_stopped_cycles_and_high_pulse_are_both_reachable(real_result):
    _, result = real_result
    replays = result['trials'][1]['cover_replays']
    stopped_reset = high_reset = scan_sleep = False
    for replay in replays:
        rows = replay['samples']
        for index, row in enumerate(rows[8:], start=8):
            previous = rows[index-1]
            outputs = row['rtl_outputs']['reference']
            before = previous['rtl_outputs']['reference']
            if index % 4 == 3 and row['inputs']['rst_n'] == 0 and previous['inputs']['rst_n'] == 1:
                assert outputs['fetch_enable_o'] == outputs['core_sleep_o'] == 0
                if before['fetch_enable_o'] and before['core_sleep_o'] and not before['clk_gated_o'] and not outputs['clk_gated_o']:
                    if index >= 16 and all(r['rtl_outputs']['reference']['clk_gated_o'] == 0 for r in rows[index-8:index]):
                        stopped_reset = True
                if before['clk_gated_o'] and outputs['clk_gated_o']:
                    high_reset = True
            if row['inputs']['rst_n'] and row['inputs']['scan_cg_en_i'] and outputs['core_sleep_o'] and outputs['clk_gated_o']:
                scan_sleep = True
    assert stopped_reset and high_reset and scan_sleep


@pytest.mark.parametrize('index', [2, 3, 4])
def test_real_faults_are_reachable_and_replay_confirmed(real_result, index):
    _, result = real_result
    trial = result['trials'][index]
    assert trial['equivalence']['status'] == 'FAIL' and trial['equivalence']['rtl_counterexample_confirmed']
    replay = trial['counterexample_replay']
    assert replay['status'] == 'PASS' and replay['mismatches'] and not replay['internal_state_forced']
    for mismatch in replay['mismatches']:
        row = replay['samples'][mismatch['step']]
        assert row['formal_outputs'] == row['rtl_outputs']
        assert row['rtl_outputs']['reference'] != row['rtl_outputs']['candidate']
    if index == 2:
        assert trial['analysis']['state_bits_by_type'] == {'$dff': 2, '$dlatch': 1}
        diagnostic = replay['reset_stopped_diagnostic']
        assert diagnostic['status'] == 'PASS' and diagnostic['proof']['status'] == 'FAIL'
        d = diagnostic['replay']
        assert d['status'] == 'PASS'
        match = next(m for m in d['mismatches'] if m['phase'] == 3 and not m['clock_edge']
                     and not d['samples'][m['step']]['rtl_outputs']['reference']['clk_gated_o']
                     and not d['samples'][m['step']]['rtl_outputs']['candidate']['clk_gated_o'])
        assert all(r['rtl_outputs']['reference']['clk_gated_o'] == 0 for r in d['samples'][match['step']-8:match['step']])


def test_internal_enable_is_not_assumed_and_single_clock_api_remains_strict(real_result):
    _, result = real_result
    directory = Path(result['run_directory'])
    miter = (directory / 'trials/generic_gate/miter.sv').read_text()
    assumptions = [line for line in miter.splitlines() if 'assume(' in line]
    assert not any('clock_en)' in line or 'core_busy_q' in line or '__seq_gold' in line for line in assumptions)
    config, _, _ = load_profile(CONFIG)
    design = json.loads((directory / 'trials/reference/design.json').read_text())
    with pytest.raises(ValueError):
        validate_design(design, config.top, config.proof_context)
    recipe = (directory / 'trials/generic_gate/prove/model/design_prep.ys').read_text()
    assert 'clk2fflogic' in recipe and 'async2sync' not in recipe


def test_every_diagnostic_is_retained_with_trial_source_pins(real_result):
    _, result = real_result
    for t in result['trials']:
        lint = t['lint']
        assert lint['status'] == 'PASS_WITH_WARNINGS' and not lint['lint_clean'] and not lint['unaccepted_warnings']
        assert lint['warnings_by_type']['UNUSEDPARAM'] == 155 and lint['warnings_by_type']['UNUSEDSIGNAL'] == 5
    assert result['trials'][0]['lint']['warnings_by_type']['COMBDLY'] == 1


def relocated_manifests(tmp_path):
    pilot = json.loads(CONFIG.read_text())
    inner = json.loads((CONFIG.parent / pilot['model_manifest']).read_text())
    for source in [inner['reference'], *[c['source_set'] for c in inner['candidates']]]:
        source['root'] = str(PROJECT)
    pilot['model_manifest'] = 'model.json'
    inner_path, pilot_path = tmp_path / 'model.json', tmp_path / 'pilot.json'
    inner_path.write_text(json.dumps(inner))
    pilot_path.write_text(json.dumps(pilot))
    return pilot, inner, pilot_path, inner_path


@pytest.mark.parametrize('change', ['cluster', 'reset', 'constants', 'outputs', 'waiver_sha', 'waiver_code', 'waiver_count', 'waveform'])
def test_manifest_cannot_weaken_scope_or_warning_boundaries(tmp_path, change):
    pilot, inner, pilot_path, inner_path = relocated_manifests(tmp_path)
    if change == 'cluster': inner['parameters']['COREV_CLUSTER'] = 1
    elif change == 'reset': inner['proof_context']['reset']['kind'] = 'synchronous'
    elif change == 'constants': inner['proof_context']['environment']['constant_inputs']['wake_from_sleep_i'] = 1
    elif change == 'outputs': inner['proof_context']['comparison']['outputs'] = ['fetch_enable_o']
    elif change == 'waveform': inner['proof_context']['timing']['clock_pattern'] = [0, 1]
    elif change == 'waiver_sha': pilot['lint_acceptance'][0]['source_sha256'] = '0' * 64
    elif change == 'waiver_code': pilot['lint_acceptance'][0]['code'] = 'WIDTH'
    else: pilot['lint_acceptance'][0]['max_count'] = 156
    inner_path.write_text(json.dumps(inner)); pilot_path.write_text(json.dumps(pilot))
    with pytest.raises(ValueError): load_profile(pilot_path)


@pytest.mark.parametrize('change', ['derived_ff_clock', 'wrong_latch_phase', 'initialized'])
def test_preparation_rejects_unsupported_clock_or_initial_state(real_result, change):
    _, result = real_result
    design = json.loads((Path(result['run_directory']) / 'trials/reference/design.json').read_text())
    m = design['modules'][result['top']]
    if change == 'initialized': next(iter(m['netnames'].values())).setdefault('attributes', {})['init'] = '0'
    else:
        target = next(c for c in m['cells'].values() if c['type'] == ('$adff' if change == 'derived_ff_clock' else '$dlatch'))
        if change == 'derived_ff_clock': target['connections']['CLK'] = m['ports']['clk_gated_o']['bits']
        else: target['parameters']['EN_POLARITY'] = '1'
    with pytest.raises(ValueError): SleepAdapter.validate_design(design, result['top'], reference=True)


@pytest.mark.parametrize('change', ['missing_input', 'unknown_input'])
def test_witness_requires_all_real_primary_inputs(real_result, tmp_path, change):
    _, result = real_result
    config, _, _ = load_profile(CONFIG)
    trial = result['trials'][2]
    text = Path(trial['equivalence']['counterexamples'][0]).read_text()
    scope, code = [], None
    for line in text.splitlines():
        words = line.split()
        if line.startswith('$scope'): scope.append(words[2])
        elif line.startswith('$upscope'): scope.pop()
        elif line.startswith('$var') and scope == ['rtl_engine_seq_miter'] and words[4] == 'wake_from_sleep_i': code = words[3]
    assert code
    if change == 'missing_input': text = text.replace(' wake_from_sleep_i $end', ' missing_wake $end')
    else: text = re.sub(r'(?m)^b[01] ' + re.escape(code) + '$', 'bx ' + code, text, count=1)
    path = tmp_path / 'invalid.vcd'; path.write_text(text)
    with pytest.raises(ValueError): trace_samples(path, trial['analysis']['ports'], config.proof_context)


def test_missing_real_tools_remain_error_without_formal_success(tmp_path):
    config, adapter, _ = load_profile(CONFIG)
    result = evaluate_sequential(config, ExperimentStore(tmp_path / 'db.sqlite3'), tmp_path / 'runs',
                                 env={**tool_environment(), 'PATH': str(tmp_path)}, adapter=adapter)
    assert result['status'] == 'ERROR'
    assert all(t['equivalence']['status'] == 'SKIPPED' for t in result['trials'])


def native_runner(tmp_path, real_result, timeout=60):
    _, result = real_result
    config, _, _ = load_profile(CONFIG)
    for role, name in [('gold', 'reference'), ('gate', 'generic_gate')]:
        folder = tmp_path / 'trials' / name
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(result['run_directory']) / 'trials' / name / (role + '.v'), folder / (role + '.v'))
    return EDARunner(replace(config, timeout_seconds=timeout), tmp_path), result['trials'][0]['analysis']['ports']


def test_actual_native_timeout_remains_timeout(tmp_path, real_result):
    runner, ports = native_runner(tmp_path, real_result, timeout=0.001)
    result = run_formal(runner, 'generic_gate', ports, 'prove', miter_builder=build_sleep_miter)
    assert result['status'] == 'TIMEOUT'


def test_native_proof_cannot_hide_changed_staged_input(tmp_path, real_result, monkeypatch):
    runner, ports = native_runner(tmp_path, real_result)
    command = runner.command
    def tamper(*args, **kwargs):
        result = command(*args, **kwargs)
        path = tmp_path / 'trials/generic_gate/prove/src/gold.v'
        with path.open('a') as stream: stream.write('\n')
        return result
    monkeypatch.setattr(runner, 'command', tamper)
    result = run_formal(runner, 'generic_gate', ports, 'prove', miter_builder=build_sleep_miter)
    assert result['status'] == 'ERROR' and result['raw_formal_status'] == 'PASS'
    assert result['artifact_binding']['status'] == 'ERROR'


def test_missing_named_cover_is_error_even_if_native_cover_passes(tmp_path, real_result):
    runner, ports = native_runner(tmp_path, real_result)
    result = run_formal(runner, 'generic_gate', ports, 'cover', miter_builder=build_sleep_miter, cover_names=['unreported_target'])
    assert result['sby_status'] == 'PASS' and result['status'] == 'ERROR'


def test_stale_lock_blocks_before_gate_or_sleep_proof(tmp_path):
    lock = json.loads((PROJECT / 'configs/cv32e40p_source.lock.json').read_text())
    lock['commit'] = '0' * 40
    path = tmp_path / 'stale.lock.json'; path.write_text(json.dumps(lock))
    result = run_pilot(tmp_path / 'pilot', tmp_path / 'db.sqlite3', experiment_root=tmp_path / 'runs', lock_path=path)
    assert result['status'] == 'ERROR' and result['stages']['gate_dependency']['status'] == result['stages']['sleep']['status'] == 'SKIPPED'
    assert not (tmp_path / 'db.sqlite3').exists()


def test_native_replay_binary_cannot_change_after_execution(real_result, tmp_path, monkeypatch):
    _, result = real_result
    config, _, _ = load_profile(CONFIG)
    source_dir = Path(result['run_directory'])
    shutil.copytree(source_dir / 'inputs', tmp_path / 'inputs')
    name = 'synchronous_reset'
    configs = {'reference': config.reference, **{c.name: c.source_set for c in config.candidates}}
    snapshots = {n: SourceSnapshot(info['prefix'], configs[n], info['file_sha256'], info['digest'])
                 for n, info in result['source_sets'].items()}
    (tmp_path / 'trials' / name).mkdir(parents=True)
    runner = EDARunner(config, tmp_path)
    command = runner.command
    def tamper(arguments, *args, **kwargs):
        response = command(arguments, *args, **kwargs)
        if arguments[0] == 'vvp':
            with (tmp_path / arguments[1]).open('a') as f: f.write('\n')
        return response
    monkeypatch.setattr(runner, 'command', tamper)
    trial = result['trials'][2]
    replay = replay_counterexample(runner, name, snapshots, trial['analysis']['ports'], trial['equivalence'], capture_inputs=True)
    assert replay['status'] == 'ERROR' and 'inputs changed' in replay['reason']

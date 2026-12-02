"""State-boundary scope, rejection rules and real core proof controls."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.execution import sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.state_boundary import build_state_boundary, boundary_miter, DATA_PORT, STATE_PORT, OBSERVED_STATE
from rtl_engine.postmap_verification import port_signature
from rtl_engine.sequential_runner import run_formal
from scripts.run_cv32e40p_state_boundary import run_state_boundary, classify_bounded, check_ledger, export, replay_local


def tiny(kind='$dlatch'):
    controls = {'EN': [2]} if kind == '$dlatch' else {'CLK': [2], 'ARST': [3]}
    parameters = {'WIDTH': '1', 'EN_POLARITY': '0'} if kind == '$dlatch' else {'WIDTH': '1', 'CLK_POLARITY': '1', 'ARST_POLARITY': '0', 'ARST_VALUE': '0'}
    return {'modules': {'dut': {'attributes': {},
        'ports': {'clk': {'direction': 'input', 'bits': [2]}, 'rst': {'direction': 'input', 'bits': [3]},
                  'd': {'direction': 'input', 'bits': [4]}, 'q': {'direction': 'output', 'bits': [5]}},
        'netnames': {'q_original': {'hide_name': 0, 'bits': [5], 'attributes': {}}},
        'cells': {'register': {'type': kind, 'parameters': parameters, 'attributes': {},
                  'port_directions': {'D': 'input', 'Q': 'output', **{p: 'input' for p in controls}},
                  'connections': {'D': [4], 'Q': [5], **controls}}}}}}


def test_projection_preserves_native_state_and_records_the_shared_q_premise():
    source = tiny()
    before = deepcopy(source)
    result = build_state_boundary(source, deepcopy(source), 'dut')
    assert source == before
    assert result['state_bits'] == result['data_bits'] == result['control_bits'] == 1
    assert result['observed'][0]['modules']['dut']['cells'] == source['modules']['dut']['cells']
    assert result['observed'][0]['modules']['dut']['ports'][OBSERVED_STATE]['bits'] == [5]
    cut = result['cuts'][0]['modules']['dut']
    assert cut['ports'][STATE_PORT]['bits'] == [5]
    guard = next(iter(cut['cells'].values()))
    assert guard['type'] == '$mux' and guard['connections']['A'] == [4] and guard['connections']['B'] == ['0']
    assert result['cells'][0]['data_guard'] == 'transparent_enable_only'
    assert result['mapping'][0]['common_named_aliases'] == [['q_original', 0]]


@pytest.mark.parametrize('fault', ['polarity', 'reset_value', 'width', 'missing_alias', 'init', 'memory', 'unknown_state', 'input_q', 'duplicate_q', 'reserved'])
def test_unsupported_state_or_ambiguous_correspondence_fails_closed(fault):
    a = tiny('$adff')
    b = deepcopy(a)
    m = b['modules']['dut']
    c = m['cells']['register']
    if fault == 'polarity': c['parameters']['ARST_POLARITY'] = '1'
    elif fault == 'reset_value': c['parameters']['ARST_VALUE'] = '1'
    elif fault == 'width': c['parameters']['WIDTH'] = '10'
    elif fault == 'missing_alias': m['netnames'] = {'different_q': m['netnames']['q_original']}
    elif fault == 'init': m['netnames']['q_original']['attributes']['init'] = '0'
    elif fault == 'memory': m['memories'] = {'ram': {}}
    elif fault == 'unknown_state': c['type'] = '$future_ff'
    elif fault == 'input_q': m['ports']['d']['bits'] = [5]
    elif fault == 'duplicate_q': m['cells']['other_register'] = deepcopy(c)
    elif fault == 'reserved': m['netnames']['boundary_conflict'] = {'bits': [7]}
    with pytest.raises(ValueError): build_state_boundary(a, b, 'dut')


def test_conditional_miter_has_no_sequential_state_or_hidden_assumptions():
    ports = {'i': {'direction': 'input', 'width': 1}, STATE_PORT: {'direction': 'input', 'width': 2},
             DATA_PORT: {'direction': 'output', 'width': 2}}
    text = boundary_miter(ports, {})
    assert 'assume' not in text and '$global_clock' not in text and 'reg ' not in text
    assert text.count('.boundary_state_i(boundary_state_i)') == 2
    assert 'assert(__seq_gold_boundary_data_o == __seq_gate_boundary_data_o)' in text


def test_new_guard_wire_does_not_alias_an_unused_port_without_a_netname():
    a = tiny()
    a['modules']['dut']['ports']['unused'] = {'direction': 'input', 'bits': [6]}
    result = build_state_boundary(a, deepcopy(a), 'dut')
    projected = result['cuts'][0]['modules']['dut']
    assert projected['ports'][DATA_PORT]['bits'] == [7]
    assert projected['ports']['unused']['bits'] == [6]


@pytest.mark.parametrize('native,code,steps,ending,expected', [
    ('PASS', 0, [0, 1, 2], 'Status: passed', 'PASS'),
    ('PASS', 0, [0, 1], 'Status: passed', 'UNKNOWN'),
    ('PASS', 0, [0, 1, 2], '', 'UNKNOWN'),
    ('FAIL', 2, [0, 1, 2], 'Status: failed', 'UNKNOWN'),
    ('ERROR', 16, [], '', 'ERROR'),
    ('PASS', None, [0, 1, 2], 'Status: passed', 'ERROR'),
])
def test_bounded_acceptance_never_claims_induction(tmp_path, native, code, steps, ending, expected):
    (tmp_path / 'engine_0').mkdir()
    (tmp_path / 'status').write_text(native)
    (tmp_path / 'engine_0/logfile.txt').write_text('\n'.join(f'Checking assertions in step {i}..' for i in steps) + '\n' + ending)
    result = classify_bounded(tmp_path, {'status': 'PASS', 'returncode': code}, 3)
    assert result['status'] == expected and result['unbounded'] is False


def test_first_input_tampering_is_rejected(tmp_path):
    path = tmp_path / 'input.json'
    path.write_text('first')
    first = {str(path): sha256(path)}
    path.write_text('second')
    with pytest.raises(ValueError): check_ledger(first)


@pytest.mark.parametrize('polarity', [0, 1])
def test_real_latch_care_masks_only_closed_data_and_detects_active_bug(tmp_path, polarity):
    if not all(shutil.which(t, path=tool_environment()['PATH']) for t in ('yosys', 'sby', 'bitwuzla', 'iverilog', 'vvp')):
        pytest.skip('Real latch proof tools unavailable')
    ref = tiny()
    ref['modules']['dut']['cells']['register']['parameters']['EN_POLARITY'] = str(polarity)
    closed = deepcopy(ref)
    m = closed['modules']['dut']
    m['cells']['closed_dontcare'] = {'type': '$mux', 'parameters': {'WIDTH': '1'}, 'attributes': {},
        'port_directions': {'A': 'input', 'B': 'input', 'S': 'input', 'Y': 'output'},
        'connections': {'A': ['x'] if polarity else [4], 'B': [4] if polarity else ['x'], 'S': [2], 'Y': [6]}}
    m['cells']['register']['connections']['D'] = [6]
    broken = deepcopy(ref)
    broken['modules']['dut']['cells']['active_bug'] = {'type': '$not',
        'parameters': {'A_SIGNED': '0', 'A_WIDTH': '1', 'Y_WIDTH': '1'}, 'attributes': {},
        'port_directions': {'A': 'input', 'Y': 'output'}, 'connections': {'A': [4], 'Y': [6]}}
    broken['modules']['dut']['cells']['register']['connections']['D'] = [6]
    config = SimpleNamespace(top='dut', parameters={}, timeout_seconds=15, depth=1, proof_context={'reset': {'kind': 'synchronous'}})
    runner = EDARunner(config, tmp_path)
    for name, candidate, expected in [('closed', closed, 'PASS'), ('active_bug', broken, 'FAIL')]:
        boundary = build_state_boundary(ref, candidate, 'dut')
        paths, _ = export(runner, boundary['cuts'], 'dut', 'models/' + name)
        ports = port_signature(boundary['cuts'][0]['modules']['dut'])
        (tmp_path / 'proofs' / name).mkdir(parents=True)
        proof = run_formal(runner, name, ports, 'prove', relative='proofs/' + name, gold_path=paths['gold'], gate_path=paths['gate'], miter_builder=boundary_miter, flatten=True)
        assert proof['status'] == expected, proof
        if expected == 'FAIL':
            replay = replay_local(runner, proof, ports, paths, 'replay/' + name)
            assert replay['status'] == 'PASS' and DATA_PORT in replay['mismatching_ports'], replay


@pytest.fixture(scope='module')
def real_boundary(tmp_path_factory):
    if not all(shutil.which(t, path=tool_environment()['PATH']) for t in ('yosys', 'sby', 'bitwuzla', 'iverilog', 'vvp')):
        pytest.skip('Real state-boundary tools unavailable')
    root = tmp_path_factory.mktemp('state_boundary')
    # Reuse only explicitly recorded native event evidence and recheck every
    # first input hash. Boundary proofs/replays are always freshly executed.
    latest = PROJECT / 'artifacts/platforms/cv32e40p_core_event/latest.json'
    dependency = json.loads(latest.read_text())['result_path'] if latest.is_file() else None
    db = root / 'experiments.sqlite3'
    result = run_state_boundary(root / 'runs', db, event_result=dependency)
    assert result['status'] == 'PASS', result.get('reason', result)
    return result, db


def test_real_core_all_boundary_bits_and_native_positive_proofs(real_boundary):
    result, _ = real_boundary
    metadata = json.loads((Path(result['directory']) / 'boundary.json').read_text())
    assert metadata['state_bits'] == metadata['data_bits'] == 2388
    assert len(metadata['cells']) == 176 and len(metadata['mapping']) == 2388
    for trial in result['trials'][:2]:
        native = trial['local_equivalence']
        assert native['status'] == 'PASS' and native['basecase_passed'] and native['induction_passed']
        assert native['artifact_binding']['status'] == 'PASS'
    assert sum(e['type'] == '$dlatch' and e['data_guard'] == 'transparent_enable_only' for e in metadata['cells']) == 1


def test_real_core_negative_cuts_are_not_reachable_core_failures(real_boundary):
    result, _ = real_boundary
    for trial in result['trials'][2:]:
        assert trial['local_equivalence']['status'] == 'FAIL'
        replay = trial['cut_replay']
        assert replay['status'] == 'PASS' and replay['cut_state_forced'] is True
        assert replay['original_rtl_replay'] is False and replay['core_reachability'] == 'NOT_RUN'
        assert trial['equivalence']['status'] == 'NOT_RUN' and not trial['eligible']
    assert result['reset_polarity_control']['observed_status'] == 'ERROR'


def test_real_reset_prefix_is_asserted_bounded_and_not_composed(real_boundary):
    result, db = real_boundary
    bounded = result['reset_prefix']
    assert bounded['status'] == 'PASS' and bounded['checked_steps'] == list(range(12))
    assert bounded['relation_assumed'] is False and bounded['state_and_control_asserted'] is True
    assert result['core_equivalence']['status'] == 'NOT_RUN' and result['inherited_core_status'] in {'PASS', 'TIMEOUT', 'UNKNOWN'}
    assert result['gates']['CG-C']['status'] == 'PARTIAL' and result['obligations']['unbounded_event_composition'] == 'NOT_RUN'
    assert result['obligations']['open_premises'] and not result['optimization_success']
    assert result['comparison_key'] is None and result['best'] is None
    stored = ExperimentStore(db).get(result['run_id'])
    assert stored['status'] == 'PASS' and stored['core_equivalence']['status'] == 'NOT_RUN'
    check_ledger(result['input_sha256'])


@pytest.mark.parametrize('damage', ['missing', 'unknown'])
def test_local_witness_never_fills_missing_or_unknown_cut_state(real_boundary, tmp_path, damage):
    result, _ = real_boundary
    trial = result['trials'][2]
    trace = Path(trial['local_equivalence']['counterexamples'][0])
    lines = trace.read_text().splitlines()
    header = next(line for line in lines if line.startswith('$var wire 2388 ') and line.split()[4] == STATE_PORT)
    code = header.split()[3]
    if damage == 'missing':
        lines.remove(header)
    else:
        index = next(i for i, line in enumerate(lines) if line.startswith('b') and line.endswith(' ' + code))
        lines[index] = 'bx' + lines[index][2:]
    corrupt = tmp_path / 'trace.vcd'
    corrupt.write_text('\n'.join(lines))
    model = json.loads((Path(result['directory']) / 'models/physical_output_fault/gold.json').read_text())
    ports = port_signature(model['modules']['rtl_engine_core_event_probe'])
    replay = replay_local(None, {'counterexamples': [str(corrupt)]}, ports, {}, 'unused')
    assert replay['status'] == 'UNKNOWN'


def test_actual_missing_boundary_tools_is_error(tmp_path):
    latest = json.loads((PROJECT / 'artifacts/platforms/cv32e40p_core_event/latest.json').read_text())
    result = run_state_boundary(tmp_path / 'runs', tmp_path / 'db.sqlite3', event_result=latest['result_path'], env={'PATH': '/nonexistent'})
    assert result['status'] == 'ERROR' and result['core_equivalence']['status'] == 'NOT_RUN'

"""Real full-model partition proofs and dependency/binding negative controls."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.execution import save_json, sha256
from rtl_engine.sequential_contract import load_sequential_config
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.state_alignment import verify_state_alignment, build_alignment, STATE_PORT
from rtl_engine.alignment_partitions import (partition_states, prove_partition, verify_partition_binding,
    summarize_partitions, partition_miter, load_alignment, read_state_witness)
from scripts.cv32e40p_sleep_profile import load_profile


@pytest.fixture(scope='module', params=['counter', 'sleep'])
def partitions(request, tmp_path_factory):
    if not all(shutil.which(t, path=tool_environment()['PATH']) for t in ('yosys', 'sby', 'bitwuzla')):
        pytest.skip('Real partition proof tools unavailable')
    config = (load_sequential_config(PROJECT / 'configs/asynchronous_counter_validation.json') if request.param == 'counter'
        else load_profile(PROJECT / 'configs/cv32e40p_sleep_pilot.json')[0])
    config = replace(config, timeout_seconds=30)
    root = tmp_path_factory.mktemp('partitions_' + request.param);runner = EDARunner(config, root)
    snapshot = create_snapshot(config.reference, root, 'reference')
    prepared = runner.prepare_native_model(snapshot, relative='preparation')
    aligned = verify_state_alignment(runner, prepared, relative='alignment');assert aligned['status'] == 'PASS', aligned
    path = root / 'alignment/result.json';receipt = dict(path=str(path), sha256=sha256(path))
    graph = partition_states(json.loads((root / 'alignment/source.json').read_text()), json.loads(Path(aligned['plan_path']).read_text()))
    local = EDARunner(SimpleNamespace(top=config.top, frontend=config.frontend, parameters=config.parameters,
        proof_context=aligned['proof_context'], depth=config.depth, timeout_seconds=30), root)
    results = [];pending = graph['groups'][:]
    while pending:
        eligible = [g for g in pending if set(g['dependencies']) <= {r['group_id'] for r in results}]
        assert eligible
        for group in eligible:
            result = prove_partition(local, receipt, group['id'], relative='proofs/' + group['id'], supports=results)
            assert result['status'] == 'PASS', result
            results.append(result);pending.remove(group)
    return dict(runner=local, aligned=aligned, graph=graph, results=results, receipt=receipt)


def test_real_partitions_close_controls_without_core_promotion(partitions):
    h = partitions;summary = summarize_partitions(h['graph'], h['results'])
    assert summary['status'] == 'PASS' and summary['all_state_obligations_proven']
    assert summary['proven_state_bits'] == h['aligned']['state_bits']
    assert summary['full_core_acceptance'] == summary['physical_output_proof'] == 'NOT_RUN'
    for r in h['results']:
        assert r['proof']['basecase_passed'] and r['proof']['induction_passed']
        assert verify_partition_binding(r)['status'] == 'PASS'
        assert r['source_equivalence']['status'] == r['normalization_equivalence']['status'] == 'NOT_RUN'


def test_dependency_plan_covers_every_state_bit_once(partitions):
    h = partitions;indices = [b for g in h['graph']['groups'] for b in g['indices']]
    assert sorted(indices) == list(range(h['aligned']['state_bits'])) and len(indices) == len(set(indices))
    assert sum(d['state_bits'] for d in h['graph']['domains']) == h['aligned']['state_bits']


def test_supports_are_asserted_and_no_q_assumptions_added(partitions):
    for r in partitions['results']:
        text = (Path(r['first_binding']['path']).parent / 'proof/miter.sv').read_text()
        assert 'if (__seq_ready) assert(partition_gold == partition_gate)' in text
        assert not any('partition_' in line for line in text.splitlines() if 'assume(' in line)
        assert '__seq_gold_' + STATE_PORT in text


def test_native_observation_negative_has_known_post_reset_state_witness(partitions):
    h = partitions;group = next(g for g in h['graph']['groups'] if not g['dependencies'])
    model = h['aligned']['observed_model'];d = json.loads(Path(model['path']).read_text());m = d['modules'][model['top']]
    index = group['indices'][0];old = m['ports'][STATE_PORT]['bits'][index]
    used = [b for c in m['cells'].values() for bs in c['connections'].values() for b in bs if type(b) is int]
    bit = max(used) + 1;m['ports'][STATE_PORT]['bits'][index] = bit;m['netnames'][STATE_PORT]['bits'][index] = bit
    m['cells']['observation_fault'] = dict(type='$not', parameters=dict(A_SIGNED='0', A_WIDTH='1', Y_WIDTH='1'),
        attributes={},port_directions=dict(A='input', Y='output'),connections=dict(A=[old],Y=[bit]))
    path = h['runner'].directory / 'bad_observation.json';save_json(path, d)
    spec = dict(path=str(path), sha256=sha256(path), top=model['top'])
    r = prove_partition(h['runner'], h['receipt'], group['id'], relative='negative', target_model=spec)
    assert r['status'] == 'FAIL', r
    assert r['state_witness']['status'] == 'PASS' and r['state_witness']['mismatches']
    assert not r['state_witness']['functional_rtl_disproof']
    assert r['state_witness']['original_rtl_replay'] == 'NOT_RUN'
    assert verify_partition_binding(r)['status'] == 'PASS'


@pytest.mark.parametrize('fault', ['indices', 'group', 'status', 'supports'])
def test_forged_returned_lemma_metadata_is_rejected(partitions, fault):
    r = deepcopy(partitions['results'][0])
    if fault == 'indices':r['proven_indices'].append(99999)
    elif fault == 'group':r['group_id'] = 'scc_999'
    elif fault == 'supports':r['support_ids'] = ['scc_999']
    else:r['status'] = 'TIMEOUT'
    assert verify_partition_binding(r)['status'] == 'ERROR'


def test_partial_bank_and_duplicate_results_cannot_be_full_pass(partitions):
    h = partitions
    empty = summarize_partitions(h['graph'], [])
    assert empty['proven_state_bits'] == 0 and not empty['all_state_obligations_proven']
    assert empty['status_counts'] == {'NOT_RUN': len(h['graph']['groups'])}
    with pytest.raises(ValueError):summarize_partitions(h['graph'], [h['results'][0], h['results'][0]])


def test_old_partition_directory_and_stale_parent_are_rejected(partitions):
    r = partitions['results'][0];root = partitions['runner'].directory
    path = Path(r['first_binding']['path']);first = sha256(path)
    with pytest.raises(FileExistsError):
        prove_partition(partitions['runner'], partitions['receipt'], r['group_id'], relative='proofs/' + r['group_id'])
    assert sha256(path) == first
    receipt = dict(partitions['receipt']);receipt['sha256'] = '0' * 64
    with pytest.raises(ValueError):load_alignment(receipt)


def test_unclosed_dependency_is_rejected_before_running_solver(partitions):
    h = partitions;group = next((g for g in h['graph']['groups'] if g['dependencies']), None)
    if group is None:
        assert len(h['graph']['groups']) == 1
    else:
        r = prove_partition(h['runner'], h['receipt'], group['id'], relative='unclosed')
        assert r['status'] == 'ERROR' and 'dependencies' in r['reason'] and 'proof' not in r


@pytest.mark.parametrize('indices', [[], [0, 0], [-1], [99999], [True]])
def test_invalid_projection_cannot_be_vacuous(partitions, indices):
    with pytest.raises(ValueError):partition_miter(partitions['aligned']['ports'], partitions['aligned']['proof_context'], indices)


def test_unknown_witness_is_not_a_state_disproof(tmp_path):
    p = tmp_path / 'missing.vcd';p.write_text('$scope module rtl_engine_seq_miter $end\n$upscope $end\n')
    assert read_state_witness(p, 1)['status'] == 'UNKNOWN'


def small_graph(edges, clock_dependency=None):
    module = dict(attributes={}, ports={'clk': dict(direction='input', bits=[2]), 'd': dict(direction='input', bits=[3])},
                  netnames={}, cells={})
    for i, deps in enumerate(edges):
        q = 10 + i;name = 'q' + str(i);module['ports'][name] = dict(direction='output', bits=[q])
        module['netnames'][name] = dict(hide_name=0, bits=[q], attributes={})
        assert len(deps) <= 1
        clock = [2]
        if clock_dependency is not None and i == clock_dependency[0]:
            clock = [100 + i]
            module['netnames']['derived_clk_' + str(i)] = dict(hide_name=0, bits=clock[:], attributes={})
            module['cells']['gate'] = dict(type='$and', parameters=dict(A_WIDTH='1', B_WIDTH='1', Y_WIDTH='1', A_SIGNED='0', B_SIGNED='0'),
                attributes={},port_directions=dict(A='input', B='input', Y='output'),connections=dict(A=[2],B=[10+clock_dependency[1]],Y=clock))
        module['cells']['ff_' + str(i)] = dict(type='$dff', parameters=dict(WIDTH='1', CLK_POLARITY='1'), attributes={},
            port_directions=dict(CLK='input', D='input', Q='output'),connections=dict(CLK=clock,D=[10+deps[0]] if deps else [3],Q=[q]))
    return {'modules': {'dut': module}}


def graph_for(raw):
    plan = build_alignment(raw, deepcopy(raw), 'dut');plan.pop('source');plan.pop('native')
    return partition_states(raw, plan)


def test_feedback_scc_and_feedforward_dependency_are_distinct():
    g = graph_for(small_graph([[1], [0], [1]]))
    assert sorted(len(x['cells']) for x in g['groups']) == [1, 2]
    closed = next(x for x in g['groups'] if x['structurally_closed'])
    assert closed['cells'] == ['ff_0', 'ff_1']
    assert next(x for x in g['groups'] if not x['structurally_closed'])['dependencies'] == [closed['id']]


def test_derived_clock_dependency_is_not_dropped_with_external_data():
    g = graph_for(small_graph([[], []], clock_dependency=(1, 0)))
    assert g['dependencies']['ff_1'] == ['ff_0'] and g['dependencies']['ff_0'] == []
    assert len(g['domains']) == 2


@pytest.mark.parametrize('kind', ['$and', '$or', '$xor', '$xnor', '$mux', '$not', '$pos'])
def test_equal_width_routing_does_not_add_unrelated_sibling_bits(kind):
    raw = small_graph([[], []]);m = raw['modules']['dut'];con = dict(A=[3, 10], Y=[30, 31])
    if kind not in {'$not', '$pos'}:con['B'] = [3, 10]
    if kind == '$mux':con['S'] = [3]
    params = dict(WIDTH='10') if kind == '$mux' else dict(A_WIDTH='10', Y_WIDTH='10', A_SIGNED='0')
    if 'B' in con and kind != '$mux':params.update(B_WIDTH='10', B_SIGNED='0')
    m['cells']['route'] = dict(type=kind, parameters=params, attributes={},
        port_directions={p: 'output' if p == 'Y' else 'input' for p in con}, connections=con)
    m['cells']['ff_1']['connections']['D'] = [30]
    assert graph_for(raw)['dependencies']['ff_1'] == []


def test_inconsistent_complete_plan_is_rejected():
    raw = small_graph([[], []]);plan = build_alignment(raw, deepcopy(raw), 'dut')
    plan['mapping'].pop()
    with pytest.raises(ValueError):partition_states(raw, plan)


def test_timeout_support_cannot_close_another_obligation(partitions):
    h = partitions;support = deepcopy(h['results'][0]);support['status'] = 'TIMEOUT'
    r = prove_partition(h['runner'], h['receipt'], h['results'][0]['group_id'], relative='bad_support', supports=[support])
    assert r['status'] == 'ERROR' and 'Support' in r['reason'] and 'proof' not in r


def test_another_valid_model_cannot_be_counted_in_parent_bank(partitions):
    h = partitions;model = h['aligned']['observed_model'];design = json.loads(Path(model['path']).read_text())
    design['modules'][model['top']].setdefault('attributes', {})['test_scope_marker'] = '1'
    path = h['runner'].directory / 'another_model.json';save_json(path, design)
    spec = dict(path=str(path), sha256=sha256(path), top=model['top'])
    group = next(g for g in h['graph']['groups'] if not g['dependencies'])
    other = prove_partition(h['runner'], h['receipt'], group['id'], relative='another_model_proof', target_model=spec)
    assert other['status'] == 'PASS', other
    assert verify_partition_binding(other)['status'] == 'PASS'
    with pytest.raises(ValueError, match='identical parent'):
        summarize_partitions(h['graph'], [other])


def test_aggregate_cannot_shrink_or_relabel_parent_graph(partitions):
    h = partitions;graph = deepcopy(h['graph']);first = h['results'][0]
    graph['groups'] = [g for g in graph['groups'] if g['id'] == first['group_id']]
    graph['state_bits'] = len(first['group_indices'])
    graph['state_cells'] = 0
    with pytest.raises(ValueError, match='complete parent'):
        summarize_partitions(graph, [first])

"""Real CG-C inventory/leaf controls and boundaries; no simulated EDA success."""
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from rtl_engine.clock_inventory import build_clock_inventory
from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.execution import sha256
from rtl_engine.experiment_store import ExperimentStore
from scripts.cv32e40p_integration_profile import accept_inventory, context_witness_inputs, extract_decoder, prove_leaf
from scripts.run_cv32e40p_integration import run_integration


@pytest.fixture(scope='module')
def real_integration(tmp_path_factory):
    env = tool_environment()
    if not all(shutil.which(t, path=env['PATH']) for t in ['yosys', 'sby', 'bitwuzla', 'eqy', 'verilator', 'sta', 'iverilog', 'vvp']):
        pytest.skip('Real CG-C/dependency tools unavailable')
    root = tmp_path_factory.mktemp('core_integration')
    database = root/'history.sqlite3'
    result = run_integration(root/'runs', database, env=env)
    assert result['status'] == 'PASS_WITH_WARNINGS', result.get('reason')
    return result, database


def runner_for(tmp_path, *, env=None, timeout=60):
    tmp_path.mkdir(parents=True, exist_ok=True)
    return EDARunner(SimpleNamespace(top='cv32e40p_top', frontend='slang', parameters={}, timeout_seconds=timeout), tmp_path, env=env)


def leaves(report):
    root = Path(report['directory'])
    ports = {'instr_i': {'direction': 'input', 'width': 32, 'signed': 0},
             'instr_o': {'direction': 'output', 'width': 32, 'signed': 0},
             'is_compressed_o': {'direction': 'output', 'width': 1, 'signed': 0},
             'illegal_instr_o': {'direction': 'output', 'width': 1, 'signed': 0}}
    return ({'ports': ports, 'verilog': str(root/'contexts/reference/leaf/gold.v')},
            {'ports': ports, 'verilog': str(root/'contexts/candidate/leaf/gate.v')})


@pytest.mark.parametrize('role', ['reference', 'candidate', 'negative'])
def test_real_clock_consumers_and_cleanup_are_not_confused(real_integration, role):
    report, _ = real_integration
    raw, normalized = (report['inventories'][role][p] for p in ('processed', 'normalized'))
    assert (raw['state_cell_count'], raw['state_bit_count']) == (196, 2614)
    assert (normalized['state_cell_count'], normalized['state_bit_count']) == (190, 2563)
    assert raw['groups']['root_ff']['bit_count'] == 4 and normalized['groups']['root_ff']['bit_count'] == 3
    assert raw['groups']['gated_ff']['bit_count'] == 2609 and normalized['groups']['gated_ff']['bit_count'] == 2559
    assert normalized['groups']['gate_latch']['bit_count'] == 1
    inventory = json.loads(Path(normalized['path']).read_text())
    root_cells = [c for c in inventory['state_cells'] if c['clock_or_enable']['signal'] == raw['root_clock'] and c['cell_type'] != '$dlatch']
    assert any('/controller_i' in c['instance_path'] and 'debug_req_q' in c['cell_name'] for c in root_cells)
    assert all(c['reset']['active_level'] == 0 for c in root_cells)
    assert len(inventory['unconnected_instance_outputs']) == 5


def test_context_native_proof_is_stateless_and_all_output(real_integration):
    report, _ = real_integration
    positive, negative = report['trials']
    assert positive['equivalence']['status'] == 'PASS'
    assert positive['equivalence']['basecase_passed'] and positive['equivalence']['induction_passed']
    assert positive['equivalence']['assumptions'] == []
    assert positive['equivalence']['all_input_bits'] == 32 and positive['equivalence']['all_output_bits'] == 34
    assert negative['equivalence']['status'] == 'FAIL'
    replay = negative['counterexample_replay']
    assert replay['status'] == 'PASS' and replay['mismatched_outputs'] == ['is_compressed_o']
    assert 0 <= replay['inputs']['instr_i'] < 2**32 and replay['inputs_unchanged']


def test_bindings_do_not_promote_leaf_pass_to_core_or_optimization(real_integration):
    report, database = real_integration
    assert report['gates']['CG-C']['status'] == 'PARTIAL'
    assert report['gates']['CG-C']['whole_core_event_equivalence'] == 'NOT_RUN'
    assert report['sleep_source_binding']['status'] == 'PASS' and report['sleep_source_binding']['assumption_closure'] == 'NOT_PROVEN'
    assert report['core_equivalence']['status'] == report['core_technology_ppa']['status'] == 'NOT_RUN'
    assert report['source_before']['verified_files'] == report['source_after']['verified_files'] == 341
    assert report['sources_unchanged'] and report['inputs_unchanged']
    assert not report['optimization_success'] and report['best'] is report['comparison_key'] is None
    assert all(sha256(Path(p)) == h for p, h in report['input_sha256'].items())
    store = ExperimentStore(database)
    assert store.get(report['run_id'])['kind'] == report['kind']
    with pytest.raises(ValueError, match='accepted experiment'):
        store.compare(report['run_id'], report['run_id'])


@pytest.mark.parametrize('mutation', ['unknown_state', 'missing_clock', 'wrong_reset', 'derived_clock', 'gate_phase', 'hidden_memory', 'short_port'])
def test_real_inventory_rejects_uncovered_state_and_changed_connections(real_integration, mutation):
    report, _ = real_integration
    raw = Path(report['directory'])/'contexts/reference/hierarchy.raw.json'
    design = json.loads(raw.read_text())
    modules = design['modules']
    controller = next(m for n, m in modules.items() if n.startswith('cv32e40p_controller$'))
    ff = next(c for c in controller['cells'].values() if c['type'] == '$aldff')
    gate = next(m for n, m in modules.items() if n.startswith('cv32e40p_clock_gate$'))
    if mutation == 'unknown_state': ff['type'] = '$ff'
    if mutation == 'missing_clock': ff['connections']['CLK'] = []
    if mutation == 'wrong_reset': ff['connections']['ALOAD'] = ['1']
    if mutation == 'derived_clock': ff['connections']['CLK'] = controller['ports']['debug_req_i']['bits']
    if mutation == 'gate_phase':
        next(c for c in gate['cells'].values() if c['type'] == '$dlatch')['parameters']['EN_POLARITY'] = '1'
    if mutation == 'hidden_memory': controller['memories'] = {'unmodeled': {}}
    if mutation == 'short_port':
        parent = modules['cv32e40p_top']; child = parent['cells']['core_i'];child['connections']['clk_i'] = []
    spec = json.loads((PROJECT/'configs/cv32e40p_core_integration.json').read_text())
    with pytest.raises(ValueError):
        accept_inventory(build_clock_inventory(design, spec['top']), spec)


def test_logic_is_not_collapsed_to_wire_alias(real_integration):
    report, _ = real_integration
    inventory = json.loads(Path(report['inventories']['reference']['processed']['path']).read_text())
    ports = inventory['port_bindings']
    top = ports['cv32e40p_top'];sleep = ports['cv32e40p_top/core_i/sleep_unit_i']
    assert top['clk_i'] == sleep['clk_ungated_i'] and top['rst_ni'] == sleep['rst_n']
    assert sleep['clk_gated_o'] != top['clk_i']
    assert ports['cv32e40p_top/core_i/id_stage_i/controller_i']['clk_ungated_i'] == top['clk_i']


@pytest.mark.parametrize('mutation', ['unknown', 'missing', 'nested_only'])
def test_context_witness_never_fills_unknown_or_missing_inputs(real_integration, tmp_path, mutation):
    report, _ = real_integration
    trace = Path(report['trials'][1]['equivalence']['counterexamples'][0]).read_text()
    scope, code, declaration = [], None, None
    for line in trace.splitlines():
        words = line.split()
        if line.startswith('$scope'): scope.append(words[2])
        elif line.startswith('$upscope'): scope.pop()
        elif line.startswith('$var') and scope == ['rtl_engine_postmap_miter'] and words[4] == 'in_instr_i':
            code, declaration = words[3], line
    assert code
    if mutation == 'unknown':
        import re
        trace = re.sub(r'(?m)^b[01]+ '+re.escape(code)+r'$', 'b'+'x'*32+' '+code, trace)
    elif mutation == 'missing': trace = trace.replace(declaration, '')
    else: trace = trace.replace(declaration, '$scope module misleading $end\n'+declaration+'\n$upscope $end')
    path = tmp_path/'mutated.vcd';path.write_text(trace)
    with pytest.raises(ValueError, match='primary input'):
        context_witness_inputs(path, leaves(report)[0]['ports'])


def test_context_leaf_missing_real_tool_is_error(real_integration, tmp_path):
    report, _ = real_integration
    a, b = leaves(report)
    proof = prove_leaf(runner_for(tmp_path, env={'PATH': '/nonexistent'}), a, b, 'missing')
    assert proof['status'] == 'ERROR'


def test_context_leaf_actual_timeout_is_not_equivalence_fail(real_integration, tmp_path):
    report, _ = real_integration
    a, b = leaves(report)
    proof = prove_leaf(runner_for(tmp_path, timeout=.001), a, b, 'limited')
    assert proof['status'] == 'TIMEOUT'


def test_native_src_mutation_after_pass_invalidates_binding(real_integration, tmp_path, monkeypatch):
    report, _ = real_integration
    a, b = leaves(report);runner = runner_for(tmp_path);original = runner.command
    def mutate(*args, **kwargs):
        result = original(*args, **kwargs)
        path = tmp_path/'mutated/proof/src/gate.v'
        assert result['status'] == 'PASS' and path.is_file()
        path.write_text(path.read_text()+'\n// Changed after native proof\n')
        return result
    monkeypatch.setattr(runner, 'command', mutate)
    proof = prove_leaf(runner, a, b, 'mutated')
    assert proof['status'] == 'ERROR' and not proof['inputs_unchanged']


def test_extract_rejects_a_stateful_core_module(real_integration, tmp_path):
    report, _ = real_integration
    with pytest.raises(ValueError, match='interface differs'):
        extract_decoder(runner_for(tmp_path), Path(report['directory'])/'contexts/reference/hierarchy.raw.json',
                        'cv32e40p_top', 'cv32e40p_top/core_i/sleep_unit_i', 'wrong', 'gold')


def test_missing_tools_keep_entire_feasibility_error(real_integration, tmp_path):
    report, _ = real_integration
    failed = run_integration(tmp_path/'runs', tmp_path/'index.sqlite3',
                             decoder_result=report['dependencies']['decoder'], sleep_result=report['dependencies']['sleep'],
                             env={'PATH': '/nonexistent'})
    assert failed['status'] == 'ERROR' and failed['native_failure_status'] == 'ERROR'
    assert not failed['trials'] and failed['core_equivalence']['status'] == 'NOT_RUN'
    assert failed['source_after']['status'] == 'PASS'


@pytest.mark.parametrize('field,value', [('parameters', {'FPU': 1}), ('root_clock', 'scan_cg_en_i'), ('top', 'cv32e40p_core')])
def test_manifest_scope_cannot_be_silently_extended(tmp_path, field, value):
    path = PROJECT/'configs/cv32e40p_core_integration.json';spec = json.loads(path.read_text());spec[field] = value
    manifest = tmp_path/'bad.json';manifest.write_text(json.dumps(spec))
    failed = run_integration(tmp_path/'runs', tmp_path/'index.sqlite3', config_path=manifest)
    assert failed['status'] == 'ERROR' and 'scope differs' in failed['reason']
    assert 'dependencies' not in failed

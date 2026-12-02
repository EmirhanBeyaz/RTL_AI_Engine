"""CG-B platform adapter: explicit COREV_CLUSTER=0 sleep/gate contract only."""
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from rtl_engine.configuration import relative_path
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import sha256
from rtl_engine.experiment_manager import fingerprint
from rtl_engine.lint_policy import classify_lint
from rtl_engine.sequential_contract import exact_fields, load_sequential_config
from rtl_engine.sequential_runner import build_miter, run_formal, replay_counterexample


INPUTS = ('clk_ungated_i', 'rst_n', 'scan_cg_en_i', 'fetch_enable_i', 'if_busy_i', 'ctrl_busy_i',
          'lsu_busy_i', 'apu_busy_i', 'pulp_clock_en_i', 'p_elw_start_i', 'p_elw_finish_i',
          'debug_p_elw_no_sleep_i', 'wake_from_sleep_i')
OUTPUTS = ('clk_gated_o', 'core_sleep_o', 'fetch_enable_o')
CONSTANTS = {n: 0 for n in ('pulp_clock_en_i', 'p_elw_start_i', 'p_elw_finish_i', 'debug_p_elw_no_sleep_i')}
GATE = '__seq_gold_clk_gated_o'
SLEEP = '__seq_gold_core_sleep_o'
FETCH = '__seq_gold_fetch_enable_o'
COVERS = {
    'post_reset_observation': None,
    'async_reassert_high': None,
    'startup_wait': f'__seq_phase == 3 && rst_n && !fetch_enable_i && !{FETCH} && !{SLEEP} && !{GATE} && !scan_cg_en_i',
    'sticky_fetch': f'__seq_phase == 3 && rst_n && !fetch_enable_i && {FETCH}',
    'active_clock': f'__seq_phase == 3 && rst_n && {FETCH} && !{SLEEP} && {GATE} && !scan_cg_en_i',
    'stopped_two_cycles': f'__seq_phase == 3 && __sleep_blocked >= 8 && rst_n && {SLEEP} && !{GATE}',
    'wake_while_stopped': f'__seq_phase == 3 && rst_n && __seq_previous_rst_n && __sleep_prev_sleep && !__sleep_prev_gate && wake_from_sleep_i && !{SLEEP} && !{GATE} && {FETCH}',
    'resume_after_stop': f'__seq_phase == 3 && rst_n && __sleep_wake_seen && {GATE} && !scan_cg_en_i',
    'scan_override_sleep': f'__seq_phase == 3 && rst_n && scan_cg_en_i && {SLEEP} && {GATE}',
    'reset_while_stopped': f'__seq_phase == 3 && __sleep_blocked >= 8 && !rst_n && __seq_previous_rst_n && __sleep_prev_fetch && __sleep_prev_sleep && !__sleep_prev_gate && !{FETCH} && !{SLEEP} && !{GATE}',
    'reset_during_high_pulse': f'__seq_phase == 3 && !rst_n && __seq_previous_rst_n && __sleep_prev_gate && !scan_cg_en_i && {GATE} && !{FETCH} && !{SLEEP}',
}
for _unit in ('if', 'ctrl', 'lsu', 'apu'):
    _busy = ' && '.join(('' if u == _unit else '!') + u + '_busy_i' for u in ('if', 'ctrl', 'lsu', 'apu'))
    COVERS['busy_' + _unit] = f'__seq_phase == 3 && rst_n && {FETCH} && !{SLEEP} && ({_busy})'


def build_sleep_miter(ports, context):
    text = build_miter(ports, context).rsplit('endmodule', 1)[0]
    labels = iter(('post_reset_observation', 'async_reassert_high'))
    text = re.sub(r'(?m)^(\s*)cover\(', lambda m: m[1] + 'cover_' + next(labels) + ': cover(', text)
    previous_busy = '(' + ' || '.join('__seq_previous_' + n + '_busy_i' for n in ('if', 'ctrl', 'lsu', 'apu')) + ')'
    lines = [text, 'reg __sleep_prev_fetch, __sleep_prev_sleep, __sleep_prev_gate;',
             'reg [3:0] __sleep_blocked = 0; reg __sleep_stopped = 0, __sleep_wake_seen = 0;',
             'always @($global_clock) begin',
             f'  __sleep_prev_fetch <= {FETCH}; __sleep_prev_sleep <= {SLEEP}; __sleep_prev_gate <= {GATE};',
             f'  if (__seq_ready && rst_n && {SLEEP} && !{GATE} && !scan_cg_en_i) begin',
             '    if (__sleep_blocked < 8) __sleep_blocked <= __sleep_blocked + 1;',
             '  end else __sleep_blocked <= 0;',
             '  if (!rst_n) begin __sleep_stopped <= 0; __sleep_wake_seen <= 0; end else begin',
             '  if (__sleep_blocked >= 8) __sleep_stopped <= 1;',
             f'  if (__sleep_stopped && rst_n && wake_from_sleep_i && {FETCH} && !{SLEEP}) __sleep_wake_seen <= 1;',
             '  end', 'end', 'always @* begin', '  if (__seq_ready) begin',
             f'    if (!rst_n) begin assert(!{FETCH}); assert(!{SLEEP}); end',
             f'    if (!clk_ungated_i) assert(!{GATE});',
             f'    if (rst_n && __seq_previous_rst_n && __sleep_prev_fetch) assert({FETCH});',
             f'    if (!{FETCH}) assert(!{SLEEP});',
             f'    if (rst_n && {FETCH} && wake_from_sleep_i) assert(!{SLEEP});',
             f'    if (__seq_phase == 3) assert({GATE} == __sleep_prev_gate);',
             f'    if (__seq_phase == 2 && __seq_previous_scan_cg_en_i) assert({GATE});',
             f'    if (__seq_phase == 3 && rst_n && __seq_previous_rst_n && {previous_busy}) assert(!{SLEEP});',
             '  end']
    for name, condition in COVERS.items():
        if condition is not None:
            lines.append(f'  cover_{name}: cover(__seq_ready && ({condition}));')
    return '\n'.join([*lines, 'end', 'endmodule', ''])


RESET_STOPPED = '__seq_ready && __seq_phase == 3 && __sleep_blocked >= 8 && !rst_n && __seq_previous_rst_n && __sleep_prev_fetch && __sleep_prev_sleep && !__sleep_prev_gate'


def build_reset_stopped_diagnostic(ports, context):
    """Additional counterexample target; the primary proof stays all-output/all-step."""
    text = build_sleep_miter(ports, context)
    for name in OUTPUTS:
        old = f'if (__seq_ready) assert(__seq_gold_{name} == __seq_gate_{name});'
        assert text.count(old) == 1
        text = text.replace(old, f'if ({RESET_STOPPED}) assert(__seq_gold_{name} == __seq_gate_{name});')
    return text


def load_profile(path):
    path = Path(path).resolve()
    data = json.loads(path.read_text())
    exact_fields(data, {'schema_version', 'kind', 'source_lock', 'model_manifest', 'clock_gate_manifest', 'frontend', 'lint_acceptance'}, 'sleep pilot')
    if type(data['schema_version']) is not int or data['schema_version'] != 1 or data['kind'] != 'cv32e40p_sleep_event_pilot' or data['frontend'] != 'slang':
        raise ValueError('Expected CG-B sleep pilot v1 with explicit Slang frontend')
    manifest = (path.parent / relative_path(data['model_manifest'], 'model_manifest')).resolve()
    config = replace(load_sequential_config(manifest), frontend='slang')
    context = config.proof_context
    if (config.parameters != {'COREV_CLUSTER': 0} or type(config.parameters['COREV_CLUSTER']) is not int
            or config.top != 'cv32e40p_sleep_unit' or config.schema_version != 2 or config.measurement is not None
            or context['clock'] != {'port': 'clk_ungated_i', 'edge': 'posedge'}
            or context['reset'] != {'port': 'rst_n', 'kind': 'asynchronous', 'active_level': 0, 'initial_cycles': 2, 'after_initial': 'subject_to_timing'}
            or context['environment']['constant_inputs'] != CONSTANTS
            or set(context['comparison']['outputs']) != set(OUTPUTS)):
        raise ValueError('CG-B requires exact cluster=0, reset/port/environment and all-output contract; no measurement')
    sources = {'reference': config.reference, **{c.name: c.source_set for c in config.candidates}}
    rules = data['lint_acceptance']
    if not isinstance(rules, list) or not rules:
        raise ValueError('Explicit source-pinned lint acceptance required')
    accepted, seen = {name: [] for name in sources}, set()
    caps = {'UNUSEDPARAM': 155, 'UNUSEDSIGNAL': 5, 'COMBDLY': 1}
    for rule in rules:
        exact_fields(rule, {'trial', 'code', 'file', 'source_sha256', 'max_count', 'reason'}, 'CG-B lint rule')
        name = rule['trial']
        if name not in sources or rule['code'] not in caps:
            raise ValueError('Unsupported CG-B lint trial/code')
        logical = relative_path(rule['file'], 'lint source')
        member = next((m for m in sources[name].members if m.relative_path == logical), None)
        if (member is None or sha256(member.path) != rule['source_sha256']
                or type(rule['max_count']) is not int or not 1 <= rule['max_count'] <= caps[rule['code']]
                or not isinstance(rule['reason'], str) or not rule['reason'].strip() or len(rule['reason']) > 1000):
            raise ValueError('CG-B lint rule must bind an exact source SHA, bounded count and reason')
        pair = name, rule['code'], logical
        if pair in seen:
            raise ValueError('Duplicate CG-B lint rule')
        seen.add(pair)
        accepted[name].append({k: v for k, v in rule.items() if k != 'trial'})
    return config, SleepAdapter(path, accepted), data


class SleepAdapter:
    scope = 'COREV_CLUSTER=0 isolated sleep unit plus gate; free-running root, phase-constrained async reset/data; no WFI/core/ISA/ICG/STA claim'

    def __init__(self, manifest, accepted):
        self.manifest, self.accepted = manifest, accepted
        self.ledger = {}
        self.diagnostics = {}

    def identity(self):
        plugin = PROJECT / '.tools/oss-cad-suite/share/yosys/plugins/slang.so'
        return {'schema_version': 1, 'profile': 'cv32e40p_sleep_cluster0', 'implementation_sha256': sha256(Path(__file__)),
                'pilot_manifest_sha256': sha256(self.manifest), 'covers': list(COVERS), 'frontend': 'slang',
                'slang_plugin_sha256': sha256(plugin) if plugin.is_file() else None}

    def remember(self, hashes):
        for path, digest in hashes.items():
            if path in self.ledger and self.ledger[path] != digest:
                raise ValueError('A previously captured proof/replay input hash changed')
            self.ledger.setdefault(path, digest)

    def lint(self, runner, name, snapshot):
        raw = runner.lint(name, snapshot)
        return classify_lint({**raw, 'status': raw['process_status']}, Path(raw['log']).read_text(), snapshot,
                             {'schema_version': 1, 'waivers': self.accepted[name]})

    def prepare(self, runner, name, snapshot, context):
        relative = f'trials/{name}'
        folder = runner.directory / relative
        folder.mkdir(parents=True, exist_ok=True)
        role = 'gold' if name == 'reference' else 'gate'
        script = folder / 'analysis.ys'
        script.write_text(runner.read_source(snapshot) + f'hierarchy -check -top {runner.config.top}\n'
                          f'proc\nflatten -noscopeinfo\nopt_dff\nopt_clean\ncheck -assert\nwrite_json {relative}/design.json\n'
                          f'rename {runner.config.top} {role}_dut\nwrite_verilog -noattr {relative}/{role}.v\n')
        result = runner.command(['yosys', '-Q', '-T', '-s', f'{relative}/analysis.ys'], f'{relative}/analysis.log', measure_resources=True)
        if result['status'] == 'PASS':
            try:
                design = json.loads((folder / 'design.json').read_text())
                result.update(self.validate_design(design, runner.config.top, reference=name == 'reference'))
                self.remember({str(p): sha256(p) for p in (script, folder / 'design.json', folder / (role + '.v'))})
            except (ValueError, KeyError) as error:
                result.update(status='ERROR', reason=str(error))
        return result

    @staticmethod
    def validate_design(design, top, *, reference=False):
        module = design['modules'][top]
        ports = {n: {'direction': p['direction'], 'width': len(p['bits']), 'signed': p.get('signed', 0)} for n, p in module['ports'].items()}
        if set(ports) != set(INPUTS + OUTPUTS) or any(p['width'] != 1 or p['direction'] != ('input' if n in INPUTS else 'output') for n, p in ports.items()):
            raise ValueError('CG-B requires exact scalar sleep-unit interface')
        if module.get('memories') or any('init' in n.get('attributes', {}) for n in module.get('netnames', {}).values()):
            raise ValueError('Initialized DUT state/memory is outside CG-B')
        root = module['ports']['clk_ungated_i']['bits']
        reset = module['ports']['rst_n']['bits']
        counts = Counter()
        allowed = {'$adff', '$dff', '$dlatch', '$logic_or', '$logic_and', '$logic_not', '$and', '$or', '$not', '$mux'}
        for cell in module.get('cells', {}).values():
            kind = cell['type']
            if kind not in allowed:
                raise ValueError(f'Unsupported CG-B cell {kind}')
            if kind in {'$adff', '$dff'}:
                if cell['connections']['CLK'] != root or int(cell['parameters']['CLK_POLARITY'], 2) != 1:
                    raise ValueError('Sleep state must use the real ungated posedge clock')
                if kind == '$adff' and (cell['connections']['ARST'] != reset or int(cell['parameters']['ARST_POLARITY'], 2) != 0
                                       or int(cell['parameters']['ARST_VALUE'], 2) != 0):
                    raise ValueError('Asynchronous reset source/polarity/value differs')
                counts[kind] += len(cell['connections']['Q'])
            elif kind == '$dlatch':
                if cell['connections']['EN'] != root or int(cell['parameters']['EN_POLARITY'], 2) != 0:
                    raise ValueError('Gate latch must remain transparent low on the root clock')
                counts[kind] += len(cell['connections']['Q'])
        if counts['$dlatch'] != 1 or counts['$adff'] + counts['$dff'] != 2 or (reference and counts['$adff'] != 2):
            raise ValueError('CG-B requires two sleep state bits and one gate latch; reference reset must be asynchronous')
        return {'ports': ports, 'state_bits': sum(counts.values()), 'state_bits_by_type': dict(counts)}

    def formal(self, runner, name, ports, mode):
        result = run_formal(runner, name, ports, mode, miter_builder=build_sleep_miter,
                            cover_names=COVERS, measure_resources=True)
        self.remember(result.get('input_sha256', {}))
        return result

    def replay(self, runner, name, snapshots, ports, evidence, *, relative=None, require_mismatch=True):
        trace = Path(evidence['counterexamples'][0])
        before = {str(trace): sha256(trace)}
        self.remember(before)
        folder = runner.directory / (relative or f'trials/{name}')
        folder.mkdir(parents=True, exist_ok=True)
        result = replay_counterexample(runner, name, snapshots, ports, evidence, relative=relative,
                                       require_mismatch=require_mismatch, measure_resources=True, capture_inputs=True)
        self.remember(result.get('input_sha256', {}))
        if name == 'synchronous_reset' and relative is None and result['status'] == 'PASS':
            target = f'trials/{name}/reset_stopped_diagnostic'
            (runner.directory / target).mkdir(parents=True, exist_ok=True)
            proof = run_formal(runner, name, ports, 'prove', relative=target,
                               gate_path=f'trials/{name}/gate.v', miter_builder=build_reset_stopped_diagnostic,
                               measure_resources=True)
            self.remember(proof.get('input_sha256', {}))
            diagnostic = {'status': proof['status'], 'proof': proof, 'predicate': RESET_STOPPED,
                          'scope': 'supplemental reachable reset-while-stopped target; primary equivalence remains unrestricted'}
            if proof['status'] == 'FAIL':
                diagnostic['replay'] = self.replay(runner, name, snapshots, ports, proof, relative=target + '/replay')
                replay = diagnostic['replay']
                confirmed = (replay['status'] == 'PASS' and any(
                    m['phase'] == 3 and not m['clock_edge']
                    and not replay['samples'][m['step']]['inputs']['rst_n']
                    and not replay['samples'][m['step']]['rtl_outputs']['reference']['clk_gated_o']
                    and not replay['samples'][m['step']]['rtl_outputs']['candidate']['clk_gated_o']
                    and replay['samples'][m['step']-1]['inputs']['rst_n'] == 1
                    and replay['samples'][m['step']-1]['rtl_outputs']['reference']['fetch_enable_o'] == 1
                    and replay['samples'][m['step']-1]['rtl_outputs']['reference']['core_sleep_o'] == 1
                    and replay['samples'][m['step']-1]['rtl_outputs']['reference']['clk_gated_o'] == 0
                    for m in replay.get('mismatches', [])))
                diagnostic['status'] = 'PASS' if confirmed else 'UNKNOWN'
            self.diagnostics[name] = diagnostic
            result['reset_stopped_diagnostic'] = diagnostic
        return result

    def replay_covers(self, runner, name, snapshots, ports, reachability):
        return [self.replay(runner, name, snapshots, ports, {'counterexamples': [trace]},
                            relative=f'trials/{name}/cover_replay_{i}', require_mismatch=False)
                for i, trace in enumerate(reachability.get('cover_traces', []))]

    def finalize(self, runner, report, snapshots):
        report['proof_input_sha256'] = self.ledger
        report['proof_inputs_unchanged'] = all(Path(p).is_file() and sha256(Path(p)) == h for p, h in self.ledger.items())
        report['lint_clean'] = all(t['lint'].get('lint_clean', False) for t in report['trials'])
        report['reset_stopped_diagnostics'] = self.diagnostics
        commands = [json.loads(p.read_text()) for p in runner.directory.rglob('*.command.json')]
        resources = [c['resources'] for c in commands if {'user_seconds', 'system_seconds', 'max_rss_kib'} <= set(c.get('resources', {}))]
        report['resource_summary'] = {
            'observed_wall_seconds_since_report_start': (datetime.now(timezone.utc) - datetime.fromisoformat(report['started_utc'])).total_seconds(),
            'command_count': len(commands), 'monitored_commands': len(resources), 'unmonitored_commands': len(commands)-len(resources),
            'command_duration_seconds': sum(c['duration_seconds'] for c in commands),
            'measured_command_user_seconds': sum(c['user_seconds'] for c in resources) if resources else None,
            'measured_command_system_seconds': sum(c['system_seconds'] for c in resources) if resources else None,
            'max_observed_command_rss_kib': max((c['max_rss_kib'] for c in resources), default=None),
            'scope': 'Native monitored child processes only; max RSS is max, not sum. Snapshot/Python and unmonitored lint/version CPU/RSS are not a total resource measurement. CG-A dependency has a separate run.'}
        if (not report['proof_inputs_unchanged'] or self.identity() != report['validation_adapter']
                or fingerprint(runner.config.as_dict()) != report['config_sha256']
                or sha256(runner.config.path) != report['input_manifest_sha256']):
            raise ValueError('CG-B proof/replay/adapter/manifest inputs changed')
        if report.get('tools', {}).get('slang', {}).get('status') == 'PASS':
            actual = report['tools']['yosys'].get('executable')
            if not self.identity()['slang_plugin_sha256'] or not actual or Path(actual).resolve() != (PROJECT / '.tools/oss-cad-suite/bin/yosys').resolve():
                raise ValueError('CG-B Slang identity must bind the actual pinned Yosys executable')
            report['tools']['slang']['plugin_sha256'] = self.identity()['slang_plugin_sha256']
        if 'synchronous_reset' in {c.name for c in runner.config.candidates} and self.diagnostics.get('synchronous_reset', {}).get('status') != 'PASS':
            raise ValueError('Required reset-while-stopped negative diagnostic was not confirmed')

"""Scoped CG-E characterization; existing general measurement policy unchanged."""
from pathlib import Path
import json
from rtl_engine.configuration import source_set
from rtl_engine.execution import sha256,save_json
from rtl_engine.source_snapshot import create_snapshot
from rtl_engine.technology_config import read_liberty
from rtl_engine.technology_measurement import mapped_area
from rtl_engine.postmap_verification import check_models,port_signature
from rtl_engine.root_clock_events import build_root_miter
from rtl_engine.event_validation import event_proof,replay_root


def measure(runner, report, snapshots, ports, context, model_info, prepare, body):
    out=runner.directory;folder=out/'technology_measurement';folder.mkdir(exist_ok=False)
    roles=model_info['roles'];cell=model_info['cell']
    # Mapping sees an actual library macro, never the functional latch model.
    stub=f'(* blackbox *) module {cell}(input wire {roles["clock"]}, {roles["enable"]}, {roles["scan"]}, output wire {roles["output"]}); endmodule\n'
    (out/'icg_blackbox.v').write_text(stub)
    paths=list(snapshots['technology'].sources.files)
    functional=str((out/'icg.v').relative_to(snapshots['technology'].sources.root))
    paths[paths.index(functional)]=str((out/'icg_blackbox.v').relative_to(snapshots['technology'].sources.root))
    source=source_set(dict(root=str(snapshots['technology'].sources.root),files=paths),snapshots['technology'].sources.root)
    mapping_snapshot=create_snapshot(source,out,'technology_mapping')
    raw,_=prepare(runner,mapping_snapshot,'gate','prepared/technology_mapping')
    lib=out/'library.lib';assert sha256(lib)==model_info['liberty_sha256']
    (folder/'abc.constr').write_text('set_driving_cell BUF_X1\nset_load 5.0\n')
    recipe=f'read_verilog {raw.relative_to(out)}\nread_liberty -lib -overwrite library.lib\nhierarchy -check -top gate_dut\nsynth -top gate_dut -noabc\ndfflibmap -liberty library.lib\nabc -liberty library.lib -constr technology_measurement/abc.constr -D 1000\nclean\ncheck -assert\ntee -o technology_measurement/stat.json stat -json -liberty library.lib\nwrite_json technology_measurement/netlist.json\nwrite_verilog -noattr technology_measurement/netlist.v\n'
    (folder/'mapping.ys').write_text(recipe)
    first={str(p):sha256(p) for p in [lib,raw,folder/'mapping.ys',folder/'abc.constr',out/'icg.v']}
    save_json(folder/'first_mapping_inputs.json',first)
    p=runner.command(['yosys','-Q','-T','-s','technology_measurement/mapping.ys'],'technology_measurement/mapping.log',measure_resources=True)
    if p['status']!='PASS':raise ValueError('ICG mapping failed; inspect '+p['log'])
    original_design=json.loads((folder/'netlist.json').read_text())
    # Use actual exported-Verilog instance names in STA, not private pre-export
    # Yosys IDs. Re-reading must preserve area, cell kinds and the full interface.
    (folder/'representation.ys').write_text('read_liberty -lib library.lib\nread_verilog technology_measurement/netlist.v\nhierarchy -check -top gate_dut\nwrite_json technology_measurement/parsed_netlist.json\ntee -o technology_measurement/parsed_stat.json stat -json -liberty library.lib\n')
    rp=runner.command(['yosys','-Q','-T','-s','technology_measurement/representation.ys'],'technology_measurement/representation.log')
    if rp['status']!='PASS':raise ValueError('Actual mapped Verilog cannot be re-read')
    design=json.loads((folder/'parsed_netlist.json').read_text());top=design['modules']['gate_dut'];cells=top['cells']
    macros=[(n,c) for n,c in cells.items() if c['type']==cell]
    if len(macros)!=1:raise ValueError('Exactly one actual mapped ICG required')
    instance,macro=macros[0];clock=top['ports']['clk_ungated_i']['bits'];gated=macro['connections'][roles['output']]
    if macro['connections'][roles['clock']]!=clock or gated!=top['ports']['clk_gated_o']['bits']:
        raise ValueError('Mapped clock topology differs')
    gated_ffs=[n for n,c in cells.items() if c['type'].startswith('DFF') and c['connections'].get('CK')==gated]
    root_ffs=[n for n,c in cells.items() if c['type'].startswith('DFF') and c['connections'].get('CK')==clock]
    if len(gated_ffs)!=8 or len(root_ffs)!=2:raise ValueError('Expected eight gated and two root capture FFs')
    library=read_liberty(str(lib),model_info['liberty_sha256']);area=mapped_area(design,json.loads((folder/'stat.json').read_text()),'gate_dut',library)
    if (area!=mapped_area(design,json.loads((folder/'parsed_stat.json').read_text()),'gate_dut',library)
            or area!=mapped_area(original_design,json.loads((folder/'stat.json').read_text()),'gate_dut',library)
            or port_signature(top)!=port_signature(original_design['modules']['gate_dut'])):
        raise ValueError('Mapped V/JSON/stat/port representation mismatch')
    # Every used normal cell model is imported; the ICG table fills exactly the
    # cell omitted by Yosys's missing-state-function policy.
    (folder/'models.ys').write_text('read_liberty -ignore_miss_func library.lib\nwrite_verilog -noattr technology_measurement/ordinary_models.v\n')
    proc=runner.command(['yosys','-Q','-T','-s','technology_measurement/models.ys'],'technology_measurement/models.log')
    if proc['status']!='PASS':raise ValueError('Functional cell import failed')
    model_text=(folder/'ordinary_models.v').read_text()+'\n'+(out/'icg.v').read_text()
    (folder/'models.v').write_text(model_text)
    (folder/'check_models.ys').write_text('read_verilog -sv technology_measurement/models.v\nproc\nwrite_json technology_measurement/models.json\n')
    proc=runner.command(['yosys','-Q','-T','-s','technology_measurement/check_models.ys'],'technology_measurement/check_models.log')
    if proc['status']!='PASS':raise ValueError('Functional model parsing failed')
    coverage=check_models(design,'gate_dut',json.loads((folder/'models.json').read_text()),library)
    if port_signature(top)!=ports:raise ValueError('Mapped port signature differs')
    gate_model=folder/'gate_with_models.v';gate_model.write_text((folder/'netlist.v').read_text()+'\n'+model_text)
    # Freeze actual V/JSON/stat before any post-map proof or timing report.
    mapped_first={str(p):sha256(p) for p in [folder/'netlist.v',folder/'netlist.json',folder/'stat.json',folder/'models.v',gate_model]}
    save_json(folder/'mapped_binding.json',mapped_first)
    gold=out/'prepared/reference/gold.v';miter=build_root_miter(ports,context,extra_body=body)
    proof=event_proof(runner,gold,gate_model,miter,'postmap/proof',depth=48)
    cover=event_proof(runner,gold,gate_model,miter,'postmap/cover',mode='cover',depth=64)
    if proof['status']!='PASS' or cover['status']!='PASS':
        result=dict(status=proof['status'],stage='postmap',proof=proof,cover=cover,STA={'status':'NOT_RUN'});save_json(folder/'result.json',result);return result
    # The mapped netlist and real cell models are replayed against untouched
    # original upstream+probe sources, with no forced internal state.
    replay_sources=list(snapshots['technology'].sources.files)
    replay_sources=[p for p in replay_sources if p not in [
        'third_party/cv32e40p/rtl/include/cv32e40p_pkg.sv','third_party/cv32e40p/rtl/cv32e40p_sleep_unit.sv',
        'platforms/cv32e40p/technology/nangate45_clock_gate.sv','platforms/cv32e40p/cv32e40p_clock_probe.sv',functional]]
    # Rename only the mapped top to the original probe name for replay.
    replay_v=folder/'mapped_replay.v';replay_v.write_text((folder/'netlist.v').read_text().replace('module gate_dut(',f'module {runner.config.top}(',1)+'\n'+model_text)
    replay_snapshot=create_snapshot(source_set(dict(root=str(source.root),files=[str(replay_v.relative_to(source.root))]),source.root),out,'mapped_replay')
    replays=[replay_root(runner,{'reference':snapshots['reference'],'candidate':replay_snapshot},ports,context,t,'postmap/replay/'+str(i),concrete_candidate=True) for i,t in enumerate(cover['cover_traces'])]
    if not replays or any(r['status']!='PASS' for r in replays):raise ValueError('Original/mapped event replay failed')
    # Tie a real mapped output low without changing library cell counts/area.
    name='core_sleep_o';bad=json.loads((folder/'netlist.json').read_text());m=bad['modules']['gate_dut']
    m['ports'][name]['bits']=['0'];m['netnames'][name]['bits']=['0']
    save_json(folder/'damaged.json',bad)
    (folder/'damage.ys').write_text('read_json technology_measurement/damaged.json\nwrite_verilog -noattr technology_measurement/damaged.v\n')
    proc=runner.command(['yosys','-Q','-T','-s','technology_measurement/damage.ys'],'technology_measurement/damage.log')
    if proc['status']!='PASS':raise ValueError('Negative mapped preparation failed')
    bad_model=folder/'damaged_with_models.v';bad_model.write_text((folder/'damaged.v').read_text()+'\n'+model_text)
    negative=event_proof(runner,gold,bad_model,miter,'postmap/negative',depth=48)
    if negative['status']!='FAIL':raise ValueError('Mapped negative did not fail')
    neg_replay_v=folder/'damaged_replay.v';neg_replay_v.write_text((folder/'damaged.v').read_text().replace('module gate_dut(',f'module {runner.config.top}(',1)+'\n'+model_text)
    negative_snapshot=create_snapshot(source_set(dict(root=str(source.root),files=[str(neg_replay_v.relative_to(source.root))]),source.root),out,'damaged_replay')
    neg_replay=replay_root(runner,{'reference':snapshots['reference'],'candidate':negative_snapshot},ports,context,negative['counterexamples'][0],'postmap/negative_replay',require_mismatch=True,concrete_candidate=True)
    if neg_replay['status']!='PASS':raise ValueError('Mapped negative replay failed')
    for f,h in {**first,**mapped_first}.items():
        if sha256(Path(f))!=h:raise ValueError('First mapping inputs changed')
    result=dict(status='PARTIAL',scope='Sleep + eight-bit capture characterization probe, not a full core',area=area,model_coverage=coverage,
      proof=proof,cover=cover,replays=replays,negative=negative,negative_replay=neg_replay,
      icg_instance=instance,gated_capture_ffs=gated_ffs,root_capture_ffs=root_ffs,STA={'status':'NOT_RUN'},power=None)
    save_json(folder/'result.json',result)
    return result


def run_sta(runner, measurement):
    out=runner.directory;folder=out/'technology_measurement';icg=measurement['icg_instance']
    capture=measurement['gated_capture_ffs']
    # Explicit active-clock characterization, not simulation of idle power.
    controls=['scan_cg_en_i','fetch_enable_i','if_busy_i','ctrl_busy_i','lsu_busy_i','apu_busy_i',
        'pulp_clock_en_i','p_elw_start_i','p_elw_finish_i','debug_p_elw_no_sleep_i','wake_from_sleep_i','probe_data_i[*]']
    sdc=f'''create_clock -name root_clk -period 10.0 [get_ports clk_ungated_i]
create_generated_clock -name gated_clk -source [get_ports clk_ungated_i] -divide_by 1 [get_pins {{{icg}/GCK}}]
set_input_delay -clock root_clk -max 2.5 [get_ports {{{' '.join(controls)}}}]
set_input_delay -clock root_clk -min 2.5 [get_ports {{{' '.join(controls)}}}]
set_input_delay -clock root_clk -clock_fall -add_delay -max 2.5 [get_ports {{{' '.join(controls)}}}]
set_input_delay -clock root_clk -clock_fall -add_delay -min 2.5 [get_ports {{{' '.join(controls)}}}]
set_input_delay -clock root_clk -clock_fall -max 2.5 [get_ports rst_n]
set_input_delay -clock root_clk -clock_fall -min 2.5 [get_ports rst_n]
set_input_transition 0.05 [get_ports {{{' '.join(controls)}}}]
set_input_transition 0.05 [get_ports rst_n]
set_output_delay -clock root_clk -max 1.0 [all_outputs]
set_output_delay -clock root_clk -min 0.0 [all_outputs]
set_load 5.0 [all_outputs]
set_clock_transition 0.05 [get_clocks root_clk]
set_clock_uncertainty -setup 0.05 [all_clocks]
set_clock_uncertainty -hold 0.0 [all_clocks]
set_propagated_clock [all_clocks]
'''
    (folder/'constraints.sdc').write_text(sdc)
    script='''if {[catch {
read_liberty library.lib
read_verilog technology_measurement/netlist.v
link_design gate_dut
read_sdc technology_measurement/constraints.sdc
report_units
report_clock_properties [all_clocks]
if {[llength [all_clocks]]!=2} {error "Expected root and generated clocks"}
if {![check_setup -verbose]} {error "Unconstrained or invalid timing model"}
set f [open technology_measurement/timing.tsv w]
foreach mode {max min} {
 set paths [find_timing_paths -path_delay $mode -group_path_count 10000 -endpoint_path_count 1 -sort_by_slack]
 if {[llength $paths]==0} {error "No constrained timing paths"}
 set worst 1e30
 foreach p $paths {set v [get_property $p slack];if {$v<$worst} {set worst $v}}
 puts $f "$mode\t$worst\t[llength $paths]"
}
close $f
report_checks -path_delay max -format full_clock_expanded -group_path_count 20 -digits 6
report_checks -path_delay min -format full_clock_expanded -group_path_count 20 -digits 6
report_check_types -clock_gating_setup -clock_gating_hold -format end -digits 6
report_check_types -min_pulse_width -min_period -format end -digits 6
report_check_types -clock_gating_setup -clock_gating_hold -min_pulse_width -min_period -violators
} message]} {puts stderr "ICG_STA_ERROR: $message";exit 1}
puts "ICG_STA_COMPLETED"
exit 0
'''
    # Confirm each physical capture FF is actually reached by the generated clock.
    pin_checks=''
    for name in capture:
        pin_checks+=f'set clocks [get_property [get_pins {{{name}/CK}}] clocks]\nif {{[llength $clocks]!=1 || [get_property [lindex $clocks 0] name] ne "gated_clk"}} {{error "Gated capture clock missing"}}\n'
    script=script.replace('set f [open',pin_checks+'set f [open',1)
    (folder/'sta.tcl').write_text(script)
    first={str(p):sha256(p) for p in [out/'library.lib',folder/'netlist.v',folder/'constraints.sdc',folder/'sta.tcl']};save_json(folder/'sta_input_binding.json',first)
    proc=runner.command(['sta','-exit','technology_measurement/sta.tcl'],'technology_measurement/sta.log',measure_resources=True)
    if proc['status']!='PASS':return dict(status=proc['status'],process=proc)
    rows={}
    for line in (folder/'timing.tsv').read_text().splitlines():
        mode,slack,count=line.split();rows[mode]=dict(worst_slack_ns=float(slack),path_count=int(count))
    if set(rows)!={'max','min'} or any(v['path_count']<=0 for v in rows.values()):raise ValueError('Invalid ICG STA path coverage')
    unchanged=all(sha256(Path(p))==h for p,h in first.items())
    # Pulse-width/period checks are not necessarily find_timing_paths entries.
    # OpenSTA can exit zero while report_check_types reports a real violation.
    check_types_violated='VIOLATED' in Path(proc['log']).read_text()
    return dict(status='PASS' if unchanged and not check_types_violated and all(v['worst_slack_ns']>=0 for v in rows.values()) else 'FAIL',
        process=proc,metrics=rows,clocks=['root_clk','gated_clk'],gated_capture_count=len(capture),input_sha256=first,
        check_types_violated=check_types_violated,
        constraint_profile='quarter_cycle_stable_controls_reset_low_v1',
        measurement_level='post_synthesis_no_parasitics_active_clock_probe',power=None)

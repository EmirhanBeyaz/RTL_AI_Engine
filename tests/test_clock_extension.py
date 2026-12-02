"""Real paused-root proof/replay and strict, source-derived Liberty ICG model."""
from copy import deepcopy
import json
import re
from pathlib import Path
import shutil
from types import SimpleNamespace
from uuid import uuid4

import pytest

from rtl_engine.eda_runner import EDARunner,PROJECT,tool_environment
from rtl_engine.execution import sha256
from rtl_engine.liberty_icg import icg_model
from rtl_engine.root_clock_events import ROOT_TIMING,build_root_miter,validate_root_samples
from scripts.run_cv32e40p_clock_extension import run,COVERS


@pytest.fixture(scope='module')
def root_run(tmp_path_factory):
 if not all(shutil.which(n,path=tool_environment()['PATH']) for n in ('yosys','sby','bitwuzla','iverilog','vvp')):
  pytest.skip('Real event tools required')
 return run(PROJECT/'artifacts/clock_extension/tests'/uuid4().hex,timeout=45)


def test_real_all_output_root_stop_proof_and_eight_covers(root_run):
 r=root_run;assert r['status']=='PASS' and r['CG_D']['status']=='PASS'
 p=r['phases']['generic'];assert p['proof']['basecase_passed'] and p['proof']['induction_passed']
 assert p['cover']['status']=='PASS' and p['replays']
 assert all(x['status']=='PASS' and not x['internal_state_forced'] for x in p['replays'])
 log=Path(p['cover']['process']['log']).read_text()
 assert all('cover_'+name in log for name in COVERS)
 assert r['CG_C']=='PARTIAL' and r['full_core_acceptance']=='NOT_RUN'


@pytest.mark.parametrize('name',['synchronous_reset','wake_requires_busy'])
def test_real_parked_negative_is_reachable_and_replayed(root_run,name):
 p=root_run['phases'][name];assert p['status']=='PASS' and p['proof']['status']=='FAIL'
 assert p['replay']['status']=='PASS' and p['replay']['mismatch_steps']
 assert all(p['replay']['samples'][i]['ready'] for i in p['replay']['mismatch_steps'])


def test_existing_f4b_context_cannot_silently_enable_root_stops(root_run):
 context=deepcopy(root_run['proof_context']);context['timing']={'model':'four_phase_global_clock'}
 with pytest.raises(ValueError,match='Explicit pausable-root'):build_root_miter(root_run['ports'],context)


@pytest.mark.parametrize('fault',['phase','advance','ready','reset','constant','gap'])
def test_modified_event_trace_is_rejected(root_run,fault):
 rows=deepcopy(root_run['phases']['generic']['replays'][0]['samples'])
 if fault=='phase':rows[2]['phase']=0
 elif fault=='advance':rows[1]['inputs']['__root_advance']=2
 elif fault=='ready':rows[0]['ready']=1
 elif fault=='reset':rows[0]['inputs']['rst_n']=1
 elif fault=='constant':rows[0]['inputs']['pulp_clock_en_i']=1
 else:rows[1]['step']=8
 with pytest.raises(ValueError):validate_root_samples(rows,root_run['proof_context'])


def test_each_replay_input_and_binary_remains_first_bound(root_run):
 for trial in root_run['phases'].values():
  replays=trial.get('replays',[])+([trial['replay']] if trial.get('replay') else [])
  for replay in replays:
   assert all(sha256(Path(p))==h for p,h in replay['input_sha256'].items())


def test_real_icg_mapping_postmap_and_generated_clock_sta(root_run):
 r=root_run;assert r['CG_E']['status']=='PASS'
 m=r['CG_E']['measurement'];assert m['proof']['basecase_passed'] and m['proof']['induction_passed']
 assert m['model_coverage']['status']=='PASS' and 'CLKGATETST_X1' in m['model_coverage']['used_cell_types']
 assert len(m['gated_capture_ffs'])==8 and len(m['root_capture_ffs'])==2
 assert m['negative']['status']=='FAIL' and m['negative_replay']['status']=='PASS'
 assert all(p['status']=='PASS' for p in m['replays'])
 sta=m['STA'];assert sta['status']=='PASS' and sta['gated_capture_count']==8
 assert all(v['worst_slack_ns']>=0 and v['path_count']>0 for v in sta['metrics'].values())
 assert sta['power'] is None


def test_actual_sta_rejects_missing_generated_clock(root_run,tmp_path):
 original=Path(root_run['directory']);folder=tmp_path/'technology_measurement';folder.mkdir()
 shutil.copyfile(original/'library.lib',tmp_path/'library.lib')
 for name in ('netlist.v','sta.tcl'):shutil.copyfile(original/'technology_measurement'/name,folder/name)
 sdc=(original/'technology_measurement/constraints.sdc').read_text()
 sdc='\n'.join(l for l in sdc.splitlines() if not l.startswith('create_generated_clock'))+'\n'
 (folder/'constraints.sdc').write_text(sdc)
 p=EDARunner(SimpleNamespace(timeout_seconds=15),tmp_path).command(['sta','-exit','technology_measurement/sta.tcl'],'negative_sta.log')
 assert p['status']=='ERROR' and p['returncode']==1
 assert 'Expected root and generated clocks' in Path(p['log']).read_text()


def test_actual_sta_rejects_capture_pulse_violation_with_positive_path_slacks(root_run,tmp_path):
 from scripts.cv32e40p_icg_measurement import run_sta
 original=Path(root_run['directory']);folder=tmp_path/'technology_measurement';folder.mkdir()
 shutil.copyfile(original/'technology_measurement/netlist.v',folder/'netlist.v')
 text=(original/'library.lib').read_text();start=text.index('cell (DFFR_X1)');end=text.index('cell (DFFR_X2)',start)
 body,count=re.subn(r'(related_pin\s*:\s*"CK";\s*timing_type\s*:\s*min_pulse_width;.*?values\s*\(\s*")[^"]+("\s*\))',
                   lambda m:m[1]+'6.0,6.0,6.0'+m[2],text[start:end],flags=re.S)
 assert count==1
 # Isolated negative library: change only the capture clock pulse requirement.
 # Setup/hold path slacks remain positive; this is not a comparable PPA run.
 (tmp_path/'library.lib').write_text(text[:start]+body+text[end:])
 result=run_sta(EDARunner(SimpleNamespace(timeout_seconds=15),tmp_path),root_run['CG_E']['measurement'])
 assert result['process']['returncode']==0 and all(v['worst_slack_ns']>0 for v in result['metrics'].values())
 assert result['status']=='FAIL' and result['check_types_violated']
 log=Path(result['process']['log']).read_text()
 assert re.search(r'/CK \(low\)\s+6\.0+\s+[\d.]+\s+-[\d.]+\s+\(VIOLATED\)',log)


def library():
 tech=json.loads((PROJECT/'configs/technology/nangate45_typical.json').read_text())
 p=(PROJECT/'configs/technology'/tech['liberty_path']).resolve()
 return p,tech


def test_icg_function_is_derived_from_all_real_liberty_binary_rows():
 p,t=library();sv,plan=icg_model(p,t['liberty_sha256'],'CLKGATETST_X1')
 assert len(plan['truth_table'])==8 and plan['area_um2']==3.99
 for row in plan['truth_table']:
  clock,en,scan=row['inputs']
  assert row['next_state']==('N' if clock else 'H' if en or scan else 'L')
 assert 'initial ' not in sv and 'blackbox' not in sv and 'reg IQ;' in sv


@pytest.mark.parametrize('fault',['sha','cell','state','next','function','role'])
def test_unsupported_liberty_model_is_rejected(tmp_path,fault):
 p,t=library();text=p.read_text();digest=t['liberty_sha256'];name='CLKGATETST_X1'
 if fault=='sha':digest='0'*64
 elif fault=='cell':name='missing_cell'
 else:
  start=text.index('cell (CLKGATETST_X1)');end=text.index('cell (CLKGATETST_X2)',start)
  body=text[start:end]
  if fault=='state':body=body.replace('"CK E SE","IQ"','"CK E SE","OTHER"',1)
  elif fault=='next':body=body.replace('H - - : - : N','H - - : - : H',1)
  elif fault=='function':body=body.replace('(IQ & CK)','(IQ | CK)',1)
  else:body=body.replace('clock_gate_test_pin','unsupported_test_pin',1)
  text=text[:start]+body+text[end:];p=tmp_path/'bad.lib';p.write_text(text);digest=sha256(p)
 with pytest.raises(ValueError):icg_model(p,digest,name)

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/environment.sh
include_core_event=0
include_state_boundary=0
if [ "$#" -gt 0 ]; then
  if [ "$#" -ne 1 ] || { [ "$1" != "--include-experimental-core" ] && [ "$1" != "--include-state-boundary" ]; }; then
    printf 'Kullanım: bash scripts/run_checks.sh [--include-experimental-core|--include-state-boundary]\n' >&2
    exit 64
  fi
  include_core_event=1
  if [ "$1" = "--include-state-boundary" ]; then include_state_boundary=1; fi
fi
validation_dir="artifacts/validation/$(date -u +%Y%m%dT%H%M%SZ)_${BASHPID}"
"$RTL_ENGINE_PYTHON" - <<'PY'
import os
from rtl_engine.execution import DiskReserve, DiskReserveError

try:
    expected = int(os.environ.get("RTL_ENGINE_REGRESSION_BUDGET_BYTES", "3000000000"))
    DiskReserve("artifacts/validation").check(expected)
except (ValueError, DiskReserveError) as error:
    raise SystemExit(f"Disk admission failed: {error}") from None
PY
mkdir -p "$validation_dir"
"$RTL_ENGINE_PYTHON" -m pytest -q --basetemp="$validation_dir/workspace" --junitxml="$validation_dir/pytest.xml" 2>&1 | tee "$validation_dir/pytest.log"
"$RTL_ENGINE_PYTHON" - "$validation_dir/pytest.xml" <<'PY'
import sys
import xml.etree.ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
if any(int(suite.get('skipped', 0)) for suite in root.iter('testsuite')):
    raise SystemExit('ERROR: Full validation requires real EDA tests; skipped tests are not accepted.')
PY
bash scripts/run_engine.sh evaluate configs/alu4_validation.json 2>&1 | tee "$validation_dir/alu4.log"
bash scripts/run_engine.sh evaluate configs/mux8_validation.json 2>&1 | tee "$validation_dir/mux8.log"
bash scripts/run_engine.sh evaluate configs/hierarchical_datapath_validation.json 2>&1 | tee "$validation_dir/hierarchical_datapath.log"
bash scripts/run_engine.sh verify-sequential configs/sequential_counter_validation.json 2>&1 | tee "$validation_dir/sequential_counter.log"
bash scripts/run_engine.sh verify-sequential configs/asynchronous_counter_validation.json 2>&1 | tee "$validation_dir/asynchronous_counter.log"
bash scripts/run_cv32e40p_pilot.sh 2>&1 | tee "$validation_dir/cv32e40p_pilot.log"
bash scripts/run_cv32e40p_sequential.sh 2>&1 | tee "$validation_dir/cv32e40p_sequential.log"
bash scripts/run_cv32e40p_clock_gate.sh 2>&1 | tee "$validation_dir/cv32e40p_clock_gate.log"
bash scripts/run_cv32e40p_sleep.sh 2>&1 | tee "$validation_dir/cv32e40p_sleep.log"
bash scripts/run_ppa_checks.sh 2>&1 | tee "$validation_dir/ppa.log"
bash scripts/run_cv32e40p_decoder.sh 2>&1 | tee "$validation_dir/cv32e40p_decoder.log"
"$RTL_ENGINE_PYTHON" - <<'PY' 2>&1 | tee "$validation_dir/cv32e40p_integration.log"
import json
from pathlib import Path
from scripts.run_cv32e40p_integration import run_integration
decoder=json.loads(Path('artifacts/platforms/cv32e40p_decoder/latest.json').read_text())
sleep=json.loads(Path('artifacts/platforms/cv32e40p_sleep/latest.json').read_text())
result=run_integration('artifacts/platforms/cv32e40p_integration','artifacts/experiments/index.sqlite3',
                       decoder_result=decoder['result_path'],sleep_result=sleep['result_path'])
if result['status'] != 'PASS_WITH_WARNINGS':
    raise SystemExit('ERROR: CG-C inventory/context-leaf feasibility failed; inspect native logs.')
PY
if [ "$include_core_event" -eq 1 ]; then
  "$RTL_ENGINE_PYTHON" - <<'PY' 2>&1 | tee "$validation_dir/cv32e40p_core_event.log"
import json
from pathlib import Path
from scripts.run_cv32e40p_core_event import run_core_event
dependency=json.loads(Path('artifacts/platforms/cv32e40p_integration/latest.json').read_text())
result=run_core_event('artifacts/platforms/cv32e40p_core_event','artifacts/experiments/index.sqlite3',integration_result=dependency['result_path'])
if result['status']=='ERROR' or result['integrity_status']=='ERROR':
    raise SystemExit('ERROR: Core event infrastructure/tool/source failure; inspect native logs.')
PY
fi
if [ "$include_state_boundary" -eq 1 ]; then
  "$RTL_ENGINE_PYTHON" - <<'PY' 2>&1 | tee "$validation_dir/cv32e40p_state_boundary.log"
import json
from pathlib import Path
from scripts.run_cv32e40p_state_boundary import run_state_boundary
dependency=json.loads(Path('artifacts/platforms/cv32e40p_core_event/latest.json').read_text())
result=run_state_boundary('artifacts/platforms/cv32e40p_state_boundary','artifacts/experiments/index.sqlite3',event_result=dependency['result_path'])
if result['status']!='PASS':
    raise SystemExit('ERROR: State-boundary engineering/controls incomplete; this does not classify core equivalence.')
PY
fi
bash scripts/run_engine.sh list --limit 10 > "$validation_dir/history.json"
"$RTL_ENGINE_PYTHON" - "$validation_dir" "$include_core_event" "$include_state_boundary" <<'PY'
from pathlib import Path
import json,sys
from rtl_engine.experiment_store import ExperimentStore
directory=Path(sys.argv[1]).resolve()
store=ExperimentStore('artifacts/experiments/index.sqlite3')
history=store.list(100)
selected={name:next(row for row in history if row['name']==name) for name in ['alu4_validation','mux8_validation','hierarchical_datapath_validation','sequential_counter_validation','asynchronous_counter_validation','cv32e40p_obi_sequential_validation']}
assert all(row['status']=='PASS' for row in selected.values())
pilot=json.loads(Path('artifacts/platforms/cv32e40p/latest.json').read_text())
assert pilot['status'] in {'PASS','PASS_WITH_WARNINGS'}, pilot
sequential_pilot=json.loads(Path('artifacts/platforms/cv32e40p_sequential/latest.json').read_text())
assert sequential_pilot['status']=='PASS', sequential_pilot
clock_gate=json.loads(Path('artifacts/platforms/cv32e40p_clock_gate/latest.json').read_text())
assert clock_gate['status'] in {'PASS','PASS_WITH_WARNINGS'}, clock_gate
sleep=json.loads(Path('artifacts/platforms/cv32e40p_sleep/latest.json').read_text())
assert sleep['status'] in {'PASS','PASS_WITH_WARNINGS'}, sleep
ppa=json.loads(Path('artifacts/ppa/latest.json').read_text())
assert ppa['status']=='PASS', ppa
decoder=json.loads(Path('artifacts/platforms/cv32e40p_decoder/latest.json').read_text())
assert decoder['status'] in {'PASS','PASS_WITH_WARNINGS'}, decoder
integration=json.loads(Path('artifacts/platforms/cv32e40p_integration/latest.json').read_text())
assert integration['status']=='PASS_WITH_WARNINGS', integration
baseline={'schema_version':2,'status':pilot['status'],'validation_scope':'Accepted baseline regressions and test controls; full-core event equivalence is separate',
          'validation_directory':str(directory),'experiments':selected,'platform_pilot':pilot,'sequential_platform_pilot':sequential_pilot,'clock_gate_pilot':clock_gate,'sleep_pilot':sleep,'ppa':ppa,'decoder_pilot':decoder,'core_integration_pilot':integration}
(directory/'baseline_summary.json').write_text(json.dumps(baseline,indent=2)+'\n')
Path('artifacts/validation/latest.json').write_text(json.dumps(baseline,indent=2)+'\n')
result={**baseline,'baseline_regression_status':baseline['status'],'experimental_core_event':{'status':'NOT_RUN'}}
result['state_boundary_validation']={'status':'NOT_RUN'}
if sys.argv[3]=='1':
    result['state_boundary_validation']=json.loads(Path('artifacts/platforms/cv32e40p_state_boundary/latest.json').read_text())
if sys.argv[2]=='1':
    core_event=json.loads(Path('artifacts/platforms/cv32e40p_core_event/latest.json').read_text())
    result['experimental_core_event']=core_event
    result['status']=baseline['status'] if core_event['status']=='PASS' else core_event['status']
    result['validation_scope']='Baseline regressions plus experimental full-core event proof; incomplete proof does not pass'
(directory/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
Path('artifacts/validation/latest_attempt.json').write_text(json.dumps(result,indent=2)+'\n')
print('Temel kontroller:',baseline['status'],'; çekirdek olay deneyi:',result['experimental_core_event']['status'],flush=True)
if result['status'] in {'TIMEOUT','UNKNOWN'}:
    raise SystemExit(2)
if result['status'] in {'ERROR','FAIL'}:
    raise SystemExit(1)
PY
printf 'Doğrulama tamamlandı. Kayıtlar: %s\n' "$validation_dir"

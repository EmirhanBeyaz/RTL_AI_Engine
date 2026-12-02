"""Real EQY/SBY backend regressions retained from the initial validation flow."""
from pathlib import Path
import shutil

import pytest

from rtl_engine.eda_runner import tool_environment
from rtl_engine.equivalence_results import classify_eqy
from rtl_engine.execution import run_command

PROJECT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('case,expected', [
    ('sat_pass','PASS'), ('sat_fail','FAIL'), ('sby_pass','PASS'),
    ('unknown','UNKNOWN'), ('error','ERROR'), ('timeout','TIMEOUT'),
])
def test_real_formal_backend_outcomes(tmp_path, case, expected):
    env = tool_environment()
    required = ['eqy','yosys','sby','bitwuzla','make']
    if not all(shutil.which(tool, path=env['PATH']) for tool in required):
        pytest.skip('Real EQY/SBY/Bitwuzla toolchain unavailable')
    for name, command in [('eqy',['eqy','--version']), ('sby',['sby','--version']), ('bitwuzla',['bitwuzla','--version'])]:
        probe = run_command(command, tmp_path, tmp_path/f'{name}_version.log', env=env)
        assert probe['status']=='PASS'
    reference = PROJECT/'benchmarks/alu4/reference.sv'
    candidate = PROJECT/'benchmarks/alu4'/('incorrect_shift.sv' if case=='sat_fail' else 'shared_arithmetic.sv')
    shutil.copyfile(reference, tmp_path/'reference.sv')
    shutil.copyfile(candidate, tmp_path/'candidate.sv')
    gold = 'intentional_missing.sv' if case=='error' else 'reference.sv'
    strategy = 'use dummy' if case=='unknown' else 'use sat\ndepth 10'
    if case=='sby_pass':
        strategy='use sby\nengine smtbmc bitwuzla\ndepth 10\ntimeout 60'
    config=tmp_path/'equivalence.eqy'
    config.write_text(f'[gold]\nread_verilog -sv {gold}\nprep -top alu4\n\n[gate]\nread_verilog -sv candidate.sv\nprep -top alu4\n\n[strategy proof]\n{strategy}\n')
    result=run_command(['eqy','-d','proof','equivalence.eqy'], tmp_path, tmp_path/'eqy.log',
                       timeout=0.001 if case=='timeout' else 120, env=env)
    classified=classify_eqy(tmp_path/'proof',result['returncode'],timed_out=result['status']=='TIMEOUT')
    assert classified['status']==expected,classified
    if expected=='FAIL':
        assert classified['counterexamples']
    if expected=='UNKNOWN':
        assert classified['root_fail'] and not classified['counterexamples']

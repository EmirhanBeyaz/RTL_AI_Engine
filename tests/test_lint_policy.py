"""Source-pinned lint acceptance must retain warnings and never relax other diagnostics."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import shutil

import pytest

from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import EDARunner, PROJECT, tool_environment
from rtl_engine.lint_policy import load_lint_policy
from rtl_engine.source_snapshot import create_snapshot


@pytest.fixture(scope='module')
def source():
    return load_config(PROJECT/'configs/cv32e40p_compressed_decoder_rv32imc.json')


@pytest.mark.parametrize('case',['strict','accepted','count_exceeded','wrong_file'])
def test_real_lint_accepts_only_pinned_diagnostics(tmp_path,source,case):
    env=tool_environment()
    if not shutil.which('verilator',path=env['PATH']):pytest.skip('Real Verilator unavailable')
    policy=deepcopy(source.lint_policy)
    if case=='strict':policy=None
    if case=='count_exceeded':policy['waivers'][0]['max_count']=144
    if case=='wrong_file':policy['waivers'][0]['file']='rtl/cv32e40p_compressed_decoder.sv'
    config=replace(source,lint_policy=policy)
    snapshot=create_snapshot(config.reference,tmp_path,'reference')
    result=EDARunner(config,tmp_path,env=env).lint('reference',snapshot)
    assert result['process_status']=='PASS' and result['warning_count']==145
    assert not result['lint_clean'] and result['diagnostics'][0]['line']==37
    assert result['diagnostics'][0]['file']=='inputs/reference/rtl/include/cv32e40p_pkg.sv'
    if case=='accepted':
        assert result['status']=='PASS_WITH_WARNINGS' and len(result['accepted_warnings'])==145
        assert not result['unaccepted_warnings']
    else:
        assert result['status']=='ERROR' and result['unaccepted_warnings']


@pytest.mark.parametrize('field,value',[('code','LATCH'),('file','rtl/absent.sv'),('source_sha256','0'*64),
                                      ('max_count',True),('reason',''),('max_count',0)])
def test_unsafe_or_stale_lint_waiver_is_rejected(source,field,value):
    policy=deepcopy(source.lint_policy);policy['waivers'][0][field]=value
    with pytest.raises(ValueError):load_lint_policy(policy,source.reference)


def test_missing_lint_tool_is_not_accepted_by_waiver(tmp_path,source):
    snapshot=create_snapshot(source.reference,tmp_path,'reference')
    result=EDARunner(source,tmp_path,env={'PATH':'/nonexistent'}).lint('reference',snapshot)
    assert result['status']=='ERROR' and result['process_status']=='ERROR' and not result['lint_clean']


def test_accepted_package_warning_does_not_hide_new_logic_warning(tmp_path,source):
    if not shutil.which('verilator',path=tool_environment()['PATH']):pytest.skip('Real Verilator unavailable')
    changed=tmp_path/'modified.sv'
    member=source.reference.members[1]
    changed.write_text(member.path.read_text().replace('import cv32e40p_pkg::*;',
                       'import cv32e40p_pkg::*;\nlogic diagnostic_probe;\nassign diagnostic_probe = instr_i[0];'))
    sources=replace(source.reference,members=(source.reference.members[0],replace(member,path=changed)))
    snapshot=create_snapshot(sources,tmp_path,'candidate')
    result=EDARunner(source,tmp_path).lint('candidate',snapshot)
    assert result['process_status']=='PASS' and result['status']=='ERROR'
    assert any(r['code']=='UNUSEDSIGNAL' for r in result['unaccepted_warnings'])
    assert len([r for r in result['accepted_warnings'] if r['code']=='UNUSEDPARAM'])==145


@pytest.mark.parametrize('case',['missing','disagree','wrong_width','unknown','later_unknown'])
def test_incomplete_partition_vectors_are_never_filled_with_zero(tmp_path,source,case):
    # Parser fixtures reject unusable vectors before any EDA invocation.
    declarations='$var wire 2 v0 __pi_instr_i__1_0 $end\n'
    values='b00 v0\n'
    if case!='missing':
        width=16 if case=='wrong_width' else 32
        declarations+=f'$var wire {width} v1 gold.instr_i $end\n$var wire {width} v2 gate.instr_i $end\n'
        values+=f'b{("x"*width) if case=="unknown" else ("0"*width)} v1\n'
        values+=f'b{("0"*(width-1)+"1") if case=="disagree" else ("0"*width)} v2\n'
        if case=='later_unknown':values+=f'b{"x"*width} v1\n'
    (tmp_path/'trace.vcd').write_text(declarations+'$enddefinitions $end\n#1\n'+values)
    ports={'instr_i':{'direction':'input','width':32},'instr_o':{'direction':'output','width':32}}
    result=EDARunner(source,tmp_path).replay('fixture',None,None,ports,{'workdir':str(tmp_path),'counterexamples':['trace.vcd']})
    assert result['status']=='UNKNOWN'
    assert not list(tmp_path.glob('replay*'))

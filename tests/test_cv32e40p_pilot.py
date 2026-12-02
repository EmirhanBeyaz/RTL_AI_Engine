"""Source integrity checks and diagnostic parsing; no fabricated EDA success."""
import json
from pathlib import Path
import shutil

import pytest

from rtl_engine.eda_runner import PROJECT
from scripts.run_cv32e40p_pilot import lint_diagnostics, run_pilot, verify_checkout


def source_lock():
    return json.loads((PROJECT / "configs/cv32e40p_source.lock.json").read_text())


def test_real_upstream_checkout_matches_pinned_revision_and_all_files(tmp_path):
    lock = source_lock()
    result = verify_checkout(PROJECT / lock["directory"], lock, tmp_path)
    assert result["status"] == "PASS"
    assert result["commit"] == result["tag_commit"] == lock["commit"]
    assert result["verified_files"] == lock["tracked_file_count"]


def test_wrong_git_revision_is_rejected(tmp_path):
    lock = source_lock()
    lock["commit"] = "0" * 40
    with pytest.raises(ValueError, match="differs from the pinned"):
        verify_checkout(PROJECT / lock["directory"], lock, tmp_path)


def test_reusing_source_verification_cannot_overwrite_first_command_metadata(tmp_path):
    from rtl_engine.execution import sha256
    lock = source_lock()
    verify_checkout(PROJECT / lock['directory'], lock, tmp_path)
    before = {p.name: sha256(p) for p in tmp_path.iterdir() if p.is_file()}
    assert 'commit.command.json' in before
    with pytest.raises(ValueError, match='Refusing to overwrite'):
        verify_checkout(PROJECT / lock['directory'], lock, tmp_path)
    assert {p.name: sha256(p) for p in tmp_path.iterdir() if p.is_file()} == before


def test_existing_unrelated_evidence_stops_before_any_git_log_write(tmp_path):
    p = tmp_path / 'previous_record.json';p.write_text('{"status":"TIMEOUT"}\n')
    before = p.read_bytes();lock = source_lock()
    with pytest.raises(ValueError, match='fresh log directory'):
        verify_checkout(PROJECT / lock['directory'], lock, tmp_path)
    assert p.read_bytes() == before and list(tmp_path.iterdir()) == [p]


@pytest.mark.parametrize('precreated', [False, True])
def test_concurrent_source_checks_cannot_share_an_empty_evidence_directory(tmp_path, monkeypatch, precreated):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from scripts import run_cv32e40p_pilot as pilot
    from rtl_engine.execution import sha256
    logs = tmp_path / 'logs'
    if precreated: logs.mkdir()
    entered, release = Event(), Event()
    original = pilot.run_command
    commands = []

    def paused_command(arguments, cwd, log, *args, **kwargs):
        commands.append(Path(log).name)
        if Path(log).name == 'commit.log':
            entered.set()
            assert release.wait(15), 'Source-check test release timed out'
        return original(arguments, cwd, log, *args, **kwargs)

    monkeypatch.setattr(pilot, 'run_command', paused_command)
    lock = source_lock()
    with ThreadPoolExecutor(max_workers=2) as pool:
        owner = pool.submit(verify_checkout, PROJECT / lock['directory'], lock, logs)
        try:
            assert entered.wait(10)
            contender = pool.submit(verify_checkout, PROJECT / lock['directory'], lock, logs)
            with pytest.raises(ValueError, match='fresh log directory'):
                contender.result(timeout=5)
        finally:
            release.set()
        assert owner.result(timeout=20)['status'] == 'PASS'
    assert len(commands) == 6 and commands.count('commit.log') == 1
    claim = json.loads((logs / '.source_verification.claim.json').read_text())
    assert claim['kind'] == 'source_verification_claim'
    first = {p.name: sha256(p) for p in logs.iterdir()}
    with pytest.raises(ValueError, match='Refusing to overwrite'):
        verify_checkout(PROJECT / lock['directory'], lock, logs)
    assert {p.name: sha256(p) for p in logs.iterdir()} == first


def test_parent_path_alias_cannot_bypass_active_evidence_claim(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from scripts import run_cv32e40p_pilot as pilot
    entered, release = Event(), Event()
    original = pilot.run_command
    real = tmp_path / 'real';real.mkdir()
    alias = tmp_path / 'alias';alias.symlink_to(real, target_is_directory=True)
    lock = source_lock()

    def paused(arguments, cwd, log, *args, **kwargs):
        if Path(log).name == 'commit.log':
            entered.set();assert release.wait(15)
        return original(arguments, cwd, log, *args, **kwargs)

    monkeypatch.setattr(pilot, 'run_command', paused)
    with ThreadPoolExecutor(max_workers=1) as pool:
        owner = pool.submit(verify_checkout, PROJECT / lock['directory'], lock, real / 'logs')
        try:
            assert entered.wait(10)
            with pytest.raises(ValueError, match='fresh log directory'):
                verify_checkout(PROJECT / lock['directory'], lock, alias / 'logs')
        finally: release.set()
        assert owner.result(timeout=20)['status'] == 'PASS'


@pytest.mark.parametrize('dangling', [False, True])
def test_symlink_log_directory_is_rejected_without_touching_its_target(tmp_path, dangling):
    target = tmp_path / 'target'
    if not dangling:target.mkdir()
    alias = tmp_path / 'logs';alias.symlink_to(target, target_is_directory=True)
    lock = source_lock()
    with pytest.raises(ValueError, match='Refusing to overwrite'):
        verify_checkout(PROJECT / lock['directory'], lock, alias)
    assert alias.is_symlink()
    assert not target.exists() if dangling else not list(target.iterdir())


def test_interrupted_source_check_keeps_its_claim_before_any_git_log(tmp_path, monkeypatch):
    from scripts import run_cv32e40p_pilot as pilot
    lock = source_lock()
    def interrupted(*args, **kwargs):raise OSError('Simulated interruption before command launch')
    monkeypatch.setattr(pilot, 'run_command', interrupted)
    with pytest.raises(OSError, match='Simulated interruption'):
        verify_checkout(PROJECT / lock['directory'], lock, tmp_path)
    claim = tmp_path / '.source_verification.claim.json';first = claim.read_bytes()
    assert list(tmp_path.iterdir()) == [claim]
    with pytest.raises(ValueError, match='Refusing to overwrite'):
        verify_checkout(PROJECT / lock['directory'], lock, tmp_path)
    assert claim.read_bytes() == first


def test_existing_log_file_is_preserved(tmp_path):
    log = tmp_path / 'logs';log.write_text('existing evidence\n')
    lock = source_lock()
    with pytest.raises(ValueError, match='Refusing to overwrite'):
        verify_checkout(PROJECT / lock['directory'], lock, log)
    assert log.read_text() == 'existing evidence\n'


def test_wrong_file_digest_is_rejected_even_when_git_is_clean(tmp_path):
    lock = source_lock()
    lock["file_sha256"]["rtl/cv32e40p_popcnt.sv"] = "0" * 64
    with pytest.raises(ValueError, match="Pinned source hash differs"):
        verify_checkout(PROJECT / lock["directory"], lock, tmp_path)


def test_modified_upstream_file_is_rejected_before_eda(tmp_path):
    lock = source_lock()
    repository = tmp_path / "checkout"
    shutil.copytree(PROJECT / lock["directory"], repository)
    path = repository / "rtl/cv32e40p_popcnt.sv"
    path.write_text(path.read_text() + "\n// Unapproved local modification\n")
    with pytest.raises(ValueError, match="local changes"):
        verify_checkout(repository, lock, tmp_path / "logs")


def test_missing_checkout_is_error(tmp_path):
    with pytest.raises(ValueError, match="checkout is missing"):
        verify_checkout(tmp_path / "absent", source_lock(), tmp_path / "logs")


@pytest.mark.parametrize("process_status", ["PASS", "ERROR", "TIMEOUT"])
def test_warning_parser_never_hides_diagnostics_or_tool_failures(tmp_path, process_status):
    log = tmp_path / "parser_fixture.log"
    log.write_text("%Warning-UNOPTFLAT: fixture.sv:1:1: example\n"
                   "%Warning-WIDTHTRUNC: fixture.sv:2:1: example\n")
    result = lint_diagnostics({"status": process_status, "log": str(log)})
    assert result["status"] == ("WARNINGS" if process_status == "PASS" else process_status)
    assert result["process_status"] == process_status
    assert result["warning_count"] == 2 and not result["lint_clean"]
    assert result["warnings_by_type"] == {"UNOPTFLAT": 1, "WIDTHTRUNC": 1}


def test_clean_lint_requires_success_and_no_warnings(tmp_path):
    log = tmp_path / "parser_fixture.log"
    log.write_text("")
    assert lint_diagnostics({"status": "PASS", "log": str(log)})["lint_clean"]
    assert not lint_diagnostics({"status": "ERROR", "log": str(log)})["lint_clean"]


def test_missing_eda_tools_cannot_mark_core_or_block_as_proven(tmp_path):
    database = tmp_path / "experiments.sqlite3"
    result = run_pilot(PROJECT / "configs/cv32e40p_pilot.json", tmp_path / "runs", database,
                       env={"PATH": "/nonexistent"})
    assert result["status"] == "ERROR"
    assert result["stages"]["source"]["status"] == "PASS"
    assert result["stages"]["tools"]["status"] == "ERROR"
    assert all(result["stages"][name]["status"] == "SKIPPED"
               for name in ["lint", "elaboration", "synthesis", "block"])
    assert result["core_equivalence"]["status"] == "NOT_RUN"
    assert result["physical_ppa"]["status"] == "NOT_RUN"
    assert not database.exists()

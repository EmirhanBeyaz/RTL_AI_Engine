"""Release bootstrap and diagnostics fail closed without real secret material."""
import os
from types import SimpleNamespace

import pytest

from scripts.release_cli import configure, controller, identity, token_file
from scripts.release_doctor import database, program


def test_release_token_is_idempotent_and_private(tmp_path):
    state = tmp_path / "private"
    with controller(state):
        token = token_file(state, create=True)
        assert token and token_file(state, create=True) == token
    assert (state / "api.token").stat().st_mode & 0o777 == 0o600
    (state / "api.token").chmod(0o644)
    with pytest.raises(ValueError, match="private file"):
        token_file(state)


def test_release_never_reads_linked_secret(tmp_path):
    target = tmp_path / "outside"
    target.write_text("unchanged")
    (tmp_path / "api.token").symlink_to(target)
    with pytest.raises(OSError):
        token_file(tmp_path)
    assert target.read_text() == "unchanged"


def test_release_tools_distinguish_missing_and_incompatible():
    assert program("tool-name-with-no-executable", "--version", "unset")["status"] == "MISSING"
    assert program("bash", "--version", "deliberately-incompatible")["status"] == "INCOMPATIBLE"


def test_release_does_not_treat_absent_database_as_healthy(tmp_path):
    assert database(tmp_path / "missing.sqlite3") == {"status": "NOT_INITIALIZED"}
    database_file = tmp_path / "invalid.sqlite3"
    database_file.write_bytes(b"deliberately invalid database")
    assert database(database_file)["status"] == "ERROR"


def test_release_rejects_bad_capacity_before_configuration():
    with pytest.raises(ValueError, match="Queue capacity"):
        configure(SimpleNamespace(capacity=0))
    assert identity(os.getpid())["start_ticks"] > 0

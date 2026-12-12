"""Verify a complete archive, deduplication and independent SHA-bound restoration."""

import pytest

from scripts.storage_maintenance import pack_batch, restore


def test_archive_deduplicates_contents_and_restores_independent_inodes(tmp_path):
    artifacts = tmp_path / "artifacts"
    vault = artifacts / "vault"
    vault.mkdir(parents=True)
    rows = []
    for file in (artifacts / "first.il", artifacts / "second.il"):
        file.write_text("Native synthesis intermediate\n")
        info = file.stat()
        rows.append({"path": file.relative_to(tmp_path).as_posix(), "size": info.st_size,
                     "allocated": info.st_blocks * 512, "mtime_ns": info.st_mtime_ns,
                     "class": "unit-test-scratch"})
    receipt = pack_batch(tmp_path, vault, 1, rows)
    assert receipt["state"] == "COMPLETE" and receipt["deduplicated_members"] == 1
    first, second = (tmp_path / row["path"] for row in rows)
    assert not first.exists() and not second.exists()
    manifest = vault / "batch-001.json"
    restore(manifest, tmp_path, [rows[1]["path"]])
    assert not first.exists() and second.is_file()
    restore(manifest, tmp_path, [])
    assert first.read_bytes() == second.read_bytes()
    assert first.stat().st_ino != second.stat().st_ino
    assert first.stat().st_mtime_ns == rows[0]["mtime_ns"]
    second.write_text("Local edit")
    with pytest.raises(FileExistsError):
        restore(manifest, tmp_path, [])
    assert second.read_text() == "Local edit"


def test_archive_verification_failure_preserves_original(tmp_path, monkeypatch):
    artifacts = tmp_path / "artifacts"
    vault = artifacts / "vault"
    vault.mkdir(parents=True)
    file = artifacts / "work.il"
    file.write_text("Native synthesis intermediate\n")
    info = file.stat()

    def fail(*_):
        raise ValueError("controlled digest mismatch")

    monkeypatch.setattr("scripts.storage_maintenance.verify_archive", fail)
    with pytest.raises(ValueError, match="controlled digest mismatch"):
        pack_batch(tmp_path, vault, 1, [{"path": "artifacts/work.il", "size": info.st_size,
                                         "allocated": info.st_blocks * 512, "mtime_ns": info.st_mtime_ns}])
    assert file.is_file() and not list(vault.glob("batch-*"))

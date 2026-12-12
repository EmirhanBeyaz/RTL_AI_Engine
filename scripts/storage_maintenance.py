"""Pack explicitly reviewed intermediate files and restore independent copies by SHA-256."""
import argparse
from collections import defaultdict
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tarfile
import tempfile

from rtl_engine.execution import save_json, sha256

BATCH_BYTES = 384 * 2**20
MAINTENANCE_RESERVE = 800_000_000


def artifact_path(root, name):
    relative = Path(name)
    if (not name.startswith("artifacts/") or relative.as_posix() != name
            or any(part in (".", "..") for part in relative.parts) or "\n" in name):
        raise ValueError("Expected a canonical path inside artifacts")
    path = root / relative
    if path.resolve() != path:
        raise ValueError(f"Symbolic link in artifact path: {name}")
    return path


def original_stat(path, item):
    found = path.lstat()
    if (not stat.S_ISREG(found.st_mode) or found.st_nlink != 1 or found.st_size != item["size"]
            or found.st_mtime_ns != item["mtime_ns"]):
        raise ValueError(f"Input changed since the review: {path}")
    return found


@contextmanager
def archive_stream(archive):
    with subprocess.Popen(["zstd", "-dc", archive], stdout=subprocess.PIPE) as decoder:
        try:
            with tarfile.open(fileobj=decoder.stdout, mode="r|") as tar:
                yield tar
            decoder.stdout.read()
            if decoder.wait():
                raise ValueError(f"Compressed archive is damaged: {archive}")
        finally:
            decoder.stdout.close()
            if decoder.poll() is None:
                decoder.terminate()


def verify_archive(archive, objects):
    subprocess.run(["zstd", "-tq", archive], check=True)
    remaining = set(objects)
    with archive_stream(archive) as tar:
        for member in tar:
            if not member.isfile() or member.name not in remaining or member.size != objects[member.name]["size"]:
                raise ValueError(f"Unexpected archive member: {member.name}")
            with tar.extractfile(member) as raw:
                if hashlib.file_digest(raw, "sha256").hexdigest() != objects[member.name]["sha256"]:
                    raise ValueError(f"Member digest mismatch: {member.name}")
            remaining.remove(member.name)
    if remaining:
        raise ValueError("Archive members are missing")
    sample = next(iter(objects))
    with subprocess.Popen(["tar", "-I", "zstd", "-xOf", archive, "--", sample], stdout=subprocess.PIPE) as extract:
        if hashlib.file_digest(extract.stdout, "sha256").hexdigest() != objects[sample]["sha256"] or extract.wait():
            raise ValueError("Independent GNU tar extraction failed")
    return sample


def durable_receipt(path, data):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        save_json(staged, data)
        with staged.open("rb") as stream:
            os.fsync(stream.fileno())
        staged.replace(path)
    parent = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


def pack_batch(root, output, number, batch):
    free = shutil.disk_usage(root).free
    if free - sum(row["allocated"] for row in batch) < MAINTENANCE_RESERVE:
        raise ValueError("The batch could exceed the maintenance disk reserve")
    entries, members, digests = {}, {}, {}
    for item in batch:
        name = item["path"]
        path = artifact_path(root, name)
        state = original_stat(path, item)
        digest = sha256(path)
        member = digests.setdefault(digest, name)
        entries[name] = {**item, "sha256": digest, "member": member, "mode": stat.S_IMODE(state.st_mode)}
        members.setdefault(member, {"sha256": digest, "size": state.st_size})
    base = output / f"batch-{number:03d}"
    archive = base.with_suffix(".tar.zst")
    receipt = base.with_suffix(".json")
    if archive.exists() or receipt.exists():
        raise ValueError(f"Batch already exists: {base}")
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        staged = Path(tmp) / "batch.tar.zst"
        names = Path(tmp) / "members.txt"
        names.write_text("".join(name + "\n" for name in members))
        with staged.open("xb") as compressed, subprocess.Popen(
                ["tar", "--verbatim-files-from", "--no-recursion", "-cf", "-", "-T", names],
                cwd=root, stdout=subprocess.PIPE) as tar:
            subprocess.run(["zstd", "-T2", "-3", "-q"], stdin=tar.stdout, stdout=compressed, check=True)
            if tar.wait():
                raise ValueError("Cannot create TAR archive")
        sample = verify_archive(staged, members)
        archive_sha = sha256(staged)
        with staged.open("rb") as stream:
            os.fsync(stream.fileno())
        staged.rename(archive)
    record = {"schema_version": 1, "action": "ARCHIVE", "state": "VERIFIED_PENDING_UNLINK",
              "archive": archive.name, "archive_sha256": archive_sha, "objects": members, "entries": entries,
              "verified_member_count": len(members), "independent_extract_member": sample,
              "available_before": free, "archive_bytes": archive.stat().st_blocks * 512,
              "deduplicated_members": len(entries) - len(members)}
    durable_receipt(receipt, record)
    for name, item in entries.items():
        path = artifact_path(root, name)
        original_stat(path, item)
        if sha256(path) != item["sha256"]:
            raise ValueError(f"Original changed after verification: {name}")
        path.unlink()
    record.update(state="COMPLETE", available_after=shutil.disk_usage(root).free)
    record["archived_allocated_bytes"] = sum(item["allocated"] for item in entries.values())
    durable_receipt(receipt, record)
    return record


def pack(root, output, items):
    output.mkdir(parents=True, exist_ok=True)
    if not output.is_relative_to(root / "artifacts"):
        raise ValueError("Place the archive vault inside the project artifacts directory")
    if len({item["path"] for item in items}) != len(items):
        raise ValueError("Duplicate paths in reviewed plan")
    with (output / ".maintenance.lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        batch, size = [], 0
        number = 1 + max((int(path.stem.split("-")[-1]) for path in output.glob("batch-*.json")), default=0)
        for item in [*items, None]:
            if batch and (item is None or size + item["allocated"] > BATCH_BYTES):
                result = pack_batch(root, output, number, batch)
                print(f"{number:03d}: {len(batch)} paths, {result['deduplicated_members']} duplicate objects, "
                      f"{(result['available_after'] - result['available_before']) / 2**20:.1f} MiB gained", flush=True)
                number += 1
                batch, size = [], 0
            if item is not None:
                batch.append(item)
                size += item["allocated"]


def restore(receipt, root, selected):
    record = json.loads(receipt.read_text())
    archive = receipt.parent / record["archive"]
    if not archive.resolve().is_relative_to(receipt.parent.resolve()) or sha256(archive) != record["archive_sha256"]:
        raise ValueError("Archive differs from the verified receipt")
    grouped = defaultdict(list)
    for name in selected or record["entries"]:
        item = record["entries"][name]
        path = artifact_path(root, name)
        if path.exists():
            if path.is_file() and sha256(path) == item["sha256"]:
                continue
            raise FileExistsError(path)
        grouped[item["member"]].append((path, item))
    with archive_stream(archive) as tar:
        for member in tar:
            if member.name not in grouped:
                continue
            destinations = grouped.pop(member.name)
            for index, (target, item) in enumerate(destinations):
                target.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=target.parent) as data:
                    source = tar.extractfile(member) if index == 0 else destinations[0][0].open("rb")
                    with source:
                        shutil.copyfileobj(source, data)
                    data.flush()
                    if sha256(Path(data.name)) != item["sha256"]:
                        raise ValueError(f"Restored data failed SHA-256: {target}")
                    os.chmod(data.name, item["mode"])
                    os.utime(data.name, ns=(item["mtime_ns"], item["mtime_ns"]))
                    os.fsync(data.fileno())
                    # Publish without replacing a live file. Each restored path has its own inode.
                    os.link(data.name, target)
    if grouped:
        raise ValueError("Requested archive objects were not restored")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="mode", required=True)
    create = commands.add_parser("pack")
    create.add_argument("plan", type=Path)
    create.add_argument("vault", type=Path)
    extract = commands.add_parser("restore")
    extract.add_argument("receipt", type=Path)
    extract.add_argument("paths", nargs="*")
    args = parser.parse_args()
    if args.mode == "pack":
        pack(args.root.resolve(), args.vault.resolve(), json.loads(args.plan.read_text()))
    else:
        restore(args.receipt.resolve(), args.root.resolve(), args.paths)


if __name__ == "__main__":
    main()

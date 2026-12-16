"""Build and verify a small versioned source bundle from a clean Git commit."""
import argparse
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import subprocess
import tarfile

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import DiskReserve, save_json, sha256 as file_sha256

MANIFEST = "RELEASE_MANIFEST.json"
BUDGET = 16 * 2**20
PUBLISHED = ("artifacts/README.md", "artifacts/published/academic-demo.json")
SOURCE = (".gitignore", "AGENTS.md", "README.md", "requirements-dev.txt", *PUBLISHED,
          "benchmarks", "configs", "docs", "frontend", "platforms", "rtl_engine", "scripts", "tests", "third_party")
LOCKS = ("configs/eda_toolchain.lock.json", "configs/cv32e40p_source.lock.json",
         "configs/sv2v_source.lock.json", "configs/technology/nangate45_typical.json",
         "configs/demo_local_model.lock.json", "configs/demo_local_reviewer.lock.json",
         "configs/academic_demo_ec18.json", "requirements-dev.txt", "frontend/package.json")


def git(*args):
    return subprocess.check_output(["git", "-C", str(PROJECT), *args])


def inventory(pack, *, allow_published=False):
    members, files, used = {}, {}, 0
    for member in pack:
        path = PurePosixPath(member.name)
        if not path.parts or path.is_absolute() or ".." in path.parts:
            raise ValueError("Unsafe bundle member path")
        if member.isdir():
            continue
        if (not member.isfile() or member.name in members or member.name in {".", ".."}
                or path.parts[0] in {".tools", ".venv", ".git", ".cache"} or member.size > BUDGET - used):
            raise ValueError("Unexpected or oversized bundle member")
        if (path.parts[0] == "artifacts" and member.name not in PUBLISHED
                and not (allow_published and path.parts[:2] == ("artifacts", "published"))):
            raise ValueError("Local artifact data cannot enter the bundle")
        with pack.extractfile(member) as stream:
            files[member.name] = stream.read(BUDGET - used + 1)
        members[member.name] = member
        used += member.size
    return members, files


def verify(path):
    with tarfile.open(path, "r:gz") as archive:
        members, files = inventory(archive)
    manifest = json.loads(files.pop(MANIFEST))
    if (manifest["schema_version"] != 1 or manifest["working_tree"] != "clean" or
            files.keys() != manifest["files"].keys()):
        raise ValueError("Bundle inventory differs from its manifest")
    for name, data in files.items():
        row = manifest["files"][name]
        if sha256(data).hexdigest() != row["sha256"] or len(data) != row["bytes"] or members[name].mode != row["mode"]:
            raise ValueError(f"Bundle member differs: {name}")
    return manifest


def build(directory, doctor_path):
    if git("status", "--porcelain", "--untracked-files=all").strip():
        raise ValueError("Commit or isolate source changes before building a release")
    commit = git("rev-parse", "HEAD").decode().strip()
    when = int(git("show", "-s", "--format=%ct", commit))
    tree = git("ls-tree", "-rlz", commit, "--", *SOURCE)
    allocated = sum(int(entry.partition(b"\t")[0].split()[3]) for entry in tree.split(b"\0") if entry)
    if allocated > BUDGET:
        raise ValueError("Tracked release source exceeds the 16 MiB budget")
    DiskReserve(directory).check(2 * BUDGET)
    with tarfile.open(fileobj=BytesIO(git("archive", "--format=tar", commit, "--", *SOURCE)), mode="r:") as archive:
        members, files = inventory(archive)
    doctor = json.loads(doctor_path.read_text())
    if doctor["status"] != "PASS":
        raise ValueError("A successful local Doctor receipt is required")
    manifest = {"schema_version": 1, "release": json.loads(files["configs/academic_demo_ec18.json"])["release"],
                "source_commit": commit, "working_tree": "clean", "commit_unix_time": when,
                "supported_platform": "Ubuntu 24.04 x86-64", "python": doctor["python"]["version"],
                "tools": {name: {k: row[k] for k in ("status", "version", "executable_sha256")}
                          for name, row in doctor["tools"].items()},
                "model_assets": doctor["model_assets"],
                "upstream": doctor["upstream"], "technology": doctor["nangate45"],
                "dependency_locks": {name: sha256(files[name]).hexdigest() for name in LOCKS},
                "database": {"sqlite": doctor["sqlite"]["version"], "queue_layout": 2,
                             "index_layout": 1, "pragma_user_version": 0, "migration": "legacy queue adds submissions"},
                "schemas": {"project": [1, 2], "profiles": 1, "model_routes": [1, 2], "objective": 1,
                            "release": 1, "demo_scenarios": 1},
                "third_party_notices": "docs/THIRD_PARTY_NOTICES.md",
                "capabilities": "docs/EC18_RELEASE_CAPABILITIES.md",
                "files": {name: {"sha256": sha256(data).hexdigest(), "bytes": len(data), "mode": members[name].mode}
                          for name, data in sorted(files.items())}}
    directory.mkdir(parents=True, exist_ok=False)
    bundle = directory / ("rtl-ai-engine-" + manifest["release"] + ".tar.gz")
    files[MANIFEST] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    with bundle.open("xb") as output, gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0) as encoded:
        with tarfile.open(fileobj=encoded, mode="w|", format=tarfile.PAX_FORMAT) as pack:
            for name, data in sorted(files.items()):
                member = tarfile.TarInfo(name)
                member.mode = members[name].mode if name in members else 0o644
                member.size, member.mtime = len(data), when
                pack.addfile(member, BytesIO(data))
    checked = verify(bundle)
    if checked != manifest:
        raise ValueError("Bundle verification differs from build manifest")
    save_json(directory / MANIFEST, verified_manifest := {**manifest, "bundle": bundle.name,
              "bundle_sha256": file_sha256(bundle), "bundle_bytes": bundle.stat().st_size})
    (directory / "SHA256SUMS").write_text(
        f"{verified_manifest['bundle_sha256']}  {bundle.name}\n"
        f"{file_sha256(directory / MANIFEST)}  {MANIFEST}\n")
    return bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    pack = actions.add_parser("pack")
    pack.add_argument("directory", type=Path)
    pack.add_argument("--doctor", type=Path, required=True)
    check = actions.add_parser("verify")
    check.add_argument("bundle", type=Path)
    args = parser.parse_args()
    if args.action == "pack":
        print(build(args.directory.resolve(), args.doctor))
    else:
        result = verify(args.bundle)
        print(json.dumps({"status": "PASS", "files": len(result["files"]), "commit": result["source_commit"]}))


if __name__ == "__main__":
    main()

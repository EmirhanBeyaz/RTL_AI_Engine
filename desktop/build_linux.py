"""Build or verify the portable Ubuntu desktop bundle from a committed source tree."""
import argparse
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import tarfile

from rtl_engine.execution import DiskReserve
from scripts.build_release import BUDGET, SOURCE, git, inventory

VERSION = "0.18.0-rc.6"
SUPPORTED_MANIFEST_RELEASES = {"0.18.0-rc.4", "0.18.0-rc.5", VERSION}
MANIFEST = "DESKTOP_MANIFEST.json"
DESKTOP_SOURCE = (
    *(path for path in SOURCE if path != "artifacts/published/academic-demo.json"),
    "artifacts/published", "desktop", "downloads/README.md", "pytest.ini",
)
LAUNCHERS = ("desktop/rtl-ai-engine", "desktop/desktop-backend", "desktop/install-linux")


def digest(data):
    return sha256(data).hexdigest()


def metadata(name, payload, modes):
    return {"bytes": len(payload), "mode": modes[name], "sha256": digest(payload)}


def verify_desktop(bundle):
    with tarfile.open(bundle, "r:gz") as archive:
        members, files = inventory(archive, allow_published=True)
    manifest = json.loads(files.pop(MANIFEST))
    if (manifest["schema_version"] != 2 or manifest["release"] not in SUPPORTED_MANIFEST_RELEASES
            or not re.fullmatch(r"[a-f0-9]{40}", manifest["source_commit"])):
        raise ValueError("Unexpected desktop release identity")
    modes = {name: member.mode for name, member in members.items()}
    if (any(modes.get(name) != 0o755 for name in LAUNCHERS)
            or manifest["files"] != {name: metadata(name, data, modes) for name, data in files.items()}):
        raise ValueError("Desktop bundle inventory differs from its manifest")
    return manifest


def build(output, ref="HEAD"):
    commit = git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
    tree = git("ls-tree", "-rlz", commit, "--", *DESKTOP_SOURCE)
    allocated = sum(int(entry.partition(b"\t")[0].split()[3]) for entry in tree.split(b"\0") if entry)
    if allocated > BUDGET:
        raise ValueError("Tracked desktop source exceeds the 16 MiB bundle limit")
    DiskReserve(output).check(2 * BUDGET)
    source = git("-c", "tar.umask=0022", "archive", "--format=tar", commit, "--", *DESKTOP_SOURCE)
    with tarfile.open(fileobj=BytesIO(source), mode="r:") as archive:
        members, files = inventory(archive, allow_published=True)
    modes = {name: member.mode for name, member in members.items()}
    report = {
        "schema_version": 2,
        "release": VERSION,
        "source_commit": commit,
        "system": "Ubuntu 24.04 x86_64",
        "files": {name: metadata(name, data, modes) for name, data in sorted(files.items())},
    }
    files[MANIFEST] = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
    modes[MANIFEST] = 0o644
    if sum(map(len, files.values())) > BUDGET:
        raise ValueError("Desktop source exceeds the 16 MiB bundle limit")
    output.mkdir(parents=True)
    bundle = output / f"rtl-ai-engine-{VERSION}-ubuntu24.04-x86_64.tar.gz"
    with bundle.open("xb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as enc:
        with tarfile.open(fileobj=enc, mode="w|", format=tarfile.PAX_FORMAT) as pack:
            for name, data in sorted(files.items()):
                member = tarfile.TarInfo(name)
                member.size, member.mode = len(data), modes[name]
                pack.addfile(member, BytesIO(data))
    if verify_desktop(bundle) != report:
        raise ValueError("Desktop bundle verification differs from build manifest")
    (output / MANIFEST).write_bytes(files[MANIFEST])
    (output / "SHA256SUMS").write_text(f"{digest(bundle.read_bytes())}  {bundle.name}\n"
                                       f"{digest(files[MANIFEST])}  {MANIFEST}\n")
    return bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("pack")
    create.add_argument("output", type=Path)
    create.add_argument("--commit", default="HEAD")
    verify = actions.add_parser("verify")
    verify.add_argument("bundle", type=Path)
    options = parser.parse_args()
    if options.action == "pack":
        print(build(options.output, options.commit))
    else:
        report = verify_desktop(options.bundle)
        print(json.dumps({"status": "PASS", "files": len(report["files"]), "commit": report["source_commit"]}))


if __name__ == "__main__":
    main()

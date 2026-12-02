"""Closed, hashed source-set snapshots and candidate change manifests."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import shutil

from .configuration import SourceSet
from .execution import save_json, sha256


@dataclass(frozen=True)
class SourceSnapshot:
    prefix: str
    sources: SourceSet
    file_hashes: dict[str, str]
    digest: str

    def compiled_files(self):
        return [f"{self.prefix}/{path}" for path in self.sources.files]

    def include_directories(self):
        return [f"{self.prefix}/{path}" for path in self.sources.include_dirs]

    def as_dict(self):
        return {"prefix": self.prefix, "digest": self.digest, "files": list(self.sources.files),
                "dependencies": list(self.sources.dependencies), "include_dirs": list(self.sources.include_dirs),
                "defines": self.sources.defines, "file_sha256": self.file_hashes,
                "declared_revision": self.sources.revision}

    def unchanged(self, run_directory):
        return all(member.path.is_file() and sha256(member.path) == self.file_hashes[member.relative_path]
                   and (Path(run_directory) / self.prefix / member.relative_path).is_file()
                   and sha256(Path(run_directory) / self.prefix / member.relative_path) == self.file_hashes[member.relative_path]
                   for member in self.sources.members)


def create_snapshot(sources, run_directory, name):
    prefix = f"inputs/{name}"
    target_root = Path(run_directory) / prefix
    target_root.mkdir(parents=True)
    hashes = {}
    for member in sources.members:
        destination = target_root / member.relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        before = sha256(member.path)
        shutil.copyfile(member.path, destination)
        hashes[member.relative_path] = sha256(destination)
        if hashes[member.relative_path] != before or sha256(member.path) != before:
            raise ValueError("Source changed while creating snapshot")
    for directory in sources.include_dirs:
        (target_root / directory).mkdir(parents=True, exist_ok=True)
    identity = {"files": sources.files, "dependencies": sources.dependencies, "include_dirs": sources.include_dirs,
                "defines": sources.defines, "sha256": hashes}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    result = SourceSnapshot(prefix, sources, hashes, digest)
    save_json(target_root / "source_manifest.json", result.as_dict())
    return result

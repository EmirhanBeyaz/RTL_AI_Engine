"""Versioned RTL manifests and declared source sets; JSON never contains commands."""
from dataclasses import dataclass, replace
import json
import math
from pathlib import Path, PurePosixPath
import re

IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
SAFE_PATH = re.compile(r"[A-Za-z0-9_./-]+\Z")
SOURCE_EXTENSIONS = {".sv", ".v"}
DEPENDENCY_EXTENSIONS = SOURCE_EXTENSIONS | {".svh", ".vh"}


@dataclass(frozen=True)
class SourceMember:
    relative_path: str
    path: Path
    role: str


@dataclass(frozen=True)
class SourceSet:
    root: Path
    files: tuple[str, ...]
    dependencies: tuple[str, ...]
    include_dirs: tuple[str, ...]
    defines: dict[str, str | int | None]
    members: tuple[SourceMember, ...]
    revision: str | None = None

    def as_dict(self):
        return {"root": str(self.root), "files": list(self.files),
                "dependencies": list(self.dependencies), "include_dirs": list(self.include_dirs),
                "defines": self.defines, "declared_revision": self.revision,
                "members": [{"relative_path": m.relative_path, "path": str(m.path), "role": m.role} for m in self.members]}


@dataclass(frozen=True)
class Candidate:
    name: str
    source_set: SourceSet
    expected_equivalence: str = "PASS"


@dataclass(frozen=True)
class ExperimentConfig:
    path: Path
    schema_version: int
    name: str
    top: str
    reference: SourceSet
    candidates: tuple[Candidate, ...]
    parameters: dict[str, int]
    timeout_seconds: float
    formal_depth: int
    frontend: str
    measurement: object = None
    lint_policy: dict | None = None

    def as_dict(self):
        result = {"schema_version": self.schema_version, "name": self.name, "top": self.top,
                "reference": self.reference.as_dict(), "design_kind": "combinational", "frontend": self.frontend,
                "candidates": [{"name": c.name, "source_set": c.source_set.as_dict(),
                                "expected_equivalence": c.expected_equivalence} for c in self.candidates],
                "parameters": self.parameters,
                "limits": {"timeout_seconds": self.timeout_seconds, "formal_depth": self.formal_depth}}
        if self.measurement is not None:
            result["measurement"] = self.measurement.as_dict()
        if self.lint_policy is not None:
            result["lint_policy"] = self.lint_policy
        return result


def identifier(value, field):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(f"{field}: only simple HDL identifiers are supported")
    return value


def keys(mapping, allowed, field):
    if not isinstance(mapping, dict):
        raise ValueError(f"{field}: expected an object")
    if set(mapping) - set(allowed):
        raise ValueError(f"{field}: unsupported fields {sorted(set(mapping) - set(allowed))}")


def source_path(value, base, *, header=False):
    if not isinstance(value, str) or not value:
        raise ValueError("RTL source path must be a nonempty string")
    path = (base / value).resolve()
    extensions = DEPENDENCY_EXTENSIONS if header else SOURCE_EXTENSIONS
    if not path.is_file() or path.suffix.lower() not in extensions:
        raise ValueError(f"RTL source does not exist or has an unsupported extension: {path}")
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("Each declared RTL source/dependency is limited to 1 MiB")
    return path


def relative_path(value, field, *, directory=False):
    if not isinstance(value, str) or not value or not SAFE_PATH.fullmatch(value):
        raise ValueError(f"{field}: expected a safe relative POSIX path without spaces or command characters")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or (not directory and str(path) == "."):
        raise ValueError(f"{field}: absolute paths and parent traversal are not allowed")
    return path.as_posix()


def single_source(value, base):
    path = source_path(value, base)
    logical = relative_path(path.name, "source filename")
    result = SourceSet(path.parent, (logical,), (), (), {}, (SourceMember(logical, path, "source"),))
    validate_includes(result)
    return result


def source_set(value, base):
    keys(value, {"root", "files", "dependencies", "include_dirs", "defines", "revision"}, "source_set")
    root_value = value.get("root", ".")
    if not isinstance(root_value, str):
        raise ValueError("source_set.root must be a directory path")
    root = (base / root_value).resolve()
    if not root.is_dir():
        raise ValueError(f"Source root does not exist: {root}")
    files = value.get("files")
    deps, dirs = value.get("dependencies", []), value.get("include_dirs", [])
    if not isinstance(files, list) or not files:
        raise ValueError("source_set.files must be a nonempty ordered list")
    if not isinstance(deps, list) or not isinstance(dirs, list):
        raise ValueError("dependencies/include_dirs must be lists")
    files = tuple(relative_path(p, "source_set.files") for p in files)
    deps = tuple(relative_path(p, "source_set.dependencies") for p in deps)
    dirs = tuple(relative_path(p, "source_set.include_dirs", directory=True) for p in dirs)
    if len(set(files + deps)) != len(files + deps):
        raise ValueError("Source files and dependencies must be unique")
    if len(set(dirs)) != len(dirs):
        raise ValueError("Include directories must be unique")
    if len(files) + len(deps) > 1024:
        raise ValueError("At most 1024 declared source/dependency files are supported")
    members = []
    for logical, role in [(p, "source") for p in files] + [(p, "dependency") for p in deps]:
        path = source_path(logical, root, header=role == "dependency")
        if not path.is_relative_to(root):
            raise ValueError("Source symlink escapes the declared root")
        members.append(SourceMember(logical, path, role))
    if sum(m.path.stat().st_size for m in members) > 64 * 1024 * 1024:
        raise ValueError("Declared source set exceeds 64 MiB")
    for directory in dirs:
        resolved = (root / directory).resolve()
        if not resolved.is_dir() or not resolved.is_relative_to(root):
            raise ValueError(f"Include directory is missing or escapes source root: {directory}")
    defines = value.get("defines", {})
    keys(defines, set(defines) if isinstance(defines, dict) else set(), "defines")
    for name, item in defines.items():
        identifier(name, "define")
        if item is not None and (type(item) not in (str, int) or not re.fullmatch(r"[A-Za-z0-9_'.+-]+", str(item))):
            raise ValueError("Define values must be simple tokens or integers; expressions/commands are unsupported")
    revision = value.get("revision")
    if revision is not None and (not isinstance(revision, str) or not revision or len(revision) > 200):
        raise ValueError("revision must be a nonempty label of at most 200 characters")
    result = SourceSet(root, files, deps, dirs, dict(defines), tuple(members), revision)
    validate_includes(result)
    return result


def validate_includes(sources):
    """Conservative closure: every literal include, even in an inactive branch, must be declared."""
    declared = {m.relative_path for m in sources.members}
    for member in sources.members:
        text = member.path.read_text()
        # Preserve quoted strings while removing comments before finding directives.
        text = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/',
                      lambda match: match.group(1) or "", text, flags=re.S)
        for match in re.finditer(r'^\s*`include\s+(.*)$', text, re.M):
            literal = re.fullmatch(r'"([^"]+)"\s*', match.group(1))
            if not literal:
                raise ValueError("Only literal quoted include paths are supported; declare dependencies explicitly")
            include = relative_path(literal.group(1), "include directive")
            search = [PurePosixPath(member.relative_path).parent / include]
            search += [PurePosixPath(p) / include for p in sources.include_dirs]
            if not any(p.as_posix() in declared for p in search):
                raise ValueError(f"Undeclared or missing include dependency: {include} (from {member.relative_path})")


def overridden_sources(reference, overrides, base):
    keys(overrides, set(overrides) if isinstance(overrides, dict) else set(), "overrides")
    if not overrides:
        raise ValueError("Candidate overrides must not be empty")
    known = {m.relative_path: m for m in reference.members}
    replacements = {}
    for target, value in overrides.items():
        logical = relative_path(target, "override target")
        if logical not in known:
            raise ValueError(f"Override target is not declared in reference source set: {logical}")
        replacements[logical] = source_path(value, base, header=known[logical].role == "dependency")
    result = replace(reference, members=tuple(replace(m, path=replacements.get(m.relative_path, m.path)) for m in reference.members))
    validate_includes(result)
    return result


def load_config(path, *, allow_empty_candidates=False):
    path = Path(path).resolve()
    data = json.loads(path.read_text())
    keys(data, {"schema_version", "name", "top", "reference", "candidates", "parameters", "limits", "design_kind", "frontend", "measurement", "lint_policy"}, "experiment")
    version = data.get("schema_version")
    if type(version) is not int or version not in (1, 2):
        raise ValueError("Only schema_version=1 or 2 is supported")
    if data.get("design_kind", "combinational") != "combinational":
        raise ValueError("Only combinational designs are currently supported")
    name, top = identifier(data.get("name"), "name"), identifier(data.get("top"), "top")
    frontend = data.get("frontend", "yosys")
    if frontend not in ("yosys", "slang"):
        raise ValueError("frontend must be yosys or slang")
    reference = single_source(data.get("reference"), path.parent) if version == 1 else source_set(data.get("reference"), path.parent)
    entries = data.get("candidates", [] if allow_empty_candidates else None)
    if not isinstance(entries, list) or (not entries and not allow_empty_candidates) or len(entries) > 32:
        raise ValueError("candidates must contain between 1 and 32 entries")
    candidates, names = [], {"reference"}
    for entry in entries:
        allowed = {"name", "path", "expected_equivalence"} if version == 1 else {"name", "source_set", "overrides", "expected_equivalence"}
        keys(entry, allowed, "candidate")
        candidate_name = identifier(entry.get("name"), "candidate.name")
        if candidate_name in names:
            raise ValueError(f"Duplicate/reserved candidate name: {candidate_name}")
        names.add(candidate_name)
        expected = entry.get("expected_equivalence", "PASS")
        if expected not in ("PASS", "FAIL"):
            raise ValueError("expected_equivalence must be PASS or FAIL for validation manifests")
        if version == 1:
            sources = single_source(entry.get("path"), path.parent)
        elif ("source_set" in entry) == ("overrides" in entry):
            raise ValueError("Each v2 candidate requires exactly one of source_set or overrides")
        else:
            sources = source_set(entry["source_set"], path.parent) if "source_set" in entry else overridden_sources(reference, entry["overrides"], path.parent)
        candidates.append(Candidate(candidate_name, sources, expected))
    parameters = data.get("parameters", {})
    keys(parameters, set(parameters) if isinstance(parameters, dict) else set(), "parameters")
    for param, value in parameters.items():
        identifier(param, "parameter")
        if type(value) is not int or not -(2**31) <= value < 2**31:
            raise ValueError("Only signed 32-bit integer parameter values are supported")
    limits = data.get("limits", {})
    keys(limits, {"timeout_seconds", "formal_depth"}, "limits")
    timeout, depth = limits.get("timeout_seconds", 120), limits.get("formal_depth", 10)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or not 0 < timeout <= 3600:
        raise ValueError("timeout_seconds must be finite and in (0, 3600]")
    if type(depth) is not int or not 1 <= depth <= 100:
        raise ValueError("formal_depth must be an integer in [1, 100]")
    from .technology_config import load_measurement
    measurement = load_measurement(data["measurement"], path.parent) if "measurement" in data else None
    if measurement is not None and measurement.clock["port"] is not None:
        raise ValueError("Combinational measurement requires an explicit virtual clock")
    from .lint_policy import load_lint_policy
    lint_policy = load_lint_policy(data["lint_policy"], reference) if "lint_policy" in data else None
    return ExperimentConfig(path, version, name, top, reference, tuple(candidates), dict(parameters), float(timeout), depth, frontend, measurement, lint_policy)

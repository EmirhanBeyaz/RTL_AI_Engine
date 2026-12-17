"""Authenticated local imports of closed, immutable RTL source sets."""
import base64
import binascii
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from tempfile import TemporaryDirectory
from threading import RLock
from uuid import uuid4
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as CompressionError

from .configuration import SOURCE_EXTENSIONS, DEPENDENCY_EXTENSIONS, identifier, load_config
from .eda_runner import PROJECT
from .execution import DiskReserve, save_json, sha256
from .experiment_manager import fingerprint

def configured_limit(name, default, ceiling):
    value = int(os.environ.get(name, default))
    if not 1 <= value <= ceiling:
        raise ValueError(f"{name} must be between 1 and {ceiling}")
    return value


MAX_FILE = configured_limit("RTL_ENGINE_IMPORT_FILE_BYTES", 2 * 2**20, 4 * 2**20)
MAX_SOURCE = configured_limit("RTL_ENGINE_IMPORT_TOTAL_BYTES", 24 * 2**20, 32 * 2**20)
MAX_FILES = configured_limit("RTL_ENGINE_IMPORT_FILES", 256, 512)
MAX_PROJECTS = 32
IMPORT_BODY_LIMIT = ((MAX_SOURCE + 2) // 3) * 4 + 128 * 1024
PROJECT_ID = re.compile(r"imported-[0-9a-f]{32}")
SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}")
LEXICAL = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\\n])*"|\x60[A-Za-z_][A-Za-z0-9_]*|[$\\\x60"]')
PRAGMA = re.compile(r"\b(?:verilator|synopsys|synthesis|yosys|cadence|pragma|translate_off|translate_on)\b", re.I)
DIRECTIVES = {"include", "define", "ifdef", "ifndef", "elsif", "else", "endif", "undef",
              "default_nettype", "timescale", "resetall"}
FUNCTIONS = {"bits", "clog2", "signed", "unsigned", "size", "high", "low", "left", "right",
             "countones", "onehot", "onehot0", "isunknown"}
FILESYSTEM_KEYWORDS = re.compile(r"\b(?:incdir|library|liblist|config|endconfig)\b")
INSPECTION_FUNCTIONS = FUNCTIONS | {"display", "error", "warning", "fatal", "stop", "finish", "time",
                                     "sformatf", "past", "rose", "fell", "stable", "test", "plusargs", "anyseq", "initstate"}
INSPECTION_ATTRIBUTES = re.compile(r"\(\*\s*(?:keep|full_case|parallel_case)"
                                   r"(?:\s*,\s*(?:keep|full_case|parallel_case))*\s*\*\)")
INSPECTION_PRAGMAS = re.compile(r"\s*(?:(?:synopsys|synthesis|pragma)\s+)?translate_(?:off|on)\s*"
                                r"|\s*verilator\s+lint_(?:off|on)\s+[A-Z0-9_]+\s*")
PRAGMA_PREFIX = re.compile(r"\s*(?:verilator\b|synopsys\b|synthesis\b|yosys\b|cadence\b|pragma\b|translate_)", re.I)
PACKAGE = re.compile(r"\bpackage\s+(?:automatic\s+|static\s+)?([A-Za-z_]\w*)\s*;")
MODULE = re.compile(r"\bmodule\s+(?:automatic\s+|static\s+)?([A-Za-z_]\w*)")
NOTICE = re.compile(r"(?:LICENSE|LICENCE|COPYING|NOTICE)(?:\.(?:txt|md))?", re.I)
MEASURE = PROJECT / "configs/alu4_ppa_validation.json"


class ProjectImportError(ValueError):
    def __init__(self, code, detail=None):
        super().__init__(code)
        self.detail = detail


def fail(code, detail=None):
    raise ProjectImportError(code, detail)


def logical_name(value, *, directory=False):
    if directory and value == ".":
        return value
    if (not isinstance(value, str) or len(value) > 240
            or not all(SEGMENT.fullmatch(part) for part in value.split("/"))):
        fail("INVALID_PROJECT_PATH")
    if not directory and PurePosixPath(value).suffix.lower() not in DEPENDENCY_EXTENSIONS:
        fail("UNSUPPORTED_SOURCE_FILE", value)
    return value


def decode_bytes(value, limit):
    if not isinstance(value, str) or not value or len(value) > (limit + 2) // 3 * 4:
        fail("IMPORT_SIZE_LIMIT")
    try:
        result = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        fail("INVALID_PROJECT_PAYLOAD")
    if not 0 < len(result) <= limit:
        fail("IMPORT_SIZE_LIMIT")
    return result


def add_source(files, visited, name, payload):
    name = logical_name(name)
    if name.casefold() in visited:
        fail("DUPLICATE_PROJECT_PATH", name)
    visited.add(name.casefold())
    if not 0 < len(payload) <= MAX_FILE:
        fail("IMPORT_SIZE_LIMIT", name)
    try:
        text = payload.decode("ascii")
    except UnicodeDecodeError:
        fail("UNSUPPORTED_RTL_CONTENT", name)
    if any(character not in "\r\n\t" and not " " <= character <= "~" for character in text):
        fail("UNSUPPORTED_RTL_CONTENT", name)
    files[name] = text.replace("\r\n", "\n").replace("\r", "\n").encode("ascii")


def unpack(body, notices):
    files, visited = {}, set()
    if "archive" in body:
        try:
            with ZipFile(io.BytesIO(decode_bytes(body["archive"], MAX_SOURCE))) as archive:
                entries = archive.infolist()
                if len(entries) > MAX_FILES * 2 or sum(x.file_size for x in entries) > MAX_SOURCE:
                    fail("IMPORT_SIZE_LIMIT")
                if len({x.orig_filename.casefold() for x in entries}) != len(entries):
                    fail("DUPLICATE_PROJECT_PATH")
                for member in entries:
                    kind = stat.S_IFMT(member.external_attr >> 16)
                    if (member.orig_filename != member.filename or member.flag_bits & 1
                            or member.compress_type not in {ZIP_STORED, ZIP_DEFLATED}
                            or kind not in {0, stat.S_IFDIR if member.is_dir() else stat.S_IFREG}):
                        fail("UNSAFE_PROJECT_ARCHIVE")
                    if member.is_dir():
                        logical_name(member.filename.rstrip("/"), directory=True)
                        continue
                    notice = NOTICE.fullmatch(PurePosixPath(member.filename).name)
                    if notice:
                        logical_name(member.filename, directory=True)
                    else:
                        logical_name(member.filename)
                    if not 0 < member.file_size <= MAX_FILE:
                        fail("IMPORT_SIZE_LIMIT", member.filename)
                    with archive.open(member) as stream:
                        payload = stream.read(MAX_FILE + 1)
                    if len(payload) != member.file_size:
                        fail("UNSAFE_PROJECT_ARCHIVE")
                    if notice:
                        if len(notices) >= 24 or len(payload) > 128 * 1024:
                            fail("IMPORT_SIZE_LIMIT", member.filename)
                        try:
                            if not payload.decode("utf-8").strip() or b"\0" in payload:
                                fail("UNSUPPORTED_NOTICE_FILE", member.filename)
                        except UnicodeError:
                            fail("UNSUPPORTED_NOTICE_FILE", member.filename)
                        notices[member.filename] = payload
                    else:
                        add_source(files, visited, member.filename, payload)
        except (BadZipFile, RuntimeError, EOFError, OSError, CompressionError):
            fail("UNSAFE_PROJECT_ARCHIVE")
    else:
        inputs = body.get("files")
        if not isinstance(inputs, list) or not 1 <= len(inputs) <= MAX_FILES:
            fail("IMPORT_SIZE_LIMIT")
        for item in inputs:
            if not isinstance(item, dict) or set(item) != {"path", "data"}:
                fail("INVALID_PROJECT_PAYLOAD")
            add_source(files, visited, item["path"], decode_bytes(item["data"], MAX_FILE))
    if not files or len(files) > MAX_FILES or sum(map(len, files.values())) > MAX_SOURCE:
        fail("IMPORT_SIZE_LIMIT")
    if any(str(parent).casefold() in visited for name in files for parent in PurePosixPath(name).parents):
        fail("DUPLICATE_PROJECT_PATH")
    known_notices = {name.casefold() for name in notices}
    if any(str(parent).casefold() in known_notices for name in notices for parent in PurePosixPath(name).parents):
        fail("DUPLICATE_PROJECT_PATH")
    return files


def clean_comments(text, name, *, inspect_only=False):
    def clean(match):
        content = match.group()
        if content.startswith(("//", "/*")):
            body = content[2:-2] if content.startswith("/*") else content[2:]
            unsupported = PRAGMA_PREFIX.match(body) and not INSPECTION_PRAGMAS.fullmatch(body) if inspect_only else PRAGMA.search(body)
            if unsupported:
                fail("UNSUPPORTED_RTL_DIRECTIVE", name)
            return re.sub(r"[^\n]", " ", content)
        return content
    return LEXICAL.sub(clean, text)


def sources_are_closed(files, defines, includes, *, inspect_only=False):
    texts = {name: clean_comments(data.decode("ascii"), name, inspect_only=inspect_only) for name, data in files.items()}
    macros = set(defines)
    for text in texts.values():
        macros.update(re.findall(r"(?m)^[ \t]*\x60define[ \t]+([A-Za-z_]\w*)", text))
        if inspect_only:
            macros.update(re.findall(r"(?m)^[ \t]*\x60(?:ifdef|ifndef|elsif)[ \t]+([A-Z][A-Z0-9_]*)", text))
    if macros & DIRECTIVES or any(name.startswith("__") for name in macros):
        fail("UNSUPPORTED_RTL_DIRECTIVE")
    for file, text in texts.items():
        def include(line):
            name = logical_name(line.group(1))
            search = [PurePosixPath(file).parent / name, *(PurePosixPath(path) / name for path in includes)]
            if not any(item.as_posix() in files for item in search):
                fail("MISSING_SOURCE_DEPENDENCY", name)
            return ""
        remainder = re.sub(r'(?m)^[ \t]*\x60include[ \t]+"([^"\n]+)"[ \t]*$', include, text)
        if inspect_only:
            remainder = INSPECTION_ATTRIBUTES.sub("", remainder)
            if re.search(r'\b(?:import|export)\s*"', remainder):
                fail("UNSUPPORTED_RTL_CONTENT", file)
        without_event_wildcards = re.sub(r"@\s*\(\s*\*\s*\)", "@*", remainder)
        if (re.search(r"\(\s*\*", without_event_wildcards) or "/*" in remainder or FILESYSTEM_KEYWORDS.search(remainder)):
            fail("UNSUPPORTED_RTL_DIRECTIVE", file)
        for match in LEXICAL.finditer(remainder):
            value = match.group()
            if value.startswith("\x60"):
                term = value[1:]
                if (term not in (DIRECTIVES - {"include"}) | macros
                        or term in DIRECTIVES and remainder[remainder.rfind("\n", 0, match.start()) + 1:match.start()].strip()):
                    fail("UNSUPPORTED_RTL_DIRECTIVE", file)
            elif value == "$":
                func = re.match(r"[A-Za-z_]\w*", remainder[match.end():])
                if func is None or func.group() not in (INSPECTION_FUNCTIONS if inspect_only else FUNCTIONS):
                    fail("UNSUPPORTED_RTL_SYSTEM_TASK", file)
            elif inspect_only and value.startswith('"') and value not in ('"DPI"', '"DPI-C"'):
                continue
            else:
                fail("UNSUPPORTED_RTL_CONTENT", file)
    return texts


def discover(files, defines, includes, *, inspect_only=False):
    texts = sources_are_closed(files, defines, includes, inspect_only=inspect_only)
    compiled = {name: text for name, text in texts.items() if PurePosixPath(name).suffix.lower() in SOURCE_EXTENSIONS}
    packages = {package: name for name, text in compiled.items() for package in PACKAGE.findall(text)}
    modules = {module: name for name, text in compiled.items() for module in MODULE.findall(text)}
    dependencies = {file: {packages[name] for name in re.findall(r"\b([A-Za-z_]\w*)\s*::", text)
                           if name in packages and packages[name] != file} for file, text in compiled.items()}
    order = []
    pending = set(compiled)
    while pending:
        ready = sorted((name for name in pending if not dependencies[name] & pending),
                       key=lambda name: (name not in packages.values(), name))
        if not ready:
            fail("PACKAGE_ORDER_UNRESOLVED")
        order.extend(ready)
        pending.difference_update(ready)
    # This is a source inventory. A selected top must still elaborate natively.
    return {"order": order, "top_candidates": [{"name": name, "file": modules[name]} for name in sorted(modules)]}


def parse_project(body, *, preview=False, notices=None):
    allowed = {"name", "top", "target", "files", "archive", "order", "include_dirs", "defines", "parameters", "inspect_only"}
    if not isinstance(body, dict) or set(body) - allowed or len({"files", "archive"} & body.keys()) != 1:
        fail("INVALID_PROJECT_PAYLOAD")
    name = body.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 72 or not name.isprintable():
        fail("INVALID_PROJECT_NAME")
    notices = {} if notices is None else notices
    files = unpack(body, notices)
    includes = body.get("include_dirs", [])
    defines = body.get("defines", {})
    parameters = body.get("parameters", {})
    inspect_only = body.get("inspect_only", False)
    if (not isinstance(includes, list) or len(includes) > 64 or not isinstance(defines, dict)
            or len(defines) > 64 or not isinstance(parameters, dict) or len(parameters) > 64 or type(inspect_only) is not bool):
        fail("INVALID_PROJECT_CONFIGURATION")
    includes = [logical_name(file, directory=True) for file in includes]
    if len(set(includes)) != len(includes) or any(
            directory != "." and not any(file.startswith(directory + "/") for file in files) for directory in includes):
        fail("MISSING_INCLUDE_DIRECTORY")
    for key, value in parameters.items():
        identifier(key, "parameter")
        if type(value) is not int or abs(value) > 65536:
            fail("INVALID_PARAMETER_VALUE")
    for key, value in defines.items():
        identifier(key, "define")
        if value is not None and (type(value) not in (int, str) or not re.fullmatch(r"[A-Za-z0-9_'.+-]{1,64}", str(value))):
            fail("INVALID_DEFINE_VALUE")
    discovery = discover(files, defines, includes, inspect_only=inspect_only)
    if preview:
        return {"status": "SOURCE_INVENTORY", **discovery, "source_files": len(files), "license_files": sorted(notices)}
    candidates = {item["name"]: item["file"] for item in discovery["top_candidates"]}
    try:
        top = identifier(body.get("top") or (next(iter(candidates)) if len(candidates) == 1 else None), "top")
    except ValueError:
        fail("INVALID_PROJECT_TOP")
    order = body.get("order", discovery["order"])
    if not isinstance(order, list) or not order or len(order) > MAX_FILES:
        fail("INVALID_SOURCE_ORDER")
    order = [logical_name(file) for file in order]
    if (len(set(order)) != len(order) or any(file not in files or PurePosixPath(file).suffix.lower() not in SOURCE_EXTENSIONS for file in order)):
        fail("INVALID_SOURCE_ORDER")
    target = logical_name(body.get("target", candidates.get(top, order[-1])))
    if target not in order:
        fail("INVALID_SOURCE_TARGET")
    settings = {"name": name.strip(), "top": top, "target": target, "order": order, "include_dirs": includes,
                "defines": defines, "parameters": parameters}
    if inspect_only:
        settings["inspect_only"] = True
    if notices:
        settings["license_files"] = {name: hashlib.sha256(data).hexdigest() for name, data in notices.items()}
    return settings, files


class ProjectRegistry:
    """Keep imported revisions alongside the persistent local job queue."""

    def __init__(self, root, profile_factory):
        if root.is_symlink():
            raise ValueError("Project registry root must be a real directory")
        self.root = root.resolve()
        self.root.mkdir(mode=0o700, exist_ok=True)
        self.factory = profile_factory
        self.lock = RLock()
        self.projects = {}
        self.registered = {}
        for directory in sorted(self.root.iterdir()):
            if not PROJECT_ID.fullmatch(directory.name) or directory.is_symlink() or not directory.is_dir():
                continue
            try:
                record, profile = self.load(directory)
            except (OSError, ValueError, KeyError, TypeError):
                self.projects[directory.name] = {"id": directory.name, "status": "ERROR", "error": "PROJECT_INTEGRITY_ERROR"}
            else:
                self.projects[directory.name], self.registered[directory.name] = record, profile

    def all(self):
        with self.lock:
            return list(self.projects.values())

    def profiles(self):
        with self.lock:
            return self.registered.copy()

    def load(self, directory):
        receipt = directory / "project.json"
        if receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 512 * 1024:
            raise ValueError("Invalid project receipt")
        record = json.loads(receipt.read_bytes())
        manifest_path = directory / "manifest.json"
        ledger = record["files"]
        if (record["id"] != directory.name or manifest_path.is_symlink()
                or sha256(manifest_path) != record["manifest_sha256"]
                or record["revision_sha256"] != fingerprint([record["configuration"], ledger])):
            raise ValueError("Imported project integrity error")
        paths = {directory / "rtl" / logical_name(name): digest for name, digest in ledger.items()}
        if any(path.resolve() != path or not path.is_file() or sha256(path) != digest for path, digest in paths.items()):
            raise ValueError("Imported source integrity error")
        config = load_config(manifest_path, allow_empty_candidates=True)
        if {member.path for member in config.reference.members} != set(paths):
            raise ValueError("Imported manifest and source inventory differ")
        notices = {directory / "notices" / logical_name(name, directory=True): digest
                   for name, digest in record["configuration"].get("license_files", {}).items()}
        if any(path.resolve() != path or not path.is_file() or sha256(path) != digest for path, digest in notices.items()):
            raise ValueError("Imported license inventory changed")
        sealed = {manifest_path: record["manifest_sha256"], **paths, **notices}
        for file in (config.measurement.technology_path, config.measurement.sdc, config.measurement.liberty):
            sealed[file] = sha256(file)
        return record, self.factory(record, manifest_path, sealed)

    def create(self, body, private_profiles=()):
        notices = {}
        settings, files = parse_project(body, notices=notices)
        ledger = {name: hashlib.sha256(payload).hexdigest() for name, payload in files.items()}
        revision = fingerprint([settings, ledger])
        with self.lock:
            for row in self.projects.values():
                if row.get("revision_sha256") == revision:
                    if not self.registered[row["id"]].unchanged():
                        fail("PROJECT_INTEGRITY_ERROR")
                    return row
            if len(self.projects) >= MAX_PROJECTS:
                fail("PROJECT_CAPACITY_REACHED")
            DiskReserve(self.root).check(2 * sum(map(len, (*files.values(), *notices.values()))) + 512 * 1024)
            project_id = "imported-" + uuid4().hex
            if project_id in private_profiles:
                fail("PROJECT_ID_CONFLICT")
            destination = self.root / project_id
            with TemporaryDirectory(prefix=".import-", dir=self.root) as temp:
                staging = Path(temp).resolve()
                for folder, members in (("rtl", files), ("notices", notices)):
                    for name, data in members.items():
                        path = staging / folder / name
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                measurement = json.loads(MEASURE.read_text())["measurement"]
                for name in ("technology", "sdc"):
                    measurement[name] = str(MEASURE.parent / measurement[name])
                manifest = {"schema_version": 2, "name": project_id.replace("-", "_"), "top": settings["top"], "frontend": "slang",
                            "parameters": settings["parameters"], "candidates": [], "measurement": measurement,
                            "limits": {"timeout_seconds": 30, "formal_depth": 10},
                            "reference": {"root": "rtl", "files": settings["order"],
                                "dependencies": sorted(files.keys() - set(settings["order"])),
                                "include_dirs": settings["include_dirs"], "defines": settings["defines"], "revision": revision}}
                config = staging / "manifest.json"
                save_json(config, manifest)
                try:
                    load_config(config, allow_empty_candidates=True)
                except (ValueError, OSError) as error:
                    fail("PROJECT_CONFIGURATION_REJECTED", str(error).replace(str(staging), "project"))
                record = {"id": project_id, "status": "REGISTERED", "validation": "NOT_RUN", "configuration": settings,
                          "files": ledger, "revision_sha256": revision, "manifest_sha256": sha256(config)}
                save_json(staging / "project.json", record)
                # Publish the source tree and its receipt together.
                staging.replace(destination)
            try:
                record, profile = self.load(destination)
            except (OSError, ValueError, KeyError, TypeError):
                self.projects[project_id] = {"id": project_id, "status": "ERROR", "error": "PROJECT_INTEGRITY_ERROR"}
                raise
            self.registered[project_id], self.projects[project_id] = profile, record
            return record

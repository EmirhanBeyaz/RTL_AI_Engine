"""Authenticated local imports of closed, immutable RTL source sets."""
import base64
import binascii
import hashlib
import io
import json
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

MAX_FILE = 256 * 1024
MAX_SOURCE = 2 * 1024 * 1024
MAX_FILES = 48
MAX_PROJECTS = 32
IMPORT_BODY_LIMIT = 3 * 1024 * 1024
PROJECT_ID = re.compile(r"imported-[0-9a-f]{32}")
SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}")
LEXICAL = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\\n])*"|\x60[A-Za-z_][A-Za-z0-9_]*|[$\\\x60"]')
PRAGMA = re.compile(r"\b(?:verilator|synopsys|synthesis|yosys|cadence|pragma|translate_off|translate_on)\b", re.I)
DIRECTIVES = {"include", "define", "ifdef", "ifndef", "elsif", "else", "endif", "undef",
              "default_nettype", "timescale", "resetall"}
FUNCTIONS = {"bits", "clog2", "signed", "unsigned", "size", "high", "low", "left", "right",
             "countones", "onehot", "onehot0", "isunknown"}
FILESYSTEM_KEYWORDS = re.compile(r"\b(?:incdir|library|liblist|config|endconfig)\b")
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


def unpack(body):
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
                    logical_name(member.filename)
                    if not 0 < member.file_size <= MAX_FILE:
                        fail("IMPORT_SIZE_LIMIT", member.filename)
                    with archive.open(member) as stream:
                        payload = stream.read(MAX_FILE + 1)
                    if len(payload) != member.file_size:
                        fail("UNSAFE_PROJECT_ARCHIVE")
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
    return files


def clean_comments(text, name):
    def clean(match):
        content = match.group()
        if content.startswith(("//", "/*")):
            if PRAGMA.search(content):
                fail("UNSUPPORTED_RTL_DIRECTIVE", name)
            return re.sub(r"[^\n]", " ", content)
        return content
    return LEXICAL.sub(clean, text)


def sources_are_closed(files, defines, includes):
    texts = {name: clean_comments(data.decode("ascii"), name) for name, data in files.items()}
    macros = set(defines)
    for text in texts.values():
        macros.update(re.findall(r"(?m)^[ \t]*\x60define[ \t]+([A-Za-z_]\w*)", text))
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
                if func is None or func.group() not in FUNCTIONS:
                    fail("UNSUPPORTED_RTL_SYSTEM_TASK", file)
            else:
                fail("UNSUPPORTED_RTL_CONTENT", file)


def parse_project(body):
    allowed = {"name", "top", "target", "files", "archive", "order", "include_dirs", "defines", "parameters"}
    if not isinstance(body, dict) or set(body) - allowed or len({"files", "archive"} & body.keys()) != 1:
        fail("INVALID_PROJECT_PAYLOAD")
    name = body.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 72 or not name.isprintable():
        fail("INVALID_PROJECT_NAME")
    try:
        top = identifier(body.get("top"), "top")
    except ValueError:
        fail("INVALID_PROJECT_TOP")
    files = unpack(body)
    order = body.get("order", [file for file in sorted(files) if PurePosixPath(file).suffix.lower() in SOURCE_EXTENSIONS])
    if not isinstance(order, list) or not order or len(order) > MAX_FILES:
        fail("INVALID_SOURCE_ORDER")
    order = [logical_name(file) for file in order]
    if (len(set(order)) != len(order) or any(file not in files or PurePosixPath(file).suffix.lower() not in SOURCE_EXTENSIONS for file in order)):
        fail("INVALID_SOURCE_ORDER")
    target = logical_name(body.get("target", order[-1]))
    if target not in order:
        fail("INVALID_SOURCE_TARGET")
    includes = body.get("include_dirs", [])
    defines = body.get("defines", {})
    parameters = body.get("parameters", {})
    if (not isinstance(includes, list) or len(includes) > 16 or not isinstance(defines, dict)
            or len(defines) > 32 or not isinstance(parameters, dict) or len(parameters) > 32):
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
    sources_are_closed(files, defines, includes)
    return {"name": name.strip(), "top": top, "target": target, "order": order, "include_dirs": includes,
            "defines": defines, "parameters": parameters}, files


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
        if receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 64 * 1024:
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
        sealed = {manifest_path: record["manifest_sha256"], **paths}
        for file in (config.measurement.technology_path, config.measurement.sdc, config.measurement.liberty):
            sealed[file] = sha256(file)
        return record, self.factory(record, manifest_path, sealed)

    def create(self, body, private_profiles=()):
        settings, files = parse_project(body)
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
            DiskReserve(self.root).check(2 * MAX_SOURCE)
            project_id = "imported-" + uuid4().hex
            if project_id in private_profiles:
                fail("PROJECT_ID_CONFLICT")
            destination = self.root / project_id
            with TemporaryDirectory(prefix=".import-", dir=self.root) as temp:
                staging = Path(temp).resolve()
                for name, data in files.items():
                    path = staging / "rtl" / name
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

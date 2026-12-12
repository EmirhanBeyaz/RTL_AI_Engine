"""Read-only diagnostics for the EC-18 local release."""
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import sqlite3
import subprocess
import sys

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import DiskReserve, DiskReserveError, sha256
from rtl_engine.job_service import load_job_profiles
from rtl_engine.local_model import hardware, library_directory, pinned_file, runtime_environment, validate_model_assets
from scripts.check_pre_ec17_gpu import locks

TOOLS = {
    "yosys": ("-V", "0.70+219"), "slang": ("--version", "12.0.0"),
    "eqy": ("--version", "0.70"), "sby": ("--version", "0.70"),
    "bitwuzla": ("--version", "0.9.1"), "sta": ("-version", "3.1.0"),
    "iverilog": ("-V", "14.0"), "vvp": ("-V", "14.0"),
    "verilator": ("--version", "5.053"),
    "openroad": ("-version", None), "sv2v": ("--version", "0.0.13"),
    "node": ("--version", "v18."), "npm": ("--version", None),
}
CORE = {"yosys", "slang", "eqy", "sby", "bitwuzla", "sta", "iverilog", "vvp", "verilator"}


def probe(argv, *, env=None):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=10, env=env)
    except (OSError, subprocess.SubprocessError):
        return None


def program(name, option, expected):
    local = {"openroad": PROJECT / ".cache/ec09-r1-openroad/install/usr/bin/openroad",
             "sv2v": PROJECT / ".tools/sv2v/v0.0.13/sv2v"}
    path = shutil.which(name) or (str(local[name]) if name in local and local[name].is_file() else None)
    env = None
    if path and name == "openroad" and path == str(local["openroad"]):
        installation = local["openroad"].parents[2]
        libraries = ("opt/or-tools/lib", "usr/lib/x86_64-linux-gnu", "usr/lib/tcltk/x86_64-linux-gnu/tclreadline2.3.8")
        env = {**os.environ, "LD_LIBRARY_PATH": os.pathsep.join(str(installation / folder) for folder in libraries)}
    result = probe([path, option], env=env) if path else None
    lines = (result.stdout + result.stderr).splitlines() if result else []
    value = next((line.strip() for line in lines if line.strip()), None)
    status = ("MISSING" if not path else "ERROR" if not result or result.returncode or not value
              else "INCOMPATIBLE" if expected and expected not in value else "PASS")
    return {"status": status, "version": value, "path": path,
            "executable_sha256": sha256(Path(path)) if path and Path(path).is_file() else None}


def database(path):
    if not path.is_file():
        return {"status": "NOT_INITIALIZED"}
    try:
        with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3) as db:
            tables = [name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            status = "PASS" if db.execute("PRAGMA quick_check").fetchone() == ("ok",) else "ERROR"
            user_version, = db.execute("PRAGMA user_version").fetchone()
    except sqlite3.Error:
        return {"status": "ERROR"}
    queue = "jobs" in tables
    indexes = {"experiments", "trials"} <= set(tables)
    return {"status": status, "sqlite_user_version": user_version, "tables": tables,
            "effective_layout": ("queue/2" if "submissions" in tables else "queue/1")
            if queue else "experiment-index/1" if indexes else "unrecognized"}


def nearest(path):
    while not path.exists():
        path = path.parent
    return path


def upstream():
    lock = json.loads((PROJECT / "configs/cv32e40p_source.lock.json").read_text())
    source = PROJECT / lock["directory"]
    git = probe(["git", "-C", str(source), "rev-parse", "HEAD", "HEAD^{tree}"]) if (source / ".git").exists() else None
    good = (git is not None and git.returncode == 0 and git.stdout.split() == [lock["commit"], lock["git_tree"]])
    verified = sum((source / name).is_file() and sha256(source / name) == digest
                   for name, digest in lock["file_sha256"].items()) if good else 0
    return {"status": "PASS" if verified == lock["tracked_file_count"] else "ERROR",
            "commit": lock["commit"], "git_tree": lock["git_tree"], "verified_files": verified}


def model_assets(gpu):
    rows = {}
    for size in ("05", "15"):
        lock = locks(size)[int(gpu)]
        name = lock["model"]["repository"]
        try:
            validate_model_assets(lock)
            server = pinned_file(lock["runtime"]["server"])
            result = probe([str(server), "--list-devices"] if gpu else [str(server), "--version"],
                           env=runtime_environment(library_directory(lock)))
            output = (result.stdout + result.stderr).splitlines() if result else []
            version_line = next((line.strip() for line in output if "version:" in line.lower()), None)
            detected = any("CUDA0:" in line for line in output)
            status = ("ERROR" if not result or result.returncode else "UNAVAILABLE" if gpu and not detected
                      else "PASS")
            rows[name] = {"status": status, "sha256": lock["model"]["sha256"], "assets_verified": True,
                          "native_cuda_device": detected, "native_version": version_line, "runtime": lock["runtime"]["release"]}
        except (OSError, ValueError):
            rows[name] = {"status": "MISSING_OR_INTEGRITY_ERROR", "assets_verified": False}
    return rows


def report(args):
    machine = hardware()
    release = platform.freedesktop_os_release()
    os_status = "PASS" if (release["ID"], release["VERSION_ID"], platform.machine()) == ("ubuntu", "24.04", "x86_64") else "UNVERIFIED"
    versions = {name: program(name, *pins) for name, pins in TOOLS.items()}
    plugin = probe(["yosys", "-Q", "-T", "-p", "plugin -i slang; help read_slang"])
    plugin_ok = bool(plugin and plugin.returncode == 0 and "read_slang [options]" in plugin.stdout)
    software = {}
    for line in (PROJECT / "requirements-dev.txt").read_text().splitlines():
        name, expected = line.split("==")
        try:
            observed = version(name)
        except PackageNotFoundError:
            observed = None
        software[name] = {"expected": expected, "version": observed, "status": "PASS" if observed == expected else "MISSING" if observed is None else "INCOMPATIBLE"}
    liberty = json.loads((PROJECT / "configs/technology/nangate45_typical.json").read_text())
    libfile = PROJECT / "configs/technology" / liberty["liberty_path"]
    actual = sha256(libfile) if libfile.is_file() else None
    storage = {}
    for label, path in (("state", args.state), ("experiments", args.db.parent)):
        parent = nearest(path)
        limit = DiskReserve(parent)
        try:
            limit.check()
            state = "PASS" if parent.is_dir() and os.access(parent, os.W_OK | os.X_OK) else "NOT_WRITABLE"
        except DiskReserveError:
            state = "INSUFFICIENT_DISK"
        storage[label] = {"status": state, "path": str(path), **limit.describe()}
    try:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", args.port))
        port_status = "AVAILABLE"
    except OSError as error:
        port_status = "PORT_IN_USE" if error.errno == 98 else "UNAVAILABLE"
    try:
        profiles = load_job_profiles(args.profiles)
        profile_status = {"status": "PASS", "profiles": sorted(profiles)}
    except (OSError, ValueError, TypeError, KeyError):
        profile_status = {"status": "ERROR"}
    source = upstream()
    models = ({"cpu": model_assets(False), "cuda": model_assets(True)} if args.models
              else {"status": "NOT_RUN", "reason": "Enable with --models"})
    databases = {"queue": database(args.state / "jobs.sqlite3"), "experiments": database(args.db)}
    required = {"host": os_status == "PASS", "python": sys.version_info[:2] == (3, 12),
                "eda": all(versions[name]["status"] == "PASS" for name in CORE), "yosys_slang": plugin_ok,
                "liberty": actual == liberty["liberty_sha256"],
                "storage": all(row["status"] == "PASS" for row in storage.values()),
                "port": port_status == "AVAILABLE", "profiles": profile_status["status"] == "PASS",
                "database": all(row["status"] in {"PASS", "NOT_INITIALIZED"} for row in databases.values())}
    if args.development:
        required["development"] = (all(x["status"] == "PASS" for x in software.values()) and
                                   versions["node"]["status"] == "PASS" and source["status"] == "PASS")
    return {"schema_version": 1, "status": "PASS" if all(required.values()) else "ERROR", "required": required,
            "host": {"release": release["PRETTY_NAME"], "architecture": platform.machine(), **machine},
            "python": {"version": platform.python_version(), "executable": sys.executable,
                       "virtual_environment": sys.prefix != sys.base_prefix, "development_packages": software},
            "tools": {name: {"required": name in CORE, **row} for name, row in versions.items()},
            "nangate45": {**liberty, "observed_sha256": actual}, "upstream": source,
            "paths": storage, "port": {"value": args.port, "status": port_status},
            "configuration": profile_status, "sqlite": {"version": sqlite3.sqlite_version, "databases": databases},
            "model_assets": models}

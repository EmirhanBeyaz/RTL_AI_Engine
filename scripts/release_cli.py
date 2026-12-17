"""Install the local release environment and control the existing loopback service."""
import argparse
from contextlib import contextmanager
import fcntl
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import subprocess
import sys
import time

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import DiskReserve, DiskReserveError
from rtl_engine.job_service import load_job_profiles

DEFAULT = PROJECT / "artifacts" / "release-runtime"


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    actual = path.lstat()
    if not stat.S_ISDIR(actual.st_mode) or actual.st_uid != os.getuid() or actual.st_mode & 0o077:
        raise ValueError("State directory must be owned by the operator with mode 0700")


def private_file(path, flags):
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, 0o600)
    actual = os.fstat(fd)
    if not stat.S_ISREG(actual.st_mode) or actual.st_uid != os.getuid() or actual.st_mode & 0o077 or actual.st_nlink != 1:
        os.close(fd)
        raise ValueError("Expected an operator-owned private file")
    return fd


@contextmanager
def controller(state):
    private_directory(state)
    with os.fdopen(private_file(state / "controller.lock", os.O_RDWR | os.O_CREAT), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def token_file(state, *, create=False):
    path = state / "api.token"
    if create and not path.exists():
        token = secrets.token_urlsafe(40)
        with os.fdopen(private_file(path, os.O_WRONLY | os.O_EXCL | os.O_CREAT), "w") as file:
            file.write(token + "\n")
    with os.fdopen(private_file(path, os.O_RDONLY), "r") as file:
        token = file.read(259).rstrip("\n")
    if not re.fullmatch(r"[!-~]{32,256}", token):
        raise ValueError("Invalid local API token file")
    return token


def identity(pid):
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        if state[0] != "Z":
            return {"boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                    "start_ticks": int(state[19])}
    except (OSError, IndexError, ValueError):
        return None
    return None


@contextmanager
def live_pid(state):
    metadata = state / "server.json"
    descriptor = None
    record = None
    try:
        with os.fdopen(private_file(metadata, os.O_RDONLY), "r") as file:
            record = json.load(file)
        pid = record["pid"]
        if type(pid) is not int or pid <= 1:
            raise ValueError("Invalid service identity")
        descriptor = os.pidfd_open(pid)
        if identity(pid) != record["identity"]:
            os.close(descriptor)
            descriptor = None
    except (FileNotFoundError, ProcessLookupError):
        pass
    try:
        yield descriptor, record
    finally:
        if descriptor is not None:
            os.close(descriptor)


def health(state, port):
    connection = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/v1/health", headers={"Authorization": "Bearer " + token_file(state)})
        response = connection.getresponse()
        if response.status == 200:
            result = json.loads(response.read(2048))
            return result if result.get("status") == "PASS" else None
    except (OSError, ValueError):
        return None
    finally:
        connection.close()
    return None


def status(args):
    with live_pid(args.state) as (fd, entry):
        if fd is None:
            return {"status": "STOPPED"}
        ready = health(args.state, entry["port"])
        return {"status": "PASS" if ready else "UNAVAILABLE", "port": entry["port"],
                "pid": entry["pid"], "health": ready,
                "url": f"http://127.0.0.1:{entry['port']}/workbench/" if entry["workbench"] else None,
                "token_file": str(args.state / "api.token")}


def configure(args):
    if not 1 <= args.capacity <= 256:
        raise ValueError("Queue capacity must be in [1, 256]")
    load_job_profiles(args.profiles)
    if args.reserve is not None:
        os.environ["RTL_ENGINE_MIN_FREE_BYTES"] = str(args.reserve)
    DiskReserve(args.state).check()
    DiskReserve(args.db.parent).check()
    command = [sys.executable, "-m", "rtl_engine", "--db", str(args.db), "serve",
               "--state-root", str(args.state), "--profiles", str(args.profiles),
               "--port", str(args.port), "--queue-capacity", str(args.capacity)]
    for flag, path in (("--instance-report", args.instance_report), ("--timing-report", args.timing_report),
                       ("--physical-report", args.physical_report), ("--doctor-report", getattr(args, "doctor_report", None))):
        if path:
            command.extend((flag, str(path)))
    return command + (["--workbench"] if args.workbench else [])


def start(args):
    command = configure(args)
    with live_pid(args.state) as (fd, _):
        if fd is not None:
            raise ValueError("A service already owns this state directory")
    key = token_file(args.state, create=True)
    with os.fdopen(private_file(args.state / "server.log", os.O_WRONLY | os.O_CREAT | os.O_APPEND), "a") as log:
        process = subprocess.Popen(command, cwd=PROJECT, env={**os.environ, "RTL_ENGINE_API_TOKEN": key},
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise ValueError("Service startup failed. See server.log")
            if health(args.state, args.port):
                break
            time.sleep(.1)
        else:
            raise ValueError("Service startup timed out. See server.log")
        record = {"pid": process.pid, "identity": identity(process.pid), "port": args.port, "workbench": args.workbench}
        if record["identity"] is None:
            raise ValueError("Service exited during startup")
        temp = args.state / "starting.json"
        with os.fdopen(private_file(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC), "w") as file:
            json.dump(record, file)
        temp.replace(args.state / "server.json")
        return status(args)
    except BaseException:
        process.terminate()
        process.wait(timeout=20)
        raise


def stop(args):
    with live_pid(args.state) as (fd, entry):
        if fd is not None:
            try:
                signal.pidfd_send_signal(fd, signal.SIGTERM)
            except ProcessLookupError:
                pass
            deadline = time.monotonic() + 25
            while identity(entry["pid"]) == entry["identity"]:
                if time.monotonic() >= deadline:
                    raise ValueError("Service is still stopping. See server.log")
                time.sleep(.1)
        (args.state / "server.json").unlink(missing_ok=True)
    return {"status": "STOPPED"}


def link_if_missing(path, resource):
    if not resource.is_dir():
        raise ValueError(f"Dependency directory is missing: {resource}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() and path.resolve() != resource.resolve():
        raise ValueError(f"Existing dependency link points elsewhere: {path}")
    if not path.exists() and not path.is_symlink():
        path.symlink_to(resource.resolve(), target_is_directory=True)


def setup(args):
    environment = PROJECT / ".venv"
    if args.reuse_from:
        source = args.reuse_from.resolve()
        for name in ("oss-cad-suite", "opensta", "nangate45", "sv2v"):
            link_if_missing(PROJECT / ".tools" / name, source / ".tools" / name)
        link_if_missing(PROJECT / "third_party/cv32e40p", source / "third_party/cv32e40p")
        if (source / ".tools/demo-models").is_dir():
            link_if_missing(PROJECT / ".tools/desktop-model-assets", source / ".tools")
    python = environment / "bin/python"
    if not python.is_file():
        DiskReserve(PROJECT).check(100_000_000)
        subprocess.run([sys.executable, "-m", "venv", str(environment)], check=True)
    if args.wheelhouse:
        if not args.wheelhouse.is_dir():
            raise ValueError("Wheelhouse directory is missing")
        subprocess.run([str(python), "-m", "pip", "--disable-pip-version-check", "install", "--no-index",
                        "--find-links", str(args.wheelhouse), "-r", str(PROJECT / "requirements-dev.txt")], check=True,
                       stdout=sys.stderr)
    with controller(args.state):
        token_file(args.state, create=True)
    return {"status": "PASS", "scope": "local bootstrap", "python": str(python),
            "shared_assets_from": str(args.reuse_from.resolve()) if args.reuse_from else None,
            "dependency_validation": "run doctor"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=DEFAULT / "state")
    parser.add_argument("--db", type=Path, default=DEFAULT / "experiments.sqlite3")
    parser.add_argument("--profiles", type=Path, default=PROJECT / "configs/demo_job_profiles.json")
    parser.add_argument("--port", type=int, default=8765)
    commands = parser.add_subparsers(dest="action", required=True)
    install = commands.add_parser("setup")
    install.add_argument("--reuse-from", type=Path)
    install.add_argument("--wheelhouse", type=Path)
    doctor = commands.add_parser("doctor")
    doctor.add_argument("--models", action="store_true")
    doctor.add_argument("--development", action="store_true")
    service = commands.add_parser("start")
    service.add_argument("--workbench", action="store_true")
    service.add_argument("--capacity", type=int, default=32)
    service.add_argument("--reserve", type=int)
    for name in ("instance", "physical", "timing", "doctor"):
        service.add_argument(f"--{name}-report", type=Path)
    commands.add_parser("stop")
    commands.add_parser("status")
    args = parser.parse_args(argv)
    args.state, args.db = args.state.absolute(), args.db.absolute()
    try:
        if not 1 <= args.port <= 65535:
            raise ValueError("Port must be in [1, 65535]")
        if args.action == "doctor":
            from scripts.release_doctor import report
            result = report(args)
        elif args.action == "setup":
            result = setup(args)
        else:
            with controller(args.state):
                result = {"start": start, "stop": stop, "status": status}[args.action](args)
    except (ValueError, OSError, DiskReserveError, subprocess.SubprocessError) as error:
        print(json.dumps({"status": "ERROR", "error": str(error)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["status"] in {"PASS", "STOPPED"} else 2


if __name__ == "__main__":
    raise SystemExit(main())

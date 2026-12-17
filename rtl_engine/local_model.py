"""Pinned offline llama.cpp lifecycle with one resident managed model."""
from contextlib import contextmanager
import fcntl
import hashlib
import http.client
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import tarfile
import tempfile
from threading import Event, Lock, Thread
import time

from .candidate_providers import CALL_LIMIT, ChatProvider, Location, ProviderError, ProviderIdentity
from .eda_runner import PROJECT
from .execution import ExecutionBudget, sha256

_resident = Lock()


@contextmanager
def managed_slot(budget):
    while not _resident.acquire(timeout=min(0.1, budget.check())):
        pass
    try:
        cache = PROJECT / ".cache"
        cache.mkdir(exist_ok=True)
        fd = os.open(cache / "managed-llama.lock", os.O_CREAT | os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "r+b") as slot:
            while True:
                remaining = budget.check()
                try:
                    fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    budget.cancel.wait(min(0.1, remaining))
            yield
    finally:
        _resident.release()


def hardware():
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        name, value = line.split(":", 1)
        if name in {"MemTotal", "MemAvailable"}:
            memory[name] = int(value.split()[0]) * 1024
    gpus = []
    try:
        result = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free,driver_version", "--format=csv,noheader,nounits"],
                                capture_output=True, text=True, timeout=1.5)
        if result.returncode == 0:
            for row in result.stdout.splitlines():
                name, total, free, driver = (field.strip() for field in row.split(","))
                gpus.append({"name": name, "total_vram_bytes": int(total) * 2**20, "free_vram_bytes": int(free) * 2**20, "driver": driver})
    except (OSError, subprocess.TimeoutExpired, ValueError):
        pass
    return {"logical_cpus": os.cpu_count(), "available_ram_bytes": memory.get("MemAvailable"), "total_ram_bytes": memory.get("MemTotal"),
            "free_disk_bytes": shutil.disk_usage(PROJECT).free,
            "cuda_status": "DETECTED" if gpus else "UNAVAILABLE", "gpus": gpus}


def asset_path(name):
    if not isinstance(name, str):
        raise ValueError("Invalid model package path")
    tools = PROJECT / ".tools"
    logical = PROJECT / name
    if not logical.is_relative_to(tools) or ".." in logical.parts:
        raise ValueError("Managed model assets must use .tools paths")
    relative = logical.relative_to(tools)
    if not relative.parts or relative.parts[0] == "desktop-model-assets":
        raise ValueError("The shared asset directory is an installation detail")
    shared = tools / "desktop-model-assets"
    roots = (tools, shared.resolve(strict=True)) if shared.is_symlink() else (tools,)
    for root in roots:
        try:
            path = (root / relative).resolve(strict=True)
        except FileNotFoundError:
            continue
        if not path.is_relative_to(root):
            raise ValueError("Managed model asset leaves the configured directory")
        return path
    raise FileNotFoundError("Managed model asset is missing")


def pinned_file(name):
    path = asset_path(name)
    if not path.is_file():
        raise ValueError("Managed model asset must be a regular file")
    return path


def validate_model_assets(lock):
    runtime, model = lock["runtime"], lock["model"]
    for section, field in ((runtime, "archive"), (model, "file")):
        if sha256(pinned_file(section[field])) != section["sha256"]:
            raise ValueError("Local model or runtime package differs from the pinned digest")
    location = pinned_file(runtime["server"]).parent.parent
    server = Path(runtime["server"])
    server_member = server.relative_to(server.parent.parent).as_posix()
    checked_server = validate_runtime_archive(runtime, location, server_member)
    if not checked_server:
        raise ValueError("Pinned archive does not contain the selected executable")
    if libraries := runtime.get("libraries"):
        directory = library_directory(lock, search=False)
        expected = validate_runtime_archive(libraries, directory)
        actual = {path.relative_to(directory).as_posix() for path in directory.rglob("*")
                  if path.is_file() or path.is_symlink()}
        if expected != actual:
            raise ValueError("Installed CUDA library directory differs from the pinned archive")


def validate_runtime_archive(package, location, executable=None):
    archive_path = pinned_file(package["archive"])
    if executable is None and sha256(archive_path) != package["sha256"]:
        raise ValueError("CUDA library package differs from the pinned digest")
    verified = set()
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive:
            local = location / member.name
            if not local.resolve().is_relative_to(location):
                raise ValueError("Runtime archive leaves its installed root")
            if member.isfile():
                with archive.extractfile(member) as data:
                    if sha256(local) != hashlib.file_digest(data, "sha256").hexdigest():
                        raise ValueError("Installed runtime differs from the pinned archive")
                verified.add(member.name)
            elif member.issym():
                if not local.is_symlink() or os.readlink(local) != member.linkname:
                    raise ValueError("Installed runtime link differs from the pinned archive")
                verified.add(member.name)
    return executable in verified if executable else verified


def library_directory(lock, *, search=True):
    libraries = lock["runtime"].get("libraries")
    if libraries is None:
        return None
    path = asset_path(libraries["root"])
    if not path.is_dir() or ":" in str(path):
        raise ValueError("Managed runtime libraries must be inside the project's .tools directory")
    target = (path / libraries.get("search", ".")).resolve(strict=True) if search else path
    if not target.is_relative_to(path) or not target.is_dir() or ":" in str(target):
        raise ValueError("Invalid managed library search directory")
    return target


def runtime_environment(libraries=None):
    env = {name: os.environ[name] for name in ("PATH", "LANG", "LC_ALL") if name in os.environ}
    if libraries is not None:
        env["LD_LIBRARY_PATH"] = str(libraries)
    return env


def local_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def llama_command(lock, port, context, threads, device, gpu_layers=None):
    return [str(pinned_file(lock["runtime"]["server"])), "--offline", "--no-webui", "--host", "127.0.0.1", "--port", str(port),
            "--alias", lock["model"]["alias"], "--model", str(pinned_file(lock["model"]["file"])), "--threads", str(threads),
            "--ctx-size", str(context), "--parallel", "1", "--n-gpu-layers", "0" if device == "cpu" else str(gpu_layers or 999),
            "--log-verbosity", "1" if device == "cpu" else "4",
            *(["--device", "CUDA0"] if device == "gpu" else [])]


def _usage(pid):
    try:
        status = Path(f"/proc/{pid}/status").read_text()
        peak = re.search(r"^VmHWM:\s+(\d+) kB", status, re.M)
        stat = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return {"observed_peak_rss_bytes": int(peak[1]) * 1024 if peak else None,
                "observed_cpu_seconds": (int(stat[11]) + int(stat[12])) / os.sysconf("SC_CLK_TCK"), "observed_peak_vram_bytes": None}
    except (OSError, ValueError, IndexError):
        return {}


def _owns_loopback_port(pid, port):
    descriptors = Path(f"/proc/{pid}/fd")
    try:
        sockets = set()
        for fd in descriptors.iterdir():
            try:
                match = re.fullmatch(r"socket:\[(\d+)\]", os.readlink(fd))
            except FileNotFoundError:
                continue
            if match:
                sockets.add(match[1])
        bind = f"0100007F:{port:04X}"
        return any(len(row) > 9 and row[1] == bind and row[3] == "0A" and row[9] in sockets
                   for row in (line.split() for line in Path(f"/proc/{pid}/net/tcp").read_text().splitlines()[1:]))
    except OSError:
        return False


def gpu_process_vram(pid):
    """Observed compute allocation for this PID on its selected device, or unavailable."""
    try:
        output = subprocess.check_output(
            ["nvidia-smi", "-i", "0", "--query-compute-apps=pid,used_gpu_memory", "--format=csv,noheader,nounits"],
            timeout=1, stderr=subprocess.DEVNULL, text=True)
        allocated = 0
        for row in output.splitlines():
            owner, memory = row.split(",")
            if int(owner) == pid:
                allocated += int(memory) * 2**20
        return allocated
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def native_offload(log):
    raw = os.pread(log.fileno(), 262144, 0)
    match = re.search(rb"(?m)^[^\r\n]{0,80}\boffloaded (\d+)/(\d+) layers to GPU\b", raw)
    return {"offloaded_layers": int(match[1]), "total_layers": int(match[2])} if match else None


@contextmanager
def llama_process(command, budget, log, receipt, *, ram_limit=None, vram_limit=None, libraries=None):
    port = int(command[command.index("--port") + 1])
    started = time.monotonic()
    env = runtime_environment(libraries)
    process = subprocess.Popen(command, stdout=log, stderr=log, start_new_session=True, env=env)
    gpu = command[command.index("--n-gpu-layers") + 1] != "0"
    stopping = Event()
    observed = {"observed_peak_rss_bytes": None, "observed_cpu_seconds": None, "observed_peak_vram_bytes": None}
    exceeded = Event()

    def sample():
        for name, value in _usage(process.pid).items():
            if value is not None:
                observed[name] = max(observed[name] or 0, value)
        if gpu and (vram := gpu_process_vram(process.pid)) is not None:
            observed["observed_peak_vram_bytes"] = max(observed["observed_peak_vram_bytes"] or 0, vram)
        if any(cap is not None and (observed[field] or 0) > cap for cap, field in
               ((ram_limit, "observed_peak_rss_bytes"), (vram_limit, "observed_peak_vram_bytes"))):
            exceeded.set()
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    def monitor():
        while not stopping.is_set() and process.poll() is None:
            sample()
            if stopping.wait(0.2):
                break

    watcher = Thread(target=monitor, daemon=True)
    watcher.start()
    try:
        while True:
            remaining = budget.check()
            if process.poll() is not None:
                if exceeded.is_set():
                    raise ProviderError("RESOURCE_BUDGET_EXCEEDED")
                raw = os.pread(log.fileno(), 65536, 0).lower()
                raise ProviderError("OOM" if any(s in raw for s in (b"out of memory", b"failed to allocate")) else "LOCAL_RUNTIME_ERROR")
            if not _owns_loopback_port(process.pid, port):
                budget.cancel.wait(min(remaining, 0.1))
                continue
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=min(remaining, 0.5))
            try:
                conn.request("GET", "/health")
                if conn.getresponse().status == 200:
                    break
            except (OSError, http.client.HTTPException):
                pass
            finally:
                conn.close()
            budget.cancel.wait(min(remaining, 0.1))
        receipt.update(loaded=True, load_seconds=round(time.monotonic() - started, 6))
        if gpu:
            offload = native_offload(log)
            layers = int(command[command.index("--n-gpu-layers") + 1])
            receipt["native_offload"] = offload
            if (not offload or not offload["offloaded_layers"]
                    or offload["offloaded_layers"] != min(layers, offload["total_layers"])):
                raise ProviderError("GPU_OFFLOAD_UNVERIFIED")
        try:
            yield
        except ProviderError:
            if exceeded.is_set():
                raise ProviderError("RESOURCE_BUDGET_EXCEEDED") from None
            if process.poll() is not None:
                if re.search(rb"out of memory|failed to allocate", os.pread(log.fileno(), 65536, 0), re.I):
                    raise ProviderError("OOM") from None
            raise
        if exceeded.is_set():
            raise ProviderError("RESOURCE_BUDGET_EXCEEDED")
    finally:
        stopping.set()
        watcher.join()
        if process.poll() is None:
            sample()
        receipt.update(observed)
        unload_start = time.monotonic()
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        receipt["unloaded"] = process.poll() is not None
        receipt["unload_seconds"] = round(time.monotonic() - unload_start, 6)
        if gpu:
            remaining = gpu_process_vram(process.pid)
            for _ in range(3):
                if remaining == 0:
                    break
                time.sleep(0.1)
                remaining = gpu_process_vram(process.pid)
            receipt["post_exit_process_vram_bytes"] = remaining
            receipt["vram_release_observed"] = None if remaining is None else remaining == 0


class ManagedLlama:
    def __init__(self, lock, *, device, context, threads, quantization, proposal_format=None,
                 gpu_layers=None, max_ram_bytes=None, max_vram_bytes=None):
        if (device not in ("cpu", "gpu") or type(context) is not int or not 256 <= context <= 32768
                or type(threads) is not int or not 1 <= threads <= 32 or not isinstance(quantization, str)
                or not re.fullmatch(r"[A-Za-z0-9_]{2,32}", quantization)):
            raise ValueError("Invalid managed llama.cpp resource configuration")
        if ((gpu_layers is not None and (device != "gpu" or type(gpu_layers) is not int or not 1 <= gpu_layers <= 999))
                or (max_vram_bytes is not None and device != "gpu")
                or any(cap is not None and (type(cap) is not int or not 2**20 <= cap <= 2**46)
                       for cap in (max_ram_bytes, max_vram_bytes))):
            raise ValueError("Invalid managed offloading or resource budget")
        self.lock, self.device, self.context, self.threads = lock, device, context, threads
        self.quantization, self.proposal_format = quantization, proposal_format
        self.identity = ProviderIdentity("managed_llama_cpp", Location.LOCAL, lock["model"]["alias"])
        ChatProvider(self.identity.model, Location.LOCAL, proposal_format=proposal_format)
        self.model_bytes = pinned_file(lock["model"]["file"]).stat().st_size
        self.estimate_bytes = self.model_bytes + 512 * 2**20 + context * 65536
        self.gpu_layers = (gpu_layers or 999) if device == "gpu" else 0
        self.max_ram_bytes, self.max_vram_bytes = max_ram_bytes, max_vram_bytes
        # Full model admission is conservative for partial offload, whose allocation depends on the pinned build.
        self.vram_estimate = self.estimate_bytes if device == "gpu" else None
        self.resource_receipt = {}

    def capability(self):
        return {"device": self.device, "configured_context_tokens": self.context, "asset_quantization": self.quantization,
                "model_bytes": self.model_bytes, "estimated_load_bytes": self.estimate_bytes, "runtime_version": self.lock["runtime"]["release"],
                "model_sha256": self.lock["model"]["sha256"], "max_resident_managed_models": 1,
                "gpu_layers": self.gpu_layers, "estimated_vram_bytes": self.vram_estimate,
                "max_ram_bytes": self.max_ram_bytes, "max_vram_bytes": self.max_vram_bytes}

    def health(self, budget):
        budget.check()
        available = hardware()
        allowance = CALL_LIMIT.get()
        effective = {"max_ram_bytes": self.max_ram_bytes, "max_vram_bytes": self.max_vram_bytes}
        if allowance is not None and hasattr(allowance, "resource_limit"):
            effective = {name: allowance.resource_limit(name, cap) for name, cap in effective.items()}
        result = {"status": "NOT_LOADED", "device": self.device, "resources": available, "effective_limits": effective}
        if self.device == "gpu" and not available["gpus"]:
            result["status"] = "GPU_UNAVAILABLE"
        elif (min(available["available_ram_bytes"] or 0, effective["max_ram_bytes"] or self.estimate_bytes) < self.estimate_bytes
              or (self.device == "gpu" and min(available["gpus"][0]["free_vram_bytes"],
                                               effective["max_vram_bytes"] or self.vram_estimate) < self.vram_estimate)):
            result["status"] = "RESOURCE_BUDGET_EXCEEDED"
        return result

    def _call(self, action, args, budget):
        self.resource_receipt = {**self.capability(), "loaded": False}
        with managed_slot(budget):
            status = self.health(budget)
            self.resource_receipt["effective_limits"] = status["effective_limits"]
            if status["status"] != "NOT_LOADED":
                raise ProviderError(status["status"])
            try:
                validate_model_assets(self.lock)
            except (ValueError, OSError, tarfile.TarError) as error:
                raise ProviderError("MODEL_ASSET_INTEGRITY_ERROR") from error
            if self.device == "gpu":
                try:
                    devices = subprocess.run([pinned_file(self.lock["runtime"]["server"]), "--list-devices"],
                                             capture_output=True, text=True, timeout=min(5, budget.check()),
                                             env=runtime_environment(library_directory(self.lock)))
                except subprocess.TimeoutExpired as error:
                    raise ProviderError("GPU_UNAVAILABLE") from error
                if devices.returncode or not re.search(r"\bCUDA\d+\s*:", devices.stdout + devices.stderr):
                    raise ProviderError("GPU_UNAVAILABLE")
            port = local_port()
            command = llama_command(self.lock, port, self.context, self.threads, self.device, self.gpu_layers)
            with tempfile.TemporaryFile() as log, llama_process(command, budget, log, self.resource_receipt,
                                                                ram_limit=status["effective_limits"]["max_ram_bytes"],
                                                                vram_limit=status["effective_limits"]["max_vram_bytes"],
                                                                libraries=library_directory(self.lock)):
                delegate = ChatProvider(self.identity.model, Location.LOCAL, port=port, proposal_format=self.proposal_format)
                result = getattr(delegate, action)(*args, budget)
            if self.device == "gpu" and self.resource_receipt.get("vram_release_observed") is not True:
                raise ProviderError("GPU_RESOURCE_RELEASE_UNVERIFIED")
            return result

    def propose(self, request, budget):
        return self._call("propose", (request,), budget)

    def review(self, request, rtl, budget):
        return self._call("review", (request, rtl), budget)

    def advisory(self, instructions, prompt, schema, budget):
        return self._call("advisory", (instructions, prompt, schema), budget)

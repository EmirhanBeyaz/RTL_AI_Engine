"""Persist desktop model settings and bind a local workflow to each submitted job."""
from copy import deepcopy
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from threading import Event, Lock, RLock
import time

from .candidate_providers import ProviderError
from .eda_runner import PROJECT
from .execution import DiskReserve, ExecutionBudget, ExecutionStopped, sha256
from .experiment_manager import fingerprint
from .local_model import pinned_file
from .model_routes import _load_managed_routes
from .provider_policy import capabilities
from .region_transformations import TYPED_REGIONS

MODEL_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}")
ROLES = ("generate", "review", "repair", "analysis", "ranking", "explanation", "cex_analysis")
MAX_MODELS = 8
MAX_WORKFLOWS = 8
CPU_LOCKS = ("demo_local_reviewer.lock.json", "demo_local_model.lock.json")
FALLBACK = ["GPU_UNAVAILABLE", "RESOURCE_BUDGET_EXCEEDED", "LOCAL_RUNTIME_ERROR"]


def read_lock(name):
    return json.loads((PROJECT / "configs" / name).read_text())


def discovered_models():
    installed = {}
    cpu = read_lock(CPU_LOCKS[1])["runtime"]
    cuda = read_lock("desktop_cuda_runtime.lock.json")
    for key, name in zip(("qwen05", "qwen15"), CPU_LOCKS):
        lock = read_lock(name)
        for device in ("cpu", "gpu"):
            runtime = cpu if device == "cpu" else cuda
            try:
                for path in (runtime["server"], runtime["archive"], lock["model"]["file"]):
                    pinned_file(path)
                if device == "gpu":
                    pinned_file(runtime["libraries"]["archive"])
            except (OSError, ValueError):
                continue
            installed[f"{key}_{device}"] = {"adapter": "managed", "model": lock["model"]["alias"], "device": device,
                "context_tokens": 8192, "threads": 4, "quantization": "Q4_K_M",
                "lock": {"schema_version": 1, "runtime": runtime, "model": lock["model"]}}
    return installed


class DesktopModels:
    def __init__(self, root):
        self.path = root / "desktop-models.json"
        self.lock = RLock()
        self.probe_lock = Lock()
        self.builtins = discovered_models()
        self.models, self.workflows = {}, {}
        if self.path.exists() or self.path.is_symlink():
            if self.path.is_symlink() or self.path.stat().st_size > 64 * 1024:
                raise ValueError("INVALID_DESKTOP_MODEL_STORE")
            saved = json.loads(self.path.read_text())
            if saved["schema_version"] != 1:
                raise ValueError("INVALID_DESKTOP_MODEL_STORE")
            self.models, self.workflows = saved["models"], saved["workflows"]

    def _save(self, models, workflows):
        payload = {"schema_version": 1, "models": models, "workflows": workflows}
        DiskReserve(self.path.parent).check(128 * 1024)
        with NamedTemporaryFile(mode="w", dir=self.path.parent, prefix=".desktop-models-", delete=False) as stream:
            staging = Path(stream.name)
            try:
                json.dump(payload, stream, ensure_ascii=False)
                stream.flush()
                staging.replace(self.path)
            finally:
                staging.unlink(missing_ok=True)
        self.models, self.workflows = models, workflows

    def _routes(self, workflow, models):
        assignments = workflow["roles"]
        used = set(assignments.values()) | ({workflow["fallback"]} if workflow["fallback"] else set())
        providers = {}
        for key in used:
            row = models.get(key)
            if not row:
                raise ValueError("UNKNOWN_DESKTOP_MODEL")
            if row["adapter"] == "managed":
                entry = {name: row[name] for name in ("device", "context_tokens", "threads", "quantization")}
                entry.update({name: row[name] for name in ("gpu_layers", "max_ram_bytes", "max_vram_bytes") if name in row})
                providers[key] = {**entry, "adapter": "llama_cpp_managed", "managed_lock": row["lock"],
                                  "proposal_format": TYPED_REGIONS}
            else:
                providers[key] = {"adapter": "llama_cpp", "port": row["port"], "model": row["model"],
                                  "context_tokens": row["context_tokens"], "proposal_format": TYPED_REGIONS}
        roles = {name: [key] for name, key in assignments.items()}
        if workflow["fallback"]:
            if (models[assignments["generate"]].get("device") != "gpu"
                    or models[workflow["fallback"]].get("device") != "cpu"):
                raise ValueError("INVALID_DESKTOP_CPU_FALLBACK")
            roles["generate"].append(workflow["fallback"])
        if workflow["native_fallback"]:
            providers["native_baseline"] = {"adapter": "deterministic_regions"}
            roles["generate"].append("native_baseline")
        model_names = {models[key]["model"] for key in used}
        config = {"schema_version": 2, "providers": providers, "roles": roles, "budget": workflow["budget"],
                  "fallback_on": [*FALLBACK, "ABSTAIN", "INVALID_RESPONSE", "PROVIDER_BUDGET_EXCEEDED"]
                  if workflow["native_fallback"] else FALLBACK,
                  "orchestration": {"mode": "hybrid" if workflow["native_fallback"] else
                      "sequential_multi_model" if len(model_names) > 1 else "single_model",
                      "max_repair_rounds": int("repair" in roles), "max_critique_rounds": int("review" in roles)}}
        return config

    def _plans(self):
        models = self.builtins | self.models
        automatic = {}
        if "qwen05_cpu" in models:
            automatic["local_cpu"] = {"roles": {"generate": "qwen05_cpu", **(
                {"review": "qwen15_cpu"} if "qwen15_cpu" in models else {})}, "fallback": None,
                "native_fallback": False, "budget": {"calls": 3, "call_seconds": 25}}
        return models, automatic | self.workflows

    def _resolver(self, key):
        models, workflows = self._plans()
        if key not in workflows:
            raise ValueError("UNKNOWN_DESKTOP_WORKFLOW")
        config = self._routes(workflows[key], models)
        return config, fingerprint(config)

    def resolve(self, key, expected=None):
        with self.lock:
            config, digest = self._resolver(key)
        if expected is not None and digest != expected:
            raise ValueError("DESKTOP_WORKFLOW_CHANGED")
        generator, routes = _load_managed_routes(config, self.path.parent, None, private=True)
        return generator, routes, digest

    def listing(self):
        with self.lock:
            models, workflows = self._plans()
            plans = []
            for key in workflows:
                try:
                    generator, routes, digest = self.resolve(key)
                    routing = routes.describe(generator, False)
                except (ValueError, OSError):
                    continue
                plans.append({"id": key, "sha256": digest, **routing})
            public = [{"id": key, "built_in": key in self.builtins, **{
                name: value for name, value in row.items() if name != "lock"},
                "gguf": row["lock"]["model"]["file"] if key in self.models and "lock" in row else None}
                for key, row in models.items()]
            return {"models": public, "workflows": plans, "assignments": workflows}

    def change(self, data):
        if (not isinstance(data, dict) or set(data) != {"kind", "id", "settings"}
                or not isinstance(data["id"], str) or not MODEL_ID.fullmatch(data["id"])
                or data["kind"] not in ("model", "workflow")):
            raise ValueError("INVALID_DESKTOP_MODEL_CHANGE")
        key, settings = data["id"], data["settings"]
        with self.lock:
            models, workflows = self.models.copy(), self.workflows.copy()
            configs = models if data["kind"] == "model" else workflows
            if key in (set(self.builtins) | {"native_baseline", "local_cpu"}):
                raise ValueError("BUILTIN_DESKTOP_MODEL")
            if settings is None:
                configs.pop(key, None)
            elif data["kind"] == "model":
                configs[key] = self.model(settings)
            else:
                configs[key] = self.workflow(settings)
            if len(models) > MAX_MODELS or len(workflows) > MAX_WORKFLOWS:
                raise ValueError("DESKTOP_MODEL_CAPACITY")
            # Validate all saved bindings before replacing any persisted configuration.
            for plan in workflows.values():
                config = self._routes(plan, self.builtins | models)
                _load_managed_routes(config, self.path.parent, None, private=True)
            self._save(models, workflows)
            return self.listing()

    def model(self, settings):
        if (not isinstance(settings, dict) or not isinstance(settings.get("model"), str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,119}", settings["model"])):
            raise ValueError("INVALID_DESKTOP_MODEL")
        row = deepcopy(settings)
        row.setdefault("context_tokens", 4096)
        if type(row["context_tokens"]) is not int or not 256 <= row["context_tokens"] <= 32768:
            raise ValueError("INVALID_DESKTOP_CONTEXT")
        if row.get("adapter") == "loopback":
            if (set(row) != {"adapter", "model", "port", "context_tokens"}
                    or type(row["port"]) is not int or not 1 <= row["port"] <= 65535):
                raise ValueError("INVALID_DESKTOP_MODEL")
            return row
        if (row.get("adapter") != "managed" or row.get("device") not in ("cpu", "gpu")
                or set(row) - {"model", "adapter", "gguf", "device", "threads", "context_tokens",
                               "quantization", "gpu_layers", "max_ram_bytes", "max_vram_bytes"}):
            raise ValueError("INVALID_DESKTOP_MODEL")
        declared = row.pop("gguf", None)
        path = pinned_file(declared)
        with path.open("rb") as stream:
            if path.suffix.lower() != ".gguf" or stream.read(4) != b"GGUF":
                raise ValueError("INVALID_GGUF_FILE")
        runtime = (read_lock(CPU_LOCKS[1])["runtime"] if row["device"] == "cpu"
                   else read_lock("desktop_cuda_runtime.lock.json"))
        for name in ("server", "archive"):
            pinned_file(runtime[name])
        row.setdefault("threads", 4)
        row.setdefault("quantization", "UNKNOWN")
        row["lock"] = {"schema_version": 1, "runtime": runtime,
                       "model": {"alias": row["model"], "file": (PROJECT / declared).relative_to(PROJECT).as_posix(),
                                 "sha256": sha256(path)}}
        # Reuse provider field validation even before the model has a workflow.
        self._probe_route(row)
        return row

    @staticmethod
    def workflow(settings):
        if (not isinstance(settings, dict) or set(settings) != {"roles", "fallback", "native_fallback", "budget"}
                or not isinstance(settings["roles"], dict) or "generate" not in settings["roles"]
                or set(settings["roles"]) - set(ROLES)
                or any(not isinstance(model, str) or not MODEL_ID.fullmatch(model) for model in settings["roles"].values())
                or type(settings["native_fallback"]) is not bool
                or (settings["fallback"] is not None and
                    (not isinstance(settings["fallback"], str) or not MODEL_ID.fullmatch(settings["fallback"])))):
            raise ValueError("INVALID_DESKTOP_WORKFLOW")
        return settings

    def _probe_route(self, row):
        config = self._routes({"roles": {"generate": "model", "analysis": "model"},
            "native_fallback": False, "fallback": None, "budget": {"calls": 1, "call_seconds": 30}}, {"model": row})
        return _load_managed_routes(config, self.path.parent, None, private=True)

    def probe(self, data):
        if (not isinstance(data, dict) or set(data) != {"id", "inference"} or not isinstance(data["id"], str)
                or type(data["inference"]) is not bool):
            raise ValueError("INVALID_DESKTOP_MODEL_PROBE")
        with self.lock:
            model = (self.builtins | self.models).get(data["id"])
        if model is None:
            raise ValueError("UNKNOWN_DESKTOP_MODEL")
        generator, routes = self._probe_route(model)
        if not self.probe_lock.acquire(blocking=False):
            return {"status": "BUSY", "scope": "model_probe"}
        try:
            budget = ExecutionBudget(time.monotonic() + (30 if data["inference"] else 4), Event())
            if not data["inference"]:
                return {**generator.health(budget), "scope": "availability_check"}
            DiskReserve(self.path.parent).check()
            analyst = routes.tasks["analysis"]
            outcome = analyst.inference_probe(budget)
            return {"status": "PASS", "scope": "synthetic_inference", "result": outcome,
                    "calls": analyst.last_calls, "provider": capabilities(generator.primary)}
        except (ProviderError, ExecutionStopped) as error:
            return {"status": getattr(error, "code", getattr(error, "status", "ERROR")),
                    "scope": "synthetic_inference" if data["inference"] else "availability_check",
                    "calls": routes.tasks["analysis"].last_calls}
        finally:
            self.probe_lock.release()

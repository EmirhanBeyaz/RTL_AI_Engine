"""Authenticated loopback HTTP API for the EDA queue."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import os
import re
import secrets
from shutil import disk_usage
import signal
from threading import BoundedSemaphore, Event, Lock
from urllib.parse import parse_qs, urlsplit

from .instance_optimization import SCHEMA as INSTANCE_SCHEMA, preview as instance_preview
from .experiment_store import ExperimentStore
from .eda_runner import PROJECT
from .job_queue import JobConflict, JobQueue, QueueFull
from .execution import DiskReserveError, save_json
from .imported_projects import IMPORT_BODY_LIMIT, MAX_FILE, MAX_FILES, MAX_SOURCE, ProjectImportError, ProjectRegistry, parse_project
from .desktop_models import DesktopModels
from .job_service import JobEngine, imported_profile, load_job_profiles, read_artifact
from .region_transformations import FAMILY_GUIDANCE
from .local_model import hardware
from .timing_paths import validate_report
from .physical_route import validate_physical_report

JOB_ID = re.compile(r"[0-9a-f]{32}")
MAX_BODY = 8192
PROJECT_UPLOADS = BoundedSemaphore(2)
PREFERENCES_LOCK = Lock()
ASSET = re.compile(r"/workbench/src/[a-z][a-z0-9-]*\.(js|css)")


class RequestError(RuntimeError):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status


class JobHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self, *_args):
        pass

    def send_payload(self, status, payload, media_type="application/json; charset=utf-8", *, static=False):
        self.send_response(status)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if static:
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; "
                             "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(payload)

    def send_json(self, status, value):
        self.send_payload(status, json.dumps(value, ensure_ascii=False).encode())

    def check_origin(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if (self.headers.get_all("Host") != [host]
                or self.headers.get_all("Origin", []) not in ([], [f"http://{host}"])):
            raise RequestError(403, "LOOPBACK_ORIGIN_REQUIRED")

    def authenticate(self):
        self.check_origin()
        auth = self.headers.get_all("Authorization", [])
        expected = f"Bearer {self.server.token}".encode()
        if len(auth) != 1 or not secrets.compare_digest(auth[0].encode("latin-1"), expected):
            raise RequestError(401, "AUTHENTICATION_REQUIRED")

    def body(self, limit=MAX_BODY):
        size = self.headers.get_all("Content-Length", [])
        if (len(size) != 1 or not re.fullmatch(r"[0-9]{1,10}", size[0])
                or self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/json"):
            raise RequestError(400, "INVALID_JSON_BODY")
        if not 0 < int(size[0]) <= limit:
            raise RequestError(413, "BODY_LIMIT")
        try:
            return json.loads(self.rfile.read(int(size[0])))
        except (ValueError, RecursionError) as error:
            raise RequestError(400, "INVALID_JSON_BODY") from error

    def workbench_preferences(self, path):
        update = None
        if self.command == "POST":
            update = self.body(128)
            if (not isinstance(update, dict) or not update or set(update) - {"language", "help_seen"}
                    or ("language" in update and update["language"] not in ("tr", "en"))
                    or ("help_seen" in update and type(update["help_seen"]) is not bool)):
                raise RequestError(400, "INVALID_WORKBENCH_PREFERENCES")
        with PREFERENCES_LOCK:
            try:
                with path.open("rb") as stream:
                    saved = json.loads(stream.read(128))
                if not isinstance(saved, dict):
                    saved = {}
            except (OSError, ValueError):
                saved = {}
            language = saved.get("language")
            value = {"language": language if language in ("tr", "en") else None}
            if type(saved.get("help_seen")) is bool:
                value["help_seen"] = saved["help_seen"]
            if update is not None:
                value.update(update)
                staging = path.with_suffix(f".{secrets.token_hex(8)}.tmp")
                try:
                    save_json(staging, value)
                    staging.replace(path)
                finally:
                    staging.unlink(missing_ok=True)
        return self.send_json(200, value)

    @staticmethod
    def limit(query):
        data = parse_qs(query, keep_blank_values=True, max_num_fields=1)
        values = data.get("limit", ["20"])
        if set(data) - {"limit"} or len(values) != 1 or not re.fullmatch(r"[1-9][0-9]{0,2}", values[0]):
            raise RequestError(400, "INVALID_LIMIT")
        limit = int(values[0])
        if limit > 100:
            raise RequestError(400, "INVALID_LIMIT")
        return limit

    def download(self, job, artifact_id):
        outcome = job["outcome"] or {}
        item = outcome.get("result") if artifact_id is None else outcome.get("artifacts", {}).get(artifact_id)
        if item is None:
            raise RequestError(404, "ARTIFACT_UNAVAILABLE")
        try:
            root = self.server.queue.root / "jobs" / job["id"]
            content = read_artifact(root, item)
        except (OSError, ValueError) as error:
            raise RequestError(409, "ARTIFACT_INTEGRITY_ERROR") from error
        mime = ("application/zip" if artifact_id in {"design-export", "verified-candidate-export"} else
                "application/json" if artifact_id in (None, "instance-impact") else "text/plain; charset=utf-8")
        self.send_payload(200, content, mime)

    def route(self):
        if self.command == "GET" and self.path == "/v1/desktop-identity" and hasattr(self.server, "desktop_identity"):
            self.check_origin()
            return self.send_json(200, {"identity": self.server.desktop_identity})
        if self.command == "GET" and getattr(self.server, "workbench", False):
            if self.path == "/workbench/":
                return self.asset("index.html", "text/html")
            match = ASSET.fullmatch(self.path)
            if match:
                return self.asset(self.path.removeprefix("/workbench/"),
                                  "text/javascript" if match[1] == "js" else "text/css")
        self.authenticate()
        url = urlsplit(self.path)
        if (url.scheme or url.netloc or url.fragment or
                (url.query and (self.command != "GET" or url.path not in {"/v1/jobs", "/v1/instance-catalog", "/v1/reference-baseline"}))):
            raise RequestError(400, "INVALID_REQUEST_TARGET")
        queue = self.server.queue
        if url.path == "/v1/health" and self.command == "GET":
            return self.send_json(200, {"status": "PASS", "scope": "api_ready", "queue_capacity": queue.capacity})
        if url.path == "/v1/environment" and self.command == "GET":
            return self.send_json(200, {"scope": "host_inventory",
                "hardware": {**hardware(), "free_disk_bytes": disk_usage(queue.root).free},
                "queue_capacity": queue.capacity, "doctor": getattr(self.server, "doctor", None)})
        if url.path == "/v1/providers" and self.command == "GET":
            return self.send_json(200, {"schema_version": 1, "profiles": self.server.engine.provider_catalog()})
        if url.path == "/v1/provider-health" and self.command == "POST":
            return self.send_json(200, self.server.engine.provider_health(self.body()))
        if url.path in {"/v1/desktop-models", "/v1/desktop-model-probe"}:
            models = getattr(self.server.engine, "desktop_models", None)
            if models is None:
                raise RequestError(404, "DESKTOP_MODELS_UNAVAILABLE")
            if url.path == "/v1/desktop-model-probe":
                return self.send_json(200, models.probe(self.body()))
            result = models.listing() if self.command == "GET" else models.change(self.body())
            return self.send_json(200, result)
        if url.path == "/v1/timing-analysis" and self.command == "GET":
            report = getattr(self.server, "timing_report", None)
            if report is None:
                raise RequestError(404, "TIMING_ANALYSIS_UNAVAILABLE")
            return self.send_payload(200, report)
        if url.path == "/v1/physical-evaluation" and self.command == "GET":
            report = getattr(self.server, "physical_report", None)
            if report is None:
                raise RequestError(404, "PHYSICAL_EVALUATION_UNAVAILABLE")
            return self.send_payload(200, report)
        if url.path in {"/v1/instance-catalog", "/v1/instance-impact"}:
            if url.path == "/v1/instance-catalog" and self.command == "GET" and url.query:
                query = parse_qs(url.query, max_num_fields=1)
                if set(query) != {"profile"}:
                    raise RequestError(400, "INVALID_INSTANCE_PROFILE")
                try:
                    result = self.server.engine.instance_catalog(query["profile"][0])
                except ValueError as error:
                    raise RequestError(400, str(error)) from None
                return self.send_json(200, result)
            if url.path == "/v1/instance-impact" and self.command == "POST":
                body = self.body()
                if isinstance(body, dict) and set(body) == {"profile", "request"} and isinstance(body["profile"], str):
                    try:
                        _, plan = self.server.engine.instance_preview(body["profile"], body["request"])
                    except ValueError as error:
                        raise RequestError(400, str(error)) from None
                    return self.send_json(200, plan)
            catalog = getattr(self.server, "instance_catalog", None)
            if catalog is None:
                raise RequestError(404, "INSTANCE_ANALYSIS_UNAVAILABLE")
            if url.path == "/v1/instance-catalog" and self.command == "GET":
                return self.send_json(200, catalog)
            if url.path == "/v1/instance-impact" and self.command == "POST":
                try:
                    impact = instance_preview(catalog["hierarchy"], catalog["operations"], body)
                except ValueError as error:
                    raise RequestError(400, str(error)) from error
                return self.send_json(200, impact)
            raise RequestError(404, "ROUTE_NOT_FOUND")
        if url.path in {"/v1/projects", "/v1/project-preflight"}:
            engine = self.server.engine
            if self.command == "GET":
                if url.path == "/v1/project-preflight":
                    return self.send_json(200, {"files": MAX_FILES, "file_bytes": MAX_FILE, "source_bytes": MAX_SOURCE})
                if engine.projects is None:
                    raise RequestError(404, "PROJECT_IMPORT_UNAVAILABLE")
                return self.send_json(200, {"projects": engine.projects.all()})
            if not PROJECT_UPLOADS.acquire(blocking=False):
                raise RequestError(429, "PROJECT_UPLOAD_BUSY")
            try:
                body = self.body(IMPORT_BODY_LIMIT)
                if url.path == "/v1/project-preflight":
                    return self.send_json(200, parse_project(body, preview=True))
                if engine.projects is None:
                    raise RequestError(404, "PROJECT_IMPORT_UNAVAILABLE")
                return self.send_json(201, {"project": engine.projects.create(body, engine.profiles)})
            finally:
                PROJECT_UPLOADS.release()
        if url.path == "/v1/algorithms" and self.command == "GET":
            return self.send_json(200, {"schema_version": 1, "research_method": "UNSELECTED",
                "scope": "Slang elaborated combinational expressions",
                "qualification": ["type and width checks", "RTL equivalence", "RTL-to-mapped proof", "artifact binding", "objective constraints"],
                "families": [{"id": name, "applicability": guidance, "status": "AVAILABLE"}
                             for name, guidance in FAMILY_GUIDANCE.items()],
                "providers": self.server.engine.provider_catalog()})
        if url.path == "/v1/research-evidence" and self.command == "GET":
            path = PROJECT / "artifacts/published/academic-demo.json"
            try:
                with path.open("rb") as stream:
                    raw = stream.read(128 * 1024 + 1)
                if len(raw) > 128 * 1024:
                    raise ValueError("Receipt too large")
                record = json.loads(raw)
            except (OSError, ValueError):
                raise RequestError(404, "RESEARCH_EVIDENCE_UNAVAILABLE") from None
            return self.send_json(200, {"origin": "historical_published_receipt",
                                        "sha256": hashlib.sha256(raw).hexdigest(), "record": record})
        if url.path == "/v1/profiles" and self.command == "GET":
            return self.send_json(200, {"profiles": self.server.engine.catalog()})
        if url.path == "/v1/reference-baseline" and self.command == "GET":
            query = parse_qs(url.query, max_num_fields=1)
            if set(query) != {"profile"} or len(query["profile"]) != 1:
                raise RequestError(400, "INVALID_BASELINE_PROFILE")
            try:
                value = self.server.engine.baseline(query["profile"][0], queue)
            except (ValueError, OSError) as error:
                raise RequestError(400, str(error) if str(error) in {"PROFILE_CHANGED", "BASELINE_UNAVAILABLE"}
                                   else "BASELINE_UNAVAILABLE") from None
            return self.send_json(200, value)
        if url.path == "/v1/baseline-advice" and self.command == "POST":
            try:
                value = self.server.engine.baseline_advice(self.body(), queue)
            except (ValueError, OSError) as error:
                raise RequestError(400, str(error) if str(error) in {"INVALID_BASELINE_ADVICE_REQUEST", "PROFILE_CHANGED"}
                                   else "BASELINE_ADVICE_UNAVAILABLE") from None
            return self.send_json(200, value)
        if url.path == "/v1/studio-advice" and self.command == "POST":
            return self.send_json(200, self.server.engine.studio_advice(self.body(), queue))
        if url.path == "/v1/workbench-preferences" and self.server.workbench:
            return self.workbench_preferences(queue.root / "workbench-preferences.json")
        if url.path == "/v1/jobs":
            if self.command == "GET":
                return self.send_json(200, {"jobs": queue.list(self.limit(url.query))})
            try:
                request = self.server.engine.request(self.body())
            except ValueError as error:
                raise RequestError(400, str(error)) from error
            key = self.headers.get("Idempotency-Key")
            retry = self.headers.get("Retry-Of")
            if ((key is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key))
                    or (retry is not None and (key is None or not JOB_ID.fullmatch(retry)))):
                raise RequestError(400, "INVALID_SUBMISSION_HEADERS")
            return self.send_json(202, queue.submit(request, key=key, retry_of=retry) if key is not None else queue.submit(request))
        parts = url.path.split("/")
        if parts[:3] != ["", "v1", "jobs"] or len(parts) < 4 or not JOB_ID.fullmatch(parts[3]):
            raise RequestError(404, "ROUTE_NOT_FOUND")
        job_id, rest = parts[3], parts[4:]
        if self.command == "POST" and rest == ["retry"]:
            if self.headers.get("Content-Length", "0") != "0" or self.headers.get("Transfer-Encoding"):
                raise RequestError(400, "UNEXPECTED_BODY")
            key = self.headers.get("Idempotency-Key", "")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key):
                raise RequestError(400, "INVALID_SUBMISSION_HEADERS")
            consent = self.headers.get("Allow-Remote-Source")
            if consent not in {None, "true"}:
                raise RequestError(400, "INVALID_SUBMISSION_HEADERS")
            return self.send_json(202, queue.retry(job_id, key, allow_remote_source=consent == "true"))
        if self.command == "POST" and rest == ["cancel"]:
            if self.headers.get("Content-Length", "0") != "0" or self.headers.get("Transfer-Encoding"):
                raise RequestError(400, "UNEXPECTED_BODY")
            job = queue.cancel(job_id)
            return self.send_json(202 if job["status"] == "CANCELLING" else 200, job)
        if self.command == "GET":
            job = queue.get(job_id)
            if not rest:
                if job.get("operation") in {"optimize", "optimize_instance"} and job.get("status") == "RUNNING":
                    try:
                        checkpoint = (queue.root / "jobs" / job_id / "progress.json").read_text()
                        job["progress"] = json.loads(checkpoint)
                    except (OSError, ValueError):
                        pass
                return self.send_json(200, job)
            if rest == ["result"]:
                return self.download(job, None)
            if len(rest) == 2 and rest[0] == "artifacts":
                return self.download(job, rest[1])
        raise RequestError(404, "ROUTE_NOT_FOUND")

    def asset(self, relative, media_type):
        self.check_origin()
        root = (PROJECT / "frontend").resolve()
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise RequestError(404, "ASSET_NOT_FOUND")
        self.send_payload(200, path.read_bytes(), media_type + "; charset=utf-8", static=True)

    def dispatch(self):
        try:
            self.route()
        except RequestError as error:
            self.send_json(error.status, {"error": str(error)})
        except ProjectImportError as error:
            self.send_json(400, {"error": str(error), **({"detail": error.detail} if error.detail else {})})
        except DiskReserveError:
            self.send_json(409, {"error": "INSUFFICIENT_DISK"})
        except QueueFull as error:
            self.send_json(429, {"error": str(error)})
        except JobConflict as error:
            self.send_json(409, {"error": str(error)})
        except KeyError:
            self.send_json(404, {"error": "JOB_NOT_FOUND"})
        except ValueError:
            self.send_json(400, {"error": "INVALID_REQUEST"})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True

    do_GET = do_POST = dispatch


def create_server(port, token, engine, queue, *, workbench=False):
    if not isinstance(token, str) or not re.fullmatch(r"[!-~]{32,256}", token):
        raise ValueError("RTL_ENGINE_API_TOKEN needs 32–256 printable non-space ASCII characters")
    server = ThreadingHTTPServer(("127.0.0.1", port), JobHandler)
    server.token, server.engine, server.queue = token, engine, queue
    server.workbench = workbench
    return server


def serve(profiles_path, state_root, db, port, *, workbench=False, timing_report=None, instance_report=None,
          physical_report=None, queue_capacity=32, doctor_report=None, desktop=None):
    if not (1 <= port <= 65535 or port == 0 and desktop is not None):
        raise ValueError("API port must be in [1, 65535]")
    if type(queue_capacity) is not int or not 1 <= queue_capacity <= 256:
        raise ValueError("Queue capacity must be in [1, 256]")
    token = desktop.token if desktop is not None else os.environ.get("RTL_ENGINE_API_TOKEN")
    profiles = load_job_profiles(profiles_path)
    engine = JobEngine(profiles, ExperimentStore(db), desktop_advice=desktop is not None)
    stopped = Event()

    def stop(_number, _frame):
        stopped.set()

    with create_server(port, token, engine, None, workbench=workbench) as server:
        state_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if desktop is not None:
            engine.desktop_models = DesktopModels(state_root.resolve())
        engine.projects = ProjectRegistry(state_root.resolve() / "projects", imported_profile)
        if doctor_report is not None:
            with doctor_report.open("rb") as stream:
                raw = stream.read(64 * 1024 + 1)
            if len(raw) > 64 * 1024:
                raise ValueError("Doctor receipt exceeds the API response limit")
            entry = json.loads(raw)
            if (not isinstance(entry, dict) or entry.get("schema_version") != 1
                    or entry.get("status") not in {"PASS", "ERROR"} or not isinstance(entry.get("tools"), dict)
                    or not isinstance(entry.get("required"), dict)):
                raise ValueError("Invalid Doctor receipt")
            server.doctor = {"status": entry["status"], "origin": "operator_registered_receipt",
                             "required": {key: value for key, value in entry["required"].items() if type(value) is bool},
                             "tools": {key: {field: item.get(field) for field in ("status", "version", "required")}
                                       for key, item in entry["tools"].items() if isinstance(item, dict)}}
        if timing_report is not None:
            with timing_report.open("rb") as stream:
                report = stream.read(8 * 1024 * 1024 + 1)
            if len(report) > 8 * 1024 * 1024:
                raise ValueError("The timing report exceeds the API response limit")
            validate_report(json.loads(report))
            server.timing_report = report
        if physical_report is not None:
            with physical_report.open("rb") as stream:
                report_bytes = stream.read(8 * 1024 * 1024 + 1)
            if len(report_bytes) > 8 * 1024 * 1024:
                raise ValueError("The physical report exceeds the API response limit")
            validate_physical_report(json.loads(report_bytes))
            server.physical_report = report_bytes
        if instance_report is not None:
            with instance_report.open("rb") as stream:
                raw = stream.read(8 * 1024 * 1024 + 1)
            if len(raw) > 8 * 1024 * 1024:
                raise ValueError("The instance report exceeds the API response limit")
            catalog = json.loads(raw)
            if (not isinstance(catalog, dict) or catalog.get("schema") != INSTANCE_SCHEMA
                    or not isinstance(catalog.get("operations"), dict)
                    or not isinstance(catalog.get("hierarchy"), dict)
                    or catalog["hierarchy"].get("schema") != INSTANCE_SCHEMA):
                raise ValueError("Invalid instance report schema")
            server.instance_catalog = catalog
        previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGINT, signal.SIGTERM)}
        try:
            server.queue = JobQueue(state_root, engine.execute, capacity=queue_capacity)
            server.timeout = 0.25
            if desktop is not None:
                desktop.ready(server, stopped)
            else:
                print(f"EDA API listening on http://127.0.0.1:{server.server_port}", flush=True)
                if workbench:
                    print(f"Workbench at http://127.0.0.1:{server.server_port}/workbench/", flush=True)
            while not stopped.is_set():
                server.handle_request()
        finally:
            if server.queue is not None:
                server.queue.close()
            for sig, handler in previous.items():
                signal.signal(sig, handler)
    return 0

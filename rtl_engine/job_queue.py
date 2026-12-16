"""Single-worker persistent queue for local EDA jobs."""
from contextlib import closing
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import sqlite3
from threading import Condition, Event, Thread
from uuid import uuid4

from .execution import ExecutionStopped


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class QueueFull(RuntimeError):
    pass


class JobConflict(RuntimeError):
    pass


class JobQueue:
    def __init__(self, root, execute, *, capacity=32):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.database = self.root / "jobs.sqlite3"
        self.execute = execute
        self.capacity = capacity
        self.changed = Condition()
        self.stopping = False
        self.active_id = self.active_cancel = None
        self.lock = (self.root / "worker.lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with closing(self.connect()) as db, db:
                db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                    seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, body TEXT NOT NULL,
                    status TEXT NOT NULL, created_utc TEXT NOT NULL, started_utc TEXT, finished_utc TEXT,
                    outcome TEXT, error_code TEXT)""")
                db.execute("""CREATE TABLE IF NOT EXISTS submissions (
                    key TEXT PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id),
                    retry_of TEXT UNIQUE REFERENCES jobs(id))""")
                db.execute("""UPDATE jobs SET status='INTERRUPTED', finished_utc=?, error_code='WORKER_RESTARTED'
                              WHERE status IN ('RUNNING','CANCELLING')""", (utc_now(),))
            self.thread = Thread(target=self._work, name="rtl-eda-worker")
            self.thread.start()
        except BlockingIOError as error:
            self.lock.close()
            raise ValueError("This job state directory already has an active worker") from error
        except BaseException:
            self.lock.close()
            raise

    def connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _view(row):
        if row is None:
            raise KeyError("JOB_NOT_FOUND")
        request = json.loads(row["body"])
        return {"id": row["id"], "profile": request["profile"], "operation": request["operation"],
                "profile_sha256": request["profile_sha256"], "status": row["status"],
                "remote_source_authorized": request.get("allow_remote_source") is True,
                "created_utc": row["created_utc"], "started_utc": row["started_utc"],
                "finished_utc": row["finished_utc"], "error_code": row["error_code"],
                "outcome": json.loads(row["outcome"]) if row["outcome"] else None}

    def submit(self, request, *, key=None, retry_of=None):
        job_id = uuid4().hex
        with self.changed, closing(self.connect()) as db, db:
            if self.stopping:
                raise QueueFull("WORKER_STOPPING")
            db.execute("BEGIN IMMEDIATE")
            if key is not None:
                existing = db.execute("""SELECT j.*, s.retry_of FROM submissions s JOIN jobs j ON j.id=s.job_id
                                         WHERE s.key=?""", (key,)).fetchone()
                if existing is not None:
                    if json.loads(existing["body"]) != request or existing["retry_of"] != retry_of:
                        raise JobConflict("IDEMPOTENCY_KEY_CONFLICT")
                    return self._view(existing)
            if retry_of is not None:
                source = db.execute("SELECT status, body FROM jobs WHERE id=?", (retry_of,)).fetchone()
                if (source is None or source["status"] not in {"FAILED", "TIMEOUT", "INTERRUPTED"}
                        or json.loads(source["body"]) != request or db.execute(
                            "SELECT 1 FROM submissions WHERE retry_of=? OR job_id=? AND retry_of IS NOT NULL",
                            (retry_of, retry_of)).fetchone()):
                    raise JobConflict("RETRY_UNAVAILABLE")
            count, = db.execute("SELECT count(*) FROM jobs WHERE status IN ('QUEUED','RUNNING','CANCELLING')").fetchone()
            if count >= self.capacity:
                raise QueueFull("QUEUE_FULL")
            db.execute("INSERT INTO jobs(id,body,status,created_utc) VALUES(?,?,'QUEUED',?)",
                       (job_id, json.dumps(request), utc_now()))
            if key is not None or retry_of is not None:
                db.execute("INSERT INTO submissions VALUES(?,?,?)", (key or job_id, job_id, retry_of))
            result = self._view(db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())
            self.changed.notify()
        return result

    def get(self, job_id):
        with closing(self.connect()) as db:
            return self._view(db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())

    def retry(self, job_id, key, *, allow_remote_source=False):
        with closing(self.connect()) as db:
            original = db.execute("SELECT body FROM jobs WHERE id=?", (job_id,)).fetchone()
        if original is None:
            raise KeyError("JOB_NOT_FOUND")
        request = json.loads(original["body"])
        if request.get("allow_remote_source") is True and not allow_remote_source:
            raise JobConflict("REMOTE_SOURCE_PERMISSION_REQUIRED")
        return self.submit(request, key=key, retry_of=job_id)

    def list(self, limit):
        with closing(self.connect()) as db:
            return [self._view(row) for row in db.execute("SELECT * FROM jobs ORDER BY seq DESC LIMIT ?", (limit,))]

    def reference_jobs(self, profile, digest):
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT * FROM jobs WHERE json_extract(body, '$.profile') = ?
                AND json_extract(body, '$.profile_sha256') = ?
                AND ((status = 'COMPLETED' AND json_extract(body, '$.operation') IN
                    ('baseline','evaluate','optimize','optimize_instance')) OR
                     (json_extract(body, '$.operation') = 'baseline')) ORDER BY seq DESC LIMIT 12""", (profile, digest))
            return [self._view(row) for row in rows]

    def cancel(self, job_id):
        with self.changed, closing(self.connect()) as db, db:
            db.execute("UPDATE jobs SET status='CANCELLED', finished_utc=? WHERE id=? AND status='QUEUED'",
                       (utc_now(), job_id))
            db.execute("UPDATE jobs SET status='CANCELLING' WHERE id=? AND status='RUNNING'", (job_id,))
            if self.active_id == job_id:
                self.active_cancel.set()
            return self._view(db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())

    def _claim(self):
        with closing(self.connect()) as db, db:
            row = db.execute("SELECT id, body FROM jobs WHERE status='QUEUED' ORDER BY seq LIMIT 1").fetchone()
            if row is not None:
                db.execute("UPDATE jobs SET status='RUNNING', started_utc=? WHERE id=?", (utc_now(), row["id"]))
            return row

    def _work(self):
        while True:
            with self.changed:
                while not self.stopping:
                    row = self._claim()
                    if row is not None:
                        break
                    self.changed.wait()
                if self.stopping:
                    return
                job_id = self.active_id = row["id"]
                cancel = self.active_cancel = Event()
            error_code = None
            outcome = None
            try:
                outcome = self.execute(json.loads(row["body"]), self.root / "jobs" / job_id, cancel)
                native = outcome["native_status"]
                status = "COMPLETED" if native in {"PASS", "NO_IMPROVEMENT", "IMPROVED", "NOT_EVALUABLE", "NO_FEASIBLE_SOLUTION"} else (
                    native if native in {"CANCELLED", "TIMEOUT"} else "FAILED")
                error_code = outcome.get("error_code")
            except ExecutionStopped as error:
                status = error.status
            except Exception:
                status, error_code = "FAILED", "ENGINE_EXCEPTION"
            with self.changed, closing(self.connect()) as db, db:
                if cancel.is_set():
                    status, outcome = "CANCELLED", None
                db.execute("UPDATE jobs SET status=?, finished_utc=?, outcome=?, error_code=? WHERE id=?",
                           (status, utc_now(), json.dumps(outcome) if outcome is not None else None, error_code, job_id))
                self.active_id = self.active_cancel = None

    def request_stop(self, *, cancel_pending=False, only_if_idle=False):
        with self.changed, closing(self.connect()) as db, db:
            if only_if_idle and db.execute("SELECT 1 FROM jobs WHERE status IN ('QUEUED','RUNNING','CANCELLING') LIMIT 1").fetchone():
                return False
            self.stopping = True
            if cancel_pending:
                db.execute("UPDATE jobs SET status='CANCELLED', finished_utc=? WHERE status='QUEUED'", (utc_now(),))
            if self.active_cancel is not None:
                self.active_cancel.set()
            self.changed.notify()
            return True

    def close(self):
        self.request_stop()
        self.thread.join()
        self.lock.close()

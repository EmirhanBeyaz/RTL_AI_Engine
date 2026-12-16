"""Desktop trust boundaries and atomic close behavior, independent of a GUI session."""
from contextlib import redirect_stdout
from io import StringIO
from threading import Event
from types import SimpleNamespace

import pytest

from desktop.backend import DesktopControl, identity
from desktop.session import EngineSession, workbench_blob, workbench_document
from rtl_engine.job_queue import JobQueue, QueueFull
from test_job_api import http

ORIGIN = "http://127.0.0.1:19234"


@pytest.mark.parametrize(("path", "allowed"), [
    ("/workbench/", True), ("/workbench/#/metrics", True), ("/workbench/?secret", False),
    ("/workbench/src/app.js", False), ("/v1/health", False), ("/workbench", False),
    ("@example.invalid/workbench/", False), (".example.invalid/workbench/", False),
])
def test_desktop_navigation_is_limited_to_the_owned_document(path, allowed):
    assert workbench_document(ORIGIN + path, ORIGIN) is allowed
    assert not workbench_document("https://example.invalid/workbench/", ORIGIN)
    assert not workbench_document("file:///etc/passwd", ORIGIN)
    assert workbench_blob("blob:" + ORIGIN + "/8a89ac8d-435f-43ea-927f-df23debfc99c", ORIGIN)
    assert not workbench_blob("blob:http://127.0.0.1:9/00", ORIGIN)


def test_desktop_identity_does_not_authorize_the_api(tmp_path):
    session = EngineSession(None, tmp_path)
    proof = identity(session.token)
    server = SimpleNamespace(server_port=8765, token=session.token, desktop_identity=proof,
                             engine=None, queue=SimpleNamespace(capacity=1), workbench=True)
    assert http(server, "GET", "/v1/desktop-identity", token=None) == (200, {"identity": proof})
    assert proof != session.token
    assert http(server, "GET", "/v1/health", token=None)[0] == 401
    assert http(server, "GET", "/v1/health", token=session.token, origin="https://foreign.invalid")[0] == 403
    assert http(server, "GET", "/v1/health", token=session.token) == (200, {"status": "PASS", "scope": "api_ready", "queue_capacity": 1})


def test_desktop_close_holds_the_queue_and_cancels_pending_only_on_request(tmp_path):
    started = Event()

    def run(_job, _root, cancel):
        started.set()
        assert cancel.wait(5)
        return {"native_status": "CANCELLED"}

    queue = JobQueue(tmp_path, run)
    request = {"profile": "test", "operation": "optimize", "profile_sha256": "test"}
    try:
        active = queue.submit(request)
        assert started.wait(2)
        pending = queue.submit(request)
        source, output, stopped = StringIO("stop-if-idle\ncancel-and-stop\n"), StringIO(), Event()
        DesktopControl(None, source, output).read(queue, stopped)
        assert stopped.is_set() and output.getvalue().splitlines() == ['{"event": "busy"}', '{"event": "stopping"}']
        assert queue.get(pending["id"])["status"] == "CANCELLED"
        with pytest.raises(QueueFull, match="WORKER_STOPPING"):
            queue.submit(request)
    finally:
        queue.close()
    assert queue.get(active["id"])["status"] == "CANCELLED"


def test_control_pipe_eof_never_cancels_the_waiting_queue(tmp_path):
    queue = JobQueue(tmp_path, lambda *_: {"native_status": "PASS"})
    try:
        stopped, output = Event(), StringIO()
        with redirect_stdout(StringIO()) as console:
            DesktopControl("private", StringIO("unrecognized\n"), output).read(queue, stopped)
        assert stopped.is_set() and not queue.stopping and not output.getvalue() and not console.getvalue()
    finally:
        queue.close()

"""Launcher-side desktop pipe protocol and loopback peer verification."""
import http.client
import json
from pathlib import Path
import queue
import secrets
import subprocess
from threading import Thread
from time import monotonic, sleep
from urllib.parse import urlsplit

from .backend import identity

ROOT = Path(__file__).resolve().parents[1]


def workbench_document(uri, origin):
    if not origin or not uri:
        return False
    try:
        target = urlsplit(uri)
        return (f"{target.scheme}://{target.netloc}" == origin and target.path == "/workbench/"
                and not target.query and "?" not in uri.split("#", 1)[0])
    except ValueError:
        return False


def workbench_blob(uri, origin):
    if not origin or not uri or not uri.startswith(f"blob:{origin}/"):
        return False
    identifier = uri.removeprefix(f"blob:{origin}/")
    return bool(identifier) and all(char in "abcdef0123456789-" for char in identifier)


class EngineSession:
    def __init__(self, profiles, state_root):
        self.state_root, self.profiles = state_root, profiles
        self.token = secrets.token_hex(32)
        self.process = None
        self.port = None
        self.inbox = queue.Queue()

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.port}" if self.port else None

    def http(self, target, token=False, *, origin=None):
        headers = {"Authorization": f"Bearer {self.token}"} if token else {}
        if origin is not None:
            headers["Origin"] = origin
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=1)
        try:
            conn.request("GET", target, headers=headers)
            reply = conn.getresponse()
            return reply.status, json.loads(reply.read(8193))
        finally:
            conn.close()

    def start(self):
        self.process = subprocess.Popen([str(ROOT / "desktop/desktop-backend"), "--profiles", str(self.profiles),
                                         "--state-root", str(self.state_root)], cwd=ROOT,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True)
        Thread(target=self._receive, daemon=True).start()
        self._send(self.token)
        reply = self._await(40)
        port = reply.get("port")
        if reply.get("event") != "ready" or type(port) is not int or not 1 <= port <= 65535:
            raise RuntimeError("Invalid desktop readiness response.")
        self.port = port
        limit = monotonic() + 8
        while self.alive and monotonic() < limit:
            try:
                status, proof = self.http("/v1/desktop-identity")
                if status == 200 and secrets.compare_digest(proof.get("identity", ""), identity(self.token)):
                    code, health = self.http("/v1/health", token=True)
                    if code == 200 and health.get("scope") == "api_ready" and health.get("status") == "PASS":
                        return
            except (ValueError, OSError, http.client.HTTPException):
                pass
            sleep(0.2)
        raise RuntimeError("The local engine did not pass authenticated readiness.")

    @property
    def alive(self):
        return self.process is not None and self.process.poll() is None

    def _receive(self):
        for text in self.process.stdout:
            try:
                self.inbox.put(json.loads(text))
            except ValueError:
                continue
        self.inbox.put({"event": "ended"})

    def _await(self, seconds):
        try:
            reply = self.inbox.get(timeout=seconds)
        except queue.Empty as error:
            raise RuntimeError("The local engine did not respond in time.") from error
        if reply.get("event") in {"error", "ended"}:
            raise RuntimeError(reply.get("message", "The local engine stopped unexpectedly."))
        return reply

    def _send(self, value):
        self.process.stdin.write(value + "\n")
        self.process.stdin.flush()

    def request_close(self, cancel=False):
        self._send("cancel-and-stop" if cancel else "stop-if-idle")
        reply = self._await(12)
        if reply.get("event") == "busy":
            return False
        if reply.get("event") != "stopping":
            raise RuntimeError("Unexpected desktop stop response.")
        return True

    def dispose(self):
        if self.process is None:
            return
        self.process.stdin.close()
        try:
            self.process.wait(timeout=14)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.process.stdout.close()
        self.port = None
        self.token = ""

    def attach_script(self):
        origin, token = json.dumps(self.origin), json.dumps(self.token)
        return (f"(() => {{ if (location.origin !== {origin} || location.pathname !== '/workbench/' || location.search || "
                "document.documentElement.dataset.desktopReady !== 'true') return false; "
                f"window.dispatchEvent(new CustomEvent('rtl-engine-desktop-attach', {{detail: {token}}})); return true; }})()")

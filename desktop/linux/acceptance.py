"""Exercise the shipping WebKitGTK host and EDA backend in a real desktop session."""
import argparse
from hashlib import sha256
import http.client
import json
from pathlib import Path
import sqlite3
from time import monotonic, sleep

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk
from desktop.linux.host import GLib, Gtk, WebKit2, Workbench
from rtl_engine.execution import DiskReserve


def check(predicate, label, timeout=20):
    deadline = monotonic() + timeout
    context = GLib.MainContext.default()
    while monotonic() < deadline:
        while context.pending():
            context.iteration(False)
        value = predicate()
        if value:
            return value
        sleep(.04)
    raise AssertionError(label)


class Scenario:
    def __init__(self, output, profiles):
        self.output, self.profiles = output, profiles
        self.app = Workbench(profiles, output / "state", unique=False)
        self.evidence = {"status": "RUNNING", "renderer": "WebKitGTK 4.1", "routes": {}, "cases": {}}
        self.started = monotonic()

    def record(self, name, **data):
        self.evidence["cases"][name] = {"status": "PASS", **data}
        self.save()
        print(name, flush=True)

    def save(self):
        self.evidence["wall_seconds"] = round(monotonic() - self.started, 2)
        (self.output / "desktop-evidence.json").write_text(json.dumps(self.evidence, indent=2) + "\n")

    def js(self, code):
        out = []

        def done(view, result, _):
            try:
                value = view.evaluate_javascript_finish(result)
                out.append(value.to_json(0) if not value.is_undefined() else "null")
            except GLib.Error as error:
                out.append(error)
        self.app.web.evaluate_javascript(code, -1, None, None, None, done, None)
        value = check(lambda: out and out[0], "WebKit did not finish JavaScript evaluation", 6)
        if isinstance(value, GLib.Error):
            raise value
        return json.loads(value)

    def text(self, phrase):
        check(lambda: self.js(f"document.querySelector('#workspace').innerText.includes({json.dumps(phrase)})"), phrase)

    def click(self, label):
        value = json.dumps(label)
        check(lambda: self.js(f"""(() => {{const b=[...document.querySelectorAll('#workspace button')]
            .find(b=>b.textContent.trim()==={value} && !b.disabled); if (!b) return false; b.click(); return true}})()"""), label)

    def navigate(self, route, job=None, trial=None):
        fragment = '/'.join(x for x in (route, job, trial) if x)
        self.js(f"location.hash = '#/{fragment}'")
        check(lambda: self.js(f"document.querySelector('[aria-current=page]')?.hash.startsWith('#/{route}') ?? false"), route)

    def screenshot(self, name):
        until = monotonic() + .45
        context = GLib.MainContext.default()
        while monotonic() < until:
            while context.pending():
                context.iteration(False)
            sleep(.02)
        window = self.app.window.get_window()
        pixbuf = Gdk.pixbuf_get_from_window(window, 0, 0, window.get_width(), window.get_height())
        assert pixbuf is not None
        pixbuf.savev(str(self.output / (name + ".png")), "png", [], [])

    def http(self, target, *, authorization=True, origin=None, method="GET", body=None):
        session = self.app.engine
        args = {"Authorization": f"Bearer {session.token}"} if authorization else {}
        if origin:
            args["Origin"] = origin
        if body is not None:
            args["Content-Type"] = "application/json"
            body = json.dumps(body)
        conn = http.client.HTTPConnection("127.0.0.1", session.port, timeout=2)
        try:
            conn.request(method, target, body, headers=args)
            reply = conn.getresponse()
            return reply.status, reply.read()
        finally:
            conn.close()

    def data(self, target, **options):
        status, raw = self.http(target, **options)
        assert status in (200, 202), (target, status, raw[:300])
        return json.loads(raw)

    def connected(self):
        check(lambda: self.app.web and self.app.stack.get_visible_child() is self.app.web and
              self.js("document.querySelector('.connection')?.textContent === 'Engine connected'"),
              self.app.message.get_text() or "Automatic authentication", 55)

    def select(self, field, value):
        assert self.js(f"""(() => {{const e=document.getElementById({json.dumps(field)}); if (!e) return false;
            e.value = {json.dumps(value)}; e.dispatchEvent(new Event('change',{{bubbles:true}})); return true;}})()"""), field

    def start_job(self, profile, mode=None, export=False, label="Start Optimization", operation=None):
        self.navigate("studio")
        self.select("profile", profile)
        if operation:
            self.select("operation", operation)
        if mode:
            self.select("mode", mode)
        if export:
            assert self.js("""(() => { const e=[...document.querySelectorAll('label')].find(
                   n=>n.textContent.includes('Export and reimport')); e.querySelector('input').click(); return true; })()""")
        old = {job["id"] for job in self.data("/v1/jobs")["jobs"]}
        self.click(label)
        job = check(lambda: next((row for row in self.data("/v1/jobs")["jobs"] if row["id"] not in old), None),
                    "Workbench did not submit a job")
        return job["id"]

    def terminal(self, job, expected, timeout=55):
        def inspect():
            row = self.data(f"/v1/jobs/{job}")
            return row if row["status"] not in {"QUEUED", "RUNNING", "CANCELLING"} else None
        row = check(inspect, f"Job {job} did not complete", timeout)
        assert row["status"] == expected, row
        return row

    def result(self, job):
        row = self.terminal(job, "COMPLETED")
        code, raw = self.http(f"/v1/jobs/{job}/result")
        assert code == 200 and sha256(raw).hexdigest() == row["outcome"]["result"]["sha256"]
        return row, json.loads(raw)

    def save_zip(self, job, row):
        self.navigate("evidence", job)
        self.click("design-export")
        target = self.output / "design-export.zip"

        def fill_save_dialog():
            for child in Gtk.Window.list_toplevels():
                if isinstance(child, Gtk.FileChooserDialog) and child.get_visible():
                    child.set_current_folder(str(target.parent))
                    child.set_current_name(target.name)
                    child.response(Gtk.ResponseType.ACCEPT)
                    return False
            return not target.exists()
        callback = GLib.timeout_add(250, fill_save_dialog)
        try:
            self.click("Download artifact")
            digest = row["outcome"]["artifacts"]["design-export"]["sha256"]
            check(lambda: target.is_file() and sha256(target.read_bytes()).hexdigest() == digest, "Native Save dialog and ZIP SHA")
            return digest
        finally:
            if GLib.MainContext.default().find_source_by_id(callback):
                GLib.source_remove(callback)

    def active_close(self):
        job = self.start_job("cv32e40p_decoder_rv32imfc", "performance")
        check(lambda: self.data(f"/v1/jobs/{job}")["status"] == "RUNNING", "Backend must be running")
        def choose(response):
            def answer():
                for window in Gtk.Window.list_toplevels():
                    if isinstance(window, Gtk.MessageDialog) and window.get_visible() and "still active" in window.get_property("text"):
                        window.response(response)
                        return False
                return True
            return GLib.timeout_add(100, answer)
        keep = choose(Gtk.ResponseType.CANCEL)
        self.app.on_close()
        check(lambda: not GLib.MainContext.default().find_source_by_id(keep), "Keep-running dialog")
        assert self.app.engine.alive
        cancel = choose(Gtk.ResponseType.ACCEPT)
        self.app.on_close(restart=True)
        check(lambda: not GLib.MainContext.default().find_source_by_id(cancel), "Cancel-jobs dialog")
        self.connected()
        row = self.terminal(job, "CANCELLED")
        self.record("active_close", job=job, queue=row["status"], choices=["keep_running", "cancel_jobs_and_restart"])

    def run(self):
        self.app.register(None)
        self.app.activate()
        self.screenshot("splash")
        self.connected()
        port = self.app.engine.port
        assert self.app.window.get_title() == "RTL AI Engine"
        assert self.js("!document.querySelector('#engine-token') && !localStorage.length && !sessionStorage.length")
        assert self.http("/v1/health", authorization=False)[0] == 401
        assert self.http("/v1/health", origin="https://invalid.example")[0] == 403
        assert self.http("/workbench/", origin="https://invalid.example", authorization=False)[0] == 403
        self.app.web.load_uri("https://invalid.example/outside")
        check(lambda: self.js("location.hostname==='127.0.0.1'"), "External navigation blocked")
        self.js("window.open('https://invalid.example/popup'); true")
        assert len(self.app.get_windows()) == 1
        self.record("open_and_security", renderer=f"{WebKit2.get_major_version()}.{WebKit2.get_minor_version()}"
                    f".{WebKit2.get_micro_version()}", unauthenticated=401, foreign_origin=403, initial_port=port)
        self.screenshot("studio-connected")

        routes = self.js("[...document.querySelectorAll('#navigation a')].map(a=>({route:a.hash.split('/')[1],label:a.title}))")
        assert len(routes) == 22
        for route in routes:
            self.navigate(route["route"])
            self.text(route["label"])
            toggled = self.js("""(() => {const b=[...document.querySelectorAll('#topbar button')].find(b=>
                b.textContent.includes('inspector'));const label=b.textContent;b.click();return !b.isConnected &&
                [...document.querySelectorAll('#topbar button')].some(b=>b.textContent.includes('inspector') && b.textContent!==label);})()""")
            assert toggled
            self.evidence["routes"][route["route"]] = {"heading": route["label"], "inspector_toggle": "PASS"}
        self.save()

        self.navigate("import")
        incoming = self.output / "dt_mux.sv"
        incoming.write_text("module dt_mux(input sel, input [7:0] a,b, output [7:0] y); assign y=sel?a:b; endmodule\n")
        file_signal = self.app.web.connect("run-file-chooser", lambda _, request: (request.select_files([str(incoming)]), True)[1])
        for field, value in [("name", "Desktop Acceptance MUX"), ("top", "dt_mux")]:
            self.js(f"""(() => {{const e=document.querySelector('#import-{field}');e.value={json.dumps(value)};
                         e.dispatchEvent(new Event('input',{{bubbles:true}}));return true}})()""")
        self.js("document.querySelector('#import-files').click(); true")
        self.text("dt_mux.sv")
        self.app.web.disconnect(file_signal)
        self.click("Register project")
        self.text("Desktop Acceptance MUX")
        project = self.data("/v1/projects")["projects"][0]
        self.record("import", project=project["id"], revision=project["revision_sha256"], file="dt_mux.sv")
        self.screenshot("import")

        alu = self.start_job("alu4", "area", True)
        row, result = self.result(alu)
        assert result["status"] == "IMPROVED" and result["export"]["reimport"] == "PASS"
        self.record("alu", job=alu, best=result["best"]["metrics"]["standard_cell_area_um2"], zip_sha256=self.save_zip(alu, row))
        decoder = self.start_job("cv32e40p_decoder_rv32imfc", "performance")
        _, result = self.result(decoder)
        assert result["status"] == "IMPROVED" and result["best"]["metrics"]["standard_cell_area_um2"] <= 255
        self.navigate("metrics", decoder)
        self.text("0.669309")
        self.record("decoder", job=decoder, arrival_ns=result["best"]["metrics"]["delay_ns"])
        self.screenshot("decoder-ppa")

        negative = self.start_job("negative")
        _, result = self.result(negative)
        candidate = result["trials"][1]
        assert candidate["equivalence"]["status"] == "FAIL"
        self.navigate("formal", negative, candidate["name"])
        self.text("Mismatch reproduced")
        self.record("counterexample", job=negative, candidate=candidate["name"], eqy="FAIL", replay="PASS")
        self.screenshot("counterexample")

        self.navigate("models")
        self.click("Refresh provider inventory")
        self.text("single_cpu")
        self.text("single_gpu")
        probes = {}
        for profile in ("single_cpu", "single_gpu"):
            section = f"[...document.querySelectorAll('.model-profile')].find(s=>s.querySelector('h3').textContent.startsWith('{profile} '))"
            assert self.js(f"{section}.querySelector('button').click(); true")
            probes[profile] = check(lambda: self.js(f"{section}.querySelector('.actions .badge')?.textContent ?? ''"),
                                    f"Provider probe for {profile}")
        self.record("local_model_settings", probes=probes)
        self.screenshot("model-manager")

        inspected = self.start_job("alu4", operation="inspect", label="Inspect Design")
        _, result = self.result(inspected)
        assert result["status"] == "PASS"
        for route, job, label, result_text in [
            ("environment", None, "Read host inventory", "Disk free (GiB)"),
            ("algorithms", None, "Load transformation catalog", "mux_polarity_swap"),
            ("research", None, "Load historical evidence", "Historical published receipt"),
            ("hardware", inspected, "Load hardware knowledge", "Frontend"),
            ("analysis", inspected, "Load analysis plan", "INSPECTION_ONLY"),
            ("editor", inspected, "reference.sv", "module alu4"),
            ("diff", alu, "Open RTL diff", "RTL Diff & Waveforms"),
            ("evidence", alu, "View native JSON", "native-result.json"),
        ]:
            self.navigate(route, job)
            self.click(label)
            self.text(result_text)
            self.evidence["routes"][route]["interaction"] = label
        self.save()

        deadline = self.start_job("deadline", "performance")
        self.terminal(deadline, "TIMEOUT")
        self.record("timeout", job=deadline, queue="TIMEOUT")
        self.active_close()
        assert self.data("/v1/projects")["projects"][0]["revision_sha256"] == project["revision_sha256"]
        self.record("restart", job=alu, job_status=self.data(f"/v1/jobs/{alu}")["status"], revision=project["revision_sha256"])

        old = self.app.engine
        old.process.kill()
        old.process.wait()
        check(lambda: "stopped unexpectedly" in self.app.message.get_text(), "Crash screen")
        self.screenshot("engine-crash")
        self.app.restart.clicked()
        self.connected()
        assert self.app.engine is not old and self.data(f"/v1/jobs/{decoder}")["status"] == "COMPLETED"
        with sqlite3.connect(self.output / "state/jobs.sqlite3") as db:
            assert db.execute("PRAGMA quick_check").fetchone() == ("ok",)
        self.record("crash_recovery", job=decoder, sqlite="ok")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("profiles", type=Path)
    options = parser.parse_args()
    output = options.output.resolve()
    DiskReserve(output).check(72 * 1024**2)
    output.mkdir(parents=True)
    scenario = Scenario(output, options.profiles.resolve())
    try:
        scenario.run()
        scenario.evidence["status"] = "PASS"
    except Exception as error:
        scenario.evidence.update(status="ERROR", error=str(error), host_message=scenario.app.message.get_text())
        raise
    finally:
        scenario.save()
        if scenario.app.engine:
            scenario.app.engine.dispose()
        scenario.app.quit()


if __name__ == "__main__":
    main()

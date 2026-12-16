"""GTK workbench window. Engine credentials stay in the owned process and trusted document."""
import argparse
import json
import os
from pathlib import Path
from threading import Thread

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk

from desktop.session import EngineSession, ROOT, workbench_blob, workbench_document

try:
    gi.require_version("WebKit2", "4.1")
    from gi.repository import WebKit2
except (ImportError, ValueError):
    WebKit2 = None

ICON = ROOT / "desktop/icon.png"
TR = {
    "Restart engine": "Motoru yeniden başlat",
    "Starting the local engine and checking EDA tools…": "Yerel motor başlatılıyor ve EDA araçları denetleniyor…",
    "Closing the local engine…": "Yerel motor kapatılıyor…",
    "The workbench could not connect. Restart the local engine.": "Çalışma alanı bağlanamadı. Yerel motoru yeniden başlatın.",
    "The workbench could not load. Restart the local engine.": "Çalışma alanı yüklenemedi. Yerel motoru yeniden başlatın.",
    "The local engine stopped unexpectedly. Restart to recover the queue and saved projects.":
        "Yerel motor beklenmedik biçimde durdu. Kuyruğu ve kayıtlı projeleri açmak için yeniden başlatın.",
    "The workbench renderer stopped. Restart the local engine.": "Çalışma alanı durdu. Yerel motoru yeniden başlatın.",
    "Save engine artifact": "Motor kanıtını kaydet", "Save": "Kaydet", "Cancel": "İptal",
    "The artifact could not be saved.": "Kanıt dosyası kaydedilemedi.",
    "The local engine could not start.": "Yerel motor başlatılamadı.",
    "Optimization or verification work is still active.": "Optimizasyon veya doğrulama işi hâlâ çalışıyor.",
    "Keep the application open for the job to continue, or cancel all queued and active jobs before closing.":
        "İşi sürdürmek için uygulamayı açık bırakın veya kapatmadan önce kuyruktaki ve çalışan işleri iptal edin.",
    "Keep running": "Çalışmaya devam et", "Cancel jobs": "İşleri iptal et",
}


class Workbench(Gtk.Application):
    def __init__(self, profiles, state_root, *, unique=True):
        super().__init__(application_id="io.rtlai.Engine",
                         flags=Gio.ApplicationFlags.FLAGS_NONE if unique else Gio.ApplicationFlags.NON_UNIQUE)
        self.profiles, self.state_root = profiles, state_root
        self.engine = self.window = self.web = None
        self.busy = False
        self.closing = False
        self.restart_on_close = False
        self.language = self.saved_language()

    def saved_language(self):
        try:
            with (self.state_root / "workbench-preferences.json").open("rb") as stream:
                value = json.loads(stream.read(128))
            return "tr" if isinstance(value, dict) and value.get("language") == "tr" else "en"
        except (OSError, ValueError):
            return "en"

    def text(self, message):
        return TR.get(message, message) if self.language == "tr" else message

    def do_activate(self):
        if self.window is not None:
            self.window.present()
            return
        self.window = Gtk.ApplicationWindow(application=self, title="RTL AI Engine")
        self.window.set_default_size(1320, 850)
        self.window.set_size_request(640, 440)
        self.window.set_icon_from_file(str(ICON))
        self.window.connect("delete-event", lambda *_: self.on_close())
        bar = Gtk.HeaderBar(title="RTL AI Engine", show_close_button=True)
        self.window.set_titlebar(bar)
        self.restart = Gtk.Button(label=self.text("Restart engine"))
        self.restart.connect("clicked", lambda *_: self.on_close(restart=True))
        bar.pack_end(self.restart)
        self.stack = Gtk.Stack()
        self.window.add(self.stack)
        self.status = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14,
                              halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.status.set_margin_start(32)
        self.status.set_margin_end(32)
        self.status.pack_start(Gtk.Image.new_from_file(str(ICON)), False, False, 0)
        title = Gtk.Label()
        title.set_markup('<span size="x-large" weight="bold">RTL AI Engine</span>')
        self.status.pack_start(title, False, False, 0)
        self.message = Gtk.Label(wrap=True, max_width_chars=65, selectable=True,
                                 justify=Gtk.Justification.CENTER)
        self.status.pack_start(self.message, False, False, 0)
        self.spinner = Gtk.Spinner()
        self.status.pack_start(self.spinner, False, False, 0)
        self.stack.add_named(self.status, "status")
        self.window.show_all()
        GLib.timeout_add(500, self.check_process)
        self.start()

    def show_status(self, text, busy=False):
        self.message.set_text(self.text(text))
        self.spinner.set_visible(busy)
        if busy:
            self.spinner.start()
        else:
            self.spinner.stop()
        self.restart.set_sensitive(not busy and WebKit2 is not None)
        self.stack.set_visible_child(self.status)

    def start(self):
        if WebKit2 is None:
            self.show_status("WebKitGTK 4.1 is required. Install gir1.2-webkit2-4.1, then reopen the application.")
            return
        self.closing = False
        self.busy = True
        self.show_status("Starting the local engine and checking EDA tools…", True)
        self.engine = engine = EngineSession(self.profiles, self.state_root)
        self.background(engine.start, lambda error, _: self.started(engine, error))

    @staticmethod
    def background(operation, complete):
        def run():
            try:
                value = operation()
            except (OSError, ValueError, RuntimeError) as error:
                GLib.idle_add(complete, str(error), None)
            else:
                GLib.idle_add(complete, None, value)
        Thread(target=run, daemon=True).start()

    def started(self, engine, error):
        self.busy = False
        if error:
            self.busy = True
            self.background(engine.dispose, lambda *_: self.start_failed(error))
            return
        self.web = WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())
        settings = self.web.get_settings()
        settings.set_enable_developer_extras(False)
        settings.set_javascript_can_open_windows_automatically(False)
        settings.set_enable_write_console_messages_to_stdout(False)
        self.web.connect("decide-policy", self.decide_policy)
        self.web.connect("load-changed", self.loaded)
        self.web.connect("load-failed", self.load_failed)
        self.web.connect("web-process-terminated", self.renderer_failed)
        self.web.connect("permission-request", lambda _view, request: (request.deny(), True)[1])
        self.web.connect("context-menu", lambda *_: True)
        self.web.get_context().connect("download-started", self.download_started)
        self.stack.add_named(self.web, "workbench")
        self.web.show()
        self.web.load_uri(engine.origin + "/workbench/")

    def start_failed(self, error):
        self.busy = False
        self.show_status(f"{self.text('The local engine could not start.')}\n{error}")

    def decide_policy(self, _view, decision, kind):
        origin = self.engine.origin
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            action = decision.get_navigation_action()
            uri = action.get_request().get_uri()
            if workbench_document(uri, origin):
                decision.use()
            elif workbench_blob(uri, origin) and action.is_user_gesture():
                decision.download()
            else:
                decision.ignore()
        elif kind == WebKit2.PolicyDecisionType.RESPONSE:
            response = decision.get_response()
            if workbench_document(response.get_uri(), origin) and response.get_status_code() == 200:
                decision.use()
            else:
                decision.ignore()
        else:
            decision.ignore()
        return True

    def loaded(self, view, event):
        if (event == WebKit2.LoadEvent.FINISHED and view is self.web and self.engine.alive
                and workbench_document(view.get_uri(), self.engine.origin)):
            self.attach(view, 40)

    def attach(self, view, attempts):
        if view is self.web and self.engine.alive and not self.closing:
            view.evaluate_javascript(self.engine.attach_script(), -1, None, None, None, self.attached, attempts)
        return False

    def attached(self, view, result, attempts):
        if view is not self.web or self.closing:
            return
        try:
            ready = view.evaluate_javascript_finish(result).to_boolean()
        except GLib.Error:
            ready = False
        if not ready:
            if attempts > 1:
                GLib.timeout_add(200, self.attach, view, attempts - 1)
            else:
                self.show_status("The workbench could not connect. Restart the local engine.")
            return
        self.spinner.stop()
        self.restart.set_sensitive(True)
        self.stack.set_visible_child(view)

    def load_failed(self, view, _event, address, _error):
        if view is self.web and not self.closing and workbench_document(address, self.engine.origin):
            self.show_status("The workbench could not load. Restart the local engine.")
        return True

    def renderer_failed(self, view, _reason):
        if view is self.web and not self.closing:
            self.show_status("The workbench renderer stopped. Restart the local engine.")

    def download_started(self, _context, download):
        uri = download.get_request().get_uri()
        if download.get_web_view() is not self.web or not workbench_blob(uri, self.engine.origin):
            download.cancel()
            return
        download.connect("decide-destination", self.save_dialog)
        download.connect("failed", self.download_failed)

    def save_dialog(self, download, suggested_name):
        chooser = Gtk.FileChooserNative.new(self.text("Save engine artifact"), self.window, Gtk.FileChooserAction.SAVE,
                                            self.text("Save"), self.text("Cancel"))
        chooser.set_do_overwrite_confirmation(True)
        chooser.set_current_name(Path(suggested_name or "artifact").name)
        if chooser.run() == Gtk.ResponseType.ACCEPT and (file := chooser.get_file()) and file.is_native():
            download.set_allow_overwrite(True)
            download.set_destination(file.get_uri())
        else:
            download.cancel()
        chooser.destroy()
        return True

    def download_failed(self, _download, error):
        if error.matches(WebKit2.download_error_quark(), WebKit2.DownloadError.CANCELLED_BY_USER):
            return
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True, message_type=Gtk.MessageType.ERROR,
                                   buttons=Gtk.ButtonsType.CLOSE, text=self.text("The artifact could not be saved."))
        dialog.run()
        dialog.destroy()

    def check_process(self):
        current_language = self.saved_language()
        if current_language != self.language:
            self.language = current_language
            self.restart.set_label(self.text("Restart engine"))
        if self.engine and self.engine.port and not self.engine.alive and not self.busy and not self.closing:
            self.engine.port = None
            self.remove_web()
            self.show_status("The local engine stopped unexpectedly. Restart to recover the queue and saved projects.")
        return True

    def remove_web(self):
        if self.web is not None:
            view, self.web = self.web, None
            view.destroy()

    def on_close(self, restart=False):
        if self.busy or self.closing:
            return True
        self.restart_on_close = restart
        if not self.engine or not self.engine.alive:
            self.end_session()
            return True
        self.busy = True
        self.background(self.engine.request_close, self.close_decision)
        return True

    def close_decision(self, error, stopped):
        self.busy = False
        if error:
            if not self.engine.alive:
                self.end_session()
            else:
                self.show_status("The engine did not confirm the close request. Saved work remains in the local queue.")
            return
        if stopped:
            self.end_session()
            return
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True, message_type=Gtk.MessageType.QUESTION,
                                   text=self.text("Optimization or verification work is still active."))
        dialog.format_secondary_text(self.text("Keep the application open for the job to continue, or cancel all queued and active jobs before closing."))
        dialog.add_buttons(self.text("Keep running"), Gtk.ResponseType.CANCEL, self.text("Cancel jobs"), Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        if dialog.run() == Gtk.ResponseType.ACCEPT:
            self.busy = True
            self.background(lambda: self.engine.request_close(cancel=True), self.close_decision)
        dialog.destroy()

    def end_session(self):
        self.closing = self.busy = True
        self.remove_web()
        self.show_status("Closing the local engine…", True)
        if self.engine:
            self.background(self.engine.dispose, self.closed)
        else:
            self.closed(None, None)

    def closed(self, _error, _value):
        self.engine = None
        if self.restart_on_close:
            self.start()
        else:
            self.window.destroy()
            self.quit()


def main():
    GLib.set_prgname("rtl-ai-engine")
    parser = argparse.ArgumentParser(description="RTL AI Engine desktop launcher")
    config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "rtl-ai-engine/profiles.json"
    default = config if config.is_file() else ROOT / "configs/demo_job_profiles.json"
    parser.add_argument("--profiles", type=Path, default=Path(os.environ.get("RTL_ENGINE_DESKTOP_PROFILES", default)))
    parser.add_argument("--state-root", type=Path, default=Path(os.environ.get("XDG_STATE_HOME",
                        Path.home() / ".local/state")) / "rtl-ai-engine")
    options = parser.parse_args()
    return Workbench(options.profiles.resolve(), options.state_root.resolve()).run([])


if __name__ == "__main__":
    raise SystemExit(main())

"""Run the existing loopback API with a private desktop control pipe."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import sys
from threading import Thread

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import DiskReserve
from rtl_engine.job_api import serve
from rtl_engine.job_service import load_job_profiles

REQUIRED_TOOLS = ("yosys", "yosys-abc", "eqy", "sby", "bitwuzla", "verilator", "iverilog", "vvp", "sta", "make")


def identity(token):
    return sha256(f"rtl-ai-engine/desktop/1:{token}".encode()).hexdigest()


class DesktopControl:
    def __init__(self, token, source, sink):
        self.token, self.source, self.sink = token, source, sink

    def reply(self, **value):
        print(json.dumps(value), file=self.sink, flush=True)

    def ready(self, server, stopped):
        server.desktop_identity = identity(self.token)
        self.reply(event="ready", port=server.server_port)
        Thread(target=self.read, args=(server.queue, stopped), daemon=True).start()

    def read(self, queue, stopped):
        while command := self.source.readline(128):
            if command not in ("stop-if-idle\n", "cancel-and-stop\n"):
                break
            cancelled = command == "cancel-and-stop\n"
            if queue.request_stop(only_if_idle=not cancelled, cancel_pending=cancelled):
                stopped.set()
                # The parent may vanish after sending its last command.
                try:
                    self.reply(event="stopping")
                except BrokenPipeError:
                    pass
                return
            try:
                self.reply(event="busy")
            except BrokenPipeError:
                break
        stopped.set()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=PROJECT / "configs/demo_job_profiles.json")
    parser.add_argument("--state-root", type=Path, required=True)
    parser.add_argument("--doctor", action="store_true")
    options = parser.parse_args()
    control = DesktopControl(None, sys.stdin, sys.stdout)
    try:
        profiles = load_job_profiles(options.profiles)
        missing = [tool for tool in REQUIRED_TOOLS if not shutil.which(tool)]
        if missing:
            control.reply(event="error", message="Missing EDA tools: " + ", ".join(missing))
            return 2
        DiskReserve(options.state_root).check()
        if options.doctor:
            control.reply(event="doctor", status="PASS", profiles=len(profiles), tools=list(REQUIRED_TOOLS))
            return 0
        token = sys.stdin.readline(128).removesuffix("\n")
        if not re.fullmatch(r"[a-f0-9]{64}", token):
            control.reply(event="error", message="The desktop authentication pipe was not initialized.")
            return 2
        control.token = token
        os.environ.pop("RTL_ENGINE_API_TOKEN", None)
        return serve(options.profiles, options.state_root, options.state_root / "experiments.sqlite3", 0,
                     workbench=True, desktop=control)
    except (OSError, ValueError, RuntimeError) as error:
        control.reply(event="error", message=str(error)[:1200])
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

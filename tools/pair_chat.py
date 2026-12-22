#!/usr/bin/python3 -I
"""Open a herdr-chat group for one folder inside a nested Herdr session."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time

HERDR = str(Path.home() / ".local/bin/herdr")
CHAT = str(Path.home() / ".local/bin/herdr-chat")
SERVER_START_SECONDS = 10


def session_name(folder):
    slug = re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-")[:20] or "root"
    return f"pair-{slug}-{hashlib.sha256(str(folder).encode()).hexdigest()[:6]}"


class Session:
    def __init__(self, folder):
        self.folder = folder
        self.name = session_name(folder)
        # Nested agents must not report themselves as the outer app's terminal.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("HC_", "HERDR_"))}

    def command(self, *args):
        return [HERDR, "--session", self.name, *args]

    def call(self, *args):
        result = sp.run(self.command(*args), env=self.env, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip())
        return json.loads(result.stdout)["result"] if result.stdout.strip() else {}

    def agents(self):
        return self.call("agent", "list")["agents"]

    def is_running(self):
        try:
            self.agents()
            return True
        except RuntimeError:
            return False

    def start(self):
        sp.Popen(self.command("server"), env=self.env, cwd=self.folder, start_new_session=True,
                 stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        deadline = time.monotonic() + SERVER_START_SECONDS
        while not self.is_running():
            if time.monotonic() > deadline:
                raise RuntimeError(f"Herdr session {self.name} did not start")
            time.sleep(0.2)

    def open_chat(self):
        workspace = self.call("workspace", "create", "--cwd", str(self.folder), "--label", "Pair chat", "--focus")
        self.call("pane", "run", workspace["root_pane"]["pane_id"],
                  f"{CHAT} --effort medium && {HERDR} session stop {self.name}")

    def stop_if_finished(self):
        if self.is_running() and not self.agents():
            self.manage("stop")

    def manage(self, action):
        sp.run([HERDR, "session", action, self.name], env=self.env, capture_output=True, timeout=30)


def main():
    session = Session(Path.cwd().resolve())
    if not session.is_running():
        session.manage("delete")  # Herdr would otherwise restore the previous chat without its coordinator.
        session.start()
    if not session.agents():
        session.open_chat()
    sp.run(session.command(), env=session.env, cwd=session.folder)
    session.stop_if_finished()


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, sp.SubprocessError) as error:
        print(f"\n  Pair chat: {error}", flush=True)
        if sys.stdin.isatty():
            input("\n  Enter to close ")
        sys.exit(1)

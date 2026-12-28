#!/usr/bin/python3 -I
"""Show a herdr-chat group as Herdr Desktop panes. A windowless Herdr session runs its terminals."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import threading
import time
import uuid

HERDR = str(Path.home() / ".local/bin/herdr")
CHAT = str(Path.home() / ".local/bin/herdr-chat")
SERVER_START_SECONDS = 10
MEMBER_START_SECONDS = 20
MEMBER_COUNT = 2
MEMBER_HEIGHT = 0.75
STATUS_POLL_SECONDS = 2
LAYOUT_ATTEMPTS = 5
STATUS_URGENCY = ("blocked", "working", "done", "idle")
REPORTED_APPS = {"claude": "claude-code"}


class LayoutConflict(RuntimeError):
    def __init__(self):
        super().__init__("The desktop layout kept changing. Open Pair chat again.")


def session_name(folder):
    slug = re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-")[:20] or "root"
    return f"pair-{slug}-{hashlib.sha256(str(folder).encode()).hexdigest()[:6]}"


def pane_number(pane):
    return int(pane["pane_id"].rpartition(":p")[2])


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

    def terminals(self, workspace):
        """The chat's terminal, then its members'. herdr-chat splits the members off the first pane."""
        panes = self.call("pane", "list", "--workspace", workspace)["panes"]
        return [pane["terminal_id"] for pane in sorted(panes, key=pane_number)]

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
        workspace_id = workspace["workspace"]["workspace_id"]
        deadline = time.monotonic() + MEMBER_START_SECONDS
        while len(self.terminals(workspace_id)) <= MEMBER_COUNT and time.monotonic() < deadline:
            time.sleep(0.2)
        return workspace_id

    def attach(self, terminal, status):
        stopped = threading.Event()
        reporter = threading.Thread(target=self.report_status, args=(status, stopped))
        reporter.start()
        try:
            sp.run(self.command("terminal", "attach", terminal, "--takeover"), env=self.env, cwd=self.folder)
        finally:
            stopped.set()
            reporter.join()

    def report_status(self, status, stopped):
        shown = None
        while not stopped.wait(STATUS_POLL_SECONDS):
            try:
                report = status(self.agents())
            except (OSError, RuntimeError, ValueError, KeyError, sp.SubprocessError):
                continue  # The session may be stopping. The next poll tries again.
            if report != shown:
                write_status(report or "state=clear")
                shown = report
        write_status("state=clear")

    def stop_if_finished(self):
        if self.is_running() and not self.agents():
            self.manage("stop")

    def manage(self, action):
        sp.run([HERDR, "session", action, self.name], env=self.env, capture_output=True, timeout=30)


def write_status(report):
    # One write, because the attached terminal draws to the same screen.
    os.write(sys.stdout.fileno(), f"\x1b]7501;{report}\x1b\\".encode())


def member_status(terminal):
    def status(agents):
        for agent in agents:
            if agent["terminal_id"] == terminal and agent["agent_status"] in STATUS_URGENCY:
                return f"state={agent['agent_status']}:app={REPORTED_APPS.get(agent['agent'], agent['agent'])}"
        return None
    return status


def group_status(agents):
    states = [agent["agent_status"] for agent in agents if agent["agent_status"] in STATUS_URGENCY]
    if not states:
        return None
    group = min(states, key=STATUS_URGENCY.index)
    # Each member announces its own finished turn. A second "done" from the group would repeat it.
    return f"state={'idle' if group == 'done' else group}:app=pair-chat"


def core(method, **params):
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    reply = json.loads(sp.run(["hc", "connect"], input=json.dumps(request, ensure_ascii=False) + "\n",
                              capture_output=True, encoding="utf-8", timeout=8, check=True).stdout)
    if "error" in reply:
        if reply["error"].get("data", {}).get("kind") == "conflict":
            raise LayoutConflict
        raise RuntimeError(reply["error"].get("message", "Herdr Core refused the change"))
    return reply["result"]


def place_above(node, chat, members):
    """Put the members in a row above the chat's pane. Returns whether the chat was found under this node."""
    for index, child in enumerate(node["children"]):
        if child["type"] != "block":
            if place_above(child, chat, members):
                return True
        elif child["content"].get("terminal") == chat:
            row = {"id": f"s{uuid.uuid4().hex}", "type": "row", "size": {"weight": MEMBER_HEIGHT}, "children": [
                {"id": f"p{uuid.uuid4().hex}", "type": "block", "content": {"terminal": member}} for member in members]}
            size = child.pop("size", None)
            group = [row, {**child, "size": {"weight": 1 - MEMBER_HEIGHT}}]
            if len(node["children"]) == 1:
                node.update(type="column", children=group)
            else:
                node["children"][index] = {"id": f"s{uuid.uuid4().hex}", "type": "column", "children": group,
                                           **({"size": size} if size else {})}
            return True
    return False


def add_to_layout(chat, members):
    for _ in range(LAYOUT_ATTEMPTS):
        snapshot = core("doc.get", name="herdr-app")
        space, tab = next(((space, tab) for space in snapshot["value"]["spaces"] for tab in space["tabs"]
                           if place_above(tab["root"], chat, members)), (None, None))
        if not tab:
            raise RuntimeError("This terminal has no pane in Herdr Desktop")
        try:
            core("doc.set", name="herdr-app", version=snapshot["version"], value=snapshot["value"])
        except LayoutConflict:
            continue
        for member in members:
            core("terminal.label", terminal=member, labels={"herdr.space": space["id"], "herdr.tab": tab["id"]})
        return
    raise LayoutConflict


def show_members(terminals):
    chat = os.environ["HC_TERMINAL_ID"]
    members = []
    try:
        for terminal in terminals:
            # Without --no-notify, Core types notes about each member into the chat's prompt.
            started = sp.run(["hc", "run", "--bg", "--json", "--no-notify", "--rm", "--parent", chat,
                              "/usr/bin/python3", "-I", __file__, terminal],
                             capture_output=True, text=True, timeout=30, check=True)
            members.append(json.loads(started.stdout)["address"])
        add_to_layout(chat, members)
    except BaseException:
        for member in members:
            sp.run(["hc", "kill", member], capture_output=True, timeout=30)
        raise


def open_group():
    if not os.environ.get("HC_TERMINAL_ID"):
        raise RuntimeError("Open Pair chat from Herdr Desktop")
    session = Session(Path.cwd().resolve())
    if not session.is_running():
        session.manage("delete")  # Herdr would otherwise restore the previous chat without its coordinator.
        session.start()
    agents = session.agents()
    workspace = agents[0]["workspace_id"] if agents else session.open_chat()
    chat, *members = session.terminals(workspace)
    if members:
        show_members(members)
    session.attach(chat, group_status)
    session.stop_if_finished()


def open_member(terminal):
    Session(Path.cwd().resolve()).attach(terminal, member_status(terminal))


if __name__ == "__main__":
    try:
        open_member(sys.argv[1]) if len(sys.argv) > 1 else open_group()
    except (OSError, RuntimeError, ValueError, KeyError, sp.SubprocessError) as error:
        print(f"\n  Pair chat: {error}", flush=True)
        if sys.stdin.isatty():
            input("\n  Enter to close ")
        sys.exit(1)

#!/usr/bin/python3 -I
"""Show a herdr-chat group as Herdr Desktop panes. A windowless Herdr session runs its terminals."""
import contextlib
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys
import textwrap
import threading
import time
import uuid

HERDR = str(Path.home() / ".local/bin/herdr")
CHAT = str(Path.home() / ".local/bin/herdr-chat")
SAVED_CHATS = Path.home() / ".local/state/herdr-group-chat"
CODEX_MODEL = "gpt-6.3-astra"
CLAUDE_MODEL = "claude-opus-5-6"
SERVER_START_SECONDS = 10
SERVER_STOP_SECONDS = 10
LAYOUT_WAIT_SECONDS = 30
MEMBER_COUNT = 2
MEMBER_HEIGHT = 0.75
STATUS_POLL_SECONDS = 2
LAYOUT_ATTEMPTS = 5
TITLE_WIDTH = 60
STATUS_URGENCY = ("blocked", "working", "done", "idle")
# Herdr exits with 1 for these too, so only its message separates them from failures.
EXPECTED_ENDING = re.compile(r"terminal attach (taken over|ended)|server is shutting down|terminal \S+ exited")
REPORTED_APPS = {"claude": "claude-code"}


def coordinates_chat(process):
    """Agents run herdr-chat commands such as `claim` in their own panes, and those are not the chat."""
    program, arguments = Path(CHAT).name, process.get("argv", [])
    script = next((index for index, argument in enumerate(arguments[:2]) if Path(argument).name == program), None)
    if process.get("name") != program or script is None:
        return False
    options = arguments[script + 1:]
    return not options or options[0].startswith("-") or options[0] in ("start", "resume", "recover", "ui")


class LayoutConflict(RuntimeError):
    def __init__(self):
        super().__init__("The desktop layout kept changing. Open Pair chat again.")


class MembersNotShown(RuntimeError):
    pass


def session_name(folder):
    slug = re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-")[:20] or "root"
    return f"pair-{slug}-{hashlib.sha256(str(folder).encode()).hexdigest()[:6]}"


@dataclass
class Conversation:
    state: Path
    messages: int
    title: str
    last_message: datetime


def one_line(text):
    return "".join(filter(str.isprintable, " ".join(text.split())))


def saved_conversations(session):
    """The chats herdr-chat can resume in this session, newest first."""
    found = []
    for config in SAVED_CHATS.glob("*/config.json"):
        with contextlib.suppress(OSError, ValueError, KeyError):  # herdr-chat cannot resume a damaged chat either.
            chat = json.loads(config.read_text())
            if (chat.get("cwd"), chat.get("herdr_socket")) != (str(session.folder), str(session.socket)) or chat.get("archived"):
                continue
            messages = [json.loads(line) for line in config.with_name("transcript.jsonl").read_text().splitlines()]
            if messages and every_agent_has_a_session(config.parent, chat):
                found.append(Conversation(config.parent, len(messages), one_line(chat.get("name") or messages[0]["text"]),
                                          datetime.fromtimestamp(messages[-1]["time"])))
    return sorted(found, key=lambda conversation: conversation.last_message, reverse=True)


def every_agent_has_a_session(state, chat):
    """Codex only gets a session id with its first message, and herdr-chat cannot resume an agent without one."""
    progress = state / "progress.json"
    known = {agent for agent, saved in (json.loads(progress.read_text()) if progress.exists() else {}).items() if saved.get("session")}
    known |= {event["agent"] for event in saved_events(state) if event["kind"] == "session_learned"}
    return all(identity.get("session") or agent in known for agent, identity in chat["identity"].items())


def saved_events(state):
    complete_lines = (state / "events.jsonl").read_text().rpartition("\n")[0].splitlines()
    return list(map(json.loads, complete_lines))


def choose_conversation(session):
    """The saved chat to resume, or None for a new one."""
    saved = saved_conversations(session)
    if not saved:
        return None
    print(f"\n  Saved chats in {session.folder.name}\n")
    for number, chat in enumerate(saved, 1):
        title = textwrap.shorten(chat.title, TITLE_WIDTH, placeholder="…")
        print(f"  {number:>2}  {chat.last_message:%d %b %H:%M}  {chat.messages:>4} messages  {title}")
    choices = {str(number): chat.state for number, chat in enumerate(saved, 1)}
    while True:
        answer = input("\n  Number to resume, or Enter for a new chat: ").strip()
        if not answer:
            return None
        if answer in choices:
            return choices[answer]


def pane_number(pane):
    return int(pane["pane_id"].rpartition(":p")[2])


class Session:
    def __init__(self, folder):
        self.folder = folder
        self.name = session_name(folder)
        self.socket = Path.home() / ".config/herdr/sessions" / self.name / "herdr.sock"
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

    def panes(self):
        return self.call("pane", "list")["panes"]

    def chat_process(self, pane):
        info = self.call("pane", "process-info", "--pane", pane["pane_id"])["process_info"]
        return next(filter(coordinates_chat, info.get("foreground_processes", [])), None)

    def runs_chat(self, pane):
        return self.chat_process(pane) is not None

    def find_chat(self):
        return next(filter(self.runs_chat, self.panes()), None)

    def members(self, chat):
        panes = sorted(self.panes(), key=pane_number)
        recorded = self.recorded_panes(chat)
        if recorded is not None:
            members = [pane for pane in panes if pane["pane_id"] in recorded]
        else:
            # herdr-chat records its agents once all are ready, but one may need a sign-in first.
            # It only starts in a tab of its own, so until then the tab's other panes are its agents.
            beside_chat = [pane for pane in panes if pane["tab_id"] == chat["tab_id"] and pane["pane_id"] != chat["pane_id"]]
            members = beside_chat[:MEMBER_COUNT] if len(beside_chat) >= MEMBER_COUNT else []
        return [pane["terminal_id"] for pane in members]

    def recorded_panes(self, chat):
        """The agents' panes in herdr-chat's saved state, found through the lock it holds there while it runs.

        None until they are ready, because a resumed chat's state lists its previous panes before that."""
        process = self.chat_process(chat)
        if process:
            for descriptor in Path(f"/proc/{process['pid']}/fd").iterdir():
                with contextlib.suppress(FileNotFoundError):  # Descriptors close while they are being listed.
                    lock = descriptor.readlink()
                    if lock.name == "coordinator.lock" and agents_ready(lock.parent, process["pid"]):
                        return list(json.loads(lock.with_name("config.json").read_text())["panes"].values())
        return None

    def is_running(self):
        try:
            self.agents()
            return True
        except RuntimeError:
            return False

    def forget_previous_chat(self):
        """Herdr would otherwise restore it without its coordinator. A session that is still closing refuses this."""
        deadline = time.monotonic() + SERVER_STOP_SECONDS
        while "is running" in self.manage("delete").stderr:
            if time.monotonic() > deadline:
                raise RuntimeError("The previous chat is still closing. Open Pair chat again.")
            time.sleep(0.2)

    def start(self):
        sp.Popen(self.command("server"), env=self.env, cwd=self.folder, start_new_session=True,
                 stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        deadline = time.monotonic() + SERVER_START_SECONDS
        while not self.is_running():
            if time.monotonic() > deadline:
                raise RuntimeError(f"Herdr session {self.name} did not start")
            time.sleep(0.2)

    def running_chat(self):
        if not self.is_running():
            return None
        agents = self.agents()
        chat = self.find_chat()
        if agents and not chat:
            raise RuntimeError(f"The chat has closed, but its agents are still running. To end them, run: herdr session stop {self.name}")
        return chat

    def open_chat(self, conversation=None):
        chat = (f"{CHAT} resume --state-dir {shlex.quote(str(conversation))}" if conversation else
                f"{CHAT} --codex-model {CODEX_MODEL} --claude-model {CLAUDE_MODEL} --effort medium")
        workspace = self.call("workspace", "create", "--cwd", str(self.folder), "--label", "Pair chat", "--focus")
        self.call("pane", "run", workspace["root_pane"]["pane_id"], f"{chat} && {HERDR} session stop {self.name}")
        return workspace["root_pane"]

    def attach(self, terminal, status):
        stopped, failures = threading.Event(), []
        viewer = sp.Popen(self.command("terminal", "attach", terminal, "--takeover"), env=self.env, cwd=self.folder,
                          stderr=sp.PIPE, text=True)

        def report():
            try:
                self.report_status(status, stopped)
            except MembersNotShown as error:
                failures.append(error)
                viewer.terminate()

        reporter = threading.Thread(target=report)
        reporter.start()
        try:
            _, message = viewer.communicate()
        finally:
            stopped.set()
            reporter.join()
        if failures:
            raise failures[0]
        if viewer.returncode and not EXPECTED_ENDING.search(message):
            raise RuntimeError(message.strip() or f"Herdr stopped with code {viewer.returncode}")

    def report_status(self, status, stopped):
        shown = None
        try:
            while not stopped.is_set():
                try:
                    report = status(self.agents())
                    if report != shown:
                        write_status(report or "state=clear")
                        shown = report
                except MembersNotShown:
                    raise
                except (OSError, RuntimeError, ValueError, KeyError, sp.SubprocessError):
                    pass  # The session may be stopping. The next poll tries again.
                stopped.wait(STATUS_POLL_SECONDS)
        finally:
            write_status("state=clear")

    def stop_if_finished(self):
        if self.is_running() and not self.agents() and not self.find_chat():
            self.manage("stop")

    def manage(self, action):
        return sp.run([HERDR, "session", action, self.name], env=self.env, capture_output=True, text=True, timeout=30)


def agents_ready(state, pid):
    return any(event["kind"] == "ui_start" and event["pid"] == pid for event in saved_events(state))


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
            saved = core("doc.set", name="herdr-app", version=snapshot["version"], value=snapshot["value"])
        except LayoutConflict:
            continue
        with contextlib.suppress(OSError, RuntimeError, ValueError, KeyError, sp.SubprocessError):  # Only used for recovery.
            if core("doc.get", name="herdr-app")["version"] == saved["version"]:  # Otherwise the tab may have moved.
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
    except (OSError, RuntimeError, ValueError, KeyError, sp.SubprocessError) as error:
        for member in members:
            sp.run(["hc", "kill", member], capture_output=True, timeout=30)
        raise MembersNotShown(f"The agents are running, but their panes could not be added. Open Pair chat again. ({error})") from error


def open_group():
    if not os.environ.get("HC_TERMINAL_ID"):
        raise RuntimeError("Open Pair chat from Herdr Desktop")
    wait_for_own_pane()
    session = Session(Path.cwd().resolve())
    chat = session.running_chat()
    if not chat:
        conversation = choose_conversation(session)
        if not session.is_running():
            session.forget_previous_chat()
            session.start()
        chat = session.running_chat() or session.open_chat(conversation)  # Another tab may have opened it meanwhile.
    members = session.members(chat)
    if members:
        show_members(members)  # Before taking over the chat, so a failure leaves the previous view working.
    session.attach(chat["terminal_id"], report_group(session, chat, members))
    session.stop_if_finished()


def report_group(session, chat, shown):
    starting = not shown

    def status(agents):
        nonlocal shown, starting
        if not session.runs_chat(chat):
            starting = True  # It may be run again in the same pane, with new agents.
            return None
        if starting:
            members = session.members(chat)
            added = [member for member in members if member not in shown]
            if added:
                show_members(added)
            if members:
                shown, starting = members, False
        return group_status([agent for agent in agents if agent["terminal_id"] in shown])
    return status


def in_layout(terminal):
    def shows(node):
        return node.get("content", {}).get("terminal") == terminal or any(map(shows, node.get("children", [])))
    layout = core("doc.get", name="herdr-app")["value"]  # None until the desktop first saves it.
    spaces = layout["spaces"] if layout else []
    return any(shows(tab["root"]) for space in spaces for tab in space["tabs"])


def wait_for_own_pane():
    deadline = time.monotonic() + LAYOUT_WAIT_SECONDS
    while not in_layout(os.environ["HC_TERMINAL_ID"]):
        if time.monotonic() > deadline:
            raise RuntimeError("This terminal has no pane in Herdr Desktop")
        time.sleep(0.1)


def open_member(terminal):
    # Taking over any earlier would blank the pane that shows this member now, even if the new layout fails.
    wait_for_own_pane()
    Session(Path.cwd().resolve()).attach(terminal, member_status(terminal))


if __name__ == "__main__":
    try:
        open_member(sys.argv[1]) if len(sys.argv) > 1 else open_group()
    except (OSError, RuntimeError, ValueError, KeyError, sp.SubprocessError) as error:
        print(f"\n  Pair chat: {error}", flush=True)
        if sys.stdin.isatty():
            input("\n  Enter to close ")
        sys.exit(1)

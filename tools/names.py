import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import struct
import subprocess
import sys
import uuid

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from move import find, leaves, rpc
else:
    from .move import find, leaves, rpc


def require(condition):
    if not condition:
        raise ValueError("Session identity could not be verified.")


def foreground(pid, program):
    root = Path("/proc") / str(pid)
    children = (root / "task" / str(pid) / "children").read_text().split()
    matches = []
    for process in [root, *(Path("/proc") / p for p in children)]:
        stat = (process / "stat").read_text().rsplit(") ", 1)[1].split()
        if (process / "comm").read_text().strip() == program and stat[2] == stat[5] and stat[4] != "0":
            matches.append((int(process.name), stat[19]))
    require(len(matches) == 1)
    return matches[0]


def claude_session(pid, started):
    home = Path(os.getenv("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
    session = json.loads((home / "sessions" / f"{pid}.json").read_text())
    require(session["pid"] == pid and str(session["procStart"]) == started)
    return str(uuid.UUID(session["sessionId"]))


def writer_threads(home, pid):
    locks = set()
    for line in Path("/proc/locks").read_text().splitlines():
        row = line.split()
        if row[1:5] == ["FLOCK", "ADVISORY", "WRITE", str(pid)]:
            locks.add(int(row[5].rsplit(":", 1)[1]))
    result = set()
    for path in (home / "thread-writer-locks").glob("*.lock"):
        if path.stat().st_ino not in locks:
            continue
        # Btrfs reports the filesystem device in /proc/locks and the subvolume device in stat.
        with path.open("rb") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                result.add(path.stem)
    return result


def digest(value):
    return sha256(json.dumps(value).encode()).hexdigest()


def codex_thread(home, pid, label, cwd, previous=None):
    require(label.strip())
    candidates = writer_threads(home, pid)
    if not candidates:
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(3)
            sock.connect(str(home / "app-server-control/app-server-control.sock"))
            owner, uid, _ = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            require(uid == os.getuid())
            candidates = writer_threads(home, owner)
    db = sqlite3.connect((home / "state_5.sqlite").as_uri() + "?mode=ro", uri=True)
    try:
        columns = {row[1] for row in db.execute("PRAGMA table_info(threads)")}
        origin = "originator='codex-tui'" if "originator" in columns else "source IN ('cli','vscode')"
        rows = db.execute(f"SELECT id, name FROM threads WHERE cwd=? AND (name=? OR id=?) AND {origin} "
                          "AND archived=0 AND agent_path IS NULL", (cwd, label, previous and previous["thread"]))
        matches = [key for key, name in rows if key in candidates and
                   (name == label or (previous and key == previous["thread"] and digest(name) == previous["saved"]))]
    finally:
        db.close()
    require(len(matches) == 1)
    if previous:
        require(matches[0] == previous["thread"])
    return str(uuid.UUID(matches[0]))


def rename_codex(home, thread, name):
    import websocket

    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        sock.connect(str(home / "app-server-control/app-server-control.sock"))
        ws = websocket.create_connection("ws://localhost/", socket=sock, timeout=5, suppress_origin=True)

        def call(method, params, index):
            ws.send(json.dumps({"method": method, "params": params, "id": index}))
            while True:
                response = json.loads(ws.recv())
                if response.get("id") == index and "method" not in response:
                    return response["result"]

        try:
            hello = call("initialize", {"clientInfo": {"name": "yorha", "version": "1.0"}}, 1)
            require(Path(hello["codexHome"]).resolve() == home.resolve())
            ws.send(json.dumps({"method": "initialized"}))
            call("thread/name/set", {"threadId": thread, "name": name}, 2)
            saved = call("thread/read", {"threadId": thread, "includeTurns": False}, 3)
            require(saved["thread"]["name"] == name)
        finally:
            ws.close()


def identify(provider, terminal, receipt=None):
    if provider == "claude-code":
        return claude_session(*foreground(terminal["pid"], "claude")), None
    require(provider == "codex")
    pid, started = foreground(terminal["pid"], "codex")
    home = Path(os.getenv("CODEX_HOME", Path.home() / ".codex"))
    cwd = terminal["cwd"]
    label = re.sub(r"^[⠁-⣿] ", "", terminal["title"]).removesuffix(" | " + Path(cwd).name)
    # A running TUI can keep reporting the old title after a successful rename.
    identity = digest([pid, started, cwd, label])
    previous = json.loads(receipt.read_text()) if receipt and receipt.is_file() else None
    if previous and previous["identity"] != identity:
        previous = None
    return codex_thread(home, pid, label, cwd, previous), identity


def rename(terminal, provider, name, tab, pane):
    require(re.fullmatch(r"t[0-9a-z]+", terminal) and name.strip() and len(name) <= 256 and name.isprintable())
    layout = rpc("doc.get", name="herdr-app")["value"]
    current = find([t for space in layout["spaces"] for t in space["tabs"]], tab)
    block = find(leaves(current["root"]), pane)
    require(block["content"].get("terminal") == terminal)
    require(name == (block.get("title") or current["name"]).strip())
    live = json.loads(subprocess.check_output(["hc", "get", terminal], timeout=4))
    require(live["state"] == "live" and live["status"]["app"] == provider)
    receipt = Path.home() / ".cache/herdr-yorha/names" / terminal
    session, identity = identify(provider, live, receipt)
    if provider == "claude-code":
        subprocess.run(["node", Path(__file__).with_name("rename.mjs"), session, name], check=True, timeout=10)
    else:
        rename_codex(Path(os.getenv("CODEX_HOME", Path.home() / ".codex")), session, name)
        receipt.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        receipt.write_text(json.dumps({"identity": identity, "thread": session, "saved": digest(name)}))


if __name__ == "__main__":
    try:
        rename(**json.loads(sys.argv[1]))
    except Exception:
        sys.exit("Could not verify a saved session name.")

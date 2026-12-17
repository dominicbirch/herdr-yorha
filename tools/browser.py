import html
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlsplit

from models import DATA

BROWSER = DATA / "browser/bin/terminal-browser"
START = Path(__file__).resolve().with_name("start.html")


def target(value):
    if not value:
        return str(START)
    if any(ord(c) < 32 for c in value):
        raise ValueError("Invalid URL or path.")
    url = urlsplit(value)
    if url.scheme in {"http", "https"} and url.hostname and not url.username and not url.password:
        return value
    path = Path(value).expanduser().resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in {".html", ".htm", ".svg"}:
        raise ValueError("Use an HTTP(S) address or a local HTML or SVG file.")
    return str(path)


def terminal_map():
    current = os.environ.get("HC_TERMINAL_ID")
    for space in json.loads(subprocess.check_output(["herdr-app", "ls"]))["spaces"]:
        if space["machine"]:
            continue
        for tab in space["tabs"]:
            terminals = {t["terminal"]: t["pane"] for t in tab["terminals"]}
            if current and terminals.get(current):
                return terminals
    raise ValueError("Run this inside a local Herdr Desktop terminal.")


def show(value):
    pane = terminal_map()[os.environ["HC_TERMINAL_ID"]]
    argv = ["/usr/bin/python3", str(START.with_name("yorha.py")), "pane", target(value)]
    subprocess.run(["herdr-app", "do", "pane.split", json.dumps(
        {"pane": pane, "direction": "right", "argv": argv})], check=True)


def preview(reply):
    match = re.search(r"```html\s*\n(.*?)```", reply, re.I | re.S)
    if not match:
        print("Ask the model for an HTML code block first.")
        return
    folder = DATA / "previews"
    folder.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".html", mode="w", delete=False) as page:
        page.write('''<!doctype html><meta charset="utf-8"><title>YoRHa · Local visual</title>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; frame-src 'self'; form-action 'none'">
<style>iframe{position:fixed;inset:0;width:100%;height:100%;border:none}</style>
<iframe sandbox="allow-scripts" title="Local visual" srcdoc="''' + html.escape(match[1]) + '"></iframe>')
    print(page.name)
    show(page.name)


def tty_file(terminal):
    folder = Path(os.environ["XDG_RUNTIME_DIR"]) / "yorha"
    folder.mkdir(mode=0o700, exist_ok=True)
    if not terminal.isalnum():
        raise ValueError("Unexpected terminal ID.")
    return folder / terminal


def browser(command, args):
    if not BROWSER.is_file():
        raise ValueError("Install terminal-browser in the YoRHa data directory first.")
    env = dict(os.environ, TERMINAL_BROWSER_NO_TELEMETRY="1", TERMINAL_BROWSER_PRESENT="patched",
               TERMINAL_BROWSER_CONFIG_DIR=str(DATA / "browser-config"),
               TERMINAL_BROWSER_APPDATA=str(DATA / "browser-data"))
    if command == "pane":
        page = target(args[0] if args else "")
        handle = tty_file(os.environ["HC_TERMINAL_ID"])
        handle.write_text(os.ttyname(0))
        try:
            subprocess.run([BROWSER, "open", page], env=env, check=True)
        finally:
            handle.unlink(missing_ok=True)
        return
    ttys = set()
    for terminal in terminal_map():
        handle = tty_file(terminal)
        if handle.is_file():
            ttys.add(handle.read_text())
    result = subprocess.check_output([BROWSER, "ls", "--all", "--json"], env=env)
    tabs = {(b["key"], str(tab["id"])): tab for b in json.loads(result)["browsers"]
            if b["tty"] in ttys for tab in b["tabs"]}
    if command == "tabs":
        for (key, tab), info in tabs.items():
            print(key, tab, ascii(info["title"]), ascii(info["url"]))
        return
    if len(args) < 3 or tuple(args[:2]) not in tabs:
        raise ValueError("Use yorha tabs to choose a browser and tab beside this terminal.")
    cmd = [BROWSER, "action", "--browser", args[0], "--tab", args[1]]
    subprocess.run([*cmd, *(args[2:] if args[2:] == ["done"] else ["--", *args[2:]])], check=True, env=env)

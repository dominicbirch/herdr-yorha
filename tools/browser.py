import argparse
import configparser
import html
import json
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit

from models import DATA

BROWSER = DATA / "browser/bin/terminal-browser"
START = Path(__file__).resolve().with_name("start.html")
LAUNCH_SECONDS = 3
NO_BROWSER = "No browser in this Herdr tab. Run yorha show or press Ctrl+Shift+6."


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


def console_link(folder):
    """Ask 2B's console for a link that signs in once, or return nothing if no console runs."""
    try:
        with socket.socket(socket.AF_UNIX) as console:
            console.settimeout(3)
            console.connect(str(folder / "console.sock"))
            console.sendall(b"link\n")
            with console.makefile("rb") as reply:
                link = reply.readline(1024).decode("ascii").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return link if re.fullmatch(r"http://127\.0\.0\.1:\d+/[!-~]+", link) else None


def state_folder():
    return Path(os.environ["XDG_RUNTIME_DIR"]) / "yorha-2b"


def state_page():
    folder = state_folder()
    if link := console_link(folder):
        last_console().write_text(urlsplit(link).netloc)
        return link + "&see-through"
    page = folder / "coding-jobs.html"
    if not page.is_file():
        raise ValueError("2B has not written her state page. Check yorha-slack-agent.service.")
    # Why: the page leaves out its solid background only when it is asked to.
    return page.as_uri() + "?see-through"


def local_tab(current):
    for space in json.loads(subprocess.check_output(["herdr-app", "ls"]))["spaces"]:
        if space["machine"]:
            continue
        for tab in space["tabs"]:
            terminals = {t["terminal"]: t["pane"] for t in tab["terminals"]}
            if current and terminals.get(current):
                return terminals
    raise ValueError("Herdr terminal not found. For a resumed Codex session, identify its terminal "
                     "with hc ls --table, then run yorha attach TERMINAL. Never guess by focus.")


def binding():
    thread = os.environ.get("CODEX_THREAD_ID", "")
    if thread and re.fullmatch(r"[0-9a-f-]{36}", thread):
        return tty_file("thread" + thread.replace("-", ""))


def identity(terminal):
    info = json.loads(subprocess.check_output(["hc", "get", terminal]))
    return [info["address"], info["created_ms"]]


def attach(terminal):
    path = binding()
    if not path or not re.fullmatch(r"t[0-9a-f]+", terminal):
        raise ValueError("Specify a local terminal ID from a resumed Codex thread.")
    local_tab(terminal)
    path.write_text(json.dumps({"origin": os.getenv("HC_TERMINAL_ID"), "target": identity(terminal)}))
    print("This Codex thread is attached to", terminal)


def terminal_map():
    current = os.environ.get("HC_TERMINAL_ID")
    path = binding()
    if path and path.is_file():
        saved = json.loads(path.read_text())
        if saved["origin"] != current:
            return current, local_tab(current)
        current = saved["target"][0]
        if identity(current) != saved["target"]:
            raise ValueError("Bound terminal changed. Recheck hc ls --table and run yorha attach TERMINAL.")
    return current, local_tab(current)


def show(value, direction="right"):
    current, terminals = terminal_map()
    pane = terminals[current]
    argv = ["/usr/bin/python3", "-I", str(START.with_name("yorha.py")), "pane", target(value)]
    subprocess.run(["herdr-app", "do", "pane.split", json.dumps(
        {"pane": pane, "direction": direction, "argv": argv})], check=True)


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


def last_console():
    return tty_file("console")


def browser_env():
    if not BROWSER.is_file():
        raise ValueError("Install terminal-browser in the YoRHa data directory first.")
    return dict(os.environ, TERMINAL_BROWSER_NO_TELEMETRY="1", TERMINAL_BROWSER_PRESENT="patched",
                TERMINAL_BROWSER_CONFIG_DIR=str(DATA / "browser-config"),
                TERMINAL_BROWSER_APPDATA=str(DATA / "browser-data"))


def nearby(env):
    ttys = set()
    for terminal in terminal_map()[1]:
        handle = tty_file(terminal)
        if handle.is_file():
            ttys.add(handle.read_text())
    result = subprocess.check_output([BROWSER, "ls", "--all", "--json"], env=env)
    return [b for b in json.loads(result)["browsers"] if b["tty"] in ttys]


def list_tabs(browsers):
    if not browsers:
        print(NO_BROWSER, file=sys.stderr)
    for instance in browsers:
        for tab in instance["tabs"]:
            print(instance["key"], tab["id"], ascii(tab["title"]), ascii(tab["url"]))


def active_address(env):
    browsers = nearby(env)
    calling = tty_file(terminal_map()[0])
    if calling.is_file():
        browsers = [b for b in browsers if b["tty"] == calling.read_text()]
    if not browsers:
        raise ValueError(NO_BROWSER)
    if len(browsers) > 1:
        raise ValueError("This Herdr tab has several browsers. Click the one that you want, "
                         "then choose Open page in the command palette.")
    pages = [tab["url"] for tab in browsers[0]["tabs"] if tab.get("active")]
    if len(pages) != 1:
        raise ValueError("The browser does not tell which page is active. Click its page, then try again.")
    return pages[0]


def outside_page(address):
    # Why: the errors of the checks can hold the address, and an address can hold a sign-in key.
    try:
        url = urlsplit(address)
        if url.scheme == "file":
            own = "&".join(part for part in url.query.split("&") if part != "see-through")
            return url._replace(netloc="", path=urlsplit(Path(target(unquote(url.path))).as_uri()).path, query=own).geturl()
        if url.scheme not in {"http", "https"}:
            raise ValueError
        page = target(address)
    except (OSError, ValueError):
        raise ValueError("This page can't be opened outside. "
                         "Use an HTTP(S) address or a local HTML or SVG file.") from None
    return fresh_link_if_console(url.netloc) or page


def fresh_link_if_console(host):
    if not host.startswith("127.0.0.1:"):
        return None
    folder = state_folder()
    link = console_link(folder)
    opened = last_console()
    known = opened.read_text() if opened.is_file() else None
    if link:
        return link if host in {known, urlsplit(link).netloc} else None
    if host == known or not known and (folder / "console.sock").exists():
        raise ValueError("2B's console did not answer. Check yorha-console.service.")
    return None


def desktop_command(name):
    folders = [os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share",
               *(os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
    files = (Path(folder) / "applications" / name for folder in folders)
    entry = configparser.RawConfigParser(strict=False, delimiters="=", comment_prefixes="#")
    entry.read_string(next(path for path in files if path.is_file()).read_text())
    return shlex.split(entry["Desktop Entry"]["Exec"])


def new_window_command(page):
    try:
        name = subprocess.check_output(["xdg-settings", "get", "default-web-browser"],
                                       text=True, stderr=subprocess.DEVNULL, timeout=5).strip()
        program, *arguments = desktop_command(name)
    except (OSError, ValueError, KeyError, StopIteration, configparser.Error, subprocess.SubprocessError):
        return None
    in_new_window = ["--new-window", page]
    command = [program]
    for argument in arguments:
        if argument in {"%u", "%U", "%f", "%F"}:
            command += in_new_window
        elif not re.fullmatch("%[a-zA-Z]", argument):
            command.append(argument.replace("%%", "%"))
    return command if page in command else command + in_new_window


def launch(command):
    # Why: a browser prints addresses, and one that was not running yet stays in the foreground.
    program = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        failed = program.wait(LAUNCH_SECONDS)
    except subprocess.TimeoutExpired:
        return
    if failed:
        raise ValueError("The browser did not open the page.")


def outside(in_new_window):
    page = outside_page(active_address(browser_env()))
    command = new_window_command(page) if in_new_window else None
    launch(command or ["xdg-open", page])
    if in_new_window and not command:
        print("Could not find out how the default browser opens a new window. Opened it normally.")


def open_here(page, *flags):
    env = browser_env()
    handle = tty_file(os.environ["HC_TERMINAL_ID"])
    handle.write_text(os.ttyname(0))
    try:
        subprocess.run([BROWSER, "open", page, *flags], env=env, check=True)
    finally:
        handle.unlink(missing_ok=True)


def browser(command, args):
    if command == "pane":
        return open_here(target(args[0] if args else ""))
    env = browser_env()
    browsers = nearby(env)
    if command == "tabs":
        return list_tabs(browsers)
    tabs = {(b["key"], str(tab["id"])) for b in browsers for tab in b["tabs"]}
    if len(args) < 3 or tuple(args[:2]) not in tabs:
        raise ValueError("Use yorha tabs to choose a browser and tab beside this terminal.")
    cmd = [BROWSER, "action", "--browser", args[0], "--tab", args[1]]
    action(cmd, args[2:], env)


def action(cmd, args, env):
    done = args == ["done"]
    subprocess.run([*cmd, *(args if done else ["--", *args])], check=True, env=env,
                   stdout=subprocess.DEVNULL if done else None)


def terminal_browser(args):
    env = browser_env()
    if (not os.environ.get("HC_TERMINAL_ID") or "--help" in args or
            args[:1] in (["--version"], ["help"])):
        os.execve(BROWSER, [str(BROWSER), *args], env)
    command = args.pop(0) if args and args[0] in ("open", "ls", "new-tab", "action") else "open"
    parser = argparse.ArgumentParser(prog="terminal-browser " + command)
    if command == "ls":
        parser.add_argument("--json", action="store_true")
        options = parser.parse_args(args)
        browsers = nearby(env)
        return print(json.dumps({"browsers": browsers})) if options.json else list_tabs(browsers)
    if command != "action":
        parser.add_argument("url", nargs="?", default="")
    if command == "open":
        parser.add_argument("--split", choices=["right", "down"], default="right")
        options = parser.parse_args(args)
        return show(options.url, options.split)
    parser.add_argument("--browser")
    if command == "action":
        parser.add_argument("--tab")
        parser.add_argument("--follow", action="store_true")
        parser.add_argument("steps", nargs="+")
    options = parser.parse_args(args)
    matches = [b for b in nearby(env) if not options.browser or b["key"] == options.browser]
    if not matches and command == "new-tab" and not options.browser:
        return show(options.url)
    if len(matches) != 1:
        raise ValueError("Select a browser in this Herdr tab with --browser from terminal-browser ls.")
    instance, = matches
    cmd = [BROWSER, command, "--browser", instance["key"]]
    if command == "new-tab":
        return subprocess.run([*cmd, target(options.url)], env=env, check=True)
    if options.tab:
        if not any(str(t["id"]) == options.tab for t in instance["tabs"]):
            raise ValueError("Unknown tab for this browser.")
        cmd.extend(["--tab", options.tab])
    if options.follow:
        cmd.append("--follow")
    action(cmd, options.steps, env)

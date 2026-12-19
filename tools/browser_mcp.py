"""Browser tools for agents in a Herdr Desktop tab."""
import base64
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from account_mcp import result, serve, tool
from browser import BROWSER, START, browser_env, nearby, target


TAB = {"tabId": {"type": "integer", "minimum": 1}}
URL = {"url": {"type": "string", "description": "HTTP or HTTPS URL"}}
REF = {"ref": {"type": "string", "description": "Element reference from read_page, e.g. e7"}}
TOOLS = [
    tool("tabs_context", "List browser tabs beside this Herdr session.", {}),
    tool("tabs_context_mcp", "List browser tabs beside this Herdr session.",
         {"createIfEmpty": {"type": "boolean"}}),
    tool("tabs_create", "Open a new visible Herdr browser tab.", URL),
    tool("tabs_create_mcp", "Open a new visible Herdr browser tab.", URL),
    tool("navigate", "Navigate a tab to an HTTP or HTTPS URL.", {**TAB, **URL}, ["tabId", "url"]),
    tool("read_page", "Read the accessibility tree and element references.", {
        **TAB, "filter": {"type": "string", "enum": ["all", "interactive"]}}, ["tabId"]),
    tool("get_page_text", "Read the page body as text.", TAB, ["tabId"]),
    tool("form_input", "Fill a referenced text field.", {**TAB, **REF, "value": {"type": "string"}},
         ["tabId", "ref", "value"]),
    tool("computer", "Click an element by reference or take a screenshot.", {
        **TAB, **REF, "action": {"type": "string", "enum": ["left_click", "screenshot"]}}, ["tabId", "action"]),
]
DEFINITIONS = {entry["name"]: entry["inputSchema"] for entry in TOOLS}


def web_url(value):
    if not isinstance(value, str) or urlsplit(value).scheme not in ("http", "https"):
        raise ValueError("Use an HTTP or HTTPS URL.")
    return target(value)


def run(args, env):
    proc = subprocess.run(args, env=env, capture_output=True, text=True, errors="replace", timeout=35)
    if proc.returncode:
        raise ValueError((proc.stderr or proc.stdout or "Browser command failed").strip()[-1200:])
    return proc.stdout


class HerdrBrowser:
    def __init__(self):
        self.ids = {}
        self.snapshots = {}
        self.next_id = 1

    def list_tools(self):
        return TOOLS

    def tabs(self, env):
        current = {}
        for instance in nearby(env):
            for tab in instance["tabs"]:
                address = (instance["key"], str(tab["id"]))
                if address not in self.ids:
                    self.ids[address] = self.next_id
                    self.next_id += 1
                tab_id = self.ids[address]
                current[tab_id] = (address, {"tabId": tab_id, "title": tab["title"], "url": tab["url"]})
        self.snapshots = {i: v for i, v in self.snapshots.items() if i in current}
        self.ids = {address: i for address, i in self.ids.items() if i in current}
        return current

    def create(self, env, tabs, url):
        browsers = {address[0] for address, _ in tabs.values()}
        if len(browsers) == 1:
            run([BROWSER, "new-tab", "--browser", browsers.pop(), url], env)
        else:
            run([sys.executable, "-IB", START.with_name("yorha.py"), "show", url], env)
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            updated = self.tabs(env)
            added = updated.keys() - tabs.keys()
            if len(added) == 1:
                return result(updated[added.pop()][1])
            if added:
                break
            time.sleep(0.2)
        raise ValueError("Use tabs_context to identify the new tab.")

    def call(self, name, args):
        definition = DEFINITIONS.get(name)
        if not definition or not isinstance(args, dict) or set(args) - definition["properties"].keys():
            raise ValueError("Unknown browser tool or argument.")
        if any(key not in args for key in definition["required"]):
            raise ValueError("Required browser argument missing.")
        env = browser_env()
        tabs = self.tabs(env)
        if name in ("tabs_context", "tabs_context_mcp"):
            if not tabs and args.get("createIfEmpty") is True:
                self.create(env, tabs, str(START))
                tabs = self.tabs(env)
            return result({"tabs": [info for _, info in tabs.values()]})
        if name in ("tabs_create", "tabs_create_mcp"):
            return self.create(env, tabs, web_url(args["url"]) if "url" in args else str(START))
        tab_id = args["tabId"]
        if type(tab_id) is not int or tab_id not in tabs:
            raise ValueError("Choose a tabId from tabs_context in this session.")
        (key, actual_id), _ = tabs[tab_id]
        cmd = [BROWSER, "action", "--browser", key, "--tab", actual_id]
        if name == "navigate":
            self.snapshots.pop(tab_id, None)
            steps = ["open", web_url(args["url"])]
        elif name == "read_page":
            mode = args.get("filter", "all")
            if mode not in ("all", "interactive"):
                raise ValueError("Unsupported accessibility filter.")
            flags = ["-i"] if mode == "interactive" else []
            page = json.loads(run([*cmd, "--", "snapshot", "--json", *flags], env))["data"]
            self.snapshots[tab_id] = (page["origin"], page.get("refs", {}))
            return {"content": [{"type": "text", "text": page["snapshot"][:24000]}]}
        elif name == "get_page_text":
            steps = ["get", "text", "body"]
        elif name == "computer" and args["action"] == "screenshot":
            with tempfile.TemporaryDirectory() as directory:
                dest = Path(directory) / "viewport.png"
                run([*cmd, "--", "screenshot", str(dest)], env)
                data = dest.read_bytes()
                if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) > 8_000_000:
                    raise ValueError("Invalid or oversized screenshot.")
                return {"content": [{"type": "image", "mimeType": "image/png",
                                     "data": base64.b64encode(data).decode("ascii")}]}
        else:
            ref = args.get("ref", "")
            if not isinstance(ref, str) or not re.fullmatch(r"@?e[0-9]+", ref):
                raise ValueError("Use an element reference from the latest read_page.")
            origin, refs = self.snapshots.get(tab_id, (None, {}))
            element = refs.get(ref.lstrip("@"))
            if not element:
                raise ValueError("Take a fresh read_page snapshot before acting.")
            latest = json.loads(run([*cmd, "--", "snapshot", "--json"], env))["data"]
            role, label = element["role"], element["name"]
            matches = [e for e in latest.get("refs", {}).values()
                       if e.get("role") == role and e.get("name") == label]
            if origin != latest["origin"] or len(matches) != 1 or not label or label.startswith("-"):
                raise ValueError("The element changed or has no unique accessible name.")
            steps = ["find", "role", role]
            if name == "form_input" and isinstance(args["value"], str) and not args["value"].startswith("-"):
                steps.extend(["fill", args["value"]])
            elif name == "computer" and args.get("action") == "left_click":
                steps.append("click")
            else:
                raise ValueError("Unsupported browser action or field value.")
            steps.extend(["--name", label, "--exact"])
        text = run([*cmd, "--", *steps], env).strip()
        if len(text) > 24000:
            text = text[:24000] + "\n[Output truncated]"
        return {"content": [{"type": "text", "text": text or "Done"}]}


if __name__ == "__main__":
    serve(HerdrBrowser(), "herdr-browser")

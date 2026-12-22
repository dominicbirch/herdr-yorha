import contextlib
import os
from pathlib import Path
import selectors
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading

from account_mcp import ACCOUNT_TOOLS, TELEMETRY
from browser import BROWSER


def server_catalog():
    catalog = {}
    for app in ACCOUNT_TOOLS:
        client = "pup" if app == "datadog" else "codex"
        if shutil.which(client):
            source = "pup" if client == "pup" else "codex-apps"
            catalog[f"{source}/{app}"] = app
    if os.getenv("HC_TERMINAL_ID") and os.access(BROWSER, os.X_OK):
        catalog["herdr-browser"] = "browser"
    return catalog


def tool_names(app):
    names = [ACCOUNT_TOOLS[app]["name"]]
    if app == "datadog":
        names.extend(TELEMETRY)
    return ", ".join(names)


def choose_servers(requested, interactive):
    if not requested and not interactive:
        return {}
    catalog = server_catalog()
    if not requested:
        keys = sorted(catalog)
        if not keys:
            return {}
        print("Host MCP servers for this session. Selected tools run with host access.", file=sys.stderr)
        for i, key in enumerate(keys, 1):
            app = catalog[key]
            detail = "control the browser beside this tab" if app == "browser" else tool_names(app)
            print(f" {i:2}  {key}  ({detail})", file=sys.stderr)
        selection = input("Server numbers (comma separated, Enter for none): ").strip()
        if not selection:
            return {}
        indices = [int(value.strip()) for value in selection.split(",")]
        if any(i < 1 or i > len(keys) for i in indices):
            raise ValueError("Unknown server number.")
        requested = [keys[i - 1] for i in indices]
    missing = set(requested) - catalog.keys()
    if missing:
        raise ValueError("Unknown MCP selection: " + ", ".join(sorted(missing)))
    return {key: catalog[key] for key in requested}


@contextlib.contextmanager
def host_servers(selected):
    if not selected:
        yield {}, []
        return
    if not Path("/usr/bin/socat").is_file():
        raise ValueError("Selected host MCP servers require /usr/bin/socat.")
    with tempfile.TemporaryDirectory(prefix="yorha-mcp-") as tmp, contextlib.ExitStack() as stack:
        selector = stack.enter_context(selectors.DefaultSelector())
        children = []
        entries = {}
        env = {key: os.environ[key] for key in ("HOME", "PATH", "LANG", "USER", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME",
               "XDG_DATA_HOME", "DBUS_SESSION_BUS_ADDRESS", "XDG_STATE_HOME", "CODEX_HOME", "DD_SITE") if key in os.environ}
        for index, (key, app) in enumerate(selected.items()):
            if app == "browser":
                command = [sys.executable, "-IB", str(Path(__file__).with_name("browser_mcp.py"))]
                child_env = dict(env, HC_TERMINAL_ID=os.environ["HC_TERMINAL_ID"])
                if "HERDR_APP_HOME" in os.environ:
                    child_env["HERDR_APP_HOME"] = os.environ["HERDR_APP_HOME"]
                detail = "tab-scoped browser"
            else:
                command = [sys.executable, "-IB", str(Path(__file__).with_name("account_mcp.py")), app]
                child_env = env
                detail = tool_names(app)
            listener = stack.enter_context(socket.socket(socket.AF_UNIX))
            listener.bind(f"{tmp}/{index}")
            listener.listen()
            selector.register(listener, selectors.EVENT_READ, (command, child_env))
            alias = "host_" + app
            entries[alias] = {"command": "/usr/bin/socat", "args": ["STDIO", f"UNIX-CONNECT:/host-mcp/{index}"],
                              "exposure": "direct"}
            print(f"MCP · {key} · {alias} · {detail}", file=sys.stderr)

        stopped = threading.Event()

        def serve():
            while not stopped.is_set():
                for ready, _ in selector.select(0.2):
                    connection, _ = ready.fileobj.accept()
                    with connection:
                        try:
                            command, child_env = ready.data
                            process = subprocess.Popen(command, cwd=Path.home(), env=child_env, stdin=connection,
                                                       stdout=connection, start_new_session=True)
                            children.append(process)
                        except OSError as exc:
                            print(f"Selected MCP server could not start ({exc.strerror}).", file=sys.stderr)

        worker = threading.Thread(target=serve, daemon=True)
        worker.start()
        try:
            yield entries, ["--ro-bind", tmp, "/host-mcp"]
        finally:
            stopped.set()
            worker.join()
            for child in children:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)
                    child.wait()

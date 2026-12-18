import contextlib
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading

from knowledge import plugin, settings


def server_catalog():
    home = Path.home()
    codex = settings(home / ".codex/config.toml")
    claude = settings(home / ".claude.json")
    projects = claude.get("projects", {})
    project = next((projects[str(path)] for path in (Path.cwd(), *Path.cwd().parents) if str(path) in projects), {})
    disabled = {name.casefold() for name in project.get("disabledMcpServers", [])}
    sources = [("codex", codex.get("mcp_servers", {}), None),
               ("claude", {**claude.get("mcpServers", {}), **project.get("mcpServers", {})}, None)]
    installs = settings(home / ".claude/plugins/installed_plugins.json").get("plugins", {})
    enabled = settings(home / ".claude/settings.json").get("enabledPlugins", {})
    plugins = []
    for key, options in codex.get("plugins", {}).items():
        name, _, market = key.partition("@")
        if options.get("enabled") and (root := plugin(market, name)):
            plugins.append(("codex." + name, root, ".codex-plugin"))
    for key, entries in installs.items():
        if enabled.get(key):
            plugins.extend(("claude." + key.split("@")[0], Path(entry["installPath"]), ".claude-plugin")
                           for entry in entries if entry.get("scope") == "user")
    for source, root, metadata in plugins:
        manifest = settings(root / metadata / "plugin.json")
        config = manifest.get("mcpServers", "./.mcp.json")
        if isinstance(config, str):
            config = settings(root / config)
        if isinstance(config, dict):
            sources.append((source, config.get("mcpServers", config), root))
    catalog = {}
    for source, servers, root in sources:
        for name, server in servers.items():
            if not isinstance(server, dict) or server.get("enabled") is False or server.get("disabled"):
                continue
            if any(key in server for key in ("enabled_tools", "disabled_tools", "tools", "default_tools_approval_mode")):
                continue
            if source.startswith("claude"):
                native_name = f"plugin:{source[7:]}:{name}" if source.startswith("claude.") else name
                if native_name.casefold() in disabled:
                    continue
            key = source + "/" + name
            if re.fullmatch(r"[\w./-]+", key) and (server.get("command") or server.get("url")):
                catalog[key] = (server, root)
    for client, app in (("codex", "linear"), ("codex", "slack"), ("pup", "datadog")):
        if shutil.which(client):
            key = ("codex-apps" if client == "codex" else client) + "/" + app
            catalog[key] = ({"command": sys.executable, "args": ["-IB", str(Path(__file__).with_name("account_mcp.py")), app],
                             "env_vars": ["DBUS_SESSION_BUS_ADDRESS", "XDG_STATE_HOME", "CODEX_HOME", "DD_SITE"]}, None)
    return catalog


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
            print(f" {i:2}  {key}", file=sys.stderr)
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


def host_command(server, root):
    env = {key: os.environ[key] for key in ("HOME", "PATH", "LANG", "USER", "XDG_RUNTIME_DIR",
           "XDG_CONFIG_HOME", "XDG_DATA_HOME", *server.get("env_vars", [])) if key in os.environ}
    if root:
        env.update(CLAUDE_PLUGIN_ROOT=str(root), PLUGIN_ROOT=str(root))

    def expand(value):
        def variable(match):
            key, default = match.groups()
            result = env.get(key, os.environ.get(key, default))
            if result is None:
                raise ValueError(f"Missing environment variable {key} for selected MCP server.")
            return result
        return re.sub(r"\$\{([A-Za-z_][A-Za-z_0-9]*)(?::-([^}]*))?\}", variable, value)

    env.update({key: expand(value) for key, value in server.get("env", {}).items()})
    if "command" in server:
        args = [expand(arg) for arg in [server["command"], *server.get("args", [])]]
    else:
        url = expand(server["url"])
        if not url.startswith(("https://", "http://")):
            raise ValueError("Selected MCP server requires an HTTP endpoint.")
        proxy = shutil.which("mcp-remote")
        if not proxy:
            cache = Path.home() / ".npm/_npx"
            proxy = next((str(p.parent / "dist/proxy.js") for p in cache.glob("*/node_modules/mcp-remote/package.json")
                          if settings(p).get("version") == "0.1.38" and os.access(p.parent / "dist/proxy.js", os.X_OK)), None)
        if not proxy:
            raise ValueError("Install mcp-remote on PATH to use a remote MCP server.")
        args = [proxy]
        args.extend([url, "--silent"])
        if server.get("type") == "sse":
            args.extend(["--transport", "sse-only"])
        headers = {k: expand(v) for k, v in (server.get("http_headers") or server.get("headers", {})).items()}
        for key, variable in server.get("env_http_headers", {}).items():
            headers[key] = os.environ[variable]
        if token := server.get("bearer_token_env_var"):
            headers["Authorization"] = "Bearer " + os.environ[token]
        for index, (key, value) in enumerate(headers.items()):
            variable = "YORHA_HEADER_" + str(index)
            env[variable] = value
            args.extend(["--header", key + ": ${" + variable + "}"])
    return args, env, Path(expand(server["cwd"])) if server.get("cwd") else (root or Path.home())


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
        for index, (key, (server, root)) in enumerate(selected.items()):
            spec = host_command(server, root)
            listener = stack.enter_context(socket.socket(socket.AF_UNIX))
            listener.bind(f"{tmp}/{index}")
            listener.listen()
            selector.register(listener, selectors.EVENT_READ, spec)
            alias = f"host{index}_" + re.sub(r"[^a-z0-9]", "_", key.split("/")[-1].lower())[:24]
            entries[alias] = {"command": "/usr/bin/socat", "args": ["STDIO", f"UNIX-CONNECT:/host-mcp/{index}"],
                              "exposure": "direct"}
            print(f"MCP · {alias} → {key}", file=sys.stderr)

        stopped = threading.Event()

        def serve():
            while not stopped.is_set():
                for ready, _ in selector.select(0.2):
                    args, env, cwd = ready.data
                    connection, _ = ready.fileobj.accept()
                    with connection:
                        try:
                            process = subprocess.Popen(args, cwd=cwd, env=env, stdin=connection,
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

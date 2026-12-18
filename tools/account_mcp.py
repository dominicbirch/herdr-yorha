"""Session-scoped MCP access through installed account clients."""
import contextlib
import json
import subprocess
import sys
import tempfile


def schema(fields, required=()):
    return {"type": "object", "properties": fields, "required": list(required), "additionalProperties": False}


def tool(name, description, fields, required=()):
    return {"name": name, "description": description, "inputSchema": schema(fields, required)}


def result(value):
    return {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]}


class CodexApp:
    def __init__(self, app, stack):
        if app not in ("slack", "linear"):
            raise ValueError("Unsupported Codex app")
        self.app = app
        self.folder = stack.enter_context(tempfile.TemporaryDirectory())
        self.process = subprocess.Popen(["codex", "app-server", "--listen", "stdio://"], cwd=self.folder,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        text=True)
        stack.callback(self.close)
        self.sequence = 0
        self.request("initialize", {"clientInfo": {"name": "yorha", "version": "1"},
                                    "capabilities": {"experimentalApi": True}})
        self.send({"method": "initialized", "params": {}})
        self.thread = None
        self.tools = {}

    def close(self):
        self.process.terminate()
        try:
            self.process.wait(3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def send(self, message):
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()

    def request(self, method, params):
        self.sequence += 1
        self.send({"id": self.sequence, "method": method, "params": params})
        for line in self.process.stdout:
            reply = json.loads(line)
            if "method" in reply:
                if "id" in reply:
                    self.send({"id": reply["id"], "error": {"code": -32601,
                               "message": "This host cannot answer interactive approval requests."}})
                continue
            if reply.get("id") == self.sequence:
                if "error" in reply:
                    raise ValueError(f"Codex {method} failed: {reply['error'].get('message', 'unknown error')}")
                return reply["result"]
        raise ValueError("Codex app server disconnected.")

    def list_tools(self):
        page = self.request("mcpServerStatus/list", {"serverName": "codex_apps", "detail": "toolsAndAuthOnly"})
        prefix = self.app + "."
        self.tools = {name.removeprefix(prefix): entry for server in page["data"] if server["name"] == "codex_apps"
                      for name, entry in server["tools"].items() if name.startswith(prefix)}
        if not self.tools:
            raise ValueError(f"Connect the {self.app} app in Codex and reopen the session.")
        names = ", ".join(sorted(self.tools))
        return [tool("find", f"Find {self.app} tools or get an exact tool's input schema. Available: {names}",
                     {"query": {"type": "string"}}, ["query"]),
                tool("call", f"Call a selected {self.app} tool. Use find to check its exact input schema.",
                     {"name": {"type": "string"}, "arguments": {"type": "object"}}, ["name", "arguments"])]

    def call(self, name, args):
        if name == "find":
            query = args["query"].lower()
            if query in self.tools:
                entry = self.tools[query]
                return result({k: entry[k] for k in ("name", "description", "inputSchema") if k in entry})
            return result([key for key, value in sorted(self.tools.items())
                           if query in key.lower() or query in value.get("description", "").lower()])
        if name != "call" or args["name"] not in self.tools or not isinstance(args["arguments"], dict):
            raise ValueError("Choose a tool from this session's selected app.")
        if self.thread is None:
            self.thread = self.request("thread/start", {"cwd": self.folder, "ephemeral": True, "sandbox": "read-only",
                                                        "approvalPolicy": "never"})["thread"]["id"]
        response = self.request("mcpServer/tool/call", {"server": "codex_apps", "threadId": self.thread,
                            "tool": self.app + "." + args["name"], "arguments": args["arguments"]})
        return {key: value for key, value in response.items() if value is not None}


class Datadog:
    def list_tools(self):
        return [tool("list_monitors", "List up to 20 Datadog monitors, optionally filtered by name.",
                     {"name": {"type": "string"}}),
                tool("search_logs", "Find up to ten matching Datadog logs from the past hour.",
                     {"query": {"type": "string"}}, ["query"])]

    def call(self, name, args):
        if name == "list_monitors":
            command = ["monitors", "list", "--limit", "20"]
            if args.get("name"):
                command.append("--name=" + args["name"])
        elif name == "search_logs":
            command = ["logs", "search", "--limit", "10", "--from", "1h", "--query=" + args["query"]]
        else:
            raise ValueError("Unknown Datadog tool")
        response = subprocess.run(["pup", "--read-only", "--no-agent", "--no-envelope", "--output", "json",
                                   *command], capture_output=True, timeout=45)
        if response.returncode:
            raise ValueError("Datadog request failed. Check pup auth status and query permissions on the host.")
        if not response.stdout.strip() and name == "list_monitors" and response.stderr.strip() == b"No monitors found matching the specified criteria.":
            return result([])
        return result(json.loads(response.stdout))


def serve(backend):
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        response = {"jsonrpc": "2.0", "id": request["id"]}
        try:
            method = request.get("method")
            if method == "initialize":
                value = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                         "serverInfo": {"name": "yorha-account", "version": "1"}}
            elif method == "tools/list":
                value = {"tools": backend.list_tools()}
            elif method == "tools/call":
                params = request["params"]
                value = backend.call(params["name"], params.get("arguments", {}))
            elif method == "ping":
                value = {}
            else:
                response["error"] = {"code": -32601, "message": "Unknown method"}
            if "error" not in response:
                response["result"] = value
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
            response["error"] = {"code": -32000, "message": str(exc)}
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    with contextlib.ExitStack() as stack:
        serve(Datadog() if sys.argv[1] == "datadog" else CodexApp(sys.argv[1], stack))

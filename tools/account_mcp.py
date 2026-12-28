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


LINEAR_QUERY_LENGTH = 200
ACCOUNT_TOOLS = {
    "linear": tool("list_issues", "List Linear issues, optionally filtered by a search query.",
                   {"query": {"type": "string", "maxLength": LINEAR_QUERY_LENGTH},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 20}}),
    "slack": tool("search_channels", "Search Slack channels by keyword.",
                  {"keywords": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                   "limit": {"type": "integer", "minimum": 1, "maximum": 20}}, ["keywords"]),
    "datadog": tool("list_monitors", "List up to 20 Datadog monitors, optionally filtered by name.",
                    {"name": {"type": "string"}}),
}


class CodexApp:
    def __init__(self, app, stack):
        if app not in ("slack", "linear"):
            raise ValueError("Unsupported Codex app")
        self.app = app
        self.stack = stack
        self.thread = None

    def connect(self):
        self.folder = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.process = subprocess.Popen(["codex", "app-server", "--listen", "stdio://"], cwd=self.folder,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        text=True)
        self.stack.callback(self.close)
        self.sequence = 0
        self.request("initialize", {"clientInfo": {"name": "yorha", "version": "1"},
                                    "capabilities": {"experimentalApi": True}})
        self.send({"method": "initialized", "params": {}})
        self.thread = self.request("thread/start", {"cwd": self.folder, "ephemeral": True, "sandbox": "read-only",
                                                    "approvalPolicy": "never"})["thread"]["id"]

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
        return [ACCOUNT_TOOLS[self.app]]

    def call(self, name, args):
        definition = ACCOUNT_TOOLS[self.app]
        if name != definition["name"] or not isinstance(args, dict):
            raise ValueError("Unknown tool for the selected app.")
        if set(args) - definition["inputSchema"]["properties"].keys():
            raise ValueError("Unknown tool argument.")
        limit = args.get("limit", 10)
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("Choose a limit between 1 and 20.")
        query = args.get("query", "")
        if not isinstance(query, str) or len(query) > LINEAR_QUERY_LENGTH:
            raise ValueError(f"Supply a query of at most {LINEAR_QUERY_LENGTH} characters.")
        if self.thread is None:
            self.connect()
        if self.app == "linear":
            return self.linear_issues(query.strip(), limit)
        return self.call_app("slack.slack_search_channels", {**args, "limit": limit})

    def call_app(self, upstream, args):
        response = self.request("mcpServer/tool/call", {"server": "codex_apps", "threadId": self.thread,
                                "tool": upstream, "arguments": args})
        return {key: value for key, value in response.items() if value is not None}

    def linear_issues(self, query, limit):
        if query:
            upstream, args = "linear.SearchEntities", {"queries": [query], "entityType": "Issue"}
        else:
            upstream, args = "linear.ListIssues", {"view": {"type": "All"}, "orderBy": "updatedAt", "limit": limit}
        response = self.call_app(upstream, {**args, **self.account_choice(upstream)})
        if needs_reconnection(response):
            raise ValueError("Reconnect Linear in ChatGPT, then try again.")
        return first_issues(response, limit) if query else response

    def account_choice(self, upstream):
        servers = self.request("mcpServerStatus/list", {"serverName": "codex_apps", "threadId": self.thread,
                                                        "detail": "toolsAndAuthOnly"})["data"]
        tools = next((server["tools"] for server in servers if server["name"] == "codex_apps"), {})
        if upstream not in tools:
            raise ValueError("Linear isn't available in Codex, or its tools were renamed.")
        choice = tools[upstream]["inputSchema"]["properties"].get("link_id")
        listed = tools[upstream].get("_meta", {}).get("link_accounts")
        if listed is None and choice:
            accounts = choice["description"]
            listed, _ = json.JSONDecoder().raw_decode(accounts[accounts.index("["):])
        if listed is not None and len(listed) != 1:
            raise ValueError(f"Codex has {len(listed)} Linear connections. Keep only the one to search in ChatGPT, then try again.")
        return {"link_id": listed[0]["link_id"]} if choice else {}


TELEMETRY = {"search_logs": ("logs", "search"), "search_spans": ("traces", "search"),
             "query_metrics": ("metrics", "query")}


def needs_reconnection(response):
    apps = response.get("_meta", {}).get("_codex_apps") or {}
    failure = apps.get("connector_auth_failure") or {}
    return bool(failure.get("is_auth_failure"))


def first_issues(response, limit):
    if response.get("isError"):
        return response
    found = response.get("structuredContent")
    if not found:
        raise ValueError("Linear's results couldn't be limited to issues. Try again without a query.")
    # Linear resolves an exact project or initiative identifier even when asked for issues.
    issues = [entity for entity in found["results"] if entity["type"] == "Issue"]
    found = {**found, "results": issues[:limit]}
    # Linear's own text still describes every result, so replace it.
    return {**response, "content": [{"type": "text", "text": json.dumps(found, ensure_ascii=False)}], "structuredContent": found}


class Datadog:
    def list_tools(self):
        fields = {"query": {"type": "string", "minLength": 1, "maxLength": 500},
                  "minutes": {"type": "integer", "minimum": 1, "maximum": 1440}}
        return [ACCOUNT_TOOLS["datadog"], *(
            tool(name, f"Query Datadog {group} over a recent time window (default 15 minutes).",
                 fields, ["query"]) for name, (group, _) in TELEMETRY.items())]

    def call(self, name, args):
        if not isinstance(args, dict):
            raise ValueError("Expected a Datadog tool argument object.")
        if name == "list_monitors" and not set(args) - {"name"}:
            command = ["monitors", "list", "--limit", "20"]
            if args.get("name"):
                command.append("--name=" + args["name"])
        elif name in TELEMETRY and not set(args) - {"query", "minutes"}:
            query = args.get("query")
            minutes = args.get("minutes", 15)
            if not isinstance(query, str) or not 1 <= len(query.strip()) <= 500:
                raise ValueError("Supply a Datadog query of at most 500 characters.")
            if type(minutes) is not int or not 1 <= minutes <= 1440:
                raise ValueError("Choose a window from 1 to 1440 minutes.")
            command = [*TELEMETRY[name], "--query=" + query, f"--from={minutes}m", "--to=now"]
            if name != "query_metrics":
                command.append("--limit=8")
        else:
            raise ValueError("Unknown Datadog tool or argument.")
        response = subprocess.run(["pup", "--read-only", "--no-agent", "--no-envelope", "--output", "json",
                                   *command], capture_output=True, timeout=45)
        if response.returncode:
            raise ValueError("Datadog request failed. Check pup auth status and query permissions on the host.")
        if not response.stdout.strip() and name == "list_monitors" and response.stderr.strip() == b"No monitors found matching the specified criteria.":
            return result([])
        payload = json.loads(response.stdout)
        if name in TELEMETRY and len(response.stdout) > 8000:
            return result({"excerpt": json.dumps(payload, ensure_ascii=False)[:7200], "truncated": True})
        return result(payload)


def serve(backend, name="yorha-account"):
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        response = {"jsonrpc": "2.0", "id": request["id"]}
        try:
            method = request.get("method")
            if method == "initialize":
                value = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                         "serverInfo": {"name": name, "version": "1"}}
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

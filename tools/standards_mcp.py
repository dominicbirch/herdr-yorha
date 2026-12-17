import json
from pathlib import Path
import re
import subprocess
import sys

PLUGIN = Path("/guides/coding-standards")
WORKSPACE = Path("/workspace")

TOOLS = [
    {"name": "rule", "description": "Read one coding standard by ID, e.g. CS-1.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}},
                     "required": ["id"], "additionalProperties": False}},
    {"name": "comments", "description": "Scan a project source file for prose comments and protected directives.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}},
                     "required": ["path"], "additionalProperties": False}},
]


def rule(identifier):
    text = (PLUGIN / "STANDARDS.md").read_text()
    for section in re.split(r"(?m)^#{2,3} ", text):
        if section.startswith(identifier + " ") and re.fullmatch(r"CS-[0-9]+", identifier):
            return section.strip()
    raise ValueError("Unknown standard. Use an ID such as CS-1.")


def comments(name):
    path = (WORKSPACE / name).resolve(strict=True)
    if not path.is_relative_to(WORKSPACE) or not path.is_file() or path.stat().st_size > 512_000:
        raise ValueError("Choose one project file up to 512 KB.")
    result = subprocess.run(
        [sys.executable, "-IB", PLUGIN / "scripts/comment_lines.py", "--files", path.relative_to(WORKSPACE)],
        cwd=WORKSPACE, text=True, capture_output=True, timeout=10, check=True)
    return result.stdout[:4000] + ("\nOutput truncated." if len(result.stdout) > 4000 else "")


def respond(request):
    method = request.get("method")
    params = request.get("params", {})
    if method == "initialize":
        return {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                "serverInfo": {"name": "standards", "version": "1.0.0"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "ping":
        return {}
    if method == "tools/call":
        try:
            args = params["arguments"]
            if params["name"] == "rule":
                text = rule(args["id"])
            elif params["name"] == "comments":
                text = comments(args["path"])
            else:
                raise ValueError("Unknown tool.")
        except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            return {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
        return {"content": [{"type": "text", "text": text}]}


if __name__ == "__main__":
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        reply = {"jsonrpc": "2.0", "id": request["id"]}
        result = respond(request)
        if result is None:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        else:
            reply["result"] = result
        print(json.dumps(reply), flush=True)

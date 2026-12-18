import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import host_mcp


class HostMcpTest(unittest.TestCase):
    def test_picker_is_session_scoped_and_ignores_disabled_servers(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=home))
        (home / ".codex").mkdir()
        (home / ".codex/config.toml").write_text(
            '[mcp_servers.same]\ncommand="a"\n[mcp_servers.off]\ncommand="b"\nenabled=false\n'
            '[mcp_servers.filtered]\ncommand="c"\ndisabled_tools=["private"]\n')
        (home / ".claude.json").write_text(json.dumps({
            "mcpServers": {"same": {"command": "d"}, "off": {"command": "e"}},
            "projects": {str(Path.cwd()): {"disabledMcpServers": ["off"]}}}))
        self.enterContext(patch("shutil.which", return_value=None))
        self.assertEqual(set(host_mcp.server_catalog()), {"codex/same", "claude/same"})
        with patch("builtins.input", return_value="2"):
            self.assertEqual(list(host_mcp.choose_servers([], True)), ["codex/same"])
        self.assertEqual(host_mcp.choose_servers([], False), {})
        self.assertEqual(list(host_mcp.choose_servers(["claude/same"], False)), ["claude/same"])
        with self.assertRaises(ValueError):
            host_mcp.choose_servers(["same"], False)

    def test_only_selected_endpoint_crosses_socket_and_is_removed_on_exit(self):
        script = "import os,sys; print(os.environ['RESULT'] + sys.stdin.readline().strip(), flush=True)"
        server = {"command": sys.executable, "args": ["-I", "-c", script], "env": {"RESULT": "ack:"}}
        with host_mcp.host_servers({"codex/example": (server, None)}) as (entries, mounts):
            self.assertEqual(list(entries), ["host0_example"])
            endpoint = Path(mounts[1]) / "0"
            self.assertEqual(list(endpoint.parent.iterdir()), [endpoint])
            self.assertNotIn("RESULT", json.dumps(entries))
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(3)
                client.connect(str(endpoint))
                client.sendall(b"ping\n")
                self.assertEqual(client.recv(100), b"ack:ping\n")
        self.assertFalse(endpoint.exists())

    def test_http_credentials_stay_out_of_argv(self):
        with patch.dict(os.environ, YORHA_TOKEN="fixture-secret"), patch("shutil.which", return_value="/proxy"):
            args, env, _ = host_mcp.host_command({"url": "https://example.org/mcp",
                                                  "bearer_token_env_var": "YORHA_TOKEN"}, None)
        self.assertNotIn("fixture-secret", str(args))
        self.assertIn("Bearer fixture-secret", env.values())

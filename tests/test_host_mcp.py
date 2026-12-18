import json
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import host_mcp


class HostMcpTest(unittest.TestCase):
    def test_picker_only_offers_supported_account_clients(self):
        with patch("shutil.which", return_value="/bin/client"):
            self.assertEqual(set(host_mcp.server_catalog()), {"codex-apps/linear", "codex-apps/slack", "pup/datadog"})
            with patch("builtins.input", return_value="1"):
                self.assertEqual(host_mcp.choose_servers([], True), {"codex-apps/linear": "linear"})
            with self.assertRaises(ValueError):
                host_mcp.choose_servers(["claude.linear/linear"], False)
        with patch("shutil.which", return_value=None):
            self.assertEqual(host_mcp.server_catalog(), {})
        self.assertEqual(host_mcp.choose_servers([], False), {})

    def test_linear_socket_lists_native_tool_without_an_account_connection(self):
        with host_mcp.host_servers({"codex-apps/linear": "linear"}) as (entries, mounts):
            self.assertEqual(list(entries), ["host_linear"])
            endpoint = Path(mounts[1]) / "0"
            self.assertEqual(list(endpoint.parent.iterdir()), [endpoint])
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(3)
                client.connect(str(endpoint))
                with client.makefile("rwb", buffering=0) as stream:
                    stream.write(b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n')
                    tools = json.loads(stream.readline())["result"]["tools"]
                    self.assertEqual([t["name"] for t in tools], ["list_issues"])
        self.assertFalse(endpoint.exists())

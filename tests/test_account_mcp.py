from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from account_mcp import CodexApp, Datadog


class AccountMcpTest(unittest.TestCase):
    def test_tools_are_scoped_to_one_selected_app_and_schema_is_loaded_on_demand(self):
        app = CodexApp.__new__(CodexApp)
        app.app, app.thread, app.folder = "slack", None, "/tmp"
        entries = {"slack.search": {"inputSchema": {"type": "object"}, "description": "Find messages"},
                   "linear.edit": {"inputSchema": {"type": "object"}}}
        app.request = Mock(side_effect=[{"data": [{"name": "codex_apps", "tools": entries}]},
                                        {"thread": {"id": "test"}}, {"content": [], "structuredContent": None, "isError": None}])
        self.assertEqual([t["name"] for t in app.list_tools()], ["find", "call"])
        self.assertIn("inputSchema", app.call("find", {"query": "search"})["content"][0]["text"])
        with self.assertRaises(ValueError):
            app.call("call", {"name": "linear.edit", "arguments": {}})
        self.assertEqual(app.call("call", {"name": "search", "arguments": {"query": "fixture"}}), {"content": []})
        app.request.assert_called_with("mcpServer/tool/call", {"server": "codex_apps", "threadId": "test",
                                       "tool": "slack.search", "arguments": {"query": "fixture"}})

    def test_datadog_filters_cannot_change_the_cli_operation(self):
        with patch("subprocess.run", return_value=Mock(returncode=0, stdout=b"[]")) as run:
            Datadog().call("list_monitors", {"name": "--site=elsewhere"})
            args = run.call_args.args[0]
            self.assertIn("--read-only", args)
            self.assertEqual(args[-1], "--name=--site=elsewhere")
            run.return_value = Mock(returncode=0, stdout=b"", stderr=b"No monitors found matching the specified criteria.\n")
            self.assertEqual(Datadog().call("list_monitors", {})["content"][0]["text"], "[]")
            with self.assertRaises(ValueError):
                Datadog().call("api", {})

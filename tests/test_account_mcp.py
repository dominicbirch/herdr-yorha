from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from account_mcp import CodexApp, Datadog


class AccountMcpTest(unittest.TestCase):
    def test_only_verified_native_tools_are_listed_and_callable(self):
        for app_name, native, upstream in (("linear", "list_issues", "linear.list_issues"),
                                           ("slack", "search_channels", "slack.slack_search_channels")):
            with self.subTest(app=app_name), patch("subprocess.Popen") as start:
                app = CodexApp(app_name, None)
                self.assertEqual([t["name"] for t in app.list_tools()], [native])
                with self.assertRaises(ValueError):
                    app.call("call", {"name": "save_issue"})
                start.assert_not_called()
                app.thread = "test"
                app.request = Mock(return_value={"content": [], "structuredContent": None, "isError": None})
                args = {"query": "fixture"} if app_name == "linear" else {"keywords": ["fixture"]}
                self.assertEqual(app.call(native, args), {"content": []})
                app.request.assert_called_once_with("mcpServer/tool/call", {"server": "codex_apps", "threadId": "test",
                                                    "tool": upstream, "arguments": {**args, "limit": 10}})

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

    def test_datadog_telemetry_has_bounded_windows_and_fixed_read_operations(self):
        backend = Datadog()
        self.assertEqual({t["name"] for t in backend.list_tools()},
                         {"list_monitors", "search_logs", "search_spans", "query_metrics"})
        with patch("subprocess.run", return_value=Mock(returncode=0, stdout=b"[]")) as run:
            for name in ("search_logs", "search_spans", "query_metrics"):
                backend.call(name, {"query": "--org=other", "minutes": 30})
                argv = run.call_args.args[0]
                self.assertIn("--query=--org=other", argv)
                self.assertIn("--from=30m", argv)
                with self.assertRaises(ValueError):
                    backend.call(name, {"query": "*", "minutes": 1441})

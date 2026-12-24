import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from account_mcp import CodexApp, Datadog


class AccountMcpTest(unittest.TestCase):
    def test_only_verified_native_tools_are_listed_and_callable(self):
        for app_name, native in (("linear", "list_issues"), ("slack", "search_channels")):
            with self.subTest(app=app_name), patch("subprocess.Popen") as start:
                app = CodexApp(app_name, None)
                self.assertEqual([t["name"] for t in app.list_tools()], [native])
                with self.assertRaises(ValueError):
                    app.call("call", {"name": "save_issue"})
                start.assert_not_called()

    def test_slack_search_returns_only_populated_fields(self):
        app = CodexApp("slack", None)
        app.thread = "test"
        app.request = Mock(return_value={"content": [], "structuredContent": None, "isError": None})
        self.assertEqual(app.call("search_channels", {"keywords": ["fixture"]}), {"content": []})
        app.request.assert_called_once_with("mcpServer/tool/call", {
            "server": "codex_apps", "threadId": "test", "tool": "slack.slack_search_channels",
            "arguments": {"keywords": ["fixture"], "limit": 10}})

    def linear(self, *links, expired=()):
        found = {"results": [{"identifier": f"PLAT-{n}"} for n in range(5)]}
        accounts = "Choose an account.\n" + json.dumps([{"link_id": link} for link in links]) + "\n"
        properties = {"link_id": {"type": "string", "description": accounts}} if links else {}
        tools = {name: {"inputSchema": {"properties": properties}} for name in ("linear.SearchEntities", "linear.ListIssues")}
        app = CodexApp("linear", None)
        app.thread = "test"
        self.calls = []

        def request(method, params):
            if method == "mcpServerStatus/list":
                return {"data": [{"name": "other", "tools": {}}, {"name": "codex_apps", "tools": tools}]}
            self.calls.append((params["tool"], params["arguments"]))
            if params["arguments"].get("link_id") in expired:
                return {"content": [{"type": "text", "text": "Reconnect the app."}], "isError": True,
                        "_meta": {"_codex_apps": {"connector_auth_failure": {"is_auth_failure": True}}}}
            return {"content": [{"type": "text", "text": json.dumps(found)}], "structuredContent": found, "isError": False}

        app.request = request
        return app

    def test_linear_search_uses_the_first_signed_in_account_and_keeps_the_limit(self):
        reply = self.linear("link_old", "link_new", expired=["link_old"]).call("list_issues", {"query": "fixture", "limit": 2})
        search = {"queries": ["fixture"], "entityType": "Issue"}
        self.assertEqual(self.calls, [("linear.SearchEntities", {**search, "link_id": "link_old"}),
                                      ("linear.SearchEntities", {**search, "link_id": "link_new"})])
        self.assertEqual(len(json.loads(reply["content"][0]["text"])["results"]), 2)
        self.assertEqual(len(reply["structuredContent"]["results"]), 2)

    def test_linear_lists_recent_issues_without_a_query_or_an_account_choice(self):
        self.linear().call("list_issues", {})
        self.assertEqual(self.calls, [("linear.ListIssues", {"view": {"type": "All"}, "orderBy": "updatedAt", "limit": 10})])

    def test_expired_linear_accounts_ask_for_a_reconnection(self):
        with self.assertRaisesRegex(ValueError, "Reconnect Linear in ChatGPT"):
            self.linear("link_old", expired=["link_old"]).call("list_issues", {"query": "fixture"})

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

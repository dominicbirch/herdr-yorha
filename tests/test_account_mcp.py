import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from account_mcp import CodexApp, Datadog, needs_reconnection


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

    def linear(self, *links, expired=False, structured=True, account_metadata=False, selectable=True):
        found = {"results": [{"identifier": "P-PLAT-1", "type": "Project"},
                             *({"identifier": f"PLAT-{n}", "type": "Issue"} for n in range(5))]}
        accounts = "Choose an account.\n" + json.dumps([{"link_id": link} for link in links]) + "\n"
        properties = {"link_id": {"type": "string", "description": accounts}} if links else {}
        definition = {"inputSchema": {"properties": properties}}
        if account_metadata:
            properties = {"link_id": {"type": "string"}} if selectable else {}
            definition["inputSchema"]["properties"] = properties
            definition["_meta"] = {"link_accounts": [{"link_id": link} for link in links]}
        tools = {name: definition for name in ("linear.SearchEntities", "linear.ListIssues")}
        app = CodexApp("linear", None)
        app.thread = "test"
        self.calls = []

        def request(method, params):
            if method == "mcpServerStatus/list":
                self.assertEqual(params, {"serverName": "codex_apps", "threadId": "test", "detail": "toolsAndAuthOnly"})
                return {"data": [{"name": "codex_apps", "tools": tools}]}
            self.calls.append((params["tool"], params["arguments"]))
            if expired:
                return {"content": [{"type": "text", "text": "Reconnect the app."}], "isError": True,
                        "_meta": {"_codex_apps": {"connector_auth_failure": {"is_auth_failure": True}}}}
            return {"content": [{"type": "text", "text": "Found P-PLAT-1 and 5 issues"}], "structuredContent": found if structured else None, "isError": False}

        app.request = request
        return app

    def test_linear_search_returns_only_issues_up_to_the_limit(self):
        reply = self.linear("link").call("list_issues", {"query": "P-PLAT-1", "limit": 2})
        self.assertEqual(self.calls, [("linear.SearchEntities", {"queries": ["P-PLAT-1"], "entityType": "Issue", "link_id": "link"})])
        for found in (json.loads(reply["content"][0]["text"]), reply["structuredContent"]):
            self.assertEqual([issue["identifier"] for issue in found["results"]], ["PLAT-0", "PLAT-1"])

    def test_linear_lists_recent_issues_without_a_query_or_an_account_choice(self):
        self.linear().call("list_issues", {})
        self.assertEqual(self.calls, [("linear.ListIssues", {"view": {"type": "All"}, "orderBy": "updatedAt", "limit": 10})])

    def test_linear_query_is_not_sent_when_the_account_is_ambiguous(self):
        with self.assertRaisesRegex(ValueError, "2 Linear connections"):
            self.linear("work", "personal").call("list_issues", {"query": "fixture"})
        self.assertEqual(self.calls, [])

    def test_linear_accounts_are_read_from_the_tool_metadata_when_present(self):
        self.linear("link", account_metadata=True).call("list_issues", {"query": "fixture"})
        self.assertEqual(self.calls[0][1]["link_id"], "link")
        with self.assertRaisesRegex(ValueError, "2 Linear connections"):
            self.linear("work", "personal", account_metadata=True).call("list_issues", {"query": "fixture"})

    def test_several_linear_accounts_are_ambiguous_even_when_none_can_be_chosen(self):
        app = self.linear("work", "personal", account_metadata=True, selectable=False)
        with self.assertRaisesRegex(ValueError, "2 Linear connections"):
            app.call("list_issues", {"query": "fixture"})
        self.linear("work", account_metadata=True, selectable=False).call("list_issues", {"query": "fixture"})
        self.assertNotIn("link_id", self.calls[0][1])

    def test_blank_linear_query_lists_recent_issues(self):
        self.linear("link").call("list_issues", {"query": "  "})
        self.assertEqual(self.calls[0][0], "linear.ListIssues")

    def test_linear_search_is_refused_when_its_results_cannot_be_filtered(self):
        with self.assertRaisesRegex(ValueError, "couldn't be limited to issues"):
            self.linear("link", structured=False).call("list_issues", {"query": "fixture"})

    def test_linear_rejects_queries_its_search_does_not_accept(self):
        for query in (False, 7, "x" * 201):
            with self.subTest(query=query), self.assertRaisesRegex(ValueError, "at most 200 characters"):
                self.linear("link").call("list_issues", {"query": query})
            self.assertEqual(self.calls, [])

    def test_empty_authentication_metadata_is_not_a_failure(self):
        for metadata in ({}, {"_codex_apps": None}, {"_codex_apps": {"connector_auth_failure": None}}):
            self.assertFalse(needs_reconnection({"_meta": metadata}))

    def test_expired_linear_account_asks_for_a_reconnection(self):
        with self.assertRaisesRegex(ValueError, "Reconnect Linear in ChatGPT"):
            self.linear("link", expired=True).call("list_issues", {"query": "fixture"})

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

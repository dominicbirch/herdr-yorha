import importlib.util
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import call, patch

spec = importlib.util.spec_from_file_location("source", Path(__file__).parents[1] / "mods/yorha/source.py")
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)


def connection(nodes, after=None):
    return {"nodes": nodes, "pageInfo": {"hasNextPage": bool(after), "endCursor": after}}


def workflow(**changes):
    states = [
        dict(id="done", type="completed", position=1),
        dict(id="review", type="started", position=8),
        dict(id="progress", type="started", position=2),
        dict(id="duplicate", type="duplicate", position=0),
    ]
    issue = dict(id="issue", archivedAt=None, assignee={"id": "me"}, state={"id": "progress"},
                 team=dict(id="team", states=connection(states)))
    return {"viewer": {"id": "me"}, "issue": issue | changes}


class LinearTest(unittest.TestCase):
    def test_workflow_is_in_team_order_across_pages(self):
        first, second = workflow(), workflow()
        first["issue"]["team"]["states"] = connection([dict(id="todo", type="unstarted", position=123)], "next")
        with patch.object(source, "linear_request", side_effect=[first, second]) as request:
            states = source.issue_states("issue", "team", "progress")
        self.assertEqual([s["id"] for s in states], ["todo", "progress", "review", "done"])
        self.assertEqual(request.call_args_list[-1], call(source.WORKFLOW_QUERY, id="issue", after="next"))

    def test_stale_or_invalid_changes_never_send_a_mutation(self):
        for data in (workflow(archivedAt="now"), workflow(id="wrong"), workflow(assignee=None),
                     workflow(assignee={"id": "other"}), workflow(state={"id": "review"}),
                     workflow(team={"id": "another"}), workflow() | {"issue": None}):
            with patch.object(source, "linear_request", return_value=data) as request, self.assertRaises(ValueError):
                source.change_status("issue", "team", "progress", "done")
            request.assert_called_once_with(source.WORKFLOW_QUERY, id="issue", after=None)
        for target in ("not-this-team", "progress", "duplicate"):
            with patch.object(source, "linear_request", return_value=workflow()) as request, self.assertRaises(ValueError):
                source.change_status("issue", "team", "progress", target)
            self.assertEqual(request.call_count, 1)

    def test_only_the_selected_state_is_written_and_checked(self):
        state = {"id": "review", "name": "In Review", "type": "started", "color": "#ccddee"}
        result = {"issueUpdate": {"success": True, "issue": {"id": "issue", "state": state}}}
        with patch.object(source, "linear_request", side_effect=[workflow(), result]) as request:
            self.assertEqual(source.change_status("issue", "team", "progress", "review"), state)
        self.assertEqual(request.call_args_list, [
            call(source.WORKFLOW_QUERY, id="issue", after=None),
            call(source.CHANGE_STATUS, id="issue", state="review"),
        ])
        self.assertIn("input: {stateId: $state}", source.CHANGE_STATUS)

    def test_uncertain_or_failed_reply_is_never_replayed(self):
        for result in (OSError(), ValueError(), None, {"success": False},
                       {"success": True, "issue": {"id": "issue", "state": {"id": "old"}}},
                       {"success": True, "issue": {"id": "other", "state": {"id": "review"}}}):
            reply = result if isinstance(result, Exception) else {"issueUpdate": result}
            with (patch.object(source, "linear_request", side_effect=[workflow(), reply]) as request,
                  self.assertRaisesRegex(ValueError, "Could not confirm")):
                source.change_status("issue", "team", "progress", "review")
            self.assertEqual(request.call_count, 2)

    def test_issue_detail_includes_labels_description_and_older_comment_cursor(self):
        comment = {"body": "An update", "parent": {"id": "earlier"}, "user": {"displayName": "Alex"}}
        data = dict(description="**Goal**", comments=connection([comment], "older"))
        pages = [workflow(**data, labels=connection([{"name": "Frontend"}], "more")),
                 workflow(**data, labels=connection([{"name": "UI"}]))]
        with patch.object(source, "linear_request", side_effect=pages) as request:
            detail = source.issue_detail("issue", "start")
        self.assertEqual(detail, dict(description="**Goal**", comments=[comment], older="older",
                                      labels=[{"name": "Frontend"}, {"name": "UI"}]))
        self.assertEqual(request.call_args_list[-1],
                         call(source.DETAIL_QUERY, id="issue", comments="start", labels="more"))

    def test_empty_detail_and_reassignment(self):
        data = workflow(description=None, comments=connection([]), labels=connection([]))
        with patch.object(source, "linear_request", return_value=data):
            self.assertEqual(source.issue_detail("issue"), dict(description=None, comments=[], older=None, labels=[]))
            data["issue"]["assignee"] = None
            with self.assertRaises(ValueError):
                source.issue_detail("issue")

    def test_graphql_errors_discard_partial_data_and_private_messages(self):
        stream = io.BytesIO(json.dumps({"errors": [{"message": "private"}], "data": workflow()}).encode())
        with (patch.dict(os.environ, LINEAR_API_KEY="placeholder"),
              patch.object(source.urllib.request, "urlopen", return_value=stream),
              self.assertRaisesRegex(ValueError, "Check your access") as error):
            source.issue_states("issue", "team", "progress")
        self.assertNotIn("private", str(error.exception))

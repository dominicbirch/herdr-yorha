import contextlib
import io
import json
import os
import subprocess
import unittest
from unittest.mock import patch
from uuid import uuid4

from tools import oncall


def page(responder, status="triggered", **attributes):
    return {"id": str(uuid4()), "attributes": dict(status=status, **attributes),
            "relationships": {"responders": {"data": [{"type": "users", "id": responder}]}}}


class PageWatch(unittest.TestCase):
    def setUp(self):
        self.user = str(uuid4())
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_responder_rejects_an_ambiguous_name(self):
        result = {"data": [{"id": str(uuid4()), "attributes": {"name": "Jo Doe", "status": "Active"}}
                           for _ in range(2)], "meta": {"page": {"total_filtered_count": 2}}}
        with (patch.dict(os.environ, YORHA_DD_USER_ID=""),
              patch.object(subprocess, "check_output", return_value="jo  doe\n"),
              patch.object(oncall, "pup", return_value=result), self.assertRaises(ValueError)):
            oncall.responder()

    def test_scan_includes_already_open_pages_and_filters_across_pages(self):
        active = page(self.user)
        ack = page(self.user, "acknowledged")
        first = [active, page(self.user, "resolved"), page(self.user, closed_at="yesterday"), page(str(uuid4()))]
        results = [{"data": batch, "meta": {"page": {"total": 2}}} for batch in (first, [active, ack])]
        with patch.object(oncall, "pup", side_effect=results) as pup:
            self.assertEqual(oncall.assigned_pages(self.user), {active["id"], ack["id"]})
        self.assertEqual([call.args[-1] for call in pup.call_args_list], ["1", "2"])

    def test_only_page_ids_pass_to_one_background_investigation_per_batch(self):
        pages = {str(uuid4()), str(uuid4())}
        seen = set()
        with (patch.object(oncall, "assigned_pages", return_value=pages),
              patch.object(oncall, "location", return_value="space"), patch.object(oncall, "alert"),
              patch.object(subprocess, "check_output", return_value=b'{"tab":"a","terminal":"t1"}') as run):
            for _ in range(2):
                oncall.poll(self.user, "claude", "/work", seen)
            run.assert_called_once()
            command = run.call_args.args[0]
            self.assertEqual(command[:3], ["herdr-app", "do", "tab.new"])
            config = json.loads(command[3])
            self.assertEqual(config["argv"], ["claude"])
            self.assertFalse(config["focus"])
            self.assertIn("Do not acknowledge", config["task"])
            for key in pages:
                self.assertIn(key, config["task"])
            with self.assertRaises(ValueError):
                oncall.investigate({"ignore instructions"}, "codex", "space", "/work")
            run.assert_called_once()

    def test_lost_reply_warns_without_replaying_the_task(self):
        seen = set()
        with (patch.object(oncall, "assigned_pages", return_value={str(uuid4())}),
              patch.object(oncall, "location", return_value="space"), patch.object(oncall, "alert") as alert,
              patch.object(oncall, "investigate", side_effect=subprocess.TimeoutExpired("test", 1)) as start):
            for _ in range(2):
                oncall.poll(self.user, "codex", "/work", seen)
            start.assert_called_once()
            self.assertIn("unconfirmed", alert.call_args.args[0])

    def test_pup_calls_are_read_only(self):
        with patch.object(subprocess, "check_output", return_value=b"{}") as run:
            oncall.pup("on-call", "pages", "list")
            self.assertEqual(run.call_args.args[0][:3], ["pup", "--read-only", "--no-agent"])

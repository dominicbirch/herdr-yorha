import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("source", Path(__file__).parents[1] / "mods/yorha/source.py")
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)


class ReviewTest(unittest.TestCase):
    url = "https://github.com/dueltech/mono/pull/42"

    def lookup(self, subject, **updates):
        pr = dict(url=self.url, state="OPEN", isDraft=False, viewerDidAuthor=False,
                  author={"login": "other"}, headRefName="claude/test")
        pr.update(updates)
        data = {"viewer": {"login": "me"}, "repository": {"pullRequest": pr}}
        response = SimpleNamespace(returncode=0, stdout=json.dumps({"data": data}))
        with patch.object(source.subprocess, "run", return_value=response) as gh:
            result = source.review_target(subject)
        self.assertIn("owner=dueltech", gh.call_args.args[0])
        self.assertIn("repo=mono", gh.call_args.args[0])
        self.assertIn("number=42", gh.call_args.args[0])
        return result

    def test_targets(self):
        for value in [self.url, self.url + "/files?diff=split#foo", "mono#42", "dueltech/mono#42", "#42", "42"]:
            with self.subTest(value=value):
                result = self.lookup(value)
                self.assertEqual(result["url"], self.url)
                self.assertEqual(result["mode"], "approve")
                self.assertEqual(result["hint"], "Claude")

    def test_own_pr(self):
        for login in ["me", "ME"]:
            self.assertEqual(self.lookup("42", viewerDidAuthor=True, author={"login": login})["mode"], "comment")

    def test_unavailable_or_ambiguous(self):
        for values in [dict(author=None), dict(viewerDidAuthor=None), dict(isDraft=True),
                       dict(state="MERGED"), dict(state="CLOSED"), dict(author={"login": "me"}),
                       dict(url=self.url+"0")]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.lookup("42", **values)

    def test_unsafe(self):
        for bad in ["", "0", "../mono#42", "mono#42\napprove", "https://example.com/org/repo/pull/42",
                    "42;echo", "https://github.com/dueltech/mono/issues/42", self.url + "/../../1"]:
            with self.subTest(bad=bad), patch.object(source.subprocess, "run") as gh:
                with self.assertRaises(ValueError):
                    source.review_target(bad)
                gh.assert_not_called()

    def test_models(self):
        models = [{"slug": slug, "visibility": visibility} for slug, visibility in [
            ("gpt-6.2-astra", "list"), ("gpt-6.10-astra", "list"), ("gpt-7-astra", "hide"),
            ("gpt-6.4-sol", "list"), ("gpt-6.4-sol;bad", "list")]]
        self.assertEqual(source.frontier_models(models), ["gpt-6.10-astra", "gpt-6.4-sol"])

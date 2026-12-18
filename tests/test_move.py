import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import call, patch

from tools import move


def leaf(pane, terminal):
    return {"type": "block", "id": pane, "content": {"terminal": terminal}}


def tab(key, *children):
    return {"id": key, "name": "Example", "root": {"id": key, "type": "row", "children": list(children)}}


class TransferTest(unittest.TestCase):
    def setUp(self):
        pair = {"id": "split", "type": "column", "size": {"weight": 0.6}, "children": [
            dict(leaf("p2", "t1v"), title="Editor", size={"weight": 0.2}),
            dict(leaf("p3", "t3"), size={"weight": 0.8}),
        ]}
        self.origin = {"id": "a", "tabs": [tab("one", leaf("p1", "t1"), pair)]}
        self.target = {"id": "b", "tabs": [tab("two", leaf("p4", "t4"))]}
        self.spaces = [self.origin, self.target]
        self.args = dict(source="a", destination="b", tab="one", panes=["p1", "p2", "p3"])
        self.snapshot = {"value": {"spaces": self.spaces, "extra": "keep"}, "version": 7}

    def test_whole_last_tab_moves_intact_and_leaves_no_empty_space(self):
        expected = copy.deepcopy(self.origin["tabs"][0])
        move.transfer(self.spaces, **self.args)
        self.assertEqual(self.spaces, [self.target])
        self.assertEqual([t["id"] for t in self.target["tabs"]], ["two", "one"])
        self.assertEqual(self.target["tabs"][-1], expected)

    def test_extract_terminal_collapses_only_its_split_and_preserves_relative_size(self):
        moved = move.transfer(self.spaces, **self.args, pane="p2")
        self.assertEqual(self.origin["tabs"][0]["root"]["children"],
                         [leaf("p1", "t1"), dict(leaf("p3", "t3"), size={"weight": 0.6})])
        self.assertEqual(self.target["tabs"][-1], moved)
        self.assertRegex(moved["id"], r"^tb[0-9a-f]{32}$")
        self.assertEqual(moved["name"], "Editor")
        self.assertEqual(moved["root"], {"type": "row", "id": moved["id"],
                                        "children": [dict(leaf("p2", "t1v"), title="Editor")]})

    def test_single_pane_keeps_tab_identity(self):
        moved = move.transfer(self.spaces, "b", "a", "two", ["p4"], pane="p4")
        self.assertEqual(moved, tab("two", leaf("p4", "t4")))

    def test_mod_panes_move_with_whole_tab_only(self):
        mod = {"type": "block", "id": "p1", "content": {"mod": "files", "props": {"key": 7}}}
        self.origin["tabs"][0]["root"]["children"][0] = mod
        with self.assertRaises(move.MoveError):
            move.transfer(self.spaces, **self.args, pane="p1")
        moved = move.transfer(self.spaces, **self.args)
        self.assertEqual(moved["root"]["children"][0], mod)

    def test_stale_and_cross_machine_drags_never_write(self):
        for change in ({"destination": "a"}, {"destination": "gone"}, {"destination": "host/b"},
                       {"pane": "p4"}, {"panes": ["p1"]}, {"tab": "two"}):
            with self.subTest(change=change), patch.object(move, "rpc", return_value=self.snapshot) as rpc:
                with self.assertRaises(move.MoveError):
                    move.move(None, **(self.args | change))
                self.assertTrue(all(c.args[0] == "doc.get" for c in rpc.call_args_list))

    def test_core_conflict_never_overwrites_a_newer_layout_or_relabels(self):
        replies = [{"result": self.snapshot}, {"error": {"data": {"kind": "conflict"}}}]
        requests = []

        def connect(argv, input, **options):
            self.assertEqual(argv, ["hc", "connect"])
            requests.append(json.loads(input))
            return SimpleNamespace(stdout=json.dumps(replies.pop(0)))

        with patch.object(move.subprocess, "run", side_effect=connect):
            with self.assertRaisesRegex(move.MoveError, "layout changed"):
                move.move(None, **self.args)
        self.assertEqual([r["method"] for r in requests], ["doc.get", "doc.set"])
        self.assertEqual(requests[1]["params"]["version"], 7)
        self.assertEqual(requests[1]["params"]["value"]["extra"], "keep")

    def test_remote_ids_stay_local_in_document_and_labels(self):
        replies = [self.snapshot, {"version": 8}, {"version": 8}, {}]
        with patch.object(move, "rpc", side_effect=replies) as rpc:
            result = move.move("dev", source="dev/a", destination="dev/b", tab="dev/one",
                               panes=["dev/p1", "dev/p2", "dev/p3"], pane="dev/p2")
        new_id = self.target["tabs"][-1]["id"]
        self.assertEqual(result, {"tab": "dev/" + new_id})
        self.assertEqual(rpc.call_args_list, [
            call("doc.get", name="herdr-app", on="dev"),
            call("doc.set", name="herdr-app", on="dev", **self.snapshot),
            call("doc.get", name="herdr-app", on="dev"),
            call("terminal.label", terminal="dev/t1v", labels={"herdr.space": "b", "herdr.tab": new_id}),
        ])

    def test_warning_after_commit_never_replays_move(self):
        for replies in ([{"version": 9}], [{"version": 8}, OSError()]):
            with self.subTest(replies=replies), patch.object(move, "rpc", side_effect=[
                copy.deepcopy(self.snapshot), {"version": 8}, *replies
            ]) as rpc:
                result = move.move(None, **self.args)
                self.assertIn("warning", result)
                self.assertEqual(sum(c.args[0] == "doc.set" for c in rpc.call_args_list), 1)

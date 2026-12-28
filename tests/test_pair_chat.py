import contextlib
import io
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from install import install
from tools import pair_chat


class PairChatTest(unittest.TestCase):
    def test_each_folder_has_its_own_stable_session(self):
        first = pair_chat.session_name(Path("/work/one/My App"))
        self.assertRegex(first, r"^pair-my-app-[0-9a-f]{6}$")
        self.assertEqual(first, pair_chat.session_name(Path("/work/one/My App")))
        self.assertNotEqual(first, pair_chat.session_name(Path("/work/two/My App")))

    def test_nested_agents_do_not_inherit_the_desktop_terminal(self):
        with patch.dict(os.environ, HC_TERMINAL_ID="t1", HERDR_ENV="1", EDITOR="vi"):
            env = pair_chat.Session(Path("/work")).env
        self.assertFalse([key for key in env if key.startswith(("HC_", "HERDR_"))])
        self.assertEqual(env["EDITOR"], "vi")

    def test_running_group_is_reopened_without_starting_another(self):
        agents = [{"name": "codex", "workspace_id": "w1"}]
        with (patch.dict(os.environ, HC_TERMINAL_ID="t1"),
              patch.object(pair_chat.Session, "agents", return_value=agents),
              patch.object(pair_chat.Session, "start") as start,
              patch.object(pair_chat.Session, "open_chat") as open_chat,
              patch.object(pair_chat.Session, "terminals", return_value=["chat", "codex", "claude"]) as terminals,
              patch.object(pair_chat, "show_members") as show_members,
              patch.object(pair_chat.Session, "attach") as attach):
            pair_chat.open_group()
        start.assert_not_called()
        open_chat.assert_not_called()
        terminals.assert_called_once_with("w1")
        show_members.assert_called_once_with(["codex", "claude"])
        self.assertEqual(attach.call_args.args[0], "chat")

    def test_chat_is_the_first_pane_whatever_the_screen_order(self):
        panes = [{"pane_id": "w1:p10", "terminal_id": "late"}, {"pane_id": "w1:p2", "terminal_id": "codex"},
                 {"pane_id": "w1:p1", "terminal_id": "chat"}]
        with patch.object(pair_chat.Session, "call", return_value={"panes": panes}):
            self.assertEqual(pair_chat.Session(Path("/work")).terminals("w1"), ["chat", "codex", "late"])

    def test_members_fill_the_space_above_the_chat(self):
        chat = {"id": "p1", "type": "block", "content": {"terminal": "t1"}}
        root = {"id": "tab", "type": "row", "children": [chat]}
        pair_chat.place_above(root, "t1", ["t2", "t3"])
        self.assertEqual((root["id"], root["type"]), ("tab", "column"))
        members, below = root["children"]
        self.assertEqual(members["type"], "row")
        self.assertEqual([m["content"]["terminal"] for m in members["children"]], ["t2", "t3"])
        self.assertEqual(below["content"]["terminal"], "t1")
        self.assertGreater(members["size"]["weight"], below["size"]["weight"])
        ids = [root["id"], members["id"], below["id"], *(m["id"] for m in members["children"])]
        self.assertEqual(len(set(ids)), 5)

    def test_other_panes_in_the_tab_keep_their_place(self):
        shell = {"id": "p0", "type": "block", "size": {"weight": 2}, "content": {"terminal": "t0"}}
        chat = {"id": "p1", "type": "block", "size": {"weight": 1}, "content": {"terminal": "t1"}}
        root = {"id": "tab", "type": "row", "children": [shell, chat]}
        pair_chat.place_above(root, "t1", ["t2", "t3"])
        self.assertEqual(root["type"], "row")
        self.assertIs(root["children"][0], shell)
        self.assertEqual(root["children"][1]["size"], {"weight": 1})
        self.assertEqual(root["children"][1]["type"], "column")

    def test_layout_is_read_again_when_another_change_wins(self):
        def snapshot(version):
            root = {"id": "tab", "type": "row", "children": [{"id": "p1", "type": "block", "content": {"terminal": "t1"}}]}
            return {"version": version, "value": {"spaces": [{"id": "s", "name": "S", "tabs": [{"id": "tab", "root": root}]}]}}
        replies = [snapshot(1), pair_chat.LayoutConflict(), snapshot(2), {"version": 3}, {}, {}]
        with patch.object(pair_chat, "core", side_effect=replies) as core:
            pair_chat.add_to_layout("t1", ["t2", "t3"])
        saves = [call.kwargs["version"] for call in core.call_args_list if call.args[0] == "doc.set"]
        self.assertEqual(saves, [1, 2])
        labelled = {call.kwargs["terminal"]: call.kwargs["labels"]
                    for call in core.call_args_list if call.args[0] == "terminal.label"}
        self.assertEqual(labelled, {t: {"herdr.space": "s", "herdr.tab": "tab"} for t in ("t2", "t3")})

    def test_each_member_reports_only_its_own_status(self):
        agents = [{"agent": "codex", "agent_status": "working", "terminal_id": "a"},
                  {"agent": "claude", "agent_status": "blocked", "terminal_id": "b"},
                  {"agent": "agy", "agent_status": "unknown", "terminal_id": "c"}]
        reports = [pair_chat.member_status(terminal)(agents) for terminal in ("a", "b", "c", "gone")]
        self.assertEqual(reports, ["state=working:app=codex", "state=blocked:app=claude-code", None, None])

    def test_group_is_busy_until_every_member_settles_and_leaves_done_to_them(self):
        def group(*states):
            return pair_chat.group_status([{"agent_status": state} for state in states])
        self.assertEqual(group("done", "working"), "state=working:app=pair-chat")
        self.assertEqual(group("working", "blocked"), "state=blocked:app=pair-chat")
        self.assertEqual(group("idle", "done"), "state=idle:app=pair-chat")
        self.assertIsNone(group("unknown"))

    def test_installed_launcher_is_executable(self):
        with tempfile.TemporaryDirectory() as folder:
            home, stage = Path(folder, "home"), Path(folder, "stage")
            home.mkdir()
            (stage / "yorha-tools").mkdir(parents=True)
            (stage / "yorha-tools/pair_chat.py").write_text("#!/usr/bin/python3\n")
            with contextlib.redirect_stdout(io.StringIO()):
                install(home, stage, False)
            mode = (home / "yorha-tools/pair_chat.py").stat().st_mode
        self.assertTrue(mode & stat.S_IXUSR)


if __name__ == "__main__":
    unittest.main()

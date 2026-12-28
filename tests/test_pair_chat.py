import contextlib
import io
import os
from pathlib import Path
import stat
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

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

    def open_group(self, panes, agents):
        """Open the chat, then run one status poll for each list of panes."""
        polls = iter(panes)
        with (patch.dict(os.environ, HC_TERMINAL_ID="t1"),
              patch.object(pair_chat.Session, "is_running", return_value=True),
              patch.object(pair_chat.Session, "agents", return_value=agents),
              patch.object(pair_chat.Session, "open_chat", return_value={"workspace_id": "w1", "tab_id": "w1:t1"}) as open_chat,
              patch.object(pair_chat.Session, "call", side_effect=lambda *_: {"panes": next(polls)}),
              patch.object(pair_chat, "in_layout", return_value=True),
              patch.object(pair_chat, "show_members") as show_members,
              patch.object(pair_chat.Session, "attach") as attach):
            pair_chat.open_group()
            terminal, status = attach.call_args.args
            for _ in panes[1:]:
                status(agents)
        return terminal, open_chat, show_members

    @staticmethod
    def pane(number, tab="w1:t1"):
        return {"pane_id": f"w1:p{number}", "terminal_id": f"term{number}", "tab_id": tab}

    def test_reopening_shows_only_the_chats_own_terminals(self):
        agents = [{**self.pane(20, "w1:t2"), "workspace_id": "w1", "agent_status": "blocked"},
                  {**self.pane(2), "workspace_id": "w1", "agent_status": "idle"}]
        panes = [self.pane(10), self.pane(3), self.pane(4, "w1:t2"), self.pane(2), self.pane(1)]
        terminal, open_chat, show_members = self.open_group([panes, panes, panes], agents)
        open_chat.assert_not_called()
        self.assertEqual(terminal, "term1")
        show_members.assert_called_once_with(["term2", "term3"])

    def test_an_agent_is_never_shown_as_the_chat(self):
        agents = [{**self.pane(number), "workspace_id": "w1", "agent_status": "idle"} for number in (2, 3)]
        with self.assertRaisesRegex(RuntimeError, "herdr session stop pair-"):
            self.open_group([[self.pane(2), self.pane(3)]], agents)

    def test_group_status_ignores_agents_outside_the_chats_tab(self):
        chat, session = {"workspace_id": "w1", "tab_id": "w1:t1"}, Mock()
        session.terminals.return_value = ["term1"]
        status = pair_chat.show_members_when_ready(session, chat, reopened=False)
        agents = [{"tab_id": "w1:t1", "agent_status": "idle"}, {"tab_id": "w1:t2", "agent_status": "blocked"}]
        self.assertEqual(status(agents), "state=idle:app=pair-chat")

    def test_failing_to_show_the_agents_ends_the_view_with_the_reason(self):
        session, status = pair_chat.Session(Path("/work")), Mock(side_effect=pair_chat.MembersNotShown("Layout too large"))
        ended = threading.Event()
        viewer = Mock(returncode=0, terminate=Mock(side_effect=ended.set))
        viewer.communicate.side_effect = lambda: ended.wait(5) and (None, "")
        with (patch.object(pair_chat.sp, "Popen", return_value=viewer), patch.object(session, "agents", return_value=[]),
              patch.object(pair_chat, "write_status"), self.assertRaisesRegex(pair_chat.MembersNotShown, "Layout too large")):
            session.attach("term", status)
        status.assert_called_once()

    def test_members_that_start_late_still_join_the_chat(self):
        chat, codex, claude = self.pane(1), self.pane(2), self.pane(3)
        terminal, open_chat, show_members = self.open_group([[chat], [chat], [chat, codex], [chat, codex, claude]], [])
        open_chat.assert_called_once_with()
        self.assertEqual(terminal, "term1")
        show_members.assert_called_once_with(["term2", "term3"])

    def test_a_member_takes_over_only_once_it_is_in_the_layout(self):
        def layout(*terminals):
            blocks = [{"type": "block", "id": t, "content": {"terminal": t}} for t in terminals]
            return {"version": 1, "value": {"spaces": [{"tabs": [{"root": {"type": "row", "children": blocks}}]}]}}
        with (patch.dict(os.environ, HC_TERMINAL_ID="t2"), patch.object(pair_chat.time, "sleep"),
              patch.object(pair_chat, "core", side_effect=[layout("t1"), layout("t1"), layout("t1", "t2")]) as core,
              patch.object(pair_chat.Session, "attach") as attach):
            pair_chat.open_member("codex")
        self.assertEqual(core.call_count, 3)
        attach.assert_called_once()

    def test_only_an_unexpected_end_of_the_view_is_an_error(self):
        session = pair_chat.Session(Path("/work"))
        def attach(message):
            viewer = Mock(returncode=1, communicate=Mock(return_value=(None, message)))
            with patch.object(pair_chat.sp, "Popen", return_value=viewer), patch.object(session, "report_status"):
                session.attach("term", Mock())
        for ending in ("terminal attach taken over", "server is shutting down", "terminal term exited",
                       "terminal attach ended: terminal term not found"):
            attach(f"herdr: server shut down: {ending}\n")
        for failure in ("herdr: server shut down: terminal attach failed: terminal term not found",
                        "Error: failed to connect to server: No such file or directory"):
            with self.assertRaisesRegex(RuntimeError, failure):
                attach(failure)

    def test_a_recovery_label_failure_leaves_the_saved_layout_alone(self):
        root = {"id": "tab", "type": "row", "children": [{"id": "p1", "type": "block", "content": {"terminal": "t1"}}]}
        saved = {"version": 1, "value": {"spaces": [{"id": "s", "tabs": [{"id": "tab", "root": root}]}]}}
        with patch.object(pair_chat, "core", side_effect=[saved, {"version": 2}, RuntimeError("gone"), {}]) as core:
            pair_chat.add_to_layout("t1", ["t2", "t3"])
        self.assertEqual(core.call_count, 4)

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

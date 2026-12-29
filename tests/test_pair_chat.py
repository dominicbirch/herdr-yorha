import contextlib
from datetime import datetime
import io
import json
import operator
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

    def open_group(self, panes, agents, recorded=None, conversation=None):
        """Open the chat, then run one status poll for each list of panes. Returns the steps taken."""
        polls, steps = iter(panes), Mock()
        with (patch.dict(os.environ, HC_TERMINAL_ID="t1"),
              patch.object(pair_chat.Session, "is_running", return_value=True),
              patch.object(pair_chat.Session, "agents", return_value=agents),
              patch.object(pair_chat.Session, "panes", side_effect=lambda: next(polls)),
              patch.object(pair_chat.Session, "runs_chat", side_effect=lambda pane: pane["program"] == pair_chat.CHAT),
              patch.object(pair_chat.Session, "recorded_panes", return_value=recorded and [pane["pane_id"] for pane in recorded]),
              patch.object(pair_chat.Session, "stop_if_finished"),
              patch.object(pair_chat, "in_layout", return_value=True),
              patch.object(pair_chat, "choose_conversation", return_value=conversation),
              patch.object(pair_chat.Session, "open_chat", steps.open_chat),
              patch.object(pair_chat, "show_members", steps.show_members),
              patch.object(pair_chat.Session, "attach", steps.attach)):
            steps.open_chat.return_value = self.chat_pane()
            pair_chat.open_group()
            status = steps.attach.call_args.args[1]
            reports = [status(agents) for _ in range(operator.length_hint(polls))]
        return [(name, args[0] if args else None) for name, args, _ in steps.mock_calls], reports

    @staticmethod
    def pane(number, tab="w1:t1", program="/bin/bash"):
        return {"pane_id": f"{tab.partition(':')[0]}:p{number}", "terminal_id": f"{tab}/{number}", "tab_id": tab, "program": program}

    def chat_pane(self, number=1):
        return self.pane(number, program=pair_chat.CHAT)

    @staticmethod
    def agent(pane, status="idle"):
        return {**pane, "agent_status": status}

    def test_reopening_adds_the_recorded_agents_before_taking_over_the_chats_view(self):
        chat, codex, claude, added_later = self.chat_pane(), self.pane(4), self.pane(10), self.pane(12)
        elsewhere = self.pane(4, "w2:t1")
        agents = [self.agent(elsewhere), self.agent(added_later), self.agent(codex)]
        steps, _ = self.open_group([[elsewhere, claude, added_later, codex, chat]] * 2, agents, recorded=[codex, claude])
        self.assertEqual(steps, [("show_members", [codex["terminal_id"], claude["terminal_id"]]), ("attach", chat["terminal_id"])])

    def test_a_closed_agents_place_is_not_given_to_another_terminal(self):
        chat, codex, claude, other_codex = self.chat_pane(), self.pane(2), self.pane(3), self.pane(4)
        steps, _ = self.open_group([[chat, claude, other_codex]] * 3, [self.agent(claude), self.agent(other_codex)], recorded=[codex, claude])
        self.assertEqual(steps, [("show_members", [claude["terminal_id"]]), ("attach", chat["terminal_id"])])

    def test_other_terminals_never_replace_agents_that_have_both_closed(self):
        chat, shell, other = self.chat_pane(), self.pane(4), self.pane(5)
        steps, _ = self.open_group([[chat, shell, other]] * 3, [self.agent(other)], recorded=[self.pane(2), self.pane(3)])
        self.assertEqual(steps, [("attach", chat["terminal_id"])])

    def test_only_the_program_that_runs_the_chat_counts_as_the_chat(self):
        chat, python = pair_chat.CHAT, "/venv/bin/python"
        for name, argv, expected in (("herdr-chat", [python, chat, "--effort", "medium"], True), ("herdr-chat", [python, chat], True),
                                     ("herdr-chat", [python, chat, "resume"], True), ("herdr-chat", [python, chat, "recover"], True),
                                     ("herdr-chat", [python, "/venv/bin/herdr-chat", "--effort"], True), ("herdr-chat", [python, chat, "claim"], False),
                                     ("tail", ["tail", chat], False), ("tail", ["tail", "-f", chat], False)):
            with self.subTest(argv=argv):
                self.assertEqual(pair_chat.coordinates_chat({"name": name, "argv": argv}), expected)

    def test_the_chats_agents_are_read_from_the_state_it_has_locked(self):
        session = pair_chat.Session(Path("/work"))
        with tempfile.TemporaryDirectory() as state:
            Path(state, "config.json").write_text('{"panes": {"codex": "w1:p4", "claude": "w1:p5"}}')
            Path(state, "events.jsonl").write_text(json.dumps({"kind": "ui_start", "pid": os.getpid()}) + '\n{"kind": "still being wr')
            with (open(Path(state, "coordinator.lock"), "a"),
                  patch.object(session, "chat_process", return_value={"pid": os.getpid()})):
                self.assertEqual(session.recorded_panes(self.chat_pane()), ["w1:p4", "w1:p5"])
            with patch.object(session, "chat_process", return_value={"pid": os.getpid()}):
                self.assertIsNone(session.recorded_panes(self.chat_pane()))

    def test_a_resuming_chat_still_records_the_panes_of_its_previous_run(self):
        session = pair_chat.Session(Path("/work"))
        with tempfile.TemporaryDirectory() as state:
            Path(state, "config.json").write_text('{"panes": {"codex": "w1:p2", "claude": "w1:p3"}}')
            Path(state, "events.jsonl").write_text(json.dumps({"kind": "ui_start", "pid": os.getpid() + 1}) + "\n")
            with (open(Path(state, "coordinator.lock"), "a"),
                  patch.object(session, "chat_process", return_value={"pid": os.getpid()})):
                self.assertIsNone(session.recorded_panes(self.chat_pane()))

    @staticmethod
    def save_chat(states, number, folder, messages, **config):
        state = Path(states, number)
        state.mkdir()
        socket = pair_chat.Session(Path(folder)).socket
        identity = {"codex": {"session": None}, "claude": {"session": "c1"}}
        (state / "config.json").write_text(json.dumps({"cwd": folder, "herdr_socket": str(socket), "identity": identity, **config}))
        (state / "progress.json").write_text('{"codex": {"session": "x1"}}')
        (state / "events.jsonl").write_text("")
        (state / "transcript.jsonl").write_text("".join(
            json.dumps({"time": time, "text": text}) + "\n" for time, text in messages))
        return state

    def test_saved_conversations_are_this_folders_resumable_ones_newest_first(self):
        with tempfile.TemporaryDirectory() as states, patch.object(pair_chat, "SAVED_CHATS", Path(states)):
            older = self.save_chat(states, "1", "/work", [(100, "Build\n a \x1b[31mgame")])
            newer = self.save_chat(states, "2", "/work", [(50, "Fix it"), (200, "Done")], name="Fixes")
            self.save_chat(states, "3", "/elsewhere", [(300, "Another folder")])
            self.save_chat(states, "4", "/work", [])
            self.save_chat(states, "5", "/work", [(300, "Put away")], archived=True)
            self.save_chat(states, "6", "/work", [(300, "Started in another Herdr session")], herdr_socket="/other.sock")
            Path(states, "7").mkdir()
            Path(states, "7/config.json").write_text("{")
            found = pair_chat.saved_conversations(pair_chat.Session(Path("/work")))
        self.assertEqual([(chat.state, chat.messages, chat.title) for chat in found],
                         [(newer, 2, "Fixes"), (older, 1, "Build a [31mgame")])
        self.assertEqual(found[0].last_message, datetime.fromtimestamp(200))

    def test_a_chat_is_only_offered_once_every_agent_has_a_session(self):
        learned = '{"kind": "session_learned", "agent": "codex", "session": "x1"}\n'
        for progress, events, offered in (('{"codex": {"session": "x1"}}', "", 1), ("{}", learned, 1), ("{}", "", 0), (None, "", 0)):
            with (self.subTest(progress=progress, events=events), tempfile.TemporaryDirectory() as states,
                  patch.object(pair_chat, "SAVED_CHATS", Path(states))):
                state = self.save_chat(states, "1", "/work", [(100, "Hello")])
                (state / "events.jsonl").write_text(events)
                (state / "progress.json").write_text(progress) if progress else (state / "progress.json").unlink()
                self.assertEqual(len(pair_chat.saved_conversations(pair_chat.Session(Path("/work")))), offered)

    def test_the_person_chooses_between_a_saved_and_a_new_conversation(self):
        saved = [pair_chat.Conversation(Path("/s/2"), 465, "Build a game", datetime(2026, 12, 29, 1, 47)),
                 pair_chat.Conversation(Path("/s/1"), 15, "Fix it", datetime(2026, 12, 21, 12, 18))]
        for answers, chosen in ((["1"], Path("/s/2")), ([" 2 "], Path("/s/1")), ([""], None), (["3", "0", "x", "²", "2"], Path("/s/1"))):
            with (self.subTest(answers=answers), patch.object(pair_chat, "saved_conversations", return_value=saved),
                  patch("builtins.input", side_effect=answers) as asked, contextlib.redirect_stdout(io.StringIO()) as shown):
                self.assertEqual(pair_chat.choose_conversation(pair_chat.Session(Path("/work"))), chosen)
                self.assertEqual(asked.call_count, len(answers))
                self.assertIn("29 Dec 01:47", shown.getvalue())
                self.assertIn("465 messages", shown.getvalue())

    def test_nothing_is_asked_without_a_saved_conversation(self):
        with patch.object(pair_chat, "saved_conversations", return_value=[]), patch("builtins.input") as asked:
            self.assertIsNone(pair_chat.choose_conversation(pair_chat.Session(Path("/work"))))
        asked.assert_not_called()

    def test_the_chosen_conversation_is_opened(self):
        chat = self.chat_pane()
        steps, _ = self.open_group([[], [], [chat]], [], conversation=Path("/s/2"))
        self.assertEqual(steps, [("open_chat", Path("/s/2")), ("attach", chat["terminal_id"])])

    def test_a_previous_chat_that_is_still_closing_is_waited_for(self):
        session = pair_chat.Session(Path("/work"))
        closing, gone = Mock(stderr='{"error":{"message":"session pair-work is running; stop it before deleting"}}'), Mock(stderr="")
        with patch.object(session, "manage", side_effect=[closing, closing, gone]) as manage, patch.object(pair_chat.time, "sleep"):
            session.forget_previous_chat()
        self.assertEqual([call.args for call in manage.call_args_list], [("delete",)] * 3)
        with (patch.object(session, "manage", return_value=closing), patch.object(pair_chat, "SERVER_STOP_SECONDS", -1),
              self.assertRaisesRegex(RuntimeError, "still closing")):
            session.forget_previous_chat()

    def test_a_chat_opened_elsewhere_while_choosing_is_joined(self):
        chat = self.chat_pane()
        steps, _ = self.open_group([[], [chat], [chat]], [], conversation=Path("/s/2"))
        self.assertEqual(steps, [("attach", chat["terminal_id"])])

    def test_new_chats_use_the_default_models_and_saved_ones_keep_their_own(self):
        session = pair_chat.Session(Path("/work"))
        for conversation, command in (
                (None, "--codex-model gpt-6.3-astra --claude-model claude-opus-5-6 --effort medium"),
                (Path("/s/my chat"), "resume --state-dir '/s/my chat'")):
            with (self.subTest(conversation=conversation),
                  patch.object(session, "call", return_value={"root_pane": self.pane(1)}) as call):
                session.open_chat(conversation)
            self.assertEqual(call.call_args.args,
                             ("pane", "run", "w1:p1", f"{pair_chat.CHAT} {command} && {pair_chat.HERDR} session stop {session.name}"))

    def test_panes_without_a_known_program_are_not_the_chat(self):
        session = pair_chat.Session(Path("/work"))
        for info in ({}, {"foreground_processes": [{"name": "fish"}]}):
            with patch.object(session, "call", return_value={"process_info": info}):
                self.assertFalse(session.runs_chat(self.pane(1)))

    def test_a_chat_that_is_still_starting_is_not_started_twice(self):
        chat, codex, claude = self.chat_pane(), self.pane(2), self.pane(3)
        steps, _ = self.open_group([[chat], [chat], [chat, codex, claude]], [])
        self.assertEqual(steps, [("attach", chat["terminal_id"]), ("show_members", [codex["terminal_id"], claude["terminal_id"]])])

    def test_the_session_stops_only_once_the_chat_and_its_agents_are_gone(self):
        session, agent = pair_chat.Session(Path("/work")), self.agent(self.pane(2))
        for agents, chat, stops in (([agent], None, 0), ([], self.chat_pane(), 0), ([], None, 1)):
            with (self.subTest(agents=agents, chat=chat), patch.object(session, "is_running", return_value=True),
                  patch.object(session, "agents", return_value=agents), patch.object(session, "find_chat", return_value=chat),
                  patch.object(session, "manage") as manage):
                session.stop_if_finished()
                self.assertEqual(manage.call_count, stops)

    def test_a_chat_run_again_in_its_pane_shows_only_agents_that_are_new(self):
        chat = self.chat_pane()
        for members, added in (["codex", "claude"], None), (["new codex", "new claude"], ["new codex", "new claude"]):
            session = Mock(**{"members.return_value": members, "runs_chat.side_effect": [True, False, True, True]})
            with self.subTest(members=members), patch.object(pair_chat, "show_members") as show_members:
                status = pair_chat.report_group(session, chat, ["codex", "claude"])
                for _ in range(4):
                    status([])
                self.assertEqual([call.args[0] for call in show_members.call_args_list], [added] if added else [])

    def test_a_desktop_without_a_saved_layout_does_not_show_the_terminal_yet(self):
        with patch.object(pair_chat, "core", return_value={"value": None, "version": 0}):
            self.assertFalse(pair_chat.in_layout("t1"))

    def test_a_failed_reopening_leaves_the_previous_view_alone(self):
        chat, codex = self.chat_pane(), self.pane(2)
        with (patch.dict(os.environ, HC_TERMINAL_ID="t1"), patch.object(pair_chat, "in_layout", return_value=True),
              patch.object(pair_chat.Session, "agents", return_value=[self.agent(codex)]),
              patch.object(pair_chat.Session, "find_chat", return_value=chat),
              patch.object(pair_chat.Session, "members", return_value=[codex["terminal_id"]]),
              patch.object(pair_chat, "show_members", side_effect=pair_chat.MembersNotShown),
              patch.object(pair_chat.Session, "attach") as attach, self.assertRaises(pair_chat.MembersNotShown)):
            pair_chat.open_group()
        attach.assert_not_called()

    def test_a_shell_left_behind_by_the_chat_is_not_shown_as_the_chat(self):
        shell, claude = self.pane(1), self.pane(3)
        with self.assertRaisesRegex(RuntimeError, "herdr session stop pair-"):
            self.open_group([[shell, claude]], [self.agent(claude)])

    def test_group_status_covers_only_the_agents_it_shows_while_the_chat_runs(self):
        chat, codex, claude, extra = self.chat_pane(), self.pane(2), self.pane(3), self.pane(4)
        agents = [self.agent(codex), self.agent(claude), self.agent(extra, "blocked")]
        session = Mock(**{"members.return_value": [codex["terminal_id"], claude["terminal_id"]]})
        session.runs_chat.side_effect = [True, False]
        status = pair_chat.report_group(session, chat, [codex["terminal_id"], claude["terminal_id"]])
        self.assertEqual([status(agents), status(agents)], ["state=idle:app=pair-chat", None])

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
        chat, codex, claude = self.chat_pane(), self.pane(2), self.pane(3)
        steps, _ = self.open_group([[], [], [chat], [chat, codex], [chat, codex, claude]], [])
        self.assertEqual(steps, [("open_chat", None), ("attach", chat["terminal_id"]),
                                 ("show_members", [codex["terminal_id"], claude["terminal_id"]])])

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
                        "Error: failed to connect to server: No such file or directory",
                        "Error: the server exited before attaching"):
            with self.assertRaisesRegex(RuntimeError, failure):
                attach(failure)

    def test_a_recovery_label_failure_leaves_the_saved_layout_alone(self):
        root = {"id": "tab", "type": "row", "children": [{"id": "p1", "type": "block", "content": {"terminal": "t1"}}]}
        saved = {"version": 1, "value": {"spaces": [{"id": "s", "tabs": [{"id": "tab", "root": root}]}]}}
        with patch.object(pair_chat, "core", side_effect=[saved, {"version": 2}, {"version": 2}, RuntimeError("gone"), {}]) as core:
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
        replies = [snapshot(1), pair_chat.LayoutConflict(), snapshot(2), {"version": 3}, {"version": 3}, {}, {}]
        with patch.object(pair_chat, "core", side_effect=replies) as core:
            pair_chat.add_to_layout("t1", ["t2", "t3"])
        saves = [call.kwargs["version"] for call in core.call_args_list if call.args[0] == "doc.set"]
        self.assertEqual(saves, [1, 2])
        labelled = {call.kwargs["terminal"]: call.kwargs["labels"]
                    for call in core.call_args_list if call.args[0] == "terminal.label"}
        self.assertEqual(labelled, {t: {"herdr.space": "s", "herdr.tab": "tab"} for t in ("t2", "t3")})

    def test_recovery_labels_are_left_alone_when_the_tab_has_moved_since(self):
        layout = {"spaces": [{"id": "s", "tabs": [{"id": "tab", "root": {"type": "row", "children": [
            {"id": "p", "type": "block", "content": {"terminal": "t1"}}]}}]}]}
        with patch.object(pair_chat, "core", side_effect=[{"version": 1, "value": layout}, {"version": 2}, {"version": 3}]) as core:
            pair_chat.add_to_layout("t1", ["t2", "t3"])
        self.assertNotIn("terminal.label", [call.args[0] for call in core.call_args_list])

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

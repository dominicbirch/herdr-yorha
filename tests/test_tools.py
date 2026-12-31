import contextlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import browser
import cleanup
import harness
import memory
import models
import yorha


class WorktreeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.repo = self.folder / "project"
        self.repo.mkdir()
        self.path = self.folder / "agent tree"
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.org")
        self.git("config", "commit.gpgsign", "false")
        (self.repo / "code").write_text("base")
        (self.repo / ".gitignore").write_text("private\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Initialise")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.git("worktree", "add", "-q", "-b", "task", self.path)
        self.tree, = cleanup.registered(self.repo)
        self.tip = cleanup.default_tip(self.repo)
        self.meta = Path(self.git("rev-parse", "--absolute-git-dir", cwd=self.path))
        self.age()

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", "-C", cwd or self.repo, *args], text=True).strip()

    def age(self):
        for path in (self.meta / "HEAD", self.meta / "index", self.meta / "logs/HEAD", self.path):
            os.utime(path, (1, 1))

    def reason(self):
        tree, = cleanup.registered(self.repo)
        return cleanup.reason(tree, self.tip, set())

    def test_only_clean_merged_linked_checkout_is_removed_and_branch_survives(self):
        self.assertIsNone(self.reason())
        with patch.object(cleanup, "active_paths", return_value=set()):
            cleanup.remove(self.tree)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.git("rev-parse", "task"), self.tip)
        self.assertTrue((self.repo / "code").exists())

    def test_recheck_after_preview_blocks_dirty_untracked_ignored_and_active(self):
        self.assertIsNone(self.reason())
        for name in ("private", "untracked", "code"):
            with self.subTest(name=name):
                (self.path / name).write_text("do not lose")
                self.age()
                with patch.object(cleanup, "active_paths", return_value=set()), self.assertRaises(ValueError):
                    cleanup.remove(self.tree)
                self.assertEqual((self.path / name).read_text(), "do not lose")
                if name != "code":
                    (self.path / name).unlink()
        with patch.object(cleanup, "active_paths", return_value={self.path / "subdir"}), self.assertRaisesRegex(ValueError, "in use"):
            cleanup.remove(self.tree)

    def test_locked_new_unmerged_and_changed_head_are_excluded(self):
        self.git("worktree", "lock", self.path)
        self.assertIn("locked", self.reason())
        self.git("worktree", "unlock", self.path)
        self.git("commit", "-qm", "Add work", "--allow-empty", cwd=self.path)
        self.assertIn("24h", self.reason())
        self.age()
        self.assertEqual(self.reason(), "unmerged")
        with self.assertRaisesRegex(ValueError, "changed"):
            cleanup.remove(self.tree)

    def test_unmerged_detached_reflog_is_protected(self):
        self.git("switch", "-q", "--detach", cwd=self.path)
        self.git("commit", "-qm", "Detached", "--allow-empty", cwd=self.path)
        self.git("switch", "-q", "task", cwd=self.path)
        self.age()
        self.assertEqual(self.reason(), "check reflog")

    def test_agent_becoming_active_while_git_checks_run_prevents_removal(self):
        with patch.object(cleanup, "active_paths", side_effect=[set(), {self.path}]):
            with self.assertRaisesRegex(ValueError, "became active"):
                cleanup.remove(self.tree)
        self.assertTrue(self.path.exists())

    def test_no_removal_without_exact_confirmation(self):
        for answers in [("",), ("1", "yes")]:
            with (patch.object(cleanup, "scan", return_value=([self.tree], cleanup.Counter())),
                  patch.object(cleanup.os, "isatty", return_value=True),
                  patch("builtins.input", side_effect=answers), patch.object(cleanup, "remove") as remove,
                  contextlib.redirect_stdout(io.StringIO())):
                cleanup.cleanup(self.folder, False)
                remove.assert_not_called()

    def test_harness_edits_only_clean_linked_trees(self):
        self.assertEqual(harness.workspace(self.repo, False)[0], "--ro-bind")
        self.assertEqual(harness.workspace(self.path, True)[0], "--bind")
        with self.assertRaises(ValueError):
            harness.workspace(self.repo, True)
        (self.path / "private").write_text("secret")
        with self.assertRaises(ValueError):
            harness.workspace(self.path, True)

    def test_memory_shared_between_worktrees_not_sibling_projects(self):
        with contextlib.chdir(self.path):
            key = memory.scope()
        with contextlib.chdir(self.repo):
            self.assertEqual(memory.scope(), key)
        with contextlib.chdir(self.folder):
            self.assertNotEqual(memory.scope(), key)


class ToolTest(unittest.TestCase):
    def test_local_html_requires_request_and_uses_an_isolated_frame(self):
        with (tempfile.TemporaryDirectory() as folder, patch.object(browser, "DATA", Path(folder)),
              patch.object(browser, "show") as show, contextlib.redirect_stdout(io.StringIO())):
            browser.preview("normal text")
            show.assert_not_called()
            browser.preview('```html\n<button>add</button><script>alert("x")</script>\n```')
            html = Path(show.call_args.args[0]).read_text()
            self.assertIn('sandbox="allow-scripts"', html)
            self.assertIn("&lt;button&gt;add", html)
            self.assertNotIn("<script>", html)

    def test_preview_targets(self):
        self.assertEqual(browser.target("http://localhost:3001/"), "http://localhost:3001/")
        self.assertEqual(browser.target(str(browser.START)), str(browser.START))
        for invalid in ["javascript:alert(1)", "/etc/passwd", "https://a:b@host", "--ssh", "https://host\nbad"]:
            with self.assertRaises((ValueError, OSError)):
                browser.target(invalid)

    def test_state_page_is_found_in_the_runtime_folder_or_explains_what_to_check(self):
        with tempfile.TemporaryDirectory() as runtime, patch.dict(os.environ, XDG_RUNTIME_DIR=runtime):
            with self.assertRaisesRegex(ValueError, "yorha-slack-agent"):
                browser.state_page()
            page = Path(runtime, "yorha-2b/coding-jobs.html")
            page.parent.mkdir()
            page.write_text("<title>2B</title>")
            self.assertEqual(browser.state_page(), f"file://{page}?see-through")

    def state_page_with_a_console_that_says(self, reply):
        with (tempfile.TemporaryDirectory() as runtime, patch.dict(os.environ, XDG_RUNTIME_DIR=runtime),
              socket.socket(socket.AF_UNIX) as console):
            folder = Path(runtime, "yorha-2b")
            folder.mkdir()
            page = folder / "coding-jobs.html"
            page.write_text("<title>2B</title>")
            console.bind(str(folder / "console.sock"))
            console.listen()
            heard = []

            def answer():
                with console.accept()[0] as caller:
                    heard.append(caller.recv(64))
                    caller.sendall(reply)

            thread = threading.Thread(target=answer)
            thread.start()
            opened = browser.state_page()
            thread.join()
            self.assertEqual(heard, [b"link\n"])
            return opened, f"file://{page}?see-through"

    def test_the_console_opens_with_its_own_link_when_it_runs(self):
        opened, _ = self.state_page_with_a_console_that_says(b"http://127.0.0.1:7842/sign-in?key=abc\n")
        self.assertEqual(opened, "http://127.0.0.1:7842/sign-in?key=abc&see-through")

    def test_any_other_answer_of_the_console_opens_the_read_only_page(self):
        for reply in (b"", b"\n", b"http://example.com/sign-in?key=abc\n", b"http://127.0.0.1:7842@example.com/?a\n", b"\xff\n", b"--ssh\n"):
            with self.subTest(reply):
                opened, page = self.state_page_with_a_console_that_says(reply)
                self.assertEqual(opened, page)

    def test_only_the_state_page_opens_without_a_background(self):
        with (tempfile.TemporaryDirectory() as runtime, patch.dict(os.environ, XDG_RUNTIME_DIR=runtime, HC_TERMINAL_ID="t1"),
              patch.object(browser, "browser_env", return_value={}), patch.object(browser.os, "ttyname", return_value="/dev/pts/9"),
              patch.object(browser.subprocess, "run") as run):
            page = Path(runtime, "yorha-2b/coding-jobs.html")
            page.parent.mkdir()
            page.write_text("<title>2B</title>")
            for command in (["state"], ["pane", str(page)]):
                with patch.object(yorha.sys, "argv", ["yorha", *command]):
                    yorha.main()
        state, other = (call.args[0][2:] for call in run.call_args_list)
        self.assertEqual(state, [f"file://{page}?see-through", "--transparent"])
        self.assertEqual(other, [str(page)])

    def test_agent_preview_only_targets_the_calling_local_pane(self):
        tab = {"terminals": [{"terminal": "t1", "pane": "p1"}]}
        data = {"spaces": [{"machine": "", "tabs": [tab]}]}
        with (patch.dict(os.environ, HC_TERMINAL_ID="t1", CODEX_THREAD_ID=""),
              patch.object(browser.subprocess, "check_output", side_effect=lambda *a: json.dumps(data)),
              patch.object(browser.subprocess, "run") as run):
            browser.show("http://localhost:3000")
            self.assertEqual(json.loads(run.call_args.args[0][-1])["pane"], "p1")
            data["spaces"][0]["machine"] = "remote"
            with self.assertRaises(ValueError):
                browser.show("http://localhost:3000")

    def test_no_inference_without_weights(self):
        with self.assertRaises(ValueError), models.server("not-a-local-model", []):
            self.fail("Expected missing model")

    def test_video_commands_are_not_offered(self):
        for name in ["wan", "ltx"]:
            with (self.subTest(name=name), patch.object(sys, "argv", ["yorha", name, "--help"]),
                  contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO())):
                with self.assertRaises(SystemExit) as stopped:
                    yorha.main()
                self.assertEqual(stopped.exception.code, 2)

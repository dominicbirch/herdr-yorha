import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from install import tool_links

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import browser
import knowledge
import remote
import standards_mcp


class LocalTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def test_migrate_only_owned_skill_links_and_leave_existing_browser(self):
        app = self.home / "desktop"
        skill = self.home / ".agents/skills/yorha-local"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").symlink_to(app / "yorha-tools/SKILL.md")
        command = self.home / ".local/bin/terminal-browser"
        command.parent.mkdir(parents=True)
        command.write_text("mine")
        tool_links(app, True)
        self.assertFalse(skill.is_symlink())
        (skill / "notes").touch()
        with self.assertRaises(ValueError):
            tool_links(app, True)
        (skill / "notes").unlink()
        tool_links(app, False)
        self.assertEqual(skill.readlink(), app / "yorha-tools/yorha-local")
        self.assertEqual(command.read_text(), "mine")
        tool_links(app, False)

    def test_thread_binding_expires_with_terminal_or_changed_host(self):
        with (patch.dict(os.environ, HC_TERMINAL_ID="t3", CODEX_THREAD_ID="a" * 36, XDG_RUNTIME_DIR=str(self.home)),
              patch.object(browser, "local_tab", side_effect=lambda t: {t: "pane"}),
              patch.object(browser, "identity", return_value=["t1f", 101]) as identity):
            browser.attach("t1f")
            self.assertEqual(browser.terminal_map()[0], "t1f")
            identity.return_value = ["t1f", 102]
            with self.assertRaisesRegex(ValueError, "changed"):
                browser.terminal_map()
            os.environ["HC_TERMINAL_ID"] = "t9"
            self.assertEqual(browser.terminal_map()[0], "t9")
            with self.assertRaises(ValueError):
                browser.attach("other/t1")

    def test_browser_commands_reject_ambiguous_and_foreign_tabs(self):
        windows = [{"key": key, "tabs": [{"id": 2}]} for key in ("a", "b")]
        with (patch.dict(os.environ, HC_TERMINAL_ID="t3"), patch.object(browser, "browser_env", return_value={}),
              patch.object(browser, "nearby", return_value=windows), patch.object(browser.subprocess, "run") as run):
            for args in [[], ["--browser", "c"], ["--browser", "a", "--tab", "1"]]:
                with self.assertRaises(ValueError):
                    browser.terminal_browser(["action", *args, "--", "snapshot"])
            run.assert_not_called()
            browser.terminal_browser(["action", "--browser", "a", "--tab", "2", "--", "snapshot"])
            self.assertEqual(run.call_args.args[0][1:], ["action", "--browser", "a", "--tab", "2", "--", "snapshot"])

    def test_only_curated_plugins_and_single_local_index(self):
        plugin = self.home / ".codex/plugins/cache/engineering-plugins/coding-standards/1.2.0"
        for name in knowledge.RULE_FILES:
            (plugin / name).parent.mkdir(parents=True, exist_ok=True)
            (plugin / name).write_text("### CS-1 First rule")
        folder = self.home / "repo"
        (folder / ".pi").mkdir(parents=True)
        (folder / ".pi/mcp.json").write_text('{"mcpServers":{"unexpected":{}}}')
        index = folder / ".gitnexus"
        index.mkdir()
        for name in ("lbug", "meta.json"):
            (index / name).touch()
        config = self.home / "config"
        config.mkdir()
        mounts, flags = [], []
        with patch.object(knowledge, "GITNEXUS", Path(sys.executable)):
            prompt = knowledge.configure(folder, config, mounts, flags)
            (index / "lbug").unlink()
            (index / "lbug").symlink_to(index / "meta.json")
            self.assertFalse(knowledge.gitnexus_index(folder))
        self.assertIn("CS-1 First rule", prompt)
        self.assertIn("--skill", flags)
        self.assertEqual(json.loads((config / "settings.json").read_text())["defaultProjectTrust"], "never")
        servers = json.loads((config / "mcp.json").read_text())["mcpServers"]
        self.assertEqual(set(servers), {"standards", "gitnexus"})
        self.assertEqual(servers["gitnexus"]["env"]["GITNEXUS_MCP_READ_ONLY"], "1")
        self.assertEqual(set(servers["gitnexus"]["toolExposure"]), {"context", "impact", "list_repos"})
        self.assertNotIn("unexpected", str(mounts))
        self.assertNotIn("--bind", mounts)

    def test_no_plugins_keeps_basic_offline_mode(self):
        config = self.home / "temp"
        config.mkdir()
        flags = []
        knowledge.configure(self.home, config, [], flags)
        self.assertIn("--no-mcp", flags)
        self.assertFalse((config / "mcp.json").exists())

    def test_rule_boundaries_and_comment_scan_paths(self):
        folder = self.home / "project"
        folder.mkdir()
        (self.home / "STANDARDS.md").write_text("### CS-1 Short\nrule 1\n### CS-10 Other\nrule 10")
        (folder / "escape").symlink_to(self.home / "STANDARDS.md")
        with (patch.object(standards_mcp, "PLUGIN", self.home), patch.object(standards_mcp, "WORKSPACE", folder),
              patch.object(subprocess, "run") as run):
            self.assertEqual(standards_mcp.rule("CS-1"), "CS-1 Short\nrule 1")
            with self.assertRaises(ValueError):
                standards_mcp.rule("CS-")
            for name in ("../STANDARDS.md", "escape"):
                result = standards_mcp.respond({"method": "tools/call",
                                                "params": {"name": "comments", "arguments": {"path": name}}})
                self.assertTrue(result["isError"])
            run.assert_not_called()

    def test_remote_commands_wait_for_exact_confirmation(self):
        with (patch.object(sys.stdin, "isatty", return_value=True),
              patch("builtins.input", return_value="yes") as confirm, patch.object(subprocess, "run") as run):
            for action in ("enable", "disable", "pair"):
                remote.remote(action)
            run.assert_not_called()
            confirm.side_effect = ["DISABLE", ""]
            remote.remote("disable")
            run.assert_called_once_with(["codex", "app-server", "daemon", "disable-remote-control"], check=True)

    def test_phone_status_does_not_reconnect_automatically(self):
        state = b'{"BackendState":"Stopped","HaveNodeKey":true}'
        with (patch.object(subprocess, "check_output", side_effect=[state, b'{"RunSSH":true}']),
              patch.object(sys.stdin, "isatty", return_value=True), patch("builtins.input", return_value=""),
              patch.object(subprocess, "run") as run):
            remote.phone("t4")
            run.assert_not_called()
            self.assertIn("hc attach t4", sys.stdout.getvalue())

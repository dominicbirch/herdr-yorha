import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import doctor
import install

sys.path.insert(0, str(install.ROOT / "tools"))
import cleanup


class OnboardingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.profile = self.home / ".config/herdr-app"
        self.projects = self.home / "Projects"
        self.projects.mkdir()
        self.stage = self.home / "stage"
        self.stage.mkdir()
        for origin in install.CLONES.values():
            (self.profile / origin).mkdir(parents=True)
        keys = {"layout:yorha": {"ctrl-shift-0": "mine", "ctrl-shift-1": "yorha.work"}}
        (self.profile / "keys.json").write_text(json.dumps(keys))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), HERDR_APP_HOME=str(self.profile)))

    def prepare(self, duel):
        with patch.object(install.subprocess, "run"):
            install.prepare(self.profile, self.stage, self.projects, "", None, None, None, duel=duel)

    def test_personal_shortcuts_and_palette_exclude_team_actions(self):
        self.prepare(False)
        commands = json.loads((self.stage / "keys.json").read_text())["layout:yorha"]
        menu = json.loads((self.stage / "mods/yorha/mod.json").read_text())["palette"]
        self.assertEqual(commands["ctrl-shift-0"], "mine")
        self.assertEqual(commands["ctrl-shift-3"], "yorha.agents")
        self.assertTrue(install.DUEL_COMMANDS.isdisjoint(commands.values()))
        self.assertTrue(install.DUEL_COMMANDS.isdisjoint(item["command"] for item in menu))
        self.assertIn("duelEnabled = false", (self.stage / "mods/yorha/local.js").read_text())

    def test_upgrade_replaces_default_kimi_entry(self):
        programs = {"kimi": {"name": "Kimi", "icon": "icons/agent.svg", "tint": True}}
        (self.profile / "programs.json").write_text(json.dumps({"programs": programs}))
        self.prepare(False)
        updated = json.loads((self.stage / "programs.json").read_text())["programs"]
        self.assertNotIn("kimi", updated)
        self.assertEqual(updated["nemochonk"]["name"], "NemoChonk")

    def test_upgrade_preserves_custom_program(self):
        custom = {"name": "Kimi", "run": ["custom"]}
        (self.profile / "programs.json").write_text(json.dumps({"programs": {"kimi": custom}}))
        self.prepare(True)
        self.assertEqual(json.loads((self.stage / "programs.json").read_text())["programs"]["kimi"], custom)

    def test_setup_capsule_is_discoverable_and_matches_the_runtime(self):
        name = "HERDR_SETUP_CONTEXT.md"
        for guide in ("AGENTS.md", "CLAUDE.md", "README.md"):
            self.assertIn(f"]({name})", (install.ROOT / guide).read_text())
        text = (install.ROOT / name).read_text()
        self.assertEqual(re.findall(r"^## (.+)$", text, re.M),
                         "What Who Why Bounds Gotchas How Example Calibration Interface Acceptance Scope".split())
        self.assertIn("**Format:** https://contextcapsules.com/v2/CONTEXT_CAPSULES.md", text)
        for field in ("Sensitivity", "Status", "Owner", "Updated", "References", "Lineage"):
            self.assertRegex(text, rf"\*\*{field}:\*\*\s+\S")
        runtime = (install.ROOT / "local-runtime.sh").read_text()
        for pattern in (r"stable/v([\d.]+)/", r"llama.cpp/releases/download/(b\d+)", r"pi-coding-agent@([\d.]+)"):
            self.assertIn(re.search(pattern, runtime)[1], text)

    def test_duel_shortcuts_stay_available(self):
        self.prepare(True)
        commands = json.loads((self.stage / "keys.json").read_text())["layout:yorha"]
        self.assertEqual(commands["ctrl-shift-1"], "yorha.work")
        self.assertEqual(commands["ctrl-shift-r"], "yorha.review")
        self.assertIn("duelEnabled = true", (self.stage / "mods/yorha/local.js").read_text())
        self.assertEqual(json.loads((self.stage / "yorha-tools/profile.json").read_text()), {"duel": True})

    def test_personal_data_source_rejects_integrations_and_ignores_sibling_repos(self):
        self.prepare(False)
        for project in (self.projects / "inside", self.home / "outside"):
            (project / ".git").mkdir(parents=True)
            (project / ".git/HEAD").write_text("ref: refs/heads/main\n")

        def query(action):
            return json.loads(subprocess.check_output(
                [sys.executable, "-I", self.stage / "mods/yorha/source.py", self.projects, action],
                env={"HOME": str(self.home)}, timeout=5))

        self.assertEqual([repo["repo"] for repo in query("repos")], ["inside"])
        for action in ("linear", "linear-detail", "linear-states", "linear-status", "review-target", "reviews"):
            self.assertEqual(query(action), {"error": "Action unavailable for this profile."})

    def test_personal_cleanup_excludes_sibling_git_registrations(self):
        inside = self.projects / "inside"
        outside = self.home / "outside"
        for repo in (inside, outside):
            (repo / ".git/worktrees").mkdir(parents=True)
        with (patch.object(cleanup, "active_paths", return_value=set()),
              patch.object(cleanup, "registered", return_value=[]) as registered,
              patch.object(cleanup, "default_tip", return_value="tip")):
            cleanup.scan(self.projects, include_siblings=False)
            registered.assert_called_once_with(inside)
            registered.reset_mock()
            cleanup.scan(self.projects, include_siblings=True)
            self.assertEqual({args.args[0] for args in registered.call_args_list}, {inside, outside})

    def test_doctor_optional_checks_and_exit_codes(self):
        def diagnose(*flags):
            stream = io.StringIO()
            with (patch.object(sys, "argv", ["doctor.py", "--json", "--project-root", str(self.projects), *flags]),
                  patch.object(doctor.shutil, "which", return_value="/bin/command"),
                  patch.object(doctor, "executable", return_value=True),
                  patch.object(subprocess, "run", side_effect=AssertionError("Unexpected launch")),
                  contextlib.redirect_stdout(stream)):
                result = doctor.main()
            return result, json.loads(stream.getvalue())

        code, result = diagnose()
        self.assertEqual(code, 0)
        self.assertNotIn("duel", result)
        self.assertNotIn("video", result)
        self.assertTrue(result["worktrees"])
        self.assertEqual(diagnose("--require", "worktrees")[0], 1)
        (self.projects / ".codex/worktrees").mkdir(parents=True)
        self.assertEqual(diagnose("--require", "worktrees")[0], 0)
        self.assertEqual(diagnose("--require", "pi")[0], 1)
        self.assertEqual(diagnose("--require", "opencode")[0], 1)
        (self.profile / "keys.json").unlink()
        self.assertEqual(diagnose()[0], 1)
        self.assertFalse((self.home / ".local").exists())

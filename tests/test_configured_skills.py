from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from knowledge import configure, resources

COMMUNICATION_OVERRIDES = [f"ENGINEERING_OUTPUT_{key}" for key in ("THEME", "INTENSITY", "ART", "PROFANITY")]


class ConfiguredSkillsTest(unittest.TestCase):
    def test_named_skills_and_only_communication_preferences_reach_both_harnesses(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=home))
        self.enterContext(patch.dict("os.environ", XDG_CONFIG_HOME=str(home / ".config"),
                                    **dict.fromkeys(COMMUNICATION_OVERRIDES, "")))
        for relative in (".agents/skills/cute-slack", ".codex/skills/cute-slack", ".codex/skills/output-theme",
                         ".claude/skills/linear-issue-standards"):
            path = home / relative
            path.mkdir(parents=True)
            (path / "SKILL.md").write_text("guide")
        preferences = home / ".config/engineering-plugins/config.toml"
        preferences.parent.mkdir(parents=True)
        preferences.write_text('[communication]\ntheme="nier-automata"\n[private]\nvalue="fixture"')
        for pi in (False, True):
            config = home / str(pi)
            config.mkdir()
            mounts, flags = [], []
            if pi:
                configure(home, config, mounts, flags)
                paths = flags
            else:
                _, skills, _ = resources(home, config, mounts)
                paths = skills.values()
            for name in ("output-theme", "cute-slack", "linear-issue-standards"):
                self.assertIn("/guides/installed/" + name, paths)
            self.assertIn(home / ".codex/skills/cute-slack", mounts)
            self.assertNotIn(preferences, mounts)
            self.assertEqual((config / "communication.toml").read_text(), '[communication]\ntheme = "nier-automata"\n')

    def test_both_harnesses_receive_user_and_enabled_plugin_guides(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=home))
        for relative in (".agents/skills/shared", ".claude/skills/shared", ".codex/skills/a",
                         ".claude/skills/b", ".agents/skills/synced/account/c",
                         ".codex/plugins/cache/team/extra/1.0.0/skills/d",
                         ".codex/plugins/cache/team/unused/1.0.0/skills/excluded"):
            folder = home / relative
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text("guide")
        (home / ".codex/config.toml").write_text('[plugins."extra@team"]\nenabled=true\n')
        for pi in [True, False]:
            config = home / str(pi)
            config.mkdir()
            mounts, flags = [], []
            if pi:
                configure(home, config, mounts, flags)
                self.assertIn("/guides/installed-skills", flags)
            else:
                _, skills, _ = resources(home, config, mounts, "/workspace/project")
                self.assertIn("installed-skills", skills)
            catalog = (config / "skill-catalog/SKILL.md").read_text()
            self.assertNotIn("excluded", catalog)
            for name in ("shared", "a", "b", "c", "d"):
                target = "/guides/installed/" + name
                self.assertEqual(catalog.count(target + "/SKILL.md"), 1)
                self.assertEqual(mounts[mounts.index(target) - 2], "--ro-bind")

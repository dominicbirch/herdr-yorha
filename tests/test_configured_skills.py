from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from knowledge import configure, resources


class ConfiguredSkillsTest(unittest.TestCase):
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

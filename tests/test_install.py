import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from install import install, stage_codex_icon


class InstallTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.stage = Path(tmp.name) / "stage"
        for root in (self.home, self.stage):
            (root / "mods/yorha").mkdir(parents=True)
        (self.home / "keys.json").write_text("old")
        (self.home / "shared.json").write_text("private")
        (self.stage / "keys.json").write_text("new")
        (self.stage / "mods/yorha/main.js").write_text("board")
        (self.stage / "mods/yorha/gpui-kit.d.ts").write_text("generated")

    def apply(self, check=False):
        with contextlib.redirect_stdout(io.StringIO()):
            install(self.home, self.stage, check)

    def test_dry_run(self):
        self.apply(check=True)
        self.assertEqual((self.home / "keys.json").read_text(), "old")
        self.assertFalse((self.home / "backups").exists())

    def test_backup_and_repeat(self):
        self.apply()
        self.apply()
        backup, = (self.home / "backups").iterdir()
        self.assertEqual((backup / "keys.json").read_text(), "old")
        self.assertIn("mods/yorha/main.js", (backup / "added-files.json").read_text())
        self.assertEqual((self.home / "keys.json").read_text(), "new")
        self.assertEqual((self.home / "shared.json").read_text(), "private")
        self.assertFalse((self.home / "mods/yorha/gpui-kit.d.ts").exists())

    def test_reject_link_before_changes(self):
        (self.home / "mods/yorha/main.js").symlink_to(self.home / "shared.json")
        with self.assertRaises(ValueError):
            self.apply()
        self.assertEqual((self.home / "keys.json").read_text(), "old")
        self.assertEqual((self.home / "shared.json").read_text(), "private")

    def test_codex_icon_preserves_other_settings_and_survives_reinstall(self):
        programs = {"programs": {"codex": {"run": ["custom"], "tint": True}, "claude": {"name": "Claude"}}}
        (self.home / "programs.json").write_text(json.dumps(programs))
        icon = self.home / "desktop.png"
        icon.write_bytes(b"\x89PNG\r\n\x1a\nexample")
        path = stage_codex_icon(self.home, self.stage, icon)
        self.apply()
        self.assertEqual((self.home / path).read_bytes(), icon.read_bytes())
        programs["programs"]["codex"].update(icon=path, tint=False)
        self.assertEqual(json.loads((self.home / "programs.json").read_text()), programs)
        self.assertEqual(stage_codex_icon(self.home, self.stage, None), path)

    def test_stock_install_without_artwork(self):
        self.assertEqual(stage_codex_icon(self.home, self.stage, None), "icons/codex.svg")
        self.assertFalse((self.stage / "programs.json").exists())

    def test_reject_non_png(self):
        with self.assertRaises(ValueError):
            stage_codex_icon(self.home, self.stage, self.home / "keys.json")
        self.assertFalse((self.stage / "programs.json").exists())

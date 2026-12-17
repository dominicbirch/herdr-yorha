import contextlib
import io
from pathlib import Path
import tempfile
import unittest

from install import install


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

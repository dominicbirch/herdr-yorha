import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from install import ROOT, install, stage_agent_icons, stage_layout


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
        path = stage_agent_icons(self.home, self.stage, codex=icon)["codex"]
        self.apply()
        self.assertEqual((self.home / path).read_bytes(), icon.read_bytes())
        programs["programs"]["codex"].update(icon=path, tint=False)
        self.assertEqual(json.loads((self.home / "programs.json").read_text()), programs)
        self.assertEqual(stage_agent_icons(self.home, self.stage)["codex"], path)

    def test_stock_install_without_artwork(self):
        self.assertEqual(stage_agent_icons(self.home, self.stage)["codex"], "icons/codex.svg")
        self.assertFalse((self.stage / "programs.json").exists())
        stage_layout(self.home, self.stage)
        path = "layouts/yorha.json"
        self.assertEqual(json.loads((self.stage / path).read_text()), json.loads((ROOT / path).read_text()))

    def test_wallpaper_is_optional_and_preserves_the_saved_switch(self):
        source = self.home / "portrait.jpg"
        source.write_bytes(b"\xff\xd8\xffportrait")
        settings = self.home / "settings.json"
        settings.write_text('{"layouts":{"yorha":{"wallpaper":false}}}')
        path = "layouts/yorha.json"
        stage_layout(self.home, self.stage, source)
        self.apply()
        layout = json.loads((self.home / path).read_text())
        switch = layout["options"].pop("wallpaper")
        self.assertEqual(layout, json.loads((ROOT / path).read_text()))
        self.assertEqual(switch["kind"], "switch")
        self.assertEqual(list(switch["set"]), ["on"])
        on = switch["set"]["on"]
        backdrop = on["board"]["background"]
        self.assertEqual(on["main"]["background"], backdrop)
        self.assertEqual(backdrop["fit"], "cover")
        self.assertLess(on["root"]["terminal_opacity"], 1)
        self.assertEqual((self.home / backdrop["image"]).read_bytes(), source.read_bytes())
        with tempfile.TemporaryDirectory() as fresh:
            stage_layout(self.home, Path(fresh))
            self.assertEqual((Path(fresh) / path).read_bytes(), (self.home / path).read_bytes())
            self.assertFalse((Path(fresh) / "settings.json").exists())
        self.assertFalse(json.loads(settings.read_text())["layouts"]["yorha"]["wallpaper"])

    def test_missing_wallpaper_restores_solid_layout_on_update(self):
        source = self.home / "landscape.png"
        source.write_bytes(b"\x89PNG\r\n\x1a\nlandscape")
        stage_layout(self.home, self.stage, source)
        self.apply()
        image, = (self.home / "backgrounds").iterdir()
        self.assertEqual(image.suffix, ".png")
        image.unlink()
        stage_layout(self.home, self.stage)
        self.assertNotIn("wallpaper", json.loads((self.stage / "layouts/yorha.json").read_text())["options"])

    def test_reject_non_image_wallpaper(self):
        with self.assertRaises(ValueError):
            stage_layout(self.home, self.stage, self.home / "keys.json")
        self.assertFalse((self.stage / "backgrounds").exists())

    def test_changed_artwork_gets_a_new_path_for_herdr_image_cache(self):
        icon = self.home / "desktop.png"
        icon.write_bytes(b"\x89PNG\r\n\x1a\nfirst")
        original = stage_agent_icons(self.home, self.stage, codex=icon)["codex"]
        self.assertEqual(stage_agent_icons(self.home, self.stage, codex=icon)["codex"], original)
        icon.write_bytes(b"\x89PNG\r\n\x1a\nsecond")
        self.assertNotEqual(stage_agent_icons(self.home, self.stage, codex=icon)["codex"], original)

    def test_both_desktop_icons_share_one_program_config(self):
        codex = self.home / "chatgpt.png"
        claude = self.home / "claude-desktop.png"
        codex.write_bytes(b"\x89PNG\r\n\x1a\nopenai")
        claude.write_bytes(b"\x89PNG\r\n\x1a\nanthropic")
        paths = stage_agent_icons(self.home, self.stage, codex=codex, claude=claude)
        self.apply()
        programs = json.loads((self.home / "programs.json").read_text())["programs"]
        for key, source in (("codex", codex), ("claude", claude)):
            self.assertEqual(programs[key], {"icon": paths[key], "tint": False})
            self.assertEqual((self.home / paths[key]).read_bytes(), source.read_bytes())
        self.assertEqual(stage_agent_icons(self.home, self.stage), paths)

    def test_reject_non_png(self):
        with self.assertRaises(ValueError):
            stage_agent_icons(self.home, self.stage, claude=self.home / "keys.json")
        self.assertFalse((self.stage / "programs.json").exists())

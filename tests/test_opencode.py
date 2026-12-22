import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import harness
import knowledge
import yorha


class OpenCodeTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = self.folder / "source"
        self.project.mkdir()
        self.enterContext(patch.object(Path, "cwd", return_value=self.project))
        self.enterContext(patch.object(Path, "home", return_value=self.folder))
        self.enterContext(patch.object(harness, "memory", return_value=[(1, "synthetic note")]))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def test_missing_binary_fails_before_inference(self):
        with patch.object(harness, "OPENCODE", self.folder / "missing"), patch.object(harness, "language_model") as start:
            with self.assertRaisesRegex(ValueError, "evil-opencode"):
                harness.opencode("kimi", "")
            start.assert_not_called()

    def test_only_local_provider_and_read_only_workspace(self):
        (self.project / "opencode.json").write_text("invalid")
        plugin = self.folder / ".codex/plugins/cache/engineering-plugins/coding-standards/1.0.0"
        for name in knowledge.RULE_FILES:
            (plugin / name).parent.mkdir(parents=True, exist_ok=True)
            (plugin / name).write_text("### CS-1 Test")

        def inspect(argv, *, check, env):
            self.assertTrue(check)
            self.assertIn("--unshare-all", argv)
            self.assertNotIn("--bind", argv)
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertEqual(env, {})
            self.assertIn("--clearenv", argv)
            self.assertNotIn("--dev-bind", argv)
            self.assertEqual(argv[argv.index("HOME") + 1], "/home")
            self.assertEqual(argv[argv.index("--chdir") + 1], "/workspace")
            self.assertEqual(argv[argv.index(self.project) + 1], "/workspace/project")
            self.assertEqual(argv[-2:], ["--", "--share"])
            folder = Path(argv[argv.index("/config") - 1])
            config = json.loads((folder / "opencode.json").read_text())
            self.assertEqual(config["enabled_providers"], ["yorha"])
            self.assertEqual(config["model"], "yorha/kimi")
            self.assertEqual(config["small_model"], "yorha/kimi")
            local = config["provider"]["yorha"]
            self.assertEqual(local["options"]["baseURL"], "http://127.0.0.1:8701/v1")
            self.assertEqual(list(local["models"]), ["kimi"])
            self.assertEqual(config["share"], "disabled")
            self.assertEqual(config["permission"]["*"], "deny")
            self.assertEqual(set(config["mcp"]), {"standards"})
            self.assertIn("synthetic note", (folder / "instructions.md").read_text())

        with (patch.object(harness, "OPENCODE", Path(sys.executable)),
              patch.dict(os.environ, OPENAI_API_KEY="test-value"),
              patch.object(harness, "language_model") as start,
              patch.object(harness.subprocess, "run", side_effect=inspect) as run):
            start.return_value.__enter__.return_value = self.folder / "model.sock"
            harness.opencode("kimi", "--share")
            run.assert_called_once()
            start.assert_called_once_with("kimi", 16384, "off")

    def test_long_context_reaches_provider_and_inference_for_both_harnesses(self):
        (self.folder / "pi/node_modules/.bin").mkdir(parents=True)
        (self.folder / "pi/node_modules/.bin/pi").touch()

        def inspect(argv, **kwargs):
            config = next(Path(source) for flag, source, target in zip(argv, argv[1:], argv[2:])
                          if flag in ("--bind", "--ro-bind") and target == "/config")
            if (config / "models.json").exists():
                model = json.loads((config / "models.json").read_text())["providers"]["yorha"]["models"][0]
                self.assertEqual(model["contextWindow"], 32768)
                self.assertEqual(model["maxTokens"], 5632)
            else:
                model = json.loads((config / "opencode.json").read_text())["provider"]["yorha"]["models"]["qwen"]
                self.assertEqual(model["limit"]["context"], 32768)
                self.assertEqual(model["limit"]["output"], 5632)

        for agent in ("opencode", "pi"):
            with (self.subTest(agent=agent), patch.object(harness, "OPENCODE", Path(sys.executable)),
                  patch.object(harness, "DATA", self.folder), patch.object(harness, "language_model") as start,
                  patch.object(harness.subprocess, "run", side_effect=inspect) as run,
                  patch.object(sys, "argv", ["yorha", agent, "--reasoning", "high", "--context", "32768", "qwen", "task"])):
                start.return_value.__enter__.return_value = self.folder / "model.sock"
                yorha.main()
                run.assert_called_once()
                start.assert_called_once_with("qwen", 32768, "high")

    def test_unsupported_models_and_write_flags_are_rejected(self):
        for args in (["--edit", "qwen"], ["hosted/model"], ["--context", "32768", "kimi"]):
            with patch.object(sys, "argv", ["yorha", "opencode", *args]), self.assertRaises(SystemExit) as error:
                yorha.main()
            self.assertEqual(error.exception.code, 2)

    def test_local_menu_inventory_does_not_require_global_pi_or_opencode(self):
        for file in ["pi/node_modules/.bin/pi", "llama/llama-server", "evil-opencode"]:
            path = self.folder / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch(mode=0o700)
        with (patch.object(harness, "DATA", self.folder),
              patch.object(harness, "OPENCODE", self.folder / "evil-opencode")):
            self.assertEqual(harness.available(), ["pi", "opencode"])
            (self.folder / "evil-opencode").unlink()
            self.assertEqual(harness.available(), ["pi"])
            (self.folder / "llama/llama-server").unlink()
            self.assertEqual(harness.available(), [])

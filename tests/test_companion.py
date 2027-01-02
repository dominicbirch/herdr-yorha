import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import companion


class LocalCompanionTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.command = self.directory / "local assistant"
        self.command.write_text("#!/bin/bash\nexit 0\n")
        self.command.chmod(0o700)
        self.profile = self.directory / "profile.json"

    def test_explicit_work_installation_survives_upgrade_and_disables_on_profile_change(self):
        initial = companion.configure(self.profile, True, self.command)
        self.profile.write_text(json.dumps(initial))
        self.assertEqual(companion.executable(self.profile), self.command)
        self.assertEqual(companion.configure(self.profile, True), initial)
        self.assertEqual(companion.configure(self.profile, True, remove=True), {"duel": True})
        self.assertEqual(companion.configure(self.profile, False), {"duel": False})
        self.profile.write_text(json.dumps({**initial, "duel": False}))
        self.assertIsNone(companion.executable(self.profile))

    def test_changed_linked_or_other_writable_program_is_refused(self):
        initial = companion.configure(self.profile, True, self.command)
        self.profile.write_text(json.dumps(initial))
        self.command.write_text("replaced")
        self.assertIsNone(companion.executable(self.profile))
        with self.assertRaises(ValueError):
            companion.launch(self.profile, False)
        link = self.directory / "linked"
        link.symlink_to(self.command)
        with self.assertRaises(ValueError):
            companion.configure(self.profile, True, link)
        self.command.chmod(0o777)
        with self.assertRaises(ValueError):
            companion.configure(self.profile, True, self.command)

    def test_pet_only_passes_fixed_arguments_and_preserves_no_host_account_tokens(self):
        self.profile.write_text(json.dumps(companion.configure(self.profile, True, self.command)))
        with patch.dict(os.environ, ANTHROPIC_API_KEY="demo", BASH_ENV="/tmp/demo"), patch("os.execve") as invoke:
            companion.launch(self.profile, True, "off")
        executable, args, env = invoke.call_args.args
        self.assertEqual(executable, self.command)
        self.assertEqual(args, [str(self.command), "chat", "--pet"])
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertNotIn("BASH_ENV", env)
        self.assertEqual(env["LOCAL_REASONING"], "off")

    def test_standalone_questions_do_not_touch_project_notes(self):
        from tools import yorha

        with (patch.object(yorha, "memory", side_effect=AssertionError),
              patch.object(yorha, "complete", return_value="reply") as complete,
              patch("sys.argv", ["yorha", "ask", "qwen", "--no-memory"]),
              patch("sys.stdin.read", return_value="check a patch"),
              patch("builtins.print") as show):
            yorha.main()
            self.assertEqual(complete.call_args.args[1][-1], {"role": "user", "content": "check a patch"})
            show.assert_called_once_with("reply", flush=True)

    def test_thinking_reserves_space_for_the_answer_and_never_prints_the_trace(self):
        from tools import yorha
        import models

        result = {"choices": [{"message": {"content": "Just the answer", "reasoning_content": "private"}}]}
        for mode, limit in [("high", 4096), ("low", 1024), ("off", 0)]:
            with (patch.object(models, "gpu"), patch.object(models, "server") as start,
                  patch.object(models, "request", return_value=result) as request,
                  patch("sys.argv", ["yorha", "ask", "--reasoning", mode, "--no-memory", "qwen", "test"]),
                  patch("builtins.print") as show):
                yorha.main()
                flags = start.call_args.args[1]
                self.assertEqual(flags[flags.index("--reasoning")+1], "on" if limit else "off")
                if limit:
                    self.assertEqual(flags[flags.index("--reasoning-effort")+1], mode)
                    self.assertEqual(flags[flags.index("--reasoning-budget")+1], str(limit))
                    self.assertEqual(flags[flags.index("--reasoning-format")+1], "deepseek")
                self.assertEqual(request.call_args.args[2]["max_tokens"], 1536+limit)
                show.assert_called_with("Just the answer", flush=True)

    def test_unsupported_reasoning_never_starts_the_model(self):
        from tools import yorha

        for command in ["ask", "chat", "pi", "opencode"]:
            with (patch.object(yorha, "complete") as request,
                  patch("sys.argv", ["yorha", command, "--reasoning", "high", "nemochonk", "sample"]),
                  self.assertRaises(SystemExit) as failure):
                yorha.main()
            self.assertEqual(failure.exception.code, 2)
            request.assert_not_called()

    def test_invalid_profile_shape_only_disables_the_companion(self):
        for value in ([], None, 1, "settings"):
            self.profile.write_text(json.dumps(value))
            self.assertIsNone(companion.executable(self.profile))
            with self.assertRaises(ValueError):
                companion.configure(self.profile, True)

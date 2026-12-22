import contextlib
import io
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from install import install
from tools import pair_chat


class PairChatTest(unittest.TestCase):
    def test_each_folder_has_its_own_stable_session(self):
        first = pair_chat.session_name(Path("/work/one/My App"))
        self.assertRegex(first, r"^pair-my-app-[0-9a-f]{6}$")
        self.assertEqual(first, pair_chat.session_name(Path("/work/one/My App")))
        self.assertNotEqual(first, pair_chat.session_name(Path("/work/two/My App")))

    def test_nested_agents_do_not_inherit_the_desktop_terminal(self):
        with patch.dict(os.environ, HC_TERMINAL_ID="t1", HERDR_ENV="1", EDITOR="vi"):
            env = pair_chat.Session(Path("/work")).env
        self.assertFalse([key for key in env if key.startswith(("HC_", "HERDR_"))])
        self.assertEqual(env["EDITOR"], "vi")

    def test_running_group_is_reopened_without_starting_another(self):
        with (patch.object(pair_chat.Session, "agents", return_value=[{"name": "codex"}]),
              patch.object(pair_chat.Session, "start") as start,
              patch.object(pair_chat.Session, "open_chat") as open_chat,
              patch.object(pair_chat.sp, "run") as attach):
            pair_chat.main()
        start.assert_not_called()
        open_chat.assert_not_called()
        attach.assert_called_once()

    def test_installed_launcher_is_executable(self):
        with tempfile.TemporaryDirectory() as folder:
            home, stage = Path(folder, "home"), Path(folder, "stage")
            home.mkdir()
            (stage / "yorha-tools").mkdir(parents=True)
            (stage / "yorha-tools/pair_chat.py").write_text("#!/usr/bin/python3\n")
            with contextlib.redirect_stdout(io.StringIO()):
                install(home, stage, False)
            mode = (home / "yorha-tools/pair_chat.py").stat().st_mode
        self.assertTrue(mode & stat.S_IXUSR)


if __name__ == "__main__":
    unittest.main()

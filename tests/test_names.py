import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from tools import names


class SessionNames(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.enterContext(patch.dict(os.environ, CODEX_HOME=temp.name, CLAUDE_CONFIG_DIR=temp.name))
        self.db = sqlite3.connect(self.home / "state_5.sqlite")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE threads(id, name, cwd, originator, archived, agent_path)")
        self.locks = set()
        self.enterContext(patch.object(names, "writer_threads", return_value=self.locks))

    def thread(self, name, cwd="/work", archived=0, agent=None):
        key = str(uuid4())
        self.db.execute("INSERT INTO threads VALUES (?, ?, ?, 'codex-tui', ?, ?)", (key, name, cwd, archived, agent))
        self.db.commit()
        self.locks.add(key)
        return key

    def test_codex_requires_one_active_writer_in_the_exact_checkout(self):
        self.thread("Sample", archived=1)
        self.thread("Sample", cwd="/other")
        self.thread("Sample", agent="/child")
        self.locks.remove(self.thread("Sample"))
        key = self.thread("Sample")
        self.assertEqual(names.codex_thread(self.home, 42, "Sample", "/work"), key)
        self.thread("Sample")
        with self.assertRaises(ValueError):
            names.codex_thread(self.home, 42, "Sample", "/work")

    def test_old_title_after_rename_requires_a_matching_process_and_saved_name(self):
        key = self.thread("Before")
        live = {"title": "⠋ Before | work", "cwd": "/work", "pid": 42}
        receipt = self.home / "receipt"
        with patch.object(names, "foreground", return_value=(42, "11")):
            session, identity = names.identify("codex", live)
            receipt.write_text(json.dumps(dict(identity=identity, thread=session, saved=names.digest("After"))))
            self.db.execute("UPDATE threads SET name='After'")
            self.db.commit()
            self.assertEqual(names.identify("codex", live, receipt)[0], key)
            with patch.object(names, "foreground", return_value=(42, "12")), self.assertRaises(ValueError):
                names.identify("codex", live, receipt)
            self.db.execute("UPDATE threads SET name='Other'")
            self.db.commit()
            self.thread("Before")
            with self.assertRaises(ValueError):
                names.identify("codex", live, receipt)

    def test_claude_session_matches_pid_and_start_time(self):
        registry = self.home / "sessions"
        registry.mkdir()
        session = str(uuid4())
        (registry / "42.json").write_text(json.dumps(dict(pid=42, procStart=456, sessionId=session)))
        self.assertEqual(names.claude_session(42, "456"), session)
        with self.assertRaises(ValueError):
            names.claude_session(42, "123")

    def test_stale_tab_label_does_not_override_a_new_pane_title(self):
        pane = dict(id="p", type="block", title="New", content={"terminal": "t1"})
        layout = {"spaces": [{"tabs": [dict(id="a", root=pane, name="Old")]}]}
        with (patch.object(names, "rpc", return_value={"value": layout}),
              patch.object(names, "rename_codex") as apply, self.assertRaises(ValueError)):
            names.rename("t1", "codex", "Old", "a", "p")
        apply.assert_not_called()

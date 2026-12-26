"""_save_turn must not publish over a chat_history.json it could not read (#134).

Run:  python test_chat_history_no_wipe.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_hist_")

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import assistant

SEED = {"u1": [{"role": "user", "content": "hi"},
               {"role": "assistant", "content": "hello"}],
        "u2": [{"role": "user", "content": "spx?"},
               {"role": "assistant", "content": "flat"}]}


class HistoryNoWipe(unittest.TestCase):
    def setUp(self):
        assistant.HISTORY_FILE.write_text(json.dumps(SEED), encoding="utf-8")

    def _save(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assistant._save_turn("u3", "q", "a")
        return buf.getvalue()

    def test_unreadable_file_is_kept(self):
        before = assistant.HISTORY_FILE.read_text(encoding="utf-8")
        real = Path.read_text

        def flaky(self, *a, **k):
            if self == assistant.HISTORY_FILE:
                raise PermissionError("WinError 5 access denied")
            return real(self, *a, **k)

        with mock.patch.object(Path, "read_text", flaky):
            out = self._save()
        self.assertIn("not saved", out)
        self.assertEqual(assistant.HISTORY_FILE.read_text(encoding="utf-8"), before)

    def test_corrupt_file_is_kept(self):
        assistant.HISTORY_FILE.write_text('{"u1": [', encoding="utf-8")
        self._save()
        self.assertEqual(assistant.HISTORY_FILE.read_text(encoding="utf-8"), '{"u1": [')

    def test_normal_save_keeps_others(self):
        self._save()
        data = json.loads(assistant.HISTORY_FILE.read_text(encoding="utf-8"))
        self.assertEqual(sorted(data), ["u1", "u2", "u3"])

    def test_reader_still_tolerant(self):
        assistant.HISTORY_FILE.write_text('{"u1": [', encoding="utf-8")
        self.assertEqual(assistant._load_history(), {})


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

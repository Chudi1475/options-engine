"""An append after a torn JSONL line keeps its own row (issue #116).

append_text wrote in "a" mode without checking the file's last byte, so the
first row appended after a writer was cut off mid line was glued onto the
fragment: the append reported ok and the row could never be read back.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["BOT_TEST_MODE"] = "1"
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="kelbot_torn_"))

import storage_io  # noqa: E402


class AppendAfterTornLine(unittest.TestCase):
    def setUp(self):
        self.p = Path(tempfile.mkdtemp(prefix="kelbot_torn_")) / "rows.jsonl"

    def test_new_row_survives_a_torn_tail(self):
        self.p.write_text('{"n": 1}\n{"n": 2, "cut')
        self.assertTrue(storage_io.append_jsonl(self.p, {"n": 3}).ok)
        res = storage_io.read_jsonl(self.p)
        self.assertEqual(res.value, [{"n": 1}, {"n": 3}])
        self.assertEqual(res.status, "corrupt")   # the fragment still shows
        self.assertTrue(self.p.read_text().endswith('"cut\n{"n": 3}\n'))

    def test_clean_file_gets_no_blank_line(self):
        self.p.write_text('{"n": 1}\n')
        storage_io.append_jsonl(self.p, {"n": 2})
        self.assertEqual(self.p.read_text(), '{"n": 1}\n{"n": 2}\n')

    def test_missing_and_empty_files_unchanged(self):
        storage_io.append_jsonl(self.p, {"n": 1})
        self.assertEqual(self.p.read_text(), '{"n": 1}\n')
        q = self.p.with_name("empty.jsonl")
        q.write_text("")
        storage_io.append_jsonl(q, {"n": 1})
        self.assertEqual(q.read_text(), '{"n": 1}\n')

    def test_two_appends_after_a_tear(self):
        self.p.write_text('{"n": 1')
        storage_io.append_jsonl(self.p, {"n": 2})
        storage_io.append_jsonl(self.p, {"n": 3})
        self.assertEqual(storage_io.read_jsonl(self.p).value,
                         [{"n": 2}, {"n": 3}])


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

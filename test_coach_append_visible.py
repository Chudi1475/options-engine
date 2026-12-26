"""coach._jl_append says when a row was not saved (issue #124).

It used to swallow OSError with a bare pass, so a lost review or proposal
sighting left no trace. It now appends through storage_io and prints a line.
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_coachap_")

import coach  # noqa: E402


class CoachAppendVisible(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="kelbot_coachap_"))

    def test_row_format_unchanged(self):
        p = self.dir / "rows.jsonl"
        coach._jl_append(p, {"date": "2026-12-20", "key": "k"})
        self.assertEqual(p.read_text(), '{"date": "2026-12-20", "key": "k"}\n')

    def test_failed_write_is_reported(self):
        p = self.dir / "coach_reviews.jsonl"
        p.mkdir()                      # any append here must fail
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            coach._jl_append(p, {"date": "2026-12-20"})
        self.assertIn("coach_reviews.jsonl row not saved", buf.getvalue())


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

"""A deep review whose trade_reviews.jsonl row did not land must not write
its lesson, or the retry next night stacks a second copy (#130).

Run:  python test_learn_review_append.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
_TMP = tempfile.mkdtemp(prefix="kelbot_learn_rev_")
os.environ["DATA_DIR"] = _TMP

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import learn
import positions as poslib
import storage_io
import assistant


def _rows(p):
    p = Path(p)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


class ReviewAppend(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp(dir=_TMP))
        learn.REVIEWS_FILE = d / "trade_reviews.jsonl"
        learn.LESSONS_LOG = d / "lessons.jsonl"
        learn.LESSONS_DIGEST = d / "lessons_digest.md"
        p = poslib.Position(id="T-1", date="2026-09-04", time_et="09:50:01",
                            ticker="SPX", direction="call", right="C",
                            strike=7745.0, expiry="2026-09-04",
                            entry_mid=7.85, entry_source="quote")
        p.state, p.final_pnl_pct, p.paper = "closed", -50.0, False
        book = poslib.PositionBook()
        book.positions = [p]
        learn.PositionBook = lambda *a, **k: book
        self.env = mock.patch.dict(os.environ, {"API_MODE": "full"})
        self.env.start()
        self.patches = [
            mock.patch.object(assistant, "enabled", lambda: True),
            mock.patch.object(assistant, "cooldown_left_s", lambda: 0),
            mock.patch.object(assistant, "complete", lambda s, u, **k: (
                '{"why": "the retest failed", "cause": "setup", '
                '"cause_detail": "", "lesson": "wait for the retest to hold"}')),
        ]
        for x in self.patches:
            x.start()

    def tearDown(self):
        for x in self.patches:
            x.stop()
        self.env.stop()

    def _run(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            n = learn.review_history()
        return n, buf.getvalue()

    def test_failed_review_append_holds_lesson_and_retry_is_single(self):
        real = storage_io.append_jsonl
        reviews = str(learn.REVIEWS_FILE)

        def flaky(path, rec, *a, **k):
            if str(path) == reviews:
                return storage_io.WriteResult(False, "lock_timeout", 0, 0,
                                              "busy", Path(path))
            return real(path, rec, *a, **k)

        with mock.patch.object(storage_io, "append_jsonl", flaky):
            n, out = self._run()
        self.assertEqual(n, 0)
        self.assertIn("NOT saved", out)
        self.assertEqual(_rows(learn.LESSONS_LOG), [])

        n, _ = self._run()   # next night, disk is fine
        self.assertEqual(n, 1)
        self.assertEqual(len(_rows(learn.REVIEWS_FILE)), 1)
        self.assertEqual(len(_rows(learn.LESSONS_LOG)), 1)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

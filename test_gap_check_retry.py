"""A failed SPX gap read is retried, not cached as 'no gap' all day (#107).

Run:  python test_gap_check_retry.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_gap_")

import contextlib
import io
import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

import scanner

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 22, 9, 50, tzinfo=ET)


def daily(last_day, open_, prev_close):
    idx = pd.to_datetime(["2026-12-18", last_day])
    return pd.DataFrame({"Open": [100.0, open_], "Close": [prev_close, 101.0]},
                        index=idx)


class GapRetry(unittest.TestCase):
    def setUp(self):
        self.real = scanner.yf.download
        self.svc = scanner.Service.__new__(scanner.Service)

    def tearDown(self):
        scanner.yf.download = self.real

    def call(self, frame):
        scanner.yf.download = lambda *a, **k: frame
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            gap = self.svc.gap_up_pct(NOW)
        return gap, out.getvalue()

    def test_empty_frame_is_logged_and_retried(self):
        gap, log = self.call(pd.DataFrame())
        self.assertIsNone(gap)
        self.assertIn("gap check failed (0 daily bars came back)", log)
        # next scan reads again and gets the real gap
        gap, log = self.call(daily("2026-12-22", 101.5, 100.0))
        self.assertAlmostEqual(gap, 1.5)

    def test_failure_logged_once_per_day(self):
        self.call(pd.DataFrame())
        _, log = self.call(pd.DataFrame())
        self.assertEqual(log, "")

    def test_yesterdays_bar_is_not_todays_open(self):
        gap, log = self.call(daily("2026-12-21", 103.0, 100.0))
        self.assertIsNone(gap)
        self.assertIn("latest daily bar is 2026-12-21, not today", log)

    def test_good_read_is_cached(self):
        self.call(daily("2026-12-22", 102.0, 100.0))
        gap, _ = self.call(pd.DataFrame())          # would fail if re-read
        self.assertAlmostEqual(gap, 2.0)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

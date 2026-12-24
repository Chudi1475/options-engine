"""The legacy recap grader must expire a 0DTE at the day's real bell (#185).

Run:  python test_recap_legacy_half_day.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_recaphalf_")

import sys
import unittest
from unittest import mock

import pandas as pd

import recap

YEAR_MIN = 365 * 24 * 60


def run_day(day, last_bar):
    idx = pd.date_range(f"{day} 10:05", f"{day} {last_bar}", freq="5min",
                        tz=recap.ET)
    bars = pd.DataFrame({"Close": [600.0] * len(idx)}, index=idx)
    rec = {"date": day, "time": "10:00:00", "direction": "call",
           "spot": 600.0, "strike": 600.0}
    seen = []

    def fake_bs(spot, strike, T, sigma, right):
        seen.append(T)
        return 5.0

    with mock.patch.object(recap, "bs_price", fake_bs), \
            mock.patch.object(recap, "realized_vol", lambda *a: 0.2):
        recap.grade_alert(rec, bars, None,
                          {"target_pct": 900.0, "stop_pct": -99.0})
    return seen


class LegacyHalfDay(unittest.TestCase):
    def test_half_day_last_bar_has_minutes_left_not_hours(self):
        seen = run_day("2026-11-27", "12:55")
        self.assertAlmostEqual(seen[-1] * YEAR_MIN, 5, places=3)

    def test_regular_day_unchanged(self):
        seen = run_day("2026-12-23", "15:55")
        self.assertAlmostEqual(seen[-1] * YEAR_MIN, 5, places=3)
        self.assertAlmostEqual(seen[0] * YEAR_MIN, 360, places=3)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

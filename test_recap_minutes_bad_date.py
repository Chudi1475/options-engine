"""Recap: _minutes_between (from #273) must not raise on a date it cannot
parse. A stop whose exit date is garbage crashed position_story with
ValueError, which takes down the whole recap message. It now falls back to
the same-day clock gap, as if no dates were given. Display only.

Run:  python test_recap_minutes_bad_date.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_minbad_")

import sys
import unittest

import positions
import recap


def stopped(exit_date):
    p = positions.Position(
        id="w", date="2026-12-28", time_et="10:20:00", ticker="TSLA",
        direction="put", right="P", strike=450.0, expiry="2027-01-08",
        entry_mid=5.0, entry_source="quote", stop_pct=-50)
    p.state, p.final_pnl_pct, p.mfe_pct = "closed", -50.0, 4.0
    p.final_exit = {"time": "09:40:00", "pct": -50.0, "reason": "stop",
                    "date": exit_date}
    return p


class MinutesBadDate(unittest.TestCase):
    def test_bad_exit_date_same_day_gap(self):
        self.assertEqual(recap._minutes_between(
            "10:20:00", "11:00:00", "2026-12-28", "garbage"), 40)

    def test_bad_entry_date_same_day_gap(self):
        self.assertEqual(recap._minutes_between(
            "10:20:00", "11:00:00", "nope", "2026-12-30"), 40)

    def test_non_string_date(self):
        self.assertEqual(recap._minutes_between(
            "10:20:00", "11:00:00", "2026-12-28", 12345), 40)

    def test_good_dates_unchanged(self):
        self.assertEqual(recap._minutes_between(
            "10:20:00", "09:40:00", "2026-12-28", "2026-12-30"), 2 * 1440 - 40)
        self.assertEqual(recap._minutes_between("10:20:00", "11:00:00"), 40)

    def test_story_does_not_crash(self):
        v, s = recap.position_story(stopped("garbage"))
        self.assertEqual(v, "WRONG ❌")
        self.assertIn("It hit the -50% stop at 8:40 AM CT.", s)

    def test_story_good_later_day_unchanged(self):
        s = recap.position_story(stopped("2026-12-30"))[1]
        self.assertIn("ran out of gas", s)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

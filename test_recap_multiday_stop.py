"""Recap: a stop on a later day than the entry is never "right away".

A weekly opened Monday 10:20 ET and stopped Wednesday 09:40 ET used to be
measured as -40 minutes (clock times only) and got the "flipped against us
almost right away" story. The gap now spans the real dates.

Run:  python test_recap_multiday_stop.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_recapmulti_")

import sys
import unittest

import positions
import recap


def stopped(entry_date, entry_t, exit_date, exit_t):
    p = positions.Position(
        id="w", date=entry_date, time_et=entry_t, ticker="TSLA",
        direction="put", right="P", strike=450.0, expiry="2027-01-08",
        entry_mid=5.0, entry_source="quote", stop_pct=-50)
    p.state = "closed"
    p.final_pnl_pct = -50.0
    p.mfe_pct = 4.0
    p.final_exit = {"time": exit_t, "pct": -50.0, "reason": "stop"}
    if exit_date is not None:
        p.final_exit["date"] = exit_date
    return p


class MultiDayStop(unittest.TestCase):
    def test_minutes_span_days(self):
        self.assertEqual(recap._minutes_between(
            "10:20:00", "09:40:00", "2026-12-28", "2026-12-30"),
            2 * 24 * 60 - 40)

    def test_minutes_same_day_unchanged(self):
        self.assertEqual(recap._minutes_between("10:00:00", "10:20:00"), 20)
        self.assertEqual(recap._minutes_between(
            "10:00:00", "10:20:00", "2026-12-28"), 20)

    def test_later_day_stop_not_right_away(self):
        _, story = recap.position_story(
            stopped("2026-12-28", "10:20:00", "2026-12-30", "09:40:00"))
        self.assertNotIn("right away", story)
        self.assertIn("ran out of gas", story)

    def test_same_day_quick_stop_still_right_away(self):
        _, story = recap.position_story(
            stopped("2026-12-28", "10:20:00", "2026-12-28", "10:35:00"))
        self.assertIn("right away", story)

    def test_exit_without_date_falls_back_to_entry_day(self):
        _, story = recap.position_story(
            stopped("2026-12-28", "10:20:00", None, "10:35:00"))
        self.assertIn("right away", story)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

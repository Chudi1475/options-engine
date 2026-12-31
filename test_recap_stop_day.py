"""Recap: a stop on a later day than the alert names that day (#315).

"It hit the -50% stop at 8:40 AM CT" for a weekly texted Monday and stopped
Wednesday reads like the stop came before the alert. The line now says
"at Wed 8:40 AM CT". Same-day stops are unchanged. Display only.

Run:  python test_recap_stop_day.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_stopday_")

import sys
import unittest

import positions
import recap


def stopped(exit_date="2026-12-30", exit_t="09:40:00", half=None):
    p = positions.Position(
        id="w", date="2026-12-28", time_et="10:20:00", ticker="TSLA",
        direction="put", right="P", strike=450.0, expiry="2027-01-08",
        entry_mid=5.0, entry_source="quote", stop_pct=-50)
    p.state, p.final_pnl_pct, p.mfe_pct = "closed", -50.0, 4.0
    p.final_exit = {"time": exit_t, "pct": -50.0, "reason": "stop"}
    if exit_date is not None:
        p.final_exit["date"] = exit_date
    if half is not None:
        p.half_exit = half
        p.final_pnl_pct = -12.5
    return p


class StopDay(unittest.TestCase):
    def story(self, p):
        return recap.position_story(p)[1]

    def test_later_day_stop_names_the_day(self):
        self.assertIn("It hit the -50% stop at Wed 8:40 AM CT.",
                      self.story(stopped()))

    def test_same_day_stop_unchanged(self):
        s = self.story(stopped("2026-12-28", "11:00:00"))
        self.assertIn("It hit the -50% stop at 10:00 AM CT.", s)
        self.assertNotIn("Mon", s)

    def test_undated_exit_unchanged(self):
        self.assertIn("It hit the -50% stop at 8:40 AM CT.",
                      self.story(stopped(None)))

    def test_half_then_stop_names_each_leg_day(self):
        s = self.story(stopped(half={"date": "2026-12-29", "time": "11:00:00",
                                     "pct": 25.0}))
        self.assertIn("We banked HALF at +25% at Tue 10:00 AM CT, then the "
                      "rest hit the -50% stop at Wed 8:40 AM CT.", s)

    def test_half_same_day_and_undated(self):
        s = self.story(stopped(half={"time": "11:00:00", "pct": 25.0}))
        self.assertIn("at +25% at 10:00 AM CT, then", s)
        self.assertIn("stop at Wed 8:40 AM CT.", s)

    def test_bad_date_falls_back(self):
        self.assertEqual(recap._t_on("09:40:00", "not-a-date", "2026-12-28"),
                         "8:40 AM CT")
        self.assertEqual(recap._t_on("09:40:00", "2026-12-30", None),
                         "8:40 AM CT")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

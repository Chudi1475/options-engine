"""Recap: a clock time that will not parse ('10:20', None, garbage) must not
raise out of _t / _minutes_between and take down the whole recap. #323 made a
bad DATE fall back; a bad TIME still raised ValueError/TypeError from
strptime. It now reads 'an unknown time' and the gap is unknown (None).
Display only.

Run:  python test_recap_bad_clock.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_badclock_")

import socket
import sys
import unittest


def _no_network(*a, **k):
    raise RuntimeError("network blocked in test")


socket.socket.connect = _no_network

import positions
import recap


def stopped(entry_t, exit_t, exit_date="2026-12-28"):
    p = positions.Position(
        id="w", date="2026-12-28", time_et=entry_t, ticker="TSLA",
        direction="put", right="P", strike=450.0, expiry="2027-01-08",
        entry_mid=5.0, entry_source="quote", stop_pct=-50)
    p.state, p.final_pnl_pct, p.mfe_pct = "closed", -50.0, 4.0
    p.final_exit = {"time": exit_t, "pct": -50.0, "reason": "stop",
                    "date": exit_date}
    return p


class BadClock(unittest.TestCase):
    def test_t_bad_clock(self):
        for bad in ("10:42", "garbage", None, 1042):
            self.assertEqual(recap._t(bad), "an unknown time")

    def test_t_good_clock_unchanged(self):
        self.assertEqual(recap._t("10:42:15"), "9:42 AM CT")

    def test_t_on_bad_clock_other_day(self):
        self.assertEqual(recap._t_on("9:40", "2026-12-30", "2026-12-28"),
                         "an unknown time")

    def test_minutes_between_bad_clock(self):
        self.assertIsNone(recap._minutes_between("10:20", "11:00:00"))
        self.assertIsNone(recap._minutes_between(
            "10:20:00", None, "2026-12-28", "2026-12-30"))

    def test_minutes_between_good_unchanged(self):
        self.assertEqual(recap._minutes_between("10:20:00", "11:00:00"), 40)

    def test_story_bad_exit_clock(self):
        verdict, story = recap.position_story(stopped("10:20:00", "9:40"))
        self.assertIn("WRONG", verdict)
        self.assertIn("stop at an unknown time", story)

    def test_story_bad_entry_clock(self):
        verdict, story = recap.position_story(stopped("10:20", "10:40:00"))
        self.assertIn("9:40 AM CT", story)
        self.assertNotIn("right away", story)

    def test_story_good_clock_unchanged(self):
        verdict, story = recap.position_story(stopped("10:20:00", "10:40:00"))
        self.assertIn("9:40 AM CT", story)
        self.assertIn("right away", story)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

"""Recap: a runner stopped after half was banked tells both legs (#226).

Run:  python test_recap_stop_after_half.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_recaphalf_")

import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import positions
import recap

ET = ZoneInfo("America/New_York")


def new_pos():
    return positions.Position(
        id="r", date="2026-09-14", time_et="10:00:00", ticker="SPY",
        direction="call", right="C", strike=640.0, expiry="2026-09-18",
        entry_mid=1.0, entry_source="quote", paper=False)


def step(p, pct, hh, mm):
    positions.step(p, datetime(2026, 9, 14, hh, mm, tzinfo=ET),
                   1.0 * (1 + pct / 100), "quote", None, False,
                   positions.DEFAULT_OLD_BRACKET, True)


class StopAfterHalf(unittest.TestCase):
    def test_winning_half_then_stop(self):
        p = new_pos()
        step(p, 80, 10, 30)
        step(p, -60, 11, 15)
        self.assertEqual(p.final_exit["reason"], "stop")
        verdict, story = recap.position_story(p)
        self.assertEqual(verdict, "RIGHT ✅")
        self.assertIn("banked HALF at +80% at 9:30 AM CT", story)
        self.assertIn("the rest hit the -50% stop at 10:15 AM CT", story)
        self.assertIn("Whole trade: +10%", story)
        for wrong in ("Why it failed", "kept a bad trade small",
                      "half-target matters", "trailed the rest"):
            self.assertNotIn(wrong, story)

    def test_losing_half_then_stop(self):
        p = new_pos()
        step(p, 30, 10, 30)
        step(p, -60, 11, 15)
        verdict, story = recap.position_story(p)
        self.assertEqual(verdict, "WRONG ❌")
        self.assertIn("Whole trade: -15%", story)

    def test_plain_stop_unchanged(self):
        p = new_pos()
        step(p, -60, 10, 20)
        _, story = recap.position_story(p)
        self.assertIn("It hit the -50% stop at 9:20 AM CT", story)
        self.assertIn("Why it failed", story)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

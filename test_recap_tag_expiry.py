"""Recap: 'trailed the rest' only on a runner that was trailed out (#240).

Run:  python test_recap_tag_expiry.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_recaptag_")

import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import config
import positions
import recap

ET = ZoneInfo("America/New_York")
TRAILED = "trailed the rest"


def new_pos(expiry="2026-09-14"):
    return positions.Position(
        id="t", date="2026-09-14", time_et="10:00:00", ticker="SPY",
        direction="call", right="C", strike=640.0, expiry=expiry,
        entry_mid=1.0, entry_source="quote", paper=False)


def step(p, mark, hh, mm):
    positions.step(p, datetime(2026, 9, 14, hh, mm, tzinfo=ET), mark,
                   "quote", None, False, positions.DEFAULT_OLD_BRACKET, True)


class TrailedTag(unittest.TestCase):
    def test_bell_close_after_half_is_not_trailed(self):
        p = new_pos()
        step(p, 1.4, 10, 30)      # +40%: half sold
        step(p, 1.5, 15, 0)
        step(p, 1.5, 16, 0)       # bell: expiry close
        self.assertEqual(p.final_exit["reason"], "expiry close")
        verdict, story = recap.position_story(p)
        self.assertEqual(verdict, "RIGHT ✅")
        self.assertIn("ran into the closing bell", story)
        self.assertNotIn(TRAILED, story)

    def test_give_back_after_half_still_says_trailed(self):
        p = new_pos(expiry="2026-09-18")
        step(p, 1.4, 10, 30)      # +40%: half sold
        step(p, 1.9, 11, 0)       # peak +90%
        drop = 1.9 - config.RUNNER_GIVEBACK_PCT / 100 - 0.01
        step(p, drop, 11, 30)     # gives back past the trail
        self.assertEqual(p.final_exit["reason"], "runner give-back")
        _, story = recap.position_story(p)
        self.assertIn(TRAILED, story)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

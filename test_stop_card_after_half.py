"""Stop card after a half exit names the banked half and the whole trade (#244).

Run:  python test_stop_card_after_half.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_stopcard_")

import sys
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import cards
import positions

ET = ZoneInfo("America/New_York")


def new_pos():
    return positions.Position(
        id="s", date="2026-09-14", time_et="10:00:00", ticker="SPY",
        direction="call", right="C", strike=640.0, expiry="2026-09-18",
        entry_mid=1.0, entry_source="quote", paper=False)


def step(p, mark, hh, mm):
    return positions.step(p, datetime(2026, 9, 14, hh, mm, tzinfo=ET), mark,
                          "quote", None, False,
                          positions.DEFAULT_OLD_BRACKET, True)


class StopCardAfterHalf(unittest.TestCase):
    def test_runner_stop_names_half_and_whole_trade(self):
        p = new_pos()
        step(p, 1.8, 10, 30)               # +80%: half sold
        ev = step(p, 0.4, 11, 15)          # -60%: runner stopped
        self.assertEqual(ev[0]["type"], "stop")
        text = cards.stop_card(p, ev[0])
        self.assertIn("🛑 STOP: SELL EVERYTHING", text)
        self.assertIn("Half was already banked at +80%", text)
        self.assertIn("sells the remaining half", text)
        self.assertIn("Whole trade: about +10%", text)
        self.assertEqual(round(p.final_pnl_pct), 10)
        self.assertNotIn("\u2014", text)

    def test_plain_stop_unchanged(self):
        p = new_pos()
        ev = step(p, 0.4, 10, 20)
        text = cards.stop_card(p, ev[0])
        self.assertNotIn("Half was already banked", text)
        self.assertNotIn("Whole trade", text)
        self.assertIn("That hits the -50% hard stop.", text)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

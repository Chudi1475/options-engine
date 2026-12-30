"""A card quoting a backtest run under other exits says so (#101).

Run:  python test_card_bracket_note.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_bracket_note_")

import sys
import unittest

import config
import positions
import scoreboard

SETUP = {"win_rate": 78.3, "expectancy_pct": 25.9, "trades": 60,
         "start": "2025-01-02", "end": "2026-06-30", "avg_win_pct": 40.0,
         "avg_loss_pct": -70.1}


def report(**rules):
    return {"rules": rules, "per_setup": {"SPY:call": dict(SETUP)}}


def label(rep):
    book = positions.PositionBook.__new__(positions.PositionBook)
    book.positions = []
    return scoreboard.stats_for_card("SPY", "call", book, None, rep)["label"]


class BracketNote(unittest.TestCase):
    def test_drifted_stop_is_named(self):
        rep = report(tp_half_pct=config.TP_HALF_PCT, stop_pct=config.STOP_PCT - 20,
                     runner_giveback_pct=config.RUNNER_GIVEBACK_PCT)
        self.assertIn(f"measured under stop {config.STOP_PCT - 20:g}; the bot "
                      f"now trades stop {config.STOP_PCT:g}", label(rep))

    def test_matching_rules_add_nothing(self):
        rep = report(tp_half_pct=config.TP_HALF_PCT, stop_pct=config.STOP_PCT,
                     runner_giveback_pct=config.RUNNER_GIVEBACK_PCT)
        self.assertNotIn("measured under", label(rep))

    def test_no_declared_rules_add_nothing(self):
        self.assertNotIn("measured under",
                         label({"per_setup": {"SPY:call": dict(SETUP)}}))

    def test_stats_themselves_unchanged(self):
        rep = report(stop_pct=config.STOP_PCT - 20)
        book = positions.PositionBook.__new__(positions.PositionBook)
        book.positions = []
        s = scoreboard.stats_for_card("SPY", "call", book, None, rep)
        self.assertEqual((s["win_rate"], s["ev_pct"]), (78.3, 25.9))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

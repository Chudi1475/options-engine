"""Weekly scoreboard: a tie names no winner, and counts of one are singular.
Run: python test_weekly_tie_plural.py
"""
import os; os.environ["BOT_TEST_MODE"] = "1"
import sys
import tempfile
import unittest
from datetime import date

os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import positions  # noqa: E402
import scoreboard  # noqa: E402


def _p(pid, day, final, old):
    p = positions.Position(id=pid, date=day, time_et="10:00:00", ticker="SPY",
                           direction="call", right="C", strike=600, expiry=day,
                           entry_mid=2.0, entry_source="quote", stop_pct=-50)
    p.state = "closed"
    p.final_pnl_pct = final
    p.final_exit = {"date": day, "time": "11:00:00", "pct": final, "reason": "stop"}
    p.old_rules = {"status": "closed", "exit_pct": old}
    p.old_bracket = {"target_pct": 10, "stop_pct": -60}
    return p


def _report(*ps):
    b = positions.PositionBook.__new__(positions.PositionBook)
    b.positions = list(ps)
    return scoreboard.weekly_report(b, None, None, date(2026, 12, 31))


class WeeklyTiePlural(unittest.TestCase):
    def test_tie_names_no_winner(self):
        txt = _report(_p("a", "2026-12-28", -50.0, -50.0),
                      _p("b", "2026-12-29", 10.0, 10.4))
        self.assertNotIn("rules by 0 points", txt)
        self.assertIn("a tie", txt)

    def test_exact_zero_is_tie(self):
        txt = _report(_p("a", "2026-12-28", 10.0, 10.0))
        self.assertIn("a tie", txt)
        self.assertNotIn("NEW rules by", txt)

    def test_one_point_singular(self):
        txt = _report(_p("a", "2026-12-28", 11.0, 10.0))
        self.assertIn("NEW rules by 1 point", txt)
        self.assertNotIn("1 points", txt)

    def test_old_wins_plural(self):
        txt = _report(_p("a", "2026-12-28", -50.0, 10.0))
        self.assertIn("OLD rules by 60 points", txt)

    def test_singular_counts(self):
        txt = _report(_p("a", "2026-12-28", -50.0, -60.0),
                      _p("b", "2026-12-29", 10.0, 10.0))
        self.assertIn("Signals this week: 2 (1 win, 1 loss)", txt)
        one = _report(_p("a", "2026-12-28", 10.0, 10.0))
        self.assertIn("ALL-TIME: 1 signal since", one)
        self.assertIn("(1 win, 0 losses)", one)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

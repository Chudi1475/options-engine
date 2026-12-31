"""Weekly scoreboard: an alert still open is not "nothing passed the filter",
and a trade alerted last week that closed this week is reported.
Run: python test_weekly_open_carried.py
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


def _pos(pid, day, ticker="TSLA", strike=450):
    p = positions.Position(id=pid, date=day, time_et="10:20:00", ticker=ticker,
                           direction="put", right="P", strike=strike,
                           expiry="2027-01-08", entry_mid=5.0,
                           entry_source="quote", stop_pct=-50)
    p.last_mark_pct = 8.0
    return p


def _book(*ps):
    b = positions.PositionBook.__new__(positions.PositionBook)
    b.positions = list(ps)
    return b


def _close(p, day, pct):
    p.state = "closed"
    p.final_pnl_pct = pct
    p.final_exit = {"date": day, "time": "11:00:00", "pct": pct, "reason": "stop"}


class WeeklyOpenCarried(unittest.TestCase):
    def test_open_alert_is_not_nothing_passed(self):
        txt = scoreboard.weekly_report(_book(_pos("a", "2026-12-23")),
                                       None, None, date(2026, 12, 24))
        self.assertNotIn("Nothing passed the filter", txt)
        self.assertIn("Signals this week: 1", txt)
        self.assertIn("still open with no result yet", txt)

    def test_open_alongside_graded(self):
        done = _pos("b", "2026-12-21", "QCOM", 170)
        _close(done, "2026-12-21", 20.0)
        txt = scoreboard.weekly_report(_book(done, _pos("a", "2026-12-23")),
                                       None, None, date(2026, 12, 24))
        self.assertIn("1 more is still open with no result yet.", txt)

    def test_carried_close_reported(self):
        p = _pos("a", "2026-12-23")
        _close(p, "2026-12-29", -50.0)
        txt = scoreboard.weekly_report(_book(p), None, None, date(2027, 1, 1))
        self.assertIn("Closed this week from earlier weeks", txt)
        self.assertIn("TSLA 450 put (texted 12/23, closed -50%)", txt)

    def test_carried_unpriced_and_no_exit_date(self):
        p = _pos("a", "2026-12-23")
        p.state = "closed"
        p.final_exit = {"date": "2026-12-29", "time": "16:00:00", "pct": None}
        legacy = _pos("c", "2026-12-22", "AAPL", 250)
        legacy.state = "closed"
        legacy.final_pnl_pct = 10.0
        legacy.final_exit = None
        txt = scoreboard.weekly_report(_book(p, legacy), None, None,
                                       date(2027, 1, 1))
        self.assertIn("TSLA 450 put (texted 12/23, closed without a price", txt)
        self.assertNotIn("AAPL 250 put (texted", txt)

    def test_close_in_entry_week_not_carried(self):
        p = _pos("a", "2026-12-28")
        _close(p, "2026-12-29", -50.0)
        txt = scoreboard.weekly_report(_book(p), None, None, date(2027, 1, 1))
        self.assertNotIn("Closed this week from earlier weeks", txt)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

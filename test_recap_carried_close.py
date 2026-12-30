"""The daily recap reports a multi-day trade on the day it closes (#256).

Run:  python test_recap_carried_close.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_carried_")

import sys
import unittest
from datetime import date

import positions
import recap


def pos(pid, day="2026-12-21", expiry="2026-12-24"):
    return positions.Position(
        id=pid, date=day, time_et="10:00:00", ticker="TSLA", direction="put",
        right="P", strike=400.0, expiry=expiry, entry_mid=2.00,
        entry_source="quote", paper=False)


def book_of(*ps):
    b = positions.PositionBook.__new__(positions.PositionBook)
    b.positions = list(ps)
    return b


def given_back(pid, exit_day):
    p = pos(pid)
    p.half_exit = {"date": "2026-12-22", "time": "10:30:00", "pct": 30.0,
                   "mark": 2.60}
    p.final_exit = {"date": exit_day, "time": "11:15:00", "pct": 12.0,
                    "mark": 2.24, "reason": "runner give-back"}
    p.final_pnl_pct, p.state = 21.0, "closed"
    return p


class CarriedClose(unittest.TestCase):
    def test_closed_today_is_reported(self):
        lines = recap.carried_lines(book_of(given_back("a", "2026-12-23")),
                                    date(2026, 12, 23))
        text = "\n".join(lines)
        self.assertIn("CARRIED OVER, CLOSED TODAY:", text)
        self.assertIn("TSLA 400 PUT (texted Mon 9:00 AM CT): WE WERE RIGHT", text)
        self.assertIn("Whole trade: +21%", text)

    def test_closed_on_another_day_is_not(self):
        b = book_of(given_back("a", "2026-12-22"))
        self.assertEqual(recap.carried_lines(b, date(2026, 12, 23)), [])

    def test_todays_own_alerts_and_undated_rows_stay_out(self):
        today = given_back("t", "2026-12-23")
        today.date = "2026-12-23"                 # listed under OUR ALERTS TODAY
        legacy = given_back("l", "2026-12-23")
        del legacy.final_exit["date"]             # written before #254
        self.assertEqual(recap.carried_lines(book_of(today, legacy),
                                             date(2026, 12, 23)), [])

    def test_still_open_from_earlier(self):
        p = pos("o")
        p.last_mark_pct, p.state = 8.0, "open"
        text = "\n".join(recap.carried_lines(book_of(p), date(2026, 12, 23)))
        self.assertIn("STILL OPEN FROM EARLIER: TSLA 400 put (texted Mon, +8%)",
                      text)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

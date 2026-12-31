"""A carried trade that closed on a day whose recap never went out is graded
once, in the next recap that does (#311). Display only.

Run:  python test_recap_missed_day_close.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_missed_close_")

import sys
import unittest
from datetime import date, datetime

import config
import positions
import recap


def weekly(pid="w", day="2026-12-21", expiry="2026-12-22"):
    p = positions.Position(
        id=pid, date=day, time_et="10:00:00", ticker="TSLA", direction="put",
        right="P", strike=400.0, expiry=expiry, entry_mid=2.00,
        entry_source="quote", paper=False)
    p.last_mark_pct, p.last_mark_source = 15.0, "quote"
    return p


def book_of(*ps):
    b = positions.PositionBook.__new__(positions.PositionBook)
    b.positions = list(ps)
    return b


WED = date(2026, 12, 23)


class MissedDayClose(unittest.TestCase):
    def settled_book(self):
        # Mon alert, expiry Tue, bot down Tue, Wed catch-up recap at 16:20
        b = book_of(weekly())
        recap.settle_for_recap(b, WED, datetime(2026, 12, 23, 16, 20))
        self.assertEqual(b.positions[0].final_exit["date"], "2026-12-22")
        return b

    def test_closed_on_missed_day_is_reported(self):
        text = "\n".join(recap.carried_lines(self.settled_book(), WED,
                                             "2026-12-21"))
        self.assertIn("CARRIED OVER, CLOSED ON A DAY I SENT NO RECAP:", text)
        self.assertIn("TSLA 400 PUT (texted Mon 9:00 AM CT, closed Tue 12/22, "
                      "a day my recap did not go out): WE WERE RIGHT", text)
        self.assertIn("never saw the close", text)
        self.assertNotIn("STILL OPEN", text)
        self.assertNotIn("CLOSED TODAY", text)

    def test_reported_once(self):
        # Tue's recap DID go out: Tue's own recap carried it, not Wed's
        b = self.settled_book()
        self.assertEqual(recap.carried_lines(b, WED, "2026-12-22"), [])
        self.assertEqual(recap.carried_lines(b, WED, "2026-12-23"), [])

    def test_unknown_last_sent_lists_nothing_for_gap(self):
        b = self.settled_book()
        for v in (None, "", {"x": 1}, "garbage"):
            self.assertEqual(recap.carried_lines(b, WED, v), [], v)

    def test_same_day_trade_on_missed_day(self):
        # a 0DTE alerted and closed Tue, with Tue's recap missed
        p = weekly("z", day="2026-12-22", expiry="2026-12-22")
        p.final_exit = {"date": "2026-12-22", "time": "11:00:00", "pct": -50.0,
                        "mark": 1.0, "reason": "stop"}
        p.final_pnl_pct, p.state = -50.0, "closed"
        text = "\n".join(recap.carried_lines(book_of(p), WED, "2026-12-21"))
        self.assertIn("(texted Tue 9:00 AM CT, closed Tue 12/22, a day my "
                      "recap did not go out): WE WERE WRONG", text)

    def test_closed_today_unchanged(self):
        p = weekly(expiry="2026-12-24")
        p.final_exit = {"date": "2026-12-23", "time": "11:00:00", "pct": 20.0,
                        "mark": 2.4, "reason": "runner give-back"}
        p.half_exit = {"date": "2026-12-22", "time": "10:30:00", "pct": 30.0}
        p.final_pnl_pct, p.state = 25.0, "closed"
        text = "\n".join(recap.carried_lines(book_of(p), WED, "2026-12-21"))
        self.assertIn("CARRIED OVER, CLOSED TODAY:", text)
        self.assertNotIn("NO RECAP", text)

    def test_carried_lines_is_read_only(self):
        b = self.settled_book()
        before = repr(vars(b.positions[0]))
        recap.carried_lines(b, WED, "2026-12-21")
        self.assertEqual(repr(vars(b.positions[0])), before)
        self.assertFalse(config.POSITIONS_FILE.exists())


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

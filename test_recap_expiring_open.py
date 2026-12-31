"""Recap: an open position that expires today, and catch-up settles.

(A) At the 16:05 recap a 0DTE whose close was not seen yet used to say
"This one doesn't expire today", which is false. It now says it expires
today and will be graded once the close is seen.
(C) A catch-up recap after the settle time only settled positions alerted
on the recap day, so a weekly alerted Monday that expired today stayed
"STILL OPEN FROM EARLIER". Every open alert day is now swept (in memory).

Run:  python test_recap_expiring_open.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_recapexp_")

import sys
import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

import positions
import recap

ET = ZoneInfo("America/New_York")


def pos(i, d, exp, mark=12.0):
    p = positions.Position(
        id=i, date=d, time_et="10:00:00", ticker="SPY", direction="call",
        right="C", strike=600.0, expiry=exp, entry_mid=2.0,
        entry_source="quote", stop_pct=-50)
    p.last_mark_pct = mark
    p.last_mark = 2.2
    return p


def book_of(*ps):
    book = positions.PositionBook.__new__(positions.PositionBook)
    book.positions = list(ps)
    return book


class ExpiringOpenWording(unittest.TestCase):
    def test_0dte_open_at_1605_does_not_say_not_today(self):
        a = pos("a", "2026-12-30", "2026-12-30")
        book = book_of(a)
        recap.settle_for_recap(book, date(2026, 12, 30),
                               datetime(2026, 12, 30, 16, 5, tzinfo=ET))
        self.assertNotEqual(a.state, "closed")   # waits for settle_after
        verdict, story = recap.position_story(a, date(2026, 12, 30))
        self.assertTrue(verdict.startswith("STILL OPEN"))
        self.assertNotIn("doesn't expire today", story)
        self.assertIn("expires today", story)
        self.assertIn("grade it once", story)

    def test_default_session_is_alert_day(self):
        _, story = recap.position_story(pos("a", "2026-12-30", "2026-12-30"))
        self.assertIn("expires today", story)

    def test_weekly_open_before_expiry_unchanged(self):
        _, story = recap.position_story(
            pos("w", "2026-12-28", "2027-01-08"), date(2026, 12, 30))
        self.assertIn("doesn't expire today", story)
        self.assertIn("hard stop is -50%", story)

    def test_malformed_expiry_keeps_old_wording(self):
        p = pos("m", "2026-12-30", "not-a-date")
        _, story = recap.position_story(p, date(2026, 12, 30))
        self.assertIn("doesn't expire today", story)


class CatchUpSettlesEarlierDays(unittest.TestCase):
    def test_earlier_weekly_expiring_today_is_settled(self):
        today = pos("c0", "2026-12-30", "2026-12-30")
        weekly = pos("c1", "2026-12-28", "2026-12-30")
        later = pos("c2", "2026-12-28", "2027-01-08")
        book = book_of(today, weekly, later)
        session = date(2026, 12, 30)
        recap.settle_for_recap(book, session,
                               datetime(2026, 12, 30, 17, 0, tzinfo=ET))
        self.assertEqual(today.state, "closed")
        self.assertEqual(weekly.state, "closed")
        self.assertNotEqual(later.state, "closed")
        lines = recap.carried_lines(book, session)
        text = "\n".join(lines)
        self.assertIn("CARRIED OVER, CLOSED TODAY:", text)
        still = [ln for ln in lines if ln.startswith("STILL OPEN FROM")]
        self.assertEqual(len(still), 1)
        self.assertIn("(texted Mon", still[0])
        self.assertEqual(still[0].count("SPY 600 call"), 1)  # only c2

    def test_no_settle_before_settle_after_same_day(self):
        weekly = pos("c1", "2026-12-28", "2026-12-30")
        book = book_of(weekly)
        recap.settle_for_recap(book, date(2026, 12, 30),
                               datetime(2026, 12, 30, 16, 5, tzinfo=ET))
        self.assertNotEqual(weekly.state, "closed")

    def test_settle_is_in_memory_only(self):
        weekly = pos("c1", "2026-12-28", "2026-12-30")
        book = book_of(weekly)
        book.save = lambda *a, **k: self.fail("recap settle must not save")
        recap.settle_for_recap(book, date(2026, 12, 30),
                               datetime(2026, 12, 30, 17, 0, tzinfo=ET))
        self.assertEqual(weekly.state, "closed")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

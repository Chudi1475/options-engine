"""Recap names the next real session, not a closed 'tomorrow' (#228).

Run:  python test_recap_next_session.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_recapnext_")

import sys
import unittest
from datetime import date
from types import SimpleNamespace

import recap


class NextSession(unittest.TestCase):
    def test_midweek_is_tomorrow(self):
        self.assertEqual(recap.next_session_word(date(2026, 12, 21)),
                         "Tomorrow")

    def test_friday_names_monday(self):
        self.assertEqual(recap.next_session_word(date(2026, 12, 18)),
                         "Monday")

    def test_before_a_holiday_skips_it(self):
        # Thu Dec 24 2026: Christmas Friday is closed
        self.assertEqual(recap.next_session_word(date(2026, 12, 24)),
                         "Monday")
        # the Wednesday before Thanksgiving
        self.assertEqual(recap.next_session_word(date(2026, 11, 25)),
                         "Friday")

    def test_bad_input_falls_back(self):
        self.assertEqual(recap.next_session_word(None), "Tomorrow")
        self.assertEqual(recap.next_session_word("junk"), "Tomorrow")

    def test_retally_line_uses_it(self):
        book = SimpleNamespace(positions=[])
        orig = recap.__dict__.get("retally_lines")
        import scoreboard
        real = scoreboard.all_setup_records
        scoreboard.all_setup_records = lambda b: {
            "SPX:call": {"trades": 1, "wins": 1, "win_rate": 100.0,
                         "first_date": "2026-12-01", "ungraded": 0}}
        try:
            text = "\n".join(orig(book, date(2026, 12, 18)))
        finally:
            scoreboard.all_setup_records = real
        self.assertIn("Monday's card on any of these", text)
        self.assertNotIn("Tomorrow's card", text)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

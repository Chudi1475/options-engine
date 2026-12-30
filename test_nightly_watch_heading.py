"""Nightly review: the watch heading names the next real session (#242).

Run:  python test_nightly_watch_heading.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_nightlywatch_")

import sys
import unittest

import learn


def message(session):
    record = {"day_name": "x", "market": "", "trades": [],
              "session": session}
    lesson = {"watch_tomorrow": "be picky at the open"}
    return learn._owner_message(record, lesson)


class WatchHeading(unittest.TestCase):
    def test_weeknight_says_tomorrow(self):
        self.assertIn("WATCH TOMORROW: be picky", message("2026-12-21"))

    def test_friday_says_monday(self):
        self.assertIn("WATCH MONDAY: be picky", message("2026-12-18"))

    def test_before_thanksgiving_says_friday(self):
        self.assertIn("WATCH FRIDAY: be picky", message("2026-11-25"))

    def test_christmas_eve_says_monday(self):
        self.assertIn("WATCH MONDAY: be picky", message("2026-12-24"))

    def test_missing_session_falls_back(self):
        self.assertIn("WATCH TOMORROW: be picky", message(None))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

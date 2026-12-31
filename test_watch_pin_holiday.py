"""The pinned watch line must last through the session it was written for.

The nightly review's watch_tomorrow is pinned at the top of the lessons
digest as a FOR TODAY line until its target session has passed. The target
used to be the next WEEKDAY, ignoring market holidays, while the owner's text
names the next real session. So the 2026-12-31 review (owner text: WATCH
MONDAY) showed its line as FOR TODAY on the Jan 1 holiday and was gone by
Monday 2027-01-04, the very session it was written for. The same happened on
every holiday eve. The pin now expires after market_calendar.next_trading_day.

    python test_watch_pin_holiday.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_watch_pin_")

import json  # noqa: E402
import sys  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime  # noqa: E402

import learn  # noqa: E402

WATCH = "fade the first push if SPX gaps"


def _digest_on(day):
    learn.et_now = lambda: datetime.fromisoformat(
        day + "T09:30").replace(tzinfo=learn.ET)
    learn._rebuild_digest()
    return learn.LESSONS_DIGEST.read_text(encoding="utf-8")


class WatchPinHoliday(unittest.TestCase):
    def setUp(self):
        self._et_now = learn.et_now

    def tearDown(self):
        learn.et_now = self._et_now

    def _log(self, session):
        learn.LESSONS_LOG.write_text(json.dumps(
            {"session": session, "lessons": ["a lesson"],
             "watch_tomorrow": WATCH}) + "\n", encoding="utf-8")

    def test_holiday_eve_pin_lasts_through_target_session(self):
        # Thu 2026-12-31 review; Fri Jan 1 is a holiday, the next session
        # is Mon 2027-01-04, which the owner text calls WATCH MONDAY.
        self._log("2026-12-31")
        self.assertIn("WATCH MONDAY", learn._owner_message(
            {"day_name": "Thu 12/31", "market": "", "trades": [],
             "session": "2026-12-31"}, {"watch_tomorrow": WATCH}))
        txt = _digest_on("2027-01-04")
        self.assertIn("FOR TODAY", txt)
        self.assertIn(WATCH, txt)
        txt = _digest_on("2027-01-05")
        self.assertNotIn("FOR TODAY", txt)
        self.assertNotIn(WATCH, txt)

    def test_ordinary_weekday_pin(self):
        # Tue 2026-06-09 review targets Wed 2026-06-10 and is gone Thursday
        self._log("2026-06-09")
        self.assertIn(WATCH, _digest_on("2026-06-10"))
        self.assertNotIn(WATCH, _digest_on("2026-06-11"))

    def test_friday_pin_survives_weekend(self):
        self._log("2026-06-12")
        self.assertIn(WATCH, _digest_on("2026-06-15"))
        self.assertNotIn(WATCH, _digest_on("2026-06-16"))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

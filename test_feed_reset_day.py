"""The feed-health marks must reset when the trading day changes.

reset_day() cleared skipped_today and daily_closes but kept _last_feed_ok,
_last_feed_try, _feed_warned and _feed_none_warned from the day before. On a
long-lived daemon the next morning's dead feed was then timed from yesterday's
last good bar ("returned nothing for ~1075 min"), the 16:05 all-clear said
"feed OK (last 02:55 PM CT)" with yesterday's time, and the "no market data
has loaded yet" warning could never fire again.

    python test_feed_reset_day.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_feed_reset_day_")

import sys  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime  # noqa: E402
from unittest.mock import Mock  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

import pandas as pd  # noqa: E402

import config  # noqa: E402
import scanner  # noqa: E402

ET = ZoneInfo("America/New_York")
BARS = pd.DataFrame({"Close": [1.0]})


def make_service():
    svc = scanner.Service(dry_run=False)
    svc.dms = []
    svc._hb_owner = svc.dms.append
    svc.recorder_health = lambda now: None
    svc.health_stamp = lambda now: None
    svc.book = Mock(for_date=lambda d: [])
    return svc


def poll(svc, now):
    svc._bars_cache.clear()
    svc.get_bars("SPY", now)
    svc.health_check(now)


class FeedResetDay(unittest.TestCase):
    def setUp(self):
        config.state_set("hb_warned", {})  # the all-clear is once a day
        self.svc = make_service()
        # Tuesday: the feed works; last good fetch 15:55 ET
        self.svc.feed = Mock(today_bars=lambda yfs, now: BARS)
        tue = datetime(2026, 11, 10, 15, 55, tzinfo=ET)
        self.svc.reset_day(tue)
        self.svc.get_bars("SPY", tue)

    def test_reset_day_clears_feed_marks(self):
        self.svc._feed_warned = True
        self.svc._feed_none_warned = True
        self.svc.reset_day(datetime(2026, 11, 11, 0, 1, tzinfo=ET))
        self.assertIsNone(self.svc._last_feed_ok)
        self.assertIsNone(self.svc._last_feed_try)
        self.assertFalse(self.svc._feed_warned)
        self.assertFalse(self.svc._feed_none_warned)

    def test_dead_feed_next_day_says_no_data_yet(self):
        # Wednesday: the feed is dead from the open
        self.svc.feed = Mock(today_bars=lambda yfs, now: None)
        self.svc.reset_day(datetime(2026, 11, 11, 9, 31, tzinfo=ET))
        for hh, mm in [(9, 31), (9, 50), (10, 5), (11, 0)]:
            poll(self.svc, datetime(2026, 11, 11, hh, mm, tzinfo=ET))
        self.assertEqual(len(self.svc.dms), 1, self.svc.dms)
        self.assertIn("no market data has loaded yet", self.svc.dms[0])
        self.assertNotIn("1075", self.svc.dms[0])

    def test_eod_all_clear_not_ok_on_yesterdays_bar(self):
        self.svc.feed = Mock(today_bars=lambda yfs, now: None)
        self.svc.reset_day(datetime(2026, 11, 11, 9, 31, tzinfo=ET))
        self.svc.dms.clear()
        self.svc.health_eod(datetime(2026, 11, 11, 16, 6, tzinfo=ET))
        self.assertEqual(len(self.svc.dms), 1, self.svc.dms)
        self.assertIn("feed NO DATA seen", self.svc.dms[0])
        self.assertNotIn("feed OK", self.svc.dms[0])

    def test_eod_ignores_stale_mark_even_without_reset(self):
        # belt and braces: a mark left from another date is never "OK today"
        self.svc.dms.clear()
        self.svc.health_eod(datetime(2026, 11, 11, 16, 6, tzinfo=ET))
        self.assertIn("feed NO DATA seen", self.svc.dms[0])

    def test_eod_ok_when_feed_worked_today(self):
        wed = datetime(2026, 11, 11, 15, 50, tzinfo=ET)
        self.svc.reset_day(wed)
        self.svc._bars_cache.clear()
        self.svc.get_bars("SPY", wed)
        self.svc.dms.clear()
        self.svc.health_eod(datetime(2026, 11, 11, 16, 6, tzinfo=ET))
        self.assertIn("feed OK (last 02:50 PM CT)", self.svc.dms[0])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

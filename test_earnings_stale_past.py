"""A stale earnings date that has already passed is not the next earnings.

When a lookup fails, news._cached hands back the last good value ("stale
beats blind", #108). That value can be a date now in the past: QCOM reported
Wed 12/30, Yahoo throttled on Thu 12/31, and the morning report then said
"QCOM earnings Wed 12/30. Alerts whose option lives through it get skipped."
and next_earnings/earnings_inside returned the past date as if it had been
read. A stale date still today or ahead is kept.

    python test_earnings_stale_past.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_earn_stale_past_")

import sys  # noqa: E402
import unittest  # noqa: E402
from datetime import date  # noqa: E402

import news  # noqa: E402

REPORT = date(2026, 12, 30)


class _Down:
    def __init__(self, sym):
        pass

    @property
    def calendar(self):
        raise RuntimeError("yahoo 429")

    def get_earnings_dates(self, limit=8):
        raise RuntimeError("yahoo 429")


class _Up(_Down):
    @property
    def calendar(self):
        return {"Earnings Date": [REPORT]}


class StaleEarningsPast(unittest.TestCase):
    def setUp(self):
        news._cache.clear()
        news._earnings_errors.clear()
        self._ticker, self._today = news.yf.Ticker, news._today
        self._hot = news.hot_headlines
        news.hot_headlines = lambda *a, **k: []

    def tearDown(self):
        news.yf.Ticker, news._today = self._ticker, self._today
        news.hot_headlines = self._hot
        news._cache.clear()
        news._earnings_errors.clear()

    def _read_then_fail(self, next_day):
        news._today = lambda: REPORT
        news.yf.Ticker = _Up
        self.assertEqual(news.next_earnings("QCOM"), REPORT)
        stamp, val = news._cache["e:QCOM"]
        news._cache["e:QCOM"] = (stamp - news.CACHE_SECONDS - 1, val)
        news._today = lambda: next_day
        news.yf.Ticker = _Down

    def test_past_stale_date_is_dropped_after_429(self):
        self._read_then_fail(date(2026, 12, 31))
        self.assertIsNone(news.next_earnings("QCOM"))
        self.assertIsNotNone(news.earnings_lookup_error("QCOM"))
        self.assertEqual(news.earnings_inside("QCOM", date(2027, 1, 8)),
                         (False, None))
        self.assertFalse(any("QCOM earnings" in ln
                             for ln in news.morning_lines({"QCOM": None})))

    def test_same_day_stale_date_is_kept(self):
        # a failure later on report day keeps today's date and still blocks
        self._read_then_fail(REPORT)
        self.assertEqual(news.next_earnings("QCOM"), REPORT)
        self.assertEqual(news.earnings_inside("QCOM", date(2027, 1, 8)),
                         (True, REPORT))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

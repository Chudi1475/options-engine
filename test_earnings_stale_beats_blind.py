"""A failed earnings lookup keeps the last good date and retries (#108).

Run:  python test_earnings_stale_beats_blind.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="kelbot_earn_stale_"))

import sys
import unittest
from datetime import date

import news

REPORT = date(2099, 1, 8)


class _Broken:
    def __init__(self, sym):
        pass

    @property
    def calendar(self):
        raise ConnectionError("yahoo throttled")

    def get_earnings_dates(self, limit=8):
        raise ConnectionError("yahoo throttled")


class _Working(_Broken):
    @property
    def calendar(self):
        return {"Earnings Date": [REPORT]}


class StaleBeatsBlind(unittest.TestCase):
    def setUp(self):
        news._cache.clear()
        news._earnings_errors.clear()
        self._real = news.yf.Ticker

    def tearDown(self):
        news.yf.Ticker = self._real
        news._cache.clear()
        news._earnings_errors.clear()

    def _expire(self, key):
        stamp, val = news._cache[key]
        news._cache[key] = (stamp - news.CACHE_SECONDS - 1, val)

    def test_failure_after_a_good_read_keeps_the_date(self):
        news.yf.Ticker = _Working
        self.assertEqual(news.next_earnings("TSLA"), REPORT)
        self._expire("e:TSLA")
        news.yf.Ticker = _Broken
        self.assertEqual(news.next_earnings("TSLA"), REPORT)
        self.assertEqual(news.earnings_inside("TSLA", date(2099, 1, 9)),
                         (True, REPORT))
        self.assertIsNotNone(news.earnings_lookup_error("TSLA"))

    def test_failure_is_not_cached_as_fresh(self):
        news.yf.Ticker = _Broken
        self.assertIsNone(news.next_earnings("TSLA"))
        self.assertNotIn("e:TSLA", news._cache)      # retried on the next call
        news.yf.Ticker = _Working
        self.assertEqual(news.next_earnings("TSLA"), REPORT)
        self.assertIsNone(news.earnings_lookup_error("TSLA"))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

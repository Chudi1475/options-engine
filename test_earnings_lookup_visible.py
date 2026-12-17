"""A failed earnings lookup is recorded and logged, and nothing else changes.

news.next_earnings swallowed its own exception and returned [], which reads
exactly like "no earnings scheduled", so the scanner's earnings block passed
an alert with no trace that it never checked (issue #108). The answer stays
the same here on purpose (changing it is the owner's call); the failure is
now kept in news.earnings_lookup_error and logged once per ticker per day.
"""
import contextlib
import io
import os
import sys
import tempfile
import types
import unittest
from datetime import date, datetime

os.environ["BOT_TEST_MODE"] = "1"
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="kelbot_earn_"))

import news      # noqa: E402
import scanner   # noqa: E402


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
        return {"Earnings Date": [date(2099, 1, 2)]}


class EarningsLookupVisible(unittest.TestCase):
    def setUp(self):
        news._cache.clear()
        news._earnings_errors.clear()
        self._real = news.yf.Ticker

    def tearDown(self):
        news.yf.Ticker = self._real
        news._cache.clear()
        news._earnings_errors.clear()

    def test_failure_recorded_answer_unchanged(self):
        news.yf.Ticker = _Broken
        self.assertIsNone(news.next_earnings("TSLA"))
        self.assertEqual(news.earnings_inside("TSLA", date(2099, 1, 9)),
                         (False, None))
        err = news.earnings_lookup_error("TSLA")
        self.assertIsNotNone(err)
        self.assertIn("ConnectionError", err)

    def test_success_clears_the_error(self):
        news.yf.Ticker = _Broken
        news.next_earnings("TSLA")
        news._cache.clear()
        news.yf.Ticker = _Working
        self.assertEqual(news.next_earnings("TSLA"), date(2099, 1, 2))
        self.assertIsNone(news.earnings_lookup_error("TSLA"))

    def test_scanner_logs_once_per_ticker_per_day(self):
        news._earnings_errors["TSLA"] = "ConnectionError: yahoo throttled"
        svc = types.SimpleNamespace()
        log = scanner.Service._log_earnings_unchecked
        now = datetime(2026, 12, 17, 10, 5, tzinfo=scanner.ET)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            log(svc, "TSLA", now)
            log(svc, "TSLA", now)
            log(svc, "QCOM", now)          # no error on file: silent
            log(svc, "TSLA", now.replace(day=18))
        lines = [ln for ln in buf.getvalue().splitlines() if ln]
        self.assertEqual(len(lines), 2, lines)
        self.assertIn("earnings block was not checked", lines[0])

    def test_scan_path_calls_the_logger(self):
        import inspect
        src = inspect.getsource(scanner.Service)
        i = src.index("news.earnings_inside(setup.ticker, expiry_date)")
        self.assertIn("self._log_earnings_unchecked(setup.ticker, now)",
                      src[i:i + 300])


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

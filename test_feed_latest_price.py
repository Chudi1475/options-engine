"""The live price read must work when the Alpaca keys are set.

From 2026-09-15 to 2026-11-13 the position monitor died on every stock ticker:
`DataFeed.latest_price` read a name, `now`, that the function never defined.
The offline gate strips the Alpaca keys, so the broken line was never reached
in a test, while the live server (keys set) raised NameError on every poll of
SPY, QCOM and TSLA. 47 alerts went out and were never tracked: no sell-half,
no stop, no exit card, no grade. SPX kept working only because an index symbol
short circuits before the bad name.

Every check here runs with a stand-in Alpaca client, the configuration the
gate never had. Five of the seven fail on the build that shipped the bug.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import ast
import unittest
from pathlib import Path
from unittest.mock import patch

import data_feed


class _FakeAlpaca:
    def __init__(self, price=123.45, fail=False):
        self.price, self.fail, self.calls = price, fail, []

    def latest_price(self, symbol):
        self.calls.append(symbol)
        if self.fail:
            raise RuntimeError("alpaca down")
        return self.price


def _feed(alpaca):
    feed = data_feed.DataFeed.__new__(data_feed.DataFeed)
    feed.alpaca = alpaca
    return feed


class LivePriceWithAlpacaKeys(unittest.TestCase):

    def test_a_stock_price_read_does_not_raise(self):
        for sym in ("SPY", "QCOM", "TSLA"):
            with patch.object(data_feed, "yf_latest_price", return_value=1.0):
                _feed(_FakeAlpaca()).latest_price(sym)  # NameError before

    def test_a_weekday_stock_read_uses_alpaca(self):
        fake = _FakeAlpaca(price=391.20)
        monday = data_feed.datetime(2026, 11, 9, 10, 0, tzinfo=data_feed.ET)
        with patch.object(data_feed, "datetime") as dt, \
             patch.object(data_feed, "yf_latest_price", return_value=1.0):
            dt.now.return_value = monday
            self.assertEqual(_feed(fake).latest_price("TSLA"), 391.20)
        self.assertEqual(fake.calls, ["TSLA"])

    def test_a_weekend_read_skips_alpaca(self):
        fake = _FakeAlpaca()
        saturday = data_feed.datetime(2026, 11, 14, 10, 0, tzinfo=data_feed.ET)
        with patch.object(data_feed, "datetime") as dt, \
             patch.object(data_feed, "yf_latest_price", return_value=7.0):
            dt.now.return_value = saturday
            self.assertEqual(_feed(fake).latest_price("SPY"), 7.0)
        self.assertEqual(fake.calls, [])

    def test_an_index_never_goes_to_alpaca(self):
        fake = _FakeAlpaca()
        with patch.object(data_feed, "yf_latest_price", return_value=7550.0):
            self.assertEqual(_feed(fake).latest_price("^GSPC"), 7550.0)
        self.assertEqual(fake.calls, [])

    def test_an_alpaca_fault_falls_back_instead_of_killing_the_monitor(self):
        monday = data_feed.datetime(2026, 11, 9, 10, 0, tzinfo=data_feed.ET)
        with patch.object(data_feed, "datetime") as dt, \
             patch.object(data_feed, "yf_latest_price", return_value=9.0):
            dt.now.return_value = monday
            self.assertEqual(
                _feed(_FakeAlpaca(fail=True)).latest_price("QCOM"), 9.0)

    def test_no_keys_still_reads_from_yfinance(self):
        with patch.object(data_feed, "yf_latest_price", return_value=5.0):
            self.assertEqual(_feed(None).latest_price("SPY"), 5.0)


class AFallbackIsNeverSilent(unittest.TestCase):
    """Issue #53: an Alpaca failure used to fall back to yfinance with no log,
    so stops could run on delayed prices with no trace. It is logged now,
    once per symbol and error type per window, since this runs every poll."""

    MONDAY = data_feed.datetime(2026, 11, 9, 10, 0, tzinfo=data_feed.ET)

    def setUp(self):
        data_feed._FALLBACK_LOGGED.clear()

    def _read(self, sym, clock, fake=None):
        fake = fake or _FakeAlpaca(fail=True)
        with patch.object(data_feed, "datetime") as dt, \
             patch.object(data_feed, "yf_latest_price", return_value=9.0), \
             patch.object(data_feed, "_clock", return_value=clock), \
             patch("builtins.print") as out:
            dt.now.return_value = self.MONDAY
            price = _feed(fake).latest_price(sym)
        return price, [" ".join(map(str, c.args)) for c in out.call_args_list]

    def test_the_fallback_is_logged_with_symbol_and_error(self):
        price, lines = self._read("TSLA", 1000.0)
        self.assertEqual(price, 9.0)   # same price as before the change
        self.assertEqual(len(lines), 1)
        self.assertIn("TSLA", lines[0])
        self.assertIn("alpaca down", lines[0])

    def test_a_stuck_failure_does_not_flood_every_poll(self):
        self._read("TSLA", 1000.0)
        _, lines = self._read("TSLA", 1000.0 + 60)
        self.assertEqual(lines, [])

    def test_it_speaks_again_after_the_window(self):
        self._read("TSLA", 1000.0)
        _, lines = self._read("TSLA", 1000.0 + data_feed.FALLBACK_LOG_EVERY_S + 1)
        self.assertEqual(len(lines), 1)

    def test_each_symbol_is_reported_on_its_own(self):
        self._read("TSLA", 1000.0)
        _, lines = self._read("SPY", 1000.0 + 1)
        self.assertEqual(len(lines), 1)
        self.assertIn("SPY", lines[0])

    def test_a_healthy_read_logs_nothing(self):
        price, lines = self._read("TSLA", 1000.0, fake=_FakeAlpaca(price=391.2))
        self.assertEqual((price, lines), (391.2, []))


class NoFunctionReadsAnUndefinedNow(unittest.TestCase):
    """The same mistake anywhere else in the feed fails here, keys or no keys."""

    def test_every_now_in_the_feed_is_defined_where_it_is_read(self):
        tree = ast.parse(Path(data_feed.__file__).read_text(encoding="utf-8"))
        module_names = {
            t.id for node in tree.body
            if isinstance(node, (ast.Assign, ast.AnnAssign))
            for t in ast.walk(node)
            if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store)}
        bad = []
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            a = fn.args
            known = {x.arg for x in a.args + a.kwonlyargs + a.posonlyargs}
            known |= {n.id for n in ast.walk(fn)
                      if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            if "now" in known or "now" in module_names:
                continue
            bad += [f"{fn.name}:{n.lineno}" for n in ast.walk(fn)
                    if isinstance(n, ast.Name) and n.id == "now"
                    and isinstance(n.ctx, ast.Load)]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()

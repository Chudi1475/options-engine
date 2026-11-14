"""Fewer alerts, better ones, and a text when tracking breaks.

Owner decision 2026-11-13, after the six month review of every alert sent
(261 option alerts and 166 sniper trades, 2026-06-15 to 2026-11-13). He asked
for a higher win rate and fewer trades, one a day if one is enough, on the
names he trades: TSLA and SPY.

What the record said, and what each rule here answers:
  - QCOM:call won 29 of 43 (67.4%) at +3.6% a trade with a 16% median spread.
    SPX:call is the SPY:call signal in a contract that costs about $1,000.
    The allow-list is now SPY:call and TSLA:put.
  - Alerts entered on a model estimate won 23 of 42 (54.8%), -2.8% a trade.
    Alerts entered on a live quote won 135 of 170 (79.4%), +13.9% a trade.
    An alert now needs a real bid.
  - 135 of 212 graded alerts doubled a bet already open and averaged +4.8%
    against +20.9% for the rest. One option alert a day.
  - The sniper book is 116 wins in 166 (69.9%) at +0.4R a win and -1R a stop,
    +2.6R in total. No new sniper entries.
  - The monitor raised on every stock ticker for two months and only a log
    line said so. Three straight failures now text the owner.

Every rule can only REMOVE an alert. The win-rate floor and the money floor
are checked unchanged at the bottom. Each check that names a new rule fails on
the build before it.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()
for _name in ("MAX_ALERTS_PER_DAY", "REQUIRE_LIVE_QUOTE",
              "SNIPER_ALERTS_ENABLED", "MONITOR_ALARM_AFTER"):
    _bot_test_os.environ.pop(_name, None)   # the defaults are under test

import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import config

config.DATA_DIR = Path(tempfile.mkdtemp(prefix="kelbot_fewer_"))

import live_params  # noqa: E402
import scanner  # noqa: E402
from strategy import StrategyConfig  # noqa: E402

TODAY = date(2026, 11, 16)
NOW = datetime(2026, 11, 16, 10, 0, tzinfo=scanner.ET)


def _svc(today_rows=0):
    svc = scanner.Service.__new__(scanner.Service)
    svc.book = SimpleNamespace(
        for_date=lambda d: [object()] * (today_rows if d == TODAY else 0))
    svc.dry = False
    svc.sent, svc.warned = [], set()
    svc._hb_owner = svc.sent.append

    def _once(key, day):
        seen = (key, day) in svc.warned
        svc.warned.add((key, day))
        return seen
    svc._hb_warned_once = _once
    return svc


def _quote(bid, mid=1.50):
    return SimpleNamespace(bid=bid, ask=bid + 0.1 if bid else 0.0, mid=mid)


class TheAllowList(unittest.TestCase):

    def test_only_spy_calls_and_tsla_puts_may_alert(self):
        self.assertEqual(sorted(live_params.DEFAULT_ALLOWED_SETUPS),
                         ["SPY:call", "TSLA:put"])
        self.assertEqual(sorted(scanner.Service.ALLOWED_SETUPS),
                         ["SPY:call", "TSLA:put"])

    def test_the_dropped_setups_are_refused_by_the_gate(self):
        for key in ("SPX:call", "QCOM:call"):
            self.assertNotIn(key, scanner.Service.ALLOWED_SETUPS)

    def test_tsla_is_scanned_before_spy(self):
        # with one alert a day, scan order decides the day's trade
        order = list(StrategyConfig().watchlist)
        self.assertLess(order.index("TSLA"), order.index("SPY"))

    def test_nothing_was_added(self):
        before = {"SPX:call", "SPY:call", "QCOM:call", "TSLA:put"}
        self.assertTrue(set(live_params.DEFAULT_ALLOWED_SETUPS) <= before)

    def test_the_owner_can_still_widen_it_without_a_deploy(self):
        got = live_params._err_setups(["SPX:call", "TSLA:put"], [])
        self.assertEqual(got, {"SPX:call", "TSLA:put"})


class OneAlertADay(unittest.TestCase):

    def test_the_cap_is_one(self):
        self.assertEqual(config.MAX_ALERTS_PER_DAY, 1)

    def test_no_alert_yet_means_the_scan_goes_on(self):
        self.assertFalse(_svc(today_rows=0)._daily_cap_hit(TODAY))

    def test_one_alert_today_stops_the_next(self):
        self.assertTrue(_svc(today_rows=1)._daily_cap_hit(TODAY))
        self.assertTrue(_svc(today_rows=3)._daily_cap_hit(TODAY))

    def test_yesterdays_alert_does_not_count(self):
        self.assertFalse(_svc(today_rows=1)._daily_cap_hit(date(2026, 11, 17)))

    def test_the_owner_can_raise_or_remove_it(self):
        with patch.object(config, "MAX_ALERTS_PER_DAY", 2):
            self.assertFalse(_svc(today_rows=1)._daily_cap_hit(TODAY))
            self.assertTrue(_svc(today_rows=2)._daily_cap_hit(TODAY))
        with patch.object(config, "MAX_ALERTS_PER_DAY", 0):
            self.assertFalse(_svc(today_rows=9)._daily_cap_hit(TODAY))

    def test_an_unreadable_book_never_blocks_a_trade(self):
        svc = _svc()
        svc.book = SimpleNamespace(for_date=lambda d: 1 / 0)
        self.assertFalse(svc._daily_cap_hit(TODAY))

    def test_the_scan_checks_the_cap_before_each_ticker(self):
        src = Path(scanner.__file__).read_text(encoding="utf-8")
        loop = src.index("for ticker, yfs in self.cfg.watchlist.items():")
        decided = src.index("if ticker in self.skipped_today or ticker in opened",
                            loop)
        self.assertIn("self._daily_cap_hit(now.date())", src[loop:decided])


class ARealBidOrNoAlert(unittest.TestCase):

    def test_a_live_bid_is_a_quote(self):
        self.assertFalse(scanner.Service._no_live_quote(_quote(1.45)))

    def test_no_quote_at_all_is_refused(self):
        self.assertTrue(scanner.Service._no_live_quote(None))

    def test_a_last_trade_with_no_bid_is_refused(self):
        self.assertTrue(scanner.Service._no_live_quote(_quote(0.0, mid=0.53)))

    def test_a_quote_that_will_not_parse_is_refused(self):
        self.assertTrue(scanner.Service._no_live_quote(
            SimpleNamespace(bid="n/a")))

    def test_the_owner_can_put_estimate_entries_back(self):
        with patch.dict(_bot_test_os.environ, {"REQUIRE_LIVE_QUOTE": "false"}):
            self.assertFalse(config.require_live_quote())
            self.assertFalse(scanner.Service._no_live_quote(None))
        self.assertTrue(config.require_live_quote())

    def test_the_check_sits_before_anything_is_written_or_sent(self):
        src = Path(scanner.__file__).read_text(encoding="utf-8")
        start = src.index("def open_position(self, setup, now")
        check = src.index("self._no_live_quote(quote)", start)
        self.assertLess(check, src.index("pos = Position(", start))
        self.assertLess(check, src.index("self._premium_below_floor(entry_mid)",
                                         start))


class NoNewSniperEntries(unittest.TestCase):

    def test_sniper_entries_are_off_by_default(self):
        self.assertFalse(config.sniper_alerts_enabled())
        self.assertFalse(scanner.Service.sniper_entries_allowed("entries"))

    def test_an_open_sniper_is_still_stepped(self):
        # the worker still scans in "entries" and "step" mode; only the
        # permission to open a new one moved
        src = Path(scanner.__file__).read_text(encoding="utf-8")
        self.assertIn("entries_allowed=self.sniper_entries_allowed(mode)", src)
        self.assertFalse(scanner.Service.sniper_entries_allowed("step"))

    def test_the_owner_can_switch_them_back_on(self):
        with patch.dict(_bot_test_os.environ, {"SNIPER_ALERTS_ENABLED": "true"}):
            self.assertTrue(scanner.Service.sniper_entries_allowed("entries"))
            self.assertFalse(scanner.Service.sniper_entries_allowed("off"))


class ABrokenMonitorTextsTheOwner(unittest.TestCase):
    POS = SimpleNamespace(id="20261116-095010-SPY-C760", ticker="SPY",
                          strike=760.0, direction="call")

    def test_two_failures_are_not_yet_an_alarm(self):
        svc = _svc()
        svc._monitor_failed(self.POS, NOW, NameError("name 'now' is not defined"))
        svc._monitor_failed(self.POS, NOW, NameError("name 'now' is not defined"))
        self.assertEqual(svc.sent, [])

    def test_the_third_straight_failure_texts_the_owner(self):
        svc = _svc()
        for _ in range(3):
            svc._monitor_failed(self.POS, NOW, NameError("name 'now' is not defined"))
        self.assertEqual(len(svc.sent), 1)
        self.assertIn("SPY", svc.sent[0])
        self.assertIn("NO stop", svc.sent[0])
        self.assertIn("name 'now' is not defined", svc.sent[0])

    def test_it_texts_once_a_day_not_every_fifteen_seconds(self):
        svc = _svc()
        for _ in range(400):
            svc._monitor_failed(self.POS, NOW, RuntimeError("feed down"))
        self.assertEqual(len(svc.sent), 1)

    def test_a_clean_cycle_clears_the_streak(self):
        svc = _svc()
        svc._monitor_failed(self.POS, NOW, RuntimeError("blip"))
        svc._monitor_failed(self.POS, NOW, RuntimeError("blip"))
        svc._monitor_ok(self.POS)
        svc._monitor_failed(self.POS, NOW, RuntimeError("blip"))
        self.assertEqual(svc.sent, [])

    def test_the_alarm_can_never_break_the_exit_loop(self):
        svc = _svc()
        svc._hb_owner = lambda text: 1 / 0
        for _ in range(3):
            svc._monitor_failed(self.POS, NOW, RuntimeError("x"))  # no raise

    def test_no_em_dash_in_the_text(self):
        svc = _svc()
        for _ in range(3):
            svc._monitor_failed(self.POS, NOW, RuntimeError("x"))
        self.assertNotIn("—", svc.sent[0])

    def test_the_monitor_loop_reports_both_outcomes(self):
        src = Path(scanner.__file__).read_text(encoding="utf-8")
        body = src[src.index("def monitor_positions(self, now"):]
        body = body[:body.index("self.heartbeat += 1")]
        self.assertIn("self._monitor_ok(pos)", body)
        self.assertIn("self._monitor_failed(pos, now, e)", body)


class WhatDidNotMove(unittest.TestCase):

    def test_the_entry_gate_and_the_exits_are_untouched(self):
        self.assertEqual(config.MIN_WINRATE, 70.0)
        self.assertEqual(config.MIN_PREMIUM, 1.00)
        self.assertEqual(config.TP_HALF_PCT, 25.0)
        self.assertEqual(config.STOP_PCT, -50.0)
        self.assertEqual(config.RUNNER_GIVEBACK_PCT, 40.0)


if __name__ == "__main__":
    unittest.main()

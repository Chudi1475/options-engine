"""A setup that stops winning in real alerts stops alerting.

Owner instruction 2026-11-15: the bot reads its own results. The backtest floor
was the only win-rate check, so a setup that passed on paper kept alerting no
matter what its live alerts did. Now the last LIVE_GATE_WINDOW graded live
trades of a setup have to hit MIN_WINRATE too, once there are
LIVE_STATS_MIN_SETUP of them.

Every check here fails on the build before this change: there was no
recent_record, no live_gate, and gate_stats never looked at the book.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()
_bot_test_os.environ.pop("LIVE_GATE_WINDOW", None)

import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import config

config.DATA_DIR = Path(tempfile.mkdtemp(prefix="kelbot_livegate_"))

import scanner     # noqa: E402
import scoreboard  # noqa: E402


class FakePos:
    def __init__(self, key, pnl):
        self._key, self.final_pnl_pct, self.date = key, pnl, "2026-11-02"

    def setup_key(self):
        return self._key


class FakeBook:
    def __init__(self, rows):
        self._rows = list(rows)

    def closed(self):
        return self._rows


def book_of(key, results):
    """results is a string, oldest first: W win, L loss, U ungraded."""
    pnl = {"W": 30.0, "L": -50.0, "U": None}
    return FakeBook([FakePos(key, pnl[c]) for c in results])


WINDOW = config.LIVE_GATE_WINDOW
NEED = config.LIVE_STATS_MIN_SETUP


class TheRule(unittest.TestCase):

    def test_the_window_and_floor_are_the_configured_ones(self):
        self.assertEqual(WINDOW, 20)
        self.assertEqual(NEED, 10)
        self.assertEqual(config.MIN_WINRATE, 70.0)

    def test_a_setup_with_no_live_trades_is_not_judged(self):
        ok, rec = scoreboard.live_gate(FakeBook([]), "TSLA", "put")
        self.assertTrue(ok)
        self.assertIsNone(rec)

    def test_too_few_trades_cannot_switch_a_setup_off(self):
        ok, rec = scoreboard.live_gate(
            book_of("SPY:call", "L" * (NEED - 1)), "SPY", "call")
        self.assertTrue(ok)
        self.assertEqual(rec["trades"], NEED - 1)

    def test_a_losing_stretch_blocks_it(self):
        ok, rec = scoreboard.live_gate(
            book_of("SPY:call", "WWWWWWLLLL"), "SPY", "call")     # 6 of 10
        self.assertFalse(ok)
        self.assertEqual((rec["wins"], rec["trades"]), (6, 10))

    def test_exactly_at_the_floor_passes(self):
        ok, _ = scoreboard.live_gate(
            book_of("SPY:call", "WWWWWWWLLL"), "SPY", "call")     # 7 of 10
        self.assertTrue(ok)

    def test_only_the_recent_stretch_counts(self):
        # an awful old record followed by a good recent one is judged on the
        # recent one, and the other way round
        ok, rec = scoreboard.live_gate(
            book_of("SPY:call", "L" * 30 + "W" * WINDOW), "SPY", "call")
        self.assertTrue(ok)
        self.assertEqual(rec["trades"], WINDOW)
        ok, _ = scoreboard.live_gate(
            book_of("SPY:call", "W" * 30 + "L" * WINDOW), "SPY", "call")
        self.assertFalse(ok)

    def test_an_ungraded_trade_is_not_a_loss(self):
        ok, rec = scoreboard.live_gate(
            book_of("TSLA:put", "W" * 8 + "U" * 12 + "WW"), "TSLA", "put")
        self.assertTrue(ok)
        self.assertEqual((rec["wins"], rec["trades"]), (10, 10))

    def test_one_setup_is_not_blocked_by_another(self):
        book = FakeBook(book_of("SPY:call", "L" * 12).closed()
                        + book_of("TSLA:put", "W" * 12).closed())
        self.assertFalse(scoreboard.live_gate(book, "SPY", "call")[0])
        self.assertTrue(scoreboard.live_gate(book, "TSLA", "put")[0])

    def test_zero_turns_it_off(self):
        with patch.object(config, "LIVE_GATE_WINDOW", 0):
            ok, rec = scoreboard.live_gate(
                book_of("SPY:call", "L" * 30), "SPY", "call")
        self.assertTrue(ok)
        self.assertIsNone(rec)


class InTheScanner(unittest.TestCase):
    """gate_stats is the one place eligibility is decided."""

    GOOD = {"win_rate": 80.0, "expectancy_pct": 10.0}

    def _gate(self, book, codes=None, vals=None):
        report = {"per_setup": {"SPY:call": dict(self.GOOD)}}
        svc = types.SimpleNamespace(
            backtest_old=report, backtest_new=report,
            ALLOWED_SETUPS={"SPY:call"}, book=book)
        setup = types.SimpleNamespace(ticker="SPY", direction="call")
        return scanner.Service.gate_stats(svc, setup, codes, vals)

    def test_a_good_live_record_still_alerts(self):
        self.assertIsNotNone(self._gate(book_of("SPY:call", "W" * 12)))

    def test_a_bad_live_record_is_rejected_and_says_why(self):
        codes, vals = [], {}
        self.assertIsNone(
            self._gate(book_of("SPY:call", "WWWWWWLLLL"), codes, vals))
        self.assertEqual(codes, ["live_win_rate_below_floor"])
        self.assertEqual((vals["live_recent_wins"],
                          vals["live_recent_trades"]), (6, 10))

    def test_a_book_that_cannot_answer_changes_nothing(self):
        class Angry:
            def closed(self):
                raise RuntimeError("boom")
        self.assertIsNotNone(self._gate(Angry()))
        self.assertIsNotNone(self._gate(None))

    def test_the_owner_is_told_once_a_day_when_a_setup_is_held_back(self):
        sent = []
        report = {"per_setup": {"SPY:call": dict(self.GOOD)}}
        svc = types.SimpleNamespace(
            backtest_old=report, backtest_new=report,
            ALLOWED_SETUPS={"SPY:call"}, book=book_of("SPY:call", "WWWWWWLLLL"),
            _hb_owner=sent.append)
        seen = set()
        svc._hb_warned_once = lambda k, d: (k, d) in seen or seen.add((k, d))
        svc._live_gate_tell_owner = types.MethodType(
            scanner.Service._live_gate_tell_owner, svc)
        setup = types.SimpleNamespace(ticker="SPY", direction="call")
        scanner.Service.gate_stats(svc, setup)
        scanner.Service.gate_stats(svc, setup)
        self.assertEqual(len(sent), 1)
        self.assertIn("6 of its last 10", sent[0])
        self.assertIn("did NOT send", sent[0])
        self.assertNotIn("—", sent[0])

    def test_health_shows_where_each_setup_stands(self):
        book = FakeBook(book_of("SPY:call", "WWWWWWLLLL").closed()
                        + book_of("TSLA:put", "W" * 12).closed())
        svc = types.SimpleNamespace(
            ALLOWED_SETUPS={"SPY:call", "TSLA:put", "QCOM:call"}, book=book)
        lines = scanner.Service.live_gate_lines(svc)
        self.assertIn("SPY call: 6 of last 10 won, SWITCHED OFF", lines)
        self.assertIn("TSLA put: 12 of last 12 won, alerting", lines)
        self.assertIn("QCOM call: no graded alerts yet", lines)
        src = Path(scanner.__file__).read_text(encoding="utf-8")
        self.assertIn("lines += self.live_gate_lines()", src)

    def test_the_policy_fingerprint_covers_the_window(self):
        src = Path(scanner.__file__).read_text(encoding="utf-8")
        self.assertIn('"live_gate_window": config.LIVE_GATE_WINDOW', src)


if __name__ == "__main__":
    unittest.main(verbosity=1)

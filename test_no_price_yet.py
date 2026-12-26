"""An open position the bot has never priced must not read as +0%.

last_mark_pct is None until the first mark. The weekly report, the recap
verdict and /status used to print that None as a flat 0, a result nobody saw.
Once a mark exists, the real number still shows.

    python test_no_price_yet.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_no_price_yet_")

import sys  # noqa: E402
import unittest  # noqa: E402
from datetime import date  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import positions  # noqa: E402
import recap  # noqa: E402
import scanner  # noqa: E402
import scoreboard  # noqa: E402


def open_position(pid, mark_pct=None):
    p = positions.Position(
        id=pid, date="2026-09-14", time_et="10:00:00", ticker="SPY",
        direction="call", right="C", strike=640.0, expiry="2026-09-18",
        entry_mid=2.00, entry_source="quote")
    p.last_mark_pct = mark_pct
    return p


def book_of(*ps):
    book = positions.PositionBook.__new__(positions.PositionBook)
    book.positions = list(ps)
    return book


def status_of(*ps):
    from strategy import StrategyConfig
    svc = scanner.Service.__new__(scanner.Service)
    svc.book = book_of(*ps)
    svc.current_mode = lambda: ("green", "test")
    svc.feed = SimpleNamespace(backend_for=lambda symbol: "yfinance")
    svc.cfg = StrategyConfig()
    svc._brain_status = lambda: "test"
    return svc.status_text()


class NoPriceYet(unittest.TestCase):
    def test_mark_text(self):
        self.assertEqual(positions.mark_text(open_position("a")), "no price yet")
        self.assertEqual(positions.mark_text(open_position("b", 12.4)), "+12%")
        self.assertEqual(positions.mark_text(open_position("c", -3.25), 1), "-3.2%")
        self.assertEqual(positions.mark_text(open_position("d", 0.0)), "+0%")

    def test_weekly_still_open_line(self):
        text = scoreboard.weekly_report(
            book_of(open_position("w1"), open_position("w2", 8.0)),
            None, None, date(2026, 9, 18))
        line = next(ln for ln in text.splitlines() if ln.startswith("Still open:"))
        self.assertIn("SPY 640 call (no price yet)", line)
        self.assertIn("SPY 640 call (+8%)", line)
        self.assertNotIn("(+0%)", line)

    def test_recap_verdict(self):
        verdict, _ = recap.position_story(open_position("r1"))
        self.assertEqual(verdict, "STILL OPEN (no price yet)")
        verdict, _ = recap.position_story(open_position("r2", -14.0))
        self.assertEqual(verdict, "STILL OPEN (-14% so far)")

    def test_status_lines(self):
        text = status_of(open_position("s1"), open_position("s2", 5.0))
        rows = [ln for ln in text.splitlines() if " 640 " in ln]
        self.assertEqual(len(rows), 2, text)
        self.assertIn(": no price yet (", rows[0])
        self.assertNotIn("+0.0%", rows[0])
        self.assertIn(": +5.0% (", rows[1])


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

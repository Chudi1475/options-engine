"""The weekly scoreboard must not print an average for a side with no trades.

scoreboard._stats returns 0.0 as the average of an empty side, and
weekly_report printed it as "Average loss: +0%" in a week with no losing
trade (and "Average win: +0%" in a week with no winner). That is a number
the bot never measured. Now the empty side reads "n/a (no losses)" or
"n/a (no wins)". Both one-sided checks fail before the fix.
"""

import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"  # NO TEST MAY EVER TEXT A REAL PERSON
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="kelbot_weekly_"))

import unittest  # noqa: E402
from datetime import date  # noqa: E402

import positions  # noqa: E402
import scoreboard  # noqa: E402

FRIDAY = date(2026, 9, 18)


def _closed(pid, pct):
    p = positions.Position(
        id=pid, date="2026-09-14", time_et="10:00:00", ticker="SPY",
        direction="call", right="C", strike=640.0, expiry="2026-09-18",
        entry_mid=2.0, entry_source="quote")
    p.state, p.final_pnl_pct = "closed", pct
    return p


def _report(*pcts):
    book = positions.PositionBook.__new__(positions.PositionBook)
    book.positions = [_closed(f"w{i}", x) for i, x in enumerate(pcts)]
    return scoreboard.weekly_report(book, None, None, FRIDAY)


class WeeklyAverages(unittest.TestCase):

    def test_all_wins_has_no_loss_average(self):
        text = _report(40.0, 20.0)
        self.assertIn("Average win: +30% | Average loss: n/a (no losses)", text)

    def test_all_losses_has_no_win_average(self):
        text = _report(-50.0)
        self.assertIn("Average win: n/a (no wins) | Average loss: -50%", text)

    def test_mixed_week_unchanged(self):
        text = _report(40.0, -50.0)
        self.assertIn("Average win: +40% | Average loss: -50%", text)


if __name__ == "__main__":
    unittest.main()

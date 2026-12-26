"""The history report must not crash on an export with no losers or no winners.

analyze_history.build_report divided by the number of winning and losing
round trips with no guard, and then by the average loser for the payoff
ratio. A small export where every trade won (or every trade lost) raised
ZeroDivisionError and no report was written. Now the missing side reads
"n/a" and the payoff ratio reads "n/a"; nothing is filled in with a made-up
zero. Every check fails before the fix (the build raises).
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import tempfile
import unittest
from pathlib import Path

import analyze_history as ah

HEADER = "Symbol,Side,Status,Filled,Total Qty,Price,Avg Price,Time-in-Force,Placed Time,Filled Time\n"


def _row(side, price, t):
    stamp = f"05/29/2026 {t} EDT"
    return (f"SPY260529C00500000,{side},Filled,1,1,{price},{price},DAY,"
            f"{stamp},{stamp}\n")


def _report(rows):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d, "orders.csv")
        p.write_text(HEADER + "".join(rows), encoding="utf-8")
        df = ah.load_orders(p)
        fills = df[(df["Status"] == "Filled") & (df["filled_qty"] > 0)
                   & df["avg_price"].notna()]
        trips, unmatched, open_lots = ah.fifo_match(fills)
        return trips, ah.build_report(df, trips, unmatched, open_lots, p)


class OneSidedHistory(unittest.TestCase):

    def test_all_winners(self):
        trips, rep = _report([_row("Buy", 1.00, "10:00:00"),
                              _row("Sell", 1.50, "10:30:00")])
        self.assertEqual(len(trips), 1)
        self.assertIn("Avg winner: **+50.0%**", rep)
        self.assertIn("n/a (no losers)", rep)
        self.assertIn("Payoff ratio: **n/a**", rep)

    def test_all_losers(self):
        _, rep = _report([_row("Buy", 2.00, "10:00:00"),
                          _row("Sell", 1.00, "10:30:00")])
        self.assertIn("n/a (no winners)", rep)
        self.assertIn("Avg loser: **-50.0%**", rep)

    def test_both_sides_unchanged(self):
        _, rep = _report([_row("Buy", 1.00, "10:00:00"),
                          _row("Sell", 1.50, "10:30:00"),
                          _row("Buy", 2.00, "11:00:00"),
                          _row("Sell", 1.00, "11:30:00")])
        self.assertIn("Avg winner: **+50.0%** | Avg loser: **-50.0%** | "
                      "Payoff ratio: **1.00**", rep)


if __name__ == "__main__":
    unittest.main()

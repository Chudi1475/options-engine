"""analyze_history.build_report must not crash on a one-sided export.

An export where every round trip won (or every one lost) used to raise
ZeroDivisionError on the empty side's average. The report now says "none"
for that side and "n/a" for the payoff ratio.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["BOT_TEST_MODE"] = "1"
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())

import analyze_history as ah

HEADER = ("Name,Symbol,Side,Status,Filled,Total Qty,Price,Avg Price,"
          "Time-in-Force,Placed Time,Filled Time\n")


def _row(side, price, hhmm):
    stamp = f"12/01/2026 {hhmm}:00 EST"
    return (f"SPY,SPY261218C00600000,{side},Filled,1,1,{price},{price},DAY,"
            f"{stamp},{stamp}\n")


def _report(rows):
    csv = Path(tempfile.mkdtemp()) / "orders.csv"
    csv.write_text(HEADER + "".join(rows))
    df = ah.load_orders(csv)
    fills = df[(df["Status"] == "Filled") & (df["filled_qty"] > 0)
               & df["avg_price"].notna()]
    trips, unmatched, open_lots = ah.fifo_match(fills)
    return ah.build_report(df, trips, unmatched, open_lots, csv)


class OneSidedHistory(unittest.TestCase):
    def test_all_winners(self):
        text = _report([_row("Buy", "1.00", "09:35"),
                        _row("Sell", "1.50", "10:00")])
        self.assertIn("Avg winner: **+50.0%**", text)
        self.assertIn("Avg loser: **none**", text)
        self.assertIn("Payoff ratio: **n/a**", text)
        self.assertIn("Expectancy: **+50.0% per trade**", text)

    def test_all_losers(self):
        text = _report([_row("Buy", "2.00", "09:35"),
                        _row("Sell", "1.00", "10:00")])
        self.assertIn("Avg winner: **none**", text)
        self.assertIn("Avg loser: **-50.0%**", text)
        self.assertIn("Payoff ratio: **n/a**", text)

    def test_mixed_unchanged(self):
        text = _report([_row("Buy", "1.00", "09:35"),
                        _row("Sell", "2.00", "09:50"),
                        _row("Buy", "2.00", "10:05"),
                        _row("Sell", "1.50", "10:20")])
        self.assertIn("Avg winner: **+100.0%** | Avg loser: **-25.0%** | "
                      "Payoff ratio: **4.00**", text)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

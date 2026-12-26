"""A strike before 'x2' must not be read as the quantity (#194).

Run:  python test_fill_qty_strike_x.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillx_")

import sys
import unittest

import fill_journal as fj


class QtyStrikeX(unittest.TestCase):
    def check(self, text, qty, price):
        r = fj.parse_report(text, on_day="2026-12-23")
        self.assertTrue(r["ok"], text)
        self.assertEqual((r["quantity"], r["price"]), (qty, price), text)

    def test_strike_then_x_quantity(self):
        self.check("sold SPY 640 x2 @ 1.80", 2, 1.80)
        self.check("bought SPY 640 x2 @ 1.35", 2, 1.35)
        self.check("bought TSLA 250 x 3 at 2.10", 3, 2.10)

    def test_existing_shorthand_unchanged(self):
        self.check("bought 3x1.35", 3, 1.35)
        self.check("bought 2x @ 1.35", 2, 1.35)
        self.check("bought 2 @ 1.35", 2, 1.35)
        self.check("bought TSLA 250p x3 @ 2.10", 3, 2.10)
        self.check("sold 640 call x 2 at 1.80", 2, 1.80)
        self.check("bought 2 contracts for $1.35", 2, 1.35)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

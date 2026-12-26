"""A sub-dollar price typed as '.95' must be read, not refused (#203).

Run:  python test_fill_leading_dot_price.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_filldot_")

import sys
import unittest

import fill_journal as fj


def parse(text):
    return fj.parse_report(text, on_day="2026-12-23")


class LeadingDot(unittest.TestCase):
    def test_leading_dot_prices(self):
        for t in ("sold 2 @ .95", "sold 2 @ $.95", "bought 3x.5"):
            with self.subTest(t=t):
                r = parse(t)
                self.assertTrue(r["ok"], r)
                self.assertGreater(r["price"], 0)
                self.assertLess(r["price"], 1)

    def test_negative_still_refused(self):
        self.assertEqual(parse("sold 2 @ -.95")["reason"], "non_positive_price")

    def test_existing_unchanged(self):
        r = parse("bought 2 @ 1.35")
        self.assertEqual((r["quantity"], r["price"]), (2, 1.35))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

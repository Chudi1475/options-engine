"""With both a buy word and a sell word, the fill side is the verb right
before the quantity@price, not the first verb in the message (#158).

Run:  python test_fill_side_nearest_verb.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillside_")

import sys
import unittest

import fill_journal as fj

CASES = [
    ("still have 1 open, sold 2 @ 1.80", fj.SELL),
    ("kept 1 long, sold 2 @ 2.05", fj.SELL),
    ("closed the puts, bought 1 @ 0.95", fj.BUY),
    # unchanged: the first verb was already the governing one
    ("bought 2 @ 1.20, will sell at 2.40", fj.BUY),
    ("sold 2 @ 1.80, still long 1", fj.SELL),
    # no verb before the match: the old first-word rule still decides
    ("2 @ 1.80 sold, still open 1", fj.SELL),
]


class NearestVerb(unittest.TestCase):
    def test_cases(self):
        for text, want in CASES:
            with self.subTest(text=text):
                self.assertEqual(fj.parse_report(text).get("action"), want)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

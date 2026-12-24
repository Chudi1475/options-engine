"""A verdict naming both outcomes is read by the one it leads with (#179).

Run:  python test_verdict_sign_first.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_verdict_")

import sys
import unittest

import learn

CASES = [
    ("WRONG: the right move was puts", -1),
    ("LOSS, should have won", -1),
    ("loss, no winner today", -1),
    ("RIGHT, despite a lost first leg", 1),
    # unchanged single-polarity readings
    ("RIGHT ✅", 1), ("WRONG ❌", -1), ("WIN", 1), ("LOSS", -1),
    ("wrong, the swing never came", -1),
    ("NOT GRADED", None), ("", None), ("meh", None),
]


class VerdictSign(unittest.TestCase):
    def test_cases(self):
        for text, want in CASES:
            with self.subTest(text=text):
                self.assertEqual(learn._verdict_sign(text), want)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

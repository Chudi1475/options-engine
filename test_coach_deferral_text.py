"""coach: the usage-limit skip says the day is not redone (#232).

Run:  python test_coach_deferral_text.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_coachskip_")

import sys
import unittest
from datetime import date
from unittest import mock

import assistant
import coach


class CoachSkipText(unittest.TestCase):
    def test_skip_does_not_promise_a_catch_up(self):
        with mock.patch.object(assistant, "enabled", return_value=True), \
             mock.patch.object(assistant, "cooldown_left_s", return_value=60), \
             mock.patch.object(assistant, "deep_think") as think:
            out = coach.reflect(date(2026, 12, 23))
        think.assert_not_called()
        text = out["summary"]
        self.assertNotIn("covers both days", text)
        self.assertIn("will not be redone", text)
        self.assertIn("trade reviews still catch up", text)
        self.assertNotIn("\u2014", text)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

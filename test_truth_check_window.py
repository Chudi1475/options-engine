"""truth_check must download the real ET session in any season (#173).

Run:  python test_truth_check_window.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_truthwin_")

import sys
import unittest
from unittest import mock

import truth_check as tc


class SessionWindow(unittest.TestCase):
    def test_summer(self):
        self.assertEqual(tc.session_window_utc("2026-07-15"),
                         ("2026-07-15T13:30:00Z", "2026-07-15T20:05:00Z"))

    def test_winter_keeps_the_last_hour(self):
        self.assertEqual(tc.session_window_utc("2026-12-22"),
                         ("2026-12-22T14:30:00Z", "2026-12-22T21:05:00Z"))

    def test_half_day_ends_after_the_early_close(self):
        self.assertEqual(tc.session_window_utc("2026-11-27"),
                         ("2026-11-27T14:30:00Z", "2026-11-27T18:05:00Z"))

    def test_fetch_uses_the_session_window(self):
        seen = {}

        class R:
            ok, status_code, text = False, 500, "stop"

        def fake_get(url, params=None, **k):
            seen.setdefault("p", params)
            return R()

        with mock.patch.object(tc.requests, "get", fake_get):
            tc.fetch_day_bars("SPY   261222C00600000", "2026-12-22")
        self.assertEqual((seen["p"]["start"], seen["p"]["end"]),
                         tc.session_window_utc("2026-12-22"))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

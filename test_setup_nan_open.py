"""detect_setup must not read a missing day open as "below the open".

The put mirror fires only on momentum down WHILE below the open. A NaN
first-bar Open made `px > nan` False, so a tape 4% above its real open fired
a put with the reason "below open (+nan%)".
Run: python test_setup_nan_open.py
"""
import os
import sys
import socket
import tempfile
os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp()

import unittest
from datetime import datetime
from zoneinfo import ZoneInfo


def _no_net(*a, **k):
    raise RuntimeError("network blocked in tests")


socket.socket.connect = _no_net  # type: ignore[assignment]

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from strategy import StrategyConfig, detect_setup  # noqa: E402

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 6, 2, 10, 0, tzinfo=ET)


def _bars(close, opens):
    idx = pd.date_range(datetime(2026, 6, 2, 9, 30, tzinfo=ET),
                        periods=len(close), freq="5min")
    return pd.DataFrame({"Open": opens, "High": [c + .2 for c in close],
                         "Low": [c - .2 for c in close], "Close": close},
                        index=idx, dtype=float)


# up 4% from the open, then the last 15 minutes fall: momentum < 0, ABOVE open
FALLING_ABOVE = ([100, 102, 105, 106, 105, 104], [100, 100, 102, 105, 106, 105])
# below the open and falling: the real put mirror
FALLING_BELOW = ([100, 99, 98, 97, 96, 95], [100, 100, 99, 98, 97, 96])
RISING = ([100, 100.5, 101, 101.5, 102, 102.5], [100, 100, 100.5, 101, 101.5, 102])


class NanOpen(unittest.TestCase):
    def test_nan_open_does_not_fire_the_put(self):
        close, opens = FALLING_ABOVE
        self.assertIsNone(detect_setup("TSLA", _bars(close, opens), NOW,
                                       StrategyConfig()))
        opens = [np.nan] + opens[1:]
        self.assertIsNone(detect_setup("TSLA", _bars(close, opens), NOW,
                                       StrategyConfig()))

    def test_put_still_fires_below_a_known_open(self):
        s = detect_setup("TSLA", _bars(*FALLING_BELOW), NOW, StrategyConfig())
        self.assertEqual(s.direction, "put")
        self.assertIn("below open (-5.00%)", s.reason)

    def test_call_unchanged_and_reason_has_no_nan(self):
        close, opens = RISING
        s = detect_setup("TSLA", _bars(close, [np.nan] + opens[1:]), NOW,
                         StrategyConfig())
        self.assertEqual(s.direction, "call")
        self.assertNotIn("nan", s.reason)
        s2 = detect_setup("TSLA", _bars(close, opens), NOW, StrategyConfig())
        self.assertEqual((s2.direction, s2.strike), ("call", s.strike))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

"""yf_latest_price must never return NaN (#183).

Run:  python test_latest_price_finite.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_lastpx_")

import math
import sys
import unittest
from unittest import mock

import numpy as np
import pandas as pd

import data_feed


def px(closes):
    df = pd.DataFrame({"Close": closes})
    with mock.patch.object(data_feed.yf, "download", lambda *a, **k: df):
        return data_feed.yf_latest_price("^GSPC")


class LatestPriceFinite(unittest.TestCase):
    def test_trailing_nan_uses_last_real_print(self):
        self.assertEqual(px([100.0, 100.5, np.nan]), 100.5)

    def test_all_nan_is_none(self):
        self.assertIsNone(px([np.nan, np.nan]))

    def test_inf_skipped(self):
        self.assertEqual(px([99.0, np.inf]), 99.0)

    def test_normal_unchanged(self):
        self.assertEqual(px([100.0, 101.25]), 101.25)

    def test_never_nan(self):
        v = px([np.nan])
        self.assertFalse(isinstance(v, float) and math.isnan(v))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

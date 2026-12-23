"""/read BTC-USD must resolve as crypto, like BTC/USD and btcusd (#169).

Run:  python test_read_crypto_dash.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_cryptodash_")

import sys
import unittest

import market_tools as mt


class CryptoDash(unittest.TestCase):
    def test_dash_spelling_is_crypto(self):
        for s, base in (("BTC-USD", "BTC"), ("shib-usd", "SHIB"),
                        ("Eth-Usd", "ETH"), ("XRP-USD", "XRP")):
            with self.subTest(s=s):
                self.assertEqual(mt.resolve(s),
                                 (f"{base}/USD", f"{base}-USD", 2, "crypto"))

    def test_same_as_slash_spelling(self):
        self.assertEqual(mt.resolve("SOL-USD"), mt.resolve("SOL/USD"))

    def test_class_shares_stay_stocks(self):
        self.assertEqual(mt.resolve("BRK-B")[3], "stock")
        self.assertEqual(mt.resolve("BF-B")[3], "stock")

    def test_sub_cent_coin_gets_wide_decimals(self):
        _, _, dec, kind = mt.resolve("SHIB-USD")
        self.assertEqual(mt._adaptive_dec(0.00002, kind, dec), 8)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

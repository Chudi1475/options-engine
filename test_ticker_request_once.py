"""A repeat ask for an unsupported ticker must not re-ping the owner (#175).

Run:  python test_ticker_request_once.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_tickreq_")

import json
import sys
import unittest
from unittest import mock

import assistant
import config
import telegram


class TickerRequestOnce(unittest.TestCase):
    def setUp(self):
        config.state_set("pending_tickers", {})
        self.sent = []
        self.p = [mock.patch.object(telegram, "send_to",
                                    lambda c, m, **k: self.sent.append(m)),
                  mock.patch.object(telegram, "primary_owner_id", lambda: "1")]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()

    def test_owner_pinged_once(self):
        first = json.loads(assistant._request_ticker("PLTR", "42", "Kel"))
        again = json.loads(assistant._request_ticker("PLTR", "43", "Ryan"))
        self.assertEqual(sum("TICKER REQUEST" in m for m in self.sent), 1)
        self.assertTrue(first["owner_pinged"])
        self.assertFalse(again["owner_pinged"])
        self.assertTrue(again["already_pending"])

    def test_first_asker_kept(self):
        assistant._request_ticker("PLTR", "42", "Kel")
        assistant._request_ticker("PLTR", "43", "Ryan")
        self.assertEqual(config.state_get("pending_tickers")["PLTR"]["asked_by"],
                         "Kel")

    def test_other_ticker_still_pings(self):
        assistant._request_ticker("PLTR", "42", "Kel")
        assistant._request_ticker("HOOD", "42", "Kel")
        self.assertEqual(sum("TICKER REQUEST" in m for m in self.sent), 2)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

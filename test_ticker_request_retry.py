"""A ticker request whose owner DM failed must be retried on the next ask,
and a request is cleared once the ticker is on the live watchlist.

Bug: _request_ticker stored the ticker in pending_tickers BEFORE the owner
DM. If Telegram failed, every later ask saw it as already pending and never
pinged again, and the entry was never cleared even after the ticker was added.

Run: python test_ticker_request_retry.py   (exit code 0 = all good)
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_tickretry_")

import json  # noqa: E402

import assistant  # noqa: E402
import config  # noqa: E402
import live_params  # noqa: E402
import telegram  # noqa: E402


class TickerRequestRetry(unittest.TestCase):
    def setUp(self):
        config.state_set("pending_tickers", {})
        self.sent = []
        self.dm_down = False
        self.p = [mock.patch.object(telegram, "send_to", self._send),
                  mock.patch.object(telegram, "primary_owner_id", lambda: "1")]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()

    def _send(self, chat, msg, **k):
        if self.dm_down:
            return "1: 502 Bad Gateway"
        self.sent.append(msg)
        return None

    def _ask(self, ticker, chat="42", who="Kel"):
        return json.loads(assistant._request_ticker(ticker, chat, who))

    def test_failed_dm_is_retried_once_delivered(self):
        self.dm_down = True
        first = self._ask("PLTR")
        self.assertFalse(first["owner_pinged"])
        self.dm_down = False
        second = self._ask("PLTR", "43", "Ryan")
        self.assertTrue(second["owner_pinged"])
        self.assertTrue(second["already_pending"])
        third = self._ask("PLTR", "44", "Ann")
        self.assertFalse(third["owner_pinged"])
        self.assertEqual(sum("TICKER REQUEST" in m for m in self.sent), 1)
        self.assertEqual(config.state_get("pending_tickers")["PLTR"]["asked_by"],
                         "Kel")

    def test_legacy_entry_without_flag_does_not_reping(self):
        config.state_set("pending_tickers",
                         {"PLTR": {"asked_by": "Kel", "chat_id": "42"}})
        self.assertFalse(self._ask("PLTR")["owner_pinged"])
        self.assertEqual(self.sent, [])

    def test_watched_ticker_entry_is_cleared(self):
        self._ask("PLTR")
        self.assertIn("PLTR", config.state_get("pending_tickers"))
        cfg, allowed = live_params.effective()
        cfg.watchlist = dict(cfg.watchlist, PLTR="PLTR")
        with mock.patch.object(live_params, "effective",
                               lambda: (cfg, allowed)):
            self._ask("HOOD")
        pending = config.state_get("pending_tickers")
        self.assertNotIn("PLTR", pending)
        self.assertIn("HOOD", pending)
        # PLTR dropped off the watchlist again: a new ask reaches the owner
        self._ask("PLTR", "43", "Ryan")
        self.assertEqual(sum("PLTR" in m for m in self.sent), 2)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

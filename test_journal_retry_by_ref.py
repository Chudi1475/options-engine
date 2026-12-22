"""A journaled retry must reach the same person even after /adduser or
/removeuser shifted chat_ids() positions (#148).

Run:  python test_journal_retry_by_ref.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_retryref_")
os.environ["TELEGRAM_CHAT_IDS"] = "111"

import sys
import unittest
from unittest import mock

import config
import telegram


class RetryByRef(unittest.TestCase):
    def setUp(self):
        self.sent = []

        def fake(cid, text, ops=False, start_part=0):
            self.sent.append((cid, start_part))
            return {"status": "confirmed", "parts_total": 1,
                    "parts_confirmed": 1, "message_id": 1,
                    "error_class": "", "error": None}

        self.patches = [mock.patch.object(telegram, "send_to_detailed", fake),
                        mock.patch.object(telegram, "_ref", lambda c: "r" + str(c))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_removal_before_retry_still_reaches_B(self):
        # first pass recorded [111, A=222, B=333]; B (index 2) failed
        config.state_set("extra_chat_ids", ["333"])   # A was removed since
        recs = telegram.send_detailed("CARD", only_indices=[2],
                                      refs={0: "r111", 1: "r222", 2: "r333"})
        self.assertEqual(self.sent, [("333", 0)])
        self.assertEqual(recs[0]["recipient_index"], 2)

    def test_addition_before_retry_does_not_hit_someone_else(self):
        config.state_set("extra_chat_ids", ["999", "222", "333"])
        telegram.send_detailed("CARD", only_indices=[1], start_parts={1: 1},
                               refs={0: "r111", 1: "r222", 2: "r333"})
        self.assertEqual(self.sent, [("222", 1)])

    def test_gone_recipient_is_failed_not_redirected(self):
        config.state_set("extra_chat_ids", ["333"])
        recs = telegram.send_detailed("CARD", only_indices=[1],
                                      refs={0: "r111", 1: "r222", 2: "r333"})
        self.assertEqual(self.sent, [])
        self.assertEqual(recs[0]["status"], "failed")
        self.assertEqual(recs[0]["recipient_index"], 1)

    def test_first_broadcast_unchanged(self):
        config.state_set("extra_chat_ids", ["222"])
        telegram.send_detailed("CARD")
        self.assertEqual([c for c, _ in self.sent], ["111", "222"])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

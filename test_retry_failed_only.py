"""A queued retry goes only to the members whose send failed.

One member who blocked the bot (a permanent 403) made notify() queue the
text, and flush_pending re-broadcast it as "(retry)" to every chat up to six
times, so everyone else got the same card seven times.

Run:  python test_retry_failed_only.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_retryonly_")
os.environ["TELEGRAM_BOT_TOKEN"] = "0:test"
os.environ["TELEGRAM_CHAT_IDS"] = "111,222,333"

import collections
import io
import sys
import unittest
from contextlib import redirect_stdout

import config
import scanner
import telegram


class _Resp:
    def __init__(self, code):
        self.status_code = code
        self.ok = code == 200
        self.text = "" if self.ok else "Forbidden: bot was blocked by the user"

    def json(self):
        return {"ok": self.ok, "result": {"message_id": 1}}


class RetryFailedOnly(unittest.TestCase):
    def setUp(self):
        self.got = collections.Counter()
        self.down = {"333"}
        self._post = telegram._session.post
        telegram._session.post = self._fake_post
        telegram.allow_test_send(True)
        telegram.set_ownership_state("ACTIVE")
        config.state_set("pending_sends", [])
        self.svc = scanner.Service.__new__(scanner.Service)
        self.svc.dry = False

    def tearDown(self):
        telegram._session.post = self._post
        telegram.allow_test_send(False)
        telegram.set_ownership_state("STARTING")

    def _fake_post(self, url, json=None, timeout=None):
        cid = str(json["chat_id"])
        if cid in self.down:
            return _Resp(403)
        self.got[(cid, json["text"])] += 1
        return _Resp(200)

    def _run(self, passes):
        with redirect_stdout(io.StringIO()):
            self.svc.notify("Morning card")
            for _ in range(passes):
                self.svc.flush_pending()

    def test_blocked_member_does_not_duplicate_for_everyone(self):
        self._run(8)
        self.assertEqual(self.got[("111", "Morning card")], 1)
        self.assertEqual(self.got[("222", "Morning card")], 1)
        self.assertEqual(self.got[("111", "(retry) Morning card")], 0)
        self.assertEqual(self.got[("222", "(retry) Morning card")], 0)
        self.assertEqual(config.state_get("pending_sends"), [])

    def test_the_member_who_missed_it_still_gets_the_retry(self):
        with redirect_stdout(io.StringIO()):
            self.svc.notify("Morning card")
            q = config.state_get("pending_sends")
            self.assertEqual(q[0].get("chat_ids"), ["333"])
            self.down = set()            # 333 is reachable again
            self.svc.flush_pending()
        self.assertEqual(self.got[("333", "(retry) Morning card")], 1)
        self.assertEqual(self.got[("111", "(retry) Morning card")], 0)
        self.assertEqual(config.state_get("pending_sends"), [])

    def test_unattributable_error_still_retries_everyone(self):
        self.assertIsNone(telegram.failed_chat_ids(["timeout"]))
        self.assertIsNone(telegram.failed_chat_ids(["111: x", "boom"]))
        self.assertEqual(telegram.failed_chat_ids(["333: 403 x"]), ["333"])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

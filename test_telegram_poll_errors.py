"""A getUpdates error other than 409 must be printed, once (#146).

Run:  python test_telegram_poll_errors.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_tgpoll_")
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "0:test")

import io
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import telegram


class _Resp:
    def __init__(self, code, body):
        self.status_code, self._body = code, body

    def json(self):
        return self._body


DEAD = _Resp(401, {"ok": False, "error_code": 401,
                   "description": "Unauthorized"})
GOOD = _Resp(200, {"ok": True, "result": []})


class PollErrors(unittest.TestCase):
    def setUp(self):
        telegram.allow_test_poll(True)
        telegram._poll_error = None

    def tearDown(self):
        telegram.allow_test_poll(False)

    def _poll(self, resp):
        buf = io.StringIO()
        with mock.patch.object(telegram._session, "get", return_value=resp), \
                redirect_stdout(buf):
            items, _ = telegram.get_messages()
        return items, buf.getvalue()

    def test_401_printed_once_then_recovery(self):
        items, out = self._poll(DEAD)
        self.assertEqual(items, [])
        self.assertIn("401 Unauthorized", out)
        self.assertIn("NOT being read", out)
        _, again = self._poll(DEAD)
        self.assertEqual(again, "")           # not every poll
        _, back = self._poll(GOOD)
        self.assertIn("working again", back)
        _, quiet = self._poll(GOOD)
        self.assertEqual(quiet, "")

    def test_409_still_goes_to_poll_conflict(self):
        telegram.poll_conflict()
        _, out = self._poll(_Resp(409, {"ok": False, "error_code": 409,
                                        "description": "Conflict"}))
        self.assertEqual(out, "")
        self.assertEqual(telegram.poll_conflict(), "Conflict")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

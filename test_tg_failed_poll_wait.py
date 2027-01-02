"""A long poll that fails at once must still take its timeout.

The off hours daemon loop paces itself only through
get_messages(timeout=45). A poll that failed instantly (no network, 409,
dead token, HTML 502) returned in milliseconds, so the loop spun and
flush_pending burned a queued alert's six retries in a few milliseconds
and dropped it.

Run:  python test_tg_failed_poll_wait.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_tgwait_")
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "0:test")

import io
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import requests

import telegram


class _Resp:
    def __init__(self, code, body=None, bad_json=False):
        self.status_code, self._body, self._bad = code, body, bad_json

    def json(self):
        if self._bad:
            raise ValueError("not json")
        return self._body


def _down(*a, **k):
    raise requests.exceptions.ConnectionError("network down")


class FailedPollWaits(unittest.TestCase):
    def setUp(self):
        telegram.allow_test_poll(True)
        telegram._poll_error = None
        self.waits = []
        self._old = getattr(telegram, "_poll_sleep", None)
        telegram._poll_sleep = self.waits.append

    def tearDown(self):
        telegram._poll_sleep = self._old
        telegram.allow_test_poll(False)
        telegram.poll_conflict()

    def _poll(self, timeout, **kw):
        with mock.patch.object(telegram._session, "get", **kw), \
                redirect_stdout(io.StringIO()):
            return telegram.get_messages(timeout=timeout)

    def _assert_waited(self, timeout):
        self.assertEqual(len(self.waits), 1, self.waits)
        self.assertGreater(self.waits[0], timeout - 1)
        self.assertLessEqual(self.waits[0], timeout)

    def test_connection_error_waits_out_the_long_poll(self):
        items, _ = self._poll(45, side_effect=_down)
        self.assertEqual(items, [])
        self._assert_waited(45)

    def test_409_waits(self):
        self._poll(45, return_value=_Resp(409, {
            "ok": False, "error_code": 409, "description": "Conflict"}))
        self._assert_waited(45)

    def test_dead_token_waits(self):
        self._poll(45, return_value=_Resp(401, {
            "ok": False, "error_code": 401, "description": "Unauthorized"}))
        self._assert_waited(45)

    def test_html_502_waits(self):
        self._poll(45, return_value=_Resp(502, bad_json=True))
        self._assert_waited(45)

    def test_session_peek_never_waits(self):
        self._poll(0, side_effect=_down)
        self.assertEqual(self.waits, [])

    def test_quiet_good_poll_adds_no_wait(self):
        items, _ = self._poll(45, return_value=_Resp(200, {"ok": True,
                                                           "result": []}))
        self.assertEqual(items, [])
        self.assertEqual(self.waits, [])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

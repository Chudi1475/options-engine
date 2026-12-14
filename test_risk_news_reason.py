"""The morning news check must log WHY it returned nothing.

risk_gate.anthropic_news_check returns None on a non-200 reply, on a reply
with no GREEN/YELLOW/RED verdict, and on any exception. The card then says
"the news check did not run today", which is honest, but nothing recorded
the cause. A check that fails the same way every morning (a revoked key, a
retired model id) looked identical in the logs to one skipped by the
spending policy, which does print its reason.

Every check here uses a stand-in for requests.post, so no network call is
made and nothing is billed. The three logging checks fail before the fix.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import contextlib
import io
import os
import unittest
from datetime import date
from unittest.mock import patch

import assistant
import config
import risk_gate

DAY = date(2026, 12, 14)


class _Resp:
    def __init__(self, status, text="", body=None):
        self.status_code, self.text, self._body = status, text, body or {}

    def json(self):
        return self._body


def _verdict(text):
    return _Resp(200, body={"content": [{"type": "text", "text": text}]})


class NewsCheckReason(unittest.TestCase):

    def _run(self, post):
        out = io.StringIO()
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}), \
                patch.object(config, "api_allows", return_value=(True, "")), \
                patch.object(config, "api_note_call"), \
                patch.object(assistant, "billing_hold", return_value=False), \
                patch.object(assistant, "cooldown_left_s", return_value=0), \
                patch.object(risk_gate.requests, "post", side_effect=post), \
                contextlib.redirect_stdout(out):
            got = risk_gate.anthropic_news_check(DAY)
        return got, out.getvalue()

    def test_verdict_still_parsed(self):
        got, _ = self._run(lambda *a, **k: _verdict("YELLOW: tariff headlines"))
        self.assertEqual(got, ("yellow", "tariff headlines"))

    def test_refusal_logs_status(self):
        got, log = self._run(lambda *a, **k: _Resp(404, "model not found"))
        self.assertIsNone(got)
        self.assertIn("HTTP 404", log)
        self.assertIn("model not found", log)

    def test_no_verdict_logs_reply(self):
        got, log = self._run(lambda *a, **k: _verdict("I could not search."))
        self.assertIsNone(got)
        self.assertIn("no GREEN/YELLOW/RED", log)

    def test_exception_logs_cause(self):
        def boom(*a, **k):
            raise TimeoutError("read timed out")
        got, log = self._run(boom)
        self.assertIsNone(got)
        self.assertIn("TimeoutError", log)


if __name__ == "__main__":
    unittest.main()

"""A real breaking-news take that opens with "I read it" ("I read it as
risk-on...") was dropped as an outage, because is_outage_text matched the bare
prefix "i read it". Only respond()'s own safety-decline and blank-reply notes
should match.

Run:  python test_outage_read_it.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_readit_")
os.environ["ANTHROPIC_API_KEY"] = "test"

import socket
import sys
import unittest


def _no_network(*a, **k):
    raise RuntimeError("network blocked in test")


socket.socket.connect = _no_network

import assistant  # noqa: E402
import scanner  # noqa: E402


def _post(body, err=None):
    return lambda payload, timeout, purpose="chat", force=False: (body, err)


def _text(t):
    return {"stop_reason": "end_turn", "content": [{"type": "text", "text": t}]}


class ReadItTake(unittest.TestCase):
    def setUp(self):
        self._orig = assistant._post_anthropic

    def tearDown(self):
        assistant._post_anthropic = self._orig

    def _respond(self, body):
        assistant._post_anthropic = _post(body)
        return assistant.respond({"chat_id": "newsdesk", "kind": "text",
                                  "text": "headline"}, "state",
                                 tools_enabled=False, purpose="scheduled")

    def _news_take(self, body):
        assistant._post_anthropic = _post(body)
        svc = scanner.Service.__new__(scanner.Service)
        svc.cfg = type("C", (), {"watchlist": {"SPY": "SPY"}})()
        svc.status_text = lambda: "state"
        return svc._news_take("Headline")

    def test_take_starting_i_read_it_is_forwarded(self):
        for t in ("I read it as risk-on: a cooler CPI favors SPY calls today.",
                  "I read it as noise for SPY, no trade change.",
                  "i read it, but the market already priced it in."):
            self.assertFalse(assistant.is_outage_text(t), t)
            self.assertEqual(self._news_take(_text(t)), t)

    def test_refusal_note_still_outage(self):
        take = self._respond({"stop_reason": "refusal", "content": []})
        self.assertTrue(assistant.is_outage_text(take), take)
        self.assertIsNone(self._news_take({"stop_reason": "refusal",
                                           "content": []}))

    def test_blank_note_still_outage(self):
        take = self._respond({"stop_reason": "end_turn", "content": []})
        self.assertTrue(assistant.is_outage_text(take), take)
        self.assertIsNone(self._news_take(_text("   ")))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

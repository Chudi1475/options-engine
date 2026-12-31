"""The breaking-news desk forwards assistant.respond()'s answer to members as a
"Quick read" unless assistant.is_outage_text() says it is a failure note.

Bug: the safety-refusal note ("i read it, but that one crosses a safety
line...") slipped through (the prefix list had "i read it but", no comma), and
any real take that merely contained "error" ("terror alert", "margin of
error") was dropped as an outage.

This drives every failure path of respond() through mocked transports and
checks each is caught, and that real takes with those words still go out.
Run: python test_news_take_outage.py
"""
import os
import sys
import tempfile
import unittest

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["ANTHROPIC_API_KEY"] = "test"

import assistant  # noqa: E402
import scanner  # noqa: E402


def _post(body, err=None):
    return lambda payload, timeout, purpose="chat", force=False: (body, err)


def _text(t):
    return {"stop_reason": "end_turn", "content": [{"type": "text", "text": t}]}


class NewsTakeOutageTest(unittest.TestCase):
    def setUp(self):
        self._orig = assistant._post_anthropic

    def tearDown(self):
        assistant._post_anthropic = self._orig

    def _respond(self, body, err=None):
        assistant._post_anthropic = _post(body, err)
        return assistant.respond({"chat_id": "newsdesk", "kind": "text",
                                  "text": "headline"}, "state",
                                 tools_enabled=False, purpose="scheduled")

    def _news_take(self, body, err=None):
        assistant._post_anthropic = _post(body, err)
        svc = scanner.Service.__new__(scanner.Service)
        svc.cfg = type("C", (), {"watchlist": {"SPY": "SPY"}})()
        svc.status_text = lambda: "state"
        return svc._news_take("Headline")

    def test_refusal_is_outage_and_never_forwarded(self):
        take = self._respond({"stop_reason": "refusal", "content": []})
        self.assertTrue(assistant.is_outage_text(take), take)
        self.assertIsNone(self._news_take({"stop_reason": "refusal",
                                           "content": []}))

    def test_every_respond_failure_is_outage(self):
        cases = [
            (None, "brain is resting after a rate limit, back around 3 PM CT"),
            (None, assistant.OFFLINE_TEXT),
            (None, "HTTP 500"),
            (None, "the model sent back something unreadable"),
            (None, None),
            ({"stop_reason": "refusal", "content": []}, None),
            ({"stop_reason": "end_turn", "content": []}, None),
            (_text("   "), None),
        ]
        for body, err in cases:
            take = self._respond(body, err)
            self.assertTrue(assistant.is_outage_text(take),
                            f"respond({body!r}, {err!r}) -> {take!r}")

    def test_deep_and_file_failure_notes_are_outage(self):
        notes = [
            "my deep brain isn't plugged in yet (no ANTHROPIC_API_KEY).",
            "my deep brain is unavailable: HTTP 500",
            "the deep brain read it and declined: that question crosses a "
            "safety line, so it won't answer.",
            "the deep brain came back empty, try rephrasing?",
            "I couldn't download that file. It may be over 10MB.",
            "That file doesn't look readable as text.",
            "I can't read 'x.bin' (unknown type) yet.",
            "that one hit an error on my end: boom",
        ]
        for n in notes:
            self.assertTrue(assistant.is_outage_text(n), n)

    def test_real_takes_with_error_words_are_forwarded(self):
        for t in ("SPY could slide at the open if the terror alert spreads.",
                  "Margin of error on the jobs print is wide, so puts may chop.",
                  "An error in the CPI release could whipsaw SPY today."):
            self.assertFalse(assistant.is_outage_text(t), t)
            self.assertEqual(self._news_take(_text(t)), t)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

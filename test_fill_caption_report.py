"""A captioned screenshot reporting a fill goes to the fill lane (#222).

Run:  python test_fill_caption_report.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_fillcap_")
os.environ.pop("ANTHROPIC_API_KEY", None)

import sys
import unittest

import scanner

REPLY = {"message_id": 5555, "text": "BUY SPY 640 CALL", "from_bot": True}


class CaptionReport(unittest.TestCase):
    def setUp(self):
        self.svc = scanner.Service.__new__(scanner.Service)
        self.offered = []

        def fake(item):
            self.offered.append(item)
            return "logged" if "@" in (item.get("text") or "") else None
        self.svc.try_fill_report = fake

    def item(self, kind, text):
        it = {"kind": kind, "chat_id": "111", "message_id": 9, "text": text,
              "sent_at_utc": "2026-12-23T15:00:00+00:00", "reply_to": REPLY,
              "file_id": "f1", "mime": "image/jpeg"}
        return it

    def test_photo_caption_is_offered_and_logged(self):
        r = self.svc.handle_item(self.item("photo", "bought 2 @ 1.35"))
        self.assertEqual(r, "logged")
        self.assertEqual(len(self.offered), 1)

    def test_document_caption_is_offered(self):
        r = self.svc.handle_item(self.item("document", "sold 2 @ 1.80"))
        self.assertEqual(r, "logged")

    def test_plain_text_unchanged(self):
        r = self.svc.handle_item(self.item("text", "bought 2 @ 1.35"))
        self.assertEqual(r, "logged")

    def test_photo_without_caption_not_offered(self):
        self.svc.handle_item(self.item("photo", ""))
        self.assertEqual(self.offered, [])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

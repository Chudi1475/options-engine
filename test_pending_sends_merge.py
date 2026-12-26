"""An alert queued while flush_pending runs must survive the merge, even
when the queue is at its cap (#152).

Run:  python test_pending_sends_merge.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_pending_")

import io
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import config
import scanner
import telegram


class PendingMerge(unittest.TestCase):
    def setUp(self):
        self.svc = scanner.Service.__new__(scanner.Service)
        self.svc.dry = False
        config.state_set("pending_sends",
                         [{"text": f"old {i}", "tries": 0} for i in range(50)])

    def _flush_with_enqueue_during(self, new_text):
        calls = {"n": 0}

        def send(text):
            calls["n"] += 1
            if calls["n"] == 1:
                # the news thread hits a failed send mid-flush
                with mock.patch.object(telegram, "send", lambda t: ["down"]):
                    self.svc.notify(new_text)
            return ["still down"]

        with mock.patch.object(telegram, "send", send), \
                mock.patch.object(scanner, "log_alert", lambda *a, **k: None), \
                redirect_stdout(io.StringIO()) as out:
            self.svc.flush_pending()
        return out.getvalue()

    def test_alert_enqueued_during_full_flush_survives(self):
        out = self._flush_with_enqueue_during("STOP SPY 500C")
        texts = [x["text"] if isinstance(x, dict) else x
                 for x in config.state_get("pending_sends", [])]
        self.assertIn("STOP SPY 500C", texts)
        self.assertLessEqual(len(texts), scanner.PENDING_CAP)
        self.assertIn("dropping", out)   # the cap trims out loud now

    def test_processed_items_not_duplicated(self):
        self._flush_with_enqueue_during("NEW")
        texts = [x["text"] for x in config.state_get("pending_sends", [])]
        self.assertEqual(len(texts), len(set(texts)))

    def test_cap_helper(self):
        with redirect_stdout(io.StringIO()):
            q = scanner._cap_pending([{"text": str(i)} for i in range(53)])
        self.assertEqual([x["text"] for x in q][:1], ["3"])
        self.assertEqual(len(q), 50)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

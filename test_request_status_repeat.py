"""Repeating /done, /approve or /reject must not re-text the member.

cmd_request_status always set the status and notified the asker, so a double
tap sent the same update twice. A real change of status still notifies.

    python test_request_status_repeat.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_req_repeat_")

import sys  # noqa: E402
import unittest  # noqa: E402

import config  # noqa: E402
import intake  # noqa: E402
import scanner  # noqa: E402
import telegram  # noqa: E402


class RequestStatusRepeat(unittest.TestCase):
    def setUp(self):
        self.saved = (telegram.send_to, telegram.primary_owner_id, telegram.is_owner)
        self.sent = []
        telegram.send_to = lambda cid, text, **k: self.sent.append((cid, text)) or None
        telegram.primary_owner_id = lambda: "111"
        telegram.is_owner = lambda chat_id: True
        config.state_set(intake.Q_KEY, [
            {"id": 5, "chat_id": "222", "who": "Ryan", "text": "add NVDA",
             "status": "open", "bucket": "feature"}])
        self.svc = scanner.Service.__new__(scanner.Service)

    def tearDown(self):
        telegram.send_to, telegram.primary_owner_id, telegram.is_owner = self.saved
        config.state_set(intake.Q_KEY, [])

    def run_cmd(self, cmd, args):
        return self.svc.run_command(cmd, args, "111")

    def test_repeat_done_texts_once(self):
        self.run_cmd("/done", "5")
        reply = self.run_cmd("/done", "5")
        self.assertEqual(len(self.sent), 1, self.sent)
        self.assertIn("#5 is already done", reply)
        self.assertIn("Ryan was told then", reply)

    def test_each_command_repeat(self):
        for cmd, status in (("/approve", "approved"), ("/reject", "rejected")):
            self.sent.clear()
            config.state_set(intake.Q_KEY, [
                {"id": 5, "chat_id": "222", "who": "Ryan", "text": "add NVDA",
                 "status": "open", "bucket": "feature"}])
            self.run_cmd(cmd, "5")
            self.assertIn(f"already {status}", self.run_cmd(cmd, "#5"))
            self.assertEqual(len(self.sent), 1, (cmd, self.sent))

    def test_a_real_change_still_notifies(self):
        self.run_cmd("/approve", "5")
        self.run_cmd("/done", "5")
        self.assertEqual(len(self.sent), 2)
        self.assertIn("is live now", self.sent[-1][1])
        self.assertEqual(intake.find(5)["status"], "done")

    def test_unknown_id_unchanged(self):
        self.assertIn("No request #9", self.run_cmd("/done", "9"))
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

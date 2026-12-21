"""/adduser and /removeuser must not confirm a change that was not saved (#140).

Run:  python test_user_access_confirm_saved.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_access_")
os.environ["TELEGRAM_CHAT_IDS"] = "111"

import io
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import config
import telegram
from scanner import Service

_REAL_LOAD = config.load_state


def _unreadable(*a, **k):
    """The strict read a writer does fails; a plain read still works."""
    if k.get("strict"):
        raise config._StateUnavailable("simulated unreadable state.json")
    return _REAL_LOAD(*a, **k)


class AccessConfirmSaved(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.p = mock.patch.object(telegram, "send_to",
                                   lambda cid, text: self.sent.append(str(cid)))
        self.p.start()
        self.svc = Service.__new__(Service)
        config.state_set("extra_chat_ids", [])
        config.state_set("pending_chats", {})

    def tearDown(self):
        self.p.stop()

    def _broken(self, fn, *a):
        with mock.patch.object(config, "load_state", _unreadable), \
                redirect_stdout(io.StringIO()):
            return fn(*a)

    def test_removeuser_not_saved_says_still_has_access(self):
        self.svc.cmd_adduser("222")
        msg = self._broken(self.svc.cmd_removeuser, "222")
        self.assertNotIn("won't get alerts", msg)
        self.assertIn("STILL has access", msg)
        self.assertIn("222", config.state_get("extra_chat_ids", []))

    def test_adduser_not_saved_sends_no_welcome(self):
        msg = self._broken(self.svc.cmd_adduser, "333")
        self.assertNotIn("Added", msg)
        self.assertIn("NOT added", msg)
        self.assertNotIn("333", self.sent)
        self.assertNotIn("333", config.state_get("extra_chat_ids", []))

    def test_happy_path_unchanged(self):
        self.assertIn("Added", self.svc.cmd_adduser("444"))
        self.assertIn("444", self.sent)
        self.assertIn("Removed", self.svc.cmd_removeuser("444"))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

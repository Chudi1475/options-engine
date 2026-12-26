"""/adduser must only store a real Telegram chat id.

Any text used to be appended to extra_chat_ids. Every broadcast then failed
for it, and notify() re-sent each errored alert to everyone as "(retry)"
duplicates. A chat id is an integer, negative for groups.

    python test_adduser_chat_id.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_adduser_")

import sys  # noqa: E402
import unittest  # noqa: E402

import config  # noqa: E402
import scanner  # noqa: E402
import telegram  # noqa: E402


class AddUserChatId(unittest.TestCase):
    def setUp(self):
        self.saved = (telegram.is_owner, telegram.send_to, telegram.owner_ids)
        self.sent = []
        telegram.is_owner = lambda chat_id: True
        telegram.owner_ids = lambda: ["111"]
        telegram.send_to = lambda cid, text, **k: self.sent.append(cid)
        config.state_set("extra_chat_ids", [])
        config.state_set("pending_chats", {})
        self.svc = scanner.Service.__new__(scanner.Service)

    def tearDown(self):
        telegram.is_owner, telegram.send_to, telegram.owner_ids = self.saved
        config.state_set("extra_chat_ids", [])
        config.state_set("pending_chats", {})

    def add(self, args):
        return self.svc.run_command("/adduser", args, "111")

    def test_rejects_non_ids(self):
        for bad in ("bob", "@bob", "12345a", "123 456", "+123", "1.5", "--5"):
            reply = self.add(bad)
            self.assertNotIn("Added", reply, f"{bad!r} -> {reply!r}")
            self.assertIn("isn't a chat ID", reply, bad)
        self.assertEqual(config.state_get("extra_chat_ids", []), [])
        self.assertEqual(self.sent, [], "no welcome text for a rejected id")

    def test_accepts_user_and_group_ids(self):
        self.assertIn("Added", self.add("123456789"))
        self.assertIn("Added", self.add("-1001234567890"))
        self.assertEqual(config.state_get("extra_chat_ids"),
                         ["123456789", "-1001234567890"])
        self.assertEqual(self.sent, ["123456789", "-1001234567890"])

    def test_pending_chat_still_added_without_args(self):
        config.state_set("pending_chats", {"987654321": "Sam"})
        reply = self.add("")
        self.assertIn("Added Sam (id 987654321)", reply)

    def test_removeuser_can_clear_an_old_bad_entry(self):
        config.state_set("extra_chat_ids", ["bob"])
        reply = self.svc.run_command("/removeuser", "bob", "111")
        self.assertNotIn("bob", config.state_get("extra_chat_ids", []), reply)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

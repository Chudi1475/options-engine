"""/reqfrom must not confirm access it never saved (#144).

Run:  python test_reqfrom_confirm_saved.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_reqfrom_")
os.environ["TELEGRAM_CHAT_IDS"] = "111"

import io
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import config
import intake

_REAL_LOAD = config.load_state


def _unreadable(*a, **k):
    """The strict read a writer does fails; a plain read still works."""
    if k.get("strict"):
        raise config._StateUnavailable("simulated unreadable state.json")
    return _REAL_LOAD(*a, **k)


class ReqfromConfirmSaved(unittest.TestCase):
    def setUp(self):
        config.state_set(intake.ALLOW_KEY, {})
        config.state_set("extra_chat_ids", [])

    def _broken(self, args):
        with mock.patch.object(config, "load_state", _unreadable), \
                redirect_stdout(io.StringIO()):
            return intake.reqfrom_command(args)

    def test_add_not_saved(self):
        msg = self._broken("add 222 Ryan")
        self.assertNotIn("can now file requests", msg)
        self.assertNotIn("get alerts now", msg)
        self.assertIn("NOT file requests yet", msg)
        self.assertNotIn("222", config.state_get(intake.ALLOW_KEY, {}))

    def test_remove_not_saved(self):
        intake.reqfrom_command("add 222 Ryan")
        msg = self._broken("remove 222")
        self.assertNotIn("Removed", msg)
        self.assertIn("STILL file requests", msg)
        self.assertIn("222", config.state_get(intake.ALLOW_KEY, {}))

    def test_user_write_failing_is_not_claimed(self):
        real = config.state_set

        def only_allow(key, value):
            return real(key, value) if key == intake.ALLOW_KEY else False

        with mock.patch.object(config, "state_set", only_allow):
            msg = intake.reqfrom_command("add 333 Kelechi")
        self.assertIn("can now file requests", msg)
        self.assertNotIn("get alerts now", msg)

    def test_happy_path_unchanged(self):
        msg = intake.reqfrom_command("add 444 Ryan")
        self.assertIn("can now file requests", msg)
        self.assertIn("get alerts now", msg)
        self.assertIn("Removed", intake.reqfrom_command("remove 444"))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

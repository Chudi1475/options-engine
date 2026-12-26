"""/risk and /setaccount must not confirm a setting that was not saved (#142).

Run:  python test_risk_account_confirm_saved.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_riskacct_")
os.environ["TELEGRAM_CHAT_IDS"] = "111"

import io
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import config
from scanner import Service

_REAL_LOAD = config.load_state


def _unreadable(*a, **k):
    """The strict read a writer does fails; a plain read still works."""
    if k.get("strict"):
        raise config._StateUnavailable("simulated unreadable state.json")
    return _REAL_LOAD(*a, **k)


class RiskAccountConfirmSaved(unittest.TestCase):
    def setUp(self):
        self.svc = Service.__new__(Service)
        config.state_set("risk_override", None)
        config.state_set("account_value", 10000.0)

    def _cmd(self, cmd, args, broken=False):
        buf = io.StringIO()
        with redirect_stdout(buf):
            if broken:
                with mock.patch.object(config, "load_state", _unreadable):
                    return self.svc.run_command(cmd, args, chat_id="111")
            return self.svc.run_command(cmd, args, chat_id="111")

    def test_risk_not_saved_says_so(self):
        msg = self._cmd("/risk", "red earnings", broken=True)
        self.assertNotIn("HALVED", msg)
        self.assertIn("NOT changed", msg)
        self.assertIsNone(config.state_get("risk_override"))

    def test_setaccount_not_saved_says_so(self):
        msg = self._cmd("/setaccount", "25000", broken=True)
        self.assertNotIn("Account set", msg)
        self.assertIn("unchanged", msg)
        self.assertEqual(config.state_get("account_value"), 10000.0)

    def test_happy_path_unchanged(self):
        self.assertIn("RED", self._cmd("/risk", "red earnings"))
        self.assertIn("Account set", self._cmd("/setaccount", "25000"))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

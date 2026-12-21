"""A skipped state.json update must not read as a KeyError or a wrong id (#136).

Run:  python test_intake_state_skip.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_intake_")

import io
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import config
import intake


def _unreadable(*a, **k):
    if k.get("strict"):
        raise config._StateUnavailable("simulated unreadable state.json")
    return {}


class IntakeStateSkip(unittest.TestCase):
    def test_state_update_reports_result(self):
        self.assertTrue(config.state_update("t_key", lambda v: 1, 0))
        with mock.patch.object(config, "load_state", _unreadable), \
                redirect_stdout(io.StringIO()):
            self.assertFalse(config.state_update("t_key", lambda v: 2, 0))

    def test_add_request_says_not_saved(self):
        with mock.patch.object(config, "load_state", _unreadable), \
                mock.patch.object(intake.telegram, "send_to", lambda *a, **k: None), \
                redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError) as cm:
                intake.add_request("111", "Ryan", "add NVDA", "needs_boss")
        self.assertIn("NOT saved", str(cm.exception))

    def test_set_status_distinguishes_unsaved_from_missing(self):
        with mock.patch.object(intake.telegram, "send_to", lambda *a, **k: None), \
                mock.patch.object(intake.telegram, "primary_owner_id", lambda: None):
            e = intake.add_request("111", "Ryan", "add NVDA", "needs_boss")
        self.assertEqual(intake.set_status(99999, "approved"), (None, False))
        with mock.patch.object(config, "load_state", _unreadable), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(intake.set_status(e["id"], "approved"), (None, None))
        self.assertEqual(intake.find(e["id"])["status"], "open")
        entry, ok = intake.set_status(e["id"], "approved")
        self.assertTrue(ok)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

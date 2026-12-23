"""The exit test's 'bot plan today' label must come from config (#160).

Run:  python test_exit_shadow_label.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_shadowlbl_")

import sys
import unittest
from unittest import mock

import config
import exit_shadow


class ShadowLabel(unittest.TestCase):
    def test_default_label_unchanged(self):
        _, s = exit_shadow.score([], {})
        self.assertEqual(
            s["now"]["label"],
            f"bot plan today (half at +{config.TP_HALF_PCT:g}, rest on "
            f"{config.RUNNER_GIVEBACK_PCT:g} pt drop)")

    def test_label_follows_overridden_settings(self):
        with mock.patch.object(config, "TP_HALF_PCT", 30.0), \
                mock.patch.object(config, "RUNNER_GIVEBACK_PCT", 35.0):
            _, s = exit_shadow.score([], {})
        self.assertIn("+30", s["now"]["label"])
        self.assertIn("35 pt", s["now"]["label"])
        self.assertNotIn("+25", s["now"]["label"])


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

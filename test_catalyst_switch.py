"""CATALYST_WATCH_ENABLED must read like every other on/off switch.

scanner.maybe_catalyst_watch compared os.environ value .lower() != "true",
so 1, yes, on, or "true " with a trailing space left the watch silently
off, while every switch in config.py accepts 1/true/yes/on and strips
spaces. Now config.catalyst_watch_enabled() applies the shared rule and
the scanner calls it. Fails before: the helper did not exist and the
scanner read the variable itself.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import os
import unittest
from pathlib import Path
from unittest.mock import patch

import config

ROOT = Path(__file__).resolve().parent


class CatalystSwitch(unittest.TestCase):

    def _on(self, value):
        env = {k: v for k, v in os.environ.items()
               if k != "CATALYST_WATCH_ENABLED"}
        if value is not None:
            env["CATALYST_WATCH_ENABLED"] = value
        with patch.dict(os.environ, env, clear=True):
            return config.catalyst_watch_enabled()

    def test_on_values(self):
        for v in ("1", "true", "TRUE", "yes", "on", "true "):
            self.assertTrue(self._on(v), repr(v))

    def test_off_values(self):
        for v in (None, "", "0", "false", "no", "off", "maybe"):
            self.assertFalse(self._on(v), repr(v))

    def test_scanner_uses_the_shared_rule(self):
        src = (ROOT / "scanner.py").read_text(encoding="utf-8")
        self.assertIn("config.catalyst_watch_enabled()", src)
        self.assertNotIn('"CATALYST_WATCH_ENABLED"', src)


if __name__ == "__main__":
    unittest.main()

"""log_trade must not publish over a user_trades.json it could not read (#132).

Run:  python test_trades_ledger_no_wipe.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_trades_")

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import assistant


class TradesNoWipe(unittest.TestCase):
    def setUp(self):
        assistant.TRADES_FILE.write_text(json.dumps({
            "u1": [{"date": "2026-12-01", "profit_dollars": 100.0,
                    "ticker": "SPX", "note": ""}],
            "u2": [{"date": "2026-12-02", "profit_dollars": -50.0,
                    "ticker": "QQQ", "note": ""}]}), encoding="utf-8")

    def test_unreadable_file_is_kept(self):
        before = assistant.TRADES_FILE.read_text(encoding="utf-8")
        real = Path.read_text

        def flaky(self, *a, **k):
            if self == assistant.TRADES_FILE:
                raise PermissionError("WinError 5 access denied")
            return real(self, *a, **k)

        with mock.patch.object(Path, "read_text", flaky):
            with self.assertRaises(OSError):
                assistant.log_trade("u3", 25, "SPY")
        self.assertEqual(assistant.TRADES_FILE.read_text(encoding="utf-8"), before)

    def test_corrupt_file_is_kept(self):
        assistant.TRADES_FILE.write_text('{"u1": [', encoding="utf-8")
        with self.assertRaises(OSError):
            assistant.log_trade("u3", 25, "SPY")
        self.assertEqual(assistant.TRADES_FILE.read_text(encoding="utf-8"), '{"u1": [')

    def test_tool_reports_error(self):
        assistant.TRADES_FILE.write_text('{"u1": [', encoding="utf-8")
        out = json.loads(assistant._run_tool(
            "log_trade_result", {"profit_dollars": 25}, "u3"))
        self.assertIn("error", out)
        self.assertIn("NOT logged", out["error"])

    def test_normal_log_keeps_others(self):
        assistant.log_trade("u3", 25, "SPY")
        data = json.loads(assistant.TRADES_FILE.read_text(encoding="utf-8"))
        self.assertEqual(sorted(data), ["u1", "u2", "u3"])

    def test_score_still_tolerant(self):
        assistant.TRADES_FILE.write_text('{"u1": [', encoding="utf-8")
        self.assertIsInstance(assistant.score("u1"), dict)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

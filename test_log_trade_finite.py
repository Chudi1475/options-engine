"""log_trade must refuse nan/inf so one bad call can't break /score (#177).

Run:  python test_log_trade_finite.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_logfinite_")

import json
import sys
import unittest

import assistant


class LogTradeFinite(unittest.TestCase):
    def test_non_finite_refused_and_not_saved(self):
        assistant.log_trade("42", 500, "SPY")
        for bad in ("nan", "inf", "-inf", float("nan")):
            with self.subTest(bad=bad):
                out = json.loads(assistant._run_tool(
                    "log_trade_result", {"profit_dollars": bad}, "42"))
                self.assertIn("error", out)
        self.assertEqual(assistant.score("42")["entries"], 1)
        line = assistant.score_line("42")
        self.assertNotIn("nan", line)
        self.assertIn("+500 dollars", line)

    def test_real_amounts_still_logged(self):
        assistant.log_trade("7", "-120.456", "TSLA")
        self.assertEqual(assistant.score("7")["total_dollars"], -120.46)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

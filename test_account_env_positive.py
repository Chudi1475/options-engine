"""ACCOUNT_VALUE / ACCOUNT_SIZE <= 0 counts as not set, like /setaccount.

/setaccount refuses a size <= 0, but the env var was taken as is, so
ACCOUNT_VALUE=-25000 printed "≈ $-1,500" on every entry card.

    python test_account_env_positive.py
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_account_env_pos_")
for _n in ("ACCOUNT_VALUE", "ACCOUNT_SIZE"):
    os.environ.pop(_n, None)

import contextlib  # noqa: E402
import io  # noqa: E402
import sys  # noqa: E402
import unittest  # noqa: E402

import cards  # noqa: E402
import config  # noqa: E402


class AccountEnvPositive(unittest.TestCase):
    def setUp(self):
        config.state_set("account_value", None)
        for n in ("ACCOUNT_VALUE", "ACCOUNT_SIZE"):
            os.environ.pop(n, None)

    tearDown = setUp

    def test_negative_env_is_not_set(self):
        os.environ["ACCOUNT_VALUE"] = "-25000"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertIsNone(config.account_value())
        self.assertIn("ACCOUNT_VALUE=-25000", out.getvalue())
        lines, dollars = cards.size_lines(config.RISK_PER_TRADE_PCT, 1.35,
                                          False)
        self.assertIsNone(dollars)
        self.assertNotIn("$-", "\n".join(lines))

    def test_zero_env_is_not_set(self):
        os.environ["ACCOUNT_VALUE"] = "0"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(config.account_value())

    def test_bad_first_var_falls_through_to_second(self):
        os.environ["ACCOUNT_VALUE"] = "-5"
        os.environ["ACCOUNT_SIZE"] = "30000"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(config.account_value(), 30000.0)

    def test_positive_env_unchanged(self):
        os.environ["ACCOUNT_VALUE"] = "$25,000"
        self.assertEqual(config.account_value(), 25000.0)

    def test_setaccount_still_wins(self):
        os.environ["ACCOUNT_VALUE"] = "-25000"
        config.state_set("account_value", 40000.0)
        self.assertEqual(config.account_value(), 40000.0)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

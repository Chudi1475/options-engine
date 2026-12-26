"""An account size must be a finite number.

float() accepts "nan", "inf" and overflows like "1e400". /setaccount used to
store them, and then cards.size_lines raised on every entry card. A bad value
already in state.json, or in ACCOUNT_VALUE, now counts as not set.

    python test_account_value_finite.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_account_finite_")
for _n in ("ACCOUNT_VALUE", "ACCOUNT_SIZE"):
    os.environ.pop(_n, None)

import sys  # noqa: E402
import unittest  # noqa: E402

import cards  # noqa: E402
import config  # noqa: E402
import scanner  # noqa: E402
import telegram  # noqa: E402

USAGE = "Usage: /setaccount"


def service():
    svc = scanner.Service.__new__(scanner.Service)
    return svc


class AccountFinite(unittest.TestCase):
    def setUp(self):
        self.saved_owner = telegram.is_owner
        telegram.is_owner = lambda chat_id: True
        config.state_set("account_value", None)
        for n in ("ACCOUNT_VALUE", "ACCOUNT_SIZE"):
            os.environ.pop(n, None)

    def tearDown(self):
        telegram.is_owner = self.saved_owner
        config.state_set("account_value", None)
        for n in ("ACCOUNT_VALUE", "ACCOUNT_SIZE"):
            os.environ.pop(n, None)

    def test_setaccount_rejects_non_finite(self):
        for bad in ("nan", "inf", "Infinity", "-inf", "1e400", "", "abc", "0", "-5"):
            reply = service().run_command("/setaccount", bad, "owner")
            self.assertTrue(reply.startswith(USAGE), f"{bad!r} -> {reply!r}")
            self.assertIsNone(config.state_get("account_value"),
                              f"{bad!r} was stored")

    def test_setaccount_accepts_money(self):
        reply = service().run_command("/setaccount", "$25,000", "owner")
        self.assertTrue(reply.startswith("Account set: $25,000"), reply)
        self.assertEqual(config.account_value(), 25000.0)

    def test_stored_nan_counts_as_unset(self):
        config.state_set("account_value", float("nan"))
        self.assertIsNone(config.account_value())
        os.environ["ACCOUNT_VALUE"] = "10,000"
        self.assertEqual(config.account_value(), 10000.0)

    def test_env_inf_counts_as_unset(self):
        os.environ["ACCOUNT_VALUE"] = "inf"
        self.assertIsNone(config.account_value())
        os.environ["ACCOUNT_SIZE"] = "$5000"
        self.assertEqual(config.account_value(), 5000.0)

    def test_stored_zero_still_honored(self):
        config.state_set("account_value", 0)
        os.environ["ACCOUNT_VALUE"] = "9000"
        self.assertEqual(config.account_value(), 0.0)

    def test_size_lines_survives_a_bad_stored_value(self):
        config.state_set("account_value", float("inf"))
        lines, dollars = cards.size_lines(1.0, 2.5, False)
        self.assertIsNone(dollars)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

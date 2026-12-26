"""/reload marks an allowed setup whose ticker is not on the watchlist.

scan_entries only walks cfg.watchlist, so such a setup can never alert, but
/reload listed it as plainly live (issue #110). Text only: the allow-list and
the watchlist are not changed.
"""
import os
import sys
import tempfile
import types
import unittest
from datetime import time

os.environ["BOT_TEST_MODE"] = "1"
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="kelbot_reload_"))

import scanner  # noqa: E402


def _svc(watchlist, allowed, per):
    svc = types.SimpleNamespace(
        cfg=types.SimpleNamespace(watchlist=watchlist,
                                  entry_start=time(9, 45),
                                  entry_end=time(10, 30), mom_bars=3),
        ALLOWED_SETUPS=frozenset(allowed),
        backtest_old={"per_setup": per},
        live_params_note="live_params.json applied: watchlist SPY, QQQ",
        reload_tunables=lambda: None)
    if hasattr(scanner.Service, "_allow_note"):
        svc._allow_note = types.MethodType(scanner.Service._allow_note, svc)
    return svc


class ReloadUnwatchedSetup(unittest.TestCase):
    def reply(self, *a):
        return scanner.Service.cmd_reload(_svc(*a))

    def test_unwatched_ticker_is_flagged(self):
        r = self.reply({"SPY": "SPY", "QQQ": "QQQ"}, {"SPY:call", "TSLA:put"},
                       {"SPY:call": {}, "TSLA:put": {}})
        self.assertIn("TSLA:put (TSLA isn't on the watchlist, cannot alert)", r)
        self.assertIn("Alert allow-list: SPY:call, TSLA:put (", r)

    def test_watched_with_stats_is_plain(self):
        r = self.reply({"SPY": "SPY", "TSLA": "TSLA"}, {"SPY:call", "TSLA:put"},
                       {"SPY:call": {}, "TSLA:put": {}})
        self.assertIn("Alert allow-list: SPY:call, TSLA:put\n", r)

    def test_missing_stats_note_unchanged(self):
        r = self.reply({"SPY": "SPY"}, {"SPY:call"}, {})
        self.assertIn("SPY:call (no backtest stats yet, cannot alert)", r)

    def test_no_em_dash(self):
        r = self.reply({"SPY": "SPY"}, {"TSLA:put"}, {})
        self.assertNotIn("\u2014", r)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

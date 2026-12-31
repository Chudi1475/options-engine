"""An offline settle grades the old-rules shadow at the last price the SHADOW
saw, not the NEW-rules stop price last_mark_pct froze at.

Run:  python test_shadow_force_expire_last_pct.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_shadowlast_")

import json
import sys
import unittest
from datetime import date, datetime

import config
import positions


def make_book():
    book = positions.PositionBook(path=config.DATA_DIR / "shadow_last.json")
    book.positions = []
    p = positions.Position(
        id="s", date="2026-12-29", time_et="10:00:00", ticker="SPY",
        direction="call", right="C", strike=600.0, expiry="2026-12-29",
        entry_mid=2.0, entry_source="quote", paper=False,
        old_bracket={"target_pct": 10, "stop_pct": -60})
    book.positions.append(p)
    return book, p


class ShadowLastPct(unittest.TestCase):
    def test_offline_bell_settles_shadow_at_its_own_last_price(self):
        book, p = make_book()
        # -52%: below the new stop (stamped at entry), above the old -60 stop
        positions.step(p, datetime(2026, 12, 29, 10, 30), 0.96, "quote",
                       None, False, p.old_bracket)
        self.assertEqual(p.state, "closed")
        self.assertEqual(p.old_rules["status"], "open")
        # recovers to +5%: the shadow sees it and stays open (target +10)
        positions.step(p, datetime(2026, 12, 29, 14, 0), 2.10, "quote",
                       None, False, p.old_bracket)
        self.assertEqual(p.last_mark_pct, -52.0)   # frozen at the stop
        book.needs_monitoring(date(2026, 12, 30))  # bot was offline at 16:00
        self.assertEqual(p.old_rules["status"], "closed")
        self.assertEqual(p.old_rules["exit_pct"], 5.0)
        self.assertEqual(p.old_rules["exit_reason"], "old time stop (last known)")

    def test_legacy_shadow_without_last_pct_falls_back(self):
        book, p = make_book()
        p.last_mark_pct, p.last_mark = 12.0, 2.24
        self.assertNotIn("last_pct", p.old_rules)
        book.needs_monitoring(date(2026, 12, 30))
        self.assertEqual(p.old_rules["exit_pct"], 12.0)

    def test_last_pct_round_trips_and_old_rows_load(self):
        book, p = make_book()
        positions.step(p, datetime(2026, 12, 29, 10, 30), 2.10, "quote",
                       None, False, p.old_bracket)
        book.save()
        again = positions.PositionBook(path=book.path)
        q = [x for x in again.positions if x.id == "s"][0]
        self.assertEqual(q.old_rules.get("last_pct"), 5.0)
        self.assertEqual(q.old_rules.get("last_time"), "10:30:00")
        # a row saved before last_pct existed still loads and settles on
        # the position's last mark, exactly as before
        row = positions._row(q)
        row["old_rules"] = {"status": "open", "exit_pct": None,
                            "exit_reason": None, "exit_time": None}
        legacy = positions.position_from_row(row)
        book.positions = [legacy]
        book.needs_monitoring(date(2026, 12, 30))
        self.assertEqual(legacy.old_rules["exit_pct"], legacy.last_mark_pct)

if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

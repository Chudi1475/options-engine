"""Exit shadow: the higher take-profit test the owner asked for on 2026-11-22.

It replays other exit rules on the quotes the recorder kept and puts the
result in the weekly scoreboard. It must never change an alert, must agree
with the live exit logic on the current rule, and must never break the report.

Fails before this change: there was no exit_shadow module and the weekly
report had no EXIT TEST block.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import config

config.DATA_DIR = Path(tempfile.mkdtemp(prefix="kelbot_shadow_"))

import exit_shadow     # noqa: E402
import positions       # noqa: E402
import scoreboard      # noqa: E402
import trade_recorder  # noqa: E402

ET = ZoneInfo("America/New_York")
ENTRY = 2.00


def _pos(pid, day="2026-11-23", expiry="2026-12-31"):
    return positions.Position(
        id=pid, date=day, time_et="10:00:00", ticker="SPY", direction="call",
        right="C", strike=700.0, expiry=expiry, entry_mid=ENTRY,
        entry_source="quote", stop_pct=-50.0)


def _live(pcts):
    """Run the real positions.step over a path and return its final result."""
    p = _pos("live")
    t = datetime(2026, 11, 23, 10, 0, tzinfo=ET)
    for x in pcts:
        positions.step(p, t, ENTRY * (1 + x / 100), "quote", None, False,
                       {"target_pct": 15, "stop_pct": -60})
        t += timedelta(seconds=15)
        if p.state == "closed":
            break
    return p.final_pnl_pct


PATHS = {
    "runner": [0, 10, 26, 40, 80, 70, 45, 39, 30],
    "stop": [0, -20, -51, 10],
    "half_then_stop": [0, 30, 10, -30, -55],
    "big_day": [0, 30, 60, 120, 150, 130, 105, 90],
}


class MatchesTheLiveExit(unittest.TestCase):

    def test_current_rule_equals_positions_step(self):
        arm, give, frac = exit_shadow.current_rule()
        for name, path in PATHS.items():
            with self.subTest(name):
                self.assertAlmostEqual(
                    exit_shadow.simulate(path, -50.0, arm, give, frac),
                    _live(path), places=1)


class Candidates(unittest.TestCase):

    def test_one_contract_rules(self):
        path = PATHS["runner"]
        _, arm, give, frac = exit_shadow.CANDIDATES["one_now"]
        self.assertEqual(exit_shadow.simulate(path, -50, arm, give, frac), 26)
        _, arm, give, frac = exit_shadow.CANDIDATES["one_trail20"]
        self.assertEqual(exit_shadow.simulate(path, -50, arm, give, frac), 45)
        _, arm, give, frac = exit_shadow.CANDIDATES["one_trail30"]
        self.assertEqual(exit_shadow.simulate(path, -50, arm, give, frac), 45)

    def test_a_trade_that_never_arms_keeps_the_stop(self):
        for k, (_, arm, give, frac) in exit_shadow.CANDIDATES.items():
            with self.subTest(k):
                self.assertEqual(exit_shadow.simulate(
                    PATHS["stop"], -50, arm, give, frac), -51)

    def test_selection_report_is_on_file_and_labeled(self):
        rep = json.loads((Path(__file__).parent / "reports" /
                          "exit_shadow_replay.json").read_text())
        self.assertIn("SELECTION", rep["kind"])
        self.assertEqual(set(rep["rules"]),
                         {"now", *exit_shadow.CANDIDATES})
        self.assertLess(rep["last"], exit_shadow.SHADOW_START)


def _write_samples(day, pid, pcts):
    path = trade_recorder.path_for("samples", day)
    with open(path, "w", encoding="utf-8") as fh:
        for i, x in enumerate(pcts):
            fh.write(json.dumps({
                "position_id": pid, "contract_role": "chosen",
                "is_model": False, "mark": round(ENTRY * (1 + x / 100), 4),
                "recorded_at_utc": f"{day}T15:{i // 60:02d}:{i % 60:02d}+00:00",
            }) + "\n")
        fh.write(json.dumps({"position_id": pid, "contract_role": "chosen",
                             "is_model": True, "mark": 99.0,
                             "recorded_at_utc": f"{day}T16:00:00+00:00"}) + "\n")


class WeeklyBlock(unittest.TestCase):

    def setUp(self):
        for f in trade_recorder.recorder_dir().glob("*"):
            f.unlink()
        self.book = positions.PositionBook(config.DATA_DIR / "p.json")
        p = _pos("w1")
        p.state, p.final_pnl_pct = "closed", 40.0
        old = _pos("before", day="2026-11-20")
        old.state, old.final_pnl_pct = "closed", 10.0
        self.book.positions = [p, old]
        _write_samples("2026-11-23", "w1", PATHS["runner"])
        _write_samples("2026-11-20", "before", PATHS["stop"])

    def test_lines_use_only_out_of_sample_trades(self):
        lines = exit_shadow.weekly_lines(self.book, date(2026, 11, 27))
        text = "\n".join(lines)
        self.assertIn("1 trade since 11/21", text)
        self.assertIn("1 contract, sell all at +25 (today's card): +26%", text)
        self.assertIn("past +25 sell on a 20 pt drop: +45%", text)
        self.assertIn("Leading so far (verdict 12/4)", text)
        self.assertIn("Small sample", text)
        self.assertNotIn("—", text)

    def test_verdict_on_the_judge_date(self):
        text = "\n".join(exit_shadow.weekly_lines(self.book, date(2026, 12, 4)))
        self.assertIn("VERDICT (2 week test done)", text)

    def test_no_trades_yet(self):
        self.book.positions = self.book.positions[1:]
        text = "\n".join(exit_shadow.weekly_lines(self.book, date(2026, 11, 27)))
        self.assertIn("no trades since 11/21 yet", text)

    def test_a_broken_recorder_never_raises(self):
        with patch.object(trade_recorder, "read_records",
                          side_effect=OSError("disk gone")):
            text = "\n".join(exit_shadow.weekly_lines(self.book,
                                                      date(2026, 11, 27)))
        self.assertIn("unavailable this week", text)

    def test_no_winner_reads_n_a_not_zero(self):
        # every rule loses on a straight stop path: there is no average win
        self.book.positions[0].final_pnl_pct = -51.0
        _write_samples("2026-11-23", "w1", PATHS["stop"])
        text = "\n".join(exit_shadow.weekly_lines(self.book, date(2026, 11, 27)))
        self.assertIn("avg win n/a)", text)
        self.assertNotIn("avg win +0%", text)

    def test_weekly_report_carries_the_block(self):
        text = scoreboard.weekly_report(self.book, None, None,
                                        date(2026, 11, 27))
        self.assertIn("EXIT TEST (measuring only, alerts unchanged)", text)


if __name__ == "__main__":
    unittest.main(verbosity=1)

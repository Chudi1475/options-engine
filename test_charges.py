"""Issues 9 and 10: the version name, and /charges in plain words.

/charges tells the owner what the bot costs. Every number in it comes from the
cost rows the bot already writes, so these checks build a cost log by hand and
read the reply back: counts per window, dollars only where a row carries a
price, an unpriced call named as unpriced instead of shown as free, and the
command kept to the owner.

The name is one constant, and the help list and the health text both read it.

Every check here fails on the build before this change: there was no charges
module, no /charges command and no VERSION_NAME.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()
for _k in ("API_MODE", "LEARN_ENABLED", "API_MAX_CALLS_PER_DAY"):
    _bot_test_os.environ.pop(_k, None)

import json
import tempfile
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import config

config.DATA_DIR = Path(tempfile.mkdtemp(prefix="kelbot_charges_"))
config.API_COST_FILE = config.DATA_DIR / "api_cost.jsonl"

import cards  # noqa: E402
import charges  # noqa: E402
import scanner  # noqa: E402

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 11, 13, 12, 0, tzinfo=ET)


def _row(days_ago, purpose="chat", counted=True, usd=None):
    at = (NOW - timedelta(days=days_ago)).astimezone(ZoneInfo("UTC"))
    return {"schema_version": 1, "at_utc": at.isoformat(), "purpose": purpose,
            "counted": counted, "estimated_usd": usd}


def _write(rows):
    config.API_COST_FILE.write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


class Charges(unittest.TestCase):

    def setUp(self):
        if config.API_COST_FILE.exists():
            config.API_COST_FILE.unlink()

    def test_no_log_says_so_and_still_explains(self):
        txt = charges.charges_text(NOW)
        self.assertIn("No paid calls on record yet.", txt)
        self.assertIn("Trade alerts are free", txt)
        self.assertIn("I cannot see that bill", txt)

    def test_windows_count_only_their_own_days(self):
        _write([_row(0, usd=0.02), _row(3, usd=0.03), _row(20, usd=0.05),
                _row(45, usd=9.99)])
        rows = charges.storage_io.read_jsonl(config.API_COST_FILE).value
        today = NOW.date()
        self.assertEqual(charges.summarize(rows, today, 1)["paid"], 1)
        self.assertEqual(charges.summarize(rows, today, 7)["paid"], 2)
        s30 = charges.summarize(rows, today, 30)
        self.assertEqual(s30["paid"], 3)
        self.assertAlmostEqual(s30["usd"], 0.10, places=9)
        txt = charges.charges_text(NOW)
        self.assertIn("Today: 1 paid calls (1 answering people).", txt)
        self.assertIn("Last 30 days: 3 paid calls", txt)
        self.assertIn("About $0.10.", txt)
        self.assertNotIn("9.99", txt)

    def test_a_late_evening_call_lands_on_its_et_day(self):
        # 03:30 UTC on the 14th is still the evening of the 13th in New York
        _write([{"at_utc": "2026-11-14T03:30:00+00:00", "purpose": "chat",
                 "counted": True, "estimated_usd": 0.01}])
        rows = charges.storage_io.read_jsonl(config.API_COST_FILE).value
        self.assertEqual(charges.summarize(rows, NOW.date(), 1)["paid"], 1)

    def test_an_unpriced_call_is_never_shown_as_free(self):
        _write([_row(0), _row(0)])
        txt = charges.charges_text(NOW)
        self.assertIn("Today: 2 paid calls", txt)
        self.assertIn("not put dollars on them", txt)
        self.assertNotIn("$0.00", txt)

    def test_mixed_pricing_says_the_total_is_higher(self):
        _write([_row(0, usd=0.04), _row(0)])
        txt = charges.charges_text(NOW)
        self.assertIn("About $0.04 for 1 of them.", txt)
        self.assertIn("The other 1 have no price on file", txt)

    def test_a_failed_call_is_not_charged(self):
        _write([_row(0, usd=0.04), _row(0, counted=False)])
        s = charges.summarize(
            charges.storage_io.read_jsonl(config.API_COST_FILE).value,
            NOW.date(), 1)
        self.assertEqual((s["paid"], s["failed"]), (1, 1))
        self.assertIn("1 more failed and were not charged.",
                      charges.charges_text(NOW))

    def test_purposes_are_named_simply(self):
        _write([_row(0, "chat", usd=0.01), _row(0, "probe", usd=0.0),
                _row(0, "nightly_review", usd=0.01)])
        txt = charges.charges_text(NOW)
        self.assertIn("1 answering people", txt)
        self.assertIn("1 checking the brain is on", txt)
        self.assertIn("1 work I do on my own", txt)

    def test_tiny_amounts_do_not_round_to_nothing(self):
        _write([_row(0, usd=0.0004)])
        self.assertIn("About under 1 cent.", charges.charges_text(NOW))

    def test_the_spending_rule_follows_the_switch(self):
        with patch.dict(os_environ(), {"API_MODE": "ask_only"}):
            txt = charges.charges_text(NOW)
            self.assertIn("I only spend when a person asks", txt)
            self.assertIn("The nightly review is off", txt)
        with patch.dict(os_environ(), {"API_MODE": "off"}):
            self.assertIn("spending nothing", charges.charges_text(NOW))
        with patch.dict(os_environ(), {"API_MODE": "full",
                                       "LEARN_ENABLED": "true"}):
            txt = charges.charges_text(NOW)
            self.assertIn("The nightly review is on", txt)
            self.assertIn(f"stops at {config.api_daily_cap()} paid calls",
                          txt)

    def test_a_damaged_log_is_admitted_not_hidden(self):
        config.API_COST_FILE.write_text(
            json.dumps(_row(0, usd=0.01)) + "\n{not json\n", encoding="utf-8")
        txt = charges.charges_text(NOW)
        self.assertIn("Today: 1 paid calls", txt)
        self.assertIn("these counts may be low", txt)

    def test_it_never_raises(self):
        with patch.object(charges.storage_io, "read_jsonl",
                          side_effect=RuntimeError("boom")):
            self.assertIn("could not build", charges.charges_text(NOW))

    def test_no_em_dash(self):
        _write([_row(0, usd=0.04), _row(0), _row(0, counted=False)])
        self.assertNotIn("—", charges.charges_text(NOW))
        self.assertNotIn("–", charges.charges_text(NOW))


class Command(unittest.TestCase):

    def _run(self, cmd, owner):
        stub = types.SimpleNamespace(ADMIN_CMDS=scanner.Service.ADMIN_CMDS)
        with patch.object(scanner.telegram, "is_owner", lambda c: owner):
            return scanner.Service.run_command(stub, cmd, "", "42")

    def test_the_owner_gets_the_breakdown(self):
        for cmd in ("/charges", "/cost", "/costs", "/bill"):
            self.assertIn("WHAT I COST", self._run(cmd, True))

    def test_everyone_else_is_turned_away(self):
        for cmd in ("/charges", "/cost", "/costs", "/bill"):
            out = self._run(cmd, False)
            self.assertIn("owner-only", out)
            self.assertNotIn("WHAT I COST", out)

    def test_help_lists_it(self):
        self.assertIn("/charges", cards.help_card())


class VersionName(unittest.TestCase):

    def test_the_name_is_the_owners_pick(self):
        self.assertEqual(config.VERSION_NAME, "Sniper 2.0")

    def test_help_leads_with_it(self):
        self.assertTrue(cards.help_card().startswith(config.VERSION_NAME))

    def test_health_and_boot_read_the_constant(self):
        src = Path(scanner.__file__).read_text(encoding="utf-8")
        self.assertIn('BOT HEALTH ({config.VERSION_NAME})', src)
        self.assertIn('print(f"{config.VERSION_NAME}. "', src)


def os_environ():
    return _bot_test_os.environ


if __name__ == "__main__":
    unittest.main(verbosity=1)

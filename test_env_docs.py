"""Every environment variable the code reads must be listed in docs/ENVIRONMENT.md.

Before this, 19 of the variables read by the live code appeared in no doc,
including the switches that decide what gets texted (SNIPER_ALERTS_ENABLED,
NEWS_ALERTS_ENABLED, REQUIRE_LIVE_QUOTE, CATALYST_WATCH_ENABLED). This scans
every non-test module for os.environ reads and fails on any name the page
does not mention. Fails before the change: the page did not exist.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOC = ROOT / "docs" / "ENVIRONMENT.md"
READ = re.compile(r"""environ(?:\.get)?[\[(]\s*['"]([A-Z][A-Z0-9_]{2,})['"]""")
# config.py reads its numeric knobs through _f("NAME", default), which is an
# os.environ read one call away
HELPER = re.compile(r"""\b_f\(\s*['"]([A-Z][A-Z0-9_]{2,})['"]""")
# names read in a loop (config.account_value): for name in ("A", "B")
LOOPED = re.compile(r"""for name in \(((?:\s*['"][A-Z][A-Z0-9_]{2,}['"],?)+)\)""")


def names_read():
    out = {}
    for p in sorted(ROOT.glob("*.py")):
        if p.name.startswith("test_"):
            continue
        src = p.read_text(encoding="utf-8-sig")
        names = READ.findall(src) + HELPER.findall(src)
        if p.name == "config.py":
            # only config's loop feeds os.environ.get(name); release_manifest
            # loops over the same knob names to describe them, not read them
            for group in LOOPED.findall(src):
                names += re.findall(r"[A-Z][A-Z0-9_]{2,}", group)
        for name in names:
            out.setdefault(name, p.name)
    return out


class EnvDocs(unittest.TestCase):

    def test_page_exists(self):
        self.assertTrue(DOC.exists(), "docs/ENVIRONMENT.md is missing")

    def test_every_variable_is_listed(self):
        text = DOC.read_text(encoding="utf-8") if DOC.exists() else ""
        missing = {n: f for n, f in names_read().items()
                   if f"`{n}`" not in text}
        self.assertEqual(missing, {})

    def test_the_scan_finds_the_switches(self):
        # guards the regex itself: if it stops matching, the check above
        # would pass on an empty set
        found = names_read()
        for n in ("SNIPER_ALERTS_ENABLED", "REQUIRE_LIVE_QUOTE",
                  "TELEGRAM_BOT_TOKEN", "STOP_PCT", "ACCOUNT_SIZE"):
            self.assertIn(n, found)


if __name__ == "__main__":
    unittest.main()

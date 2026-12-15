"""The architecture map every session loads must name every live module.

CLAUDE.md tells each session to load .claude/ARCHITECTURE_MAP.md first. It
named 10 modules while scanner.py imports 33 of the repo's own, so a
session started from it had never heard of fvg.py (the sniper engine),
assistant.py, news.py, trade_recorder.py or storage_io.py. This checks
every repo module scanner.py imports, anywhere in the file, has a line in
the map. Fails before the change: 23 were missing.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAP = ROOT / ".claude" / "ARCHITECTURE_MAP.md"


def scanner_local_imports():
    tree = ast.parse((ROOT / "scanner.py").read_text(encoding="utf-8-sig"))
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            names.add(n.module.split(".")[0])
    return sorted(m for m in names if (ROOT / f"{m}.py").exists())


class ArchitectureMap(unittest.TestCase):

    def test_scan_sees_the_core_modules(self):
        found = scanner_local_imports()
        for m in ("config", "positions", "telegram", "fvg"):
            self.assertIn(m, found)

    def test_every_live_module_has_a_line(self):
        text = MAP.read_text(encoding="utf-8")
        missing = [m for m in scanner_local_imports()
                   if f"`{m}.py`" not in text]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()

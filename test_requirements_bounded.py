"""Runtime dependencies carry an upper bound below the next major (#60).

Run:  python test_requirements_bounded.py     (exit code 0 = all good)
"""
import re
import sys
import unittest
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

REQ = Path(__file__).resolve().parent / "requirements.txt"
# tzdata is calendar-versioned (2026.6): a "major" is just a year, and an
# upper bound would block the timezone fixes it exists to ship
UNBOUNDED_OK = {"tzdata"}


def requirements():
    out = []
    for line in REQ.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(Requirement(line))
    return out


class Bounded(unittest.TestCase):
    def test_every_library_has_an_upper_bound(self):
        for r in requirements():
            if r.name in UNBOUNDED_OK:
                continue
            with self.subTest(pkg=r.name):
                self.assertTrue(any(s.operator in ("<", "<=", "~=", "==")
                                    for s in r.specifier),
                                f"{r.name} has no upper bound: {r.specifier}")

    def test_installed_versions_satisfy_the_ranges(self):
        # the suite runs on these, so the ranges must contain them
        for r in requirements():
            with self.subTest(pkg=r.name):
                try:
                    have = metadata.version(r.name)
                except metadata.PackageNotFoundError:
                    self.skipTest(f"{r.name} not installed here")
                self.assertIn(have, r.specifier,
                              f"{r.name} {have} is outside {r.specifier}")

    def test_bounds_sit_below_the_next_major(self):
        for r in requirements():
            for s in r.specifier:
                if s.operator == "<":
                    with self.subTest(pkg=r.name):
                        self.assertTrue(re.fullmatch(r"\d+", s.version),
                                        f"{r.name} upper bound {s.version} "
                                        "should be a bare major")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

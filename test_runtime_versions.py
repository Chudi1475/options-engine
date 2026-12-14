"""Issue #61: the live bot names the dependency versions it is running.

release_manifest.json records versions from the machine that generated it,
and requirements.txt has lower bounds only, so the Railway build can run a
different pandas or yfinance than either. The daemon now prints, once at
start, the version of every requirement as the running interpreter sees it.

Every check here fails on the build before this change: config had no
installed_versions and the daemon printed no versions line.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import ast
import inspect
import tempfile
import textwrap
import unittest
from importlib import metadata
from pathlib import Path
from unittest.mock import patch

import config

config.DATA_DIR = Path(tempfile.mkdtemp(prefix="kelbot_versions_"))


class InstalledVersions(unittest.TestCase):

    def test_every_requirement_is_reported_by_its_real_version(self):
        got = config.installed_versions()
        self.assertEqual(sorted(got),
                         sorted(["pandas", "matplotlib", "yfinance",
                                 "curl_cffi", "requests", "tzdata"]))
        self.assertEqual(got["pandas"], metadata.version("pandas"))

    def test_a_missing_package_says_so(self):
        req = Path(tempfile.mkdtemp()) / "requirements.txt"
        req.write_text("# comment\nno-such-pkg-kelbot>=1\npandas>=2.0\n")
        got = config.installed_versions(req)
        self.assertEqual(got["no-such-pkg-kelbot"], "not installed")
        self.assertIn("pandas", got)

    def test_an_unreadable_requirements_file_never_raises(self):
        self.assertEqual(config.installed_versions(Path("/nonexistent/req")), {})

    def test_the_line_names_package_and_version(self):
        with patch.object(config, "installed_versions",
                          return_value={"pandas": "3.0.5", "yfinance": "1.8.0"}):
            line = config.versions_line()
        self.assertIn("pandas 3.0.5", line)
        self.assertIn("yfinance 1.8.0", line)
        self.assertNotIn("—", line)


class TheDaemonPrintsIt(unittest.TestCase):

    def test_daemon_start_prints_the_versions_line(self):
        import scanner
        src = textwrap.dedent(inspect.getsource(scanner.Service.daemon))
        tree = ast.parse(src)
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Attribute)
                 and n.func.attr == "versions_line"]
        self.assertTrue(calls, "Service.daemon does not print versions_line()")
        # before the loop: once per start, not once per tick
        loop = next(n for n in ast.walk(tree) if isinstance(n, ast.While))
        self.assertTrue(all(c.lineno < loop.lineno for c in calls))


if __name__ == "__main__":
    unittest.main(verbosity=1)

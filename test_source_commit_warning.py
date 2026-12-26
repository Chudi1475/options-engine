"""An empty source_commit on recorded rows must be announced, once.

scanner.Service.recorder_context reads the build's commit from
release_manifest.json. When the file is missing (it is gitignored, so a
Railway deploy that never runs release_manifest.py has none) or has no
commit in it, every recorded candidate and contract row got
source_commit "" and nothing said so (issue #41).

The context is cached per process, so the warning prints once at the first
recorded decision. These checks fail before the change: no warning at all.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import contextlib
import io
import json
import tempfile
import unittest
from datetime import time
from pathlib import Path
from unittest.mock import patch

import config
import scanner


class _Feed:
    def backend_for(self, sym):
        return "test feed"


def _service():
    svc = scanner.Service.__new__(scanner.Service)
    svc.cfg = type("C", (), {"entry_start": time(9, 45),
                             "entry_end": time(15, 0),
                             "watchlist": {"SPY": "SPY"}})()
    svc.old_bracket = None
    svc.feed = _Feed()
    return svc


class SourceCommitWarning(unittest.TestCase):

    def _ctx(self, manifest, calls=1):
        with tempfile.TemporaryDirectory() as d:
            if manifest is not None:
                Path(d, "release_manifest.json").write_text(
                    json.dumps(manifest), encoding="utf-8")
            svc, out = _service(), io.StringIO()
            with patch.object(config, "REPO_DIR", Path(d)), \
                    contextlib.redirect_stdout(out):
                for _ in range(calls):
                    ctx = svc.recorder_context()
        return ctx, out.getvalue()

    def test_missing_manifest_warns(self):
        ctx, log = self._ctx(None)
        self.assertEqual(ctx["source_commit"], "")
        self.assertIn("gave no source commit (missing)", log)

    def test_manifest_without_commit_warns(self):
        ctx, log = self._ctx({"source": {}})
        self.assertEqual(ctx["source_commit"], "")
        self.assertIn("no source commit inside it", log)

    def test_warning_prints_once_per_process(self):
        _, log = self._ctx(None, calls=3)
        self.assertEqual(log.count("gave no source commit"), 1)

    def test_real_commit_is_quiet(self):
        sha = "a" * 40
        ctx, log = self._ctx({"source": {"commit": sha}})
        self.assertEqual(ctx["source_commit"], sha)
        self.assertNotIn("source commit", log)


if __name__ == "__main__":
    unittest.main()

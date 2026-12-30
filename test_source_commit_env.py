"""With no manifest commit, the recorder uses the deploy's commit env (#41).

Run:  python test_source_commit_env.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"

import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import time
from pathlib import Path
from unittest.mock import patch

import config
import scanner

SHA = "0123456789abcdef0123456789abcdef01234567"


class _Feed:
    def backend_for(self, sym):
        return "test feed"


def ctx_for(manifest, env):
    svc = scanner.Service.__new__(scanner.Service)
    svc.cfg = type("C", (), {"entry_start": time(9, 45), "entry_end": time(15, 0),
                             "watchlist": {"SPY": "SPY"}})()
    svc.old_bracket = None
    svc.feed = _Feed()
    clean = {k: v for k, v in os.environ.items()
             if k not in ("RAILWAY_GIT_COMMIT_SHA", "SOURCE_COMMIT")}
    with tempfile.TemporaryDirectory() as d:
        if manifest is not None:
            Path(d, "release_manifest.json").write_text(json.dumps(manifest),
                                                        encoding="utf-8")
        out = io.StringIO()
        with patch.object(config, "REPO_DIR", Path(d)), \
                patch.dict(os.environ, {**clean, **env}, clear=True), \
                contextlib.redirect_stdout(out):
            ctx = svc.recorder_context()
    return ctx["source_commit"], out.getvalue()


class EnvFallback(unittest.TestCase):
    def test_railway_sha_fills_a_missing_manifest(self):
        commit, log = ctx_for(None, {"RAILWAY_GIT_COMMIT_SHA": SHA})
        self.assertEqual(commit, SHA)
        self.assertIn("using RAILWAY_GIT_COMMIT_SHA", log)
        self.assertNotIn("recorded rows will carry an empty", log)

    def test_source_commit_var_works_too(self):
        commit, _ = ctx_for({"source": {}}, {"SOURCE_COMMIT": SHA[:12].upper()})
        self.assertEqual(commit, SHA[:12])

    def test_manifest_still_wins(self):
        commit, _ = ctx_for({"source": {"commit": "f" * 40}},
                            {"RAILWAY_GIT_COMMIT_SHA": SHA})
        self.assertEqual(commit, "f" * 40)

    def test_junk_value_is_not_a_commit(self):
        commit, log = ctx_for(None, {"SOURCE_COMMIT": "latest"})
        self.assertEqual(commit, "")
        self.assertIn("recorded rows will carry an empty source_commit", log)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

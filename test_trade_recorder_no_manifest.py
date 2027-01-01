"""test_trade_recorder.py must pass on a fresh clone.

release_manifest.json is gitignored and only exists once release_manifest.py
has been run, and the self_improve gate runs its tests without generating it.
The recorder end-to-end check (W06r) used to read its source commit from that
file, so it failed on every clean checkout and passed only where the manifest
happened to exist. This copies the tracked files into a temp dir (so there is
no manifest) and runs test_trade_recorder.py there.
"""
import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON
_bot_test_os.environ["BOT_TEST_MODE"] = "1"

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent


class FreshCloneRecorderTest(unittest.TestCase):
    def test_recorder_suite_passes_without_manifest(self):
        files = subprocess.run(["git", "ls-files"], cwd=REPO, check=True,
                               capture_output=True, text=True).stdout.split()
        with tempfile.TemporaryDirectory(prefix="kelbot_fresh_") as tmp:
            dst = Path(tmp)
            for f in files:
                src = REPO / f
                if src.is_file():
                    (dst / f).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst / f)
            self.assertFalse((dst / "release_manifest.json").exists())
            env = {k: v for k, v in _bot_test_os.environ.items()
                   if k not in ("SOURCE_COMMIT", "RAILWAY_GIT_COMMIT_SHA",
                                "DATA_DIR")}
            env["BOT_TEST_MODE"] = "1"
            r = subprocess.run([sys.executable, "test_trade_recorder.py"],
                               cwd=dst, env=env, capture_output=True,
                               text=True, timeout=600)
            self.assertEqual(r.returncode, 0,
                             "\n".join(l for l in r.stdout.splitlines()
                                       if "FAIL" in l)[-2000:])


if __name__ == "__main__":
    res = unittest.main(exit=False).result
    sys.exit(0 if res.wasSuccessful() else 1)

"""A failed gate must roll back every commit the session landed.

self_improve.one_cycle gates the whole before..after range (changed_files
reads it), but on a failure it used to revert only the LAST commit. A session
that committed twice kept its first commit, and since the next cycle starts
from the revert, that commit was never checked again: a broken or protected
change stayed in the tree while the owner was told it was rolled back.

    python test_self_improve_revert_range.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_si_revert_")

import pathlib  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import unittest  # noqa: E402

import self_improve as si  # noqa: E402

SESSION = """import subprocess, sys
repo = sys.argv[1]
def g(*a):
    subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)
open(repo + "/b.py", "w").write("broken = (\\n")
g("add", "b.py")
g("commit", "-qm", "one")
open(repo + "/a.py", "w").write("x = 2\\n")
g("commit", "-qam", "two")
"""


class RevertRange(unittest.TestCase):
    def setUp(self):
        self.repo = pathlib.Path(tempfile.mkdtemp(prefix="si_repo_"))
        self.g("init", "-q")
        self.g("config", "user.name", "test")
        self.g("config", "user.email", "test@example.invalid")
        self.g("config", "commit.gpgsign", "false")
        (self.repo / "a.py").write_text("x = 1\n")
        self.g("add", "a.py")
        self.g("commit", "-qm", "base")
        self.base = self.g("rev-parse", "HEAD").strip()
        script = self.repo.parent / (self.repo.name + "_session.py")
        script.write_text(SESSION)
        logs = pathlib.Path(tempfile.mkdtemp(prefix="si_logs_"))
        self.saved = {k: getattr(si, k) for k in
                      ("REPO", "log_dir", "telegram_notify", "say",
                       "run_checks", "claude_cmd")}
        si.REPO = self.repo
        si.log_dir = lambda: logs
        si.telegram_notify = lambda text: None
        si.say = lambda msg: None
        si.claude_cmd = lambda: [sys.executable, str(script), str(self.repo)]

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(si, k, v)

    def g(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True,
                              capture_output=True, text=True).stdout

    def test_failed_gate_reverts_every_session_commit(self):
        seen = []
        si.run_checks = lambda files: seen.append(sorted(files)) or False
        self.assertEqual(si.one_cycle(1), "ok")
        self.assertEqual(seen, [["a.py", "b.py"]])   # gate saw both commits
        # after the rollback the tree is exactly the pre-session tree
        self.assertEqual(self.g("diff", "--name-only", self.base, "HEAD"), "")
        self.assertFalse((self.repo / "b.py").exists())
        self.assertEqual((self.repo / "a.py").read_text(), "x = 1\n")

    def test_passing_gate_keeps_both_commits(self):
        si.run_checks = lambda files: True
        self.assertEqual(si.one_cycle(1), "ok")
        self.assertTrue((self.repo / "b.py").exists())
        self.assertEqual((self.repo / "a.py").read_text(), "x = 2\n")


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

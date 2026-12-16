"""/proposals numbers must not move when a proposal is decided.

They used to be positions in the pending list, so after "/proposals ok 1"
the old #3 became #2 and "/proposals no 2", typed against the list the owner
had just read, rejected the wrong proposal. A crash replaying "ok 1" approved
a second, unapproved one. Each proposal now keeps one number for good.

    python test_proposal_numbers.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_proposal_nums_")

import sys  # noqa: E402
import unittest  # noqa: E402

import config  # noqa: E402
import learn  # noqa: E402


def legacy(key, text, first, status="pending"):
    """A row as saved before numbering existed: no "num"."""
    return {"key": key, "text": text, "first": first, "last": first,
            "times": 1, "status": status, "source": "nightly"}


def statuses():
    return {r["key"]: r["status"] for r in learn.proposals_list()}


class ProposalNumbers(unittest.TestCase):
    def setUp(self):
        config.state_set(learn.PROPOSALS_KEY, [
            legacy("a", "A: tighten stop", "2026-12-01"),
            legacy("b", "B: widen window", "2026-12-02"),
            legacy("c", "C: drop QCOM", "2026-12-03")])

    def tearDown(self):
        config.state_set(learn.PROPOSALS_KEY, [])

    def test_issue_97_sequence(self):
        txt = learn.proposals_command("")
        self.assertIn("2. B: widen window", txt)
        learn.proposals_command("ok 1")
        reply = learn.proposals_command("no 2")
        self.assertIn("Rejected: B: widen window", reply)
        self.assertEqual(statuses(), {"a": "approved", "b": "rejected",
                                      "c": "pending"})
        self.assertIn("3. C: drop QCOM", learn.proposals_command(""))

    def test_replayed_decision_is_a_no_op(self):
        learn.proposals_command("ok 1")
        reply = learn.proposals_command("ok 1")   # crash replay or double tap
        self.assertIn("#1 was already approved", reply)
        self.assertEqual(statuses(), {"a": "approved", "b": "pending",
                                      "c": "pending"})

    def test_new_proposal_gets_the_next_number(self):
        learn.proposals_command("ok 2")
        row = learn.track_proposal("Raise the premium floor to 1.50", "2026-12-04")
        self.assertEqual(row["num"], 4)
        txt = learn.proposals_command("")
        self.assertIn("1. A: tighten stop", txt)
        self.assertIn("3. C: drop QCOM", txt)
        self.assertIn("4. Raise the premium floor", txt)

    def test_unknown_number(self):
        self.assertIn("No pending proposal #9", learn.proposals_command("ok 9"))
        self.assertIn("No pending proposal #0", learn.proposals_command("ok 0"))


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

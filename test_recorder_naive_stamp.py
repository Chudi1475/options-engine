"""A naive timestamp in observations.json must not stop the recorder (#162).

Run:  python test_recorder_naive_stamp.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_naive_")

import json
import sys
import unittest

import trade_recorder as tr


class NaiveStamp(unittest.TestCase):
    def test_mixed_offsets_compare(self):
        self.assertTrue(tr._older_than("2026-12-01T15:00:00",
                                       "2026-12-01T16:00:00+00:00", 60))
        self.assertFalse(tr._older_than("2026-12-01T15:59:30+00:00",
                                        "2026-12-01T16:00:00", 60))

    def test_naive_row_resumes_with_a_gap(self):
        tr.path_for("observations").write_text(json.dumps({"observations": [{
            "candidate_id": "c1", "contract_id": "X",
            "last_sample_at_utc": "2026-12-01T15:00:00",
            "observation_end_utc": "2026-12-01T21:00:00+00:00"}]}))
        gaps = tr._COUNTS["gaps"]
        self.assertEqual(tr._load_observations(), 1)
        # went dark six hours before its window closed: a recorded gap
        self.assertEqual(tr._COUNTS["gaps"], gaps + 1)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

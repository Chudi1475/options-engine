"""An expired FOR TODAY pin must not reach the chat brain.

The pin is written into lessons_digest.md when the digest is rebuilt, and
only the nightly review rebuilds it. With LEARN_ENABLED=false, or a review
skipped because the bot was down on the pin's target session, the file kept
the old pin and assistant._lessons_block fed it into every chat reply as
today's guidance, weeks later. The expiry is now checked at read time.

    python test_watch_pin_read_time.py
"""
import os
import tempfile

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_pin_read_")

import json  # noqa: E402
import sys  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime  # noqa: E402

import assistant  # noqa: E402
import learn  # noqa: E402

WATCH = "fade the first push if SPX gaps"


def _at(day):
    learn.et_now = lambda: datetime.fromisoformat(
        day + "T10:00").replace(tzinfo=learn.ET)


class PinReadTime(unittest.TestCase):
    def setUp(self):
        self._et_now = learn.et_now
        learn.LESSONS_LOG.write_text(json.dumps(
            {"session": "2026-12-31", "lessons": ["keep the stop honest"],
             "watch_tomorrow": WATCH}) + "\n", encoding="utf-8")
        # the last rebuild: the Thu 12/31 nightly review
        _at("2026-12-31")
        learn._rebuild_digest()

    def tearDown(self):
        learn.et_now = self._et_now

    def test_pin_still_owed_is_kept(self):
        # Sat 1/2 and Mon 1/4 (the target session, after the Jan 1 holiday)
        for day in ("2027-01-02", "2027-01-04"):
            _at(day)
            self.assertIn(WATCH, assistant._lessons_block(), day)

    def test_expired_pin_dropped_without_a_rebuild(self):
        _at("2027-01-14")   # no nightly review has rebuilt the file since
        self.assertIn("FOR TODAY", learn.LESSONS_DIGEST.read_text())
        blk = assistant._lessons_block()
        self.assertNotIn("FOR TODAY", blk)
        self.assertNotIn(WATCH, blk)
        # the playbook itself survives, header and bullets
        self.assertIn("- (12/31) keep the stop honest", blk)
        self.assertIn("NEVER override", blk)

    def test_digest_text_matches_fresh_rebuild(self):
        _at("2027-01-05")
        stale = learn.digest_text()
        learn._rebuild_digest()
        self.assertEqual(stale, learn.LESSONS_DIGEST.read_text(encoding="utf-8"))


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

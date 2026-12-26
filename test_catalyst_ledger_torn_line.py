"""A torn line in the catalyst ledger no longer breaks every read (#114).

catalyst_watch.read() parsed each line with a bare json.loads, so a single
line a writer cut off raised on /catalysts, on the watch notices and inside
every later record(). It now reads through storage_io.read_jsonl, keeps the
readable rows and /catalysts says part of the ledger could not be read.
"""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_cwtorn_")

import catalyst_watch as cw  # noqa: E402

GOOD = ('{"event_id": "a", "symbol": "AMD", "event_type": "public_news", '
        '"event_start": "2026-12-17T11:00:00+00:00", '
        '"event_end": "2026-12-17T11:00:00+00:00", "thesis": "AMD news", '
        '"source_url": "https://example.com/a", "revision": 1}\n')
NOW = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


class CatalystLedgerTornLine(unittest.TestCase):
    def setUp(self):
        for f in cw.ledger_path().parent.glob("*"):
            f.unlink()

    def write(self, text):
        cw.ledger_path().write_text(text)

    def test_readable_rows_survive_a_torn_line(self):
        self.write(GOOD + '{"event_id": "b", "sym')
        self.assertEqual([r["event_id"] for r in cw.read()], ["a"])
        self.assertEqual(cw.report()["watches"], 1)
        self.assertEqual([e["event_id"] for e in cw.notice_events(NOW)], ["a"])

    def test_catalysts_says_the_ledger_is_damaged(self):
        self.write(GOOD + '{"event_id": "b", "sym')
        text = cw.summary_text()
        self.assertIn("could not be read", text)
        self.assertIn("Catalyst watches: 1.", text)

    def test_record_still_works_after_a_torn_line(self):
        self.write(GOOD + 'not json at all\n')
        row = cw.record({"symbol": "MU", "event_type": "public_news",
                         "source_url": "https://example.com/mu",
                         "published_at": "2026-12-17T10:00:00+00:00",
                         "event_start": "2026-12-17T10:00:00+00:00",
                         "event_end": "2026-12-17T10:00:00+00:00",
                         "thesis": "MU news"}, now=NOW)
        self.assertEqual(row["revision"], 1)

    def test_clean_ledger_has_no_damage_line(self):
        self.write(GOOD)
        self.assertNotIn("could not be read", cw.summary_text())

    def test_missing_ledger_reads_empty(self):
        self.assertEqual(cw.read(), [])


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

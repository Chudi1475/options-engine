"""One unusable event no longer aborts the catalyst refresh (issue #112).

record() raises ValueError on an event it refuses, such as an RSS headline
with an empty title (no thesis). refresh_from_result recorded the events in
one list comprehension, so the first refusal dropped every later event, left
refresh_status.json unwritten and skipped the watch notices.
"""
import json
import os
import sys
import tempfile
import unittest

os.environ["BOT_TEST_MODE"] = "1"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_catalyst_")

import catalyst_watch as cw  # noqa: E402

NOW = "2026-12-17T12:00:00+00:00"


def _news(symbol, title, url):
    return {"symbol": symbol, "event_type": "public_news", "source_url": url,
            "published_at": "2026-12-17T11:00:00+00:00",
            "event_start": "2026-12-17T11:00:00+00:00",
            "event_end": "2026-12-17T11:00:00+00:00", "thesis": title}


class CatalystRefreshPerEvent(unittest.TestCase):
    def setUp(self):
        p = cw.ledger_path()
        for f in p.parent.glob("*"):
            f.unlink()

    def test_bad_event_is_reported_and_the_rest_land(self):
        result = {"checked_at": NOW, "errors": [], "events": [
            _news("NVDA", "", "https://example.com/blank"),
            _news("AMD", "AMD guidance raised", "https://example.com/amd"),
        ]}
        status = cw.refresh_from_result(result)
        self.assertEqual(status["events_received"], 1)
        self.assertEqual([r["symbol"] for r in cw.read()], ["AMD"])
        bad = [e for e in status["errors"] if e.get("source") == "record"]
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0]["symbol"], "NVDA")
        self.assertIn("thesis", bad[0]["error"])
        saved = json.loads((cw.ledger_path().parent
                            / "refresh_status.json").read_text())
        self.assertEqual(saved["checked_at"], NOW)

    def test_fetch_errors_are_kept(self):
        fetch_err = {"symbol": "MU", "source": "public_rss",
                     "error": "ConnectionError"}
        status = cw.refresh_from_result({"checked_at": NOW, "events": [],
                                         "errors": [fetch_err]})
        self.assertEqual(status["errors"], [fetch_err])
        self.assertEqual(status["events_received"], 0)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    sys.exit(0 if r.wasSuccessful() else 1)

"""split_message must keep every part within Telegram's limit as Telegram
counts it, in UTF-16 units, so emoji-heavy texts are not rejected (#164).

Run:  python test_split_message_utf16.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_split_")

import sys
import unittest

import telegram


def u16(s):
    return len(s.encode("utf-16-le")) // 2


class SplitUtf16(unittest.TestCase):
    def check(self, text):
        parts = telegram.split_message(text)
        for p in parts:
            self.assertLessEqual(u16(p), telegram.TG_MAX_CHARS)
            p.encode("utf-8")      # no lone surrogate anywhere
        self.assertEqual("".join("".join(parts).split()), "".join(text.split()))
        return parts

    def test_all_emoji_run(self):
        self.assertEqual(len(self.check("😀" * 3000)), 2)

    def test_emoji_bullets_split_on_lines(self):
        parts = self.check("📊 SPY call +25%\n" * 400)
        self.assertGreater(len(parts), 1)
        for p in parts:
            self.assertTrue(p.endswith("+25%"), p[-20:])

    def test_short_emoji_text_untouched(self):
        s = "🟢 one part " * 50
        self.assertEqual(telegram.split_message(s), [s])

    def test_ascii_unchanged(self):
        s = ("word " * 900 + "\n\n") * 3
        parts = self.check(s)
        self.assertEqual(len(parts), 4)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

"""/signal and /chart ticket examples name option tickers only (#50).

Run:  python test_ticket_examples_options.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_ticket_ex_")

import re
import sys
import unittest

import cards
import scanner

NOT_OPTIONS = re.compile(r"/(?:signal|chart)\s+(?:xauusd|eurusd|usdjpy|gbpusd|"
                         r"btc|eth|gold|xau)\b", re.I)


def svc():
    s = scanner.Service.__new__(scanner.Service)
    s.dry = True
    return s


class TicketExamples(unittest.TestCase):
    def test_help_card(self):
        text = cards.help_card()
        self.assertIsNone(NOT_OPTIONS.search(text), NOT_OPTIONS.search(text))
        self.assertIn("/signal spy", text)
        self.assertIn("/chart spy", text)

    def test_empty_prompts(self):
        for cmd in ("/signal", "/chart"):
            with self.subTest(cmd=cmd):
                reply = svc().run_command(cmd, "", chat_id="")
                self.assertIsNone(NOT_OPTIONS.search(reply), reply)
                self.assertIn(f"{cmd} spy", reply)

    def test_reads_still_offered(self):
        # option 2 of #50: fx and gold READS stay, only the tickets moved
        self.assertIn("/gold · /fx [pair]", cards.help_card())


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

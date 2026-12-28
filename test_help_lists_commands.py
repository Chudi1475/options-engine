"""/help names every command run_command handles for the owner (#224).

Run:  python test_help_lists_commands.py     (exit code 0 = all good)
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_help_")

import sys
import unittest

import cards
import scanner

# aliases of a listed command, not separate features
ALIASES = {"/cost", "/costs", "/bill"}


class HelpListsCommands(unittest.TestCase):
    def setUp(self):
        self.help = cards.help_card()
        self.listed = set()
        for ln in self.help.split("\n"):
            self.listed.update(cards._line_commands(ln))

    def test_every_owner_command_is_listed(self):
        missing = sorted(c for c in scanner.Service.ADMIN_CMDS
                         if c not in self.listed and c not in ALIASES)
        self.assertEqual(missing, [], f"owner commands not in /help: {missing}")

    def test_fills_line_is_per_member(self):
        line = next(ln for ln in self.help.split("\n")
                    if ln.startswith("/fills"))
        self.assertNotIn("nobody", line)
        self.assertIn("your alerts", line)

    def test_public_card_still_has_no_owner_commands(self):
        pub = cards.public_commands_card(scanner.Service.ADMIN_CMDS)
        for c in ("/removeuser", "/closed", "/open", "/calendar",
                  "/catalysts", "/brain"):
            with self.subTest(c=c):
                self.assertNotIn(c, pub)


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)

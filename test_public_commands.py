"""Issue #48: a command list members can actually use, derived from /help.

/help was the only list and showed members owner-only commands (/setaccount,
/risk, /test, the request controls) with no gate note. /commands now returns
help_card() minus every line whose command is in Service.ADMIN_CMDS, so the
two lists cannot drift and an owner-only command never reaches a member's list.

Every check here fails on the build before this change: there was no
public_commands_card and /commands was not a command.
"""

import os as _bot_test_os  # NO TEST MAY EVER TEXT A REAL PERSON:
_bot_test_os.environ["BOT_TEST_MODE"] = "1"  # telegram.test_mode()

import re
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import config

config.DATA_DIR = Path(tempfile.mkdtemp(prefix="kelbot_pubcmds_"))

import cards  # noqa: E402
import scanner  # noqa: E402

ADMIN = scanner.Service.ADMIN_CMDS


def _commands_in(text):
    out = set()
    for ln in text.split("\n"):
        if ln.startswith("/"):
            out.update(re.findall(r"/[a-z]+", ln.split(" - ", 1)[0]))
    return out


class PublicCard(unittest.TestCase):

    def setUp(self):
        self.card = cards.public_commands_card(ADMIN)

    def test_no_owner_only_command_is_listed(self):
        leaked = _commands_in(self.card) & ADMIN
        self.assertEqual(leaked, set(), f"owner-only on the members' list: {leaked}")

    def test_the_ones_help_showed_members_wrongly_are_gone(self):
        for cmd in ("/setaccount", "/risk", "/test", "/requests", "/backlog"):
            self.assertNotIn(cmd, _commands_in(self.card))

    def test_everyday_commands_stay(self):
        for cmd in ("/status", "/calls", "/signal", "/chart", "/score",
                    "/fill", "/fills", "/commands", "/help"):
            self.assertIn(cmd, _commands_in(self.card))

    def test_every_public_line_is_a_help_line(self):
        # derived, not retyped: apart from /help's own wording, each command
        # line is byte for byte the line /help carries
        help_lines = set(cards.help_card().split("\n"))
        for ln in self.card.split("\n"):
            if ln.startswith("/") and not ln.startswith("/help"):
                self.assertIn(ln, help_lines)

    def test_help_points_members_at_it(self):
        self.assertIn("/commands", cards.help_card())

    def test_no_em_dash(self):
        self.assertNotIn("—", self.card)
        self.assertNotIn("–", self.card)


class Command(unittest.TestCase):

    def _run(self, cmd, owner):
        stub = types.SimpleNamespace(ADMIN_CMDS=ADMIN)
        with patch.object(scanner.telegram, "is_owner", lambda c: owner):
            return scanner.Service.run_command(stub, cmd, "", "42")

    def test_a_member_gets_the_list(self):
        for cmd in ("/commands", "/cmds"):
            out = self._run(cmd, False)
            self.assertIn("Commands everyone can use", out)
            self.assertNotIn("owner-only", out)

    def test_the_owner_gets_the_same_list(self):
        self.assertEqual(self._run("/commands", True),
                         self._run("/commands", False))


if __name__ == "__main__":
    unittest.main(verbosity=1)

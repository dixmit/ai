# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from psycopg2 import IntegrityError

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import AiConversationCommon


@tagged("post_install", "-at_install")
class TestBot(AiConversationCommon):
    def test_defaults(self):
        self.assertEqual(self.bot.max_tool_iterations, 5)
        self.assertTrue(self.bot.active)

    def test_partner_created_and_renamed(self):
        self.assertTrue(self.bot.partner_id)
        self.assertEqual(self.bot.partner_id.name, "Test Bot")
        self.bot.name = "Renamed"
        self.assertEqual(self.bot.partner_id.name, "Renamed")

    @mute_logger("odoo.sql_db")
    def test_max_iterations_constraint(self):
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.bot.max_tool_iterations = 0

    def test_user_cannot_edit_bots(self):
        bot = self.bot.with_user(self.user_ai)
        self.assertEqual(bot.name, "Test Bot")
        with self.assertRaises(AccessError):
            bot.name = "Hacked"

    def test_manager_can_edit_bots(self):
        self.bot.with_user(self.user_manager).name = "Managed"
        self.assertEqual(self.bot.name, "Managed")

# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AiConversationCommon


@tagged("post_install", "-at_install")
class TestGroups(AiConversationCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Groups = cls.env["res.groups"]
        cls.group_sales = Groups.create({"name": "Test Sales"})
        cls.group_boss = Groups.create(
            {"name": "Test Boss", "implied_ids": [(4, cls.group_sales.id)]}
        )
        cls.user_sales = cls._create_user("sales", cls.group_sales)
        cls.user_boss = cls._create_user("boss", cls.group_boss)
        cls.restricted_bot = cls.bot.copy(
            {"name": "Sales Bot", "group_ids": [(6, 0, cls.group_sales.ids)]}
        )
        model = cls.env["ir.model"]._get("res.partner")
        cls.restricted_context = cls.env["ai.conversation.context"].create(
            {
                "model_id": model.id,
                "bot_id": cls.restricted_bot.id,
                "group_ids": [(6, 0, cls.group_sales.ids)],
            }
        )

    @classmethod
    def _create_user(cls, login, group):
        ai_group = cls.env.ref("ai_conversation.group_ai_conversation_user")
        return cls.env["res.users"].create(
            {
                "name": login,
                "login": f"{login}_ai",
                "email": f"{login}@example.com",
                "group_ids": [(6, 0, (ai_group | group).ids)],
            }
        )

    def _bots(self, user):
        return self.env["ai.conversation.bot"].with_user(user).search([])

    def _contexts(self, user):
        return self.env["ai.conversation.context"].with_user(user).search([])

    def test_bots_without_groups_are_for_every_ai_user(self):
        for user in (self.user_ai, self.user_sales, self.user_boss):
            self.assertIn(self.bot, self._bots(user))

    def test_restricted_bot_only_for_its_groups(self):
        self.assertNotIn(self.restricted_bot, self._bots(self.user_ai))
        self.assertIn(self.restricted_bot, self._bots(self.user_sales))

    def test_implied_groups_count(self):
        self.assertIn(self.restricted_bot, self._bots(self.user_boss))

    def test_managers_and_system_see_everything(self):
        self.assertIn(self.restricted_bot, self._bots(self.user_manager))
        self.assertIn(self.restricted_context, self._contexts(self.user_manager))
        admin = self.env.ref("base.user_admin")
        self.assertIn(self.restricted_bot, self._bots(admin))

    def test_restricted_context_only_for_its_groups(self):
        self.assertNotIn(self.restricted_context, self._contexts(self.user_ai))
        self.assertIn(self.restricted_context, self._contexts(self.user_sales))

    def test_enabled_models_respect_groups(self):
        Context = self.env["ai.conversation.context"]
        self.assertEqual(Context.with_user(self.user_ai).get_enabled_models(), [])
        self.assertEqual(
            Context.with_user(self.user_sales).get_enabled_models(), ["res.partner"]
        )

    def test_cannot_open_a_conversation_without_an_allowed_context(self):
        partner = self.env["res.partner"].create({"name": "Acme"})
        with self.assertRaises(UserError):
            partner.with_user(self.user_ai).action_open_ai_conversation()
        result = partner.with_user(self.user_sales).action_open_ai_conversation()
        conversation = self.env["ai.conversation"].browse(result["conversation_id"])
        self.assertEqual(conversation.bot_id, self.restricted_bot)

    def test_cannot_continue_with_a_bot_that_is_no_longer_allowed(self):
        conversation = (
            self.env["ai.conversation"]
            .with_user(self.user_sales)
            .create({"bot_id": self.restricted_bot.id})
        )
        self.restricted_bot.group_ids = self.group_boss
        self.group_boss.implied_ids = False
        # The conversation is still listed, but cannot be continued
        conversation.read(["name", "bot_id"])
        with self.assertRaises(AccessError):
            conversation.action_send_message("Hello")

    def test_cannot_create_a_conversation_with_a_forbidden_bot(self):
        with self.assertRaises(AccessError):
            self.env["ai.conversation"].with_user(self.user_ai).create(
                {"bot_id": self.restricted_bot.id}
            )

    def test_users_cannot_change_groups(self):
        with self.assertRaises(AccessError):
            self.bot.with_user(self.user_sales).group_ids = self.group_sales

    def test_context_of_a_forbidden_bot_is_not_offered(self):
        self.restricted_context.group_ids = False
        partner = self.env["res.partner"].create({"name": "Acme"})
        Context = self.env["ai.conversation.context"].with_user(self.user_ai)
        # The context is for everybody, but its bot is not
        self.assertEqual(Context.get_enabled_models(), [])
        with self.assertRaises(UserError):
            partner.with_user(self.user_ai).action_open_ai_conversation()
        self.assertEqual(
            partner.with_user(self.user_sales).get_ai_conversation_options(),
            [
                {
                    "context_id": self.restricted_context.id,
                    "name": self.restricted_context.name,
                    "bot_name": "Sales Bot",
                }
            ],
        )

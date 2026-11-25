# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AiConversationCommon


@tagged("post_install", "-at_install")
class TestConversation(AiConversationCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.conversation = (
            cls.env["ai.conversation"]
            .with_user(cls.user_ai)
            .create({"bot_id": cls.bot.id})
        )

    def test_defaults(self):
        self.assertEqual(self.conversation.user_id, self.user_ai)
        self.assertTrue(self.conversation.active)
        self.assertFalse(self.conversation.res_model)

    def test_post_user_message(self):
        message = self.conversation._ai_post("user", "Hello <b>")
        self.assertEqual(message.ai_role, "user")
        self.assertEqual(message.ai_content, "Hello <b>")
        self.assertEqual(message.author_id, self.user_ai.partner_id)
        self.assertEqual(message.message_type, "comment")
        self.assertNotIn("<b>", str(message.body))
        self.assertEqual(message.model, "ai.conversation")
        self.assertEqual(message.res_id, self.conversation.id)

    def test_post_assistant_with_tool_calls(self):
        calls = [{"id": "1", "name": "get_date", "arguments": {}}]
        message = self.conversation._ai_post("assistant", "", ai_tool_calls=calls)
        self.assertEqual(message.author_id, self.bot.partner_id)
        self.assertEqual(message.ai_tool_calls, calls)

    def test_post_tool_result(self):
        message = self.conversation._ai_post(
            "tool",
            '{"date": "2024-01-01"}',
            ai_tool_name="get_date",
            ai_tool_call_id="1",
            ai_is_error=False,
        )
        self.assertEqual(message.message_type, "notification")
        self.assertEqual(message.subtype_id, self.env.ref("ai_conversation.mt_ai_tool"))
        self.assertIn("get_date", str(message.body))
        self.assertIn("2024-01-01", str(message.body))

    def test_messages_do_not_subscribe_nor_notify(self):
        self.conversation._ai_post("user", "Hello")
        self.assertFalse(self.conversation.message_follower_ids)

    def test_user_sees_only_own_conversations(self):
        other = (
            self.env["ai.conversation"]
            .with_user(self.user_manager)
            .create({"bot_id": self.bot.id})
        )
        visible = self.env["ai.conversation"].with_user(self.user_ai).search([])
        self.assertIn(self.conversation, visible)
        self.assertNotIn(other, visible)
        with self.assertRaises(AccessError):
            other.with_user(self.user_ai).name  # noqa: B018
        manager_visible = (
            self.env["ai.conversation"].with_user(self.user_manager).search([])
        )
        self.assertIn(self.conversation, manager_visible)

    def test_messages_of_others_not_readable(self):
        message = self.conversation._ai_post("user", "Secret")
        other = self.env["res.users"].create(
            {
                "name": "Other",
                "login": "other_ai",
                "email": "other_ai@example.com",
                "group_ids": [
                    (
                        6,
                        0,
                        self.env.ref("ai_conversation.group_ai_conversation_user").ids,
                    )
                ],
            }
        )
        found = (
            self.env["mail.message"]
            .with_user(other)
            .search([("model", "=", "ai.conversation"), ("id", "=", message.id)])
        )
        self.assertFalse(found)
        found = (
            self.env["mail.message"]
            .with_user(self.user_ai)
            .search([("model", "=", "ai.conversation"), ("id", "=", message.id)])
        )
        self.assertEqual(found, message)

    def test_multi_company(self):
        company = self.env["res.company"].create({"name": "Other Company"})
        conversation = self.env["ai.conversation"].create(
            {
                "bot_id": self.bot.id,
                "user_id": self.user_ai.id,
                "company_id": company.id,
            }
        )
        user = self.user_ai.with_context(allowed_company_ids=[self.env.company.id])
        found = self.env["ai.conversation"].with_user(user).search([])
        self.assertNotIn(conversation, found)

    def test_only_owner_can_send(self):
        with self.assertRaises(UserError):
            self.conversation.with_user(self.user_manager)._ai_check_owner()
        self.conversation.with_user(self.user_ai)._ai_check_owner()

    def test_res_name_as_current_user(self):
        partner = self.env["res.partner"].create({"name": "Linked partner"})
        conversation = self.env["ai.conversation"].create(
            {
                "bot_id": self.bot.id,
                "user_id": self.user_ai.id,
                "res_model": "res.partner",
                "res_id": partner.id,
            }
        )
        self.assertEqual(conversation.res_name, "Linked partner")

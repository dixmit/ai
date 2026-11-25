# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from types import SimpleNamespace
from unittest.mock import patch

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

    def test_split_thinking(self):
        split = self.env["ai.conversation"]._ai_split_thinking
        self.assertEqual(split("Hello"), ("", "Hello"))
        self.assertEqual(split(""), ("", ""))
        self.assertEqual(split("<think>ponder</think>Answer"), ("ponder", "Answer"))
        self.assertEqual(
            split("<think>\nline 1\nline 2\n</think>\n\nAnswer"),
            ("line 1\nline 2", "Answer"),
        )
        self.assertEqual(
            split("<THINK>a</THINK>One<thinking>b</thinking> Two"),
            ("a\n\nb", "One Two"),
        )
        # Truncated answer: everything after the tag is thinking
        self.assertEqual(split("Hi<think>never ends"), ("never ends", "Hi"))
        self.assertEqual(split("<think>only thinking</think>"), ("only thinking", ""))

    def test_assistant_thinking_is_kept_apart(self):
        message = self.conversation._ai_post(
            "assistant", "<think>secret plan</think>The **answer**"
        )
        self.assertEqual(message.ai_content, "The **answer**")
        self.assertEqual(message.ai_thinking, "secret plan")
        self.assertNotIn("secret plan", str(message.body))
        data = message._ai_to_dict()
        self.assertEqual(data["thinking"], "secret plan")
        self.assertNotIn("secret plan", data["body"])
        # It is not sent again to the provider
        history = self.conversation._ai_build_history()
        self.assertEqual(
            history[-1], {"role": "assistant", "content": "The **answer**"}
        )

    def test_reasoning_apart_is_joined(self):
        message = self.conversation._ai_post(
            "assistant", "<think>one</think>Answer", ai_thinking="two"
        )
        self.assertEqual(message.ai_thinking, "two\n\none")
        message = self.conversation._ai_post("assistant", "Answer", ai_thinking="two")
        self.assertEqual(message.ai_thinking, "two")
        self.assertFalse(self.conversation._ai_post("assistant", "Answer").ai_thinking)

    def test_user_text_is_not_split(self):
        message = self.conversation._ai_post("user", "<think>mine</think>Hi")
        self.assertEqual(message.ai_content, "<think>mine</think>Hi")
        self.assertFalse(message.ai_thinking)

    def test_markdown_only_for_assistant(self):
        fake = SimpleNamespace(markdown=lambda text: text.replace("**x**", "<b>x</b>"))
        with patch("odoo.addons.ai_tool.models.ai_tool.markdown", fake):
            assistant = self.conversation._ai_post("assistant", "**x**")
            user = self.conversation._ai_post("user", "**x**")
        self.assertIn("<b>x</b>", str(assistant.body))
        self.assertNotIn("<b>", str(user.body))

    def test_without_markdown_library_text_is_plain(self):
        with patch("odoo.addons.ai_tool.models.ai_tool.markdown", None):
            message = self.conversation._ai_post("assistant", "line 1\nline 2")
        self.assertIn("line 1", str(message.body))
        self.assertIn("<br", str(message.body))

    def test_tool_calls_are_normalized_for_the_widget(self):
        openai_call = {
            "id": "call-1",
            "type": "function",
            "function": {"name": "get_date", "arguments": '{"day": "today"}'},
        }
        plain_call = {"id": "call-2", "name": "post_message", "arguments": {"a": 1}}
        broken_call = {
            "id": "call-3",
            "type": "function",
            "function": {"name": "other", "arguments": "not json"},
        }
        calls = [openai_call, plain_call, broken_call]
        message = self.conversation._ai_post("assistant", "", ai_tool_calls=calls)
        # The provider format is kept for the history
        self.assertEqual(message.ai_tool_calls, calls)
        self.assertEqual(
            message._ai_to_dict()["tool_calls"],
            [
                {"id": "call-1", "name": "get_date", "arguments": {"day": "today"}},
                {"id": "call-2", "name": "post_message", "arguments": {"a": 1}},
                {"id": "call-3", "name": "other", "arguments": "not json"},
            ],
        )
        history = self.conversation._ai_build_history()
        self.assertEqual(history[-1]["tool_calls"], calls)

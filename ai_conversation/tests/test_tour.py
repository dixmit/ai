# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from .common import ScriptedClient, setup_ai_data


@tagged("post_install", "-at_install")
class TestTour(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        setup_ai_data(cls)
        model = cls.env["ir.model"]._get("res.partner")
        cls.env["ai.conversation.context"].create(
            {"model_id": model.id, "bot_id": cls.bot.id}
        )
        cls.partner = cls.env["res.partner"].create({"name": "Tour Partner"})

    def test_chatter_conversation_tour(self):
        url = f"/odoo/action-base.action_partner_form/{self.partner.id}"
        self.start_tour(url, "ai_conversation_chatter_tour", login="ai_user")
        conversation = self.env["ai.conversation"].search(
            [("res_model", "=", "res.partner"), ("res_id", "=", self.partner.id)]
        )
        self.assertEqual(len(conversation), 2)
        self.assertEqual(conversation.user_id, self.user_ai)
        self.assertEqual(sorted(conversation.mapped("name")), ["Hello", "Second"])

    def test_app_tour(self):
        url = "/odoo/action-ai_conversation.ai_conversation_discuss_act_client"
        self.start_tour(url, "ai_conversation_app_tour", login="ai_user")
        conversation = self.env["ai.conversation"].with_context(active_test=False)
        conversation = conversation.search([("user_id", "=", self.user_ai.id)])
        self.assertEqual(conversation.name, "Alpha")
        self.assertFalse(conversation.active)

    def test_thinking_tour(self):
        url = "/odoo/action-ai_conversation.ai_conversation_discuss_act_client"
        self.start_tour(url, "ai_conversation_thinking_tour", login="ai_user")
        message = (
            self.env["ai.conversation"]
            .search([("user_id", "=", self.user_ai.id)])
            ._ai_get_messages()[-1]
        )
        self.assertEqual(message.ai_thinking, "pondering")

    def test_tool_tour(self):
        self.bot.tool_ids = self.env.ref("ai_tool.current_date")
        # Real providers give an id to the tool calls
        client = ScriptedClient(
            [
                ScriptedClient.tool_call("get_date", call_id="call-1"),
                ScriptedClient.answer("It is today"),
            ]
        )
        url = "/odoo/action-ai_conversation.ai_conversation_discuss_act_client"
        with patch.object(
            type(self.env["ai.connection"]),
            "_get_client_demo",
            lambda connection, tools: client,
        ):
            self.start_tour(url, "ai_conversation_tool_tour", login="ai_user")

    def test_choice_tour(self):
        bot = self.bot.copy({"name": "Specialist Bot"})
        model = self.env["ir.model"]._get("res.partner")
        specialist = self.env["ai.conversation.context"].create(
            {"name": "Specialist", "model_id": model.id, "bot_id": bot.id}
        )
        url = f"/odoo/action-base.action_partner_form/{self.partner.id}"
        self.start_tour(url, "ai_conversation_choice_tour", login="ai_user")
        conversation = self.env["ai.conversation"].search(
            [("context_id", "=", specialist.id)]
        )
        self.assertEqual(conversation.bot_id, bot)
        self.assertEqual(conversation.user_id, self.user_ai)

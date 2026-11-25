# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, tagged

from .common import setup_ai_data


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
        self.assertEqual(conversation.user_id, self.user_ai)
        self.assertEqual(
            conversation._ai_get_messages().mapped("ai_role"), ["user", "assistant"]
        )

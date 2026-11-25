# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AiConversationCommon, ScriptedClient

TEMPLATE = "About {record_name} for {user_name}:\n{record_data}"


@tagged("post_install", "-at_install")
class TestContext(AiConversationCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        model = cls.env["ir.model"]._get("res.partner")
        fields_ = cls.env["ir.model.fields"].search(
            [("model_id", "=", model.id), ("name", "in", ["name", "city", "street"])]
        )
        cls.context = cls.env["ai.conversation.context"].create(
            {
                "model_id": model.id,
                "bot_id": cls.bot.id,
                "field_ids": [(6, 0, fields_.ids)],
                "prompt_template": TEMPLATE,
            }
        )
        cls.partner = cls.env["res.partner"].create(
            {"name": "Acme", "city": "Girona", "street": "Main street"}
        )
        # city is only readable by system users
        city = cls.env["res.partner"]._fields["city"]
        patcher = patch.object(city, "groups", "base.group_system")
        patcher.start()
        cls.addClassCleanup(patcher.stop)

    def test_enabled_models(self):
        context = self.env["ai.conversation.context"].with_user(self.user_ai)
        self.assertEqual(context.get_enabled_models(), ["res.partner"])
        self.context.active = False
        self.assertFalse(context.get_enabled_models())

    def test_context_hides_fields_without_access(self):
        partner = self.partner.with_user(self.user_ai)
        data = partner._ai_conversation_get_context(
            self.context.with_user(self.user_ai)
        )
        self.assertEqual(data, {"name": "Acme", "street": "Main street"})
        admin_data = self.partner._ai_conversation_get_context(self.context)
        self.assertEqual(admin_data["city"], "Girona")

    def test_prompt_rendering(self):
        partner = self.partner.with_user(self.user_ai)
        prompt = self.context.with_user(self.user_ai)._render_prompt(partner)
        self.assertIn("About Acme for AI User", prompt)
        self.assertIn('"street": "Main street"', prompt)
        self.assertNotIn("Girona", prompt)

    def test_prompt_does_not_evaluate_anything(self):
        self.context.prompt_template = "{record_name.__class__} {other} {record_name}"
        prompt = self.context._render_prompt(self.partner)
        self.assertEqual(prompt, "{record_name.__class__} {other} Acme")

    def test_open_conversation_creates_and_reuses(self):
        partner = self.partner.with_user(self.user_ai)
        result = partner.action_open_ai_conversation()
        conversation = self.env["ai.conversation"].browse(result["conversation_id"])
        self.assertEqual(conversation.user_id, self.user_ai)
        self.assertEqual(conversation.bot_id, self.bot)
        self.assertEqual(
            (conversation.res_model, conversation.res_id),
            ("res.partner", self.partner.id),
        )
        self.assertEqual(partner.action_open_ai_conversation(), result)
        other = self.partner.with_user(self.user_manager).action_open_ai_conversation()
        self.assertNotEqual(other["conversation_id"], result["conversation_id"])

    def test_open_conversation_force_new(self):
        partner = self.partner.with_user(self.user_ai)
        first = partner.action_open_ai_conversation()
        second = partner.action_open_ai_conversation(force_new=True)
        self.assertNotEqual(first["conversation_id"], second["conversation_id"])
        # Without force_new the most recent one is opened again
        self.assertEqual(partner.action_open_ai_conversation(), second)
        conversation = self.env["ai.conversation"].browse(second["conversation_id"])
        self.assertEqual(conversation.bot_id, self.bot)
        self.assertEqual(conversation.res_id, self.partner.id)

    def test_open_conversation_without_context(self):
        self.context.active = False
        with self.assertRaises(UserError):
            self.partner.with_user(self.user_ai).action_open_ai_conversation()

    def test_open_conversation_domain(self):
        self.context.domain = "[('name', '=', 'Other')]"
        with self.assertRaises(UserError):
            self.partner.with_user(self.user_ai).action_open_ai_conversation()

    def test_open_conversation_requires_read_access(self):
        self.env["ir.rule"].create(
            {
                "name": "Hide Acme",
                "model_id": self.env["ir.model"]._get("res.partner").id,
                "domain_force": "[('name', '!=', 'Acme')]",
                "groups": [(6, 0, self.env.ref("base.group_user").ids)],
            }
        )
        with self.assertRaises(AccessError):
            self.partner.with_user(self.user_ai).action_open_ai_conversation()

    def test_several_contexts_per_model(self):
        other_bot = self.bot.copy({"name": "Other Bot"})
        other = self.context.copy({"bot_id": other_bot.id, "name": "Second"})
        Context = self.env["ai.conversation.context"]
        self.assertEqual(
            Context._get_all_for_record(self.partner), self.context | other
        )
        self.assertEqual(Context._get_for_record(self.partner), self.context)
        # The sequence decides which one is used by default
        other.sequence = self.context.sequence - 1
        self.assertEqual(
            Context._get_all_for_record(self.partner), other | self.context
        )
        self.assertEqual(Context._get_for_record(self.partner), other)

    def test_contexts_filtered_by_domain(self):
        other = self.context.copy({"domain": "[('name', '=', 'Nobody')]"})
        Context = self.env["ai.conversation.context"]
        self.assertEqual(Context._get_all_for_record(self.partner), self.context)
        other.domain = "[('name', '=', 'Acme')]"
        self.assertEqual(
            Context._get_all_for_record(self.partner), self.context | other
        )

    def test_current_company_contexts_come_first(self):
        company = self.env["res.company"].create({"name": "Other Company"})
        generic = self.context
        specific = self.context.copy({"company_id": self.env.company.id})
        foreign = self.context.copy({"company_id": company.id, "sequence": 1})
        Context = self.env["ai.conversation.context"].with_user(self.user_ai)
        found = Context._get_all_for_record(self.partner.with_user(self.user_ai))
        self.assertEqual(found[0], specific)
        # The ones of other companies are not even visible
        self.assertNotIn(foreign, found)
        self.assertIn(generic, found)

    def test_name_defaults_to_the_model(self):
        self.assertEqual(self.context.name, "Contact")

    def test_only_system_changes_contexts(self):
        with self.assertRaises(AccessError):
            self.context.with_user(self.user_manager).write({"prompt_template": "x"})

    def test_turn_sends_the_context_as_the_user(self):
        conversation = (
            self.env["ai.conversation"]
            .with_user(self.user_ai)
            .create(
                {
                    "bot_id": self.bot.id,
                    "res_model": "res.partner",
                    "res_id": self.partner.id,
                }
            )
        )
        self.bot.system_prompt = "Base prompt"
        client = ScriptedClient([ScriptedClient.answer("ok")])
        with patch.object(
            type(self.env["ai.connection"]),
            "_get_client_demo",
            lambda connection, tools: client,
        ):
            conversation.action_send_message("Hi")
        system = client.calls[0][0]
        self.assertEqual(system["role"], "system")
        self.assertIn("Base prompt", system["content"])
        self.assertIn("About Acme", system["content"])
        self.assertNotIn("Girona", system["content"])
        # The context is rebuilt on every turn, never stored
        stored = "".join(conversation.sudo()._ai_get_messages().mapped("ai_content"))
        self.assertNotIn("About Acme", stored)

    def _second_context(self):
        other_bot = self.bot.copy({"name": "Other Bot"})
        return self.context.copy(
            {
                "name": "Second",
                "bot_id": other_bot.id,
                "prompt_template": "SECOND for {record_name}",
            }
        )

    def test_options_to_choose_from(self):
        other = self._second_context()
        partner = self.partner.with_user(self.user_ai)
        self.assertEqual(
            partner.get_ai_conversation_options(),
            [
                {
                    "context_id": self.context.id,
                    "name": self.context.name,
                    "bot_name": "Test Bot",
                },
                {"context_id": other.id, "name": "Second", "bot_name": "Other Bot"},
            ],
        )

    def test_open_conversation_with_the_chosen_context(self):
        other = self._second_context()
        partner = self.partner.with_user(self.user_ai)
        result = partner.action_open_ai_conversation(context_id=other.id)
        conversation = self.env["ai.conversation"].browse(result["conversation_id"])
        self.assertEqual(conversation.context_id, other)
        self.assertEqual(conversation.bot_id, other.bot_id)
        # Choosing always starts a new conversation
        again = partner.action_open_ai_conversation(context_id=other.id)
        self.assertNotEqual(again["conversation_id"], result["conversation_id"])
        # By default the first context is used
        default = partner.action_open_ai_conversation(force_new=True)
        conversation = self.env["ai.conversation"].browse(default["conversation_id"])
        self.assertEqual(conversation.context_id, self.context)

    def test_cannot_choose_a_context_that_is_not_an_option(self):
        other = self._second_context()
        other.domain = "[('name', '=', 'Nobody')]"
        partner = self.partner.with_user(self.user_ai)
        with self.assertRaises(UserError):
            partner.action_open_ai_conversation(context_id=other.id)
        with self.assertRaises(UserError):
            partner.action_open_ai_conversation(context_id=0 + 99999999)

    def test_turn_uses_the_chosen_context(self):
        other = self._second_context()
        partner = self.partner.with_user(self.user_ai)
        result = partner.action_open_ai_conversation(context_id=other.id)
        conversation = (
            self.env["ai.conversation"]
            .with_user(self.user_ai)
            .browse(result["conversation_id"])
        )
        client = ScriptedClient([ScriptedClient.answer("ok")])
        with patch.object(
            type(self.env["ai.connection"]),
            "_get_client_demo",
            lambda connection, tools: client,
        ):
            conversation.action_send_message("Hi")
        self.assertIn("SECOND for Acme", client.calls[0][0]["content"])

    def test_deleted_context_falls_back_to_the_first_one(self):
        other = self._second_context()
        partner = self.partner.with_user(self.user_ai)
        result = partner.action_open_ai_conversation(context_id=other.id)
        conversation = (
            self.env["ai.conversation"]
            .with_user(self.user_ai)
            .browse(result["conversation_id"])
        )
        other.unlink()
        self.assertFalse(conversation.context_id)
        self.assertIn("About Acme", conversation._ai_get_system_prompt())

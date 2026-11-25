# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
import re

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.safe_eval import safe_eval

PLACEHOLDERS = re.compile(r"\{(record_name|record_data|user_name)\}")


class AiConversationContext(models.Model):
    _name = "ai.conversation.context"
    _description = "AI Conversation Context"
    _check_company_auto = True
    _order = "model_id, id"

    model_id = fields.Many2one(
        "ir.model",
        required=True,
        ondelete="cascade",
        domain=[("transient", "=", False)],
        help="Records of this model can open an AI conversation.",
    )
    model = fields.Char(
        string="Model Name", related="model_id.model", store=True, index=True
    )
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company")
    bot_id = fields.Many2one(
        "ai.conversation.bot",
        required=True,
        check_company=True,
        ondelete="restrict",
    )
    prompt_template = fields.Text(
        default="You are helping the user with {record_name}.\n\n"
        "Data of the record:\n{record_data}",
        help="Added to the system prompt of the bot. Available placeholders: "
        "{record_name}, {record_data} and {user_name}. They are replaced "
        "with plain text, nothing else is evaluated.",
    )
    field_ids = fields.Many2many(
        "ir.model.fields",
        string="Exposed Fields",
        domain="[('model_id', '=', model_id)]",
        help="Fields of the record sent to the AI. Only what the current "
        "user is allowed to read is sent.",
    )
    domain = fields.Char(
        default="[]",
        help="Only the records matching this domain can open a conversation.",
    )

    @api.constrains("model_id", "company_id", "active")
    def _check_unique_context(self):
        for context in self.filtered("active"):
            duplicated = self.with_context(active_test=True).search_count(
                [
                    ("id", "!=", context.id),
                    ("model_id", "=", context.model_id.id),
                    ("company_id", "=", context.company_id.id),
                ]
            )
            if duplicated:
                raise UserError(
                    self.env._(
                        "There is already an active context for this model and company."
                    )
                )

    @api.constrains("field_ids", "model_id")
    def _check_field_model(self):
        for context in self:
            if context.field_ids.model_id - context.model_id:
                raise UserError(
                    self.env._("The exposed fields must belong to the model.")
                )

    @api.model
    def get_enabled_models(self):
        """Models with a context for the current user (and companies)."""
        return sorted(model for (model,) in self._read_group([], groupby=["model"]))

    @api.model
    def _get_for_record(self, record):
        """Context applying to the record, or an empty recordset.

        Contexts of the current company win over the generic ones.
        """
        contexts = self.search([("model", "=", record._name)])
        contexts = contexts.sorted(lambda c: (c.company_id != self.env.company, c.id))
        for context in contexts:
            # As the current user: it cannot filter on data it cannot read
            domain = safe_eval(context.domain or "[]")
            if record.filtered_domain(domain):
                return context
        return self.browse()

    def _get_field_names(self):
        self.ensure_one()
        # Technical names are not sensitive, but users cannot read ir.model.fields
        return self.sudo().field_ids.mapped("name")

    def _render_prompt(self, record):
        """Prompt with the data of the record, built as the current user."""
        self.ensure_one()
        data = record._ai_conversation_get_context(self)
        values = {
            "record_name": record.display_name,
            "record_data": json.dumps(data, indent=2, ensure_ascii=False),
            "user_name": self.env.user.name,
        }
        return PLACEHOLDERS.sub(
            lambda match: values[match.group(1)], self.prompt_template or ""
        )

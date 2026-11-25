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
    _order = "model, sequence, id"

    name = fields.Char(
        required=True,
        help="Name shown to the users when they can choose between several "
        "contexts for a record.",
    )
    sequence = fields.Integer(
        default=10,
        help="When several contexts apply to a record, the first one is used "
        "by default.",
    )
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
    group_ids = fields.Many2many(
        "res.groups",
        "ai_conversation_context_group_rel",
        "context_id",
        "group_id",
        string="Allowed Groups",
        help="Only the users of these groups can use the context. "
        "Leave it empty to let every AI user use it.",
    )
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
        # "any" applies the rules of the bots too: contexts of bots that the
        # user cannot use are not offered
        domain = [("bot_id", "any", [])]
        return sorted(model for (model,) in self._read_group(domain, groupby=["model"]))

    @api.onchange("model_id")
    def _onchange_model_id(self):
        if not self.name:
            self.name = self.model_id.name

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") and vals.get("model_id"):
                model = self.env["ir.model"].sudo().browse(vals["model_id"])
                vals["name"] = model.name
        return super().create(vals_list)

    @api.model
    def _get_all_for_record(self, record):
        """Contexts applying to the record, in order of preference.

        Sorted by sequence, the ones of the current company first.
        """
        contexts = self.search(
            [("model", "=", record._name), ("bot_id", "any", [])]
        ).sorted(lambda c: (c.company_id != self.env.company, c.sequence, c.id))
        # As the current user: it cannot filter on data it cannot read
        return contexts.filtered(
            lambda c: record.filtered_domain(safe_eval(c.domain or "[]"))
        )

    @api.model
    def _get_for_record(self, record):
        """Context used by default for the record, or an empty recordset."""
        return self._get_all_for_record(record)[:1]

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

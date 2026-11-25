# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class AiConversationBot(models.Model):
    _name = "ai.conversation.bot"
    _description = "AI Conversation Bot"
    _check_company_auto = True
    _order = "name, id"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company")
    connection_id = fields.Many2one(
        "ai.connection",
        required=True,
        ondelete="restrict",
        help="Provider and model used by this bot.",
    )
    group_ids = fields.Many2many(
        "res.groups",
        "ai_conversation_bot_group_rel",
        "bot_id",
        "group_id",
        string="Allowed Groups",
        help="Only the users of these groups can use the bot. "
        "Leave it empty to let every AI user use it.",
    )
    system_prompt = fields.Text()
    tool_ids = fields.Many2many(
        "ai.tool",
        string="Allowed Tools",
        help="Tools the bot can call. They are executed as the current user.",
    )
    max_tool_iterations = fields.Integer(
        default=5,
        help="Maximum number of provider calls in a single turn. "
        "It prevents endless tool-calling loops.",
    )
    history_strategy = fields.Selection(
        [
            ("all", "Full history"),
            ("last_messages", "Last messages"),
            ("token_budget", "Approximate token budget"),
        ],
        required=True,
        default="all",
        help="How the history is truncated before sending it to the provider.",
    )
    history_limit = fields.Integer(
        default=20,
        help="Number of messages (last messages) or approximate tokens "
        "(token budget) kept in the history.",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Author Partner",
        readonly=True,
        copy=False,
        ondelete="restrict",
        help="Partner used as the author of the messages of the bot.",
    )

    _max_tool_iterations_positive = models.Constraint(
        "CHECK(max_tool_iterations >= 1)",
        "The maximum of tool iterations must be at least 1.",
    )
    _history_limit_positive = models.Constraint(
        "CHECK(history_limit >= 1)",
        "The history limit must be at least 1.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        partners = (
            self.env["res.partner"]
            .sudo()
            .create(
                [
                    {"name": vals.get("name"), "active": False}
                    for vals in vals_list
                    if not vals.get("partner_id")
                ]
            )
        )
        partners_iter = iter(partners)
        for vals in vals_list:
            if not vals.get("partner_id"):
                vals["partner_id"] = next(partners_iter).id
        return super().create(vals_list)

    def write(self, vals):
        result = super().write(vals)
        if "name" in vals:
            self.partner_id.sudo().write({"name": vals["name"]})
        return result

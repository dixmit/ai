# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError


class AccountJournal(models.Model):
    _inherit = "account.journal"

    ai_ocr_connection_id = fields.Many2one(
        "ai.connection",
        string="AI Connection",
        copy=False,
        help="When set, the PDF and image files of the vendor bills of this journal "
        "are read by this AI.",
    )
    # Who the AI acts as and what it may do are for administrators only: else an
    # accounting manager could make it act with more rights than their own.
    ai_ocr_user_id = fields.Many2one(
        "res.users",
        string="AI User",
        domain=[("share", "=", False)],
        groups="base.group_system",
        copy=False,
        help="The tools run with the rights of this user. The documents are written "
        "by third parties: it cannot be an administrator, and should have no more "
        "rights than reading bills needs.",
    )
    ai_ocr_tool_ids = fields.Many2many(
        "ai.tool",
        "account_journal_ai_ocr_tool_rel",
        "journal_id",
        "tool_id",
        string="AI Tools",
        groups="base.group_system",
        copy=False,
        help="While a bill is read, the form tools on journal entries are limited "
        "to that bill. Any other tool added here is not limited.",
    )
    ai_ocr_scope_id = fields.Many2one(
        "ai.scope",
        string="AI Scope",
        groups="base.group_system",
        copy=False,
        help="Optional limit on what the tools may do.",
    )
    ai_ocr_system_prompt = fields.Text(
        string="Extra Instructions",
        help="Added to the instructions the AI always gets.",
    )

    @api.constrains("ai_ocr_connection_id", "ai_ocr_user_id")
    def _check_ai_ocr_user(self):
        for journal in self.sudo():
            if journal.ai_ocr_connection_id and not journal.ai_ocr_user_id:
                raise ValidationError(
                    self.env._(
                        "Set the AI User of the journal %s. Only an administrator "
                        "can do it.",
                        journal.display_name,
                    )
                )
            if journal.ai_ocr_connection_id and journal.ai_ocr_user_id._is_system():
                raise ValidationError(
                    self.env._(
                        "The AI User of the journal %s cannot be an administrator.",
                        journal.display_name,
                    )
                )

    def _ai_ocr_default_tools(self):
        """XML ids of the tools a journal starts with."""
        tools = ["ai_tool_vendor_bill", "ai_tool_create_vendor"]
        if "purchase.order" in self.env:
            tools.append("ai_tool_match_purchase_orders")
        return [f"account_ocr.{tool}" for tool in tools]

    @api.onchange("ai_ocr_connection_id")
    def _onchange_ai_ocr_connection_id(self):
        if not self.env.user.has_group("base.group_system"):
            return
        if self.ai_ocr_connection_id and not self.ai_ocr_tool_ids:
            for xmlid in self._ai_ocr_default_tools():
                tool = self.env.ref(xmlid, False)
                if tool:
                    self.ai_ocr_tool_ids = [Command.link(tool.id)]

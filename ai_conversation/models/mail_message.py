# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class MailMessage(models.Model):
    _inherit = "mail.message"

    ai_role = fields.Selection(
        [
            ("user", "User"),
            ("assistant", "Assistant"),
            ("tool", "Tool"),
            ("error", "Error"),
        ],
        string="AI Role",
        index="btree_not_null",
        help="Role of the message in an AI conversation. "
        "Error messages are displayed but never sent to the provider.",
    )
    ai_content = fields.Text(
        string="AI Content",
        help="Raw content exchanged with the provider. The body is only its "
        "rendering for the chatter.",
    )
    ai_thinking = fields.Text(
        string="AI Thinking",
        help="Reasoning of the model, kept apart from the answer.",
    )
    ai_tool_calls = fields.Json(
        string="AI Tool Calls",
        help="Tool calls requested by an assistant message.",
    )
    ai_tool_call_id = fields.Char(string="AI Tool Call ID")
    ai_tool_name = fields.Char(string="AI Tool Name")
    ai_is_error = fields.Boolean(
        string="AI Error",
        help="The tool call of this message failed.",
    )
    ai_usage = fields.Json(string="AI Usage")

    def _ai_to_dict(self):
        """Representation of an AI conversation message for the chat widget."""
        self.ensure_one()
        return {
            "id": self.id,
            "role": self.ai_role,
            "body": str(self.body or ""),
            "content": self.ai_content or "",
            "thinking": self.ai_thinking or "",
            "tool_calls": self.ai_tool_calls or [],
            "tool_call_id": self.ai_tool_call_id or False,
            "tool_name": self.ai_tool_name or False,
            "is_error": self.ai_is_error,
            "author_name": self.author_id.name,
            "date": fields.Datetime.to_string(self.date),
        }

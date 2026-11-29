# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
import logging

from odoo import fields, models

from odoo.addons.mail.tools.discuss import Store

_logger = logging.getLogger(__name__)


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

    @staticmethod
    def _ai_normalize_tool_call(call):
        """Id, name and arguments of a tool call, whatever the provider format.

        The calls are stored as the provider returned them, as it needs them
        back in the history (OpenAI nests them in ``function`` and sends the
        arguments as a JSON string).
        """
        function = call.get("function") or {}
        arguments = call.get("arguments", function.get("arguments"))
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except ValueError:
                _logger.debug("The arguments of a tool call are not JSON")
        return {
            "id": call.get("id"),
            "name": call.get("name") or function.get("name"),
            "arguments": arguments if arguments is not None else {},
        }

    def _to_store_defaults(self, target):
        # The chat is the standard thread: it only needs the AI data of the message
        return super()._to_store_defaults(target) + [
            "ai_role",
            "ai_content",
            "ai_thinking",
            "ai_tool_call_id",
            "ai_tool_name",
            "ai_is_error",
            Store.Attr(
                "ai_tool_calls",
                value=lambda message: [
                    self._ai_normalize_tool_call(call)
                    for call in message.ai_tool_calls or []
                ],
            ),
        ]

    def _ai_to_dict(self):
        """Representation of an AI conversation message for the chat widget."""
        self.ensure_one()
        return {
            "id": self.id,
            "role": self.ai_role,
            "body": str(self.body or ""),
            "content": self.ai_content or "",
            "thinking": self.ai_thinking or "",
            "tool_calls": [
                self._ai_normalize_tool_call(call) for call in self.ai_tool_calls or []
            ],
            "tool_call_id": self.ai_tool_call_id or False,
            "tool_name": self.ai_tool_name or False,
            "is_error": self.ai_is_error,
            "author_name": self.author_id.name,
            "date": fields.Datetime.to_string(self.date),
        }

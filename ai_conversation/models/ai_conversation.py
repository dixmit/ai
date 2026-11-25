# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
import logging

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import plaintext2html

_logger = logging.getLogger(__name__)

AI_MESSAGE_FIELDS = {
    "ai_role",
    "ai_content",
    "ai_tool_calls",
    "ai_tool_call_id",
    "ai_tool_name",
    "ai_is_error",
    "ai_usage",
}


class AiConversation(models.Model):
    _name = "ai.conversation"
    _description = "AI Conversation"
    _inherit = ["mail.thread"]
    _check_company_auto = True
    _mail_post_access = "read"
    _order = "write_date desc, id desc"

    name = fields.Char(required=True, default="New conversation")
    user_id = fields.Many2one(
        "res.users",
        required=True,
        default=lambda self: self.env.user,
        index=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    bot_id = fields.Many2one(
        "ai.conversation.bot",
        required=True,
        check_company=True,
        ondelete="restrict",
    )
    active = fields.Boolean(default=True)
    res_model = fields.Char(string="Related Model", index=True)
    res_id = fields.Many2oneReference(
        string="Related Record",
        model_field="res_model",
        index=True,
    )
    res_name = fields.Char(string="Related Record Name", compute="_compute_res_name")

    _res_idx = models.Index("(res_model, res_id)")

    @api.depends("res_model", "res_id")
    def _compute_res_name(self):
        for conversation in self:
            name = False
            if conversation.res_model and conversation.res_id:
                record = self.env[conversation.res_model].browse(conversation.res_id)
                try:
                    # As the current user: no data is leaked
                    name = record.exists().display_name
                except AccessError:
                    name = False
            conversation.res_name = name

    @api.model_create_multi
    def create(self, vals_list):
        # Nobody follows a conversation: the replies must not notify anyone
        return super(
            AiConversation, self.with_context(mail_create_nosubscribe=True)
        ).create(vals_list)

    # Message helpers

    def _get_message_create_valid_field_names(self):
        return super()._get_message_create_valid_field_names() | AI_MESSAGE_FIELDS

    def _ai_render_body(self, role, content):
        """HTML rendering of a message, so the standard chatter shows it."""
        if not content:
            return Markup("")
        if role == "assistant":
            return self.env["ai.tool"]._ai_post_message_parse_body(content)
        return plaintext2html(content)

    def _ai_render_tool_body(self, name, content, is_error):
        summary = self.env._("Tool %s failed", name) if is_error else name
        try:
            content = json.dumps(json.loads(content), indent=2)
        except ValueError:
            _logger.debug("Tool result is not JSON, shown as it is")
        return Markup("<details><summary>%s</summary><pre>%s</pre></details>") % (
            summary,
            content,
        )

    def _ai_post(self, role, content="", **values):
        """Store a message of the conversation.

        The messages are authored by the user (role user) or by the partner
        of the bot, so it needs sudo to create them. It never runs tools or
        builds context, those always run as the current user.
        """
        self.ensure_one()
        if role == "tool":
            body = self._ai_render_tool_body(
                values.get("ai_tool_name"), content, values.get("ai_is_error")
            )
            extra = {
                "message_type": "notification",
                "subtype_xmlid": "ai_conversation.mt_ai_tool",
            }
        else:
            body = self._ai_render_body(role, content)
            extra = {
                "message_type": "comment" if role != "error" else "notification",
                "subtype_xmlid": "mail.mt_comment"
                if role != "error"
                else "mail.mt_note",
            }
        author = self.user_id.partner_id if role == "user" else self.bot_id.partner_id
        return (
            self.sudo()
            .with_context(mail_create_nosubscribe=True, mail_notrack=True)
            .message_post(
                body=body,
                author_id=author.id,
                ai_role=role,
                ai_content=content,
                **extra,
                **values,
            )
        )

    def _ai_check_owner(self):
        self.ensure_one()
        if self.user_id != self.env.user:
            raise UserError(
                self.env._("Only the owner can send messages to this conversation.")
            )

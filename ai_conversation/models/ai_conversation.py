# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
import logging
import re
import textwrap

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
    "ai_thinking",
}

# Reasoning models put their chain of thought in the content between tags. An
# unclosed tag (truncated answer) is thinking until the end.
THINKING_RE = re.compile(
    r"<(think|thinking)>(.*?)(?:</\1>|\Z)", re.DOTALL | re.IGNORECASE
)


class AiConversation(models.Model):
    _name = "ai.conversation"
    _description = "AI Conversation"
    _inherit = ["mail.thread"]
    _check_company_auto = True
    _mail_post_access = "read"
    _order = "last_message_date desc, id desc"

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
    context_id = fields.Many2one(
        "ai.conversation.context",
        ondelete="set null",
        help="Context chosen to start the conversation about a record.",
    )
    last_message_date = fields.Datetime(default=fields.Datetime.now, readonly=True)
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
        conversations = super(
            AiConversation, self.with_context(mail_create_nosubscribe=True)
        ).create(vals_list)
        conversations._ai_check_bot_access()
        return conversations

    def write(self, vals):
        result = super().write(vals)
        if "bot_id" in vals:
            self._ai_check_bot_access()
        return result

    def _ai_check_bot_access(self):
        # Constraints run as superuser: check it as the current user. The groups
        # of the bot are enforced by its record rules.
        self.bot_id.check_access("read")

    def _thread_to_store(self, store, fields, *, request_list=None):
        result = super()._thread_to_store(store, fields, request_list=request_list)
        # The chat window links to the record of the conversation
        for conversation in self:
            store.add_records_fields(
                conversation,
                {
                    "ai_res_model": conversation.res_model or False,
                    "ai_res_id": conversation.res_id or False,
                    "ai_res_name": conversation.res_name or False,
                },
                as_thread=True,
            )
        return result

    # Message helpers

    def _get_message_create_valid_field_names(self):
        return super()._get_message_create_valid_field_names() | AI_MESSAGE_FIELDS

    @api.model
    def _ai_split_thinking(self, content):
        """Separate the thinking of the model from its answer.

        :return: tuple ``(thinking, answer)``
        """
        content = content or ""
        thinking = "\n\n".join(
            part.strip() for _tag, part in THINKING_RE.findall(content) if part.strip()
        )
        return thinking, THINKING_RE.sub("", content).strip()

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
            if role == "assistant":
                # Only the answer is stored as content: the thinking is kept
                # apart, shown collapsed, and never sent again to the provider
                thinking, content = self._ai_split_thinking(content)
                values["ai_thinking"] = (
                    "\n\n".join(
                        part for part in (values.get("ai_thinking"), thinking) if part
                    )
                    or False
                )
            body = self._ai_render_body(role, content)
            extra = {
                "message_type": "comment" if role != "error" else "notification",
                "subtype_xmlid": "mail.mt_comment"
                if role != "error"
                else "mail.mt_note",
            }
        author = self.user_id.partner_id if role == "user" else self.bot_id.partner_id
        self.sudo().last_message_date = fields.Datetime.now()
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

    # Turn

    def _ai_get_target_record(self):
        """Record linked to the conversation, as the current user."""
        self.ensure_one()
        if not self.res_model or not self.res_id:
            return None
        record = self.env[self.res_model].browse(self.res_id).exists()
        if record:
            record.check_access("read")
        return record or None

    def _ai_get_system_prompt(self):
        """System prompt of the bot plus the context of the record.

        It is built on each turn as the current user and never stored, so the
        data is always up to date and never exceeds what the user can read.
        """
        self.ensure_one()
        parts = [self.bot_id.system_prompt or ""]
        record = self._ai_get_target_record()
        if record:
            contexts = self.env["ai.conversation.context"]._get_all_for_record(record)
            # The context chosen by the user, as long as it still applies
            context = self.context_id if self.context_id in contexts else contexts[:1]
            if context:
                parts.append(context._render_prompt(record))
        return "\n\n".join(part for part in parts if part)

    def _ai_get_messages(self):
        return self.env["mail.message"].search(
            [
                ("model", "=", self._name),
                ("res_id", "=", self.id),
                ("ai_role", "!=", False),
            ],
            order="id",
        )

    def action_open_chat(self):
        """Open the chat of the conversation in the full page client action."""
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "ai_conversation_chat",
            "name": self.name,
            "params": {"conversation_id": self.id},
        }

    def _ai_build_history(self):
        """Messages in the format of the provider, truncated by the bot."""
        self.ensure_one()
        history = []
        for message in self._ai_get_messages():
            if message.ai_role == "user":
                history.append({"role": "user", "content": message.ai_content or ""})
            elif message.ai_role == "assistant":
                item = {"role": "assistant", "content": message.ai_content or ""}
                if message.ai_tool_calls:
                    item["tool_calls"] = message.ai_tool_calls
                history.append(item)
            elif message.ai_role == "tool":
                history.append(
                    {
                        "role": "tool",
                        "name": message.ai_tool_name,
                        "tool_call_id": message.ai_tool_call_id or None,
                        "content": message.ai_content or "",
                    }
                )
        return self._ai_truncate(history)

    def _ai_truncate(self, history):
        """Apply the truncation strategy of the bot.

        The result always starts with a user message, so a tool result is
        never separated from the assistant message that requested it, and it
        always includes the last user message.
        """
        self.ensure_one()
        strategy = self.bot_id.history_strategy
        limit = self.bot_id.history_limit
        if strategy == "all" or not history:
            return history
        user_indexes = [i for i, m in enumerate(history) if m["role"] == "user"]
        if not user_indexes:
            return history
        if strategy == "last_messages":
            start = max(0, len(history) - limit)
        else:
            start = len(history)
            budget = 0
            for index in range(len(history) - 1, -1, -1):
                budget += len(json.dumps(history[index])) // 4 + 1
                if budget > limit:
                    break
                start = index
        start = min(start, user_indexes[-1])
        while history[start]["role"] != "user":
            start += 1
        return history[start:]

    def action_send_message(self, body):
        """Send a message of the user and run the turn of the bot.

        :return: dict with the new ``messages`` (for the chat widget) and an
            ``error`` text, if the turn failed.
        """
        self.ensure_one()
        self._ai_check_owner()
        bot = self.bot_id
        if not bot.active or not bot.connection_id.active:
            raise UserError(self.env._("The bot or its connection is archived."))
        body = (body or "").strip()
        if not body:
            raise UserError(self.env._("The message cannot be empty."))
        record = self._ai_get_target_record()
        if not self._ai_get_messages():
            # The first message gives its title to the conversation
            self.name = textwrap.shorten(body, width=60, placeholder="…")
        posted_ids = self._ai_post("user", body).ids

        def on_message(message, usage=None):
            if message["role"] == "assistant":
                posted_ids.extend(
                    self._ai_post(
                        "assistant",
                        message.get("content") or "",
                        ai_tool_calls=message.get("tool_calls") or False,
                        ai_usage=usage or False,
                        # Some providers return the reasoning apart
                        ai_thinking=message.get("reasoning_content")
                        or message.get("reasoning")
                        or False,
                    ).ids
                )
            elif message["role"] == "tool":
                posted_ids.extend(
                    self._ai_post(
                        "tool",
                        message.get("content") or "",
                        ai_tool_name=message.get("name"),
                        ai_tool_call_id=message.get("tool_call_id"),
                        ai_is_error=bool(message.get("is_error")),
                    ).ids
                )

        error = False
        messages = []
        system_prompt = self._ai_get_system_prompt()
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages += self._ai_build_history()
        try:
            # The loop runs as the current user, so tools and context never
            # see more than the user can.
            bot.connection_id._run_ai(
                messages,
                tools=bot.tool_ids,
                record=record,
                max_iterations=bot.max_tool_iterations,
                on_message=on_message,
            )
        except UserError as e:
            error = str(e)
        except Exception:
            # Never show the details to the user: they can contain secrets
            _logger.exception("AI turn failed in conversation %s", self.id)
            error = self.env._("The request to the AI provider failed.")
        if error:
            posted_ids.extend(self._ai_post("error", error).ids)
        return {
            "messages": [
                message._ai_to_dict()
                for message in self.env["mail.message"].browse(posted_ids).sorted("id")
            ],
            "error": error,
        }

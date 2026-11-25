# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.exceptions import AccessError, UserError

MAX_RELATED_RECORDS = 20


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def _ai_conversation_get_contexts(self):
        """Contexts that the current user can use to talk about the record."""
        self.ensure_one()
        # Everything is checked as the current user
        self.check_access("read")
        return self.env["ai.conversation.context"]._get_all_for_record(self)

    def get_ai_conversation_options(self):
        """Contexts (and their bots) to start a conversation about the record.

        :return: list of dicts with ``context_id``, ``name`` and ``bot_name``
        """
        return [
            {
                "context_id": context.id,
                "name": context.name,
                "bot_name": context.bot_id.name,
            }
            for context in self._ai_conversation_get_contexts()
        ]

    def action_open_ai_conversation(self, force_new=False, context_id=None):
        """Open (or create) the AI conversation of the user about the record.

        :param force_new: start a new conversation even if there are some
        :param context_id: context to start the conversation with, one of the
            ``get_ai_conversation_options``. It always starts a new one.
        :return: dict with the ``conversation_id`` for the chat widget.
        """
        contexts = self._ai_conversation_get_contexts()
        if not contexts:
            raise UserError(
                self.env._("There is no AI conversation configured for this record.")
            )
        context = contexts[:1]
        if context_id:
            context = contexts.filtered(lambda c: c.id == context_id)
            if not context:
                raise UserError(
                    self.env._("This AI conversation is not available for this record.")
                )
        Conversation = self.env["ai.conversation"]
        conversation = Conversation
        if not (force_new or context_id):
            conversation = Conversation.search(
                [
                    ("res_model", "=", self._name),
                    ("res_id", "=", self.id),
                    ("user_id", "=", self.env.user.id),
                ],
                limit=1,
            )
        if not conversation:
            conversation = Conversation.create(
                {
                    "bot_id": context.bot_id.id,
                    "context_id": context.id,
                    "res_model": self._name,
                    "res_id": self.id,
                }
            )
        return {"conversation_id": conversation.id, "name": conversation.name}

    def _ai_conversation_get_context(self, context):
        """Data of the record sent to the AI, as a dict.

        Hook to extend. It runs with the current user (never use sudo): only
        fields and related records the user can read are included.

        :param context: ``ai.conversation.context`` in use
        """
        self.ensure_one()
        result = {}
        for name in context._get_field_names():
            field = self._fields.get(name)
            if not field or field.type in ("binary", "image"):
                continue
            if not self._has_field_access(field, "read"):
                continue
            try:
                result[name] = self._ai_conversation_format_value(field)
            except AccessError:
                continue
        return result

    def _ai_conversation_format_value(self, field):
        value = self[field.name]
        if field.type == "many2one":
            return value.display_name or None
        if field.type in ("one2many", "many2many"):
            return [r.display_name for r in value[:MAX_RELATED_RECORDS]]
        if field.type in ("date", "datetime"):
            return fields.Date.to_string(value) if value else None
        if field.type == "selection":
            return dict(field._description_selection(self.env)).get(value, value)
        if field.type == "html":
            return str(value or "")
        if isinstance(value, (bool, int, float)):
            return value
        return str(value) if value else None

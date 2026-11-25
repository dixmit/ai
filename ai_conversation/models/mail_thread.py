# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.exceptions import AccessError, UserError

MAX_RELATED_RECORDS = 20


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def action_open_ai_conversation(self, force_new=False):
        """Open (or create) the AI conversation of the user about the record.

        :param force_new: start a new conversation even if there are some
        :return: dict with the ``conversation_id`` for the chat widget.
        """
        self.ensure_one()
        # Everything is checked as the current user
        self.check_access("read")
        context = self.env["ai.conversation.context"]._get_for_record(self)
        if not context:
            raise UserError(
                self.env._("There is no AI conversation configured for this record.")
            )
        Conversation = self.env["ai.conversation"]
        conversation = Conversation
        if not force_new:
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

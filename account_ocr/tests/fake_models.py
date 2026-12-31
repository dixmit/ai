# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

# The fake provider is a second extension of ai.connection, for the tests only.
# pylint: disable=consider-merging-classes-inherited
from typing import ClassVar

from odoo import fields, models

from odoo.addons.ai_connection.client import AiConnectionClient


class FakeClient(AiConnectionClient):
    """Answers with the tool calls of ``script``, one per turn."""

    script: ClassVar[list] = []
    messages: ClassVar[list] = []

    def __init__(self, tools):
        super().__init__()
        self.turn = 0

    def handle_message(self, messages, **kwargs):
        type(self).messages = list(messages)
        response = {"message": {"role": "assistant", "content": "Total: 121"}}
        if self.turn < len(self.script):
            step = self.script[self.turn]
            if isinstance(step, Exception):
                raise step
            name, arguments = step
            response["tool_calls"] = [{"name": name, "arguments": arguments}]
        self.turn += 1
        return response


class AiConnection(models.Model):
    _inherit = "ai.connection"

    kind = fields.Selection(
        selection_add=[("ocr_fake", "Fake")], ondelete={"ocr_fake": "cascade"}
    )

    def _get_client_ocr_fake(self, tools):
        return FakeClient(tools)

# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class ToolLog:
    """The tool calls of one run. A plain object, so that it can travel in the
    context, which has to be hashable."""

    def __init__(self):
        self.calls = []


class AiConnection(models.Model):
    _inherit = "ai.connection"

    def _process_tool_call(self, tool, tool_call, record):
        log = self.env.context.get("account_ocr_log")
        if not isinstance(log, ToolLog):
            return super()._process_tool_call(tool, tool_call, record)
        try:
            result = super()._process_tool_call(tool, tool_call, record)
        except Exception as e:
            log.calls.append((tool_call["name"], str(e)))
            raise
        log.calls.append((tool_call["name"], None))
        return result

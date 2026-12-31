# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.exceptions import AccessError


class AiTool(models.Model):
    _inherit = "ai.tool"

    def _ai_function_enabled(self, method):
        # account only has an empty hook for the orders: without purchase there is
        # nothing to match.
        if method == "_ai_ocr_match_purchase_orders":
            return "purchase.order" in self.env
        return super()._ai_function_enabled(method)

    def _execute_tool(self, *args, record=None, **kwargs):
        self._check_account_ocr_record(kwargs.get("record_id"))
        return super()._execute_tool(*args, record=record, **kwargs)

    def _check_account_ocr_record(self, record_id):
        """Keep the form tools on the bill that is being read.

        The AI chooses ``record_id`` after reading a file written by a third party,
        which can carry instructions for it (prompt injection), for example "change
        the lines of bill 1234". Nothing else stops that: the domain of the tool
        accepts any draft vendor bill, the AI user must be able to edit bills, and
        the instructions of the prompt are only a request to the model.

        While a bill is read, ``account_ocr_move_id`` in the context holds its id,
        and every function of a form tool on ``account.move`` must get it:

        * another id is refused;
        * no id is refused too, as the fill would then create a new entry;
        * ``_find`` may come without id, as it only searches and saves nothing.

        Without that context key, the tools work as usual.

        Not covered: the other tools (generic ones like ``update_records``, or those
        on other models), and wrong data that the file gives about its own bill.

        :raises AccessError: told to the AI as the result of its call, so that it
            can call again with the right id.
        """
        move_id = self.env.context.get("account_ocr_move_id")
        if not move_id:
            return
        # sudo to read the settings of the tool only.
        tool = self.sudo()
        if (
            tool.orm_operation != "form"
            or tool.orm_model_id.model != "account.move"
            or record_id == move_id
        ):
            return
        if record_id is None and self._ai_call_name().endswith("_find"):
            return
        raise AccessError(
            self.env._("Only the bill with id %s can be used: pass it.", move_id)
        )

# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import io

from reportlab.pdfgen import canvas

from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestAttachments(AccountTestInvoicingCommon):
    def test_get_invoice_attachments(self):
        bill = self.env["account.move"].create({"move_type": "in_invoice"})
        other = self.env["account.move"].create({"move_type": "in_invoice"})
        pdf = io.BytesIO()
        document = canvas.Canvas(pdf)
        document.drawString(100, 700, "Total 42 EUR")
        document.save()
        self.env["ir.attachment"].create(
            {
                "name": "a.pdf",
                "raw": pdf.getvalue(),
                "res_model": "account.move",
                "res_id": bill.id,
            }
        )
        tool = self.env.ref("account_ocr.ai_tool_get_invoice_attachments")
        # Someone without access to the bills gets nothing.
        employee = new_test_user(self.env, login="ocr_employee")
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            tool.with_user(employee)._execute_tool(invoice_id=bill.id)
        biller = new_test_user(
            self.env,
            login="ocr_biller",
            groups="base.group_user,account.group_account_invoice",
        )
        tool = tool.with_user(biller)
        result = tool._execute_tool(invoice_id=bill.id)
        self.assertEqual(result["attachments"][0]["text"], "Total 42 EUR")
        with self.assertRaises(UserError):
            tool._execute_tool(invoice_id=0)
        # While a bill is read, only that one.
        reading = tool.with_context(account_ocr_move_id=bill.id)
        self.assertEqual(len(reading._execute_tool()["attachments"]), 1)
        with self.assertRaises(UserError):
            reading._execute_tool(invoice_id=other.id)

# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest import SkipTest

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import AccountOcrCommon
from .fake_models import FakeClient


@tagged("post_install", "-at_install")
class TestPurchaseOrders(AccountOcrCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if "purchase.order" not in cls.env:
            raise SkipTest("purchase is not installed")
        cls.journal.ai_ocr_tool_ids += cls.env.ref(
            "account_ocr.ai_tool_match_purchase_orders"
        )

    def _order(self, partner):
        order = self.env["purchase.order"].create(
            {
                "partner_id": partner.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product_a.id,
                            "product_qty": 2,
                            "price_unit": 50,
                        }
                    )
                ],
            }
        )
        order.button_confirm()
        return order

    def _read(self, order, amount_total):
        bill = self._upload()
        FakeClient.script = [
            self._fill(bill, partner_id=self.partner_a.id),
            (
                "match_purchase_orders",
                {"po_references": [order.name], "amount_total": amount_total},
            ),
        ]
        self._run_cron()
        return bill

    def test_bill_is_matched(self):
        order = self._order(self.partner_a)
        bill = self._read(order, order.amount_total)
        self.assertEqual(
            bill.invoice_line_ids.purchase_line_id,
            order.order_line,
            self._last_note(bill),
        )
        self.assertIn(order.name, self._last_note(bill))
        self.assertIn("Purchase orders:", FakeClient.messages[0]["content"])

    def test_order_of_another_vendor(self):
        order = self._order(self.partner_b)
        bill = self._read(order, order.amount_total)
        self.assertFalse(bill.invoice_line_ids.purchase_line_id)
        self.assertEqual(bill.partner_id, self.partner_a)

    def test_outside_a_reading(self):
        order = self._order(self.partner_a)
        bill = self.env["account.move"].create(
            {"move_type": "in_invoice", "partner_id": self.partner_a.id}
        )
        tool = self.env.ref("account_ocr.ai_tool_match_purchase_orders")
        employee = new_test_user(self.env, login="ocr_employee")
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            tool.with_user(employee)._execute_tool(invoice_id=bill.id)
        result = tool.with_user(self.ai_user)._execute_tool(
            invoice_id=bill.id,
            po_references=[order.name],
            amount_total=order.amount_total,
        )
        self.assertEqual(result["purchase_orders"], [order.name])

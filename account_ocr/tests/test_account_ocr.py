# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged

from odoo.addons.account_ocr.models.ai_connection import ToolLog

from .common import PDF, AccountOcrCommon
from .fake_models import FakeClient


@tagged("post_install", "-at_install")
class TestAccountOcr(AccountOcrCommon):
    def test_upload_is_read_by_the_cron(self):
        bill = self._upload()
        self.assertEqual(bill.ai_ocr_state, "pending")
        self.assertFalse(bill.invoice_line_ids)
        FakeClient.script = [self._fill(bill, **self._bill_values())]
        self._run_cron()
        self.assertEqual(bill.ai_ocr_state, "done", self._last_note(bill))
        self.assertEqual(bill.state, "draft")
        self.assertEqual(bill.partner_id, self.partner_a)
        self.assertEqual(bill.ref, "F-1")
        self.assertEqual(bill.invoice_line_ids.mapped("name"), ["Paper"])
        note = self._last_note(bill)
        self.assertIn("F-1", note)
        self.assertIn("Paper", note)
        self.assertIn("ocr_vendor_bill_fill", note)
        self.assertIn("Total: 121", note)
        self.assertIn("Use the office account.", FakeClient.messages[0]["content"])
        self.assertEqual(FakeClient.messages[1]["files"][0]["name"], "bill.pdf")

    def test_image_is_read(self):
        bill = self._upload("bill.png", b"\x89PNG\r\n\x1a\n", "image/png")
        self.assertEqual(bill.ai_ocr_state, "pending")

    def _post_on_empty_bill(self, message_type, **context):
        bill = self.env["account.move"].create(
            {"move_type": "in_invoice", "journal_id": self.journal.id}
        )
        bill.with_context(**context).message_post(
            message_type=message_type, attachments=[("bill.pdf", PDF)]
        )
        return bill

    def test_email_is_queued(self):
        bill = self._post_on_empty_bill("email", from_alias=True)
        self.assertEqual(bill.ai_ocr_state, "pending")
        self.assertEqual(bill.ai_ocr_attachment_id.name, "bill.pdf")

    def test_file_on_empty_bill_is_queued(self):
        bill = self._post_on_empty_bill("comment")
        self.assertEqual(bill.ai_ocr_state, "pending")

    def test_journal_without_connection(self):
        self.journal.ai_ocr_connection_id = False
        bill = self._upload()
        self.assertFalse(bill.ai_ocr_state)

    def test_other_files_are_not_queued(self):
        bill = self._upload("bill.xml", b"<Invoice/>", "application/xml")
        self.assertFalse(bill.ai_ocr_state)

    def _create_vendor(self, name):
        return ("create_vendor", {"name": name, "country_code": "es", "city": "Vic"})

    def _with_vendor_tool(self):
        self.journal.ai_ocr_tool_ids += self.env.ref(
            "account_ocr.ai_tool_create_vendor"
        )
        return self._upload()

    def test_new_vendor(self):
        bill = self._with_vendor_tool()
        FakeClient.script = [
            self._create_vendor("Zyx Cardboard SL"),
            self._create_vendor("Another Vendor SL"),
        ]
        self._run_cron()
        vendor = bill.ai_ocr_partner_id
        self.assertEqual(vendor.name, "Zyx Cardboard SL")
        self.assertEqual(vendor.country_id.code, "ES")
        self.assertEqual(vendor.supplier_rank, 1)
        self.assertFalse(
            self.env["res.partner"].search([("name", "=", "Another Vendor SL")])
        )

    def test_existing_vendor_is_not_duplicated(self):
        self.env["res.partner"].create({"name": "Zyx Cardboard SL"})
        bill = self._with_vendor_tool()
        FakeClient.script = [self._create_vendor("Zyx Cardboard SL")]
        self._run_cron()
        self.assertFalse(bill.ai_ocr_partner_id)
        self.assertEqual(
            self.env["res.partner"].search_count([("name", "=", "Zyx Cardboard SL")]),
            1,
        )

    def test_vendor_needs_rights(self):
        self.ai_user.group_ids -= self.env.ref("base.group_partner_manager")
        bill = self._with_vendor_tool()
        FakeClient.script = [self._create_vendor("Zyx Cardboard SL")]
        self._run_cron()
        self.assertFalse(bill.ai_ocr_partner_id)

    def test_failure(self):
        bill = self._upload()
        FakeClient.script = [
            self._fill(bill, **self._bill_values()),
            ValueError("Provider down"),
        ]
        self._run_cron()
        self.assertEqual(bill.ai_ocr_state, "failed")
        self.assertFalse(bill.invoice_line_ids)
        self.assertFalse(bill.ref)
        self.assertIn("Provider down", self._last_note(bill))

    def test_nothing_filled(self):
        bill = self._upload()
        self._run_cron()
        self.assertEqual(bill.ai_ocr_state, "failed")

    def test_lines_added_in_the_meantime(self):
        bill = self._upload()
        bill.invoice_line_ids = [Command.create({"name": "Manual", "price_unit": 1})]
        self._run_cron()
        self.assertFalse(bill.ai_ocr_state)
        self.assertFalse(FakeClient.messages)

    def test_other_bill_is_out_of_reach(self):
        other = self.env["account.move"].create({"move_type": "in_invoice"})
        bill = self._upload()
        FakeClient.script = [self._fill(other, ref="HACK")]
        self._run_cron()
        self.assertFalse(other.ref)
        self.assertIn("Only the bill with id", self._last_note(bill))

    def test_rights_of_the_ai_user(self):
        self.ai_user.group_ids = [Command.set(self.env.ref("base.group_user").ids)]
        bill = self._upload()
        FakeClient.script = [self._fill(bill, **self._bill_values())]
        self._run_cron()
        self.assertEqual(bill.ai_ocr_state, "failed")
        self.assertFalse(bill.invoice_line_ids)

    def test_button(self):
        bill = self._upload()
        self._run_cron()
        bill.action_ai_ocr()
        self.assertEqual(bill.ai_ocr_state, "pending")
        self.assertTrue(bill.ai_ocr_forced)

    def test_only_administrators_choose_the_user(self):
        manager = new_test_user(
            self.env,
            login="ai_ocr_manager",
            groups="base.group_user,account.group_account_manager",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        journal = self.journal.with_user(manager)
        with self.assertRaises(AccessError):
            journal.write({"ai_ocr_user_id": manager.id})
        with self.assertRaises(AccessError):
            journal.write({"ai_ocr_tool_ids": [Command.clear()]})
        journal.write({"ai_ocr_system_prompt": "Be careful."})

    def test_file_of_another_record_is_not_read(self):
        bill = self._upload()
        other = self.env["ir.attachment"].create(
            {"name": "secret.pdf", "raw": PDF, "res_model": "res.partner"}
        )
        bill.ai_ocr_attachment_id = other
        self._run_cron()
        self.assertEqual(bill.ai_ocr_state, "failed")
        self.assertFalse(FakeClient.messages)

    def test_summary_is_plain_text(self):
        bill = self._upload()
        html = '<div style="background-image:url(https://example.com/x)">x</div>'
        log = ToolLog()
        result = {
            "content": html,
            "iterations": 1,
            "prompt_tokens": 0,
            "completion_tokens": 0,
        }
        body = bill._ai_ocr_result_body(result, log)
        self.assertNotIn("<div", body)
        self.assertIn("&lt;div", body)

    def test_administrator_cannot_be_the_ai_user(self):
        with self.assertRaises(ValidationError):
            self.journal.ai_ocr_user_id = self.env.ref("base.user_admin")

    def test_ai_user_promoted_to_administrator(self):
        bill = self._upload()
        self.ai_user.group_ids += self.env.ref("base.group_system")
        self._run_cron()
        self.assertEqual(bill.ai_ocr_state, "failed")
        self.assertFalse(FakeClient.messages)

    def test_accounting_manager_can_copy_the_journal(self):
        manager = new_test_user(
            self.env,
            login="ai_ocr_copier",
            groups="base.group_user,account.group_account_manager",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        copy = self.journal.with_user(manager).copy()
        self.assertFalse(copy.ai_ocr_connection_id)

    def test_user_is_required(self):
        with self.assertRaises(ValidationError):
            self.journal.ai_ocr_user_id = False

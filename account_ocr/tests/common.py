# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo import Command
from odoo.orm.model_classes import add_to_registry
from odoo.tests import new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from .fake_models import AiConnection, FakeClient

PDF = b"%PDF-1.4 fake bill"


class AccountOcrCommon(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        orig_bases = cls.registry[AiConnection._name]._base_classes__
        add_to_registry(cls.registry, AiConnection)
        cls.registry._setup_models__(cls.env.cr, [AiConnection._name])
        cls.registry.init_models(
            cls.env.cr, [AiConnection._name], {"models_to_check": True}
        )

        def cleanup_registry():
            model_cls = cls.registry[AiConnection._name]
            model_cls._base_classes__ = orig_bases
            model_cls._setup_done__ = False
            cls.registry._setup_models__(cls.env.cr, [AiConnection._name])

        cls.addClassCleanup(cleanup_registry)
        cls.company = cls.company_data["company"]
        cls.ai_user = new_test_user(
            cls.env,
            login="ai_ocr_user",
            groups="base.group_user,account.group_account_invoice,"
            "base.group_partner_manager",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.connection = cls.env["ai.connection"].create(
            {"name": "Fake", "kind": "ocr_fake"}
        )
        cls.tool = cls.env.ref("account_ocr.ai_tool_vendor_bill")
        cls.journal = cls.company_data["default_journal_purchase"]
        cls.journal.write(
            {
                "ai_ocr_connection_id": cls.connection.id,
                "ai_ocr_user_id": cls.ai_user.id,
                "ai_ocr_tool_ids": [Command.set(cls.tool.ids)],
                "ai_ocr_system_prompt": "Use the office account.",
            }
        )

    def setUp(self):
        super().setUp()
        FakeClient.script = []
        FakeClient.messages = []

    def _upload(self, name="bill.pdf", raw=PDF, mimetype="application/pdf"):
        attachment = self.env["ir.attachment"].create(
            {"name": name, "raw": raw, "mimetype": mimetype}
        )
        # The context the upload of the web client sends.
        journal = self.journal.with_context(default_move_type="in_invoice")
        return journal._create_document_from_attachment(attachment.ids)

    def _fill(self, bill, **values):
        return (
            "ocr_vendor_bill_fill",
            {"record_id": bill.id, "values": values, "save": True},
        )

    def _bill_values(self):
        return {
            "partner_id": self.partner_a.id,
            "ref": "F-1",
            "invoice_date": "2026-01-15",
            "invoice_line_ids": [
                {"add": {"name": "Paper", "quantity": 2, "price_unit": 50}}
            ],
        }

    def _run_cron(self):
        # Tests cannot commit.
        with patch.object(self.registry["ir.cron"], "_commit_progress", return_value=1):
            self.env["account.move"]._cron_ai_ocr()

    def _last_note(self, bill):
        return bill.message_ids.sorted("id")[-1].body

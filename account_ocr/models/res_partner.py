# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.exceptions import UserError

from odoo.addons.ai_tool.tools import aitool

TEXT = {"type": "string"}


class ResPartner(models.Model):
    _inherit = "res.partner"

    @aitool(
        input_schema={
            "name": {"type": "string", "description": "Legal name of the vendor."},
            "vat": {"type": "string", "description": "Tax id, as written."},
            "country_code": {"type": "string", "description": "ISO code, e.g. ES."},
            "street": TEXT,
            "city": TEXT,
            "zip": TEXT,
            "email": TEXT,
            "phone": TEXT,
        },
        required_inputs=["name"],
        output_schema={
            "id": {"type": "integer"},
            "name": {"type": "string"},
            "created": {"type": "boolean"},
        },
        need="write",
    )
    def _ai_ocr_create_vendor(self, name=None, vat=None, country_code=None, **kwargs):
        """Create the vendor of the bill being read, unless it already exists.

        It is narrower than a generic tool that creates contacts, as the data comes
        from a file of a third party: it only works for a bill without vendor, it
        creates one at most and it never stores bank accounts, which is what a fake
        bill would want to plant.
        """
        move_id = self.env.context.get("account_ocr_move_id")
        bill = self.env["account.move"].browse(move_id or []).exists()
        if not bill:
            raise UserError(self.env._("Vendors are only created to read a bill."))
        if bill.partner_id:
            raise UserError(self.env._("The bill already has a vendor."))
        name = (name or "").strip()
        if not name:
            raise UserError(self.env._("The vendor needs a name."))
        partner = self._retrieve_partner(name=name, vat=vat, company=bill.company_id)
        if partner:
            if partner.commercial_partner_id == bill.company_id.partner_id:
                raise UserError(
                    self.env._(
                        "That is the company that receives the bill, not the vendor."
                    )
                )
            return {"id": partner.id, "name": partner.display_name, "created": False}
        if bill.ai_ocr_partner_id:
            raise UserError(self.env._("A vendor was already created for this bill."))
        values = {
            key: kwargs[key]
            for key in ("street", "city", "zip", "email", "phone")
            if kwargs.get(key)
        }
        if country_code:
            country = self.env["res.country"].search(
                [("code", "=", country_code.upper())], limit=1
            )
            values["country_id"] = country.id
        partner = self.create(
            {
                **values,
                "name": name,
                "vat": vat or False,
                "is_company": True,
                "supplier_rank": 1,
            }
        )
        partner._message_log(
            body=self.env._("Created by AI from the bill with id %s.", bill.id)
        )
        bill.ai_ocr_partner_id = partner
        return {"id": partner.id, "name": partner.display_name, "created": True}

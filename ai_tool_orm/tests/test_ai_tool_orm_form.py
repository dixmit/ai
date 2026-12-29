# Copyright 2026 Dixmit
# Copyright 2026 ForgeFlow
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user

MODEL = "res.partner.category"


# Not at install: a view without an xml id does not extend another until then.
@tagged("post_install", "-at_install")
class TestAiToolOrmForm(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.admin = cls.env.ref("base.user_admin")
        cls.manager = new_test_user(
            cls.env, login="form_manager", groups="base.group_partner_manager"
        )
        cls.plain = new_test_user(cls.env, login="form_plain", groups="base.group_user")
        cls.parent = cls.env[MODEL].create({"name": "Form Parent"})
        # A screen that hides the parent until it has a name, and locks it for one.
        cls.env["ir.ui.view"].create(
            {
                "name": "ai_tool_orm_form test",
                "model": MODEL,
                "inherit_id": cls.env.ref("base.view_partner_category_form").id,
                "mode": "extension",
                "arch": """
                <xpath expr="//field[@name='parent_id']" position="attributes">
                    <attribute name="invisible">not name</attribute>
                    <attribute name="readonly">name == 'Locked'</attribute>
                </xpath>""",
            }
        )

    def call(self, name, user=None, **arguments):
        tool = self.env.ref(f"ai_tool_orm.ai_tool_{name}")
        result = tool.with_user(user or self.admin)._execute_tool(**arguments)
        # What the tools answer must go through JSON.
        json.dumps(result)
        return result

    def restrict(self, level, field=None, model=MODEL):
        values = {"model_id": self.env["ir.model"]._get(model).id, "level": level}
        if field:
            values["field_id"] = self.env["ir.model.fields"]._get(model, field).id
        return self.env["ai.tool.orm.restriction"].create(values)

    @staticmethod
    def names(result):
        return {entry["name"]: entry for entry in result["fields"]}

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------

    def test_read_new_form(self):
        result = self.call("read_form", model=MODEL)
        self.assertIsNone(result["id"])
        fields = self.names(result)
        self.assertTrue(fields["name"]["required"])
        self.assertIs(fields["active"]["value"], True)
        # The parent is hidden while there is no name.
        self.assertNotIn("parent_id", fields)

    def test_read_form_of_record(self):
        record = self.env[MODEL].create(
            {"name": "Form Child", "parent_id": self.parent.id}
        )
        result = self.call("read_form", model=MODEL, record_id=record.id)
        fields = self.names(result)
        self.assertEqual(result["id"], record.id)
        self.assertEqual(fields["name"]["value"], "Form Child")
        self.assertEqual(
            fields["parent_id"]["value"],
            {"id": self.parent.id, "name": self.parent.display_name},
        )
        self.assertNotIn("locked", fields["parent_id"])

    def test_read_form_shows_what_the_screen_locks(self):
        record = self.env[MODEL].create({"name": "Locked"})
        fields = self.names(self.call("read_form", model=MODEL, record_id=record.id))
        self.assertTrue(fields["parent_id"]["locked"])

    def test_read_form_hides_restricted_fields(self):
        self.restrict("none", "color")
        fields = self.names(self.call("read_form", model=MODEL))
        self.assertNotIn("color", fields)

    def test_read_form_of_hidden_model(self):
        self.restrict("none")
        with self.assertRaises(UserError):
            self.call("read_form", model=MODEL)

    # ------------------------------------------------------------------
    # Filling
    # ------------------------------------------------------------------

    def test_fill_shows_and_does_not_save(self):
        count = self.env[MODEL].search_count([])
        result = self.call("fill_form", model=MODEL, values={"name": "Form Draft"})
        self.assertFalse(result["saved"])
        self.assertEqual(self.env[MODEL].search_count([]), count)

    def test_fill_and_save_new(self):
        result = self.call(
            "fill_form",
            self.manager,
            model=MODEL,
            values={"name": "Form New", "parent_id": self.parent.id, "color": 3},
            save=True,
        )
        self.assertTrue(result["saved"])
        record = self.env[MODEL].browse(result["record"]["id"])
        self.assertEqual(record.name, "Form New")
        self.assertEqual(record.parent_id, self.parent)
        self.assertEqual(record.color, 3)

    def test_fill_and_save_existing(self):
        record = self.env[MODEL].create({"name": "Form Old"})
        result = self.call(
            "fill_form",
            self.manager,
            model=MODEL,
            record_id=record.id,
            values={"name": "New"},
        )
        self.assertEqual(record.name, "Form Old")
        self.call(
            "fill_form",
            self.manager,
            model=MODEL,
            record_id=record.id,
            values={"name": "Form Newer"},
            save=True,
        )
        record.invalidate_recordset()
        self.assertEqual(record.name, "Form Newer")
        self.assertEqual(self.names(result)["name"]["value"], "New")

    def test_fill_opens_what_a_value_unlocks(self):
        result = self.call("fill_form", model=MODEL, values={"name": "Form Open"})
        self.assertIn("parent_id", self.names(result))
        result = self.call(
            "fill_form",
            model=MODEL,
            values={"name": "Form Open", "parent_id": self.parent.id},
        )
        self.assertEqual(self.names(result)["parent_id"]["value"]["id"], self.parent.id)

    def test_fill_hides_what_a_value_closes(self):
        record = self.env[MODEL].create({"name": "Form Closes"})
        result = self.call(
            "fill_form", model=MODEL, record_id=record.id, values={"name": ""}
        )
        self.assertNotIn("parent_id", self.names(result))

    def test_fill_applies_the_onchanges_of_the_screen(self):
        # Being a company hides the company a contact works for.
        form = self.call("read_form", model="res.partner")
        self.assertIn("parent_id", self.names(form))
        result = self.call(
            "fill_form", model="res.partner", values={"company_type": "company"}
        )
        self.assertNotIn("parent_id", self.names(result))
        self.assertEqual(self.names(result)["company_type"]["value"], "company")

    def test_fill_refuses_a_hidden_field(self):
        with self.assertRaisesRegex(UserError, "parent_id"):
            self.call("fill_form", model=MODEL, values={"parent_id": self.parent.id})

    def test_fill_refuses_a_locked_field(self):
        with self.assertRaisesRegex(UserError, "parent_id"):
            self.call(
                "fill_form",
                model=MODEL,
                values={"name": "Locked", "parent_id": self.parent.id},
            )

    def test_fill_order_matters(self):
        with self.assertRaises(UserError):
            self.call(
                "fill_form",
                model=MODEL,
                values={"parent_id": self.parent.id, "name": "Form Order"},
            )

    def test_fill_refuses_unknown_field_and_bad_value(self):
        with self.assertRaises(UserError):
            self.call("fill_form", model=MODEL, values={"nope": 1})
        with self.assertRaises(UserError):
            self.call("fill_form", model=MODEL, values={"name": 3})
        with self.assertRaises(UserError):
            self.call(
                "fill_form", model=MODEL, values={"name": "Form Bad", "parent_id": -1}
            )

    def test_save_needs_what_the_screen_asks(self):
        count = self.env[MODEL].search_count([])
        with self.assertRaisesRegex(UserError, "name"):
            self.call("fill_form", model=MODEL, values={"color": 1}, save=True)
        self.assertEqual(self.env[MODEL].search_count([]), count)

    def test_fill_needs_the_rights_of_the_person(self):
        with self.assertRaises(AccessError):
            self.call("fill_form", self.plain, model=MODEL, values={"name": "No"})
        record = self.env[MODEL].create({"name": "Form Rights"})
        with self.assertRaises(AccessError):
            self.call(
                "fill_form",
                self.plain,
                model=MODEL,
                record_id=record.id,
                values={"name": "No"},
            )

    # ------------------------------------------------------------------
    # Restrictions
    # ------------------------------------------------------------------

    def test_fill_refuses_a_restricted_field(self):
        self.restrict("read", "color")
        with self.assertRaisesRegex(UserError, "color"):
            self.call("fill_form", model=MODEL, values={"color": 2})

    def test_fill_refuses_a_read_only_model(self):
        self.restrict("read")
        with self.assertRaises(UserError):
            self.call("fill_form", model=MODEL, values={"name": "No"})

    def test_save_leaves_restricted_fields_to_the_model(self):
        self.restrict("read", "parent_id")
        result = self.call(
            "fill_form", model=MODEL, values={"name": "Form Restricted"}, save=True
        )
        self.assertTrue(result["saved"])
        self.assertEqual(result["not_written"], ["parent_id"])
        record = self.env[MODEL].browse(result["record"]["id"])
        self.assertFalse(record.parent_id)

    def test_relation_to_hidden_model_is_refused(self):
        self.restrict("none")
        with self.assertRaises(UserError):
            self.call(
                "fill_form",
                model="res.partner",
                values={"category_id": [self.parent.id]},
            )

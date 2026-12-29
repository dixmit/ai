# Copyright 2026 Dixmit
# Copyright 2026 ForgeFlow
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user

MODEL = "res.partner"


# Not at install: a view without an xml id does not extend another until then.
@tagged("post_install", "-at_install")
class TestAiToolOrmMethod(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.admin = cls.env.ref("base.user_admin")
        cls.manager = new_test_user(
            cls.env,
            login="method_manager",
            groups="base.group_user,base.group_partner_manager",
        )
        cls.plain = new_test_user(
            cls.env, login="method_plain", groups="base.group_user"
        )
        # A button that the screen shows only for a contact of a company.
        cls.env["ir.ui.view"].create(
            {
                "name": "ai_tool_orm method test",
                "model": MODEL,
                "inherit_id": cls.env.ref("base.view_partner_form").id,
                "mode": "extension",
                "arch": """
                <xpath expr="//sheet" position="before">
                    <header>
                        <button
                            name="open_commercial_entity"
                            type="object"
                            invisible="not parent_id"
                        />
                    </header>
                </xpath>""",
            }
        )
        cls.company = cls.env[MODEL].create({"name": "Method Company"})
        cls.alone = cls.env[MODEL].create({"name": "Method Alone"})
        cls.contact = cls.env[MODEL].create(
            {"name": "Method Contact", "parent_id": cls.company.id}
        )

    def make(self, method="open_commercial_entity", **values):
        values.setdefault("name", "cfg_method")
        values.setdefault("description", "Run a method for the tests")
        return self.env["ai.tool"].create(
            {
                "orm_operation": "method",
                "orm_model_id": self.env["ir.model"]._get(MODEL).id,
                "orm_method": method,
                **values,
            }
        )

    def call_tool(self, tool, user=None, **arguments):
        result = tool.with_user(user or self.admin)._execute_tool(**arguments)
        json.dumps(result)
        return result

    def test_the_method_is_run_on_the_records(self):
        tool = self.make()
        self.assertEqual(tool.function_name, "_ai_orm_cfg_method")
        result = self.call_tool(tool, self.manager, ids=[self.contact.id])
        self.assertEqual(
            result["ran"],
            [{"id": self.contact.id, "name": "Method Company, Method Contact"}],
        )

    def test_a_window_is_told_not_done(self):
        result = self.call_tool(self.make(), self.manager, ids=[self.contact.id])
        self.assertEqual(result["opens"], ["res.partner"])

    def test_the_schema_only_asks_for_ids(self):
        schema = self.make()._get_tool_definition()["inputSchema"]
        self.assertEqual(list(schema["properties"]), ["ids"])
        self.assertEqual(schema["required"], ["ids"])

    def test_the_ai_cannot_choose_the_method(self):
        tool = self.make()
        self.call_tool(tool, self.manager, ids=[self.contact.id], method="unlink")
        # What ran is the method of the tool, not the one asked for.
        self.assertTrue(self.contact.exists())

    def test_the_screen_hides_the_button(self):
        with self.assertRaisesRegex(UserError, "button"):
            self.call_tool(self.make(), self.manager, ids=[self.alone.id])

    def test_one_hidden_record_stops_all(self):
        with self.assertRaisesRegex(UserError, "button"):
            self.call_tool(
                self.make(), self.manager, ids=[self.contact.id, self.alone.id]
            )

    def test_a_method_that_is_not_a_button_runs(self):
        tool = self.make("address_get")
        result = self.call_tool(tool, self.manager, ids=[self.alone.id])
        self.assertEqual(result["ran"][0]["id"], self.alone.id)

    def test_base_domain_limits_the_records(self):
        tool = self.make(orm_domain="[('parent_id', '=', False)]")
        with self.assertRaisesRegex(UserError, "no records"):
            self.call_tool(tool, self.manager, ids=[self.contact.id])

    def test_the_rights_of_the_person_apply(self):
        with self.assertRaises(AccessError):
            self.call_tool(self.make(), self.plain, ids=[self.contact.id])

    def test_the_restrictions_apply(self):
        self.env["ai.tool.orm.restriction"].create(
            {"model_id": self.env["ir.model"]._get(MODEL).id, "level": "read"}
        )
        with self.assertRaises(UserError):
            self.call_tool(self.make(), self.manager, ids=[self.contact.id])

    def test_wrong_methods_are_refused(self):
        for method in (
            "write",
            "unlink",
            "action_archive",
            "_check_vat",
            "nothing_here",
            "name",
            "",
        ):
            with self.subTest(method=method), self.assertRaises(ValidationError):
                self.make(method)

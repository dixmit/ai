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


@tagged("post_install", "-at_install")
class TestAiToolOrmFormButtons(TestAiToolOrmMethod):
    """The form tools offer the buttons the screen shows, and press them."""

    def setUp(self):
        super().setUp()
        self.partner_form = self.make_form()

    def make_form(self, buttons=True, **values):
        fields = self.env["ir.model.fields"].search(
            [
                ("model_id.model", "=", MODEL),
                ("name", "in", ["name", "parent_id", "company_type"]),
            ]
        )
        return self.env["ai.tool"].create(
            {
                "name": "partner",
                "description": "The form of a partner.",
                "orm_operation": "form",
                "orm_model_id": self.env["ir.model"]._get(MODEL).id,
                "orm_field_ids": [(6, 0, fields.ids)],
                "orm_buttons": buttons,
                **values,
            }
        )

    def form(self, name, user=None, tool=None, **arguments):
        """``name`` is ``form_read``, ``form_fill`` or ``form_press``."""
        tool = tool or self.partner_form
        pick = tool._ai_pick(f"{tool.name}{name.removeprefix('form')}")
        result = pick.with_user(user or self.manager)._execute_tool(**arguments)
        json.dumps(result)
        return result

    def buttons(self, record):
        result = self.form("form_read", record_id=record.id)
        return [button["name"] for button in result["buttons"]]

    def test_the_form_tells_the_buttons_it_shows(self):
        self.assertIn("open_commercial_entity", self.buttons(self.contact))
        self.assertNotIn("open_commercial_entity", self.buttons(self.alone))

    def test_filling_tells_the_buttons_too(self):
        result = self.form(
            "form_fill",
            record_id=self.alone.id,
            values={"parent_id": self.company.id},
        )
        names = [button["name"] for button in result["buttons"]]
        self.assertIn("open_commercial_entity", names)

    def test_a_button_is_pressed(self):
        result = self.form(
            "form_press",
            record_id=self.contact.id,
            button="open_commercial_entity",
        )
        self.assertEqual(result["ran"][0]["id"], self.contact.id)
        self.assertEqual(result["opens"], ["res.partner"])

    def test_a_button_the_screen_hides_is_not_pressed(self):
        with self.assertRaisesRegex(UserError, "does not show"):
            self.form(
                "form_press",
                record_id=self.alone.id,
                button="open_commercial_entity",
            )

    def test_only_buttons_are_pressed(self):
        for method in ("unlink", "write", "address_get", "nothing_here", None):
            with self.subTest(method=method), self.assertRaises(UserError):
                self.form("form_press", record_id=self.contact.id, button=method)
        self.assertTrue(self.contact.exists())

    def test_the_rights_of_the_person_apply_to_pressing(self):
        with self.assertRaises(AccessError):
            self.form(
                "form_press",
                self.plain,
                record_id=self.contact.id,
                button="open_commercial_entity",
            )

    def test_the_restrictions_apply_to_pressing(self):
        self.env["ai.tool.orm.restriction"].create(
            {"model_id": self.env["ir.model"]._get(MODEL).id, "level": "read"}
        )
        with self.assertRaises(UserError):
            self.form(
                "form_press",
                record_id=self.contact.id,
                button="open_commercial_entity",
            )

    def test_without_the_option_there_are_no_buttons(self):
        tool = self.make_form(buttons=False, name="plain_partner")
        names = [d["name"] for d in tool._get_tool_definitions()]
        self.assertEqual(
            names,
            [
                "plain_partner_read",
                "plain_partner_fill",
                "plain_partner_find",
            ],
        )
        self.assertFalse(tool._ai_pick("plain_partner_press"))
        result = self.form("form_read", tool=tool, record_id=self.contact.id)
        self.assertNotIn("buttons", result)

    def test_with_the_option_the_press_function_is_given(self):
        names = [d["name"] for d in self.partner_form._get_tool_definitions()]
        self.assertEqual(
            names,
            [
                "partner_read",
                "partner_fill",
                "partner_find",
                "partner_press",
            ],
        )

    def test_pressing_needs_the_option_even_if_called_directly(self):
        tool = self.make_form(buttons=False, name="plain_partner")
        orm = self.env["ai.tool.orm"].with_user(self.manager)
        with self.assertRaises(UserError):
            orm._orm_form_press(
                tool._orm_scope(),
                MODEL,
                record_id=self.contact.id,
                button="open_commercial_entity",
            )

    def test_the_base_domain_limits_the_form(self):
        tool = self.make_form(
            name="domain_partner", orm_domain="[('parent_id', '=', False)]"
        )
        with self.assertRaisesRegex(UserError, "no records"):
            self.form("form_read", tool=tool, record_id=self.contact.id)
        with self.assertRaisesRegex(UserError, "no records"):
            self.form(
                "form_press",
                tool=tool,
                record_id=self.contact.id,
                button="open_commercial_entity",
            )

    def test_the_listed_fields_are_the_only_ones(self):
        result = self.form("form_read", record_id=self.contact.id)
        names = {entry["name"] for entry in result["fields"]}
        self.assertLessEqual(names, {"name", "parent_id", "company_type"})
        self.assertNotIn("email", names)
        with self.assertRaisesRegex(UserError, "email"):
            self.form("form_fill", values={"email": "a@example.com"})

    def test_public_methods_of_every_model_are_not_pressed(self):
        for button in ("unlink", "write", "_check_vat", "nothing_here", None):
            with self.subTest(button=button), self.assertRaises(UserError):
                self.form("form_press", record_id=self.contact.id, button=button)

    def test_a_form_without_fields_has_all_those_of_the_screen(self):
        tool = self.make_form(name="all_partner", orm_field_ids=False)
        result = self.form("form_read", tool=tool, record_id=self.contact.id)
        names = {entry["name"] for entry in result["fields"]}
        self.assertTrue({"name", "parent_id", "email"} <= names)

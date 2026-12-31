# Copyright 2026 Dixmit
# Copyright 2026 ForgeFlow
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import io
import json
from unittest.mock import patch

from reportlab.pdfgen import canvas

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user

from ..models.ai_tool import HIDDEN_TYPES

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
                <data>
                    <xpath expr="//field[@name='parent_id']" position="attributes">
                        <attribute name="invisible">not name</attribute>
                        <attribute name="readonly">name == 'Locked'</attribute>
                        <attribute name="domain">[('name', '!=', name)]</attribute>
                    </xpath>
                    <xpath expr="//sheet" position="inside">
                        <field name="child_ids" readonly="name == 'Locked'">
                            <list editable="bottom">
                                <field name="name" />
                                <field name="color" />
                                <field name="parent_id" />
                                <field name="parent_path" column_invisible="1" />
                                <button
                                    name="action_archive"
                                    type="object"
                                    invisible="parent_path == '5'"
                                />
                            </list>
                        </field>
                    </xpath>
                </data>""",
            }
        )

    def setUp(self):
        super().setUp()
        # Made now: a tool made inside an assertRaises is rolled back with it.
        self.tools = {model: self.tool(model) for model in (MODEL, "res.partner")}

    def tool(self, model, **values):
        """A form tool of the model with all its fields."""
        fields = self.env["ir.model.fields"].search(
            [
                ("model_id.model", "=", model),
                ("ttype", "not in", [t for t in HIDDEN_TYPES if t != "one2many"]),
            ]
        )
        return self.env["ai.tool"].create(
            {
                "name": f"form_{model.replace('.', '_')}",
                "description": "The form of the tests.",
                "orm_operation": "form",
                "orm_model_id": self.env["ir.model"]._get(model).id,
                "orm_field_ids": [(6, 0, fields.ids)],
                **values,
            }
        )

    def call(self, name, user=None, model=MODEL, **arguments):
        """``name`` is ``form_read`` or ``form_fill``: the function of the tool."""
        tool = self.tools[model]
        pick = tool._ai_pick(f"{tool.name}{name.removeprefix('form')}")
        result = pick.with_user(user or self.admin)._execute_tool(**arguments)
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
        result = self.call("form_read", model=MODEL)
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
        result = self.call("form_read", model=MODEL, record_id=record.id)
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
        fields = self.names(self.call("form_read", model=MODEL, record_id=record.id))
        self.assertTrue(fields["parent_id"]["locked"])

    def test_read_form_hides_restricted_fields(self):
        self.restrict("none", "color")
        fields = self.names(self.call("form_read", model=MODEL))
        self.assertNotIn("color", fields)

    def test_read_form_of_hidden_model(self):
        self.restrict("none")
        with self.assertRaises(UserError):
            self.call("form_read", model=MODEL)

    # ------------------------------------------------------------------
    # Filling
    # ------------------------------------------------------------------

    def test_fill_shows_and_does_not_save(self):
        count = self.env[MODEL].search_count([])
        result = self.call("form_fill", model=MODEL, values={"name": "Form Draft"})
        self.assertFalse(result["saved"])
        self.assertEqual(self.env[MODEL].search_count([]), count)

    def test_fill_and_save_new(self):
        result = self.call(
            "form_fill",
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
            "form_fill",
            self.manager,
            model=MODEL,
            record_id=record.id,
            values={"name": "New"},
        )
        self.assertEqual(record.name, "Form Old")
        self.call(
            "form_fill",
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
        result = self.call("form_fill", model=MODEL, values={"name": "Form Open"})
        self.assertIn("parent_id", self.names(result))
        result = self.call(
            "form_fill",
            model=MODEL,
            values={"name": "Form Open", "parent_id": self.parent.id},
        )
        self.assertEqual(self.names(result)["parent_id"]["value"]["id"], self.parent.id)

    def test_fill_hides_what_a_value_closes(self):
        record = self.env[MODEL].create({"name": "Form Closes"})
        result = self.call(
            "form_fill", model=MODEL, record_id=record.id, values={"name": ""}
        )
        self.assertNotIn("parent_id", self.names(result))

    def test_fill_applies_the_onchanges_of_the_screen(self):
        # Being a company hides the company a contact works for.
        form = self.call("form_read", model="res.partner")
        self.assertIn("parent_id", self.names(form))
        result = self.call(
            "form_fill", model="res.partner", values={"company_type": "company"}
        )
        self.assertNotIn("parent_id", self.names(result))
        self.assertEqual(self.names(result)["company_type"]["value"], "company")

    def test_fill_refuses_a_hidden_field(self):
        with self.assertRaisesRegex(UserError, "parent_id"):
            self.call("form_fill", model=MODEL, values={"parent_id": self.parent.id})

    def test_fill_refuses_a_locked_field(self):
        with self.assertRaisesRegex(UserError, "parent_id"):
            self.call(
                "form_fill",
                model=MODEL,
                values={"name": "Locked", "parent_id": self.parent.id},
            )

    def test_fill_order_matters(self):
        with self.assertRaises(UserError):
            self.call(
                "form_fill",
                model=MODEL,
                values={"parent_id": self.parent.id, "name": "Form Order"},
            )

    def test_fill_refuses_unknown_field_and_bad_value(self):
        with self.assertRaises(UserError):
            self.call("form_fill", model=MODEL, values={"nope": 1})
        with self.assertRaises(UserError):
            self.call("form_fill", model=MODEL, values={"name": 3})
        with self.assertRaises(UserError):
            self.call(
                "form_fill", model=MODEL, values={"name": "Form Bad", "parent_id": -1}
            )

    def test_save_needs_what_the_screen_asks(self):
        count = self.env[MODEL].search_count([])
        with self.assertRaisesRegex(UserError, "name"):
            self.call("form_fill", model=MODEL, values={"color": 1}, save=True)
        self.assertEqual(self.env[MODEL].search_count([]), count)

    def test_fill_needs_the_rights_of_the_person(self):
        with self.assertRaises(AccessError):
            self.call("form_fill", self.plain, model=MODEL, values={"name": "No"})
        record = self.env[MODEL].create({"name": "Form Rights"})
        with self.assertRaises(AccessError):
            self.call(
                "form_fill",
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
            self.call("form_fill", model=MODEL, values={"color": 2})

    def test_fill_refuses_a_read_only_model(self):
        self.restrict("read")
        with self.assertRaises(UserError):
            self.call("form_fill", model=MODEL, values={"name": "No"})

    def test_save_leaves_restricted_fields_to_the_model(self):
        self.restrict("read", "parent_id")
        result = self.call(
            "form_fill", model=MODEL, values={"name": "Form Restricted"}, save=True
        )
        self.assertTrue(result["saved"])
        self.assertEqual(result["not_written"], ["parent_id"])
        record = self.env[MODEL].browse(result["record"]["id"])
        self.assertFalse(record.parent_id)

    def test_relation_to_hidden_model_is_refused(self):
        self.restrict("none")
        with self.assertRaises(UserError):
            self.call(
                "form_fill",
                model="res.partner",
                values={"category_id": [self.parent.id]},
            )

    # ------------------------------------------------------------------
    # Lines
    # ------------------------------------------------------------------

    def lines(self, result, name="child_ids"):
        return self.names(result)[name]["lines"]

    def test_read_gives_the_lines_and_what_they_take(self):
        child = self.env[MODEL].create(
            {"name": "Form Child", "parent_id": self.parent.id}
        )
        result = self.call("form_read", record_id=self.parent.id)
        entry = self.names(result)["child_ids"]
        self.assertEqual(entry["type"], "one2many")
        self.assertNotIn("locked", entry)
        self.assertEqual(entry["lines"][0]["id"], child.id)
        self.assertEqual(entry["lines"][0]["values"]["name"], "Form Child")
        fields = {field["name"]: field for field in entry["line_fields"]}
        self.assertTrue(fields["name"]["required"])
        self.assertIn("color", fields)

    def test_lines_are_added_and_shown_before_saving(self):
        result = self.call(
            "form_fill",
            values={
                "name": "Form Lines",
                "child_ids": [
                    {"add": {"name": "One"}},
                    {"add": {"name": "Two", "color": 3}},
                ],
            },
        )
        self.assertFalse(result["saved"])
        lines = self.lines(result)
        self.assertEqual([line["values"]["name"] for line in lines], ["One", "Two"])
        self.assertEqual(lines[1]["values"]["color"], 3)
        self.assertEqual([line["id"] for line in lines], [None, None])
        self.assertFalse(self.env[MODEL].search([("name", "=", "One")]))

    def test_lines_are_saved(self):
        result = self.call(
            "form_fill",
            values={
                "name": "Form Saved Lines",
                "child_ids": [{"add": {"name": "One"}}, {"add": {"name": "Two"}}],
            },
            save=True,
        )
        record = self.env[MODEL].browse(result["record"]["id"])
        self.assertEqual(sorted(record.child_ids.mapped("name")), ["One", "Two"])

    def test_lines_are_changed_and_removed(self):
        record = self.env[MODEL].create({"name": "Form Change Lines"})
        keep = self.env[MODEL].create({"name": "Keep", "parent_id": record.id})
        gone = self.env[MODEL].create({"name": "Gone", "parent_id": record.id})
        self.call(
            "form_fill",
            record_id=record.id,
            values={
                "child_ids": [
                    {"edit": {"id": keep.id, "values": {"name": "Kept", "color": 5}}},
                    {"remove": gone.id},
                ]
            },
            save=True,
        )
        self.assertEqual(record.child_ids, keep)
        self.assertEqual((keep.name, keep.color), ("Kept", 5))
        self.assertFalse(gone.exists())

    def test_lines_obey_the_screen(self):
        # The screen locks its lines for this name.
        with self.assertRaisesRegex(UserError, "child_ids"):
            self.call(
                "form_fill",
                values={"name": "Locked", "child_ids": [{"add": {"name": "No"}}]},
            )
        result = self.call("form_read", record_id=self.parent.id)
        self.assertNotIn("locked", self.names(result)["child_ids"])

    def test_lines_obey_the_screen_on_their_fields(self):
        with self.assertRaises(UserError):
            self.call(
                "form_fill", values={"name": "X", "child_ids": [{"add": {"nope": 1}}]}
            )
        with self.assertRaisesRegex(UserError, "name"):
            # A line needs its name.
            self.call("form_fill", values={"name": "X", "child_ids": [{"add": {}}]})

    def test_wrong_operations_on_lines(self):
        wrong = [
            "add",
            [["add"]],
            [{"add": {}, "remove": 1}],
            [{"change": {}}],
            [{"edit": {"id": 0, "values": {"name": "No"}}}],
            [{"edit": {"values": {"name": "No"}}}],
            [{"remove": 999999}],
            [{"remove": True}],
        ]
        for lines in wrong:
            with self.subTest(lines=lines), self.assertRaises(UserError):
                self.call(
                    "form_fill",
                    record_id=self.parent.id,
                    values={"child_ids": lines},
                )

    def test_lines_obey_the_restrictions(self):
        self.restrict("read", "color")
        with self.assertRaisesRegex(UserError, "color"):
            self.call(
                "form_fill",
                values={"name": "X", "child_ids": [{"add": {"name": "A", "color": 2}}]},
            )

    def test_lines_of_a_model_that_cannot_be_written_are_refused(self):
        # The lines are of the same model here: a read-only model has no form to fill.
        self.restrict("read")
        with self.assertRaises(UserError):
            self.call(
                "form_fill", values={"name": "X", "child_ids": [{"add": {"name": "A"}}]}
            )

    def test_lines_the_screen_adds_by_itself_are_cleaned(self):
        restrictions = self.env["ai.tool.orm.restriction"]
        line = {"color": 4}
        cleaned = restrictions.env["ai.tool.orm"]._orm_form_commands(
            self.env[MODEL]._fields["child_ids"],
            [(0, "virtual_1", {**line, "name": "A", "child_ids": []})],
            dropped := [],
        )
        # What a line holds that is not a field the tools write is left out too.
        self.assertEqual(cleaned[0][2], {**line, "name": "A"})
        self.assertEqual(dropped, ["child_ids.child_ids"])
        dropped.clear()
        self.restrict("read", "color")
        cleaned = restrictions.env["ai.tool.orm"]._orm_form_commands(
            self.env[MODEL]._fields["child_ids"],
            [(0, "virtual_1", {**line, "name": "A"})],
            dropped,
        )
        self.assertEqual(cleaned[0][2], {"name": "A"})
        self.assertEqual(dropped, ["child_ids.color"])

    # ------------------------------------------------------------------
    # Size of the definitions: they are sent with every request
    # ------------------------------------------------------------------

    def test_definitions_do_not_repeat_themselves(self):
        tool = self.tools["res.partner"]
        definitions = {
            d["name"]: d["inputSchema"]["properties"]
            for d in tool._get_tool_definitions()
        }
        values = definitions[f"{tool.name}_fill"]["values"]["properties"]
        screen = self.env["ai.tool.orm"]._orm_screen_fields(self.env["res.partner"])
        self.assertFalse(set(values) - set(screen))
        info = self.env["res.partner"].fields_get(["tz"])["tz"]
        self.assertNotIn("enum", tool._orm_json_property(info))
        self.assertNotIn("NEVER invent", json.dumps(values))
        self.assertNotIn("properties", definitions[f"{tool.name}_find"]["values"])

    # ------------------------------------------------------------------
    # Looking for what a relation takes
    # ------------------------------------------------------------------

    def find(self, user=None, model=MODEL, **arguments):
        tool = self.tools[model]
        pick = tool._ai_pick(f"{tool.name}_find")
        result = pick.with_user(user or self.admin)._execute_tool(**arguments)
        json.dumps(result)
        return result

    def test_find_what_a_field_takes(self):
        result = self.find(field="parent_id", query="Form Par")
        self.assertIn(self.parent.id, [record["id"] for record in result["records"]])
        self.assertEqual(
            [record["name"] for record in result["records"] if record["name"]][0],
            self.parent.display_name,
        )

    def test_find_what_a_field_of_the_lines_takes(self):
        result = self.find(field="child_ids.parent_id", query="Form Parent")
        self.assertEqual(
            [record["id"] for record in result["records"]], [self.parent.id]
        )

    def test_find_many2many(self):
        category = self.env[MODEL].create({"name": "Form Tag"})
        result = self.find(model="res.partner", field="category_id", query="Form Tag")
        self.assertEqual([record["id"] for record in result["records"]], [category.id])

    def test_find_refuses_other_fields(self):
        for field in ("name", "unknown", "child_ids", None):
            with self.subTest(field=field), self.assertRaises(UserError):
                self.find(field=field, query="x")
        with self.assertRaises(UserError):
            self.find(field="parent_id", query=5)
        with self.assertRaises(UserError):
            self.find(field="parent_id", other=1)

    def test_find_obeys_the_restrictions(self):
        self.restrict("read", field="parent_id")
        with self.assertRaises(UserError):
            self.env["ai.tool.orm"]._orm_form_find(None, MODEL, field="parent_id")

    def test_find_refuses_a_hidden_model(self):
        self.restrict("none")
        orm = self.env["ai.tool.orm"]
        with self.assertRaises(UserError):
            orm._orm_form_find(None, "res.partner", field="category_id")

    def test_find_obeys_the_rules_of_the_person(self):
        with self.assertRaises(AccessError):
            self.find(user=self.plain, field="parent_id", query="Form Parent")

    def test_find_is_offered_only_if_there_is_something_to_find(self):
        names = [d["name"] for d in self.tools[MODEL]._get_tool_definitions()]
        self.assertIn(f"form_{MODEL.replace('.', '_')}_find", names)
        tool = self.tool(
            MODEL,
            name="form_names",
            orm_field_ids=[
                (6, 0, [self.env["ir.model.fields"]._get(MODEL, "name").id])
            ],
        )
        self.assertNotIn(
            "form_names_find", [d["name"] for d in tool._get_tool_definitions()]
        )

    def test_find_gives_the_records_the_view_allows(self):
        result = self.find(field="parent_id", query="Form Parent")
        self.assertEqual([r["id"] for r in result["records"]], [self.parent.id])
        # The domain of the view looks at the form: here, its name.
        result = self.find(
            field="parent_id", query="Form Parent", values={"name": "Form Parent"}
        )
        self.assertEqual(result["records"], [])
        self.assertNotIn("filtered", result)

    def test_find_gives_the_records_the_field_allows(self):
        # The domain of the field, as the view does not give another.
        country = self.env.ref("base.us")
        other = self.env.ref("base.be")
        state = self.env["res.country.state"].create(
            {"name": "Form State", "code": "FS", "country_id": country.id}
        )
        for value, expected in ((country, [state.id]), (other, [])):
            result = self.find(
                model="res.partner",
                field="state_id",
                query="Form State",
                values={"country_id": value.id},
            )
            self.assertEqual([r["id"] for r in result["records"]], expected)

    def test_the_buttons_of_the_lines_are_not_looked_at(self):
        # Their conditions look at the fields of the line, not of the form.
        tool = self.tool(MODEL, name="form_with_buttons", orm_buttons=True)
        pick = tool._ai_pick("form_with_buttons_read")
        result = pick.with_user(self.admin)._execute_tool(record_id=self.parent.id)
        self.assertEqual(result["buttons"], [])

    # ------------------------------------------------------------------
    # Attachments and messages
    # ------------------------------------------------------------------

    def _partner_tool(self, **values):
        self.tools["res.partner"].write(
            {"orm_attachments": True, "orm_messages": True, **values}
        )
        return self.env["res.partner"].create(
            {"name": "Chatter", "email": "chatter@example.com"}
        )

    def _template(self, model="res.partner"):
        return self.env["mail.template"].create(
            {
                "name": "Hello",
                "model_id": self.env["ir.model"]._get(model).id,
                "subject": "Hello {{ object.name }}",
                "body_html": "<p>Body</p>",
                "use_default_to": True,
            }
        )

    def test_attachments_and_messages_are_off_by_default(self):
        tool = self.tools["res.partner"]
        for suffix in ("_attachments", "_messages", "_templates", "_post"):
            self.assertFalse(tool._ai_pick(tool.name + suffix))

    def test_messages_need_a_chatter(self):
        tool = self.tools[MODEL]
        tool.orm_messages = True
        self.assertFalse(tool._ai_pick(f"{tool.name}_post"))

    def test_read_attachments(self):
        record = self._partner_tool()
        pdf = io.BytesIO()
        document = canvas.Canvas(pdf)
        document.drawString(100, 700, "Total 42 EUR")
        document.save()
        self.env["ir.attachment"].create(
            {
                "name": "a.pdf",
                "raw": pdf.getvalue(),
                "res_model": record._name,
                "res_id": record.id,
            }
        )
        result = self.call("form_attachments", model=record._name, record_id=record.id)
        self.assertEqual(result["attachments"][0]["text"], "Total 42 EUR")

    def test_domain_limits_attachments_and_messages(self):
        record = self._partner_tool(orm_domain="[('name', '=', 'Other')]")
        for name, arguments in (
            ("form_attachments", {}),
            ("form_messages", {}),
            ("form_templates", {}),
            ("form_post", {"message": "No"}),
        ):
            with self.assertRaises(UserError):
                self.call(name, model=record._name, record_id=record.id, **arguments)

    def test_post_note(self):
        record = self._partner_tool()
        self.call("form_post", model=record._name, record_id=record.id, message="Note")
        message = record.message_ids[0]
        self.assertIn("Note", message.body)
        self.assertEqual(message.subtype_id, self.env.ref("mail.mt_note"))

    def test_read_messages(self):
        record = self._partner_tool()
        record.message_post(body="First")
        record.message_post(body="Second", subtype_xmlid="mail.mt_comment")
        arguments = {"model": record._name, "record_id": record.id}
        result = self.call("form_messages", **arguments)
        messages = result["messages"][-2:]
        self.assertEqual([each["body"] for each in messages], ["First", "Second"])
        self.assertEqual([each["internal"] for each in messages], [True, False])
        result = self.call("form_messages", limit=1, **arguments)
        self.assertEqual(result["messages"][0]["body"], "Second")
        self.assertTrue(result["has_more"])
        result = self.call("form_messages", limit=1, offset=1, **arguments)
        self.assertEqual(result["messages"][0]["body"], "First")

    def test_template_is_shown_before_sending(self):
        record = self._partner_tool()
        template = self._template()
        listed = self.call("form_templates", model=record._name, record_id=record.id)
        self.assertIn(template.id, [each["id"] for each in listed["templates"]])
        messages = record.message_ids
        arguments = {
            "model": record._name,
            "record_id": record.id,
            "template_id": template.id,
        }
        result = self.call("form_post", **arguments)
        self.assertFalse(result["posted"])
        self.assertEqual(result["subject"], "Hello Chatter")
        self.assertEqual(result["recipients"], ["Chatter"])
        self.assertEqual(record.message_ids, messages)
        with patch.object(type(self.env["mail.mail"]), "send", autospec=True):
            self.assertTrue(self.call("form_post", send=True, **arguments)["posted"])
        self.assertEqual((record.message_ids - messages).subject, "Hello Chatter")

    def test_template_of_another_model_is_refused(self):
        record = self._partner_tool()
        template = self._template("res.users")
        with self.assertRaises(UserError):
            self.call(
                "form_post",
                model=record._name,
                record_id=record.id,
                template_id=template.id,
            )

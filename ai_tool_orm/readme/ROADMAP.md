- Methods are run only through tools set up for a method, without arguments: there
  is no generic `run_method`, and wizards that a method opens cannot be filled.
- One2many fields cannot be written: create or change the lines on their own
  model.
- Binary, properties and json fields are not offered.
- The base domain of a tool is not applied to the records it creates.
- The functions to add up are the same for all the fields of a tool.
- Administrators can change any tool of `ai.tool` in the backend, not only the ones
  set up for records.
- The form functions only offer the lines of a one2many field one level deep (not
  the lines of a line), and take the fields of the lines from their own view,
  whatever the list of fields of the tool says. They do not offer the buttons
  that are not of type object, and do not check the domains of the relational fields, nor does
  `<name>_find` apply them (a tax of the wrong type can be found): they only
  check that the person can read the records. Nor do they tell the warnings of
  the onchanges, or keep the status bars that cannot be clicked from being set.
  A button that opens a wizard is told, but the wizard is not filled.
- The form functions use the form engine of Odoo (`odoo/tests/form.py`), which is not
  a public API: check it on each migration.

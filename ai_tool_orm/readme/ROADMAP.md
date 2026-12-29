- Methods are run only through tools set up for a method, without arguments: there
  is no generic `run_method`, and wizards that a method opens cannot be filled.
- One2many fields cannot be written: create or change the lines on their own
  model.
- Binary, properties and json fields are not offered.
- The base domain of a tool is not applied to the records it creates.
- The functions to add up are the same for all the fields of a tool.
- Administrators can change any tool of `ai.tool` in the backend, not only the ones
  set up for records.
- The form tools (`read_form`, `fill_form`) do not offer one2many fields, nor the
  buttons of the screen, and do not check the domains of the relational fields
  (they only check that the person can read the records). Nor do they tell the
  warnings of the onchanges, or keep the status bars that cannot be clicked from
  being set.
- The form tools use the form engine of Odoo (`odoo/tests/form.py`), which is not
  a public API: check it on each migration.
- Configured tools (a model, some fields, a base domain) do not work on forms yet.

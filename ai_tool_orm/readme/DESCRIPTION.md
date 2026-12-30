AI tools to find, read and change Odoo records, through `ai_tool`. They work as
the person who uses them, so the access rights, record rules and field groups of
Odoo apply as in the screens.

There are two ways to offer them:

- **Tools set up for a need**, the way to give an AI outside access. Each one has
  an operation (search, read, create, update, archive, delete or add up), one model, the
  only fields it may use and a domain that every record it reaches must match. The
  AI is told exactly that: the fields are the values it can choose, the types and
  selection values are those of each field, and what is not listed is out of
  reach. Each connection or server picks the tools it offers.
- **Generic tools** that work on any model, for an AI that you trust:
  `list_models`, `describe_model`, `search_records`, `read_records`,
  `create_records`, `update_records`, `archive_records` and `delete_records`.
  `search_records` can also group and add up numbers.
- **Forms**: a tool set up with the operation **Form** works through the form view
  of a model, as a person does on the screen, and gives the AI three tools,
  `<name>_read`, `<name>_fill` and `<name>_find`, which looks by name for the
  records a relational field (or one of its lines) can take. Fields the screen hides or locks as the record
  stands cannot be set, what it asks for is told, and its defaults and onchanges
  are applied and told back. By default `<name>_fill` only shows how the form
  would stand; it saves when asked to. If the option **Allow Buttons** is set, the
  tool also tells the buttons the screen offers and gives a third tool,
  `<name>_press`, that presses one of them only if the screen shows it. A scope
  limits each tool by what it does: read, write, or run methods.

Listing records and adding them up are different operations on purpose: a tool can
give the totals of the sales by month without ever showing a customer.

On top of both, restrictions say what is never done: hide a model or a field, or
let it be read only. Some come already set (the system parameters, the access
rules...). Fields whose name says they hold a password, a token or a key are never
offered.

Models and fields can carry a description for the AI (aliases such as "customer"
for partners, instructions, the meaning of a field in the company).

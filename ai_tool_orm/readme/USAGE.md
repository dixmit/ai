## Tools set up for a need

Go to `AI > AI Tools on Records` and create one:

- **Name**: what the AI calls it by (letters, numbers, `-` and `_`).
- **Description**: what it is for. The AI reads it to choose, so say it.
- **Operation** and **Model**.
- **Fields**: the only fields it can filter by, return or write. A tool that
  creates records must list the fields they need.
- **Base Domain**: every record the tool reaches must match it, whatever the AI
  asks. It also limits what can be read, changed or deleted by id. For example
  `[('is_company', '=', True)]` for a tool that finds companies.
- **Limit**: the most records a call returns.

### Running a method

The operation **Run method** presses a button of the form on the records the AI
gives by id: the **Method** is set in the tool (`action_confirm`, for example), never
chosen by the AI, and it takes no arguments. Only what is listed can be run: the
methods every model has (`write`, `unlink`...) and the private ones are refused.

It works as the button does on the screen: with the rights of the person, on the
records that match the base domain, and if the form shows the button for the
record as it stands. A method that opens a wizard does nothing by itself: the answer
says which model it opens. Mark these tools as tools that need approval in
`ai_oca_mcp`, and give them a scope that allows methods.

### Forms

The operation **Form** works through the form view of the model, as the screen
does, and gives the AI two tools: `<name>_read` (the fields the screen shows for
a record, or for a new one, with their values, which are required and which are
locked) and `<name>_fill` (sets values in the order given; it only shows how the
form would stand unless `save` is true). **Fields** are the only ones the AI
sees or sets; without them, all those the screen has. The base domain limits the
records. What the screen hides or
locks as the record stands cannot be set, and its defaults and onchanges are
applied and told back.

A one2many field (the lines of an invoice, for example) is offered if the tool
lists it, or has no fields. `<name>_read` gives its lines, each with its `id` and
values, and the fields a new line takes. In `<name>_fill` the field takes a list
of operations, applied in order as on the screen: `{"add": {...values}}`,
`{"edit": {"id": 12, "values": {...}}}` and `{"remove": 12}`. The onchanges of a
line (price, taxes...) are applied and told back. The fields of a line are those of
its own view, and the restrictions of its model and fields apply.

The values of the many2one and many2many fields are ids: `<name>_find` looks for
them by name (a customer, the taxes of a line, with `lines_field.field`) among the
records the person can read. The tool is only offered if the form has such fields.

With **Allow Attachments** the AI gets `<name>_attachments`, which gives the text of
the PDF, XML and text files of a record (PDF needs `pdfminer.six`). Images and scans
have no text to give.

With **Allow Messages**, on models with a chatter, it gets `<name>_messages`, to
read the emails, comments and notes of a record, `<name>_templates` and
`<name>_post`. The latter writes an internal note, or shows the email of a template
and sends it when called with `send`. The AI is told to ask before sending, but only
a tool that needs approval in `ai_oca_mcp` guarantees it.

With **Allow Buttons** the AI is also told the buttons of the screen
(`type="object"`) and gets `<name>_press`, which presses one only if the screen
shows it for the record as it stands. A button that opens a wizard does nothing by
itself: the answer says which model it opens. Mark the tool as one that needs
approval in `ai_oca_mcp` (it covers its three tools) and give it a scope that allows
methods.

### Adding up

The operation **Add up** gives numbers, never records: how many there are and the
totals of what they hold, for each group.

- **Fields to Group and Filter by**: what the AI can group by (dates by day, week,
  month, quarter or year) and filter on.
- **Fields to Add Up**: the numbers it can calculate. They must be stored numeric
  fields.
- **Functions**: `sum`, `avg`, `min` and `max`, all by default.
- **Smallest Group**: a group of fewer records is not shown, so that a total cannot
  give away a single record. The answer says how many groups were left out.

Amounts in different currencies are added up as plain numbers: group by currency
too, or do not offer fields in more than one.

Then add the tool to an MCP server (`ai_oca_mcp`) or to any consumer of `ai_tool`.
The base domain is not applied to what is created. Mark the tools that create,
change or delete as tools that need approval in `ai_oca_mcp`.

## Generic tools

They work on any model: the AI says which one. Offer them only to an AI that you
trust, and mark `create_records`, `update_records`, `archive_records` and
`delete_records` as tools that need approval in `ai_oca_mcp`.

## Restrictions

Go to `AI > AI Tool Restrictions` (Developer mode). Each line hides a model or a
field (**Hidden**) or lets it be read only (**Read only**), for all the tools. The
ones that come with the module can be removed.

## Describing models for the AI

In `Settings > Technical > Models` (Developer mode), the **AI** tab of a model has
its aliases, which `list_models` searches, and instructions that `describe_model`
gives. The form of a field has an **AI Description**.

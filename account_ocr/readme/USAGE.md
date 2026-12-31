1. Create an AI connection (for example with `ai_connection_openai`) whose model
   accepts files.
2. As an administrator, open a purchase journal, tab **AI Reading**, and set the
   **AI Connection** and the **AI User**: an internal user, not an administrator, with
   the rights to edit vendor bills and no more. The shipped tools are added on their own.
   To create new vendors, the user also needs the right to create contacts. Remove
   the `create_vendor` tool if vendors must not be created.
3. Optionally add **Extra Instructions**, for example which account to use for each
   kind of expense, or an **AI Scope**.
4. Upload a bill. It is created empty and filled shortly after. The **Read with AI**
   button reads it again.

With `purchase` installed, the `match_purchase_orders` tool fills the bill from the
confirmed orders of its vendor that are still to be invoiced. On a journal that
already had tools, add it by hand.

Two tools can also be used away from the reading, with the id of an invoice (for
example from an MCP server): `get_invoice_attachments`, which gives the text of its
files, and `match_purchase_orders`. While a bill is read they only reach that bill.

## Security

The bills are written by third parties and can carry instructions aimed at the AI
(prompt injection). Do not rely on the AI to ignore them:

- The tools run with the rights of the **AI User** of the journal, and within its
  **AI Scope** if there is one. It cannot be an administrator. Give it only what
  reading bills needs.
- While a bill is read, the form tools on journal entries only reach that bill: they
  cannot change another one or create a new one.
- The shipped tools cannot post a bill. `create_vendor` only works for a bill without
  vendor, creates one at most and stores no bank account.
- **Any other tool added to the journal is not limited to the bill.** A generic tool
  such as `update_records` reaches all that the AI User can edit.
- The file can still give wrong data about its own bill, such as another amount.
  Check each bill before posting it.
- Only administrators can set the AI User, the tools and the scope. Accounting
  managers can set the connection and the extra instructions.

## Limits

- A new vendor gets no bank account: check it and add it by hand.
- Images received by email are ignored by Odoo, so they are only read on upload.
- A file with several bills gives one bill.
- The document is sent to the provider of the AI connection.

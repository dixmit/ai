Reads vendor bills with AI. On a purchase journal with an AI connection, the PDF and
image files that Odoo imports (upload, email alias or attachment on an empty bill) are
read in the background: the AI fills the draft bill, creates the vendor if it is new and a note on it says what changed.

With `purchase` installed, the bill is also matched with the purchase orders of its
vendor.

Structured e-invoices (XML) are still imported by Odoo itself. Bills are never posted.

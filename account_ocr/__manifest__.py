# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "Account OCR",
    "summary": "Read vendor bills with AI",
    "version": "19.0.1.0.0",
    "license": "AGPL-3",
    "author": "Dixmit,Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/ai",
    "depends": ["account", "ai_connection", "ai_tool_orm"],
    "external_dependencies": {"python": ["pdfminer.six"]},
    "data": [
        "data/ai_tool_data.xml",
        "data/ir_cron.xml",
        "views/account_journal_views.xml",
        "views/account_move_views.xml",
    ],
}

# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "AI Conversation",
    "summary": """Hold AI conversations in Odoo, standalone or from any record""",
    "version": "19.0.1.0.0",
    "category": "AI",
    "license": "AGPL-3",
    "author": "Dixmit,Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/ai",
    "depends": [
        "ai_connection",
        "mail",
    ],
    "data": [
        "security/ai_conversation_security.xml",
        "security/ir.model.access.csv",
        "data/mail_message_subtype.xml",
        "views/ai_conversation_views.xml",
        "views/ai_conversation_bot_views.xml",
        "views/ai_conversation_context_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ai_conversation/static/src/**/*",
        ],
        "web.assets_tests": [
            "ai_conversation/static/tests/tours/**/*",
        ],
    },
    "demo": [],
}

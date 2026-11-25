# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.orm.model_classes import add_to_registry
from odoo.tests.common import TransactionCase

from odoo.addons.ai_connection.tests.fake_models import AiConnection


class AiConversationCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Register the demo provider of ai_connection tests
        orig_bases = cls.registry[AiConnection._name]._base_classes__
        add_to_registry(cls.registry, AiConnection)
        cls.registry._setup_models__(cls.env.cr, [AiConnection._name])
        cls.registry.init_models(
            cls.env.cr, [AiConnection._name], {"models_to_check": True}
        )

        def cleanup_registry():
            model_cls = cls.registry[AiConnection._name]
            model_cls._base_classes__ = orig_bases
            model_cls._setup_done__ = False
            cls.registry._setup_models__(cls.env.cr, [AiConnection._name])

        cls.addClassCleanup(cleanup_registry)
        cls.connection = cls.env["ai.connection"].create(
            {"name": "Demo", "kind": "demo"}
        )
        group_user = cls.env.ref("ai_conversation.group_ai_conversation_user")
        group_manager = cls.env.ref("ai_conversation.group_ai_conversation_manager")
        cls.user_ai = cls.env["res.users"].create(
            {
                "name": "AI User",
                "login": "ai_user",
                "email": "ai_user@example.com",
                "group_ids": [(6, 0, group_user.ids)],
            }
        )
        cls.user_manager = cls.env["res.users"].create(
            {
                "name": "AI Manager",
                "login": "ai_manager",
                "email": "ai_manager@example.com",
                "group_ids": [(6, 0, group_manager.ids)],
            }
        )
        cls.bot = cls.env["ai.conversation.bot"].create(
            {"name": "Test Bot", "connection_id": cls.connection.id}
        )


class ScriptedClient:
    """Provider client returning scripted responses and recording its input."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def handle_message(self, messages, **kwargs):
        self.calls.append([dict(m) for m in messages])
        return self.responses.pop(0)

    @staticmethod
    def answer(content, **extra):
        return {"message": {"role": "assistant", "content": content}, **extra}

    @staticmethod
    def tool_call(name, call_id="call-1", arguments=None, content=""):
        return {
            "message": {"role": "assistant", "content": content},
            "tool_calls": [{"id": call_id, "name": name, "arguments": arguments or {}}],
        }

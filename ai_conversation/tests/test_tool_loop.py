# Copyright 2026 Dixmit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AiConversationCommon, ScriptedClient


@tagged("post_install", "-at_install")
class TestToolLoop(AiConversationCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tool_date = cls.env.ref("ai_tool.current_date")
        cls.tool_post = cls.env.ref("ai_tool.post_message")
        cls.bot.write(
            {
                "system_prompt": "You are a test bot",
                "tool_ids": [(6, 0, cls.tool_date.ids)],
            }
        )
        cls.conversation = (
            cls.env["ai.conversation"]
            .with_user(cls.user_ai)
            .create({"bot_id": cls.bot.id})
        )

    def _send(self, client, body="Hello", conversation=None):
        conversation = conversation or self.conversation
        with patch.object(
            type(self.env["ai.connection"]),
            "_get_client_demo",
            lambda connection, tools: client,
        ):
            return conversation.action_send_message(body)

    def _roles(self, conversation=None):
        conversation = conversation or self.conversation
        return [m.ai_role for m in conversation.sudo()._ai_get_messages()]

    def test_simple_turn(self):
        client = ScriptedClient(
            [ScriptedClient.answer("Hi!", usage={"prompt_tokens": 3})]
        )
        result = self._send(client)
        self.assertFalse(result["error"])
        self.assertEqual([m["role"] for m in result["messages"]], ["user", "assistant"])
        self.assertEqual(result["messages"][1]["content"], "Hi!")
        self.assertEqual(
            client.calls[0],
            [
                {"role": "system", "content": "You are a test bot"},
                {"role": "user", "content": "Hello"},
            ],
        )
        usage = self.conversation.sudo()._ai_get_messages()[-1].ai_usage
        self.assertEqual(usage, {"prompt_tokens": 3})

    def test_tool_turn(self):
        client = ScriptedClient(
            [
                ScriptedClient.tool_call("get_date"),
                ScriptedClient.answer("Today is today"),
            ]
        )
        result = self._send(client, "What day is it?")
        self.assertEqual(self._roles(), ["user", "assistant", "tool", "assistant"])
        assistant, tool = result["messages"][1], result["messages"][2]
        self.assertEqual(assistant["tool_calls"][0]["name"], "get_date")
        self.assertEqual(tool["tool_name"], "get_date")
        self.assertEqual(tool["tool_call_id"], "call-1")
        self.assertFalse(tool["is_error"], tool["content"])
        # The second provider call contains the call and its result
        second = client.calls[1]
        self.assertEqual(
            [m["role"] for m in second], ["system", "user", "assistant", "tool"]
        )
        self.assertEqual(second[2]["tool_calls"][0]["id"], "call-1")
        self.assertEqual(second[3]["tool_call_id"], "call-1")

    def test_history_is_sent_in_next_turn(self):
        self._send(ScriptedClient([ScriptedClient.answer("One")]), "First")
        client = ScriptedClient([ScriptedClient.answer("Two")])
        self._send(client, "Second")
        self.assertEqual(
            [m["content"] for m in client.calls[0]],
            ["You are a test bot", "First", "One", "Second"],
        )

    def test_tool_error_is_reported_to_the_model(self):
        self.bot.tool_ids = self.tool_post
        client = ScriptedClient(
            [
                ScriptedClient.tool_call("post_message"),
                ScriptedClient.answer("Could not do it"),
            ]
        )
        result = self._send(client)
        tool = result["messages"][2]
        self.assertTrue(tool["is_error"])
        self.assertIn("error", tool["content"])
        self.assertFalse(result["error"])
        self.assertTrue(client.calls[1][-1]["content"])

    def test_tool_not_allowed(self):
        client = ScriptedClient(
            [
                ScriptedClient.tool_call("post_message"),
                ScriptedClient.answer("Not possible"),
            ]
        )
        result = self._send(client)
        tool = result["messages"][2]
        self.assertTrue(tool["is_error"])
        self.assertIn("Unknown tool", tool["content"])

    def test_tools_run_as_current_user(self):
        users = []
        original = type(self.tool_date)._execute_tool

        def execute(tool, *args, **kwargs):
            users.append(tool.env.uid)
            return original(tool, *args, **kwargs)

        client = ScriptedClient(
            [ScriptedClient.tool_call("get_date"), ScriptedClient.answer("ok")]
        )
        with patch.object(type(self.tool_date), "_execute_tool", execute):
            self._send(client)
        self.assertEqual(users, [self.user_ai.id])

    def test_max_iterations(self):
        self.bot.max_tool_iterations = 2
        client = ScriptedClient([ScriptedClient.tool_call("get_date")] * 2)
        result = self._send(client)
        self.assertIn("maximum", result["error"])
        self.assertEqual(result["messages"][-1]["role"], "error")
        self.assertEqual(len(client.calls), 2)
        # The error is shown but not sent to the provider
        client = ScriptedClient([ScriptedClient.answer("Fine")])
        self._send(client, "Again")
        self.assertNotIn("error", [m["role"] for m in client.calls[0]])
        self.assertEqual([m["role"] for m in client.calls[0]][-1], "user")

    def test_provider_failure_does_not_leak(self):
        class Failing:
            def handle_message(self, messages, **kwargs):
                raise RuntimeError("secret-api-key")

        with self.assertLogs("odoo.addons.ai_conversation", level="ERROR"):
            result = self._send(Failing())
        self.assertNotIn("secret", result["error"])
        self.assertEqual(self._roles(), ["user", "error"])

    def test_only_owner_can_send(self):
        with self.assertRaises(UserError):
            self.conversation.with_user(self.user_manager).action_send_message("Hi")

    def test_empty_and_archived(self):
        with self.assertRaises(UserError):
            self.conversation.action_send_message("   ")
        self.bot.active = False
        with self.assertRaises(UserError):
            self.conversation.action_send_message("Hi")

    def test_truncate_last_messages(self):
        self.bot.write({"history_strategy": "last_messages", "history_limit": 3})
        history = [
            {"role": "user", "content": "1"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "a"}]},
            {"role": "tool", "content": "r", "tool_call_id": "a"},
            {"role": "assistant", "content": "answer"},
            {"role": "user", "content": "2"},
        ]
        truncated = self.conversation._ai_truncate(history)
        # The last 3 start with a tool result: the pair is dropped entirely
        self.assertEqual([m["content"] for m in truncated], ["2"])

    def test_truncate_keeps_current_turn(self):
        self.bot.write({"history_strategy": "last_messages", "history_limit": 1})
        history = [
            {"role": "user", "content": "1"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "a"}]},
            {"role": "tool", "content": "r", "tool_call_id": "a"},
        ]
        self.assertEqual(self.conversation._ai_truncate(history), history)

    def test_truncate_token_budget(self):
        self.bot.write({"history_strategy": "token_budget", "history_limit": 30})
        history = [
            {"role": "user", "content": "x" * 400},
            {"role": "assistant", "content": "y" * 400},
            {"role": "user", "content": "short"},
            {"role": "assistant", "content": "ok"},
        ]
        truncated = self.conversation._ai_truncate(history)
        self.assertEqual([m["content"] for m in truncated], ["short", "ok"])

    def test_first_message_gives_the_title(self):
        self.assertEqual(self.conversation.name, "New conversation")
        self._send(ScriptedClient([ScriptedClient.answer("One")]), "First question")
        self.assertEqual(self.conversation.name, "First question")
        self._send(ScriptedClient([ScriptedClient.answer("Two")]), "Second question")
        self.assertEqual(self.conversation.name, "First question")

    def test_long_title_is_shortened(self):
        self._send(ScriptedClient([ScriptedClient.answer("ok")]), "word " * 40)
        self.assertLessEqual(len(self.conversation.name), 60)
        self.assertTrue(self.conversation.name.endswith("…"))

    def test_conversations_ordered_by_last_message(self):
        other = (
            self.env["ai.conversation"]
            .with_user(self.user_ai)
            .create({"bot_id": self.bot.id})
        )
        self.conversation.sudo().last_message_date = "2020-01-01 00:00:00"
        other.sudo().last_message_date = "2021-01-01 00:00:00"
        Conversation = self.env["ai.conversation"].with_user(self.user_ai)
        self.assertEqual(Conversation.search([])[:1], other)
        self._send(ScriptedClient([ScriptedClient.answer("ok")]), "Hi")
        self.assertEqual(Conversation.search([])[:1], self.conversation)

    def test_provider_reasoning_is_stored_apart(self):
        message = {
            "role": "assistant",
            "content": "<think>inline</think>Done",
            "reasoning_content": "from provider",
        }
        client = ScriptedClient([{"message": message}])
        result = self._send(client)
        assistant = result["messages"][1]
        self.assertEqual(assistant["content"], "Done")
        self.assertEqual(assistant["thinking"], "from provider\n\ninline")
        client = ScriptedClient([ScriptedClient.answer("Again")])
        self._send(client, "More")
        self.assertEqual(client.calls[0][2], {"role": "assistant", "content": "Done"})

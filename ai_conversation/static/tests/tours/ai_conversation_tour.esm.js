import {registry} from "@web/core/registry";

const DIALOG = ".o_ai_conversation_dialog";

function send(container, text, answer) {
    return [
        {
            content: `Write ${text}`,
            trigger: `${container} .o-mail-Composer-input`,
            run: `edit ${text}`,
        },
        {
            content: "Send it",
            trigger: `${container} button:contains('Send'):enabled`,
            run: "click",
        },
        {
            content: `The answer of the bot to ${text} is displayed`,
            trigger: `${container} .o-mail-Message-richBody:contains('This is a demo response to the prompt: ${answer}')`,
        },
    ];
}

registry.category("web_tour.tours").add("ai_conversation_chatter_tour", {
    steps: () => [
        {
            content: "Open the AI conversations from the chatter",
            trigger: ".o_ai_conversation_chatter_button",
            run: "click",
        },
        ...send(DIALOG, "Hello", "Hello"),
        {
            content: "The message of the user is displayed too",
            trigger: `${DIALOG} .o-mail-Message:contains('Hello')`,
        },
        {
            content: "The conversation is titled with its first message",
            trigger: `${DIALOG} .o_ai_conversation_item_name:contains('Hello')`,
        },
        {
            content: "Start another conversation about the record",
            trigger: `${DIALOG} .o_ai_conversation_new`,
            run: "click",
        },
        {
            content: "The new conversation is empty",
            trigger: `${DIALOG} .o_ai_conversation_chat:not(:has(.o-mail-Message))`,
        },
        ...send(DIALOG, "Second", "Second"),
        {
            content: "Open the first conversation again",
            trigger: `${DIALOG} .o_ai_conversation_item:has(.o_ai_conversation_item_name:contains('Hello'))`,
            run: "click",
        },
        {
            content: "Its messages are displayed",
            trigger: `${DIALOG} .o-mail-Message-richBody:contains('prompt: Hello')`,
        },
        {
            content: "The messages of the other conversation are not",
            trigger: `${DIALOG}:not(:has(.o-mail-Message-richBody:contains('prompt: Second')))`,
        },
    ],
});

registry.category("web_tour.tours").add("ai_conversation_choice_tour", {
    steps: () => [
        {
            content: "Open the AI conversations from the chatter",
            trigger: ".o_ai_conversation_chatter_button",
            run: "click",
        },
        {
            content: "Choose how to start a new conversation",
            trigger: `${DIALOG} .o_ai_conversation_new`,
            run: "click",
        },
        {
            content: "Start it with the specialist",
            trigger: ".o-dropdown--menu .o-dropdown-item:contains('Specialist')",
            run: "click",
        },
        {
            content: "The new conversation is the active one, with the chosen bot",
            trigger: `${DIALOG} .o_ai_conversation_item_active:contains('Specialist Bot')`,
        },
        ...send(DIALOG, "Hi", "Hi"),
        {
            content: "The conversation is titled and keeps its bot",
            trigger: `${DIALOG} .o_ai_conversation_item_active:contains('Hi'):contains('Specialist Bot')`,
        },
    ],
});

registry.category("web_tour.tours").add("ai_conversation_thinking_tour", {
    steps: () => [
        {
            content: "Start a conversation",
            trigger: ".o_ai_conversation_new:enabled",
            run: "click",
        },
        ...send(".o_ai_conversation_discuss", "<think>pondering</think>Hello", "Hello"),
        {
            content: "The thinking is behind a toggle",
            trigger: ".o_ai_conversation_thinking button:contains('Thinking')",
        },
        {
            content: "The thinking is collapsed",
            trigger: ".o_ai_conversation_thinking:not(:has(pre))",
        },
        {
            content: "Expand the thinking",
            trigger: ".o_ai_conversation_thinking button",
            run: "click",
        },
        {
            content: "The thinking is displayed",
            trigger: ".o_ai_conversation_thinking_text:contains('pondering')",
        },
    ],
});

registry.category("web_tour.tours").add("ai_conversation_tool_tour", {
    steps: () => [
        {
            content: "Start a conversation",
            trigger: ".o_ai_conversation_new:enabled",
            run: "click",
        },
        {
            content: "Ask for the tool",
            trigger: ".o_ai_conversation_discuss .o-mail-Composer-input",
            run: "edit get_date",
        },
        {
            content: "Send it",
            trigger: ".o_ai_conversation_discuss button:contains('Send'):enabled",
            run: "click",
        },
        {
            content: "The name of the tool is displayed",
            trigger: ".o_ai_conversation_tool_name:contains('get_date')",
        },
        {
            content: "Expand the tool call",
            trigger: ".o_ai_conversation_tool_call button",
            run: "click",
        },
        {
            content: "The result is displayed",
            trigger: ".o_ai_conversation_tool_call pre:contains('date')",
        },
    ],
});

registry.category("web_tour.tours").add("ai_conversation_app_tour", {
    steps: () => [
        {
            content: "Start a conversation",
            trigger: ".o_ai_conversation_new:enabled",
            run: "click",
        },
        ...send(".o_ai_conversation_discuss", "Alpha", "Alpha"),
        {
            content: "The conversation is in the sidebar",
            trigger: ".o_ai_conversation_item_name:contains('Alpha')",
        },
        {
            content: "Search for something else",
            trigger: ".o_ai_conversation_search",
            run: "edit zzz",
        },
        {
            content: "No conversation matches",
            trigger: ".o_ai_conversation_items:contains('No conversations')",
        },
        {
            content: "The conversation is hidden",
            trigger: ".o_ai_conversation_items:not(:has(.o_ai_conversation_item))",
        },
        {
            content: "Clear the search",
            trigger: ".o_ai_conversation_search",
            run: "clear",
        },
        {
            content: "The conversation is back",
            trigger: ".o_ai_conversation_item_name:contains('Alpha')",
        },
        {
            content: "Archive it",
            trigger: ".o_ai_conversation_archive",
            run: "click",
        },
        {
            content: "There are no conversations left",
            trigger: ".o_ai_conversation_items:contains('No conversations')",
        },
        {
            content: "The sidebar is empty",
            trigger: ".o_ai_conversation_items:not(:has(.o_ai_conversation_item))",
        },
    ],
});

import {registry} from "@web/core/registry";

const WINDOW = ".o-mail-ChatWindow";

function send(container, text, answer) {
    return [
        {
            content: `Write ${text}`,
            trigger: `${container} .o-mail-Composer-input`,
            run: `edit ${text}`,
        },
        // The compact composer of the chat window has no button: Enter sends
        container === WINDOW
            ? {
                  content: "Send it",
                  trigger: `${container} .o-mail-Composer-input`,
                  run: "press Enter",
              }
            : {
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

const MENU = ".o_ai_conversation_menu";

registry.category("web_tour.tours").add("ai_conversation_chatter_tour", {
    steps: () => [
        {
            content: "Open the AI conversations from the chatter",
            trigger: ".o_ai_conversation_chatter_button",
            run: "click",
        },
        {
            content: "There are no conversations yet",
            trigger: `${MENU}:contains('No conversations')`,
        },
        {
            content: "Start a conversation about the record",
            trigger: `${MENU} .o_ai_conversation_new`,
            run: "click",
        },
        {
            content: "The conversation opens in a chat window",
            trigger: WINDOW,
        },
        {
            content: "The chat window shows that it is an AI",
            trigger: `${WINDOW} .o_ai_conversation_badge:contains('AI')`,
        },
        {
            content: "The chat window links to the record",
            trigger: `${WINDOW} [title='Open Tour Partner']`,
        },
        ...send(WINDOW, "Hello", "Hello"),
        {
            content: "The message of the user is displayed too",
            trigger: `${WINDOW} .o-mail-Message:contains('Hello')`,
        },
        {
            content: "Open the menu again",
            trigger: ".o_ai_conversation_chatter_button",
            run: "click",
        },
        {
            content: "The conversation is titled with its first message",
            trigger: `${MENU} .o_ai_conversation_item_name:contains('Hello')`,
        },
        {
            content: "Start another conversation about the record",
            trigger: `${MENU} .o_ai_conversation_new`,
            run: "click",
        },
        {
            content: "The new conversation is empty",
            trigger: `${WINDOW}:not(:has(.o-mail-Message))`,
        },
        ...send(WINDOW, "Second", "Second"),
        {
            content: "Open the menu again",
            trigger: ".o_ai_conversation_chatter_button",
            run: "click",
        },
        {
            content: "Search for the first conversation",
            trigger: `${MENU} .o_ai_conversation_search`,
            run: "edit Hello",
        },
        {
            content: "The other conversation is filtered out",
            trigger: `${MENU}:not(:has(.o_ai_conversation_item_name:contains('Second')))`,
        },
        {
            content: "Open the first conversation again",
            trigger: `${MENU} .o_ai_conversation_item:has(.o_ai_conversation_item_name:contains('Hello'))`,
            run: "click",
        },
        {
            content: "Its messages are displayed",
            trigger: `${WINDOW} .o-mail-Message-richBody:contains('prompt: Hello')`,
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
            content: "Start it with the specialist",
            trigger: `${MENU} .o_ai_conversation_new:contains('Specialist')`,
            run: "click",
        },
        {
            content: "The chat window opens",
            trigger: WINDOW,
        },
        ...send(WINDOW, "Hi", "Hi"),
        {
            content: "Open the menu again",
            trigger: ".o_ai_conversation_chatter_button",
            run: "click",
        },
        {
            content: "The conversation is titled and keeps its bot",
            trigger: `${MENU} .o_ai_conversation_item:contains('Hi'):contains('Specialist Bot')`,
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

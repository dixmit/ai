import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("ai_conversation_chatter_tour", {
    steps: () => [
        {
            content: "Open the AI conversation from the chatter",
            trigger: ".o_ai_conversation_chatter_button",
            run: "click",
        },
        {
            content: "Write a message",
            trigger: ".o_ai_conversation_dialog textarea",
            run: "edit Hello",
        },
        {
            content: "Send it",
            trigger: ".o_ai_conversation_dialog button:contains('Send'):enabled",
            run: "click",
        },
        {
            content: "The answer of the bot is displayed",
            trigger:
                ".o_ai_conversation_dialog .o_ai_conversation_body:contains('This is a demo response to the prompt: Hello')",
        },
        {
            content: "The message of the user is displayed too",
            trigger: ".o_ai_conversation_dialog .text-bg-primary:contains('Hello')",
        },
    ],
});

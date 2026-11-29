import {registry} from "@web/core/registry";

/**
 * Knows which models can open an AI conversation, and opens the
 * conversations in the chat window. The list of models is loaded once, as
 * the current user: users without access to the contexts just get none.
 */
export const aiConversationService = {
    dependencies: ["orm", "mail.store"],
    start(env, {orm, "mail.store": store}) {
        let enabledModels = null;
        return {
            getEnabledModels() {
                if (!enabledModels) {
                    enabledModels = orm.silent
                        .call("ai.conversation.context", "get_enabled_models", [])
                        .catch(() => []);
                }
                return enabledModels;
            },

            /**
             * Show a conversation in the chat window, at the bottom of the screen.
             */
            async openConversation(conversationId) {
                const thread = await store.Thread.getOrFetch(
                    {model: "ai.conversation", id: conversationId},
                    ["display_name"]
                );
                if (thread) {
                    await thread.openChatWindow({focus: true});
                }
            },
        };
    },
};

registry.category("services").add("ai_conversation", aiConversationService);

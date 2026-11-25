import {registry} from "@web/core/registry";

/**
 * Knows which models can open an AI conversation. The list is loaded once,
 * as the current user: users without access to the contexts just get none.
 */
export const aiConversationService = {
    dependencies: ["orm"],
    start(env, {orm}) {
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
        };
    },
};

registry.category("services").add("ai_conversation", aiConversationService);

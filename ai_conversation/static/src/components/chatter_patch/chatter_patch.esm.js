import {onWillStart, useState} from "@odoo/owl";
import {Chatter} from "@mail/chatter/web_portal/chatter";
import {Dropdown} from "@web/core/dropdown/dropdown";
import {DropdownItem} from "@web/core/dropdown/dropdown_item";
import {deserializeDateTime} from "@web/core/l10n/dates";
import {patch} from "@web/core/utils/patch";
import {useService} from "@web/core/utils/hooks";
import {user} from "@web/core/user";

patch(Chatter, {
    components: {...Chatter.components, Dropdown, DropdownItem},
});

// The chatter has no extension point for its topbar buttons: patch it to add
// the menu with the AI conversations of the record. They open in the chat
// window of the bottom of the screen.
patch(Chatter.prototype, {
    setup() {
        super.setup(...arguments);
        this.aiOrm = useService("orm");
        this.aiConversation = useService("ai_conversation");
        this.aiState = useState({
            models: [],
            conversations: [],
            options: [],
            search: "",
        });
        onWillStart(async () => {
            this.aiState.models = await this.aiConversation.getEnabledModels();
        });
    },

    showAiConversationButton() {
        const thread = this.state.thread;
        return Boolean(
            thread && thread.id && this.aiState.models.includes(thread.model)
        );
    },

    async onAiMenuStateChanged(isOpen) {
        if (!isOpen) {
            return;
        }
        this.aiState.search = "";
        const thread = this.state.thread;
        const [conversations, options] = await Promise.all([
            this.aiOrm.searchRead(
                "ai.conversation",
                [
                    ["user_id", "=", user.userId],
                    ["res_model", "=", thread.model],
                    ["res_id", "=", thread.id],
                ],
                ["name", "bot_id", "last_message_date"],
                {order: "last_message_date desc, id desc"}
            ),
            this.aiOrm.call(thread.model, "get_ai_conversation_options", [[thread.id]]),
        ]);
        this.aiState.conversations = conversations;
        this.aiState.options = options;
    },

    aiVisibleConversations() {
        const search = this.aiState.search.trim().toLowerCase();
        return this.aiState.conversations.filter(
            (conversation) =>
                !search || (conversation.name || "").toLowerCase().includes(search)
        );
    },

    aiFormatDate(conversation) {
        return deserializeDateTime(conversation.last_message_date).toRelative();
    },

    onClickAiConversation(conversation) {
        return this.aiConversation.openConversation(conversation.id);
    },

    /**
     * @param {Number} [contextId] context to start the conversation with, when
     *      the user can choose between several
     */
    async onClickAiNew(contextId) {
        const thread = this.state.thread;
        const result = await this.aiOrm.call(
            thread.model,
            "action_open_ai_conversation",
            [[thread.id]],
            {force_new: true, context_id: contextId || null}
        );
        return this.aiConversation.openConversation(result.conversation_id);
    },
});

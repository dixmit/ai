import {onWillStart, useState} from "@odoo/owl";
import {AiConversationDialog} from "../ai_conversation_dialog/ai_conversation_dialog.esm";
import {Chatter} from "@mail/chatter/web_portal/chatter";
import {patch} from "@web/core/utils/patch";
import {useService} from "@web/core/utils/hooks";

// The chatter has no extension point for its topbar buttons: patch it to add
// the button that opens the AI conversation of the record.
patch(Chatter.prototype, {
    setup() {
        super.setup(...arguments);
        this.aiOrm = useService("orm");
        this.aiDialog = useService("dialog");
        this.aiConversation = useService("ai_conversation");
        this.aiState = useState({models: []});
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

    async onClickAiConversation() {
        const thread = this.state.thread;
        const result = await this.aiOrm.call(
            thread.model,
            "action_open_ai_conversation",
            [[thread.id]]
        );
        this.aiDialog.add(AiConversationDialog, {
            resModel: thread.model,
            resId: thread.id,
            conversationId: result.conversation_id,
        });
    },
});

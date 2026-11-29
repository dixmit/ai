import {AiToolCall} from "../ai_tool_call/ai_tool_call.esm";
import {Message} from "@mail/core/common/message";
import {patch} from "@web/core/utils/patch";
import {useState} from "@odoo/owl";

patch(Message, {
    components: {...Message.components, AiToolCall},
});

patch(Message.prototype, {
    setup() {
        super.setup(...arguments);
        this.aiState = useState({thinking: false});
    },

    toggleAiThinking() {
        this.aiState.thinking = !this.aiState.thinking;
    },

    onClickAiRetry() {
        const thread = this.props.thread;
        const users = thread.messages.filter((message) => message.ai_role === "user");
        const last = users[users.length - 1];
        if (!last || thread.aiLoading) {
            return;
        }
        return thread.post(last.body, {aiText: last.ai_content});
    },
});

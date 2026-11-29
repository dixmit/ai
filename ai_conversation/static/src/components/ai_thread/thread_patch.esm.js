import {Thread} from "@mail/core/common/thread";
import {patch} from "@web/core/utils/patch";

patch(Thread.prototype, {
    get orderedMessages() {
        const messages = super.orderedMessages;
        if (!this.props.thread.isAiConversation) {
            return messages;
        }
        return messages.filter((message) => !message.aiIsToolResult);
    },
});

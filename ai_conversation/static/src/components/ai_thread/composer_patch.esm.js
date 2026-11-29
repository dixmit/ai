import {Composer} from "@mail/core/common/composer";
import {patch} from "@web/core/utils/patch";

patch(Composer.prototype, {
    // The bot is working: wait for its answer before sending another message
    get canProcessMessage() {
        const thread = this.props.composer.thread;
        if (thread && thread.isAiConversation && thread.aiLoading) {
            return false;
        }
        return super.canProcessMessage;
    },

    get isSendButtonDisabled() {
        const thread = this.props.composer.thread;
        return (
            super.isSendButtonDisabled ||
            Boolean(thread && thread.isAiConversation && thread.aiLoading)
        );
    },

    // The files are not sent to the bots
    get allowUpload() {
        const thread = this.props.composer.thread;
        if (thread && thread.isAiConversation) {
            return false;
        }
        return super.allowUpload;
    },
});

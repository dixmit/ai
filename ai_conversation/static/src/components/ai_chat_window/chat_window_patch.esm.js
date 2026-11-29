import {AiThreadStatus} from "./ai_thread_status.esm";
import {ChatWindow} from "@mail/core/common/chat_window";
import {patch} from "@web/core/utils/patch";

patch(ChatWindow, {
    components: {...ChatWindow.components, AiThreadStatus},
});

patch(ChatWindow.prototype, {
    // The messages of the conversation are messages, not notes
    get composerType() {
        if (this.thread.isAiConversation) {
            return "message";
        }
        return super.composerType;
    },
});

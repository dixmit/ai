import {Component, onWillStart, useEffect, useState} from "@odoo/owl";
import {AiThreadStatus} from "../ai_chat_window/ai_thread_status.esm";
import {Composer} from "@mail/core/common/composer";
import {Thread} from "@mail/core/common/thread";
import {useService} from "@web/core/utils/hooks";

/**
 * Chat of an ai.conversation: the standard thread and composer of the mail
 * module. The messages are patched (see ai_thread) to show the tool calls and
 * the thinking of the bot. The same component is used in the full page client
 * action and in the dialog of the chatter.
 */
export class AiChat extends Component {
    static template = "ai_conversation.AiChat";
    static components = {Thread, Composer, AiThreadStatus};
    static props = {
        conversationId: Number,
        onMessagesChanged: {type: Function, optional: true},
    };

    setup() {
        this.store = useService("mail.store");
        this.thread = useState(
            this.store.Thread.insert({
                model: "ai.conversation",
                id: this.props.conversationId,
            })
        );
        onWillStart(() => this.thread.fetchNewMessages());
        // The turn of the bot changes the conversation (the title, the date)
        useEffect(
            (loading) => {
                if (!loading && this.props.onMessagesChanged) {
                    this.props.onMessagesChanged();
                }
            },
            () => [this.thread.aiLoading]
        );
    }
}

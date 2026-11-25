import {AiChat} from "../ai_chat/ai_chat.esm";
import {Component} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";

/**
 * The chat of a conversation in a dialog, used from the chatter of a record.
 */
export class AiConversationDialog extends Component {
    static template = "ai_conversation.AiConversationDialog";
    static components = {AiChat, Dialog};
    static props = {
        conversationId: Number,
        title: {type: String, optional: true},
        close: Function,
    };
}

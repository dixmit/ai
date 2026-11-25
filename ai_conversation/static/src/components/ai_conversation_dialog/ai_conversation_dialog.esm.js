import {AiDiscuss} from "../ai_discuss/ai_discuss.esm";
import {Component} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";

/**
 * The conversations about a record and their chat in a dialog, used from the
 * chatter of the record.
 */
export class AiConversationDialog extends Component {
    static template = "ai_conversation.AiConversationDialog";
    static components = {AiDiscuss, Dialog};
    static props = {
        resModel: String,
        resId: Number,
        conversationId: {type: Number, optional: true},
        close: Function,
    };
}

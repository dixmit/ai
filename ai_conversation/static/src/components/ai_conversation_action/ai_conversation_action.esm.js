import {AiDiscuss} from "../ai_discuss/ai_discuss.esm";
import {Component} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {standardActionServiceProps} from "@web/webclient/actions/action_service";

/**
 * Full page client action: the conversations of the user and their chat. A
 * ``conversation_id`` param selects the conversation to show.
 */
export class AiConversationAction extends Component {
    static template = "ai_conversation.AiConversationAction";
    static components = {AiDiscuss};
    static props = {...standardActionServiceProps};

    conversationId() {
        const params = this.props.action.params || {};
        return params.conversation_id || undefined;
    }
}

registry.category("actions").add("ai_conversation_chat", AiConversationAction);

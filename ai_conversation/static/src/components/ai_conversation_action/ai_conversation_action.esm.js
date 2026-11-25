import {Component, onWillStart, useState} from "@odoo/owl";
import {AiChat} from "../ai_chat/ai_chat.esm";
import {registry} from "@web/core/registry";
import {standardActionServiceProps} from "@web/webclient/actions/action_service";
import {useService} from "@web/core/utils/hooks";

/**
 * Full page client action. With a ``conversation_id`` param it shows the
 * chat, without it lets the user choose a bot to start a conversation.
 */
export class AiConversationAction extends Component {
    static template = "ai_conversation.AiConversationAction";
    static components = {AiChat};
    static props = {...standardActionServiceProps};

    setup() {
        this.orm = useService("orm");
        const params = this.props.action.params || {};
        this.state = useState({
            conversationId: params.conversation_id || false,
            bots: [],
            botId: false,
        });
        onWillStart(async () => {
            if (!this.state.conversationId) {
                this.state.bots = await this.orm.searchRead(
                    "ai.conversation.bot",
                    [],
                    ["name"]
                );
                this.state.botId = this.state.bots.length
                    ? this.state.bots[0].id
                    : false;
            }
        });
    }

    async start() {
        const [conversationId] = await this.orm.create("ai.conversation", [
            {bot_id: Number(this.state.botId)},
        ]);
        this.state.conversationId = conversationId;
    }
}

registry.category("actions").add("ai_conversation_chat", AiConversationAction);

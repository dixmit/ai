import {
    Component,
    onMounted,
    onPatched,
    onWillStart,
    useRef,
    useState,
} from "@odoo/owl";
import {AiMessage} from "../ai_message/ai_message.esm";
import {useService} from "@web/core/utils/hooks";

/**
 * Chat of an ai.conversation. The same component is used in the full page
 * client action and in the dialog of the chatter.
 */
export class AiChat extends Component {
    static template = "ai_conversation.AiChat";
    static components = {AiMessage};
    static props = {
        conversationId: Number,
        onMessagesChanged: {type: Function, optional: true},
    };

    setup() {
        this.orm = useService("orm");
        this.list = useRef("list");
        this.state = useState({
            messages: [],
            input: "",
            loading: false,
            error: false,
        });
        onWillStart(async () => {
            this.state.messages = await this.orm.call(
                "ai.conversation",
                "get_ai_messages",
                [[this.props.conversationId]]
            );
        });
        onMounted(() => this.scrollToBottom());
        onPatched(() => this.scrollToBottom());
    }

    scrollToBottom() {
        const list = this.list.el;
        if (list) {
            list.scrollTop = list.scrollHeight;
        }
    }

    /**
     * The result of a tool call is displayed inside the assistant message that
     * requested it, so tool messages are not listed on their own.
     */
    toolResults() {
        const results = {};
        for (const message of this.state.messages) {
            if (message.role === "tool" && message.tool_call_id) {
                results[message.tool_call_id] = message;
            }
        }
        return results;
    }

    visibleMessages() {
        const called = new Set();
        for (const message of this.state.messages) {
            for (const call of message.tool_calls || []) {
                called.add(call.id);
            }
        }
        return this.state.messages.filter(
            (message) => message.role !== "tool" || !called.has(message.tool_call_id)
        );
    }

    lastUserContent() {
        const users = this.state.messages.filter((m) => m.role === "user");
        return users.length ? users[users.length - 1].content : "";
    }

    canSend() {
        return !this.state.loading && this.state.input.trim().length > 0;
    }

    onKeydown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.send();
        }
    }

    async send(content) {
        const body = (content === undefined ? this.state.input : content).trim();
        if (!body || this.state.loading) {
            return;
        }
        const previous = this.state.input;
        const temporary = {
            id: `tmp-${Date.now()}`,
            role: "user",
            body,
            content: body,
            tool_calls: [],
            author_name: "",
        };
        this.state.messages.push(temporary);
        this.state.input = "";
        this.state.error = false;
        this.state.loading = true;
        try {
            const result = await this.orm.call(
                "ai.conversation",
                "action_send_message",
                [[this.props.conversationId], body]
            );
            this.state.messages = this.state.messages
                .filter((message) => message.id !== temporary.id)
                .concat(result.messages);
            if (this.props.onMessagesChanged) {
                await this.props.onMessagesChanged();
            }
        } catch (error) {
            // The server rolled the message back: let the user try again
            this.state.messages = this.state.messages.filter(
                (message) => message.id !== temporary.id
            );
            this.state.input = previous || body;
            this.state.error =
                (error && error.data && error.data.message) ||
                (error && error.message) ||
                "Error";
        } finally {
            this.state.loading = false;
        }
    }

    retry() {
        return this.send(this.lastUserContent());
    }
}

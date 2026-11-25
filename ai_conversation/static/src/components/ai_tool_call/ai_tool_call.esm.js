import {Component, useState} from "@odoo/owl";

/**
 * Collapsible display of a tool call and its result.
 */
export class AiToolCall extends Component {
    static template = "ai_conversation.AiToolCall";
    static props = {
        call: Object,
        result: {type: [Object, {value: null}], optional: true},
    };

    setup() {
        this.state = useState({open: false});
    }

    toggle() {
        this.state.open = !this.state.open;
    }

    formatArguments() {
        return JSON.stringify(this.props.call.arguments || {}, null, 2);
    }

    formatResult() {
        const content = this.props.result && this.props.result.content;
        try {
            return JSON.stringify(JSON.parse(content), null, 2);
        } catch {
            return content || "";
        }
    }

    isPending() {
        return !this.props.result;
    }

    isError() {
        return Boolean(this.props.result && this.props.result.is_error);
    }
}

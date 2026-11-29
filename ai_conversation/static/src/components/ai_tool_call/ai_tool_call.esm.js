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

    toolName() {
        return (
            this.props.call.name ||
            (this.props.result && this.props.result.ai_tool_name) ||
            ""
        );
    }

    formatArguments() {
        const args = this.props.call.arguments || {};
        return typeof args === "string" ? args : JSON.stringify(args, null, 2);
    }

    /**
     * Short one line summary of the arguments, to see what the tool was called
     * with without expanding it.
     */
    argumentsPreview() {
        const args = this.props.call.arguments;
        if (!args || (typeof args === "object" && !Object.keys(args).length)) {
            return "";
        }
        const text = typeof args === "string" ? args : JSON.stringify(args);
        return text.length > 60 ? `${text.slice(0, 60)}…` : text;
    }

    formatResult() {
        const content = this.props.result && this.props.result.ai_content;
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
        return Boolean(this.props.result && this.props.result.ai_is_error);
    }
}

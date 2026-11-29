import {Message} from "@mail/core/common/message_model";
import {fields} from "@mail/core/common/record";
import {patch} from "@web/core/utils/patch";

// Data of the AI conversation messages, sent by the server with the message
patch(Message.prototype, {
    setup() {
        super.setup(...arguments);
        this.ai_role = fields.Attr(false);
        this.ai_content = fields.Attr("");
        this.ai_thinking = fields.Attr("");
        this.ai_tool_calls = fields.Attr([]);
        this.ai_tool_call_id = fields.Attr(false);
        this.ai_tool_name = fields.Attr(false);
        this.ai_is_error = fields.Attr(false);
    },

    /**
     * The result of a tool call is displayed inside the message of the
     * assistant that requested it: it is not listed on its own.
     */
    get aiIsToolResult() {
        return Boolean(
            this.ai_role === "tool" &&
                this.ai_tool_call_id &&
                this.thread &&
                this.thread.messages.some((message) =>
                    (message.ai_tool_calls || []).some(
                        (call) => call.id === this.ai_tool_call_id
                    )
                )
        );
    },

    /**
     * @param {Object} call a tool call of this message
     * @returns {Message|undefined} the message with the result of the call
     */
    aiToolResult(call) {
        return (
            this.thread &&
            call.id &&
            this.thread.messages.find(
                (message) =>
                    message.ai_role === "tool" && message.ai_tool_call_id === call.id
            )
        );
    },
});

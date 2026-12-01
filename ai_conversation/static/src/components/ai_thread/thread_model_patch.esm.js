import {Thread} from "@mail/core/common/thread_model";
import {fields} from "@mail/core/common/record";
import {htmlToTextContentInline} from "@mail/utils/common/format";
import {patch} from "@web/core/utils/patch";

const AI_CONVERSATION = "ai.conversation";

patch(Thread.prototype, {
    setup() {
        super.setup(...arguments);
        this.aiLoading = fields.Attr(false);
        this.aiError = fields.Attr(false);
        // Record of the conversation, to go back to it
        this.ai_res_model = fields.Attr(false);
        this.ai_res_id = fields.Attr(false);
        this.ai_res_name = fields.Attr(false);
    },

    get isAiConversation() {
        return this.model === AI_CONVERSATION;
    },

    /**
     * The messages of an AI conversation are sent to the bot instead of
     * being only posted: the turn of the bot runs on the server and its
     * messages are fetched when it ends.
     */
    async post(body, postData = {}) {
        if (!this.isAiConversation) {
            return super.post(...arguments);
        }
        // The text of the composer keeps the line breaks of the user
        const text = (
            postData.aiText ||
            this.composer.composerText ||
            htmlToTextContentInline(body)
        ).trim();
        const orm = this.store.env.services.orm;
        const temporary = this.store["mail.message"].insert({
            id: this.store.getNextTemporaryId(),
            author_id: this.store.self_partner,
            body,
            date: luxon.DateTime.now(),
            message_type: "comment",
            res_id: this.id,
            model: this.model,
            ai_role: "user",
            isPending: true,
            thread: this,
        });
        this.messages.push(temporary);
        this.aiLoading = true;
        this.aiError = false;
        // Not awaited: the composer is cleared as soon as the message is sent
        this._aiRunTurn(orm, text, body, temporary);
        return temporary;
    },

    async _aiRunTurn(orm, text, body, temporary) {
        try {
            await orm.call(AI_CONVERSATION, "action_send_message", [[this.id], text]);
        } catch (error) {
            // The server rolled the message back: let the user try again
            this.aiError =
                (error && error.data && error.data.message) ||
                (error && error.message) ||
                "Error";
            this.composer.composerText = text;
        }
        temporary.delete();
        await this.fetchNewMessages();
        this.aiLoading = false;
    },
});

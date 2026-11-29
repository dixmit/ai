import {Component, onWillStart, useState} from "@odoo/owl";
import {AiChat} from "../ai_chat/ai_chat.esm";
import {deserializeDateTime} from "@web/core/l10n/dates";
import {useService} from "@web/core/utils/hooks";
import {user} from "@web/core/user";

const FIELDS = [
    "name",
    "bot_id",
    "res_model",
    "res_id",
    "res_name",
    "last_message_date",
];

/**
 * Discuss-like layout: the conversations of the user in a sidebar and the chat
 * of the selected one.
 */
export class AiDiscuss extends Component {
    static template = "ai_conversation.AiDiscuss";
    static components = {AiChat};
    static props = {
        conversationId: {type: Number, optional: true},
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            conversations: [],
            bots: [],
            botId: false,
            activeId: this.props.conversationId || false,
            search: "",
            ready: false,
        });
        onWillStart(async () => {
            this.state.bots = await this.orm.searchRead(
                "ai.conversation.bot",
                [],
                ["name"]
            );
            this.state.botId = this.state.bots.length ? this.state.bots[0].id : false;
            await this.loadConversations();
            if (!this.state.activeId && this.state.conversations.length) {
                this.state.activeId = this.state.conversations[0].id;
            }
            this.state.ready = true;
        });
    }

    domain() {
        return [["user_id", "=", user.userId]];
    }

    async loadConversations() {
        this.state.conversations = await this.orm.searchRead(
            "ai.conversation",
            this.domain(),
            FIELDS,
            {order: "last_message_date desc, id desc"}
        );
    }

    /**
     * Conversations matching the search, in groups: the ones about a record
     * are apart from the general ones.
     */
    groups() {
        const search = this.state.search.trim().toLowerCase();
        const items = this.state.conversations.filter(
            (conversation) =>
                !search || (conversation.name || "").toLowerCase().includes(search)
        );
        const general = items.filter((conversation) => !conversation.res_model);
        const linked = items.filter((conversation) => conversation.res_model);
        return [
            {key: "general", label: "General", items: general},
            {key: "linked", label: "Linked to a record", items: linked},
        ].filter((group) => group.items.length);
    }

    formatDate(conversation) {
        const date = deserializeDateTime(conversation.last_message_date);
        return date.toRelative();
    }

    select(conversation) {
        this.state.activeId = conversation.id;
    }

    async createConversation() {
        const [conversationId] = await this.orm.create("ai.conversation", [
            {bot_id: Number(this.state.botId)},
        ]);
        return conversationId;
    }

    canCreate() {
        return Boolean(this.state.botId);
    }

    async onNew() {
        this.state.activeId = await this.createConversation();
        await this.loadConversations();
    }

    async onArchive(ev, conversation) {
        ev.stopPropagation();
        await this.orm.write("ai.conversation", [conversation.id], {active: false});
        await this.loadConversations();
        if (this.state.activeId === conversation.id) {
            this.state.activeId = this.state.conversations.length
                ? this.state.conversations[0].id
                : false;
        }
    }

    openRecord(ev, conversation) {
        ev.stopPropagation();
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: conversation.res_model,
            res_id: conversation.res_id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

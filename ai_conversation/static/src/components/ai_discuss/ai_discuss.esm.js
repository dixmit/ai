import {Component, onWillStart, useState} from "@odoo/owl";
import {AiChat} from "../ai_chat/ai_chat.esm";
import {Dropdown} from "@web/core/dropdown/dropdown";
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
 * of the selected one. Without ``resModel`` and ``resId`` it lists all the
 * conversations of the user, otherwise only the ones about that record.
 */
export class AiDiscuss extends Component {
    static template = "ai_conversation.AiDiscuss";
    static components = {AiChat, Dropdown};
    static props = {
        resModel: {type: String, optional: true},
        resId: {type: Number, optional: true},
        conversationId: {type: Number, optional: true},
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            conversations: [],
            bots: [],
            botId: false,
            options: [],
            activeId: this.props.conversationId || false,
            search: "",
            ready: false,
        });
        onWillStart(async () => {
            if (this.isRecordMode()) {
                this.state.options = await this.orm.call(
                    this.props.resModel,
                    "get_ai_conversation_options",
                    [[this.props.resId]]
                );
            } else {
                this.state.bots = await this.orm.searchRead(
                    "ai.conversation.bot",
                    [],
                    ["name"]
                );
                this.state.botId = this.state.bots.length
                    ? this.state.bots[0].id
                    : false;
            }
            await this.loadConversations();
            if (!this.state.activeId && this.state.conversations.length) {
                this.state.activeId = this.state.conversations[0].id;
            }
            this.state.ready = true;
        });
    }

    isRecordMode() {
        return Boolean(this.props.resModel && this.props.resId);
    }

    domain() {
        const domain = [["user_id", "=", user.userId]];
        if (this.isRecordMode()) {
            domain.push(
                ["res_model", "=", this.props.resModel],
                ["res_id", "=", this.props.resId]
            );
        }
        return domain;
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
     * Conversations matching the search, in groups: in the full page the ones
     * about a record are apart from the general ones.
     */
    groups() {
        const search = this.state.search.trim().toLowerCase();
        const items = this.state.conversations.filter(
            (conversation) =>
                !search || (conversation.name || "").toLowerCase().includes(search)
        );
        if (this.isRecordMode()) {
            return items.length ? [{key: "all", label: false, items}] : [];
        }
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

    /**
     * With several contexts for the record the user chooses one from a menu.
     */
    hasChoice() {
        return this.isRecordMode() && this.state.options.length > 1;
    }

    newItems() {
        return this.state.options.map((option) => ({
            label: `${option.name} (${option.bot_name})`,
            onSelected: () => this.onNew(option.context_id),
        }));
    }

    async createConversation(contextId) {
        if (this.isRecordMode()) {
            const result = await this.orm.call(
                this.props.resModel,
                "action_open_ai_conversation",
                [[this.props.resId]],
                {force_new: true, context_id: contextId || null}
            );
            return result.conversation_id;
        }
        const [conversationId] = await this.orm.create("ai.conversation", [
            {bot_id: Number(this.state.botId)},
        ]);
        return conversationId;
    }

    canCreate() {
        if (this.isRecordMode()) {
            return this.state.options.length > 0;
        }
        return Boolean(this.state.botId);
    }

    async onNew(contextId) {
        this.state.activeId = await this.createConversation(contextId);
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

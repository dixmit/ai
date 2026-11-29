import {ChatHub} from "@mail/core/common/chat_hub_model";
import {patch} from "@web/core/utils/patch";

// Odoo only restores the windows of the channels: when the hub is loaded again
// (the storage of another tab changed) the open conversations stay open. They
// are not restored after reloading the page.
patch(ChatHub.prototype, {
    async _load() {
        const opened = this.opened
            .filter((cw) => cw.thread?.isAiConversation)
            .map((cw) => cw.thread);
        const folded = this.folded
            .filter((cw) => cw.thread?.isAiConversation)
            .map((cw) => cw.thread);
        await super._load(...arguments);
        const restore = (threads) =>
            threads.map((thread) => this.store.ChatWindow.insert({thread}));
        this.folded = [...this.folded, ...restore(folded)];
        this.opened = [...this.opened, ...restore(opened)];
    },
});

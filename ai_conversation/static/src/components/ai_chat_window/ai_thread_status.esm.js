import {Component} from "@odoo/owl";

/**
 * Feedback of the turn of the bot: the waiting indicator and the error of the
 * last turn. Shown below the messages, in the chat window and in the full page.
 */
export class AiThreadStatus extends Component {
    static template = "ai_conversation.AiThreadStatus";
    static props = {thread: Object};
}

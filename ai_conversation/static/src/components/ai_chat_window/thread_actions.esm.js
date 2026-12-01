import {_t} from "@web/core/l10n/translation";
import {registerThreadAction} from "@mail/core/common/thread_actions";

// Go back to the record of the conversation from its chat window
registerThreadAction("ai-open-record", {
    condition: ({owner, thread}) =>
        Boolean(
            owner.props.chatWindow &&
                thread &&
                thread.isAiConversation &&
                thread.ai_res_model &&
                thread.ai_res_id &&
                thread.ai_res_name
        ),
    icon: "fa fa-fw fa-external-link",
    name: ({thread}) => _t("Open %(name)s", {name: thread.ai_res_name}),
    open: ({owner, thread}) =>
        owner.env.services.action.doAction({
            type: "ir.actions.act_window",
            res_model: thread.ai_res_model,
            res_id: thread.ai_res_id,
            views: [[false, "form"]],
            target: "current",
        }),
    sequence: 10,
    sequenceQuick: 15,
});

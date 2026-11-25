## General conversations

Open *AI Conversations*. Like in Discuss, the sidebar lists your conversations,
the most recent first, and the chat of the selected one is shown next to it.
Use the *+* button to start a new conversation (choosing the bot if there are
several), the search box to find one, and the archive button to hide one.
Conversations about a record are listed apart, with a link to the record.

Tool calls requested by the bot are shown in the conversation and can be
expanded to see their arguments and results. The reasoning of the models
(the text between `<think>` tags, or the reasoning that the provider returns
apart) is hidden under a collapsed *Thinking* toggle and is never sent again to
the provider. A conversation takes its title from its first message. *AI Conversations > Browse* lists them as regular
records.

## Conversations about a record

On a record of a model with a context, an *AI* button appears in the topbar of
the chatter. It opens a dialog with the same sidebar, restricted to your
conversations about that record: resume the last one, switch to another, or
start a new one. If several bots can talk about the record, the *+* button
lets you choose which one to start the conversation with. The data of the record is sent to the AI on every turn, as you
can read it, and it is never stored in the conversation.

## Developers

Models can extend `_ai_conversation_get_context(context)` of `mail.thread` to
add data to the context. The method runs as the current user: do not use
`sudo`.

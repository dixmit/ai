## General conversations

Go to *AI Conversations > New Conversation*, choose a bot and write your
messages. Tool calls requested by the bot are shown in the conversation and
can be expanded to see their arguments and results. Browse your previous
conversations in *AI Conversations > Conversations* and use *Open Chat* to
continue them.

## Conversations about a record

On a record of a model with a context, an *AI* button appears in the topbar of
the chatter. It opens (or resumes) your conversation about that record in a
dialog. The data of the record is sent to the AI on every turn, as you can
read it, and it is never stored in the conversation.

## Developers

Models can extend `_ai_conversation_get_context(context)` of `mail.thread` to
add data to the context. The method runs as the current user: do not use
`sudo`.

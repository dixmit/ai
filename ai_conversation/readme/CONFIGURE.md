## Permissions

Add the users to the group *AI Conversations / AI User* to let them use the
conversations, or *AI Manager* to let them see the conversations of everybody.
Users only see their own conversations.

## Bots

1. Install a module that implements a provider for `ai_connection` and create
   its connection (the API keys are only visible to system administrators).
2. Go to *AI Conversations > Configuration > Bots* and create a bot:
   - the connection to use,
   - an optional system prompt,
   - the tools it can call. Tools are executed as the user who talks to the
     bot, never with more rights,
   - the maximum of tool iterations, to avoid endless tool-calling loops,
   - how the history is truncated before being sent: complete, last messages
     or an approximate token budget,
   - the allowed groups. Leave it empty to let every AI user use the bot,
     otherwise only the users of those groups (or of the groups that imply
     them) can see it and use it. AI managers see all the bots.

## Contexts

To let users talk with the AI from a record, a system administrator creates
a context in *AI Conversations > Configuration > Contexts*:

- a name, the model, and an optional domain that the records must match,
- the bot to use,
- the allowed groups, with the same meaning as in the bots. A context is
  only offered if the user can also use its bot,
- the prompt template. The placeholders `{record_name}`, `{record_data}` and
  `{user_name}` are replaced by plain text, nothing else is evaluated,
- the fields to expose. A user only sends to the AI the fields and the records
  that they can read.

A model can have several contexts, for example with another bot or prompt
depending on the domain. The user chooses which one to use to start each
conversation; the first one that applies to the record (by sequence, the ones
of the current company first) is used by default.

The model must have a chatter (inherit `mail.thread`).

## Markdown

The answers of the bots are shown as markdown if the optional Python package
`markdown` is installed (the same one that `ai_tool` uses to post messages).
Without it they are shown as plain text.

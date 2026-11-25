Generic framework to hold AI conversations in Odoo, standalone or from the
chatter of any record, with tool calling.

- **Bots** define the assistant: connection (provider and model, from
  `ai_connection`), system prompt, allowed tools (from `ai_tool`) and the
  limit of tool iterations.
- **Conversations** store the messages of the user and of the bot as
  messages of the conversation (`mail.thread`), so the standard chatter
  can render them. Tool calls and tool results are stored too.
- **Contextual conversations** can be opened from any record whose model has
  a context configured. The AI only receives the data that the current user
  is allowed to read.

The providers, the tools and the tool-calling loop are the ones of
`ai_connection` and `ai_tool`: this module does not implement any of them.

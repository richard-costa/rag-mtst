# Use conversations

Use the authenticated HTTP API to retain successful question/answer pairs.
`/ask` never stores anything; a service that keeps its own history can
[pass it to `/ask`](#supplying-externally-managed-conversation-history) instead. The CLI and demo
have no conversation interface. Configure generation and index relevant material
before starting.

## 1. Create a conversation

```bash
curl --fail-with-body -X POST http://127.0.0.1:8000/collections/COLLECTION_ID/conversations \
  -H "Authorization: Bearer $RAG_API_KEY"
```

The 201 response contains an `id`. Use it in place of `CONVERSATION_ID` below.
There is no create-request body or user identity; a new conversation has empty
history. The conversation belongs to the collection in the path (`COLLECTION_ID`
is its UUID; see [create a collection](ingest.md#create-a-collection)); every
turn retrieves only from that collection, so use the same collection for all
its requests. Deleting the collection deletes its conversations.

## 2. Submit a question

```bash
curl --fail-with-body http://127.0.0.1:8000/collections/COLLECTION_ID/conversations/CONVERSATION_ID/messages \
  -H "Authorization: Bearer $RAG_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"query":"When is the support desk open?","method":"lexical","limit":3}'
```

The response contains `answer`, retrieved `matches`, and `citations`. Submit
another question to the same URL for history-aware generation. Use explicit
questions: retrieval sees only the current query, not a history-rewritten query.
For example, ask "Where is the support desk?", not just "Where is it?".

You may use the same retrieval and provider/model options as `/ask`. Submit only
questions and supported options: client-supplied `history`, `role`, assistant
messages, and other extra fields are rejected.

## 3. Read or page through history

```bash
curl --fail-with-body 'http://127.0.0.1:8000/collections/COLLECTION_ID/conversations/CONVERSATION_ID/messages?limit=50' \
  -H "Authorization: Bearer $RAG_API_KEY"
```

Each message has a `sequence` number that marks its position in the conversation.
The API returns the newest page first, with messages in that page ordered from
oldest to newest. To fetch earlier messages, pass the page's smallest sequence
number as `before`; the cursor is exclusive. For example, use
`?limit=50&before=51`. Citation numbers are per answer. See
[pagination](../reference/http.md#pagination).

## 4. List and delete conversations

```bash
curl --fail-with-body 'http://127.0.0.1:8000/collections/COLLECTION_ID/conversations?limit=20' \
  -H "Authorization: Bearer $RAG_API_KEY"
curl --fail-with-body -X DELETE http://127.0.0.1:8000/collections/COLLECTION_ID/conversations/CONVERSATION_ID \
  -H "Authorization: Bearer $RAG_API_KEY"
```

Conversations in the collection are listed most recently updated first; page
with `limit` and `offset`. `GET /collections/COLLECTION_ID/conversations/CONVERSATION_ID`
returns one conversation's timestamps. Deletion returns 204; its effects are
listed under [deletion](../concepts/data-model.md#deletion).

## Concurrent turns and retry behavior

Only one turn may run per conversation. A concurrent turn returns 409
immediately, even across API processes; wait for the active turn before
submitting another. Other conversations can run independently. Missing IDs and
IDs from another collection both return 404.

Handled failures and task cancellation leave no partial turn: the user and
assistant messages commit together, including for no-sources answers. A client
timeout does not cancel or confirm the result of a turn. Before retrying, read
the conversation history to check whether the turn was already saved; retrying
a saved turn can create a duplicate and another generation charge. There are no
idempotency keys, automatic retries, turn queue, or streaming.

See [history budget and citation semantics](../concepts/retrieval.md#prompt-budget-for-conversation-history).

## Supplying externally managed conversation history

If the calling service already stores its users' conversations, skip the
conversation endpoints and send recent turns with each `/ask` request:

```bash
curl --fail-with-body http://127.0.0.1:8000/collections/COLLECTION_ID/ask \
  -H "Authorization: Bearer $RAG_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"query":"Is the support desk open on weekends?",
       "history":[{"role":"user","content":"When is the support desk open?"},
                  {"role":"assistant","content":"Weekdays from 9 to 17."}]}'
```

Send complete user/assistant pairs oldest first (field rules in
[HTTP conventions](../reference/http.md#search-and-answers)). The API uses that
list order when building context but does not store these messages or coordinate
concurrent requests. Your service is responsible for constructing and storing
the history and managing concurrency. Retrieval still sees only `query`, so
keep follow-up questions explicit.
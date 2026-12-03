# Search and ask

Index a document first; see [ingest and manage sources](ingest.md). `search`
returns matching passages from the selected collection. `ask` retrieves passages,
then uses a configured generation model to produce an answer. Both return the
matches; `ask` also returns the answer and its citations.
Every request names one collection: the CLI's `--collection` takes a name, UUID,
or UUID prefix ([CLI reference](../reference/cli.md#commands)); HTTP paths take
the UUID ([create a collection](ingest.md#create-a-collection)). How the methods
differ is explained in
[retrieval and answers](../concepts/retrieval.md#search-methods); defaults are
in [configuration](../reference/configuration.md#retrieval).

## Search

=== "CLI"

    ```bash
    uv run rag search "support hours" --collection docs --method lexical --limit 3
    uv run rag search "When can I visit?" --collection docs --method hybrid --limit 3
    ```

=== "HTTP"

    ```bash
    curl --fail-with-body http://127.0.0.1:8000/collections/COLLECTION_ID/search \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -H 'Content-Type: application/json' \
      -d '{"query":"support hours","method":"lexical","limit":3}'
    ```

=== "Python"

    ```python
    from app.retrieval import search

    matches = await search(
        "support hours", collection_id=collection.id, method="lexical", limit=3,
    )
    ```

Lexical search avoids embedding calls.

## Ask

=== "CLI"

    ```bash
    uv run rag ask "When is the support desk open?" --collection docs --method lexical --limit 3
    uv run rag ask "When is the support desk open?" --collection docs --method window --assembly score
    ```

=== "HTTP"

    ```bash
    curl --fail-with-body http://127.0.0.1:8000/collections/COLLECTION_ID/ask \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -H 'Content-Type: application/json' \
      -d '{"query":"When is the support desk open?","method":"lexical","limit":3}'
    ```

=== "Python"

    ```python
    from app.generation import answer

    result = await answer(
        "When is the support desk open?", collection_id=collection.id,
        method="lexical", limit=3,
    )
    ```

Generation settings must be valid even when `ask` finds no passages. This
requires a configured generation model and any credentials required by its
provider. An HTTP request that selects `generation_provider` must also provide
`generation_model`; see
[how to override the answer model for one request](providers.md#override-one-answer-request).
The CLI takes provider and model settings from the environment, not flags.

After settings are validated, if no passages are found, `ask` returns a fixed
no-sources answer without calling the generation model.

To keep question/answer history, use [conversations](conversations.md) instead
of `/ask`, or keep it in your own service and
[send it with each `/ask` request](conversations.md#supplying-externally-managed-conversation-history).

# Ingest and manage sources

Start with the [quickstart](../get-started/quickstart.md). The CLI, API, and
worker must use the same database and staging directory. One worker processes
jobs for all collections. Staged input files are temporary, so keep your
originals.

For local embeddings, run each CLI command with
`uv run --extra local rag ...`. Before using the HTTP examples, export
`RAG_API_KEY`; values in `.env` are not automatically available to your shell.
How collections, sources, and deletion relate is defined in the
[data model](../concepts/data-model.md).

## Create a collection

The quickstart created `docs`; create others the same way. When you create a
collection, it stores the embedding provider and model configured on the
server. Changing the server settings later does not change the collection's
[embedding space](../reference/glossary.md#embedding-space).

=== "CLI"

    ```bash
    uv run rag collection create team-a
    uv run rag collection list
    ```

=== "HTTP"

    The 201 response's `id` is the collection UUID; use it as `COLLECTION_ID`
    below. Names can be shared, so `GET /collections?name=` may return several
    collections.

    ```bash
    curl --fail-with-body http://127.0.0.1:8000/collections \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -H 'Content-Type: application/json' \
      -d '{"name":"team-a"}'
    curl --fail-with-body 'http://127.0.0.1:8000/collections?name=team-a' \
      -H "Authorization: Bearer $RAG_API_KEY"
    ```

=== "Python"

    ```python
    from app.collection import validate_collection_name
    from app.config import Settings
    from app.storage import collections
    from app.storage.database import Database

    settings = Settings.from_environment()
    storage = Database(settings.database_url)
    collection = await collections.create_collection(
        storage,
        name=validate_collection_name("team-a"),
        embedding_provider=settings.embedding_provider,
        embedding_model=settings.embedding_model_name,
    )
    ```

## Rename or delete a collection

HTTP only. Renaming keeps the UUID; deletion effects are listed under
[deletion](../concepts/data-model.md#deletion).

```bash
curl --fail-with-body -X PATCH http://127.0.0.1:8000/collections/COLLECTION_ID \
  -H "Authorization: Bearer $RAG_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"name":"team-b"}'
curl --fail-with-body -X DELETE http://127.0.0.1:8000/collections/COLLECTION_ID \
  -H "Authorization: Bearer $RAG_API_KEY"
```

## Submit a document

=== "CLI"

    ```bash
    uv run rag add docs/assets/sample.md --collection docs
    ```

    The command queues a durable job and waits for completion. To return
    immediately, add `--no-wait` and inspect the returned job UUID:

    ```bash
    uv run rag add docs/assets/sample.md --collection docs --no-wait
    uv run rag job JOB_ID
    ```

    Ctrl+C stops waiting, not the queued job.

=== "HTTP"

    ```bash
    curl --fail-with-body http://127.0.0.1:8000/collections/COLLECTION_ID/sources/file \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -F 'file=@docs/assets/sample.md'
    ```

    A new or matching active job returns 202 with `job_id` and `status_url`.
    Poll that URL with the same bearer token until `completed` or `failed`:

    ```bash
    curl --fail-with-body http://127.0.0.1:8000/jobs/JOB_ID \
      -H "Authorization: Bearer $RAG_API_KEY"
    ```

=== "Python"

    ```python
    from app.ingestion import enqueue_file

    submission = await enqueue_file(
        "docs/assets/sample.md", collection_id=collection.id,
        settings=settings, storage=storage,
    )
    ```

    `submission.job` is `None` when the source was already indexed; otherwise
    the worker processes the job.

If the same file bytes are already indexed with the same embedding provider,
model, and extraction profile, adding the file to another collection creates no
job; it links the existing source. If the extraction profile differs, request
a reindex explicitly: use `--reindex` with the CLI, `reindex=true` with HTTP, or
`reindex=True` with Python. See
[sources and identity](../concepts/data-model.md#sources-and-identity).

For an upload, `409` means the server's embedding provider or model does not
match the collection's fixed embedding space. See
[changing embedding models](providers.md#change-embedding-models-safely).

## Replace an existing index

=== "CLI"

    ```bash
    uv run rag add docs/assets/sample.md --collection docs --reindex
    ```

=== "HTTP"

    ```bash
    curl --fail-with-body 'http://127.0.0.1:8000/collections/COLLECTION_ID/sources/file?reindex=true' \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -F 'file=@docs/assets/sample.md'
    ```

=== "Python"

    ```python
    submission = await enqueue_file(
        "docs/assets/sample.md", collection_id=collection.id, reindex=True,
        settings=settings, storage=storage,
    )
    ```

Reindexing can repeat paid embedding calls. When to reindex and what it
replaces are described under
[reindexing](../concepts/data-model.md#reindexing). Conflicting active
submissions for the same source are rejected rather than running two
incompatible jobs.

## Process scans or page layouts

After [configuring a visual provider](providers.md#enable-visual-extraction):

=== "CLI"

    ```bash
    uv run rag add document.pdf --collection docs --extraction-method visual
    ```

=== "HTTP"

    ```bash
    curl --fail-with-body 'http://127.0.0.1:8000/collections/COLLECTION_ID/sources/file?extraction_method=visual' \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -F 'file=@document.pdf'
    ```

For an already-indexed parser source, also [reindex](#replace-an-existing-index)
for deliberate replacement. Visual supports PDF, DOCX, and PPTX; text/Markdown
use the parser. Native parser errors never trigger automatic visual extraction.
See [formats and limits](../reference/limits.md).

## List and inspect sources

=== "CLI"

    The CLI lists every source, in any collection or none:

    ```bash
    uv run rag sources list
    uv run rag sources list --pending-deletion
    ```

=== "HTTP"

    ```bash
    curl --fail-with-body 'http://127.0.0.1:8000/collections/COLLECTION_ID/sources?limit=20' \
      -H "Authorization: Bearer $RAG_API_KEY"
    curl --fail-with-body 'http://127.0.0.1:8000/sources?pending_deletion=true' \
      -H "Authorization: Bearer $RAG_API_KEY"
    curl --fail-with-body http://127.0.0.1:8000/sources/SOURCE_ID \
      -H "Authorization: Bearer $RAG_API_KEY"
    ```

Listing a collection's sources is HTTP-only.

## Add or remove a source in a collection

HTTP only. Adding links an indexed source without uploading or processing it
again, and restores it from pending deletion; removing deletes only this
collection's link:

```bash
curl --fail-with-body -X PUT http://127.0.0.1:8000/collections/COLLECTION_ID/sources/SOURCE_ID \
  -H "Authorization: Bearer $RAG_API_KEY"
curl --fail-with-body -X DELETE http://127.0.0.1:8000/collections/COLLECTION_ID/sources/SOURCE_ID \
  -H "Authorization: Bearer $RAG_API_KEY"
```

A source left in no collection reports a `delete_after` time; see
[pending deletion](../concepts/data-model.md#pending-deletion).

## Delete a source

HTTP only. Deletion is immediate and removes the source from every collection:

```bash
curl --fail-with-body -X DELETE http://127.0.0.1:8000/sources/SOURCE_ID \
  -H "Authorization: Bearer $RAG_API_KEY"
```

For 409, wait for ingestion to finish. There is no undo: resubmit the original.

## Recover failed or interrupted jobs

Inspect `rag job JOB_ID` or authenticated `GET /jobs/JOB_ID` and safe worker logs.
Fix the reported input, configuration, provider, or infrastructure issue, then
submit the original again explicitly. The worker does not automatically replay
interrupted work or retry generation. If a worker stops updating its
[heartbeat](../reference/glossary.md#heartbeat), another worker marks the job
failed when it next checks it. If no worker is running, pending jobs stay queued.
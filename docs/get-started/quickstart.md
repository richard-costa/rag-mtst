# Quickstart: index, search, ask

Recommended first-use path: index a document, search, and generate a cited answer. No HTTP API or demo needed.

## Before you begin

- A Linux, macOS, or WSL terminal.
- [uv](https://docs.astral.sh/uv/getting-started/installation/).
  The project uses Python 3.14+; uv can install a compatible interpreter.
- Docker with the Compose plugin, installed and **running**.
- An OpenAI API key with access to an answer model. Hosted requests may incur charges.
- Git, to clone the repository in step 1.

No separate `uv sync`, `pip install`, `uv tool install`, or virtualenv activation
is needed. `uv run` prepares the project's environment automatically.

## 1. Get the project

```bash
git clone <repository-url>
cd rag-mtst
```

All subsequent commands run from the repository root.

## 2. Start the local environment

```bash
uv run rag start
```

**First time only:** the command may create a private `.env` template and ask
you to fill in required configuration. Open `.env` and set:

```dotenv
OPENAI_API_KEY=your-private-openai-key
RAG_GENERATION_MODEL=your-available-openai-model
```

Keep the values private; do not commit `.env`. Choose an answer model available
to your account. `RAG_API_KEY` is for the **HTTP server only** and is not needed
for the direct CLI. You can leave it unset while learning the CLI.

Run `uv run rag start` again. A successful run ends with messages like:

```text
PostgreSQL ready.
Migrations complete.
Ingestion worker ready.
```

`rag start` runs PostgreSQL/pgvector in Docker, applies migrations and starts the host worker. Both CLI and worker use the local staging directory.

The first build/download and the first model request can take longer than
subsequent runs.

## 3. Index the sample document

Create a collection, then add the document to it:

```bash
uv run rag collection create docs
uv run rag add docs/assets/sample.md --collection docs
```

There is no default collection. `add`, `search`, and `ask` require `--collection`
with an existing collection's name, UUID, or UUID prefix; see
[collection selection](../reference/cli.md#commands). The `add` command stages
the input and queues a durable job. It waits until the worker
has extracted, chunked, embedded, and indexed the document. Expect progress
through `pending`, `running`, and `completed`, and a final message similar to:

```text
Added sample.md (1 chunks).
```

After indexing completes, adding the same file again to the same collection
with the same embedding provider, model, and extraction profile links the
existing source. The CLI reports that it is already indexed and does not create
another job. If the extraction method or settings differ, request an explicit
reindex. This is **not** a permanent file backup; keep the original document
yourself.

## 4. Search the index

```bash
uv run rag search "support hours" --collection docs
```

You should see the title `sample.md`, a chunk number, and its supporting text.
The default `window` retrieval uses embeddings to find relevant chunks and
includes nearby chunks when available.

## 5. Ask a question

```bash
uv run rag ask "When is the support desk open?" --collection docs
```

Expect an answer based on the sample: **Mondays and Wednesdays, 09:00–12:00**,
followed by a reference to `sample.md`. The model's exact wording is not fixed.

References identify supplied passages, not verified conclusions. See [how it works](../concepts/overview.md).

## 6. Stop, resume, or inspect

```bash
uv run rag status
uv run rag stop
```

`rag stop` stops the background worker and local PostgreSQL container. Indexed
data, conversations, originals, `.env`, and model caches remain available. To
resume later:

```bash
uv run rag start
```

**Only for a deliberate fresh start**, `uv run rag reset` deletes the local
database, indexed content, and conversations after confirmation. See
[local lifecycle](../reference/cli.md#local-lifecycle) before using it.

## If something goes wrong

See [troubleshooting](../guides/troubleshoot.md) and [local lifecycle](../reference/cli.md#local-lifecycle) for the source-checkout and database requirements. For API or production services, see [deploy](../guides/deploy.md).

## Next steps

- [How it works](../concepts/overview.md) — understand the design.
- [Experiments](experiments.md) — start tinkering.
- [Ingest and manage sources](../guides/ingest.md) — reindex, list, and delete documents, including over HTTP.
- [CLI reference](../reference/cli.md) — options for `add`, `search`, `ask`, and jobs.
- Optional visual demo (`demo/README.md`) — see the same pipeline in a browser.

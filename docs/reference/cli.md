# CLI

The installed `rag` command and `python -m app.cli` call application functions
directly. They do not use HTTP or require `RAG_API_KEY`. They do require database,
provider, and shared-input access appropriate to the operation.

```text
rag [--data-dir PATH] COMMAND
```

`--data-dir` precedes the subcommand and must match the worker's staging path. Lifecycle commands reject it; instead set `RAG_DATA_DIR` in `.env` before starting, use consistent configuration, and restart the worker after changes. See `rag --help` or `rag COMMAND --help`.

## Local lifecycle

From a source checkout, use `uv run rag ...` directly; uv prepares the project
environment automatically. Activating `.venv` or optionally installing with
`uv tool install --editable .` also exposes plain `rag`. The CLI reads the
checkout's `.env`,
without overriding variables already exported in the shell. Relative
`RAG_DATA_DIR` paths are resolved against the checkout, so the local worker and
CLI agree. Relative `--data-dir` arguments use the current working directory.

| Command | Behavior |
| --- | --- |
| `rag start` | Check configuration, start only PostgreSQL in Docker, apply migrations, launch a host worker, and wait for readiness |
| `rag status` | Report local PostgreSQL and background worker readiness |
| `rag stop` | Stop the background worker and local PostgreSQL; keep database contents, conversations, originals, `.env`, and model caches |
| `rag reset` | Stop services and delete the local Compose project's database volumes, indexed content, and conversations after typing `RESET`; originals, `.env`, and model caches are kept |
| `rag reset --yes` | Same destructive reset without prompting; use only deliberately |

Reset is for **intentionally disposable development data**, not routine
troubleshooting; afterwards run `rag start` and reindex originals. Do not run
`docker compose down --volumes` or global Docker pruning as a substitute.

Local lifecycle management requires Docker Compose and Linux, macOS, or WSL. It
manages the default database at `127.0.0.1:5432` and uses a dedicated Compose
project name; it does not launch the HTTP API and it does not manage deployed
services. The first `rag start` creates an `.env` template if missing and asks
you to provide credentials/model settings before starting services. Worker logs
are under `.rag-data/local-runtime/worker.log`. The lifecycle manager requires a source checkout; installed wheels without a
checkout can still use ordinary commands against a separately managed backend.

## Commands

| Command | Purpose | Options |
| --- | --- | --- |
| `rag collection create NAME` | Create a collection in the configured embedding space | Name argument |
| `rag collection list` | Print collection UUIDs, names, and embedding provider/model | None |
| `rag sources list` | Print sources in any collection or none, newest first | `--pending-deletion` |
| `rag add FILE` | Queue ingestion; wait by default | `--collection NAME\|ID`, `--reindex`, `--no-wait`, `--extraction-method parser\|visual` |
| `rag job JOB_ID` | Inspect one ingestion job | UUID argument |
| `rag search QUERY` | Print retrieved passages | `--collection NAME\|ID`, `--limit N`, `--method METHOD`, `--window N`, `--assembly document\|score` |
| `rag ask QUESTION` | Generate text and print recognized references | Same options as search |

`add`, `search`, and `ask` require `--collection`: an existing collection's
exact, case-sensitive name, its UUID, or a UUID prefix of at least four
characters. Names may be shared; when one matches several collections the
command exits with code `1` and lists them by 8-character ID prefix and
creation time, so rerun with a prefix. An unknown reference exits with code `1`
and suggests `rag collection create NAME`; there is no default
[collection](../concepts/data-model.md#collections). The option does not
restrict the API or worker. The list commands print at most 100 entries.
Renaming or deleting collections and adding or removing sources in a collection
are HTTP-only.

`METHOD`: `cosine`, `window`, `lexical`, `hybrid`. Limit > 0; window ≥ 0. See [defaults](configuration.md#retrieval) and [search/assembly semantics](../concepts/retrieval.md#search-methods). Quote multiword queries and paths with spaces.

## Ingestion

`add` stages input and submits a durable job. A separate worker must run even
when the CLI waits. `--no-wait` returns after submission. If the file's contents,
embedding provider and model, and extraction profile match an already indexed
source, `add` links that source to the selected collection without creating a
job. The CLI reports that it is already indexed. If the extraction profile
differs, use `--reindex`; see
[source identity and reuse](../concepts/data-model.md#sources-and-identity).
`--reindex` deliberately replaces chunks and embeddings
([reindexing](../concepts/data-model.md#reindexing)).
`--extraction-method` defaults to `parser`; `visual` requires configured tools
and a vision model.

`job` prints status/stage and any sanitized error. It returns a failure code
for a failed job, but pending/running/completed jobs return success. Ctrl+C
while adding stops the wait, not the accepted job.

## Search and answers

`search` prints the source title, zero-based chunk index, score or `context`
label, and passage text. In `window` search, `context` marks a neighboring chunk
added around a seed; that neighbor has no similarity score of its own. No
matches prints a no-matches message. Ask prints generated text and,
when present, recognized references with source and chunk identity. There is no
CLI conversation command, source delete command, or provider/model override
flag; set the environment or use the [HTTP API](http.md). Task examples are in
the [guides](../guides/ingest.md).

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success, unchanged input, successful submission, or a nonfailed inspected job |
| `1` | Handled I/O, input/configuration, database, embedding, generation, or job failure |
| `2` | Argument parsing error or missing command |
| `130` | Interrupted while waiting; accepted work remains available to the worker |

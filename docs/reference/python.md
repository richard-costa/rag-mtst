# Python API

Most public feature functions run asynchronously and must be called from an
async application. `Settings` and a `Database` handle can be supplied explicitly;
`storage=` arguments take `app.storage.database.Database`. Omitted settings come
from the environment. No HTTP credential is required for direct calls.

## Feature entry points

| Module | Symbols | Contract |
| --- | --- | --- |
| `app.config` | `Settings`, `get_settings` | Immutable configuration; `Settings.from_environment()` reads exported variables |
| `app.collection` | `validate_collection_name` | Synchronous; returns the unchanged name or raises `ValueError` |
| `app.ingestion` | `enqueue_file`, `enqueue_bytes` | Submit durable work; return `IngestionSubmission` |
| `app.ingestion` | `add_file`, `add_bytes` | Execute indexing directly; return `IngestionResult` |
| `app.retrieval` | `search` | Validate/select retrieval strategy; return a list of `SearchResult` |
| `app.generation` | `answer` | Retrieve and generate; return `Answer` |
| `app.worker` | `run_once`, `run_worker` | Execute at most one job, or poll until stopped |
| `app.api.main` | `create_app` | Synchronous FastAPI application factory; validates HTTP key at lifespan startup |
| `app.cli` | `main` | Synchronous console entry point; returns exit code |

## Ingestion

Ingestion, `search`, and `answer` require a keyword `collection_id`, which must
be the `uuid.UUID` of an existing collection. There is no default collection,
and results never span collections. Create or look up collections with
`app.storage.collections` ([below](#storage-and-conversations)). An unknown
collection raises `CollectionNotFound`. Before ingestion or non-lexical search,
the collection's embedding provider and model must match the supplied settings.
Otherwise, the operation raises `EmbeddingSpaceMismatch` (a `ValueError`
defined in `app.storage.collections`).

`enqueue_file(path, ...)` and `enqueue_bytes(content, source_name=..., ...)`
accept settings, storage, `reindex`, and `extraction_method`. An
`IngestionSubmission` contains `source` and nullable `job`: null means a matching
source was already indexed and was only added to this collection
([reuse rules](../concepts/data-model.md#sources-and-identity)). Otherwise a
separate worker is required.

`add_file` and `add_bytes` perform awaited extraction/embedding/index replacement
without a queue or permanent original-file archive. `IngestionResult` contains
`source`, `created`, and `chunk_count`; unchanged direct ingestion has
`created=False` and `chunk_count=0`. Reindex retains source identity.

## Retrieval and generation

```python
from app.config import Settings
from app.generation import answer
from app.retrieval import search
from app.storage import collections
from app.storage.database import Database

async def inspect_sources():
    settings = Settings.from_environment()
    storage = Database(settings.database_url)
    collection = next(iter(await collections.find_collections(storage, "docs")), None)
    if collection is None:
        collection = await collections.create_collection(
            storage,
            name="docs",
            embedding_provider=settings.embedding_provider,
            embedding_model=settings.embedding_model_name,
        )
    matches = await search(
        "support hours", collection_id=collection.id, method="lexical", limit=3,
        settings=settings, storage=storage,
    )
    result = await answer(
        "When is the support desk open?", collection_id=collection.id,
        method="lexical", settings=settings, storage=storage,
    )
    return matches, result
```

`search` and `answer` accept `assembly="score"` or `"document"` (default) in window mode; see [ordering semantics](../concepts/retrieval.md#search-methods).

`SearchResult` contains `source_id`, `source_title`, `source_reference`,
`chunk_index`, `content`, and nullable `score`, with the same meaning as the
[HTTP fields](http.md#search-and-answers).

`Answer` contains `text`, `matches`, and `citations`; HTTP names
`text` as `answer`. `Citation` records the supplied passage and its source identity,
reference (`source_reference`), chunk index, and truncation flag. `EmbeddingError` and `GenerationError`
report handled provider failures.

`answer(..., history=messages)` accepts ordered `role`/`content` messages (e.g. stored `Message` records); see [history semantics](../concepts/retrieval.md#prompt-budget-for-conversation-history).

## Extraction and chunking

| Module | Symbols | Contract |
| --- | --- | --- |
| `app.extraction` | `extract_source`, `get_extraction_profile` | Explicit `parser`/`visual` selection and duplicate-profile identity |
| `app.extraction.parser` | `ExtractedContent`, `ExtractedPage` | Extracted text/profile and optional ordered page/slide records |
| `app.chunking` | `chunk_markdown` | Structural Markdown chunks; explicit soft word budget |
| `app.embeddings` | `prepare_chunks_for_embedding`, `embed_texts` | Fit local chunks before embedding; reject oversized direct local inputs |

`ExtractedContent.from_pages` validates ordered contiguous one-based page/slide
records, including blanks. Passing pages into chunking preserves known body
provenance. Native parsing leaves unknown page numbers unset. Local token slices
inherit parent-body ranges rather than claiming exact slice pages.

## Storage and conversations

`Database(database_url)` from `app.storage.database` manages database
connections.

| Module | Responsibility |
| --- | --- |
| `app.storage.records` | Collection, source, chunk, job, conversation, message, and turn dataclasses |
| `app.storage.collections` | Collection creation, lookup, renaming, deletion, and collection exceptions |
| `app.storage.documents` | Source library, collection membership, pending-deletion purge, chunk persistence, lexical/vector search, and chunk windows |
| `app.storage.jobs` | Durable job submission, claims, progress, failure, and atomic completion |
| `app.storage.conversations` | Conversation management, history, locked turns, and conversation exceptions |

Ordinary indexing, search, and generation should use feature functions rather
than reimplement their SQL workflows. Every function below takes the database
handle first; IDs are `uuid.UUID`:

| Function | Contract |
| --- | --- |
| `collections.create_collection(..., name=, embedding_provider=, embedding_model=)` | New `Collection`; names need not be unique. Validate the name with `validate_collection_name` first |
| `collections.get_collection(..., collection_id)` | `Collection`, or `None` |
| `collections.find_collections(..., reference, limit=10)` | Collections whose exact name, full UUID, or UUID prefix (at least 4 characters) matches, oldest first |
| `collections.list_collections(..., name=None, limit=50, offset=0)` | `Collection` records in name order |
| `collections.rename_collection(..., collection_id, name)` | Renamed `Collection`; raises `CollectionNotFound` |
| `collections.delete_collection(..., collection_id)` | Deletes conversations and source links; raises `CollectionNotFound` or `CollectionBusy` |
| `documents.list_sources(..., pending_deletion=False, limit=50, offset=0)` | All `SourceSummary` records, newest first, with `chunk_count` |
| `documents.list_collection_sources(..., collection_id, limit=50, offset=0)` | A collection's sources, most recently added first |
| `documents.get_source(..., source_id)` | `SourceSummary`, or `None` |
| `documents.add_collection_source(..., collection_id, source_id)` | Links an existing source and clears `delete_after`; raises `CollectionNotFound`, `SourceNotFound`, or `EmbeddingSpaceMismatch` |
| `documents.remove_collection_source(..., collection_id, source_id)` | Unlinks the source; raises `SourceNotFound` if it is not in the collection |
| `documents.delete_source(..., source_id)` | Deletes source, chunks, and jobs from every collection; raises `SourceNotFound` or `SourceBusy` |
| `conversations.create_conversation(..., collection_id)` | New `Conversation` |
| `conversations.list_conversations(..., collection_id, limit=50, offset=0)` | `Conversation` records, most recently updated first |
| `conversations.get_conversation(..., collection_id, conversation_id)` | `Conversation`, or `None` |
| `conversations.delete_conversation(..., collection_id, conversation_id)` | Deletes conversation and messages; raises `ConversationNotFound` or `ConversationBusy` |
| `conversations.list_messages(..., collection_id, conversation_id, limit=50, before=None)` | Ascending sequence history from the selected page |
| `conversations.conversation_turn(..., collection_id, conversation_id, question)` | Async context manager for one locked turn; see below |

Use `conversation_turn` as an async context manager. It locks the conversation
and provides recent `history`. Generate the answer inside the context, then
assign `turn.answer` and `turn.citations`. Exiting normally saves both messages
in one transaction; an exception or cancellation saves neither.
`ConversationBusy` reports overlapping turns; `ConversationNotFound` covers
missing and other-collection conversations. `delete_source` does not remove staged
files itself; call `app.ingestion.cleanup_ingestion_inputs` first, as the HTTP
endpoint does.

The transaction and database connection remain open during retrieval/generation.
There is no connection pool. See [internals](../contributing/internals.md#transactions-and-locking)
and the source definitions for complete signatures and internal record fields.
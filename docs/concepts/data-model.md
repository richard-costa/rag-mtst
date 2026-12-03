# Data model and lifecycle

This page explains what RAG-MTST stores, how records relate, and what happens
when they change or are deleted. Most records use server-generated UUIDs. The
collection-to-source relationship is identified by the collection ID and source
ID together. Names, filenames, and references serve as descriptive labels. The
authoritative schema is `migrations/versions/0001_initial.py`.

## Entities

The diagram shows keys and identifying columns only.

```mermaid
---
config:
    er:
        useMaxWidth: true
---
erDiagram
    direction TB
    collections ||--o{ collection_sources : contains
    sources ||--o{ collection_sources : "appears in"
    collections ||..o{ conversations : scopes
    sources ||..o{ chunks : contains
    sources ||..o{ ingestion_jobs : tracks
    ingestion_jobs ||--o| ingestion_job_inputs : has
    conversations ||..o{ messages : contains

    collections {
        uuid id PK
        text name "indexed, not unique"
        text embedding_provider
        text embedding_model
    }
    collection_sources {
        uuid collection_id PK, FK
        uuid source_id PK, FK
        timestamptz added_at
    }
    sources {
        uuid id PK
        text content_hash
        text embedding_provider
        text embedding_model
        text reference
        timestamptz delete_after "pending deletion"
    }
    chunks {
        uuid id PK
        uuid source_id FK
        integer chunk_index
        vector embedding
        tsvector search_vector "generated"
    }
    ingestion_jobs {
        uuid id PK
        uuid source_id FK
        text status
        uuid claim_token
    }
    ingestion_job_inputs {
        uuid job_id PK, FK
        text input_path "temporary file path"
    }
    conversations {
        uuid id PK
        uuid collection_id FK
    }
    messages {
        uuid id PK
        uuid conversation_id FK
        integer sequence
        jsonb citations "saved snapshots"
    }
```

| Table | Purpose |
| --- | --- |
| `collections` | Named source groups with a fixed embedding provider/model |
| `collection_sources` | Which collections contain which sources |
| `sources` | Shared source identity, embedding space, descriptive origin reference, and pending-deletion time |
| `chunks` | Extracted text, metadata, embeddings, and indexed search text |
| `ingestion_jobs` | Durable status, progress, ownership, and heartbeats |
| `ingestion_job_inputs` | Temporary file path and nonsecret queued configuration |
| `conversations` | Collection-owned conversation records |
| `messages` | Ordered turns and saved citation snapshots |

Foreign keys use `ON DELETE CASCADE`[^cascade]. Chunks and jobs belong to sources, not
collections; a source reaches collections only through `collection_sources`.
Uniqueness constraints include
`sources(content_hash, embedding_provider, embedding_model)`,
`chunks(source_id, chunk_index)`, and `messages(conversation_id, sequence)`.
A partial unique index[^partial-index] allows at most one pending or running job per source.

[^cascade]: PostgreSQL deletes rows that reference the deleted row. In this schema, deleting a source also deletes its chunks and jobs.

[^partial-index]: A partial unique index enforces uniqueness only for rows matching a condition. Here, it limits each source to one pending or running job.

## Collections

A collection is a named group of sources. It is created explicitly
(`rag collection create NAME` or `POST /collections`); there is no default
collection, and `rag start` creates none. Its UUID never changes.

The name is a mutable display label, not an identity: several collections may
share one, and renaming keeps the UUID, sources, and conversations. Names are
case-sensitive, nonempty, at most 255 characters, without control characters or
leading/trailing whitespace; slashes are allowed because names never appear in
paths. HTTP paths take the UUID; `GET /collections?name=NAME` returns every
collection with that name. The CLI also accepts names and UUID prefixes; see
[`--collection`](../reference/cli.md#commands).

Search, answers, and conversations use exactly one collection; there is no
cross-collection search. A collection is not an access-control boundary; see
[trust boundary](security.md#trust-boundary).

## Sources and identity

A source can belong to many collections. Each source row has a UUID; RAG-MTST
deduplicates file content using this tuple:
`(SHA-256(file_bytes), embedding provider, embedding model)`:

- In the same embedding space, a different filename for identical bytes does
    not create another source.
- Different bytes create a new source, not a version of the old one.
- Submitting bytes already indexed in the collection's embedding space, with a
    matching [extraction profile](indexing.md#extraction-methods-and-reuse-rules),
  in this or any other collection, only adds the source to the collection; no
  job, extraction, or embedding call is made.

`sources.reference` is descriptive origin metadata (currently the filename), not
an identity or fetch instruction; see the
[reference contract](../reference/http.md#citations-and-references). Original
bytes are not archived: staged inputs are temporary, so keep originals
elsewhere.

## Embedding spaces

Each collection fixes the server's embedding provider and model at creation;
they never change. Uploading into a collection, adding a source to it, and
non-lexical search in it are refused (HTTP 409, Python
`EmbeddingSpaceMismatch`) when the server's or the source's provider/model
differs from the collection's, so vectors from different models are never
mixed. Lexical search works regardless.

The vector column can hold different dimensions; provider/model tags separate
embedding spaces. Model revisions or endpoint deployments under the same name
are **not** tracked: reindex deliberately after such a change. A different
provider/model needs a new collection; see
[change embedding models](../guides/providers.md#change-embedding-models-safely).

## Reindexing

Reindexing is explicit; existing indexes are never rebuilt automatically. It
keeps the source ID and atomically replaces the source's chunks and vectors for
every collection containing it. Successful replacement changes chunk IDs; a
failed reindex keeps the earlier chunks searchable. It can repeat paid
embedding or visual calls.

Reindex after changing extraction profiles or chunking settings, or after an
embedding deployment/revision change under the same model name. Duplicate
submissions without `reindex` do not rebuild vectors. There are no historical
index versions.

## Ingestion jobs

A job belongs to its source, and one worker processes jobs from all
collections. A completed index serves every collection containing the source.

```mermaid
---
config:
  state:
    useMaxWidth: false
---
stateDiagram-v2
	[*] --> pending: Submission accepted
	pending --> running: Worker claims job
	running --> completed: Index replacement and job completion commit
	running --> failed: Error, timeout, or interruption
	completed --> [*]
	failed --> [*]
```

Running stages: `extracting`, `chunking`, `embedding`, `storing`. Matching
active submissions reuse the existing job; conflicting active submissions are
rejected. Failed or interrupted jobs are never replayed automatically, because
provider calls can incur costs; resubmission creates a new job. A job has at
most one staged-input record, cleared after terminal input cleanup. Worker
execution is described in [internals](../contributing/internals.md#ingestion-guarantees).

## Conversations and messages

A conversation belongs to one collection, and every turn retrieves only from
it. Messages are ordered by `sequence`; a successful turn commits the user and
assistant messages together. Assistant messages save citation snapshots as
JSONB, not live chunk references, so reindexing or deleting a source does not
change saved evidence. See
[conversation semantics](retrieval.md#prompt-budget-for-conversation-history).

## Deletion

| Action | Effect |
| --- | --- |
| Remove a source from a collection | Deletes only that link; other collections keep the source |
| Delete a collection | Deletes its conversations and links, not its sources; refused while a conversation turn in it is running |
| Delete a source | Immediate: removes it from every collection with its chunks and job history; refused while a job is pending or running or a staged input remains; no undo |
| Delete a conversation | Deletes all its messages; refused while a turn is running; no undo |

Any of these that leaves a source in no collection makes it
[pending deletion](#pending-deletion). Saved citation snapshots are never
changed by deletion.

### Pending deletion

When a source is removed from its last collection, `delete_after` is set to 30
days later. The database trigger `collection_sources_schedule_unlinked` sets
this date for every removal, including removals caused by deleting a collection
or by direct SQL. This 30-day period is fixed.

If the source is added to a collection again, or the same file is uploaded,
before that date, `delete_after` is cleared and the source is retained. After
the date passes, a worker poll deletes it unless it has active ingestion or
staged input. List pending sources with `rag sources list --pending-deletion` or
`GET /sources?pending_deletion=true`.

There is no other automatic retention policy and no general orphan-file sweep.

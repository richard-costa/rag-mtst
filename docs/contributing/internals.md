# Internals

Implementation boundaries and consistency guarantees for contributors. Records
and lifecycle rules are in the [data model](../concepts/data-model.md); the
module map is in [develop and test](develop.md#code-ownership-map).

## Component boundaries

The CLI calls feature functions directly; FastAPI wraps the same functions. PostgreSQL provides storage and the durable queue; a separate worker executes jobs. No broker, ORM or service/repository framework. See [HTTP package boundaries](develop.md#http-package-boundaries).

```mermaid
---
config:
    flowchart:
        useMaxWidth: true
---
flowchart TB
    subgraph db["db: PostgreSQL + pgvector"]
        queue[(Ingestion job queue)]
        documents[(Indexed sources and chunks)]
    end
    migrate["migrate: One-shot schema setup"] -.->|Applies schema| db
    http[HTTP client] --> api["app: FastAPI"]
    cli[Local CLI] --> submission[Ingestion submission]
    api --> submission
    submission --> queue
    submission --> staging[Shared input directory]
    queue --> worker["worker: Ingestion supervisor"]
    staging --> worker
    worker --> indexing["Per-job child: extraction, chunking, embeddings"]
    indexing --> documents
    indexing -.->|Visual DOCX/PPTX conversion only| office["office: Optional converter"]
    api --> retrieval[Retrieval]
    cli --> retrieval
    documents -->|Ranked chunk windows| retrieval
    retrieval --> context[Bounded context]
    context --> generation[Answer generation]
    generation --> answer[Answer + citations]
```

**Local development:** `rag start` manages PostgreSQL in Docker and launches
the worker on the host. Its per-job child processes also run on the host.
The API, when needed, is started separately on the host. The CLI, API, and
worker share the local staging directory.

**Compose reference setup:** `app` (the API) and `worker` run in separate
containers using the same application build configuration. The long-running
worker starts a supervised child process for each claimed ingestion job;
those children run inside the worker container, not the API container.
The API submits durable jobs to PostgreSQL, and both containers access staged
inputs through the shared `rag-data` volume. See
[Compose services](../guides/deploy.md#compose-services) for the service
inventory, volumes, and startup order.

**Deployed backend:** The API and worker must see staged inputs at the **same
filesystem path**. The infrastructure team owns that shared storage, database
connectivity, process supervision, and ingress. The standard backend image
does not include the educational browser demo.

Python callers can also invoke direct indexing functions without submitting
an asynchronous job. See the [Python API](../reference/python.md#ingestion).

## Ingestion guarantees

Submission writes a complete staged input, then transactionally records the
source, its collection link, job, extraction profile, and nonsecret settings.
Credentials come from the worker at execution.

The worker claims pending jobs atomically with an ownership token and runs each
in a supervised child process. Heartbeats detect lost execution; a stale
heartbeat fails the job on a later poll (see
[worker limits](../reference/limits.md#worker-and-model-context)). Revoked or
stale claims cannot commit another worker's job. Each poll runs, in order:
fail stale jobs, clean finished staged inputs, purge sources whose
pending-deletion time has passed, then claim one job.

The worker prepares the **entire replacement index** before one transaction
inserts the replacement chunks and marks the owned job completed, so a failed
reindex preserves the earlier searchable chunks.

Terminal inputs are removed, with cleanup retried by later polls. A recorded
input path outside the staging directory is never deleted: cleanup logs the job
ID and clears the reference so it cannot stop the worker or block source
deletion. If a submission has an uncertain database outcome, it may leave an
unreferenced file rather than risk deleting an accepted input.

## Transactions and locking

Database operations receive a `Database` handle explicitly rather than
using a central persistence gateway. Transactions are owned by the workflow
that needs atomicity; the job-completion path writes through its existing
connection. There is no application-wide connection pool.

Source deletion locks the source row, the same lock job submission takes, and
refuses while a job is pending or running or a staged input is still on disk.
The cascade then removes chunks, jobs, and job inputs together, so deletion
never races a worker or orphans a staged file it knows about. Linking a source
to a collection takes the same row lock and clears `delete_after`; the
pending-deletion purge skips locked rows and sources with active work or staged
inputs, so it never deletes a source being added again.

## Conversation transactions

Each conversation turn locks its conversation row within the collection.
`NOWAIT` means the request returns immediately if another turn already holds the
lock; it does not wait in a queue. A missing conversation, or one in another
collection, returns **404**; a conversation already processing a turn returns
**409**. Deletion takes the same lock, so it also returns 409
rather than removing a conversation mid-turn; deleting a collection does the same
for all its conversations. The lock remains held through
retrieval and model generation, so long provider calls also occupy a database
connection.

```mermaid
---
config:
    sequence:
        useMaxWidth: true
---
sequenceDiagram
    actor Client
    participant API
    participant DB as PostgreSQL
    participant Answer as Retrieval and generation
    Client->>API: Submit conversation question
    API->>DB: Begin transaction and lock conversation NOWAIT
    Note over API,DB: Missing returns 404 and busy returns 409
    DB-->>API: Recent message history
    Note over API,DB: Connection and lock remain held
    API->>Answer: Current question + recent history
    alt Answer succeeds
        Answer-->>API: Answer + citation snapshots
        API->>DB: Insert both messages and commit
        API-->>Client: Answer, matches, and citations
    else Generation fails or task is cancelled
        API->>DB: Roll back without saving either message
    end
```

Both messages and citation snapshots commit atomically; failure or cancellation rolls back both. See [history budget](../concepts/retrieval.md#prompt-budget-for-conversation-history) for retrieval and generation semantics.

**A client timeout is not proof of server cancellation.** A turn may have
committed after the client disconnected; see
[conversation recovery](../guides/conversations.md#concurrent-turns-and-retry-behavior).

# HTTP conventions

Rules shared by every endpoint. Parameters, request and response schemas, and
per-endpoint status codes are in the [endpoint reference](endpoints.md), which
renders the same OpenAPI document the running API serves. Resources and their
lifecycle are defined in the [data model](../concepts/data-model.md).

## Base URL and authentication

Base URL in local examples: `http://127.0.0.1:8000`. All application operations
require `Authorization: Bearer <RAG_API_KEY>`; the token reaches every
collection (see [trust boundary](../concepts/security.md#trust-boundary)).
There is no streaming response or per-user identity.

The running application serves exact schemas at `/openapi.json`, Swagger UI at
`/docs`, and ReDoc at `/redoc`. These schema routes require no token; restrict
them at the proxy if necessary. See
[running the API](../contributing/develop.md#run-the-api-alongside-the-local-manager)
and [configuration](configuration.md) for prerequisites.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/collections` | Create a collection (201) |
| GET | `/collections` | List collections, optionally by exact `name` |
| GET | `/collections/{collection_id}` | Read a collection |
| PATCH | `/collections/{collection_id}` | Rename a collection |
| DELETE | `/collections/{collection_id}` | Delete a collection (204) |
| GET | `/sources` | List all sources, or only those pending deletion |
| GET | `/sources/{source_id}` | Read a source |
| DELETE | `/sources/{source_id}` | Delete a source from every collection (204) |
| GET | `/jobs/{job_id}` | Read ingestion job status |
| POST | `/collections/{collection_id}/sources/file` | Submit a document for indexing (202, or 200 if unchanged) |
| GET | `/collections/{collection_id}/sources` | List the collection's sources |
| PUT | `/collections/{collection_id}/sources/{source_id}` | Add an existing source to the collection |
| DELETE | `/collections/{collection_id}/sources/{source_id}` | Remove a source from the collection |
| POST | `/collections/{collection_id}/search` | Search source passages |
| POST | `/collections/{collection_id}/ask` | Generate a cited answer |
| POST | `/collections/{collection_id}/conversations` | Create a conversation (201) |
| GET | `/collections/{collection_id}/conversations` | List conversations |
| GET | `/collections/{collection_id}/conversations/{conversation_id}` | Read a conversation |
| DELETE | `/collections/{collection_id}/conversations/{conversation_id}` | Delete a conversation (204) |
| GET | `/collections/{collection_id}/conversations/{conversation_id}/messages` | List conversation messages |
| POST | `/collections/{collection_id}/conversations/{conversation_id}/messages` | Generate a conversation turn |

Task-oriented examples are in the [guides](../guides/ingest.md).

## Path IDs

Every path ID is a UUID. Collection-scoped routes take the collection's UUID
under `/collections/{collection_id}`; names never appear in paths.
Authentication is checked first (401), then a non-UUID ID returns 422 and an
unknown ID 404. A source or conversation outside the requested collection is
also 404.

## Pagination

List endpoints share the same paging parameters:

| Parameter | Default | Contract |
| --- | --- | --- |
| `limit` | `50` | Integer from 1 through 100 |
| `offset` | `0` | Nonnegative number of items to skip |

Conversation messages use `before` instead of `offset`. Pass a message's
`sequence` number as `before` to request older messages; that message is
excluded from the results. Without `before`, the API returns the newest page.
Each page is ordered from oldest to newest.

## Additional API response behavior

Behavior the OpenAPI schemas do not make obvious.

### Upload

The upload is `multipart/form-data` with a `file` part and a filename;
supported formats are in [formats and limits](limits.md#document-formats).
OpenAPI declares the default 202; the unchanged 200 is an additional runtime
response. An upload response with `202` means a job was queued or an active job
was reused; indexing may still be in progress. Poll `status_url`
(`/jobs/{job_id}`) with the same token. When an upload returns `200`, the file
is already indexed with a matching embedding space and extraction profile. The
API links the existing source to the collection without creating a job;
`job_id` and `status_url` are null. See
[source identity and reuse](../concepts/data-model.md#sources-and-identity).
Conflicting active jobs return 422. Accepted extraction/provider failures are
reported by the job rather than by the upload response.

### Sources and jobs

`SourceDetailsResponse.title` is a display label derived from `reference`;
`chunk_count` is zero before the first index completes; `delete_after` is set
only while no collection contains the source. Content hashes and collection
memberships are not returned.

In `JobResponse`, stage, progress/counters, error, and timestamps other than
creation may be null. Errors are sanitized; paths, settings, contents,
credentials, and claim tokens are not returned.

### Search and answers

Search and answer requests share the retrieval fields; null or omitted values
use the [configured defaults](configuration.md#retrieval). Lexical search does
not call embeddings; the other methods return 409 on an embedding-space
mismatch with the collection. In window mode `limit` counts seeds, so more
matches than `limit` can be returned; `score` is null for added neighbors and
is not comparable across methods ([search methods](../concepts/retrieval.md#search-methods)).

Answer requests (`/ask` and conversation turns) require generation
configuration even without matches. Selecting `generation_provider` requires
`generation_model`; see
[override one answer request](../guides/providers.md#override-one-answer-request).
`/ask` `history` takes at most 20 `{role, content}` messages, oldest first, as
complete `user`/`assistant` pairs with nonblank content; a lone question, wrong
order, blank content, unknown roles, or extra fields return 422 before any
provider call. Conversation turns reject `history`, `role`, and other extra
fields: the server owns their history.

`AskResponse.matches` holds all original retrieval results and can exceed the
bounded model context; `citations` holds only recognized references to passages
actually supplied to the model. With no matches, the answer is a fixed English
no-sources message with empty arrays, without a generation call. Unknown
citation IDs or empty answer text cause 502. What a citation does and does not
establish is described in
[retrieval and answers](../concepts/retrieval.md#citation-semantics-and-limitations).

### Citations and references

Citation `content` is the exact supplied passage; the final passage can be
shortened and marked `truncated`. Citations stored in conversation messages are
snapshots: later reindexing or source deletion does not change them. User
messages have empty citations.

`source_reference` (and a source's `reference`) is descriptive origin metadata,
such as a filename, URL, or external record identifier. It is not necessarily
unique or accessible, and the backend does not use it to fetch the source.
Current file ingestion supplies the filename; URLs or external IDs could use
the same column without schema changes, but no URL or other connector ingestion
is implemented. `source_title` is a computed display label: file references use
their basename, while non-file references are preserved in full.

## Errors

| Status | Contract |
| --- | --- |
| 401 | Missing, malformed, or invalid bearer credentials; `WWW-Authenticate: Bearer` |
| 404 | Collection, source, job, or conversation not found; a source or conversation outside the requested collection is not found |
| 409 | [Embedding-space](../concepts/data-model.md#embedding-spaces) mismatch; source deletion attempted while a job is pending or running or staged input remains; or a conversation turn is already running ([recovery](../guides/conversations.md#concurrent-turns-and-retry-behavior)) |
| 422 | Request validation (including a non-UUID path ID or invalid collection name) or handled input/configuration errors |
| 502 | Handled embedding/generation failures, including invalid generated output |
| 500 | Unhandled failures, including database/infrastructure errors |

Handled application errors use `{"detail":"..."}`; FastAPI validation errors use
an array under `detail`. Environment errors can prevent startup. Provider failures
do not trigger automatic generation retries or silent provider fallback. Client
retries can repeat billable work.
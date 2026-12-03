# Security and privacy

RAG-MTST is a pre-release service for deployments where API callers are trusted.
Before deployment, decide how it will be hosted and who is responsible for
network access, HTTPS, secrets, monitoring, backups, and data retention. See the
[deployment guide](../guides/deploy.md) for the required components.

## Trust boundary

The HTTP API uses one shared bearer token for all collections. Collection IDs
determine which collection a request uses for search and conversations; they do
not limit which collections the token holder can access. The `/collections`,
`/sources`, and `/jobs` routes operate across collections. Sources are shared,
so one source can appear in several collections. Deployments needing per-user or
per-team access must put an authenticating gateway in front that authorizes
which collections and routes each caller may use; never expose the API directly
to untrusted users. There are no per-user roles, revocation, rate limits, or
PostgreSQL row-level security. CLI/Python callers rely on host/database access
rather than the HTTP token. Token format and rotation are described in
[configuration](../reference/configuration.md#core-settings).

`/docs`, `/redoc`, and `/openapi.json` are public schema metadata endpoints;
protect them at your ingress if needed. Limit network access, apply TLS,
rotate/store keys appropriately, and consider cost/abuse limits before deployment.
Bind development servers to loopback.

## Provider data flow

When hosted embeddings are used, document chunks and search queries are sent to
the selected embedding provider. Answer generation sends selected passages,
the question, and any supplied recent conversation history to the selected
generation provider. Visual extraction sends document page images to the
selected vision model. Provider retention and spending policies are external;
obtain permission and configure provider-side controls before using private
material.

Treat document text, model output, and conversation history as potentially
unreliable input. A document can contain [prompt injection](../reference/glossary.md#prompt-injection):
instructions intended to influence the model's behavior. Citation checks
confirm that referenced passages were supplied to the model; they do not prove
an answer is true or prevent prompt injection. See
[citation semantics and limitations](retrieval.md#citation-semantics-and-limitations).

## Stored data and retention

Records, deletion, and pending deletion are defined in the
[data model](data-model.md#deletion). Privacy-relevant consequences:

- PostgreSQL stores source metadata, extracted chunks,
  [embeddings](../reference/glossary.md#embedding), job states, conversation
  messages, and [citation snapshots](../reference/glossary.md#citation-snapshot).
- Input files are **temporary staging data**, not an archive; original files
  must be stored elsewhere.
- Removing a source from its last collection does not erase it: its text and
  vectors remain for 30 days of
  [pending deletion](data-model.md#pending-deletion). Delete the source to
  remove it immediately.
- Saved citation snapshots copy passage text into messages and persist after
  reindexing or source deletion; delete the conversation (or its collection) to
  remove them.
- Worker failure can leave pending jobs or staged files that need inspection.
  There is no general orphan-input sweep or automatic paid-job replay.

For a deployed system, coordinate database and pending staged-input backups;
restoring only the database cannot recover missing staged inputs. For local
development data, `rag stop` preserves everything and `rag reset` deletes the
local database; see [local lifecycle](../reference/cli.md#local-lifecycle).

## Reporting issues

Share sanitized IDs, job stages, timings, and safe error categories. Do not
publish document text, prompts, provider payloads, access tokens, or credentials
in issue reports.

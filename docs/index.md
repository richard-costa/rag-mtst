# RAG-MTST documentation

This documentation is for developers who build on or operate RAG-MTST. To use
the CLI, start PostgreSQL and the ingestion worker.

This is pre-release software intended for trusted API callers. Sources are
grouped into collections, but one shared API key can access every collection. Read
[security and privacy](concepts/security.md) before deploying it.

- [Quickstart](get-started/quickstart.md): index, search, and ask from the CLI.
- [Data model and lifecycle](concepts/data-model.md): collections, sources,
  jobs, conversations, and deletion.
- [Guides](guides/ingest.md): ingest, search, conversations, providers, and
  deployment, with CLI, HTTP, and Python examples.
- [HTTP conventions](reference/http.md) and
  [endpoint reference](reference/endpoints.md).

Optional: browser demo (`demo/README.md`).

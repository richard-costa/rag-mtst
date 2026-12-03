# Optional visual demo

The demo uses the real FastAPI backend. Complete the [CLI quickstart](../docs/get-started/quickstart.md) first.

## Run

In the repo root, set a private `RAG_API_KEY` in `.env` (the direct CLI
doesn't need this HTTP token). Ensure `uv run rag start` has already succeeded.

In a separate terminal:

```bash
uv run --env-file .env uvicorn demo.server:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/demo/>. Enter the **application API token**, not
your OpenAI/provider key. The token stays in page memory and is sent in the
same-origin bearer header; provider credentials remain server-side. Keep the
demo server on localhost.

The demo supports document upload, extraction mode selection, indexing status,
search, stateless question answering, and citation inspection. Expand
**Retrieval settings** to compare window, cosine, lexical, and hybrid search
or change the result limit and neighboring window size. Unset options use
the backend defaults. Scores are method-specific, not probabilities.
**Load collections** fills the **Collection** dropdown (names with a short ID,
since names may repeat); the selected collection is used for uploads,
searches, and answers. **Create collection** creates one named in **New
collection name** and selects it.

Hosted calls may incur charges; explicit visual extraction sends page images to the configured provider.

It does not support conversation history, user accounts, document lifecycle
management, or local service startup/shutdown.

Ctrl+C stops only the demo. `uv run rag stop` stops PostgreSQL and worker without deleting indexed data.

## Related documentation

- [What the system does](../docs/concepts/overview.md)
- [Compare retrieval from the CLI](../docs/get-started/experiments.md)
- [HTTP conventions](../docs/reference/http.md)
- [Security and privacy](../docs/concepts/security.md)

The demo is excluded from the standard backend Python wheel and Docker image.
Do not expose this development interface to untrusted public users.

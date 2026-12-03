# How RAG-MTST works

Retrieval-augmented generation (RAG) lets a model answer questions using relevant passages retrieved from a document collection. RAG-MTST provides this workflow through a Python API, an HTTP API, and a command-line interface (CLI).

## Ingestion and question-answering flows

```mermaid
flowchart TB
    F[Local file or HTTP upload] --> S[Stage temporary input + queue job]
    S --> J[(PostgreSQL ingestion jobs)]
    J --> W[Worker]
    W --> X[Extract text]
    X --> C[Structural chunks]
    C --> E[Embed]
    E --> DB[(PostgreSQL: text + vectors + search index)]
    Q[Question] --> R[Retrieve passages]
    DB --> R
    R --> P[Bounded model context]
    P --> G[Generation model]
    G --> A[Answer + citation records]
```

The API and CLI share feature modules. The separate worker continues ingestion after the submitter exits. Process and transaction details are in [internals](../contributing/internals.md).

## Ingestion pipeline

The worker extracts submitted files and divides their text into chunks that follow Markdown structure. It embeds the chunks and stores the text and vectors in PostgreSQL. See the [data model](data-model.md) for source identity and retention, and [extraction and indexing](indexing.md) for parsing and provenance.

Native parsing is the default; visual extraction is explicit, with no automatic OCR fallback. See [extraction and indexing](indexing.md).

## Evidence retrieval

All strategies search only the sources in one collection: `lexical` (word
matching, no embedding request), `cosine` (vector similarity), `window`
(default; cosine plus neighboring chunks), and `hybrid` (rank fusion of both).
Retrieval scores are **not probabilities**. See
[search methods](retrieval.md#search-methods), and try them in the
[retrieval experiment](../get-started/experiments.md#experiment-1-compare-retrieval-strategies).

## Answer generation and citation validation

`rag ask` supplies retrieved passages and the question within a prompt budget. The model returns answer text and citation IDs; only IDs referring to supplied passages are accepted. With no matches, no generation call is made. See [citation semantics](retrieval.md#citation-semantics-and-limitations).

## Conversations

Recent turns inform answer generation; retrieval uses only the current
question. See the [conversation guide](../guides/conversations.md) for stored
and externally managed history, and [prompt-budget details](retrieval.md#prompt-budget-for-conversation-history)
for how turns affect answers.

## Next steps

Start with the [experiments](../get-started/experiments.md), then use the
[development code map](../contributing/develop.md#code-ownership-map) to locate the
modules behind each part of the pipeline.

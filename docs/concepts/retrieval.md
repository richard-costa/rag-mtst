# Retrieval and answers

## Search methods

Search uses only sources in the selected collection. `cosine`, `window`, and
`hybrid` require the server's embedding provider and model to match the
collection's; `lexical` search does not. See
[embedding spaces](data-model.md#embedding-spaces). The default method is
`window`: it starts with ten [seed results](../reference/glossary.md#seed) and
adds two neighboring chunks on either side. Invalid options and provider
failures return errors; embedding failures never trigger a switch to lexical
search.

| Method | Behavior | Score | Useful for |
| --- | --- | --- | --- |
| `cosine` | Exact pgvector distance (no approximate-nearest-neighbor index), matching provider/model tags; excludes null/zero vectors | `1 - cosine_distance`; no threshold | Paraphrases and related concepts |
| `window` | Cosine seeds plus same-source neighbors by chunk index | Seed score retained; added neighbors have null score | Recovering context split across chunks |
| `lexical` | PostgreSQL full-text search using `simple` and GIN; no embedding call | `ts_rank_cd(..., 2)`; not BM25 | Exact terms, names, phrases |
| `hybrid` | Combines `cosine` and `lexical` results using [reciprocal-rank fusion](../reference/glossary.md#reciprocal-rank-fusion) | Each list contributes according to a result's rank; no windows | Combining exact-term matches with semantic matches |

Window results stay within one source. Overlapping windows are merged by source
ID and chunk index, so any chunk included in multiple windows appears once.
The `assembly` setting determines the order of returned chunks:

- `document` (default): overlapping same-source windows merge; groups are ranked
  by their best seed, then chunks appear in document order within each group.
- `score` (opt-in): visit cosine seeds in descending similarity, putting each
  seed first followed by its unscored neighbors in document order. Defer other
  scored seeds until their own turn and deduplicate overlapping context.

Use `--assembly score` with `--method window` on CLI `search` or `ask`
(or `assembly: "score"` in HTTP/Python). Other methods ignore assembly.
`window=0` adds no neighbors, so it returns the same results as `cosine`. With
`window=2`, each seed can add up to two chunks before and after itself. That can
return up to five chunks per seed before overlapping windows are merged. Each
seed requires a separate neighbor read.

Lexical terms are safely quoted and OR-combined. The language-neutral `simple`
configuration normalizes case, but does not stem, remove stopwords, fold accents,
detect language, or translate. Inflections and accented/unaccented forms can
therefore differ. Lexical retrieval also finds chunks without compatible vectors.

Hybrid embeds the query once and takes `max(20, 4 * limit)` candidates per branch.
Ranks start at one; stable ties use source ID and chunk index. It returns the best
`limit`, not raw scores added across incompatible scales. An empty branch is
allowed; a failed provider call is not. Multilingual semantics come from
embeddings, not fusion. No method's score is a probability, and scores are not
comparable across methods. Reranking is absent; MMR/multi-query stubs are not
selectable strategies.

## Prompt construction and generation

```mermaid
---
config:
  flowchart:
    useMaxWidth: false
---
flowchart TB
	question[Current question] --> config[Validate generation configuration]
	config --> search[Collection-scoped retrieval]
	search --> found{Matches found?}
	found -->|No| empty[Fixed no-sources answer; no generation call]
	found -->|Yes| context[Fit source passages into the prompt budget]
	history[Recent complete conversation turns] -.->|Context, not evidence| context
	context --> model[Generate structured answer]
	model --> validate[Validate answer text and supplied citation IDs]
	validate --> response[Answer, matches, and citations]
	empty --> response
	found -.->|All original matches retained| response
```

After configuration validation and retrieval, `ask` packs passages in the same order shown by `search`. The default input budget is 8,000 locally estimated tokens; the separate output allowance is 4,000. See [worker and model context](../reference/limits.md#worker-and-model-context) for accounting and overhead. Later passages may be shortened or omitted; the response retains all retrieval matches.

With no matches, the application returns a fixed English no-sources message
without calling generation, after configuration validation. There is no excerpt
mode, streaming, automatic generation retry, or provider/model fallback.

## Citation semantics and limitations

The model must return an object with `text` and `citations`. Each numeric citation
ID must match a passage supplied to the model; an unknown ID or empty answer is
an error. The `citations` list determines which passages are cited. Inline
references such as `[1]` are optional and are not checked. An empty `citations`
list is valid, but leaves the answer uncited.

Citations expose the exact supplied passage, `source_reference`, chunk index,
and truncation flag. The reference is
[descriptive origin metadata](../reference/http.md#citations-and-references),
not a retained original or download link. Citations let a reader inspect what was
available, not prove that the answer follows from it. JSON encoding and
source-boundary instructions also do not guarantee resistance to prompt injection.

## Prompt budget for conversation history

Recent conversation messages, whether stored by a conversation or supplied in an
`/ask` request, can help generation interpret a follow-up, but retrieval still
sees only the current query. Ambiguous references can therefore retrieve poor
material. No history summary or query rewriting is performed.

At most ten complete recent turns fit within one third of the existing prompt
budget; older whole turns are omitted. This is not an additional allowance.
History is untrusted context, never evidence, and citation IDs refer only to the
current supplied passages. Successful assistant messages save citation snapshots
so source reindexing does not rewrite past evidence.

See the [HTTP conventions](../reference/http.md) and
[conversation workflow](../guides/conversations.md) for request behavior.
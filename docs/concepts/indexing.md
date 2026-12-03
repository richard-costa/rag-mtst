# Extraction and indexing

This page explains how submitted files are extracted, divided into chunks, and
prepared for search. Source identity, reuse, and reindexing rules are in the
[data model](data-model.md#sources-and-identity).

## Extraction methods and reuse rules

Matching file bytes alone do not guarantee that an existing index can be reused.
Each chunk's metadata includes an [extraction profile](../reference/glossary.md#extraction-profile):
the method and format used, the parser or conversion engine and version (or
decoding policy), and the model, endpoint, and settings for visual extraction.
If profiles are missing or disagree across a source's chunks, reindexing is
required; the system does not silently reuse that index. See
[reindexing](data-model.md#reindexing).

The default parser reads text and Markdown directly and uses AnyDoc to extract
text from PDFs, DOCX, and PPTX. If parsing fails, the system does not
automatically switch to visual extraction. Scanned PDFs that need optical
character recognition (OCR) are rejected; visual extraction must be requested
explicitly.

Explicit visual extraction renders each PDF page with Poppler and asks a selected
model to transcribe it. Office documents first pass through unoserver PDF
conversion. Blank pages and ordered page/slide numbers are retained. The previous
page's short excerpt can guide continuation, but is not evidence from the current
page. Structured output validates shape, not transcription or heading accuracy.

Native output has no reliable page/slide numbers, so none are fabricated. Visual
transcription supplies known page records. Layout conversion and vision can still
lose information; representative accuracy for scans, charts, tables, and Office
layouts has not been established. See [formats and bounds](../reference/limits.md).

## Chunking and embedding preparation

Markdown is divided into blocks and heading sections, then packed toward a soft
word budget (180 by default), including heading context. Separate sections are
not merged. Adjacent grouping is enabled by default. Oversized prose splits by
sentence and then words; lists split between top-level items. Individual list
items, tables, and fenced code can exceed the structural target.

Each chunk records its Markdown heading path and the line range of its extracted
text as [provenance](../reference/glossary.md#provenance). A heading may be added
for context, but it is kept separate from the body text and its line range. When
page records are available, `source_pages` records the body's kind and start/end
positions, with `scope="body"`. Grouping may span blank pages; inherited
headings do not claim those pages as evidence.

Before sending text to a local embedding model, the system counts input
[tokens](../reference/glossary.md#token), including the model's special tokens
and prompt. If the text exceeds the limit, it is split into consecutive pieces,
even inside tables or code. Joining the pieces reconstructs the original chunk.
Each piece records its parent chunk and character offsets; the start is included,
and the end offset points just past the piece. Direct local calls and queries
that exceed the limit fail before inference. Hosted-provider input limits are
not enforced locally.

Job states and stages are described under
[ingestion jobs](data-model.md#ingestion-jobs); worker execution and cleanup are
in [internals](../contributing/internals.md#ingestion-guarantees).
# Glossary

Definitions of terms used in RAG-MTST documentation.

## Answer schema

The required response shape for a generated answer: an object containing answer text and a list of citation IDs. The application separately checks that each ID refers to a passage supplied to the model.

## Chunk

A segment of extracted document text created during indexing. Search returns chunks as passages, sometimes with neighboring chunks for context.

## Citation snapshot

Citation data saved with an assistant message. It preserves the passage and source details available when the answer was created, even if the source is later reindexed or deleted.

## Embedding

A numerical representation of text used to find passages with similar meaning.

## Embedding space

The combination of an embedding provider and model used to create vectors. A collection uses the provider and model it was created with.

## Extraction profile

Information describing how a source was processed, including the extraction method, file format, parser or conversion engine and version (or decoding policy), and visual-extraction settings when relevant.

## Heartbeat

A periodic signal that indicates a worker is still running and able to make progress.

## Provenance

Information about where extracted text came from, such as its source file, heading, page, or line range.

## Prompt injection

Instructions embedded in text that is supplied to a model, intended to influence its behavior. Such text can appear in documents or conversation history.

## Reciprocal-rank fusion

A method for combining ranked result lists. For each result, the system adds `1 / (60 + rank)` from each list where it appears; results nearer the top contribute more.

## Seed

A result selected by cosine similarity before neighboring chunks are added in `window` retrieval.

## Token

A unit of text processed by a language model. A token can be a word, part of a word, or punctuation, so token counts do not equal word counts.

"""Source, collection membership, chunk, and search SQL."""

from typing import Any, Literal
from uuid import UUID, uuid4

import psycopg
from pgvector import Vector
from psycopg.types.json import Jsonb

from app.storage.collections import check_embedding_space, lock_collection
from app.storage.database import Database
from app.storage.records import (
    ChunkInput,
    ScoredChunk,
    Source,
    SourceSummary,
    StoredChunk,
)


class SourceNotFound(LookupError):
    """The source does not exist, or is not in the requested collection."""


class SourceBusy(RuntimeError):
    """The source has ingestion work or staged input still in progress."""


SOURCE_COLUMNS = """
    sources.id, sources.type AS source_type, sources.reference, sources.mime_type,
    sources.content_hash, sources.embedding_provider, sources.embedding_model,
    sources.delete_after, sources.created_at, sources.updated_at
"""

_SOURCE_SUMMARY_COLUMNS = f"""{SOURCE_COLUMNS},
    (SELECT count(*) FROM chunks WHERE chunks.source_id = sources.id) AS chunk_count
"""

_BUSY_SOURCE_CONDITION = """
    EXISTS (
        SELECT 1 FROM ingestion_jobs AS jobs
        LEFT JOIN ingestion_job_inputs AS inputs ON inputs.job_id = jobs.id
        WHERE jobs.source_id = sources.id
          AND (jobs.status IN ('pending', 'running') OR inputs.input_path IS NOT NULL)
    )
"""


async def list_sources(
    database: Database,
    *,
    pending_deletion: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[SourceSummary]:
    """List a page of all sources, newest first.

    Args:
        database: Database handle for the storage operation.
        pending_deletion: Only list sources that no collection contains anymore.
        limit: Maximum number of sources to return.
        offset: Number of sources to skip.

    Returns:
        Sources with their indexed chunk counts.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"""
            SELECT {_SOURCE_SUMMARY_COLUMNS}
            FROM sources
            WHERE NOT %s OR sources.delete_after IS NOT NULL
            ORDER BY sources.created_at DESC, sources.id
            LIMIT %s OFFSET %s
            """,
            (pending_deletion, limit, offset),
        )

        rows = await cursor.fetchall()

    return [SourceSummary(**row) for row in rows]


async def list_collection_sources(
    database: Database, collection_id: UUID, *, limit: int = 50, offset: int = 0
) -> list[SourceSummary]:
    """List a page of a collection's sources, most recently added first.

    Args:
        database: Database handle for the storage operation.
        collection_id: Collection whose sources are listed.
        limit: Maximum number of sources to return.
        offset: Number of sources to skip.

    Returns:
        Sources with their indexed chunk counts.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"""
            SELECT {_SOURCE_SUMMARY_COLUMNS}
            FROM sources
            JOIN collection_sources AS members ON members.source_id = sources.id
            WHERE members.collection_id = %s
            ORDER BY members.added_at DESC, sources.id
            LIMIT %s OFFSET %s
            """,
            (collection_id, limit, offset),
        )

        rows = await cursor.fetchall()

    return [SourceSummary(**row) for row in rows]


async def get_source(database: Database, source_id: UUID) -> SourceSummary | None:
    """Load a source by UUID.

    Args:
        database: Database handle for the storage operation.
        source_id: UUID identifying the source.

    Returns:
        Source with its indexed chunk count, or ``None`` if absent.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"SELECT {_SOURCE_SUMMARY_COLUMNS} FROM sources WHERE sources.id = %s",
            (source_id,),
        )

        row = await cursor.fetchone()

    return SourceSummary(**row) if row is not None else None


async def delete_source(database: Database, source_id: UUID) -> None:
    """Delete a source from every collection, with its chunks and finished jobs.

    Args:
        database: Database handle for the storage operation.
        source_id: UUID identifying the source.

    Raises:
        SourceNotFound: The source does not exist.
        SourceBusy: A job is active or a staged input awaits cleanup.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"""
            SELECT {_BUSY_SOURCE_CONDITION} AS busy FROM sources
            WHERE sources.id = %s FOR UPDATE
            """,
            (source_id,),
        )

        row = await cursor.fetchone()
        if row is None:
            raise SourceNotFound("Source not found")

        if row["busy"]:
            raise SourceBusy("The source has ingestion work in progress")

        await connection.execute("DELETE FROM sources WHERE id = %s", (source_id,))


async def add_collection_source(
    database: Database, collection_id: UUID, source_id: UUID
) -> SourceSummary:
    """Add an existing source to a collection without processing it again.

    Adding a pending-deletion source restores it.

    Args:
        database: Database handle for the storage operation.
        collection_id: Collection receiving the source.
        source_id: UUID identifying the source.

    Returns:
        Linked source with its indexed chunk count.

    Raises:
        CollectionNotFound: The collection does not exist.
        SourceNotFound: The source does not exist.
        EmbeddingSpaceMismatch: The source was embedded with another model.
    """

    async with database.connection() as connection:
        collection = await lock_collection(connection, collection_id)
        cursor = await connection.execute(
            f"""
            UPDATE sources SET delete_after = NULL WHERE id = %s
            RETURNING {SOURCE_COLUMNS}
            """,
            (source_id,),
        )

        row = await cursor.fetchone()
        if row is None:
            raise SourceNotFound("Source not found")

        check_embedding_space(
            collection,
            embedding_provider=row["embedding_provider"],
            embedding_model=row["embedding_model"],
        )

        await link_source(connection, collection_id, source_id)
        cursor = await connection.execute(
            f"SELECT {_SOURCE_SUMMARY_COLUMNS} FROM sources WHERE sources.id = %s",
            (source_id,),
        )

        summary = await cursor.fetchone()

    assert summary is not None

    return SourceSummary(**summary)


async def remove_collection_source(
    database: Database, collection_id: UUID, source_id: UUID
) -> SourceSummary:
    """Remove a source from one collection; other collections keep it.

    A source left in no collection becomes pending deletion.

    Args:
        database: Database handle for the storage operation.
        collection_id: Collection losing the source.
        source_id: UUID identifying the source.

    Returns:
        Source after removal, including its deletion schedule if any.

    Raises:
        SourceNotFound: The source is not in the collection.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            "SELECT id FROM sources WHERE id = %s FOR UPDATE", (source_id,)
        )

        if await cursor.fetchone() is None:
            raise SourceNotFound("Source not found")

        cursor = await connection.execute(
            """
            DELETE FROM collection_sources
            WHERE collection_id = %s AND source_id = %s
            RETURNING source_id
            """,
            (collection_id, source_id),
        )

        if await cursor.fetchone() is None:
            raise SourceNotFound("Source not found in this collection")

        cursor = await connection.execute(
            f"SELECT {_SOURCE_SUMMARY_COLUMNS} FROM sources WHERE sources.id = %s",
            (source_id,),
        )

        summary = await cursor.fetchone()

    assert summary is not None

    return SourceSummary(**summary)


async def link_source(
    connection: psycopg.AsyncConnection[dict[str, Any]],
    collection_id: UUID,
    source_id: UUID,
) -> None:
    """Record collection membership inside the caller's transaction.

    Args:
        connection: Transaction that already checked the embedding space.
        collection_id: Collection receiving the source.
        source_id: UUID identifying the source.
    """

    await connection.execute(
        """
        INSERT INTO collection_sources (collection_id, source_id) VALUES (%s, %s)
        ON CONFLICT DO NOTHING
        """,
        (collection_id, source_id),
    )


async def purge_expired_sources(database: Database, *, limit: int = 100) -> int:
    """Delete sources whose pending-deletion period has ended.

    Sources that were re-added, are still processing, or are locked by another
    transaction are skipped.

    Args:
        database: Database handle for the storage operation.
        limit: Maximum number of sources to delete in one call.

    Returns:
        Number of deleted sources.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"""
            DELETE FROM sources WHERE id IN (
                SELECT sources.id FROM sources
                WHERE sources.delete_after <= now()
                  AND NOT EXISTS (
                      SELECT 1 FROM collection_sources AS members
                      WHERE members.source_id = sources.id
                  )
                  AND NOT {_BUSY_SOURCE_CONDITION}
                ORDER BY sources.delete_after
                LIMIT %s
                FOR UPDATE SKIP LOCKED
            )
            """,
            (limit,),
        )

    return cursor.rowcount


async def get_source_by_content_hash(
    database: Database,
    content_hash: str,
    *,
    embedding_provider: str,
    embedding_model: str,
) -> Source | None:
    """Find the source holding identical content in one embedding space.

    Args:
        database: Database handle for the storage operation.
        content_hash: Digest used to detect identical source content.
        embedding_provider: Provider of the source's vectors.
        embedding_model: Model of the source's vectors.

    Returns:
        Matching source, or ``None`` if absent.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"""
            SELECT {SOURCE_COLUMNS} FROM sources
            WHERE content_hash = %s AND embedding_provider = %s AND embedding_model = %s
            """,
            (content_hash, embedding_provider, embedding_model),
        )

        row = await cursor.fetchone()

    return Source(**row) if row is not None else None


async def get_source_extraction_profile(
    database: Database,
    source_id: UUID,
) -> dict[str, Any] | None:
    """Read the stored extraction profile for a source.

    Args:
        database: Database handle for the storage operation.
        source_id: UUID identifying the source.

    Returns:
        Stored extraction metadata, or ``None`` when unavailable.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            """
            SELECT metadata->'extraction' AS profile
            FROM chunks
            WHERE source_id = %s
            GROUP BY metadata->'extraction'
            LIMIT 2
            """,
            (source_id,),
        )

        rows = await cursor.fetchall()

    if len(rows) == 1 and isinstance(rows[0]["profile"], dict):
        return rows[0]["profile"]

    return None


async def insert_source(
    database: Database,
    *,
    collection_id: UUID,
    source_type: Literal["file", "url"],
    reference: str,
    mime_type: str | None,
    content_hash: str,
) -> Source:
    """Create a source in a collection's embedding space without chunks.

    Args:
        database: Database handle for the storage operation.
        collection_id: Collection receiving the source.
        source_type: Whether the source is a file or URL.
        reference: Descriptive source origin; not necessarily unique or accessible.
        mime_type: Optional detected media type.
        content_hash: Digest used to detect identical source content.

    Returns:
        Newly inserted source.
    """

    return await insert_source_with_chunks(
        database,
        collection_id=collection_id,
        source_type=source_type,
        reference=reference,
        mime_type=mime_type,
        content_hash=content_hash,
        chunks=[],
    )


async def insert_source_with_chunks(
    database: Database,
    *,
    collection_id: UUID,
    source_type: Literal["file", "url"],
    reference: str,
    mime_type: str | None,
    content_hash: str,
    chunks: list[ChunkInput],
) -> Source:
    """Insert a source, its chunks, and its collection link in one transaction.

    The source takes the collection's embedding space.

    Args:
        database: Database handle for the storage operation.
        collection_id: Collection receiving the source.
        source_type: Whether the source is a file or URL.
        reference: Descriptive source origin; not necessarily unique or accessible.
        mime_type: Optional detected media type.
        content_hash: Digest used to detect identical source content.
        chunks: Prepared chunks and vectors to persist.

    Returns:
        Source with its chunks committed.

    Raises:
        CollectionNotFound: The collection does not exist.
    """

    async with database.connection() as connection:
        collection = await lock_collection(connection, collection_id)
        cursor = await connection.execute(
            f"""
            INSERT INTO sources (
                id, type, reference, mime_type, content_hash,
                embedding_provider, embedding_model
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING {SOURCE_COLUMNS}
            """,
            (
                uuid4(),
                source_type,
                reference,
                mime_type,
                content_hash,
                collection.embedding_provider,
                collection.embedding_model,
            ),
        )

        row = await cursor.fetchone()
        assert row is not None
        source = Source(**row)

        await link_source(connection, collection_id, source.id)
        await _insert_chunks(connection, source.id, chunks)

    return source


async def replace_chunks(
    database: Database,
    *,
    source_id: UUID,
    chunks: list[ChunkInput],
) -> None:
    """Atomically replace the indexed chunks of a source.

    Args:
        database: Database handle for the storage operation.
        source_id: UUID identifying the source.
        chunks: Prepared chunks and vectors to persist.
    """

    async with database.connection() as connection:
        await connection.execute(
            "DELETE FROM chunks WHERE source_id = %s",
            (source_id,),
        )

        await _insert_chunks(connection, source_id, chunks)


async def _insert_chunks(
    connection: psycopg.AsyncConnection[dict[str, Any]],
    source_id: UUID,
    chunks: list[ChunkInput],
) -> None:
    """Insert chunks and their embeddings using the active transaction.

    Args:
        connection: Database connection or transaction supplied by the caller.
        source_id: UUID identifying the source.
        chunks: Prepared chunks and vectors to persist.
    """

    for index, chunk in enumerate(chunks):
        await connection.execute(
            """
            INSERT INTO chunks (
                id, source_id, chunk_index, page_number,
                content, embedding, metadata
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                uuid4(),
                source_id,
                index,
                chunk.page_number,
                chunk.content,
                Vector(chunk.embedding) if chunk.embedding is not None else None,
                Jsonb(chunk.metadata),
            ),
        )


async def list_chunks(database: Database, collection_id: UUID) -> list[StoredChunk]:
    """List all chunks of the sources in a collection.

    Args:
        database: Database handle for the storage operation.
        collection_id: Collection whose sources are read.

    Returns:
        Indexed chunks for the collection.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            """
            SELECT chunks.id, chunks.source_id, sources.type AS source_type,
                   sources.reference AS source_reference,
                   chunks.chunk_index, chunks.content, chunks.metadata
            FROM chunks
            JOIN sources ON sources.id = chunks.source_id
            JOIN collection_sources AS members ON members.source_id = chunks.source_id
            WHERE members.collection_id = %s
            ORDER BY sources.created_at, chunks.chunk_index
            """,
            (collection_id,),
        )

        rows = await cursor.fetchall()

    return [
        StoredChunk(
            id=row["id"],
            source_id=row["source_id"],
            source_type=row["source_type"],
            source_reference=row["source_reference"],
            chunk_index=row["chunk_index"],
            content=row["content"],
            metadata=row["metadata"],
        )
        for row in rows
    ]


async def full_text_search(
    database: Database,
    *,
    collection_id: UUID,
    query: str,
    limit: int,
) -> list[ScoredChunk]:
    """Rank collection chunks with PostgreSQL full-text search.

    Args:
        database: Database handle for the storage operation.
        collection_id: Collection whose sources are searched.
        query: Lexical search query.
        limit: Maximum number of matching chunks.

    Returns:
        Chunks with lexical relevance scores.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            """
            WITH search_query AS (
                SELECT to_tsquery(
                    'pg_catalog.simple'::regconfig,
                    string_agg(quote_literal(term), ' | ')
                ) AS terms
                FROM unnest(tsvector_to_array(
                    to_tsvector('pg_catalog.simple'::regconfig, %s)
                )) AS parsed(term)
            )
            SELECT chunks.id, chunks.source_id, sources.type AS source_type,
                   sources.reference AS source_reference,
                   chunks.chunk_index, chunks.content, chunks.metadata,
                   ts_rank_cd(chunks.search_vector, search_query.terms, 2) AS score
            FROM chunks
            JOIN sources ON sources.id = chunks.source_id
            JOIN collection_sources AS members ON members.source_id = chunks.source_id
            CROSS JOIN search_query
            WHERE members.collection_id = %s
              AND chunks.search_vector @@ search_query.terms
            ORDER BY score DESC, chunks.source_id, chunks.chunk_index
            LIMIT %s
            """,
            (query, collection_id, limit),
        )

        rows = await cursor.fetchall()

    return [ScoredChunk(**row) for row in rows]


async def vector_search(
    database: Database,
    *,
    collection_id: UUID,
    embedding: list[float],
    embedding_provider: str,
    embedding_model: str,
    limit: int,
) -> list[ScoredChunk]:
    """Rank compatible collection chunks by cosine distance to a query embedding.

    Args:
        database: Database handle for the storage operation.
        collection_id: Collection whose sources are searched.
        embedding: Query vector used for cosine search.
        embedding_provider: Provider associated with the indexed vectors.
        embedding_model: Model associated with the indexed vectors.
        limit: Maximum number of matching chunks.

    Returns:
        Compatible chunks with vector similarity scores.
    """

    vector = Vector(embedding)
    async with database.connection() as connection:
        cursor = await connection.execute(
            """
            SELECT chunks.id, chunks.source_id, sources.type AS source_type,
                   sources.reference AS source_reference,
                   chunks.chunk_index, chunks.content, chunks.metadata,
                   1 - (chunks.embedding <=> %s::vector) AS score
            FROM chunks
            JOIN sources ON sources.id = chunks.source_id
            JOIN collection_sources AS members ON members.source_id = chunks.source_id
            WHERE members.collection_id = %s
              AND chunks.embedding IS NOT NULL
              AND vector_norm(chunks.embedding) > 0
              AND chunks.metadata->>'embedding_provider' = %s
              AND chunks.metadata->>'embedding_model' = %s
            ORDER BY chunks.embedding <=> %s::vector,
                     chunks.source_id, chunks.chunk_index
            LIMIT %s
            """,
            (vector, collection_id, embedding_provider, embedding_model, vector, limit),
        )

        rows = await cursor.fetchall()

    return [ScoredChunk(**row) for row in rows]


async def get_chunk_window(
    database: Database,
    *,
    collection_id: UUID,
    source_id: UUID,
    chunk_index: int,
    window: int,
) -> list[StoredChunk]:
    """Fetch chunks surrounding a seed index within the same source.

    Args:
        database: Database handle for the storage operation.
        collection_id: Collection that must contain the source.
        source_id: UUID identifying the source.
        chunk_index: Index of the seed chunk in its source.
        window: Number of adjacent chunks to include on each side.

    Returns:
        Seed chunk and its neighboring chunks.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            """
            SELECT chunks.id, chunks.source_id, sources.type AS source_type,
                   sources.reference AS source_reference,
                   chunks.chunk_index, chunks.content, chunks.metadata
            FROM chunks
            JOIN sources ON sources.id = chunks.source_id
            JOIN collection_sources AS members ON members.source_id = chunks.source_id
            WHERE members.collection_id = %s AND chunks.source_id = %s
              AND chunks.chunk_index BETWEEN %s AND %s
            ORDER BY chunks.chunk_index
            """,
            (collection_id, source_id, chunk_index - window, chunk_index + window),
        )

        rows = await cursor.fetchall()

    return [StoredChunk(**row) for row in rows]

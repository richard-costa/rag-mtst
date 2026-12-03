"""Collection records, names, and lifecycle SQL."""

import re
from typing import Any
from uuid import UUID, uuid4

import psycopg

from app.storage.database import Database
from app.storage.records import Collection

COLLECTION_COLUMNS = (
    "id, name, embedding_provider, embedding_model, created_at, updated_at"
)

_UUID_PREFIX = re.compile(r"[0-9a-f-]{4,36}")


class CollectionNotFound(LookupError):
    """The collection does not exist."""


class CollectionBusy(RuntimeError):
    """A conversation turn in the collection is still in progress."""


class EmbeddingSpaceMismatch(ValueError):
    """Vectors from different embedding models would be mixed."""


def check_embedding_space(
    collection: Collection, *, embedding_provider: str, embedding_model: str
) -> None:
    """Refuse to combine a collection with vectors from another embedding model.

    Args:
        collection: Collection whose embedding space is fixed at creation.
        embedding_provider: Provider of the vectors being added or searched.
        embedding_model: Model of the vectors being added or searched.

    Raises:
        EmbeddingSpaceMismatch: The provider or model differs from the collection's.
    """

    if (collection.embedding_provider, collection.embedding_model) != (
        embedding_provider,
        embedding_model,
    ):
        raise EmbeddingSpaceMismatch(
            f"Collection {collection.name!r} uses "
            f"{collection.embedding_provider}/{collection.embedding_model} embeddings, "
            f"not {embedding_provider}/{embedding_model}"
        )


async def create_collection(
    database: Database, *, name: str, embedding_provider: str, embedding_model: str
) -> Collection:
    """Create a collection bound to one embedding space.

    Args:
        database: Database handle for the storage operation.
        name: Display name; several collections may share it.
        embedding_provider: Provider of every vector searched in the collection.
        embedding_model: Model of every vector searched in the collection.

    Returns:
        Newly created collection.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"""
            INSERT INTO collections (id, name, embedding_provider, embedding_model)
            VALUES (%s, %s, %s, %s)
            RETURNING {COLLECTION_COLUMNS}
            """,
            (uuid4(), name, embedding_provider, embedding_model),
        )

        row = await cursor.fetchone()

    assert row is not None

    return Collection(**row)


async def list_collections(
    database: Database,
    *,
    name: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Collection]:
    """List a page of collections in name order.

    Args:
        database: Database handle for the storage operation.
        name: Optional exact name filter.
        limit: Maximum number of collections to return.
        offset: Number of collections to skip.

    Returns:
        Matching collections.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"""
            SELECT {COLLECTION_COLUMNS} FROM collections
            WHERE %s::text IS NULL OR name = %s
            ORDER BY name, id
            LIMIT %s OFFSET %s
            """,
            (name, name, limit, offset),
        )

        rows = await cursor.fetchall()

    return [Collection(**row) for row in rows]


async def get_collection(database: Database, collection_id: UUID) -> Collection | None:
    """Load a collection by UUID.

    Args:
        database: Database handle for the storage operation.
        collection_id: UUID identifying the collection.

    Returns:
        Collection, or ``None`` if absent.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"SELECT {COLLECTION_COLUMNS} FROM collections WHERE id = %s",
            (collection_id,),
        )

        row = await cursor.fetchone()

    return Collection(**row) if row is not None else None


async def find_collections(
    database: Database, reference: str, *, limit: int = 10
) -> list[Collection]:
    """Find collections by exact name, full UUID, or UUID prefix.

    Args:
        database: Database handle for the storage operation.
        reference: Case-sensitive name, or a UUID prefix of at least 4 characters.
        limit: Maximum number of matches to return.

    Returns:
        Matching collections, oldest first; more than one means the name is shared.
    """

    prefix = (
        f"{reference.lower()}%" if _UUID_PREFIX.fullmatch(reference.lower()) else None
    )

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"""
            SELECT {COLLECTION_COLUMNS} FROM collections
            WHERE name = %s OR id::text LIKE %s
            ORDER BY created_at, id
            LIMIT %s
            """,
            (reference, prefix, limit),
        )

        rows = await cursor.fetchall()

    return [Collection(**row) for row in rows]


async def lock_collection(
    connection: psycopg.AsyncConnection[dict[str, Any]], collection_id: UUID
) -> Collection:
    """Hold a shared lock so the collection cannot be deleted mid-transaction.

    Args:
        connection: Database connection or transaction supplied by the caller.
        collection_id: UUID identifying the collection.

    Returns:
        Locked collection.

    Raises:
        CollectionNotFound: The collection does not exist.
    """

    cursor = await connection.execute(
        f"SELECT {COLLECTION_COLUMNS} FROM collections WHERE id = %s FOR SHARE",
        (collection_id,),
    )

    row = await cursor.fetchone()
    if row is None:
        raise CollectionNotFound("Collection not found")

    return Collection(**row)


async def rename_collection(
    database: Database, collection_id: UUID, name: str
) -> Collection:
    """Change a collection's name; its UUID and data stay unchanged.

    Args:
        database: Database handle for the storage operation.
        collection_id: UUID identifying the collection.
        name: New display name.

    Returns:
        Renamed collection.

    Raises:
        CollectionNotFound: The collection does not exist.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            f"""
            UPDATE collections SET name = %s, updated_at = now()
            WHERE id = %s
            RETURNING {COLLECTION_COLUMNS}
            """,
            (name, collection_id),
        )

        row = await cursor.fetchone()

    if row is None:
        raise CollectionNotFound("Collection not found")

    return Collection(**row)


async def delete_collection(database: Database, collection_id: UUID) -> None:
    """Delete a collection, its conversations, and its source links.

    Sources left without any collection become pending deletion instead of being
    deleted immediately.

    Args:
        database: Database handle for the storage operation.
        collection_id: UUID identifying the collection.

    Raises:
        CollectionNotFound: The collection does not exist.
        CollectionBusy: A conversation turn in the collection is in progress.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            "SELECT id FROM collections WHERE id = %s FOR UPDATE", (collection_id,)
        )

        if await cursor.fetchone() is None:
            raise CollectionNotFound("Collection not found")

        try:
            await connection.execute(
                "SELECT id FROM conversations WHERE collection_id = %s "
                "FOR UPDATE NOWAIT",
                (collection_id,),
            )

        except psycopg.errors.LockNotAvailable as error:
            raise CollectionBusy(
                "A conversation turn is in progress in this collection"
            ) from error

        # Lock linked sources first so concurrent re-linking is seen afterwards.
        await connection.execute(
            """
            SELECT sources.id FROM sources
            JOIN collection_sources AS members ON members.source_id = sources.id
            WHERE members.collection_id = %s
            ORDER BY sources.id
            FOR UPDATE OF sources
            """,
            (collection_id,),
        )

        await connection.execute(
            "DELETE FROM collections WHERE id = %s", (collection_id,)
        )

"""Conversation history and atomic question/reply transactions."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from app.storage.database import Database
from app.storage.records import Conversation, ConversationTurn, Message


class ConversationNotFound(LookupError):
    """The conversation does not exist in the requested collection."""


class ConversationBusy(RuntimeError):
    """Another turn is already using the conversation."""


async def create_conversation(database: Database, collection_id: UUID) -> Conversation:
    """Insert a new collection-scoped conversation.

    Args:
        database: PostgreSQL database handle.
        collection_id: Collection identifier used to scope the operation.

    Returns:
        Newly created conversation record.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            """
            INSERT INTO conversations (id, collection_id)
            VALUES (%s, %s)
            RETURNING *
            """,
            (uuid4(), collection_id),
        )

        row = await cursor.fetchone()

    assert row is not None

    return Conversation(**row)


async def list_conversations(
    database: Database, collection_id: UUID, *, limit: int = 50, offset: int = 0
) -> list[Conversation]:
    """List a page of collection conversations, most recently updated first.

    Args:
        database: PostgreSQL database handle.
        collection_id: Collection identifier used to scope the operation.
        limit: Maximum number of conversations to return.
        offset: Number of conversations to skip.

    Returns:
        Conversation records.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            """
            SELECT * FROM conversations
            WHERE collection_id = %s
            ORDER BY updated_at DESC, id
            LIMIT %s OFFSET %s
            """,
            (collection_id, limit, offset),
        )

        rows = await cursor.fetchall()

    return [Conversation(**row) for row in rows]


async def get_conversation(
    database: Database, collection_id: UUID, conversation_id: UUID
) -> Conversation | None:
    """Load a collection conversation by UUID.

    Args:
        database: PostgreSQL database handle.
        collection_id: Collection identifier used to scope the operation.
        conversation_id: Identifier of the conversation.

    Returns:
        Conversation record, or ``None`` if absent.
    """

    async with database.connection() as connection:
        cursor = await connection.execute(
            "SELECT * FROM conversations WHERE collection_id = %s AND id = %s",
            (collection_id, conversation_id),
        )

        row = await cursor.fetchone()

    return Conversation(**row) if row is not None else None


async def delete_conversation(
    database: Database, collection_id: UUID, conversation_id: UUID
) -> None:
    """Delete a conversation and its messages unless a turn is active.

    Args:
        database: PostgreSQL database handle.
        collection_id: Collection identifier used to scope the operation.
        conversation_id: Identifier of the conversation.

    Raises:
        ConversationNotFound: The conversation is absent from the collection.
        ConversationBusy: A turn currently holds the conversation lock.
    """

    async with database.connection() as connection:
        try:
            cursor = await connection.execute(
                "DELETE FROM conversations WHERE id = ("
                "SELECT id FROM conversations WHERE collection_id = %s AND id = %s "
                "FOR UPDATE NOWAIT) RETURNING id",
                (collection_id, conversation_id),
            )

        except psycopg.errors.LockNotAvailable as error:
            raise ConversationBusy(
                "A turn is already active for this conversation"
            ) from error

        if await cursor.fetchone() is None:
            raise ConversationNotFound("Conversation not found")


@asynccontextmanager
async def conversation_turn(
    database: Database,
    collection_id: UUID,
    conversation_id: UUID,
    question: str,
) -> AsyncGenerator[ConversationTurn]:
    """Lock one conversation and commit a successful question-and-answer pair.

    Args:
        database: PostgreSQL database handle.
        collection_id: Collection identifier used to scope the operation.
        conversation_id: Identifier of the conversation.
        question: Question to record before generating a response.

    Yields:
        Locked turn holding recent history and its pending reply.
    """

    async with database.connection() as connection:
        try:
            cursor = await connection.execute(
                "SELECT id FROM conversations WHERE collection_id = %s AND id = %s FOR UPDATE NOWAIT",
                (collection_id, conversation_id),
            )

        except psycopg.errors.LockNotAvailable as error:
            raise ConversationBusy(
                "A turn is already active for this conversation"
            ) from error

        if await cursor.fetchone() is None:
            raise ConversationNotFound("Conversation not found")

        history = await _conversation_messages(connection, conversation_id, limit=20)
        turn = ConversationTurn(history=history)

        yield turn

        if turn.answer is None:
            raise ValueError("The conversation turn has no answer")

        sequence = history[-1].sequence + 1 if history else 1
        await connection.execute(
            """
            INSERT INTO messages (id, conversation_id, sequence, role, content, citations)
            VALUES (%s, %s, %s, 'user', %s, '[]'::jsonb),
                   (%s, %s, %s, 'assistant', %s, %s)
            """,
            (
                uuid4(),
                conversation_id,
                sequence,
                question,
                uuid4(),
                conversation_id,
                sequence + 1,
                turn.answer,
                Jsonb(turn.citations),
            ),
        )

        await connection.execute(
            "UPDATE conversations SET updated_at = clock_timestamp() WHERE id = %s",
            (conversation_id,),
        )


async def list_messages(
    database: Database,
    collection_id: UUID,
    conversation_id: UUID,
    *,
    limit: int = 50,
    before: int | None = None,
) -> list[Message]:
    """Retrieve conversation messages using a descending sequence cursor.

    Args:
        database: PostgreSQL database handle.
        collection_id: Collection identifier used to scope the operation.
        conversation_id: Identifier of the conversation.
        limit: Maximum number of matching passages.
        before: Sequence number used as an exclusive pagination cursor.

    Returns:
        Stored messages in descending sequence order.
    """

    if not 1 <= limit <= 100:
        raise ValueError("History limit must be between 1 and 100")

    async with database.connection() as connection:
        cursor = await connection.execute(
            "SELECT id FROM conversations WHERE collection_id = %s AND id = %s",
            (collection_id, conversation_id),
        )

        if await cursor.fetchone() is None:
            raise ConversationNotFound("Conversation not found")

        return await _conversation_messages(
            connection, conversation_id, limit=limit, before=before
        )


async def _conversation_messages(
    connection: psycopg.AsyncConnection[dict[str, Any]],
    conversation_id: UUID,
    *,
    limit: int,
    before: int | None = None,
) -> list[Message]:
    """Read the requested message page using an existing connection.

    Args:
        connection: Existing asynchronous PostgreSQL connection.
        conversation_id: Identifier of the conversation.
        limit: Maximum number of matching passages.
        before: Sequence number used as an exclusive pagination cursor.

    Returns:
        Messages selected by the pagination cursor.
    """

    cursor = await connection.execute(
        """
        SELECT * FROM messages
        WHERE conversation_id = %s AND (%s::integer IS NULL OR sequence < %s)
        ORDER BY sequence DESC LIMIT %s
        """,
        (conversation_id, before, before, limit),
    )

    return [Message(**row) for row in reversed(await cursor.fetchall())]

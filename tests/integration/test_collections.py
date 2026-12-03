from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import psycopg
import pytest
from httpx import ASGITransport, AsyncClient

from app import worker
from app.api.main import create_app
from app.storage import documents

pytestmark = pytest.mark.usefixtures(
    "deterministic_embeddings", "deterministic_generation", "inline_worker"
)

_DOCUMENT = ("shared.md", b"# Shared\n\nAn access token is required.")
_PRIVATE = ("private.md", b"# Private\n\nRetention lasts thirty days.")


async def _upload(client, document):
    uploaded = await client.post("/sources/file", files={"file": document})
    assert uploaded.status_code == 202

    return uploaded.json()


async def _expire_pending_deletions(database_url):
    async with await psycopg.AsyncConnection.connect(database_url) as connection:
        await connection.execute(
            "UPDATE sources SET delete_after = now() - interval '1 second' "
            "WHERE delete_after IS NOT NULL"
        )


async def test_collections_are_created_renamed_and_deleted_explicitly(
    settings, api_client
):
    async with api_client() as client:
        created = await client.post("http://test/collections", json={"name": "team-a"})
        assert created.status_code == 201
        team = created.json()
        assert team["embedding_provider"] == settings.embedding_provider
        assert team["embedding_model"] == settings.embedding_model_name

        duplicate = await client.post(
            "http://test/collections", json={"name": "team-a"}
        )

        invalid = await client.post("http://test/collections", json={"name": " x"})
        found = await client.get("http://test/collections", params={"name": "team-a"})

        assert duplicate.status_code == 201
        assert duplicate.json()["id"] != team["id"]
        assert invalid.status_code == 422
        assert {item["id"] for item in found.json()} == {
            team["id"],
            duplicate.json()["id"],
        }

        path = f"http://test/collections/{team['id']}"
        renamed = await client.patch(path, json={"name": "default"})
        listed = await client.get("http://test/collections")

        assert renamed.status_code == 200
        assert (renamed.json()["id"], renamed.json()["name"]) == (team["id"], "default")
        assert [item["name"] for item in listed.json()] == [
            "default",
            "default",
            "team-a",
        ]

        assert (await client.delete(path)).status_code == 204
        assert (await client.get(path)).status_code == 404
        assert (await client.delete(path)).status_code == 404
        assert (
            await client.post(f"{path}/search", json={"query": "token"})
        ).status_code == 404


async def test_removed_sources_stay_restorable_until_purged(
    settings, storage, api_client, create_collection, database_url
):
    query = {"query": "token", "method": "lexical"}

    async with (
        api_client() as alpha,
        api_client(collection=await create_collection("beta")) as beta,
    ):
        source = await _upload(alpha, _DOCUMENT)
        assert await worker.run_once(settings=settings, storage=storage)
        source_path = f"/sources/{source['id']}"

        linked = await beta.put(source_path)
        assert linked.status_code == 200 and linked.json()["chunk_count"] > 0
        assert (await beta.post("/search", json=query)).json()

        kept = await alpha.delete(source_path)
        assert kept.status_code == 200 and kept.json()["delete_after"] is None
        assert (await alpha.delete(source_path)).status_code == 404

        removed = await beta.delete(source_path)
        delete_after = datetime.fromisoformat(removed.json()["delete_after"])
        pending = await beta.get(
            "http://test/sources", params={"pending_deletion": "true"}
        )

        assert timedelta(days=29) < delete_after - datetime.now(UTC)
        assert delete_after - datetime.now(UTC) <= timedelta(days=30)
        assert [item["id"] for item in pending.json()] == [source["id"]]
        assert (await beta.post("/search", json=query)).json() == []

        reuploaded = await alpha.post("/sources/file", files={"file": _DOCUMENT})
        restored = await alpha.get(f"http://test{source_path}")

        assert reuploaded.status_code == 200
        assert reuploaded.json()["status"] == "unchanged"
        assert restored.json()["delete_after"] is None
        assert (await alpha.post("/search", json=query)).json()

        assert (await alpha.delete(source_path)).json()["delete_after"] is not None
        assert await documents.purge_expired_sources(storage) == 0

        await _expire_pending_deletions(database_url)
        assert not await worker.run_once(settings=settings, storage=storage)
        assert (await alpha.get(f"http://test{source_path}")).status_code == 404


async def test_deleting_a_collection_schedules_only_unshared_sources(
    settings, storage, api_client, create_collection
):
    beta_id = await create_collection("beta")

    async with api_client() as alpha, api_client(collection=beta_id) as beta:
        shared = await _upload(beta, _DOCUMENT)
        private = await _upload(beta, _PRIVATE)
        assert await worker.run_once(settings=settings, storage=storage)
        assert await worker.run_once(settings=settings, storage=storage)
        assert (await alpha.put(f"/sources/{shared['id']}")).status_code == 200
        conversation = (await beta.post("/conversations")).json()

        deleted = await alpha.delete(f"http://test/collections/{beta_id}")

        assert deleted.status_code == 204
        assert (
            await documents.get_source(storage, UUID(shared["id"]))
        ).delete_after is None
        assert (
            await documents.get_source(storage, UUID(private["id"]))
        ).delete_after is not None
        assert (
            await beta.get(f"/conversations/{conversation['id']}")
        ).status_code == 404
        assert [item["id"] for item in (await alpha.get("/sources")).json()] == [
            shared["id"]
        ]


async def test_any_removed_link_schedules_unlinked_sources(
    storage, store_vectors, collection_id, create_collection, database_url
):
    other_id = await create_collection("other")
    shared = await store_vectors([[1.0, 0.0, 0.0]])
    private = await store_vectors([[0.0, 1.0, 0.0]])
    await documents.add_collection_source(storage, other_id, shared.id)

    async with await psycopg.AsyncConnection.connect(database_url) as connection:
        await connection.execute(
            "DELETE FROM collections WHERE id = %s", (collection_id,)
        )

    assert (await documents.get_source(storage, shared.id)).delete_after is None
    assert (await documents.get_source(storage, private.id)).delete_after is not None

    async with await psycopg.AsyncConnection.connect(database_url) as connection:
        await connection.execute("DELETE FROM collection_sources")

    assert (await documents.get_source(storage, shared.id)).delete_after is not None


async def test_purge_waits_for_ingestion_work_to_finish(
    settings, storage, api_client, database_url
):
    async with api_client() as client:
        source = await _upload(client, _DOCUMENT)
        assert (await client.delete(f"/sources/{source['id']}")).status_code == 200

    await _expire_pending_deletions(database_url)

    assert await documents.purge_expired_sources(storage) == 0
    assert await worker.run_once(settings=settings, storage=storage)
    assert await documents.get_source(storage, UUID(source["id"])) is not None
    assert not await worker.run_once(settings=settings, storage=storage)
    assert await documents.get_source(storage, UUID(source["id"])) is None


async def test_collections_never_mix_embedding_models(
    settings, storage, api_client, create_collection
):
    other_id = await create_collection("other", embedding_model="another-model")

    async with api_client() as default, api_client(collection=other_id) as other:
        source = await _upload(default, _DOCUMENT)
        assert await worker.run_once(settings=settings, storage=storage)

        linked = await other.put(f"/sources/{source['id']}")
        uploaded = await other.post("/sources/file", files={"file": _PRIVATE})
        vector = await other.post("/search", json={"query": "token"})
        lexical = await other.post(
            "/search", json={"query": "token", "method": "lexical"}
        )

        assert linked.status_code == 409
        assert uploaded.status_code == 409
        assert vector.status_code == 409
        assert lexical.status_code == 200 and lexical.json() == []
        assert (await other.get("/sources")).json() == []
        assert not any((settings.data_dir / "ingestion").iterdir())


async def test_one_worker_indexes_identical_content_once_for_all_collections(
    settings, storage, api_client, create_collection
):
    alpha_id = await create_collection("alpha")
    beta_id = await create_collection("beta")

    async with (
        api_client(collection=alpha_id) as alpha,
        api_client(collection=beta_id) as beta,
    ):
        first = await _upload(alpha, _DOCUMENT)
        second = await _upload(beta, _DOCUMENT)

        assert second == first

        assert await worker.run_once(settings=settings, storage=storage)
        assert not await worker.run_once(settings=settings, storage=storage)

        job = await alpha.get(f"http://test{first['status_url']}")
        assert job.status_code == 200 and job.json()["status"] == "completed"

        alpha_chunks = await documents.list_chunks(storage, alpha_id)
        beta_chunks = await documents.list_chunks(storage, beta_id)
        assert alpha_chunks and alpha_chunks == beta_chunks
        assert {str(chunk.source_id) for chunk in alpha_chunks} == {first["id"]}

        duplicate = await beta.post("/sources/file", files={"file": _DOCUMENT})
        assert duplicate.status_code == 200
        assert duplicate.json()["id"] == first["id"]
        assert duplicate.json()["status"] == "unchanged"


async def test_collections_cannot_read_or_delete_each_others_data(
    settings, storage, api_client, create_collection
):
    async with (
        api_client(collection=await create_collection("alpha")) as alpha,
        api_client(collection=await create_collection("beta")) as beta,
    ):
        source = await _upload(alpha, _PRIVATE)
        assert await worker.run_once(settings=settings, storage=storage)
        conversation = (await alpha.post("/conversations")).json()

        source_path = f"/sources/{source['id']}"
        conversation_path = f"/conversations/{conversation['id']}"

        assert (await beta.get(conversation_path)).status_code == 404
        assert (await alpha.get(conversation_path)).status_code == 200
        assert (await beta.get(f"{conversation_path}/messages")).status_code == 404
        assert (
            await beta.post(f"{conversation_path}/messages", json={"query": "days"})
        ).status_code == 404
        assert (await beta.get("/sources")).json() == []
        assert (await beta.get("/conversations")).json() == []

        assert (await beta.delete(source_path)).status_code == 404
        assert (await beta.delete(conversation_path)).status_code == 404
        assert [item["id"] for item in (await alpha.get("/sources")).json()] == [
            source["id"]
        ]
        assert (await alpha.get(conversation_path)).status_code == 200

        query = {"query": "retention", "method": "hybrid"}
        assert (await beta.post("/search", json=query)).json() == []
        answer = (await beta.post("/ask", json=query)).json()
        assert answer["matches"] == answer["citations"] == []

        matches = (await alpha.post("/search", json=query)).json()
        assert matches and {match["source_id"] for match in matches} == {source["id"]}

        removed = await alpha.delete(source_path)
        assert removed.status_code == 200 and removed.json()["id"] == source["id"]
        assert (await alpha.get("/sources")).json() == []
        assert (await alpha.delete(conversation_path)).status_code == 204


async def test_collection_paths_still_require_the_api_key(settings, collection_id):
    path = f"/collections/{collection_id}/sources"

    async with AsyncClient(
        transport=ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        assert (await client.get(path)).status_code == 401
        assert (
            await client.get(path, headers={"Authorization": "Bearer wrong"})
        ).status_code == 401
        assert (
            await client.get(
                path, headers={"Authorization": f"Bearer {settings.api_key}"}
            )
        ).status_code == 200


async def test_rows_cannot_reference_missing_collections_or_sources(
    storage, store_vectors, database_url
):
    source = await store_vectors([[1.0, 0.0, 0.0]])

    async with await psycopg.AsyncConnection.connect(database_url) as connection:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            await connection.execute(
                "INSERT INTO collection_sources (collection_id, source_id)"
                " VALUES (%s, %s)",
                (uuid4(), source.id),
            )

    async with await psycopg.AsyncConnection.connect(database_url) as connection:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            await connection.execute(
                "INSERT INTO chunks (id, source_id, chunk_index, content)"
                " VALUES (%s, %s, 99, 'leak')",
                (uuid4(), uuid4()),
            )

    async with await psycopg.AsyncConnection.connect(database_url) as connection:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            await connection.execute(
                "INSERT INTO conversations (id, collection_id) VALUES (%s, %s)",
                (uuid4(), uuid4()),
            )

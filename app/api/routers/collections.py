"""Collection creation, listing, renaming, and deletion endpoints."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.dependencies import (
    CollectionDependency,
    SettingsDependency,
    StorageDependency,
)
from app.api.schemas.collections import CollectionRequest, CollectionResponse
from app.collection import MAX_COLLECTION_NAME_LENGTH
from app.storage import collections
from app.storage.collections import CollectionBusy, CollectionNotFound
from app.storage.records import Collection

router = APIRouter(tags=["collections"])


def _collection_response(collection: Collection) -> CollectionResponse:
    """Convert a stored collection into its HTTP response.

    Args:
        collection: Stored collection record.

    Returns:
        Public collection metadata.
    """

    return CollectionResponse(
        id=collection.id,
        name=collection.name,
        embedding_provider=collection.embedding_provider,
        embedding_model=collection.embedding_model,
        created_at=collection.created_at,
        updated_at=collection.updated_at,
    )


@router.post(
    "/collections",
    response_model=CollectionResponse,
    status_code=201,
    summary="Create a collection",
)
async def create_collection(
    request: CollectionRequest,
    settings: SettingsDependency,
    storage: StorageDependency,
) -> CollectionResponse:
    """Create a named collection in the server's current embedding space.

    ### Request body
    - `name`: Display name without control characters or surrounding
      whitespace. Names need not be unique; the returned UUID identifies the
      collection.

    ### Responses
    - **201**: Collection UUID, name, and embedding provider/model.
    - **401**: Missing or invalid bearer token.
    - **422**: Invalid name.

    The embedding provider and model are fixed at creation, so vectors from
    different models are never mixed in one collection.
    """

    collection = await collections.create_collection(
        storage,
        name=request.name,
        embedding_provider=settings.embedding_provider,
        embedding_model=settings.embedding_model_name,
    )

    return _collection_response(collection)


@router.get(
    "/collections",
    response_model=list[CollectionResponse],
    summary="List collections",
)
async def list_collections(
    storage: StorageDependency,
    name: Annotated[
        str | None, Query(min_length=1, max_length=MAX_COLLECTION_NAME_LENGTH)
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[CollectionResponse]:
    """List a page of collections in name order.

    ### Parameters
    - `name`: Optional exact name; may match several collections.
    - `limit`: Maximum collections, from 1 to 100; defaults to 50.
    - `offset`: Number of collections to skip; defaults to 0.

    ### Responses
    - **200**: Collection metadata; an empty list when nothing matches.
    - **401**: Missing or invalid bearer token.
    - **422**: Invalid parameters.
    """

    items = await collections.list_collections(
        storage, name=name, limit=limit, offset=offset
    )

    return [_collection_response(collection) for collection in items]


@router.get(
    "/collections/{collection_id}",
    response_model=CollectionResponse,
    summary="Read a collection",
)
async def get_collection(collection: CollectionDependency) -> CollectionResponse:
    """Read a collection's name and embedding space.

    ### Responses
    - **200**: Collection metadata.
    - **401**: Missing or invalid bearer token.
    - **404**: Collection not found.
    - **422**: Invalid collection UUID.
    """

    return _collection_response(collection)


@router.patch(
    "/collections/{collection_id}",
    response_model=CollectionResponse,
    summary="Rename a collection",
)
async def rename_collection(
    request: CollectionRequest,
    collection: CollectionDependency,
    storage: StorageDependency,
) -> CollectionResponse:
    """Rename a collection; its UUID, sources, and conversations are unchanged.

    ### Request body
    - `name`: New display name.

    ### Responses
    - **200**: Renamed collection.
    - **401**: Missing or invalid bearer token.
    - **404**: Collection not found.
    - **422**: Invalid UUID or name.
    """

    try:
        renamed = await collections.rename_collection(
            storage, collection.id, request.name
        )

    except CollectionNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    return _collection_response(renamed)


@router.delete(
    "/collections/{collection_id}",
    status_code=204,
    summary="Delete a collection",
)
async def delete_collection(
    collection: CollectionDependency, storage: StorageDependency
) -> Response:
    """Delete a collection with its conversations and source links.

    Sources are shared and are not deleted here. A source that no other
    collection contains becomes pending deletion; adding it to a collection
    within 30 days restores it.

    ### Responses
    - **204**: Collection deleted.
    - **401**: Missing or invalid bearer token.
    - **404**: Collection not found.
    - **409**: A conversation turn in the collection is in progress.
    - **422**: Invalid collection UUID.
    """

    try:
        await collections.delete_collection(storage, collection.id)

    except CollectionNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    except CollectionBusy as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    return Response(status_code=204)

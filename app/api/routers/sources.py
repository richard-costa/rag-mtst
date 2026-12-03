"""Source library, collection membership, and upload endpoints."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import JSONResponse

from app.api.dependencies import (
    CollectionDependency,
    SettingsDependency,
    StorageDependency,
)
from app.api.schemas.sources import SourceDetailsResponse, SourceResponse
from app.ingestion import cleanup_ingestion_inputs, enqueue_bytes
from app.storage import documents
from app.storage.collections import CollectionNotFound, EmbeddingSpaceMismatch
from app.storage.documents import SourceBusy, SourceNotFound
from app.storage.records import SourceSummary

router = APIRouter(tags=["sources"])
collection_router = APIRouter(tags=["collection sources"])


def _source_details(source: SourceSummary) -> SourceDetailsResponse:
    """Convert a stored source summary into its HTTP response.

    Args:
        source: Stored source with its chunk count.

    Returns:
        Public source metadata.
    """

    return SourceDetailsResponse(
        id=source.id,
        source_type=source.source_type,
        title=source.title,
        reference=source.reference,
        mime_type=source.mime_type,
        embedding_provider=source.embedding_provider,
        embedding_model=source.embedding_model,
        chunk_count=source.chunk_count,
        delete_after=source.delete_after,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


@router.get(
    "/sources", response_model=list[SourceDetailsResponse], summary="List sources"
)
async def list_sources(
    storage: StorageDependency,
    pending_deletion: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SourceDetailsResponse]:
    """List a page of all sources, in any collection or none, newest first.

    ### Parameters
    - `pending_deletion`: Only list sources that no collection contains; each
      is deleted at its `delete_after` time unless added to a collection again.
    - `limit`: Maximum sources, from 1 to 100; defaults to 50.
    - `offset`: Number of sources to skip; defaults to 0.

    ### Responses
    - **200**: Source metadata with current indexed chunk counts.
    - **401**: Missing or invalid bearer token.
    - **422**: Invalid parameters.
    """

    sources = await documents.list_sources(
        storage, pending_deletion=pending_deletion, limit=limit, offset=offset
    )

    return [_source_details(source) for source in sources]


@router.get(
    "/sources/{source_id}",
    response_model=SourceDetailsResponse,
    summary="Read a source",
)
async def get_source(
    source_id: UUID, storage: StorageDependency
) -> SourceDetailsResponse:
    """Read the metadata of a source.

    ### Parameter
    - `source_id`: Source UUID returned by source submission.

    ### Responses
    - **200**: Source metadata with its current indexed chunk count.
    - **401**: Missing or invalid bearer token.
    - **404**: Source not found.
    - **422**: Invalid source UUID.
    """

    source = await documents.get_source(storage, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")

    return _source_details(source)


@router.delete("/sources/{source_id}", status_code=204, summary="Delete a source")
async def delete_source(
    source_id: UUID,
    settings: SettingsDependency,
    storage: StorageDependency,
) -> Response:
    """Delete a source immediately from every collection, with its chunks and jobs.

    To remove a source from only one collection, use the collection's source
    endpoint instead.

    ### Parameter
    - `source_id`: Source UUID returned by source submission.

    ### Responses
    - **204**: Source deleted; it no longer appears in search or answers.
    - **401**: Missing or invalid bearer token.
    - **404**: Source not found.
    - **409**: An ingestion job for the source is pending or running.
    - **422**: Invalid source UUID.

    Saved conversation citations are snapshots and remain unchanged.
    """

    await cleanup_ingestion_inputs(settings=settings, storage=storage)

    try:
        await documents.delete_source(storage, source_id)
    except SourceNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except SourceBusy as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    return Response(status_code=204)


@collection_router.get(
    "/sources",
    response_model=list[SourceDetailsResponse],
    summary="List collection sources",
)
async def list_collection_sources(
    collection: CollectionDependency,
    storage: StorageDependency,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SourceDetailsResponse]:
    """List a page of the collection's sources, most recently added first.

    ### Parameters
    - `limit`: Maximum sources, from 1 to 100; defaults to 50.
    - `offset`: Number of sources to skip; defaults to 0.

    ### Responses
    - **200**: Source metadata with current indexed chunk counts.
    - **401**: Missing or invalid bearer token.
    - **404**: Collection not found.
    - **422**: Invalid parameters.

    A source with pending first-time indexing reports zero chunks.
    """

    sources = await documents.list_collection_sources(
        storage, collection.id, limit=limit, offset=offset
    )

    return [_source_details(source) for source in sources]


@collection_router.put(
    "/sources/{source_id}",
    response_model=SourceDetailsResponse,
    summary="Add an existing source to the collection",
)
async def add_collection_source(
    source_id: UUID, collection: CollectionDependency, storage: StorageDependency
) -> SourceDetailsResponse:
    """Add an already indexed source without uploading or processing it again.

    Adding a source that is pending deletion restores it. Adding a source the
    collection already contains changes nothing.

    ### Parameter
    - `source_id`: Source UUID.

    ### Responses
    - **200**: Source metadata.
    - **401**: Missing or invalid bearer token.
    - **404**: Collection or source not found.
    - **409**: The source was embedded with a different model than the collection.
    - **422**: Invalid UUID.
    """

    try:
        source = await documents.add_collection_source(
            storage, collection.id, source_id
        )

    except (CollectionNotFound, SourceNotFound) as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    except EmbeddingSpaceMismatch as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    return _source_details(source)


@collection_router.delete(
    "/sources/{source_id}",
    response_model=SourceDetailsResponse,
    summary="Remove a source from the collection",
)
async def remove_collection_source(
    source_id: UUID, collection: CollectionDependency, storage: StorageDependency
) -> SourceDetailsResponse:
    """Remove a source from this collection only; other collections keep it.

    A source left in no collection becomes pending deletion: its `delete_after`
    time is set 30 days ahead, and adding it to any collection before then
    restores it.

    ### Parameter
    - `source_id`: Source UUID.

    ### Responses
    - **200**: Source metadata, including `delete_after` when pending deletion.
    - **401**: Missing or invalid bearer token.
    - **404**: Collection not found, or the source is not in it.
    - **422**: Invalid UUID.
    """

    try:
        source = await documents.remove_collection_source(
            storage, collection.id, source_id
        )

    except SourceNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    return _source_details(source)


@collection_router.post(
    "/sources/file",
    response_model=SourceResponse,
    status_code=202,
    summary="Submit a document for indexing",
)
async def add_source_file(
    file: Annotated[UploadFile, File(description="A supported document file")],
    collection: CollectionDependency,
    settings: SettingsDependency,
    storage: StorageDependency,
    reindex: bool = False,
    extraction_method: Literal["parser", "visual"] = "parser",
) -> SourceResponse | JSONResponse:
    """Upload a document into the collection and submit durable indexing work.

    Identical content already indexed with the collection's embedding model is
    one shared source: it is added to the collection without processing again.

    ### Inputs
    - `file`: Multipart TXT, Markdown, PDF, DOCX, or PPTX upload with a filename.
    - `reindex`: Query flag allowing replacement of an existing index; the new
      index is used by every collection containing the source.
    - `extraction_method`: Query selection, `parser` (default) or `visual`.
      Unsupported input never silently falls back to another extraction method.

    ### Responses
    - **202**: A new or matching active job; poll the returned `status_url`.
    - **200**: Source already indexed with the same extraction profile; no job.
    - **401**: Missing or invalid bearer token.
    - **404**: Collection not found.
    - **409**: The server's embedding model differs from the collection's.
    - **422**: Invalid filename, unsupported input, or conflicting submission.

    A separate worker processes queued jobs. File bytes are staged temporarily,
    not permanently archived; unsuccessful reindexing preserves the prior index.
    """

    if not file.filename:
        raise HTTPException(
            status_code=422, detail="The uploaded file needs a filename"
        )

    try:
        result = await enqueue_bytes(
            await file.read(),
            source_name=file.filename,
            collection_id=collection.id,
            settings=settings,
            storage=storage,
            reindex=reindex,
            extraction_method=extraction_method,
        )

    except CollectionNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    except EmbeddingSpaceMismatch as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    job = result.job
    response = SourceResponse(
        id=str(result.source.id),
        status="unchanged" if job is None else job.status,
        job_id=str(job.id) if job is not None else None,
        status_url=f"/jobs/{job.id}" if job is not None else None,
    )

    if job is not None:
        return response

    return JSONResponse(status_code=200, content=response.model_dump())

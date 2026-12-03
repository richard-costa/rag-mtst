"""Source retrieval endpoints."""

from fastapi import APIRouter, HTTPException

from app.api.dependencies import (
    CollectionDependency,
    SettingsDependency,
    StorageDependency,
)
from app.api.schemas.search import SearchMatchResponse, SearchRequest
from app.api.services import search_match_response
from app.embeddings import EmbeddingError
from app.retrieval import search
from app.storage.collections import CollectionNotFound, EmbeddingSpaceMismatch

router = APIRouter(tags=["search"])


@router.post(
    "/search",
    response_model=list[SearchMatchResponse],
    summary="Search source passages",
)
async def search_sources(
    request: SearchRequest,
    collection: CollectionDependency,
    settings: SettingsDependency,
    storage: StorageDependency,
) -> list[SearchMatchResponse]:
    """Retrieve the collection's source passages without generating an answer.

    ### Request body
    - `query`: Search text.
    - `method`, `limit`, `window`: Optional retrieval settings; omitted values use
      server defaults. In window mode, `limit` counts seeds before expansion.
    - `assembly`: `document` (default) or `score` for window mode.

    ### Ordering and scores
    Overlapping same-source windows are merged and deduplicated.
    Default windows merge and follow document order, ranked by best seed.
    Score assembly visits ranked seeds first with deduplicated adjacent context.
    Scores are method-specific diagnostics, not probabilities or comparable
    across methods. A null score identifies a neighbor added as context.

    ### Responses
    - **200**: Matching passages; an empty list means no matches.
    - **401**: Missing or invalid bearer token.
    - **404**: Collection not found.
    - **409**: Vector search with a server embedding model that differs from the
      collection's.
    - **422**: Invalid request or retrieval settings.
    - **502**: Embedding provider failure.
    """

    try:
        matches = await search(
            request.query,
            collection_id=collection.id,
            limit=request.limit,
            method=request.method,
            window=request.window,
            assembly=request.assembly,
            settings=settings,
            storage=storage,
        )

    except CollectionNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    except EmbeddingSpaceMismatch as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    except EmbeddingError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    return [search_match_response(match) for match in matches]

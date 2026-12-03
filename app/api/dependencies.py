"""Application-scoped resources and HTTP authentication dependencies."""

from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Path, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings
from app.storage import collections
from app.storage.database import Database
from app.storage.records import Collection


async def get_api_settings(request: Request) -> Settings:
    """Resolve the configuration owned by this application.

    Args:
        request: Incoming request identifying the application.

    Returns:
        Server configuration and defaults; it does not select a collection.
    """

    return request.app.state.settings


async def get_storage(request: Request) -> Database:
    """Resolve the database handle owned by this application.

    Args:
        request: Incoming request identifying the application.

    Returns:
        Application database handle; no connection is opened here.
    """

    return request.app.state.storage


SettingsDependency = Annotated[Settings, Depends(get_api_settings)]
StorageDependency = Annotated[Database, Depends(get_storage)]


async def get_collection(
    collection_id: Annotated[
        UUID,
        Path(
            description=(
                "Collection UUID returned at creation. Selects data only; callers "
                "must authorize collection access before forwarding requests."
            ),
        ),
    ],
    storage: StorageDependency,
) -> Collection:
    """Load the collection that scopes the request.

    Args:
        collection_id: Collection UUID from the request path.
        storage: Application database handle.

    Returns:
        Existing collection.

    Raises:
        HTTPException: A 404 response when the collection does not exist.
    """

    collection = await collections.get_collection(storage, collection_id)
    if collection is None:
        raise HTTPException(status_code=404, detail="Collection not found")

    return collection


CollectionDependency = Annotated[Collection, Depends(get_collection)]


async def authenticate(
    settings: SettingsDependency,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
) -> None:
    """Validate the shared bearer token using constant-time comparison.

    Args:
        settings: Configuration containing the server's API token.
        credentials: Parsed bearer credentials, or None when absent or malformed.

    Raises:
        HTTPException: A 401 response for missing or invalid credentials.
    """

    configured_key = (settings.api_key or "").encode("utf-8")
    if (
        credentials is None
        or not configured_key
        or not compare_digest(credentials.credentials.encode("utf-8"), configured_key)
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

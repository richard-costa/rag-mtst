"""HTTP collection request and response models."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict

from app.collection import validate_collection_name

CollectionName = Annotated[str, AfterValidator(validate_collection_name)]


class CollectionRequest(BaseModel):
    """Name for a new or renamed collection."""

    model_config = ConfigDict(extra="forbid")

    name: CollectionName


class CollectionResponse(BaseModel):
    """Collection identity, name, and fixed embedding space."""

    id: UUID
    name: str
    embedding_provider: str
    embedding_model: str
    created_at: datetime
    updated_at: datetime

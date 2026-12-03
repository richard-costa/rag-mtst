"""HTTP source response models."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class SourceResponse(BaseModel):
    """Source identifier and the associated ingestion status."""

    id: str
    status: Literal["pending", "running", "unchanged"]
    job_id: str | None
    status_url: str | None


class SourceDetailsResponse(BaseModel):
    """Stored source metadata, indexed chunk count, and deletion schedule."""

    id: UUID
    source_type: Literal["file", "url"]
    title: str
    reference: str
    mime_type: str | None
    embedding_provider: str
    embedding_model: str
    chunk_count: int
    delete_after: datetime | None
    created_at: datetime
    updated_at: datetime

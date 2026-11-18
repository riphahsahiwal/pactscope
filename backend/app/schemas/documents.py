"""Pydantic schemas for document-version resources (API.md §5, §7).

The storage key and any filesystem path are NEVER returned: the
client learns the version id, the SHA-256, and the metadata — the
original bytes only ever arrive through the authorized download
endpoint.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class DocumentVersionOut(BaseModel):
    """One document version, as returned by the API."""

    id: UUID
    contract_id: UUID
    version_number: int
    original_filename: str | None = None
    mime_type: str
    file_size_bytes: int
    sha256: str
    page_count: int | None = None
    extraction_status: str | None = None
    extraction_metadata: dict = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentVersionListOut(BaseModel):
    """A contract's versions, in version order."""

    items: list[DocumentVersionOut] = Field(default_factory=list)
    total: int = 0


class DocumentPageOut(BaseModel):
    """One extracted page: text, quality, and extraction detail."""

    page_number: int
    text_content: str | None = None
    extraction_quality: str | None = None
    metadata: dict = Field(default_factory=dict)

    model_config = {"from_attributes": True}


class DocumentPageListOut(BaseModel):
    """Paginated page rows, in page order."""

    items: list[DocumentPageOut] = Field(default_factory=list)
    total: int = 0


class UploadOut(BaseModel):
    """The 202 (or idempotent 200) response to an upload."""

    document_version_id: UUID
    status: str
    sha256: str
    duplicate: bool = False
    message: str = "Document accepted for processing."

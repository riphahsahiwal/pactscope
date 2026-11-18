"""Pydantic schemas for audit events (API.md section 6; M1 Activity
section, doc 05 §6.4)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class AuditEventOut(BaseModel):
    """One audit event: metadata only, never document excerpts.

    Constructed explicitly in the route: the ORM attribute is
    ``metadata_`` (the column is ``metadata``), so from_attributes
    cannot populate this field (same pattern as DocumentPageOut).
    """

    id: UUID
    event_type: str
    actor_user_id: UUID | None = None
    resource_type: str | None = None
    resource_id: UUID | None = None
    metadata: dict = Field(default_factory=dict)
    created_at: datetime


class AuditEventListOut(BaseModel):
    """Newest-first audit events for one contract."""

    items: list[AuditEventOut] = Field(default_factory=list)
    total: int = 0

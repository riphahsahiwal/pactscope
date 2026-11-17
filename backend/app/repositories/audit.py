"""Audit-event repository.

Audit events are append-only. ``metadata`` holds allowlisted metadata
only — never contract text, excerpts, secrets, tokens, or signed URLs.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.models.tables import AuditEvent


def record_event(
    db: Session,
    *,
    organization_id: UUID,
    event_type: str,
    actor_user_id: UUID | None = None,
    resource_type: str | None = None,
    resource_id: UUID | None = None,
    metadata: dict | None = None,
) -> AuditEvent:
    """Insert one audit event in the current transaction."""
    event = AuditEvent(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        event_type=event_type,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata_=metadata or {},
    )
    db.add(event)
    return event

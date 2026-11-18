"""Audit-event repository.

Audit events are append-only. ``metadata`` holds allowlisted metadata
only — never contract text, excerpts, secrets, tokens, or signed URLs.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import AuditEvent, Contract, DocumentVersion, OrganizationMember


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


def list_events_for_contract(
    db: Session, user_id: UUID, contract_id: UUID, *, limit: int = 50
) -> list[AuditEvent]:
    """Audit events for one contract, newest first (M1 detail Activity
    section, doc 05 §6.4): events on the contract itself, plus events
    on its document versions. Membership-joined, like every other
    repository query — a caller only ever sees their own tenant's
    events. Metadata only, never document excerpts."""
    version_ids = select(DocumentVersion.id).where(DocumentVersion.contract_id == contract_id)
    stmt = (
        select(AuditEvent)
        .join(Contract, Contract.organization_id == AuditEvent.organization_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(Contract.id == contract_id)
        .where(
            (AuditEvent.resource_id == contract_id)
            | (
                (AuditEvent.resource_type == "document_version")
                & (AuditEvent.resource_id.in_(version_ids))
            )
        )
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())

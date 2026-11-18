"""Clause repository.

Every query joins ``organization_members`` so a caller only ever
sees clauses in organisations they belong to. RLS enforces the same
rule in the database; the join is defence in depth, not a
replacement. A lookup of another tenant's clause returns None — the
caller must not learn which case failed.
"""

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.tables import Clause, Contract, DocumentVersion, OrganizationMember


def _member_clauses(db: Session, user_id: UUID):  # type: ignore[no-untyped-def]
    """Clauses visible to the user (membership join)."""
    return (
        select(Clause)
        .join(DocumentVersion, DocumentVersion.id == Clause.document_version_id)
        .join(Contract, Contract.id == DocumentVersion.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
    )


def get_clause(db: Session, user_id: UUID, clause_id: UUID) -> Clause | None:
    """One clause the caller may see, or None (incl. other tenants')."""
    stmt = _member_clauses(db, user_id).where(Clause.id == clause_id)
    return db.execute(stmt).scalars().first()


def list_clauses(
    db: Session,
    user_id: UUID,
    version_id: UUID,
    *,
    clause_type: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[Clause]:
    """Clauses of a version the caller may see, in ordinal order."""
    stmt = (
        _member_clauses(db, user_id)
        .where(Clause.document_version_id == version_id)
        .order_by(Clause.ordinal.asc())
    )
    if clause_type is not None:
        stmt = stmt.where(Clause.clause_type == clause_type)
    return list(db.execute(stmt.limit(limit).offset(offset)).scalars().all())


def count_clauses(
    db: Session, user_id: UUID, version_id: UUID, *, clause_type: str | None = None
) -> int:
    """How many clauses a visible version has (optionally filtered)."""
    stmt = (
        select(func.count())
        .select_from(Clause)
        .join(DocumentVersion, DocumentVersion.id == Clause.document_version_id)
        .join(Contract, Contract.id == DocumentVersion.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(Clause.document_version_id == version_id)
    )
    if clause_type is not None:
        stmt = stmt.where(Clause.clause_type == clause_type)
    return int(db.execute(stmt).scalar_one())


def delete_for_version(db: Session, version_id: UUID) -> None:
    """Delete every clause of a version (re-segmentation; caller
    already authorized the version)."""
    db.execute(delete(Clause).where(Clause.document_version_id == version_id))

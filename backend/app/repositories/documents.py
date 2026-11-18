"""Document-version and page repository.

Every query joins ``organization_members`` so a caller only ever sees
versions and pages in organisations they belong to. RLS enforces the
same rule in the database; the join is defence in depth, not a
replacement. A lookup of another tenant's version returns None — the
caller must not learn which case failed.
"""

from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models.tables import Contract, DocumentPage, DocumentVersion, OrganizationMember


def _member_versions(db: Session, user_id: UUID) -> Select[DocumentVersion]:
    """Versions visible to the user (membership join)."""
    return (
        select(DocumentVersion)
        .join(Contract, Contract.id == DocumentVersion.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
    )


def get_version(db: Session, user_id: UUID, version_id: UUID) -> DocumentVersion | None:
    """One version the caller may see, or None (incl. other tenants')."""
    stmt = _member_versions(db, user_id).where(DocumentVersion.id == version_id)
    return db.execute(stmt).scalars().first()


def list_versions(db: Session, user_id: UUID, contract_id: UUID) -> list[DocumentVersion]:
    """All versions of a contract the caller may see, in version order."""
    stmt = (
        _member_versions(db, user_id)
        .where(DocumentVersion.contract_id == contract_id)
        .order_by(DocumentVersion.version_number.asc())
    )
    return list(db.execute(stmt).scalars().all())


def count_versions_for_contract(db: Session, contract_id: UUID) -> int:
    """How many versions a contract has (internal; caller already authorized)."""
    stmt = (
        select(func.count())
        .select_from(DocumentVersion)
        .where(DocumentVersion.contract_id == contract_id)
    )
    return int(db.execute(stmt).scalar_one())


def latest_version_for_contract(db: Session, contract_id: UUID) -> DocumentVersion | None:
    """The highest-numbered version of a contract (internal)."""
    stmt = (
        select(DocumentVersion)
        .where(DocumentVersion.contract_id == contract_id)
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    return db.execute(stmt).scalars().first()


def list_pages(
    db: Session, user_id: UUID, version_id: UUID, *, limit: int, offset: int
) -> list[DocumentPage]:
    """Page rows of a version the caller may see, in page order."""
    stmt = (
        select(DocumentPage)
        .join(DocumentVersion, DocumentVersion.id == DocumentPage.document_version_id)
        .join(Contract, Contract.id == DocumentVersion.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(DocumentPage.document_version_id == version_id)
        .order_by(DocumentPage.page_number.asc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.execute(stmt).scalars().all())


def count_pages(db: Session, user_id: UUID, version_id: UUID) -> int:
    """How many page rows a visible version has."""
    stmt = (
        select(func.count())
        .select_from(DocumentPage)
        .join(DocumentVersion, DocumentVersion.id == DocumentPage.document_version_id)
        .join(Contract, Contract.id == DocumentVersion.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(DocumentPage.document_version_id == version_id)
    )
    return int(db.execute(stmt).scalar_one())

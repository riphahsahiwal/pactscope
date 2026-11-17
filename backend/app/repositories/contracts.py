"""Contract repository.

Every query joins ``organization_members`` so a caller only ever sees
contracts in organisations they belong to. RLS enforces the same rule
in the database; the join is defence in depth, not a replacement.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Contract, OrganizationMember


def list_contracts(db: Session, user_id: UUID) -> list[Contract]:
    """List the caller's contracts, newest first."""
    stmt = (
        select(Contract)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .order_by(Contract.updated_at.desc(), Contract.id.desc())
    )
    return list(db.execute(stmt).scalars().all())


def get_contract(db: Session, user_id: UUID, contract_id: UUID) -> Contract | None:
    """Return one contract, or None (including when it belongs to another
    tenant — callers must not learn which)."""
    stmt = (
        select(Contract)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(Contract.id == contract_id)
    )
    return db.execute(stmt).scalars().first()

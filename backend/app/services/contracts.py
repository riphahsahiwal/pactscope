"""Contract application service (thin in M0: list and detail only)."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.core.errors import ApiError, not_found
from app.database.tenant import set_tenant_context
from app.models.tables import Contract
from app.repositories import contracts as repo
from app.schemas.contracts import ContractCreateIn


def create_contract(db: Session, user: CurrentUser, data: ContractCreateIn) -> Contract:
    """Create a contract in the caller's (first) organization.

    The client never supplies an organization id (API.md §1). M1 is a
    single-user MVP: the first organization (sorted by id) is the
    target. A user with no organization cannot create a contract.
    """
    set_tenant_context(db, user.user_id)
    if not user.organization_ids:
        raise ApiError(403, "FORBIDDEN", "Access is not allowed.")
    contract = Contract(
        organization_id=sorted(user.organization_ids)[0],
        title=data.title,
        contract_type=data.contract_type,
        counterparty_name=data.counterparty_name,
        governing_law=data.governing_law,
        status="draft",
        created_by=user.user_id,
    )
    db.add(contract)
    db.commit()
    # The tenant setting is TRANSACTION-local: the commit above ends
    # the transaction and clears it. Re-set it before refresh, or RLS
    # returns no rows and the refresh fails (same class as the
    # run_extraction context fix, 2026-11-18).
    set_tenant_context(db, user.user_id)
    db.refresh(contract)
    return contract


def list_contracts(db: Session, user: CurrentUser) -> list[Contract]:
    """List the caller's contracts."""
    set_tenant_context(db, user.user_id)
    return repo.list_contracts(db, user.user_id)


def get_contract(db: Session, user: CurrentUser, contract_id: UUID) -> Contract:
    """Return one contract, or 404 (also for other tenants' contracts)."""
    set_tenant_context(db, user.user_id)
    contract = repo.get_contract(db, user.user_id, contract_id)
    if contract is None:
        raise not_found()
    return contract

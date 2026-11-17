"""Contract application service (thin in M0: list and detail only)."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.core.errors import not_found
from app.database.tenant import set_tenant_context
from app.models.tables import Contract
from app.repositories import contracts as repo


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

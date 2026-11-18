"""Contract endpoints (API.md section 5).

M0 implements list and detail only. Both require authentication and are
tenant-scoped: a caller sees only contracts in organisations they belong
to, and a lookup of another tenant's contract returns 404.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.errors import not_found
from app.database.session import get_db
from app.database.tenant import set_tenant_context
from app.repositories import audit as audit_repo
from app.repositories import contracts as contracts_repo
from app.schemas.audit import AuditEventListOut, AuditEventOut
from app.schemas.contracts import ContractCreateIn, ContractListOut, ContractOut
from app.services import contracts as service

router = APIRouter()


@router.post("/contracts", response_model=ContractOut, status_code=status.HTTP_201_CREATED)
def create_contract(
    body: ContractCreateIn,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContractOut:
    """Create a contract in the caller's organization (M1)."""
    contract = service.create_contract(db, user, body)
    return ContractOut.model_validate(contract)


@router.get("/contracts", response_model=ContractListOut)
def list_contracts(
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContractListOut:
    """List the caller's contracts."""
    items = service.list_contracts(db, user)
    return ContractListOut(
        items=[ContractOut.model_validate(c) for c in items],
        total=len(items),
    )


@router.get("/contracts/{contract_id}", response_model=ContractOut)
def get_contract(
    contract_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContractOut:
    """Return one contract, or 404."""
    contract = service.get_contract(db, user, contract_id)
    return ContractOut.model_validate(contract)


@router.get("/contracts/{contract_id}/audit-events", response_model=AuditEventListOut)
def list_contract_audit_events(
    contract_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuditEventListOut:
    """Audit events for one contract, newest first (M1 detail Activity
    section, doc 05 §6.4). A cross-tenant contract returns 404, never
    a hint that it exists."""
    set_tenant_context(db, user.user_id)
    contract = contracts_repo.get_contract(db, user.user_id, contract_id)
    if contract is None:
        raise not_found()
    events = audit_repo.list_events_for_contract(db, user.user_id, contract_id)
    return AuditEventListOut(
        items=[
            AuditEventOut(
                id=e.id,
                event_type=e.event_type,
                actor_user_id=e.actor_user_id,
                resource_type=e.resource_type,
                resource_id=e.resource_id,
                metadata=dict(e.metadata_ or {}),
                created_at=e.created_at,
            )
            for e in events
        ],
        total=len(events),
    )

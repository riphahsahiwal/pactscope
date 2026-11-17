"""Contract endpoints (API.md section 5).

M0 implements list and detail only. Both require authentication and are
tenant-scoped: a caller sees only contracts in organisations they belong
to, and a lookup of another tenant's contract returns 404.
"""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, get_current_user
from app.database.session import get_db
from app.schemas.contracts import ContractListOut, ContractOut
from app.services import contracts as service

router = APIRouter()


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

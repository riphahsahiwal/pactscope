"""Pydantic schemas for contract resources (API.md section 6)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ContractOut(BaseModel):
    """A contract as returned by the API."""

    id: UUID
    organization_id: UUID
    title: str
    contract_type: str | None = None
    # Stored by create (M1) and needed by the detail screen (doc 05
    # §6); omitted from the original M0 response by mistake — the
    # columns exist on the model, the schema just did not expose them.
    counterparty_name: str | None = None
    governing_law: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ContractListOut(BaseModel):
    """A paginated list of contracts (M0: single page, limit applied)."""

    items: list[ContractOut] = Field(default_factory=list)
    total: int = 0


class ContractCreateIn(BaseModel):
    """Create-contract body (M1). No organization id is accepted from
    the client (API.md §1): the contract is created in the caller's
    (first) organization — single-user MVP behaviour, recorded in
    API.md §6."""

    title: str = Field(min_length=1, max_length=500)
    contract_type: str | None = Field(default=None, max_length=100)
    counterparty_name: str | None = Field(default=None, max_length=500)
    governing_law: str | None = Field(default=None, max_length=200)


class DevTokenIn(BaseModel):
    """Local dev-token request body (local mode only)."""

    email: str


class DevTokenOut(BaseModel):
    """A local dev token. Never log this value."""

    access_token: str
    token_type: str = "bearer"

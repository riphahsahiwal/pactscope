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
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ContractListOut(BaseModel):
    """A paginated list of contracts (M0: single page, limit applied)."""

    items: list[ContractOut] = Field(default_factory=list)
    total: int = 0


class DevTokenIn(BaseModel):
    """Local dev-token request body (local mode only)."""

    email: str


class DevTokenOut(BaseModel):
    """A local dev token. Never log this value."""

    access_token: str
    token_type: str = "bearer"

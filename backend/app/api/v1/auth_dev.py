"""Local-only development token endpoint.

POST /api/v1/auth/dev-token issues a short-lived JWT for a user that
already exists in the local ``auth.users`` stub table. It works ONLY when
``APP_ENV=local`` and ``LOCAL_AUTH_JWT_SECRET`` is configured.

This endpoint does not exist in the hosted product: Gate 2 replaces it
with Supabase Auth. It is refused (403) in any other environment, and it
is never used to create users — the caller must already exist.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.local import TokenError, issue_dev_token
from app.core.errors import ApiError
from app.database.session import get_db
from app.schemas.contracts import DevTokenIn, DevTokenOut

router = APIRouter()


@router.post("/auth/dev-token", response_model=DevTokenOut)
def issue_dev_token_endpoint(body: DevTokenIn, db: Session = Depends(get_db)) -> DevTokenOut:
    """Issue a local dev token for an existing local user."""
    row = db.execute(
        text("SELECT id, email FROM auth.users WHERE email = :email"),
        {"email": body.email},
    ).first()
    if row is None:
        # Same response as a bad token: no existence leak, no user enum.
        raise ApiError(401, "UNAUTHENTICATED", "Authentication is required.")
    try:
        token = issue_dev_token(row.id, str(row.email))
    except TokenError as exc:
        raise ApiError(403, "FORBIDDEN", str(exc)) from exc
    return DevTokenOut(access_token=token)

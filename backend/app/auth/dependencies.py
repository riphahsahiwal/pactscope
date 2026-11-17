"""Request authentication dependencies.

The authenticated user is always derived from a verified token. The
organisation list is always read from ``organization_members`` in the
database. A client-supplied user id, organisation id, or role is never
trusted.
"""

from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.local import TokenError, verify_token
from app.core.errors import not_found, unauthenticated
from app.database.session import get_db
from app.database.tenant import set_tenant_context


@dataclass(frozen=True)
class CurrentUser:
    """An authenticated user with their organisation memberships."""

    user_id: UUID
    email: str
    organization_ids: tuple[UUID, ...]


def _load_current_user(db: Session, user_id: UUID, email: str) -> CurrentUser:
    """Load memberships for an already-verified identity.

    The caller has verified the token and confirmed the user exists in
    ``auth.users``. The verified user context is established FIRST,
    because the membership query is RLS-protected and only returns rows
    when ``auth.uid()`` is set (Phase L2 fix — see ``get_current_user``
    below).
    """
    set_tenant_context(db, user_id)
    member_rows = db.execute(
        text(
            "SELECT organization_id FROM organization_members "
            "WHERE user_id = :uid ORDER BY organization_id"
        ),
        {"uid": user_id},
    ).all()
    return CurrentUser(
        user_id=user_id,
        email=email,
        organization_ids=tuple(UUID(str(r.organization_id)) for r in member_rows),
    )


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> CurrentUser:
    """Authenticate the request and load the caller's memberships.

    Raises 401 when the token is missing, invalid, expired, or belongs to
    a user that does not exist in ``auth.users``.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise unauthenticated()
    token = authorization[len("Bearer ") :].strip()
    if not token:
        raise unauthenticated()
    try:
        claims = verify_token(token)
    except TokenError as exc:
        raise unauthenticated() from exc
    user_id = UUID(str(claims["sub"]))
    row = db.execute(
        text("SELECT id, email FROM auth.users WHERE id = :uid"),
        {"uid": user_id},
    ).first()
    if row is None:
        raise unauthenticated()
    return _load_current_user(db, user_id, str(row.email))


def require_organization_member(organization_id: UUID, user: CurrentUser) -> None:
    """Raise 404 unless the user belongs to the organisation.

    404 (not 403) is deliberate: it does not disclose whether the
    organisation exists.
    """
    if organization_id not in user.organization_ids:
        raise not_found()

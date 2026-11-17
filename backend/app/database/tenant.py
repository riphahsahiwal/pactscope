"""Tenant context for row-level security.

RLS policies call ``private.is_member()`` (migration 004), which reads
the current user from ``auth.uid()``. The local ``auth.uid()`` returns
``current_setting('app.current_user_id', true)``. The backend sets that
setting at the start of every authenticated request transaction with
``set_tenant_context``. When the setting is absent, ``auth.uid()`` is NULL
and RLS returns no rows — fail closed.

The setting is transaction-local (``set_config(..., true)``), so it never
leaks between requests or pooled connections.
"""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


def set_tenant_context(db: Session, user_id: UUID) -> None:
    """Set the RLS user for the current transaction."""
    db.execute(
        text("SELECT set_config('app.current_user_id', :uid, true)"),
        {"uid": str(user_id)},
    )

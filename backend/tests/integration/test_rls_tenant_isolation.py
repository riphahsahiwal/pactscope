"""Integration tests: tenant isolation and RLS (M0 tables).

These tests connect as the least-privilege ``pactscope_app`` role and
prove the database itself enforces the tenant boundary — not just the
API layer. Fixtures (two orgs, two users, one contract each) come from
``conftest.seeded_db`` and are inserted as superuser.
"""

import pytest

from tests.conftest import (
    CONTRACT_A_ID,
    CONTRACT_B_ID,
    ORG_A_ID,
    ORG_B_ID,
    USER_A_ID,
    USER_B_ID,
)


def _set_tenant(conn, user_id):  # type: ignore[no-untyped-def]
    """Set the RLS user for this connection (transaction-local)."""
    with conn.cursor() as cur:
        cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(user_id),))


def test_user_sees_only_own_organisations_contracts(seeded_db, app_role_conn):  # type: ignore[no-untyped-def]
    """As user A, SELECT contracts returns only org A's contract."""
    _set_tenant(app_role_conn, USER_A_ID)
    with app_role_conn.cursor() as cur:
        cur.execute("SELECT id FROM contracts ORDER BY id")
        rows = [str(r[0]) for r in cur.fetchall()]
    assert rows == [str(CONTRACT_A_ID)]


def test_user_b_sees_only_own_contract(seeded_db, app_role_conn):  # type: ignore[no-untyped-def]
    """As user B, SELECT contracts returns only org B's contract."""
    _set_tenant(app_role_conn, USER_B_ID)
    with app_role_conn.cursor() as cur:
        cur.execute("SELECT id FROM contracts ORDER BY id")
        rows = [str(r[0]) for r in cur.fetchall()]
    assert rows == [str(CONTRACT_B_ID)]


def test_no_tenant_context_returns_no_rows(seeded_db, app_role_conn):  # type: ignore[no-untyped-def]
    """With no tenant context set, RLS returns zero rows (fail closed)."""
    with app_role_conn.cursor() as cur:
        cur.execute("SELECT id FROM contracts")
        assert cur.fetchall() == []
        cur.execute("SELECT id FROM organizations")
        assert cur.fetchall() == []
        cur.execute("SELECT id FROM audit_events")
        assert cur.fetchall() == []


def test_cross_tenant_document_page_is_invisible(seeded_db, app_role_conn):  # type: ignore[no-untyped-def]
    """As user B, the document page of org A's contract is invisible."""
    _set_tenant(app_role_conn, USER_B_ID)
    with app_role_conn.cursor() as cur:
        cur.execute("SELECT id FROM document_pages")
        assert cur.fetchall() == []
        cur.execute("SELECT id FROM document_versions")
        assert cur.fetchall() == []


def test_cross_tenant_insert_is_blocked_by_rls(seeded_db, app_role_conn):  # type: ignore[no-untyped-def]
    """As user A, inserting a contract into org B fails the RLS policy."""
    _set_tenant(app_role_conn, USER_A_ID)
    with pytest.raises(Exception, match="row-level security"):
        with app_role_conn.cursor() as cur:
            cur.execute(
                "INSERT INTO contracts (organization_id, title, status) "
                "VALUES (%s, 'Forbidden contract', 'draft')",
                (str(ORG_B_ID),),
            )


def test_audit_events_are_tenant_scoped(seeded_db, app_role_conn):  # type: ignore[no-untyped-def]
    """Audit rows are visible only to members of the owning organisation."""
    _set_tenant(app_role_conn, USER_A_ID)
    with app_role_conn.cursor() as cur:
        cur.execute(
            "INSERT INTO audit_events (organization_id, actor_user_id, "
            "event_type, resource_type) VALUES (%s, %s, 'test.event', 'contract')",
            (str(ORG_A_ID), str(USER_A_ID)),
        )
    _set_tenant(app_role_conn, USER_B_ID)
    with app_role_conn.cursor() as cur:
        cur.execute("SELECT event_type FROM audit_events")
        assert cur.fetchall() == []
    _set_tenant(app_role_conn, USER_A_ID)
    with app_role_conn.cursor() as cur:
        cur.execute("SELECT event_type FROM audit_events")
        assert [r[0] for r in cur.fetchall()] == ["test.event"]

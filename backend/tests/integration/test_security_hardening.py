"""Security hardening regression tests (added 2026-11-17, post-M0 cleanup).

Covers the findings of the credential-rotation review:
- ``private.is_member`` EXECUTE is restricted to the application role
  (migration 004; previously ``auth.is_member`` under migration 003 —
  re-pointed when the helper moved to the controlled ``private``
  schema in Phase L1).
- The application role is least privilege (no superuser, no create-role,
  no create-db, no BYPASSRLS).
- The application role cannot create tables (no DDL privilege).

These tests use the superuser fixture connection for catalog checks and
a raw app-role connection for the negative DDL check. They run against
the local test database only.
"""

import psycopg
import pytest

from tests.conftest import TEST_APP_URL, _super_conn


def test_private_is_member_execute_restricted_to_app_role():  # type: ignore[no-untyped-def]
    """Only pactscope_app may execute the SECURITY DEFINER helpers, and
    the old auth-schema helper is gone (migration 004)."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT has_function_privilege('public', 'private.is_member(uuid)', 'EXECUTE')"
            )
            assert cur.fetchone()[0] is False
            cur.execute(
                "SELECT has_function_privilege("
                "'pactscope_app', 'private.is_member(uuid)', 'EXECUTE')"
            )
            assert cur.fetchone()[0] is True
            cur.execute(
                "SELECT has_function_privilege('public', 'private.current_user_id()', 'EXECUTE')"
            )
            assert cur.fetchone()[0] is False
            cur.execute(
                "SELECT has_function_privilege("
                "'pactscope_app', 'private.current_user_id()', 'EXECUTE')"
            )
            assert cur.fetchone()[0] is True
            cur.execute(
                "SELECT prosecdef FROM pg_proc "
                "WHERE proname = 'is_member' AND pronamespace = 'private'::regnamespace"
            )
            assert cur.fetchone()[0] is True
            cur.execute(
                "SELECT prosecdef FROM pg_proc "
                "WHERE proname = 'current_user_id' AND pronamespace = 'private'::regnamespace"
            )
            assert cur.fetchone()[0] is True
            # Regression (Phase L1): the old helper must not exist.
            cur.execute(
                "SELECT count(*) FROM pg_proc "
                "WHERE proname = 'is_member' AND pronamespace = 'auth'::regnamespace"
            )
            assert cur.fetchone()[0] == 0
    finally:
        conn.close()


def test_app_role_is_least_privilege():  # type: ignore[no-untyped-def]
    """pactscope_app: login only — no superuser, create, or BYPASSRLS."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT rolsuper, rolcreaterole, rolcreatedb, rolcanlogin, "
                "rolbypassrls FROM pg_roles WHERE rolname = 'pactscope_app'"
            )
            row = cur.fetchone()
            assert row == (False, False, False, True, False)
    finally:
        conn.close()


def test_app_role_cannot_create_tables():  # type: ignore[no-untyped-def]
    """The app role has no DDL privilege: CREATE TABLE must be denied."""
    url = TEST_APP_URL.replace("postgresql+psycopg", "postgresql")
    conn = psycopg.connect(url, autocommit=True)
    try:
        with conn.cursor() as cur:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute("CREATE TABLE security_hardening_probe (id integer)")
    finally:
        conn.close()


def test_api_connection_is_least_privilege_app_role():  # type: ignore[no-untyped-def]
    """Permanent regression guard (Phase L3): the connection the API
    itself uses must be ``pactscope_app`` — never a superuser and never
    a BYPASSRLS role.

    This is the test the L2 finding needed. The migration fixture once
    left ``DATABASE_URL`` on the superuser URL, so the whole API test
    suite silently ran as ``postgres`` (RLS bypassed) while the
    catalogue checks above still passed — they inspect the role, not
    the connection the application actually uses. This test opens the
    application's own engine (``get_engine()``, built from
    ``DATABASE_URL`` exactly as the API does) and asserts the live
    session's role and privileges. It fails if any future change makes
    the application tests run under a privileged role again.
    """
    from sqlalchemy import text

    from app.core.config import get_settings
    from app.database.session import get_engine

    get_settings.cache_clear()
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT current_user, rol.rolsuper, rol.rolbypassrls "
                "FROM pg_roles rol WHERE rol.rolname = current_user"
            )
        ).first()
    assert row is not None
    current_user, is_super, bypass_rls = row
    assert current_user == "pactscope_app", f"API connected as {current_user!r}, not pactscope_app"
    assert is_super is False, "API connection is a superuser"
    assert bypass_rls is False, "API connection has BYPASSRLS"

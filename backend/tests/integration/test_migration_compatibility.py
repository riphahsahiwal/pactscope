"""Migration compatibility tests (Phase L1).

Proves the guarded single Alembic chain (001-004) works on a plain
local database AND on a Supabase-shaped scratch database, without any
hosted Supabase project. Each test creates its own scratch databases
and drops them afterwards; nothing here touches pactscope_dev,
pactscope_test, CaseThread or PayableFix.

What "Supabase-shaped" means — and what it does NOT prove:
- The scratch database is owned by a stand-in migration role
  (``pactscope_migrator``, a non-superuser) and carries a pre-seeded
  ``auth`` schema owned by a stand-in ``supabase_auth_admin`` role,
  with an ``auth.users`` table that has a password-hash column and an
  ``auth.uid()`` that reads ``request.jwt.claims``. The migration role
  has NO privilege on the ``auth`` schema, so any attempt to create,
  overwrite or grant on managed objects fails the way it would on
  hosted Supabase.
- What the simulation CANNOT prove (documented, not hidden): the
  migration role here is a stand-in, not literally ``postgres``; the
  shaped ``auth.uid()`` imitates Supabase's shape, not its exact
  definition; the real 42501, the real guard skip path against the real
  managed schema, and the real pooler can only be proven against a
  hosted project (readiness report §5, TBD-15). These tests prove the
  design's logic and the guards' behaviour, not the platform's.

Tests map to the readiness report (Revision 3, §4.5) compatibility
tests C1-C3, the founder's L1 requirements 1-5, and the regression
tests for every compatibility issue resolved:
- C1: local chain upgrade head.
- C2: Supabase-shaped chain upgrade head (guard skip path).
- C3: downgrade/upgrade round-trip on the ORDINARY local scratch
  only — hosted-style downgrades are never attempted (requirement 1);
  a separate test proves the downgrade is REFUSED on the shaped DB.
- Guard fail-closed: unknown auth.uid() owner, auth schema with no
  uid(), managed owner carrying the local stub definition.
- Policy comparison: all ten policies before/after 004 (requirement 3).
- Helper grants: the re-pointed equivalent of the migration-003
  hardening test (requirement 5).
"""

import hashlib
import json
import os
import uuid
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config

from tests.conftest import (
    CONTRACT_A_ID,
    ORG_A_ID,
    TEST_APP_URL,
    TEST_SUPER_URL,
    USER_A_ID,
)

# Test-only password for the stand-in migration role. Ephemeral, local
# test-cluster only; the same pattern as CI's ephemeral credentials.
MIGRATOR_PASSWORD = "compat-migrator-password-not-a-real-secret"

LOCAL_DB = "pactscope_compat_local"
HOSTED_DB = "pactscope_compat_hosted"

TABLES = (
    "organizations",
    "organization_members",
    "contracts",
    "document_versions",
    "document_pages",
    "audit_events",
)


def _url_for(dbname: str, base: str = TEST_SUPER_URL) -> str:
    """Superuser URL for a scratch database (same host/port/role)."""
    return base.rsplit("/pactscope_test", 1)[0] + f"/{dbname}"


def _connect(url: str, autocommit: bool = True):
    """psycopg connection for a SQLAlchemy-style URL."""
    return psycopg.connect(url.replace("postgresql+psycopg", "postgresql"), autocommit=autocommit)


def _drop_db(dbname: str) -> None:
    with _connect(_url_for("postgres")) as conn:
        with conn.cursor() as cur:
            cur.execute(f'DROP DATABASE IF EXISTS "{dbname}"')


def _create_db(dbname: str, owner: str = "postgres") -> None:
    _drop_db(dbname)
    with _connect(_url_for("postgres")) as conn:
        with conn.cursor() as cur:
            cur.execute(f'CREATE DATABASE "{dbname}" OWNER "{owner}"')


def _alembic_config(url: str) -> Config:
    # parents[2] is backend/ (this file lives in tests/integration/).
    cfg = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _alembic(dbname: str, *args: str, as_url: str | None = None) -> None:
    """Run an alembic command against a scratch database.

    env.py reads DATABASE_URL from the environment (not from the Config
    object), so the env var is set for the call and restored after.
    """
    url = as_url or _url_for(dbname)
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        cfg = _alembic_config(url)
        command_func = getattr(command, args[0])
        command_func(cfg, *args[1:])
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous


def _alembic_version(dbname: str) -> str | None:
    """Current Alembic version, or None if no migration has ever run
    (no alembic_version table — e.g. after a refused upgrade)."""
    try:
        with _connect(_url_for(dbname)) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version_num FROM alembic_version")
                row = cur.fetchone()
                return row[0] if row else None
    except psycopg.errors.UndefinedTable:
        return None


def _policy_snapshot(dbname: str) -> dict:
    """All RLS policies: {(table, name): {command, roles, using, check}}."""
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT c.relname, pol.polname, pol.polcmd, "
                "COALESCE(pg_get_expr(pol.polqual, pol.polrelid), ''), "
                "COALESCE(pg_get_expr(pol.polwithcheck, pol.polrelid), ''), "
                "pol.polroles::text "
                "FROM pg_policy pol JOIN pg_class c ON c.oid = pol.polrelid "
                "WHERE c.relname IN ('organizations', 'organization_members', "
                "'contracts', 'document_versions', 'document_pages', "
                "'audit_events') "
                "ORDER BY c.relname, pol.polname"
            )
            return {
                (table, name): {
                    "command": cmd,
                    "roles": roles,
                    "using": using,
                    "check": check,
                }
                for table, name, cmd, using, check, roles in cur.fetchall()
            }


def _function_info(dbname: str, schema: str, name: str):
    """(owner, is_security_definer, definition) or None."""
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT pg_get_userbyid(p.proowner), p.prosecdef, "
                "pg_get_functiondef(p.oid) "
                "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                "WHERE n.nspname = %s AND p.proname = %s",
                (schema, name),
            )
            return cur.fetchone()


def _function_def_hash(dbname: str, schema: str, name: str) -> str:
    info = _function_info(dbname, schema, name)
    assert info is not None, f"{schema}.{name} does not exist"
    return hashlib.sha256(info[2].encode()).hexdigest()


def _seed_minimal(dbname: str) -> None:
    """One org, one user, one membership, one contract (superuser)."""
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO auth.users (id, email) VALUES (%s, 'compat-a@example.invalid') "
                "ON CONFLICT (id) DO NOTHING",
                (str(USER_A_ID),),
            )
            cur.execute(
                "INSERT INTO organizations (id, name, slug) VALUES "
                "(%s, 'Compat Org A', 'compat-org-a') ON CONFLICT (id) DO NOTHING",
                (str(ORG_A_ID),),
            )
            cur.execute(
                "INSERT INTO organization_members (organization_id, user_id, role) "
                "VALUES (%s, %s, 'owner') ON CONFLICT DO NOTHING",
                (str(ORG_A_ID), str(USER_A_ID)),
            )
            cur.execute(
                "INSERT INTO contracts (id, organization_id, title, status, created_by) "
                "VALUES (%s, %s, 'Compat Contract A', 'draft', %s) "
                "ON CONFLICT (id) DO NOTHING",
                (str(CONTRACT_A_ID), str(ORG_A_ID), str(USER_A_ID)),
            )


def _app_role_contract_ids(dbname: str, user_id: uuid.UUID) -> list[str]:
    """Contract ids visible to a user through RLS (app-role connection)."""
    url = _url_for(dbname, base=TEST_APP_URL)
    conn = psycopg.connect(url.replace("postgresql+psycopg", "postgresql"), autocommit=False)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(user_id),))
            cur.execute("SELECT id FROM contracts ORDER BY id")
            return [str(r[0]) for r in cur.fetchall()]
    finally:
        conn.rollback()
        conn.close()


def _ensure_role(role: str, login: bool, password: str | None = None) -> None:
    """Create a cluster role if missing. Role names here are hardcoded
    test constants, never user input. (Bound parameters cannot be used
    inside a DO block — Postgres cannot infer their type there — so the
    existence check runs as its own statement first.)"""
    with _connect(_url_for("postgres")) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
            if cur.fetchone() is None:
                cur.execute(f'CREATE ROLE "{role}" {"LOGIN" if login else "NOLOGIN"}')
            if password:
                # ALTER ROLE ... PASSWORD does not accept a bound
                # parameter (syntax restriction); the value is a
                # hardcoded test-only constant, never user input.
                cur.execute(f"ALTER ROLE \"{role}\" PASSWORD '{password}'")


def _setup_hosted_shaped_db(dbname: str) -> str:
    """Create a Supabase-shaped scratch database and return the
    stand-in migration role's URL for it."""
    _ensure_role("supabase_auth_admin", login=False)
    _ensure_role("pactscope_migrator", login=True, password=MIGRATOR_PASSWORD)
    _create_db(dbname, owner="pactscope_migrator")
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            # The public schema is owned by the migration role so the
            # chain's GRANT USAGE ON SCHEMA public works (on hosted, the
            # postgres role owns it). Documented simulation difference.
            cur.execute("ALTER SCHEMA public OWNER TO pactscope_migrator")
            # Managed auth schema: owned by the stand-in system role, no
            # privileges for anyone else — the hosted restriction.
            cur.execute("CREATE SCHEMA auth AUTHORIZATION supabase_auth_admin")
            cur.execute("REVOKE ALL ON SCHEMA auth FROM PUBLIC")
            cur.execute(
                "CREATE TABLE auth.users ("
                "id uuid PRIMARY KEY, email text NOT NULL UNIQUE, "
                "encrypted_password text NOT NULL DEFAULT '', "
                "created_at timestamptz NOT NULL DEFAULT now())"
            )
            cur.execute("REVOKE ALL ON auth.users FROM PUBLIC")
            # The migration role may REFERENCE auth.users for foreign keys
            # (the pattern Supabase itself documents), but it may not
            # SELECT/INSERT/UPDATE/DELETE on it — no data access, no
            # password hashes. REFERENCES alone does not allow reading.
            cur.execute("GRANT REFERENCES ON auth.users TO pactscope_migrator")
            cur.execute(
                "CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid "
                "LANGUAGE sql STABLE AS $$ "
                "SELECT (COALESCE(NULLIF(current_setting('request.jwt.claims', true), ''), "
                "'{}')::jsonb ->> 'sub')::uuid "
                "$$"
            )
            cur.execute("ALTER FUNCTION auth.uid() OWNER TO supabase_auth_admin")
            # The stand-in migration role holds USAGE on the auth schema
            # WITHOUT grant option — exactly postgres's position on hosted
            # Supabase. It still cannot CREATE in auth (not the owner, no
            # CREATE grant, not a superuser), and it cannot grant USAGE
            # onward. This is what lets the SECURITY DEFINER wrapper call
            # auth.uid() as its owner, mirroring the hosted mechanism.
            cur.execute("GRANT USAGE ON SCHEMA auth TO pactscope_migrator")
    return _migrator_url(dbname)


def _migrator_url(dbname: str) -> str:
    """URL for the stand-in migration role (no superuser privileges)."""
    base = _url_for(dbname)
    # base is postgresql+psycopg://postgres:<pw>@127.0.0.1:5433/<db>
    host_part = base.split("@", 1)[1]
    return f"postgresql+psycopg://pactscope_migrator:{MIGRATOR_PASSWORD}@{host_part}"


# ---------------------------------------------------------------------------
# C1 — local chain
# ---------------------------------------------------------------------------


def test_c1_local_chain_upgrade_head():
    """C1: fresh local DB, upgrade head — the chain lands on 004 with
    the helper in private and all ten policies re-pointed."""
    _create_db(LOCAL_DB)
    try:
        _alembic(LOCAL_DB, "upgrade", "head")
        assert (
            _alembic_version(LOCAL_DB) == "010_m3c_r1_x03_persistence"
        )  # head is 010 since M3-C-R1 (X-03 persistence)

        # Local stub exists (created by 001, not overwritten).
        uid = _function_info(LOCAL_DB, "auth", "uid")
        assert uid is not None and "app.current_user_id" in uid[2]

        # Old helper is gone; new helper + wrapper exist, SECURITY
        # DEFINER, owned by the migration role (postgres).
        assert _function_info(LOCAL_DB, "auth", "is_member") is None
        helper = _function_info(LOCAL_DB, "private", "is_member")
        assert helper is not None and helper[0] == "postgres" and helper[1] is True
        wrapper = _function_info(LOCAL_DB, "private", "current_user_id")
        assert wrapper is not None and wrapper[0] == "postgres" and wrapper[1] is True

        # Ten policies call private.is_member; none calls auth.is_member.
        snapshot = _policy_snapshot(LOCAL_DB)
        # 14 policies: the snapshot covers the six pre-clause tables,
        # so 007 adds nothing here.
        assert len(snapshot) == 14
        for (table, name), policy in snapshot.items():
            expr = policy["using"] + " " + policy["check"]
            assert "private.is_member" in expr, f"{table}.{name} misses private.is_member"
            assert "auth.is_member" not in expr, f"{table}.{name} still calls auth.is_member"
            assert "auth.uid()" not in expr, f"{table}.{name} calls auth.uid() directly"

        # Grants: PUBLIC cannot execute the helpers; the app role can.
        with _connect(_url_for(LOCAL_DB)) as conn:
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
                    "SELECT has_function_privilege("
                    "'pactscope_app', 'private.current_user_id()', 'EXECUTE')"
                )
                assert cur.fetchone()[0] is True

        # Tenant isolation still holds through the new helper.
        _seed_minimal(LOCAL_DB)
        assert _app_role_contract_ids(LOCAL_DB, USER_A_ID) == [str(CONTRACT_A_ID)]
        assert _app_role_contract_ids(LOCAL_DB, uuid.uuid4()) == []
    finally:
        _drop_db(LOCAL_DB)


# ---------------------------------------------------------------------------
# C2 — Supabase-shaped chain
# ---------------------------------------------------------------------------


def test_c2_hosted_shaped_chain_guard_skip_path():
    """C2: Supabase-shaped DB — 001/002/003 skip their auth work, 004
    lands the helper in private, and the managed objects survive
    byte-for-byte."""
    migrator_url = _setup_hosted_shaped_db(HOSTED_DB)
    try:
        uid_before = _function_def_hash(HOSTED_DB, "auth", "uid")

        _alembic(HOSTED_DB, "upgrade", "head", as_url=migrator_url)
        assert (
            _alembic_version(HOSTED_DB) == "010_m3c_r1_x03_persistence"
        )  # head is 010 since M3-C-R1 (X-03 persistence)

        # Managed auth.uid() survives byte-for-byte; the stub was never
        # created (auth.users keeps its password-hash column).
        assert _function_def_hash(HOSTED_DB, "auth", "uid") == uid_before
        with _connect(_url_for(HOSTED_DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'auth' AND table_name = 'users' "
                    "ORDER BY ordinal_position"
                )
                assert [r[0] for r in cur.fetchall()] == [
                    "id",
                    "email",
                    "encrypted_password",
                    "created_at",
                ]
                # The app role has no SELECT on auth.users.
                cur.execute("SELECT has_table_privilege('pactscope_app', 'auth.users', 'SELECT')")
                assert cur.fetchone()[0] is False

        # auth.is_member was never created; the helper lives in private.
        assert _function_info(HOSTED_DB, "auth", "is_member") is None
        helper = _function_info(HOSTED_DB, "private", "is_member")
        assert helper is not None and helper[1] is True
        # Owned by the stand-in migration role (postgres on real hosted).
        assert helper[0] == "pactscope_migrator"
        assert _function_info(HOSTED_DB, "private", "current_user_id") is not None

        # Ten policies call private.is_member; none calls auth.is_member.
        snapshot = _policy_snapshot(HOSTED_DB)
        # 14 policies: the snapshot covers the six pre-clause tables,
        # so 007 adds nothing here.
        assert len(snapshot) == 14
        for (table, name), policy in snapshot.items():
            expr = policy["using"] + " " + policy["check"]
            assert "private.is_member" in expr, f"{table}.{name} misses private.is_member"
            assert "auth.is_member" not in expr

        # The app role cannot execute auth.uid() directly (42501), but
        # the wrapper returns the JWT sub for the verified token. One
        # transaction (autocommit off): set_config(..., true) is
        # transaction-local, so the claims must share a transaction with
        # the wrapper call. The 42501 check runs first and the failed
        # statement's transaction is rolled back before continuing.
        app_url = _url_for(HOSTED_DB, base=TEST_APP_URL)
        conn = psycopg.connect(
            app_url.replace("postgresql+psycopg", "postgresql"), autocommit=False
        )
        try:
            with conn.cursor() as cur:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    cur.execute("SELECT auth.uid()")
            conn.rollback()
            with conn.cursor() as cur:
                user = str(uuid.uuid4())
                cur.execute(
                    "SELECT set_config('request.jwt.claims', %s, true)",
                    (json.dumps({"sub": user}),),
                )
                cur.execute("SELECT private.current_user_id()")
                assert str(cur.fetchone()[0]) == user
                cur.execute("SELECT private.is_member(%s)", (str(uuid.uuid4()),))
                assert cur.fetchone()[0] is False
        finally:
            conn.rollback()
            conn.close()
    finally:
        _drop_db(HOSTED_DB)


# ---------------------------------------------------------------------------
# C3 — downgrade/upgrade round-trip (LOCAL scratch only)
# ---------------------------------------------------------------------------


def test_c3_local_downgrade_upgrade_round_trip():
    """C3: full upgrade/downgrade/upgrade on the ordinary local scratch
    database. Hosted-style downgrades are never attempted (requirement
    1); the shaped-DB refusal is tested separately below."""
    _create_db(LOCAL_DB)
    try:
        _alembic(LOCAL_DB, "upgrade", "head")
        before = _policy_snapshot(LOCAL_DB)
        assert (
            _alembic_version(LOCAL_DB) == "010_m3c_r1_x03_persistence"
        )  # head is 010 since M3-C-R1 (X-03 persistence)

        _alembic(LOCAL_DB, "downgrade", "base")
        assert _alembic_version(LOCAL_DB) is None
        with _connect(_url_for(LOCAL_DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM pg_tables "
                    "WHERE schemaname = 'public' AND tablename IN "
                    "('organizations', 'contracts')"
                )
                assert cur.fetchone()[0] == 0

        _alembic(LOCAL_DB, "upgrade", "head")
        assert (
            _alembic_version(LOCAL_DB) == "010_m3c_r1_x03_persistence"
        )  # head is 010 since M3-C-R1 (X-03 persistence)
        after = _policy_snapshot(LOCAL_DB)
        assert after == before

        _seed_minimal(LOCAL_DB)
        assert _app_role_contract_ids(LOCAL_DB, USER_A_ID) == [str(CONTRACT_A_ID)]
    finally:
        _drop_db(LOCAL_DB)


def test_hosted_shaped_downgrade_is_refused():
    """Requirement 1: on the Supabase-shaped database, downgrading is
    REFUSED (fail closed) and no managed object is touched."""
    migrator_url = _setup_hosted_shaped_db(HOSTED_DB)
    try:
        _alembic(HOSTED_DB, "upgrade", "head", as_url=migrator_url)
        uid_before = _function_def_hash(HOSTED_DB, "auth", "uid")

        with pytest.raises(RuntimeError, match="refused"):
            _alembic(HOSTED_DB, "downgrade", "003_restrict_is_member_execute", as_url=migrator_url)

        # Still at head, managed objects untouched.
        assert (
            _alembic_version(HOSTED_DB) == "010_m3c_r1_x03_persistence"
        )  # head is 010 since M3-C-R1 (X-03 persistence)
        assert _function_def_hash(HOSTED_DB, "auth", "uid") == uid_before
        assert _function_info(HOSTED_DB, "auth", "is_member") is None
        # 14 policies: the snapshot covers the six pre-clause tables,
        # so 007 adds nothing here.
        assert len(_policy_snapshot(HOSTED_DB)) == 14
    finally:
        _drop_db(HOSTED_DB)


# ---------------------------------------------------------------------------
# Guard fail-closed cases
# ---------------------------------------------------------------------------


def test_guard_rejects_unknown_auth_uid_owner():
    """A hand-made auth.uid() owned by postgres with a NON-stub
    definition is an unexpected state: the chain must refuse, and the
    function must not be overwritten."""
    _create_db(LOCAL_DB)
    try:
        with _connect(_url_for(LOCAL_DB)) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE SCHEMA auth")
                cur.execute(
                    "CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid "
                    "LANGUAGE sql STABLE AS $$ SELECT gen_random_uuid() $$"
                )
        before = _function_def_hash(LOCAL_DB, "auth", "uid")
        with pytest.raises(RuntimeError, match="refused"):
            _alembic(LOCAL_DB, "upgrade", "head")
        assert _function_def_hash(LOCAL_DB, "auth", "uid") == before
        assert _alembic_version(LOCAL_DB) is None
    finally:
        _drop_db(LOCAL_DB)


def test_guard_rejects_auth_schema_without_uid():
    """An auth schema with no auth.uid() is an unexpected state."""
    _create_db(LOCAL_DB)
    try:
        with _connect(_url_for(LOCAL_DB)) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE SCHEMA auth")
        with pytest.raises(RuntimeError, match="refused"):
            _alembic(LOCAL_DB, "upgrade", "head")
        assert _alembic_version(LOCAL_DB) is None
    finally:
        _drop_db(LOCAL_DB)


def test_guard_rejects_managed_owner_with_stub_definition():
    """Supabase's owner carrying the LOCAL stub definition is an
    unexpected state: refuse rather than trust it."""
    _ensure_role("supabase_auth_admin", login=False)
    _create_db(LOCAL_DB)
    try:
        with _connect(_url_for(LOCAL_DB)) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE SCHEMA auth AUTHORIZATION supabase_auth_admin")
                cur.execute(
                    "CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid "
                    "LANGUAGE sql STABLE AS $$ "
                    "SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid "
                    "$$"
                )
                cur.execute("ALTER FUNCTION auth.uid() OWNER TO supabase_auth_admin")
        with pytest.raises(RuntimeError, match="refused"):
            _alembic(LOCAL_DB, "upgrade", "head")
        assert _alembic_version(LOCAL_DB) is None
    finally:
        _drop_db(LOCAL_DB)


# ---------------------------------------------------------------------------
# Policy comparison across 004 (requirement 3)
# ---------------------------------------------------------------------------


def test_policy_comparison_across_004():
    """All ten policies, before (at 003) and after (at 004): names,
    commands, roles and authorisation behaviour are identical; the
    USING/WITH CHECK expressions differ ONLY by the helper name."""
    _create_db(LOCAL_DB)
    try:
        _alembic(LOCAL_DB, "upgrade", "003_restrict_is_member_execute")
        before = _policy_snapshot(LOCAL_DB)
        assert len(before) == 10
        _seed_minimal(LOCAL_DB)
        rows_before = _app_role_contract_ids(LOCAL_DB, USER_A_ID)
        assert rows_before == [str(CONTRACT_A_ID)]

        _alembic(LOCAL_DB, "upgrade", "004_move_is_member_to_private")
        after = _policy_snapshot(LOCAL_DB)
        assert len(after) == 10
        assert set(after) == set(before)

        for key in before:
            assert after[key]["command"] == before[key]["command"], key
            assert after[key]["roles"] == before[key]["roles"], key
            # The expressions must be identical once the helper name is
            # normalised — nothing else may have changed.
            assert after[key]["using"] == before[key]["using"].replace(
                "auth.is_member", "private.is_member"
            ), key
            assert after[key]["check"] == before[key]["check"].replace(
                "auth.is_member", "private.is_member"
            ), key

        # Authorisation behaviour is unchanged through the move.
        assert _app_role_contract_ids(LOCAL_DB, USER_A_ID) == rows_before
        assert _app_role_contract_ids(LOCAL_DB, uuid.uuid4()) == []
    finally:
        _drop_db(LOCAL_DB)

"""Shared test fixtures (M0).

Rules followed here:
- Tests run against the LOCAL test database (pactscope_test, port 5433),
  never against dev, staging, or production, and never against
  PayableFix databases.
- Migrations are applied with Alembic's own ``upgrade head`` — never a
  hardcoded migration list (PayableFix lesson: a hardcoded list silently
  misses migrations).
- Fixture data is synthetic, with fixed UUIDs, and is truncated between
  tests. No real names, no real contracts.
- ``LOCAL_AUTH_JWT_SECRET`` is a fixed TEST-ONLY value set here before
  any application module is imported.
"""

import os
import uuid
from pathlib import Path

import pytest

# --- Environment, set BEFORE importing any application module. ---
os.environ["APP_ENV"] = "local"
os.environ["LOCAL_AUTH_JWT_SECRET"] = "test-only-local-dev-secret-not-for-production"


def _read_root_env() -> dict[str, str]:
    """Read the repository-root .env (keys only used for test DB URLs)."""
    env: dict[str, str] = {}
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                env[key.strip()] = value.strip()
    return env


_ROOT_ENV = _read_root_env()
TEST_APP_URL = _ROOT_ENV.get(
    "DATABASE_URL_TEST",
    "postgresql+psycopg://pactscope_app@127.0.0.1:5433/pactscope_test",
)
TEST_SUPER_URL = _ROOT_ENV.get("DATABASE_URL_SUPERUSER", "")
if TEST_SUPER_URL:
    TEST_SUPER_URL = TEST_SUPER_URL.rsplit("/postgres", 1)[0] + "/pactscope_test"
os.environ["DATABASE_URL"] = TEST_APP_URL

# Fixed synthetic fixture identities (not real people or organisations).
ORG_A_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
ORG_B_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
USER_A_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
USER_B_ID = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
CONTRACT_A_ID = uuid.UUID("c0ffee00-0000-4000-8000-0000000000a1")
CONTRACT_B_ID = uuid.UUID("c0ffee00-0000-4000-8000-0000000000b2")
VERSION_A_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000a1")
PAGE_A_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000a2")

USER_A_EMAIL = "synthetic-reviewer-a@example.invalid"
USER_B_EMAIL = "synthetic-reviewer-b@example.invalid"


def _super_conn():  # type: ignore[no-untyped-def]
    """Return a superuser connection to the test DB (fixtures only)."""
    import psycopg

    url = TEST_SUPER_URL.replace("postgresql+psycopg", "postgresql")
    return psycopg.connect(url, autocommit=True)


@pytest.fixture(scope="session", autouse=True)
def _apply_migrations():
    """Apply Alembic migrations to the test DB once per test session."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", TEST_SUPER_URL)
    os.environ["DATABASE_URL"] = TEST_SUPER_URL
    command.upgrade(cfg, "head")
    # RESTORE the app-role URL: the application under test must connect
    # as the least-privilege ``pactscope_app`` role, exactly as in
    # production. Before this restore, the fixture left DATABASE_URL on
    # the superuser URL and the whole API test suite silently ran the
    # app as ``postgres`` — a superuser bypasses RLS, so the API-level
    # tests never actually exercised row-level security. (Found in
    # Phase L2 while proving the membership fix; see the L2 report.)
    os.environ["DATABASE_URL"] = TEST_APP_URL
    from app.core.config import get_settings

    get_settings.cache_clear()


@pytest.fixture()
def seeded_db():
    """Truncate and re-seed the test DB: two orgs, two users, one contract each."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE audit_events, clauses, document_pages, document_versions, "
                "contracts, organization_members, organizations, auth.users "
                "RESTART IDENTITY CASCADE"
            )
            cur.execute(
                "INSERT INTO auth.users (id, email) VALUES (%s, %s), (%s, %s)",
                (str(USER_A_ID), USER_A_EMAIL, str(USER_B_ID), USER_B_EMAIL),
            )
            cur.execute(
                "INSERT INTO organizations (id, name, slug) VALUES "
                "(%s, 'Synthetic Org A', 'synthetic-org-a'), "
                "(%s, 'Synthetic Org B', 'synthetic-org-b')",
                (str(ORG_A_ID), str(ORG_B_ID)),
            )
            cur.execute(
                "INSERT INTO organization_members (organization_id, user_id, role) "
                "VALUES (%s, %s, 'owner'), (%s, %s, 'owner')",
                (str(ORG_A_ID), str(USER_A_ID), str(ORG_B_ID), str(USER_B_ID)),
            )
            cur.execute(
                "INSERT INTO contracts (id, organization_id, title, contract_type, "
                "status, created_by) VALUES "
                "(%s, %s, 'Synthetic Service Agreement A', 'service_agreement', "
                "'draft', %s), "
                "(%s, %s, 'Synthetic NDA B', 'nda', 'draft', %s)",
                (
                    str(CONTRACT_A_ID),
                    str(ORG_A_ID),
                    str(USER_A_ID),
                    str(CONTRACT_B_ID),
                    str(ORG_B_ID),
                    str(USER_B_ID),
                ),
            )
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                "sha256, created_by) VALUES (%s, %s, 1, 'pactscope-test', "
                "'synthetic-a/v1.pdf', 'application/pdf', 1234, %s, %s)",
                (
                    str(VERSION_A_ID),
                    str(CONTRACT_A_ID),
                    "a" * 64,
                    str(USER_A_ID),
                ),
            )
            cur.execute(
                "INSERT INTO document_pages (id, document_version_id, page_number, "
                "text_content, extraction_quality) VALUES (%s, %s, 1, "
                "'Synthetic page text.', 'good')",
                (str(PAGE_A_ID), str(VERSION_A_ID)),
            )
    finally:
        conn.close()
    yield
    # Truncation happens at the start of the next use; nothing to clean here.


@pytest.fixture()
def api_client(seeded_db):  # type: ignore[no-untyped-def]
    """TestClient bound to the test database."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    return TestClient(create_app())


@pytest.fixture()
def token_a():  # type: ignore[no-untyped-def]
    """A valid local dev token for synthetic user A."""
    from app.auth.local import issue_dev_token

    return issue_dev_token(USER_A_ID, USER_A_EMAIL)


@pytest.fixture()
def token_b():  # type: ignore[no-untyped-def]
    """A valid local dev token for synthetic user B."""
    from app.auth.local import issue_dev_token

    return issue_dev_token(USER_B_ID, USER_B_EMAIL)


@pytest.fixture()
def app_role_conn():  # type: ignore[no-untyped-def]
    """A raw app-role connection to the test DB (RLS applies).

    autocommit is OFF on purpose: ``set_config(..., true)`` is
    transaction-local, so the tenant setting must share a transaction
    with the queries that follow it.
    """
    import psycopg

    url = TEST_APP_URL.replace("postgresql+psycopg", "postgresql")
    conn = psycopg.connect(url, autocommit=False)
    yield conn
    conn.rollback()
    conn.close()

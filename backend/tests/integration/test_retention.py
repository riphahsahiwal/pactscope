"""Synthetic-data retention tests (Phase L3).

Rules under test: temporary synthetic records older than 30 days are
deleted; younger temporary records are kept; baseline records (dev
seed + corpus) are never deleted; dry-run deletes nothing; cleanup
refuses a database that is not a PactScope database.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.seed.corpus import seed_corpus
from app.seed.guards import GuardError
from app.seed.retention import all_baseline_ids, cleanup_old_temp_records
from tests.conftest import TEST_SUPER_URL, _super_conn

OLD = datetime.now(UTC) - timedelta(days=31)
YOUNG = datetime.now(UTC) - timedelta(days=1)


def _insert_temp_contract(conn, contract_id: uuid.UUID, created_at: datetime) -> None:
    """A temporary (non-baseline) contract with an explicit created_at."""
    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO auth.users (id, email) VALUES (%s, %s)",
            (str(user_id), f"temp-{contract_id}@example.invalid"),
        )
        cur.execute(
            "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s)",
            (str(org_id), "Temp Org", f"temp-org-{contract_id}"),
        )
        cur.execute(
            "INSERT INTO organization_members (organization_id, user_id, role) "
            "VALUES (%s, %s, 'owner')",
            (str(org_id), str(user_id)),
        )
        cur.execute(
            "INSERT INTO contracts (id, organization_id, title, created_by, created_at) "
            "VALUES (%s, %s, 'Temp contract', %s, %s)",
            (str(contract_id), str(org_id), str(user_id), created_at),
        )
        cur.execute(
            "UPDATE auth.users SET created_at = %s WHERE id = %s", (created_at, str(user_id))
        )
        cur.execute(
            "UPDATE organizations SET created_at = %s WHERE id = %s", (created_at, str(org_id))
        )
        cur.execute(
            "UPDATE organization_members SET created_at = %s WHERE organization_id = %s",
            (created_at, str(org_id)),
        )


def _temp_conn():
    import psycopg

    return psycopg.connect(
        TEST_SUPER_URL.replace("postgresql+psycopg", "postgresql"), autocommit=False
    )


def test_dry_run_deletes_nothing(seeded_db):
    old_id = uuid.uuid4()
    conn = _temp_conn()
    try:
        _insert_temp_contract(conn, old_id, OLD)
        conn.commit()
        report = cleanup_old_temp_records(conn, dry_run=True)
        assert report["deleted"]["contracts"] == 1
        conn.rollback()
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM contracts WHERE id = %s", (str(old_id),))
            assert cur.fetchone()[0] == 1
    finally:
        conn.close()


def test_old_temp_records_deleted_young_and_baseline_kept(seeded_db):
    old_id = uuid.uuid4()
    young_id = uuid.uuid4()
    conn = _temp_conn()
    try:
        _insert_temp_contract(conn, old_id, OLD)
        _insert_temp_contract(conn, young_id, YOUNG)
        conn.commit()
        super_conn = _super_conn()
        try:
            seed_corpus(super_conn)
        finally:
            super_conn.close()
        baseline_before = all_baseline_ids()
        report = cleanup_old_temp_records(conn, dry_run=False)
        assert report["deleted"]["contracts"] == 1
        assert report["deleted"]["organizations"] == 1
        assert report["deleted"]["auth.users"] == 1
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM contracts WHERE id = %s", (str(old_id),))
            assert cur.fetchone()[0] == 0
            cur.execute("SELECT count(*) FROM contracts WHERE id = %s", (str(young_id),))
            assert cur.fetchone()[0] == 1
            cur.execute(
                "SELECT count(*) FROM contracts WHERE id = ANY(%s)", (list(baseline_before),)
            )
            assert cur.fetchone()[0] == 3
            cur.execute(
                "SELECT count(*) FROM organizations WHERE id = ANY(%s)", (list(baseline_before),)
            )
            assert cur.fetchone()[0] == 3
    finally:
        conn.close()


def test_cleanup_refuses_non_pactscope_database():
    import psycopg

    # A connection to the maintenance database is not a PactScope DB.
    maintenance_url = (
        TEST_SUPER_URL.replace("postgresql+psycopg", "postgresql").rsplit("/", 1)[0] + "/postgres"
    )
    with psycopg.connect(maintenance_url, autocommit=False) as conn:
        with pytest.raises(GuardError):
            cleanup_old_temp_records(conn, dry_run=True)

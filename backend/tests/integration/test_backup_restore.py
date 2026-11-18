"""Local backup and restore tests (Phase L3).

Each recovery domain is tested and reported separately:

- Domain A: pg_dump a seeded test database, restore it into a scratch
  database, verify the migration version, record counts, and tenant
  isolation as the app role.
- Domain B: delete the restored copy's auth users, recreate them from
  the seed sources, verify a recreated user can authenticate and sees
  only its own organisation's records.
- Domain C: verify the corpus fixtures by SHA-256; report a missing
  file and a corrupted file exactly.

Guards are tested too: backup/restore/retention refuse a target that
is not a PactScope database, and pruning keeps at most 10 backups
younger than 30 days.

The backup tools are skipped (not failed) when pg_dump/pg_restore are
unavailable in the environment — the drill then runs locally instead.
"""

import json
import shutil
from pathlib import Path

import psycopg
import pytest

from app.seed.backup import (
    alembic_version,
    backup_database,
    prune_backups,
    recreate_auth_users,
    restore_database,
    table_counts,
    verify_backup,
)
from app.seed.corpus import corpus_id, seed_corpus, verify_fixtures
from app.seed.guards import GuardError, find_pg_bin
from tests.conftest import TEST_APP_URL, TEST_SUPER_URL, _super_conn

RESTORE_DB = "pactscope_restore_test"

# Only the two drills that shell out to pg_dump/pg_restore need the
# binaries; the guard, prune, and Domain C tests are pure Python and
# always run.
needs_pg_binaries = pytest.mark.skipif(
    find_pg_bin("pg_dump") is None or find_pg_bin("pg_restore") is None,
    reason="pg_dump/pg_restore not available in this environment; drill runs locally",
)


def _pg_url(url: str, dbname: str) -> str:
    return url.replace("postgresql+psycopg", "postgresql").rsplit("/", 1)[0] + f"/{dbname}"


def _drop_restore_db() -> None:
    maintenance = _pg_url(TEST_SUPER_URL, "postgres")
    with psycopg.connect(maintenance, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(f'DROP DATABASE IF EXISTS "{RESTORE_DB}"')


@pytest.fixture()
def seeded_test_db(seeded_db):
    """The test DB plus the corpus (the backup source)."""
    conn = _super_conn()
    try:
        seed_corpus(conn)
    finally:
        conn.close()
    yield
    _drop_restore_db()


@needs_pg_binaries
def test_domain_a_backup_restore_and_verify(seeded_test_db, tmp_path):
    source_url = TEST_SUPER_URL.replace("postgresql+psycopg", "postgresql")
    with _super_conn() as conn:
        before = table_counts(conn)
        before_version = alembic_version(conn)
    report = backup_database(source_url, purpose="test-drill", backup_dir=tmp_path)
    dump = Path(report["dump"])
    assert dump.exists() and dump.stat().st_size > 0
    assert report["restore_list_entries"] >= 10
    check = verify_backup(dump, Path(report["manifest"]))
    assert check["ok"] is True
    assert check["sha256_matches_manifest"] is True

    restored = restore_database(
        dump,
        target_db=RESTORE_DB,
        superuser_url=source_url,
        app_url=TEST_APP_URL.replace("postgresql+psycopg", "postgresql"),
    )
    assert restored["ok"] is True, restored
    assert restored["alembic_version"] == before_version
    for table, count in before.items():
        assert restored["counts"][table] == count, table
    assert restored["no_context_contracts"] == 0
    assert restored["meridian_contracts_via_context"] == 1


@needs_pg_binaries
def test_domain_b_auth_recreation_after_loss(seeded_test_db, tmp_path):
    source_url = TEST_SUPER_URL.replace("postgresql+psycopg", "postgresql")
    report = backup_database(source_url, purpose="test-drill-b", backup_dir=tmp_path)
    restored = restore_database(
        Path(report["dump"]),
        target_db=RESTORE_DB,
        superuser_url=source_url,
        app_url=TEST_APP_URL.replace("postgresql+psycopg", "postgresql"),
    )
    assert restored["ok"] is True

    target_super_url = _pg_url(TEST_SUPER_URL, RESTORE_DB)
    target_app_url = _pg_url(TEST_APP_URL, RESTORE_DB)
    with psycopg.connect(target_super_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM auth.users")
            assert cur.fetchone()[0] > 0
            # Simulate the hosted boundary: Auth is not in the dump.
            cur.execute("DELETE FROM audit_events")
            cur.execute("DELETE FROM document_pages")
            cur.execute("DELETE FROM document_versions")
            cur.execute("DELETE FROM contracts")
            cur.execute("DELETE FROM organization_members")
            cur.execute("DELETE FROM organizations")
            cur.execute("DELETE FROM auth.users")
        recreated = recreate_auth_users(conn)
        assert recreated["corpus"]["users"] == 4
        assert recreated["dev_baseline"]["users"] == 1

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.auth.dependencies import get_current_user
    from app.auth.local import issue_dev_token
    from app.repositories.contracts import list_contracts

    engine = create_engine(target_app_url)
    session = sessionmaker(bind=engine)()
    try:
        user_id = corpus_id("user", "meridian-owner")
        token = issue_dev_token(user_id, "synthetic-operator-a@example.invalid")
        current = get_current_user(f"Bearer {token}", db=session)
        assert [str(o) for o in current.organization_ids] == [str(corpus_id("org", "meridian"))]
        contracts = list_contracts(session, user_id)
        assert len(contracts) == 1
        assert contracts[0].title == "Mutual Non-Disclosure Agreement"
    finally:
        session.close()
        engine.dispose()


def test_domain_c_fixture_integrity_and_corruption_report(tmp_path):
    ok = verify_fixtures()
    assert ok["missing"] == [] and ok["corrupted"] == [] and ok["checked"] == 19

    # Corrupt one copy and delete another, in a scratch copy of the tree.
    from app.seed.corpus import FIXTURE_DIR, MANIFEST_PATH

    scratch = tmp_path / "fixtures"
    shutil.copytree(FIXTURE_DIR, scratch)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    first = manifest["files"][0]["path"]
    (scratch / first).write_text("tampered", encoding="utf-8")
    second = manifest["files"][1]["path"]
    (scratch / second).unlink()
    # Re-point the check at the scratch tree by monkeypatching the dir.
    import app.seed.corpus as corpus_module

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(corpus_module, "FIXTURE_DIR", scratch)
    try:
        result = verify_fixtures(manifest)
    finally:
        monkeypatch.undo()
    assert result["missing"] == [second]
    assert result["corrupted"] == [first]


def test_guards_refuse_non_pactscope_targets(tmp_path):
    payablefix_url = "postgresql://postgres:secret@127.0.0.1:5432/ap_invoice_dev"
    with pytest.raises(GuardError):
        backup_database(payablefix_url, purpose="x", backup_dir=tmp_path)
    with pytest.raises(GuardError):
        restore_database(
            tmp_path / "nonexistent.dump",
            target_db="pactscope_dev",
            superuser_url=TEST_SUPER_URL.replace("postgresql+psycopg", "postgresql"),
            app_url=TEST_APP_URL.replace("postgresql+psycopg", "postgresql"),
        )


def test_backup_pruning_keeps_ten_and_thirty_days(tmp_path):
    import os
    import time

    backup_dir = tmp_path
    now = time.time()
    for i in range(12):
        dump = backup_dir / f"pactscope-pactscope_test-2026010{i % 9 + 1}-000000-test.dump"
        dump.write_bytes(b"x" * 100)
        dump.with_suffix(".dump.manifest.json").write_text("{}", encoding="utf-8")
        os.utime(dump, (now - i * 86400, now - i * 86400))
    old = backup_dir / "pactscope-pactscope_test-20251001-000000-old.dump"
    old.write_bytes(b"x" * 100)
    os.utime(old, (now - 40 * 86400, now - 40 * 86400))
    unrelated = backup_dir / "keep-me.txt"
    unrelated.write_text("do not delete", encoding="utf-8")
    pruned = prune_backups(backup_dir)
    remaining = sorted(p.name for p in backup_dir.glob("pactscope-*.dump"))
    assert len(remaining) <= 10
    assert "keep-me.txt" in [p.name for p in backup_dir.iterdir()]
    assert old.name in pruned
    assert old.name not in remaining

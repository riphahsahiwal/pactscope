"""Synthetic contract corpus tests (Phase L3).

The corpus is seeded into the test database (after the standard
``seeded_db`` truncation) and verified: manifest matches the fixture
files, seeding is idempotent, versions/pages/hashes/statuses land in
the schema, and each organisation's users see only that organisation's
contracts (tenant isolation over corpus data).
"""

from app.seed.corpus import (
    CONTRACTS,
    build_manifest,
    corpus_id,
    seed_corpus,
    verify_fixtures,
)
from tests.conftest import _super_conn


def test_manifest_matches_fixtures():
    manifest = build_manifest()
    assert manifest["counts"] == {
        "organizations": 3,
        "users": 4,
        "contracts": 3,
        "versions": 5,
        "pages": 19,
        "audit_events": 11,
    }
    result = verify_fixtures(manifest)
    assert result["missing"] == []
    assert result["corrupted"] == []
    assert result["checked"] == 19


def test_corpus_seed_is_idempotent(seeded_db):
    conn = _super_conn()
    try:
        first = seed_corpus(conn)
        assert first == {
            "users": 4,
            "organizations": 3,
            "members": 4,
            "contracts": 3,
            "versions": 5,
            "pages": 19,
            "audit_events": 11,
        }
        second = seed_corpus(conn)
        assert second == {key: 0 for key in first}
    finally:
        conn.close()


def test_corpus_records_land_in_schema(seeded_db):
    conn = _super_conn()
    try:
        seed_corpus(conn)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT contract_type, status, counterparty_name, governing_law "
                "FROM contracts WHERE id = %s",
                (str(corpus_id("contract", "mutual-nda")),),
            )
            row = cur.fetchone()
            assert row == ("nda", "ready", "Northwind Trading Co", "England and Wales")
            cur.execute(
                "SELECT version_number, page_count, extraction_status, file_size_bytes, "
                "char_length(sha256) FROM document_versions "
                "WHERE contract_id = %s ORDER BY version_number",
                (str(corpus_id("contract", "master-services")),),
            )
            versions = cur.fetchall()
            assert len(versions) == 1
            assert versions[0][:3] == (1, 5, "ready")  # 005 remapped complete -> ready
            assert versions[0][3] > 0 and versions[0][4] == 64
            cur.execute(
                "SELECT sha256 FROM document_versions "
                "WHERE contract_id = %s AND version_number = 2",
                (str(corpus_id("contract", "supply-agreement")),),
            )
            assert cur.fetchone()[0] is not None
            cur.execute(
                "SELECT count(*) FROM document_pages WHERE text_content LIKE 'SYNTHETIC FIXTURE%'"
            )
            assert cur.fetchone()[0] == 19
            cur.execute("SELECT count(*) FROM audit_events WHERE event_type = 'contract.created'")
            assert cur.fetchone()[0] == 3
            cur.execute(
                "SELECT count(*) FROM audit_events WHERE event_type = 'document.version_created'"
            )
            assert cur.fetchone()[0] == 5
    finally:
        conn.close()


def test_corpus_tenant_isolation(seeded_db, app_role_conn):
    conn = _super_conn()
    try:
        seed_corpus(conn)
    finally:
        conn.close()
    # Meridian's owner sees only the NDA; Northwind's owner only the MSA.
    meridian_user = str(corpus_id("user", "meridian-owner"))
    northwind_user = str(corpus_id("user", "northwind-owner"))
    with app_role_conn.cursor() as cur:
        cur.execute("SELECT set_config('app.current_user_id', %s, true)", (meridian_user,))
        cur.execute("SELECT title FROM contracts ORDER BY title")
        assert [row[0] for row in cur.fetchall()] == ["Mutual Non-Disclosure Agreement"]
        cur.execute("SELECT set_config('app.current_user_id', %s, true)", (northwind_user,))
        cur.execute("SELECT title FROM contracts ORDER BY title")
        assert [row[0] for row in cur.fetchall()] == ["Master Services Agreement"]
    app_role_conn.rollback()


def test_corpus_version_hash_matches_fixture_bytes(seeded_db):
    """A version's stored SHA-256 equals the hash of its page files."""
    import hashlib

    from app.seed.corpus import version_document_bytes

    conn = _super_conn()
    try:
        seed_corpus(conn)
        with conn.cursor() as cur:
            for contract in CONTRACTS:
                for version in contract["versions"]:
                    expected = hashlib.sha256(version_document_bytes(version["pages"])).hexdigest()
                    cur.execute(
                        "SELECT sha256 FROM document_versions WHERE id = %s",
                        (str(corpus_id("version", f"{contract['key']}-v{version['number']}")),),
                    )
                    assert cur.fetchone()[0] == expected
    finally:
        conn.close()

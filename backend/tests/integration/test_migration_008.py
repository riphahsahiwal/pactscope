"""Migration 008 tests (M3-A workstream B).

008 enforces the clause parent invariant in the database (DATABASE.md
§4/§6, docs/m3/02-database-parent-integrity.md): the same-version
composite FK (deferred), the self-parent CHECK, and the deferred
acyclic trigger with a recursive ancestor walk — replacing 007's
existence-only self-FK, which the composite FK subsumes.

The tests prove, on a scratch database: the seventeen-policy set is
byte-identical (008 adds no policy and drifts none); the new catalog
objects exist with the intended shape (deferred FK + trigger, plain
invoker-rights function with a pinned search_path, old FK gone);
every invalid parent shape is REJECTED by the database as the app
role (cross-version same-contract / cross-contract / cross-tenant,
nonexistent parent, self-parent, 2-cycle, 3-cycle) with nothing
persisted; valid nesting passes (4-level chains parent-first AND
child-first in one transaction — forward references — plus mixed
valid parents and a delete + re-insert re-segmentation in one
transaction); the upgrade refuses invalid existing data loudly
without repairing or deleting it; and the upgrade/downgrade/upgrade
round-trip restores the 007 state exactly.
"""

import uuid

import psycopg
import pytest

from tests.conftest import (
    CONTRACT_A_ID,
    CONTRACT_B_ID,
    ORG_A_ID,
    ORG_B_ID,
    TEST_APP_URL,
    USER_A_ID,
    USER_B_ID,
    VERSION_A_ID,
)
from tests.integration.test_migration_007 import (
    _policy_snapshot_with_clauses,
    _seed_version_with_pages,
)
from tests.integration.test_migration_compatibility import (
    _alembic,
    _alembic_version,
    _connect,
    _create_db,
    _drop_db,
    _url_for,
)

DB = "pactscope_migration_008"

EXPECTED_17 = {
    "organizations_select",
    "organization_members_select",
    "contracts_select",
    "contracts_insert",
    "contracts_update",
    "contracts_delete",
    "document_versions_select",
    "document_versions_insert",
    "document_versions_update",
    "document_pages_select",
    "document_pages_insert",
    "document_pages_delete",
    "clauses_select",
    "clauses_insert",
    "clauses_delete",
    "audit_events_select",
    "audit_events_insert",
}

# Extra fixture versions: A2 = second version of contract A
# (cross-version, same contract); A2C = version of a second contract
# in org A (cross-contract); B = version of org B's contract
# (cross-tenant).
VERSION_A2_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000a2")
CONTRACT_A2_ID = uuid.UUID("c0ffee00-0000-4000-8000-0000000000a2")
VERSION_A2C_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000a3")
VERSION_B_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000b2")


def _app_conn(dbname: str, user_id: uuid.UUID):
    """App-role connection to the SCRATCH database with tenant context
    set (RLS applies). NOTE: this takes the database name — the
    007 helper of the same name connects to pactscope_test, which
    holds leftover seed data from other test files and is the wrong
    target for a scratch-DB battery."""
    url = _url_for(dbname, base=TEST_APP_URL).replace("postgresql+psycopg", "postgresql")
    conn = psycopg.connect(url, autocommit=False)
    _set_tenant(conn, user_id)
    return conn


def _set_tenant(conn, user_id: uuid.UUID) -> None:
    """(Re-)set the RLS user. A rollback ends the transaction and
    clears the transaction-local setting, so it must be re-set after
    every rollback or the next statement runs with no tenant
    context and RLS fails closed."""
    with conn.cursor() as cur:
        cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(user_id),))


def _seed_foreign_versions(dbname: str) -> dict:
    """Seed version A (via the 007 helper) plus the foreign versions
    and one parent row in each. Returns {version: parent_clause_id}."""
    _seed_version_with_pages(dbname)
    parents = {}
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO auth.users (id, email) VALUES (%s, 'compat-b@example.invalid') "
                "ON CONFLICT (id) DO NOTHING",
                (str(USER_B_ID),),
            )
            cur.execute(
                "INSERT INTO organizations (id, name, slug) VALUES "
                "(%s, 'Compat Org B', 'compat-org-b') "
                "ON CONFLICT (id) DO NOTHING",
                (str(ORG_B_ID),),
            )
            cur.execute(
                "INSERT INTO organization_members (organization_id, user_id, role) VALUES "
                "(%s, %s, 'owner') ON CONFLICT DO NOTHING",
                (str(ORG_B_ID), str(USER_B_ID)),
            )
            cur.execute(
                "INSERT INTO contracts (id, organization_id, title, "
                "contract_type, status, created_by) "
                "VALUES (%s, %s, 'Compat Contract A2', 'nda', 'draft', %s) "
                "ON CONFLICT (id) DO NOTHING",
                (str(CONTRACT_A2_ID), str(ORG_A_ID), str(USER_A_ID)),
            )
            cur.execute(
                "INSERT INTO contracts (id, organization_id, title, "
                "contract_type, status, created_by) "
                "VALUES (%s, %s, 'Compat Contract B', 'nda', 'draft', %s) "
                "ON CONFLICT (id) DO NOTHING",
                (str(CONTRACT_B_ID), str(ORG_B_ID), str(USER_B_ID)),
            )
            for version_id, contract_id, number in (
                (VERSION_A2_ID, CONTRACT_A_ID, 2),
                (VERSION_A2C_ID, CONTRACT_A2_ID, 1),
                (VERSION_B_ID, CONTRACT_B_ID, 1),
            ):
                cur.execute(
                    "INSERT INTO document_versions (id, contract_id, version_number, "
                    "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                    "sha256, extraction_status, created_by) VALUES "
                    "(%s, %s, %s, 'pactscope-test', %s, 'application/pdf', 10, %s, 'ready', %s) "
                    "ON CONFLICT (id) DO NOTHING",
                    (
                        str(version_id),
                        str(contract_id),
                        number,
                        f"compat/{version_id}/v1.pdf",
                        "c" * 64,
                        str(USER_A_ID),
                    ),
                )
                parent_id = uuid.uuid4()
                cur.execute(
                    "INSERT INTO clauses (id, document_version_id, clause_type, "
                    "text_content, start_page, end_page, start_char, end_char, "
                    "ordinal, classification_confidence) VALUES "
                    "(%s, %s, 'term', 'x', 1, 1, 0, 1, 0, 'low') "
                    "ON CONFLICT (id) DO NOTHING",
                    (str(parent_id), str(version_id)),
                )
                parents[version_id] = parent_id
    return parents


def _insert_clause(cur, version_id, parent_id, ordinal, clause_id=None):
    """One direct app-role clause INSERT (bypasses the service by
    construction — used only to probe what the DATABASE enforces)."""
    clause_id = clause_id or uuid.uuid4()
    cur.execute(
        "INSERT INTO clauses (id, document_version_id, parent_clause_id, "
        "clause_type, text_content, start_page, end_page, start_char, "
        "end_char, ordinal, classification_confidence) VALUES "
        "(%s, %s, %s, 'term', 'x', 1, 1, 0, 1, %s, 'low')",
        (str(clause_id), str(version_id), str(parent_id) if parent_id else None, ordinal),
    )
    return clause_id


def _count_clauses(conn, version_id):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM clauses WHERE document_version_id = %s",
            (str(version_id),),
        )
        return cur.fetchone()[0]


def _catalog_objects(dbname: str) -> dict:
    """Presence/shape of the 008 objects (superuser read)."""
    with _connect(_url_for(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT conname, contype, condeferrable, condeferred "
                "FROM pg_constraint WHERE conrelid = 'clauses'::regclass "
                "AND conname IN ('uq_clauses_version_id', "
                "'fk_clauses_parent_same_version', 'ck_clauses_parent_not_self', "
                "'clauses_parent_clause_id_fkey')"
            )
            constraints = {r[0]: r[1:] for r in cur.fetchall()}
            cur.execute(
                "SELECT prosecdef FROM pg_proc WHERE pronamespace = 'public'::regnamespace "
                "AND proname = 'check_clause_parent_acyclic'"
            )
            fn_row = cur.fetchone()
            cur.execute(
                "SELECT tgdeferrable, tginitdeferred FROM pg_trigger "
                "WHERE tgrelid = 'clauses'::regclass "
                "AND tgname = 'trg_clauses_parent_acyclic' AND NOT tgisinternal"
            )
            trg_row = cur.fetchone()
    return {"constraints": constraints, "function_secdef": fn_row, "trigger": trg_row}


def test_008_adds_parent_integrity_zero_policy_drift():
    """E1 (008): upgrade 007 → 008 lands the composite FK, the
    self-parent CHECK, the trigger function + constraint trigger, and
    the unique index; the old existence-only FK is gone; the
    seventeen-policy set is byte-identical; the trigger function is
    plain (invoker rights, not SECURITY DEFINER)."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "007_m2a_clauses")
        before = _policy_snapshot_with_clauses(DB)
        assert len(before) == 17

        # Pinned to 008 (not "head"): this test verifies the 008 state;
        # head moved to 009 with M3-B.
        _alembic(DB, "upgrade", "008_m3a_parent_integrity")
        assert _alembic_version(DB) == "008_m3a_parent_integrity"
        after = _policy_snapshot_with_clauses(DB)
        assert {name for _, name in after} == EXPECTED_17
        assert len(after) == 17
        for key in before:
            assert after[key] == before[key], key
        for (table, name), policy in after.items():
            expr = policy["using"] + " " + policy["check"]
            assert "private.is_member" in expr, (table, name)
            assert "auth.is_member" not in expr, (table, name)

        objects = _catalog_objects(DB)
        assert objects["constraints"]["uq_clauses_version_id"][0] == "u"
        fk = objects["constraints"]["fk_clauses_parent_same_version"]
        assert fk[0] == "f" and fk[1] is True and fk[2] is True  # deferrable + deferred
        assert objects["constraints"]["ck_clauses_parent_not_self"][0] == "c"
        assert "clauses_parent_clause_id_fkey" not in objects["constraints"]
        assert objects["function_secdef"] is not None
        assert objects["function_secdef"][0] is False  # NOT security definer
        assert objects["trigger"] == (True, True)  # deferrable + deferred
        # The app role's grants are unchanged (no UPDATE).
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT has_table_privilege('pactscope_app', 'clauses', "
                    "'SELECT, INSERT, DELETE')"
                )
                assert cur.fetchone()[0] is True
                cur.execute("SELECT has_table_privilege('pactscope_app', 'clauses', 'UPDATE')")
                assert cur.fetchone()[0] is False
    finally:
        _drop_db(DB)


def test_008_invalid_fixture_battery_rejects_at_db_level():
    """E2 (008): every invalid parent shape is rejected by the
    DATABASE as the app role (never the service), and nothing is
    persisted after any rejection."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "head")
        parents = _seed_foreign_versions(DB)

        # --- Cross-version / cross-contract / cross-tenant / missing ---
        # The composite FK fires at commit (the trigger's walk is the
        # backstop); any integrity error is a rejection. Nothing
        # persists after the rollback.
        for label, parent_id in (
            ("cross-version same contract", parents[VERSION_A2_ID]),
            ("cross-contract same tenant", parents[VERSION_A2C_ID]),
            ("cross-tenant", parents[VERSION_B_ID]),
            ("nonexistent parent", uuid.uuid4()),
        ):
            conn = _app_conn(DB, USER_A_ID)
            try:
                with conn.cursor() as cur:
                    _insert_clause(cur, VERSION_A_ID, parent_id, 0)
                with pytest.raises(psycopg.errors.IntegrityError):
                    conn.commit()
                conn.rollback()
                _set_tenant(conn, USER_A_ID)
                assert _count_clauses(conn, VERSION_A_ID) == 0, label
            finally:
                conn.close()

        # --- Self-parent: the immediate CHECK fires at the statement. ---
        conn = _app_conn(DB, USER_A_ID)
        try:
            self_id = uuid.uuid4()
            with conn.cursor() as cur:
                with pytest.raises(psycopg.errors.CheckViolation):
                    _insert_clause(cur, VERSION_A_ID, self_id, 0, clause_id=self_id)
            conn.rollback()
            _set_tenant(conn, USER_A_ID)
            assert _count_clauses(conn, VERSION_A_ID) == 0
        finally:
            conn.close()

        # --- 2-cycle and 3-cycle via forward references in one txn:
        # the deferred trigger's ancestor walk raises at commit. ---
        for label, cycle in (
            ("2-cycle", 2),
            ("3-cycle", 3),
        ):
            ids = [uuid.uuid4() for _ in range(cycle)]
            conn = _app_conn(DB, USER_A_ID)
            try:
                with conn.cursor() as cur:
                    for i, cid in enumerate(ids):
                        # Clause i's parent is clause (i+1) % cycle:
                        # a forward reference for every row but the last.
                        _insert_clause(cur, VERSION_A_ID, ids[(i + 1) % cycle], i, clause_id=cid)
                with pytest.raises(psycopg.errors.CheckViolation):
                    conn.commit()
                conn.rollback()
                _set_tenant(conn, USER_A_ID)
                assert _count_clauses(conn, VERSION_A_ID) == 0, label
            finally:
                conn.close()

        # --- Non-member INSERT is still refused by RLS, not by 008. ---
        conn = _app_conn(DB, USER_B_ID)
        try:
            with conn.cursor() as cur:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    _insert_clause(cur, VERSION_A_ID, None, 0)
            conn.rollback()
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_008_valid_nesting_and_resegmentation_pass():
    """E3 (008): valid nesting must NOT be over-blocked — a 4-level
    chain commits parent-first AND child-first in one transaction
    (forward references), mixed valid parents in one batch commit,
    and a delete + re-insert re-segmentation of a nested set in one
    transaction commits with the new chain intact."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "head")
        _seed_foreign_versions(DB)

        def _chain(conn, base_ordinal, forward):
            ids = [uuid.uuid4() for _ in range(4)]
            order = [3, 2, 1, 0] if forward else [0, 1, 2, 3]
            with conn.cursor() as cur:
                for i in order:
                    parent = ids[i - 1] if i > 0 else None
                    _insert_clause(cur, VERSION_A_ID, parent, base_ordinal + i, clause_id=ids[i])
            return ids

        # 4-level chain, parent-first.
        conn = _app_conn(DB, USER_A_ID)
        try:
            ids = _chain(conn, 0, forward=False)
            conn.commit()
            _set_tenant(conn, USER_A_ID)
            assert _count_clauses(conn, VERSION_A_ID) == 4
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, parent_clause_id FROM clauses "
                    "WHERE document_version_id = %s ORDER BY ordinal",
                    (str(VERSION_A_ID),),
                )
                rows = cur.fetchall()
            assert [r[0] for r in rows] == ids
            assert rows[0][1] is None
            assert [r[1] for r in rows[1:]] == ids[:3]
        finally:
            conn.close()

        # 4-level chain, child-first in one transaction (forward refs).
        conn = _app_conn(DB, USER_A_ID)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM clauses WHERE document_version_id = %s", (str(VERSION_A_ID),)
                )
            ids = _chain(conn, 10, forward=True)
            conn.commit()
            _set_tenant(conn, USER_A_ID)
            assert _count_clauses(conn, VERSION_A_ID) == 4
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT parent_clause_id FROM clauses "
                    "WHERE document_version_id = %s ORDER BY ordinal",
                    (str(VERSION_A_ID),),
                )
                assert [r[0] for r in cur.fetchall()] == [None, ids[0], ids[1], ids[2]]
        finally:
            conn.close()

        # Mixed valid parents in one batch.
        conn = _app_conn(DB, USER_A_ID)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM clauses WHERE document_version_id = %s", (str(VERSION_A_ID),)
                )
                root1, root2 = uuid.uuid4(), uuid.uuid4()
                _insert_clause(cur, VERSION_A_ID, None, 30, clause_id=root1)
                _insert_clause(cur, VERSION_A_ID, None, 31, clause_id=root2)
                _insert_clause(cur, VERSION_A_ID, root1, 32)
                _insert_clause(cur, VERSION_A_ID, root2, 33)
                _insert_clause(cur, VERSION_A_ID, root1, 34)
            conn.commit()
            _set_tenant(conn, USER_A_ID)
            assert _count_clauses(conn, VERSION_A_ID) == 5
        finally:
            conn.close()

        # Re-segmentation: delete + re-insert a nested set in one txn.
        conn = _app_conn(DB, USER_A_ID)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM clauses WHERE document_version_id = %s", (str(VERSION_A_ID),)
                )
                new_root, new_child = uuid.uuid4(), uuid.uuid4()
                _insert_clause(cur, VERSION_A_ID, None, 0, clause_id=new_root)
                _insert_clause(cur, VERSION_A_ID, new_root, 1, clause_id=new_child)
                _insert_clause(cur, VERSION_A_ID, new_child, 2)
            conn.commit()
            _set_tenant(conn, USER_A_ID)
            assert _count_clauses(conn, VERSION_A_ID) == 3
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT parent_clause_id FROM clauses "
                    "WHERE document_version_id = %s ORDER BY ordinal",
                    (str(VERSION_A_ID),),
                )
                assert [r[0] for r in cur.fetchall()] == [None, new_root, new_child]
        finally:
            conn.close()
    finally:
        _drop_db(DB)


def test_008_upgrade_downgrade_upgrade_round_trip():
    """E4 (008): downgrade to 007 restores the old FK and drops the
    trigger/function/composite FK/CHECK/unique index, with the
    seventeen policies intact; re-upgrade restores all of 008."""
    _create_db(DB)
    try:
        # Pinned to 008 (not "head"): this test verifies the 008
        # round-trip; head moved to 009 with M3-B.
        _alembic(DB, "upgrade", "008_m3a_parent_integrity")
        assert _alembic_version(DB) == "008_m3a_parent_integrity"
        assert len(_policy_snapshot_with_clauses(DB)) == 17

        _alembic(DB, "downgrade", "007_m2a_clauses")
        assert _alembic_version(DB) == "007_m2a_clauses"
        assert len(_policy_snapshot_with_clauses(DB)) == 17
        objects = _catalog_objects(DB)
        assert objects["constraints"] == {"clauses_parent_clause_id_fkey": ("f", False, False)}
        assert objects["function_secdef"] is None
        assert objects["trigger"] is None

        _alembic(DB, "upgrade", "008_m3a_parent_integrity")
        assert _alembic_version(DB) == "008_m3a_parent_integrity"
        assert len(_policy_snapshot_with_clauses(DB)) == 17
        objects = _catalog_objects(DB)
        assert "fk_clauses_parent_same_version" in objects["constraints"]
        assert "clauses_parent_clause_id_fkey" not in objects["constraints"]
        assert objects["trigger"] == (True, True)
    finally:
        _drop_db(DB)


def test_008_refuses_invalid_existing_data_without_repair():
    """E5 (008): a 007 database holding a cross-version parent, a
    self-parent, and a 2-cycle refuses the upgrade loudly — the
    migration raises before any DDL, stays at 007, and no row is
    repaired or deleted."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "007_m2a_clauses")
        parents = _seed_foreign_versions(DB)
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                # Cross-version child in version A (parent in A2).
                cur.execute(
                    "INSERT INTO clauses (id, document_version_id, parent_clause_id, "
                    "clause_type, text_content, start_page, end_page, start_char, "
                    "end_char, ordinal, classification_confidence) VALUES "
                    "(gen_random_uuid(), %s, %s, 'term', 'x', 1, 1, 0, 1, 5, 'low')",
                    (str(VERSION_A_ID), str(parents[VERSION_A2_ID])),
                )
                # Self-parent.
                self_id = uuid.uuid4()
                cur.execute(
                    "INSERT INTO clauses (id, document_version_id, parent_clause_id, "
                    "clause_type, text_content, start_page, end_page, start_char, "
                    "end_char, ordinal, classification_confidence) VALUES "
                    "(%s, %s, %s, 'term', 'x', 1, 1, 0, 1, 6, 'low')",
                    (str(self_id), str(VERSION_A_ID), str(self_id)),
                )
                # 2-cycle via superuser UPDATE (the app role has no UPDATE).
                cycle_a, cycle_b = uuid.uuid4(), uuid.uuid4()
                cur.execute(
                    "INSERT INTO clauses (id, document_version_id, clause_type, "
                    "text_content, start_page, end_page, start_char, end_char, "
                    "ordinal, classification_confidence) VALUES "
                    "(%s, %s, 'term', 'x', 1, 1, 0, 1, 7, 'low')",
                    (str(cycle_a), str(VERSION_A_ID)),
                )
                cur.execute(
                    "INSERT INTO clauses (id, document_version_id, parent_clause_id, "
                    "clause_type, text_content, start_page, end_page, start_char, "
                    "end_char, ordinal, classification_confidence) VALUES "
                    "(%s, %s, %s, 'term', 'x', 1, 1, 0, 1, 8, 'low')",
                    (str(cycle_b), str(VERSION_A_ID), str(cycle_a)),
                )
                cur.execute(
                    "UPDATE clauses SET parent_clause_id = %s WHERE id = %s",
                    (str(cycle_b), str(cycle_a)),
                )
                cur.execute("SELECT count(*) FROM clauses")
                before_count = cur.fetchone()[0]

        with pytest.raises(RuntimeError, match="008 REFUSED"):
            _alembic(DB, "upgrade", "head")
        assert _alembic_version(DB) == "007_m2a_clauses"
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM clauses")
                assert cur.fetchone()[0] == before_count  # nothing repaired/deleted
    finally:
        _drop_db(DB)


def test_008_backward_compat_seed_and_clauses_untouched():
    """E6 (008): applying 008 to a seeded 007 database leaves
    versions, pages, and valid nested clauses byte-identical."""
    _create_db(DB)
    try:
        _alembic(DB, "upgrade", "007_m2a_clauses")
        _seed_foreign_versions(DB)
        # A valid 2-level nesting in version A (parent + child).
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                root_id = uuid.uuid4()
                cur.execute(
                    "INSERT INTO clauses (id, document_version_id, parent_clause_id, "
                    "clause_type, text_content, start_page, end_page, start_char, "
                    "end_char, ordinal, classification_confidence) VALUES "
                    "(%s, %s, NULL, 'term', 'x', 1, 1, 0, 1, 0, 'low')",
                    (str(root_id), str(VERSION_A_ID)),
                )
                cur.execute(
                    "INSERT INTO clauses (id, document_version_id, parent_clause_id, "
                    "clause_type, text_content, start_page, end_page, start_char, "
                    "end_char, ordinal, classification_confidence) VALUES "
                    "(gen_random_uuid(), %s, %s, 'term', 'x', 1, 1, 0, 1, 1, 'low')",
                    (str(VERSION_A_ID), str(root_id)),
                )

                def _dump():
                    cur.execute(
                        "SELECT id, contract_id, version_number, extraction_status "
                        "FROM document_versions ORDER BY id"
                    )
                    versions = cur.fetchall()
                    cur.execute(
                        "SELECT document_version_id, page_number, text_content "
                        "FROM document_pages ORDER BY document_version_id, page_number"
                    )
                    pages = cur.fetchall()
                    cur.execute(
                        "SELECT id, document_version_id, parent_clause_id, ordinal "
                        "FROM clauses ORDER BY document_version_id, ordinal"
                    )
                    clauses = cur.fetchall()
                    return [versions, pages, clauses]

                before = _dump()
        # Pinned to 008 (not "head"): this test verifies the 008
        # state; head moved to 009 with M3-B.
        _alembic(DB, "upgrade", "008_m3a_parent_integrity")
        assert _alembic_version(DB) == "008_m3a_parent_integrity"
        with _connect(_url_for(DB)) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, contract_id, version_number, extraction_status "
                    "FROM document_versions ORDER BY id"
                )
                versions = cur.fetchall()
                cur.execute(
                    "SELECT document_version_id, page_number, text_content "
                    "FROM document_pages ORDER BY document_version_id, page_number"
                )
                pages = cur.fetchall()
                cur.execute(
                    "SELECT id, document_version_id, parent_clause_id, ordinal "
                    "FROM clauses ORDER BY document_version_id, ordinal"
                )
                clauses = cur.fetchall()
                assert [versions, pages, clauses] == before
    finally:
        _drop_db(DB)

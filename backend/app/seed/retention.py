"""Synthetic-data retention (Phase L3).

Rules (approved in the L3 authorization):

- Baseline seed fixtures are preserved forever: the development seed
  (``scripts/seed.py``) and the synthetic corpus (``app.seed.corpus``).
  Retention never deletes a baseline record.
- Temporary synthetic test records older than 30 days are deleted.
  "Temporary" means any record whose id is NOT a baseline id: every
  seeded record uses a fixed id, so any other id was created by a test
  or ad-hoc work.
- Cleanup runs only against a PactScope database (see
  ``app.seed.guards``): the database name must match, and the schema
  markers must be present. It can never touch PayableFix or CaseThread.
- Dry-run is the default: nothing is deleted unless ``dry_run`` is
  False (or the CLI is given ``--apply``). A dry run reports exactly
  what would be deleted, in a transaction that is rolled back.

Deletion order respects the foreign keys (children first):
audit_events → document_pages (via their version) → document_versions
→ contracts → organization_members → organizations → auth.users.
``document_pages`` has no ``created_at`` of its own, so its rows are
aged by their version's ``created_at``.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from psycopg import Connection

from app.seed.baseline import DEV_CONTRACT_ID, DEV_ORG_ID, DEV_USER_ID
from app.seed.corpus import baseline_ids
from app.seed.guards import ensure_pactscope_database
from app.services.storage import StorageBackend

RETENTION_DAYS = 30

# Baseline records from the development seed (scripts/seed.py, defined
# in app.seed.baseline). These ids are fixed there; they are repeated
# here only as a set so retention can recognise them.
DEV_SEED_BASELINE_IDS = {
    UUID(DEV_ORG_ID),
    UUID(DEV_USER_ID),
    UUID(DEV_CONTRACT_ID),
}


def all_baseline_ids() -> set[UUID]:
    """Every id retention must preserve (corpus + dev seed)."""
    return baseline_ids() | DEV_SEED_BASELINE_IDS


def _delete_old(conn: Connection, table: str, cutoff: datetime, baseline: set[UUID]) -> int:
    """Delete non-baseline rows older than the cutoff; return the count."""
    with conn.cursor() as cur:
        cur.execute(
            f"DELETE FROM {table} WHERE created_at < %s AND id <> ALL(%s)",
            (cutoff, list(baseline)),
        )
        return int(cur.rowcount)


def cleanup_old_temp_records(
    conn: Connection,
    *,
    cutoff_days: int = RETENTION_DAYS,
    dry_run: bool = True,
    storage: StorageBackend | None = None,
) -> dict:
    """Delete temporary synthetic records older than ``cutoff_days``.

    ``conn`` is a psycopg connection (autocommit off — this function
    manages its own transaction). Returns a report::

        {"database": ..., "cutoff": ..., "dry_run": ...,
         "deleted": {"audit_events": n, ...},
         "stored_objects_to_delete": [...],
         "preserved_baseline": {"contracts": n, ...}}

    When ``storage`` is given (M1): the stored objects of the
    document versions being deleted are collected first. A dry run
    reports them under ``stored_objects_to_delete`` and deletes
    nothing; an applied run deletes them from storage after the
    database transaction commits, so a failed run never orphans a
    missing file.

    Raises GuardError when the connection is not a PactScope database.
    """
    dbname = ensure_pactscope_database(conn)
    baseline = all_baseline_ids()
    cutoff = datetime.now(UTC) - timedelta(days=cutoff_days)
    report: dict = {
        "database": dbname,
        "cutoff": cutoff.isoformat(),
        "dry_run": dry_run,
        "deleted": {},
        "stored_objects_to_delete": [],
        "preserved_baseline": {},
    }
    try:
        if storage is not None:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT storage_object_key FROM document_versions "
                    "WHERE created_at < %s AND id <> ALL(%s)",
                    (cutoff, list(baseline)),
                )
                report["stored_objects_to_delete"] = sorted(str(row[0]) for row in cur.fetchall())
        with conn.cursor() as cur:
            # document_pages has no created_at: age it by its version.
            cur.execute(
                "DELETE FROM document_pages p USING document_versions v "
                "WHERE p.document_version_id = v.id AND v.created_at < %s "
                "AND v.id <> ALL(%s)",
                (cutoff, list(baseline)),
            )
            report["deleted"]["document_pages"] = cur.rowcount
        report["deleted"]["audit_events"] = _delete_old(conn, "audit_events", cutoff, baseline)
        report["deleted"]["document_versions"] = _delete_old(
            conn, "document_versions", cutoff, baseline
        )
        report["deleted"]["contracts"] = _delete_old(conn, "contracts", cutoff, baseline)
        report["deleted"]["organization_members"] = _delete_old(
            conn, "organization_members", cutoff, baseline
        )
        report["deleted"]["organizations"] = _delete_old(conn, "organizations", cutoff, baseline)
        report["deleted"]["auth.users"] = _delete_old(conn, "auth.users", cutoff, baseline)
        with conn.cursor() as cur:
            for table in ("organizations", "contracts", "auth.users"):
                cur.execute(f"SELECT count(*) FROM {table} WHERE id = ANY(%s)", (list(baseline),))
                row = cur.fetchone()
                assert row is not None
                report["preserved_baseline"][table] = int(row[0])
        if dry_run:
            conn.rollback()
        else:
            conn.commit()
            if storage is not None:
                for key in report["stored_objects_to_delete"]:
                    storage.delete(key)
    except Exception:
        conn.rollback()
        raise
    return report

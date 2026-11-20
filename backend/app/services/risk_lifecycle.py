"""Risk-finding lifecycle operations (M3-B workstream D, docs/m3/04 §8,
docs/m3/07 §7.2).

This module owns the PERSISTED counterpart of the evidence verifier's
``STALE`` semantics (``app/services/evidence.py``): when a document
version is re-segmented, its old clause rows are deleted and every
persisted finding bound to that version goes ``stale`` in the SAME
transaction as the re-segmentation. The two must agree: after
invalidation, a finding citing a deleted clause id is ``stale`` in the
database AND its evidence reference fails ``STALE`` in the verifier
(the clause id no longer resolves, and the finding's clause link has
nulled out via ON DELETE SET NULL, migration 009).

FOUNDER OVERRIDE — the byte-identical exception is NOT adopted.
Design §7.2 says a re-segmentation producing a byte-identical clause
set with the same classifier version does NOT stale candidates.
The founder explicitly rejected this (M3-B authorisation §4):
M3-A deletes and recreates clause ids on EVERY re-segmentation,
even when the text is identical, so findings referencing those old
clause ids must become STALE — "Do NOT adopt the M3-B document's
proposed byte-identical exception unless an independently verified
mechanism actually preserves clause identity and all evidence
bindings." No such mechanism exists in M3-B (no stable clause
identifiers, no immutable snapshots — founder §1). Therefore EVERY
re-segmentation stales ALL ``proposed`` findings on the version,
including byte-identical ones, with reason ``RESEGMENTED``. The
finer reason codes (``BOUNDARY_CHANGED``,
``CLASSIFIER_VERSION_CHANGED``, ``CLAUSE_REMOVED``, ``CLAUSE_RETYPE``)
are recorded as available but UNUSED in M3-B: the founder's rule
stales everything as ``RESEGMENTED`` without comparing the old and
new clause sets, so no comparison is performed and no finer code is
ever assigned here. Do not "fix" this back to the design's
byte-identical exception without a founder decision and a verified
identity-preserving mechanism.

Atomicity: :func:`invalidate_findings_for_version` runs inside the
caller's transaction and never commits or rolls back. It is called
from ``clause_service.segment_version`` after the clause DELETE and
before the new inserts, so if any later step fails (parent
validation, span validation) the whole transaction rolls back —
including the invalidation AND the ``clauses.segmented`` audit event
AND the ``risk.findings_invalidated`` event recorded here.
"""

from uuid import UUID

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.tables import RiskFinding
from app.repositories import audit as audit_repo


def invalidate_findings_for_version(
    db: Session,
    *,
    document_version_id: UUID,
    actor_user_id: UUID,
    organization_id: UUID,
) -> int:
    """Mark all CURRENT findings on a version STALE, in the caller's
    transaction. Returns the number of findings invalidated.

    A single UPDATE sets ``candidate_status = 'stale'`` and
    ``invalidation_reason = 'RESEGMENTED'`` on every row with
    ``candidate_status = 'proposed'`` for the version — and nothing
    else. No other column is touched (``risk_findings`` has no
    ``updated_at`` column). Already-stale/invalidated rows are
    untouched. The UPDATE is permitted by the narrow
    ``risk_findings_update`` RLS policy (migration 009, docs/m3/10
    §5): USING ``candidate_status = 'proposed'`` plus the
    contract-membership predicate, WITH CHECK ``candidate_status IN
    ('stale', 'invalidated') AND invalidation_reason IS NOT NULL``
    for the ``stale`` transition.

    A content-free audit event ``risk.findings_invalidated``
    (``document_version_id``, ``invalidated_count``,
    ``reason='RESEGMENTED'``) is recorded in the SAME transaction —
    but ONLY when ``invalidated_count > 0``. A re-segmentation with
    zero findings writes no invalidation event.

    The caller must have set the tenant context on ``db`` (the same
    ``set_tenant_context`` ``segment_version`` performs) so the RLS
    membership predicate evaluates for the acting user. This
    function never commits, rolls back, or opens its own
    transaction: it runs inside the caller's transaction or it does
    not run at all.
    """
    updated_ids = (
        db.execute(
            update(RiskFinding)
            .where(
                RiskFinding.document_version_id == document_version_id,
                RiskFinding.candidate_status == "proposed",
            )
            .values(candidate_status="stale", invalidation_reason="RESEGMENTED")
            .returning(RiskFinding.id)
        )
        .scalars()
        .all()
    )
    invalidated_count = len(updated_ids)
    if invalidated_count > 0:
        audit_repo.record_event(
            db,
            organization_id=organization_id,
            event_type="risk.findings_invalidated",
            actor_user_id=actor_user_id,
            resource_type="document_version",
            resource_id=document_version_id,
            metadata={
                "document_version_id": str(document_version_id),
                "invalidated_count": invalidated_count,
                "reason": "RESEGMENTED",
            },
        )
    return invalidated_count

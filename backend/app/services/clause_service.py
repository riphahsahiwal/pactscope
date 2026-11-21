"""Clause segmentation service (M2-A, docs/m2/01 §5).

Segments one document version: loads its page rows, runs the pure
``segmentation`` module over the version-level concatenated text,
validates every span, and persists the clauses — replacing any
previous segmentation of the same version in ONE transaction.

Idempotent re-segmentation: the same pages + the same pipeline
version (``m2c-rules-2``, the active version) always produce identical
clause rows, excluding ``id`` and ``created_at``. Re-segmenting deletes
the old rows and inserts the new ones in a single transaction, so a
crash mid-write rolls back and the version never holds a half-old,
half-new clause set. The frozen ``m2a-rules-2`` rule set remains
runnable for evaluation (``segment_document`` default); the service
passes the active version explicitly (docs/m2/01 §15) — through
``_segment``, which omits the version argument only for a
version-less segmenter (the 1-arg fakes in the parent-invariant
integration tests).

Parent invariant (M2-B workstream D, docs/m2/01 §13): a clause's
parent, when set, must belong to the SAME document version. Parents
are resolved from the rows inserted in this transaction
(``parent_ordinal`` → new row id), and ``validate_parent_links``
re-checks every resolved parent id against the database before
commit — a parent from another version, contract, or tenant (or a
dangling reference) rejects the whole operation with 422 and rolls
back, leaving any prior segmentation intact. The error is the same
generic 422 for a foreign parent, a missing parent, and a dangling
reference, so the service never reveals whether another tenant's
clause exists.

Only ``ready`` / ``partial`` versions may be segmented (409
otherwise — the version has no usable extracted text yet). The
service never modifies the source document, its pages, or its
stored bytes. Audit event ``clauses.segmented`` carries
content-free metadata only (version id, clause count, classifier
version, plus the previous clause count / classifier version and a
``resegmentation`` flag, so the event records the version change —
M3-A coordinator integration, workstream C's enrichment proposal)
— never clause text.

M3-B re-segmentation invalidation (workstream D, docs/m3/04 §8,
docs/m3/07 §7.2 founder override): EVERY re-segmentation — including
a byte-identical one — marks all ``proposed`` risk findings on the
version ``stale`` with reason ``RESEGMENTED``, in the SAME transaction
as the re-segmentation (see ``risk_lifecycle.invalidate_findings_for_version``).
The version row is locked with ``SELECT ... FOR UPDATE`` at the start
of the transaction (docs/m2/01 §7): the same lock the analysis service
takes, so segmentation and analysis serialize — whoever holds the lock
first completes, the other waits, then sees the new state.

X-03 Option A (M3-C-R1, migration 010, docs/m3/31 + docs/m3/34):
the classifier's runner-up label (``SegmentedClause.secondary_
candidate`` — a tie, a close contest, or a subject-test override)
is persisted on the clause row as ``secondary_candidate``, bound
to the row's ``classifier_version`` (no second version column: the
rival is valid only under that version's rules). It is set ONLY
from classifier output at persist time — ``None`` stays NULL, never
fabricated — and re-segmentation overwrites it (rows are deleted
and re-inserted, so a vanished rival becomes NULL, never the stale
label). ``validate_secondary_candidates`` fails the whole operation
before the transaction when a rival falls outside the provisional
taxonomy; the database CHECK (``ck_clauses_secondary_candidate``)
enforces the same list for direct-SQL writers. NULL on a pre-R1
row means "not recorded", not "no rival existed".
"""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.core.errors import ApiError
from app.database.tenant import set_tenant_context
from app.models.tables import Clause, DocumentVersion
from app.repositories import audit as audit_repo
from app.repositories import documents as documents_repo
from app.services.risk_lifecycle import invalidate_findings_for_version
from app.services.segmentation import (
    ACTIVE_CLASSIFIER_VERSION,
    CLAUSE_TYPES,
    SegmentedClause,
    join_pages,
    segment_document,
    validate_spans,
)

SEGMENTABLE_STATUSES = ("ready", "partial")

INVALID_PARENT_MESSAGE = "The parent clause reference is invalid."


def _segment(pages: list) -> list[SegmentedClause]:
    """Run the configured segmenter under the active rule version.

    The production segmenter takes ``classifier_version``; the
    parent-invariant integration tests replace it with 1-arg fakes
    (``tests/integration/test_parent_clause_invariant.py``), so the
    version is passed only when the callable accepts it. The version
    check inspects the signature — it never swallows an error raised
    inside the segmenter itself.
    """
    import inspect

    if "classifier_version" in inspect.signature(segment_document).parameters:
        return segment_document(pages, classifier_version=ACTIVE_CLASSIFIER_VERSION)
    return segment_document(pages)


def validate_parent_links(
    db: Session, version_id: UUID, parent_clause_ids: list[UUID | None]
) -> None:
    """Enforce the parent invariant at the persistence boundary.

    Every non-NULL parent id must resolve to a clause row whose
    ``document_version_id`` is ``version_id``. A parent from another
    version, contract, or tenant — or a parent id that resolves to no
    row the caller can see — raises the same generic 422, so the
    caller cannot learn which case failed or whether another tenant's
    clause exists (RLS hides foreign rows from this lookup, so they
    surface exactly like missing ids). No partial state is written:
    callers run this inside the segment transaction, before commit.
    """
    ids = {pid for pid in parent_clause_ids if pid is not None}
    if not ids:
        return
    found = db.execute(select(Clause.document_version_id).where(Clause.id.in_(ids))).scalars().all()
    if len(found) != len(ids) or any(vid != version_id for vid in found):
        raise ApiError(422, "INVALID_PARENT_CLAUSE", INVALID_PARENT_MESSAGE)


def validate_secondary_candidates(clauses: list[SegmentedClause]) -> None:
    """Fail closed on a rival label outside the provisional taxonomy
    (X-03 Option A, M3-C-R1).

    Every non-NULL ``secondary_candidate`` must be a ``CLAUSE_TYPES``
    label. The classifier can only produce taxonomy labels (tie /
    close-contest rivals come from ``_score_types`` rows keyed by
    the keyword-rule labels; override rivals are the keyword winner
    — both subsets of ``CLAUSE_TYPES``), so a violation here is a
    classifier bug, not client input: the whole operation fails
    with a 500 and nothing persists, exactly like a failed span
    invariant. The database CHECK enforces the same list for
    writers that bypass this service. A rival equal to the primary
    label is NOT rejected here — the classifier never produces one,
    and forbidding it would invent semantics the taxonomy does not
    state.
    """
    for clause in clauses:
        rival = clause.secondary_candidate
        if rival is not None and rival not in CLAUSE_TYPES:
            raise ApiError(500, "INTERNAL_ERROR", "An unexpected error occurred.")


def segment_version(
    db: Session, user: CurrentUser, version_id: UUID
) -> tuple[object, list[Clause]]:
    """Segment a version and persist its clauses. Returns
    (version, clauses) in ordinal order.

    Raises 404 for a version the caller cannot see, 409 for a
    version that is not ``ready``/``partial``.
    """
    set_tenant_context(db, user.user_id)
    version = documents_repo.get_version(db, user.user_id, version_id)
    if version is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    if version.extraction_status not in SEGMENTABLE_STATUSES:
        raise ApiError(
            409,
            "CONFLICT",
            "Only a ready or partially extracted document version can be segmented.",
        )
    pages = documents_repo.list_pages(db, user.user_id, version_id, limit=100, offset=0)
    joined = join_pages(pages)
    segmented = _segment(pages)
    try:
        validate_spans(segmented, joined.text)
    except ValueError as exc:
        # An invariant of the pure segmenter broke: never store
        # unverifiable spans. This is an internal error, not a
        # client error, and the message carries no document text.
        raise ApiError(500, "INTERNAL_ERROR", "An unexpected error occurred.") from exc
    # X-03 Option A (M3-C-R1): a rival outside the taxonomy fails
    # the whole operation before the persist transaction starts —
    # nothing is stored, including the valid clauses.
    validate_secondary_candidates(segmented)

    try:
        # M3-B (workstream D, docs/m2/01 §7): lock the version row
        # for the whole transaction. The analysis service takes the
        # SAME lock, so segmentation and analysis serialize: whoever
        # holds the lock first completes, the other waits, then sees
        # the new state. The lock is taken before the previous-count
        # read and the DELETE, so no concurrent writer can change
        # the clause set between the read and the delete.
        db.execute(
            select(DocumentVersion).where(DocumentVersion.id == version.id).with_for_update()
        ).scalar_one()
        # M3-A (coordinator integration, workstream C's enrichment
        # proposal, docs/m3/04 §4): record what is being replaced
        # BEFORE the delete, so the audit event records the version
        # change, not just the new state. Content-free only.
        previous_versions = (
            db.execute(
                select(Clause.classifier_version).where(Clause.document_version_id == version.id)
            )
            .scalars()
            .all()
        )
        previous_clause_count = len(previous_versions)
        distinct_previous = sorted({v for v in previous_versions if v is not None})
        previous_classifier_version = distinct_previous[0] if len(distinct_previous) == 1 else None
        # One transaction: delete the previous segmentation (if any)
        # and insert the new rows. Parent ids are resolved in ordinal
        # order — a parent always precedes its children — so a flush
        # after each insert makes the parent id available.
        db.execute(delete(Clause).where(Clause.document_version_id == version.id))
        # M3-B (workstream D, docs/m3/04 §8): invalidate the version's
        # CURRENT findings in this same transaction, immediately after
        # the DELETE. The invalidation matches on document_version_id,
        # not on clause ids, so it works either before or after the
        # delete — after is chosen so the findings go stale at the
        # moment their clause rows disappear (their clause links null
        # out via ON DELETE SET NULL in the same statement). Every
        # re-segmentation stales every proposed finding, including a
        # byte-identical one (founder override of design §7.2). If
        # any later step fails, the rollback undoes the invalidation
        # too — findings, clauses, and both audit events stay as
        # they were. The count is captured here and recorded in the
        # audit event by the function itself; the service needs no
        # further use of it (the underscore prefix marks the binding
        # as intentionally unused beyond the capture).
        _invalidated_count = invalidate_findings_for_version(
            db,
            document_version_id=version.id,
            actor_user_id=user.user_id,
            organization_id=_organization_id(db, version.contract_id),
        )
        inserted: list[Clause] = []
        ordinal_to_id: dict[int, UUID] = {}
        for clause in segmented:
            if clause.parent_ordinal is not None and clause.parent_ordinal not in ordinal_to_id:
                # A parent reference outside this version's own clause
                # set: reject the whole operation, nothing persists.
                raise ApiError(422, "INVALID_PARENT_CLAUSE", INVALID_PARENT_MESSAGE)
            row = Clause(
                document_version_id=version.id,
                parent_clause_id=(
                    ordinal_to_id[clause.parent_ordinal]
                    if clause.parent_ordinal is not None
                    else None
                ),
                clause_number=clause.clause_number,
                heading=clause.heading,
                clause_type=clause.clause_type,
                text_content=clause.text_content,
                start_page=clause.start_page,
                end_page=clause.end_page,
                start_char=clause.start_char,
                end_char=clause.end_char,
                ordinal=clause.ordinal,
                classification_confidence=clause.classification_confidence,
                classifier_version=clause.classifier_version,
                # X-03 Option A (M3-C-R1): persist the classifier's
                # rival exactly as produced — None stays NULL, never
                # fabricated. Valid only under classifier_version.
                secondary_candidate=clause.secondary_candidate,
            )
            db.add(row)
            db.flush()
            ordinal_to_id[clause.ordinal] = row.id
            inserted.append(row)
        # Persistence-boundary check: every resolved parent must be a
        # clause row of THIS version (flushed rows are visible to this
        # lookup in the same transaction). A cross-version /
        # cross-contract / cross-tenant parent fails here and the
        # transaction rolls back — no partial persist.
        validate_parent_links(db, version.id, [row.parent_clause_id for row in inserted])
        audit_repo.record_event(
            db,
            organization_id=_organization_id(db, version.contract_id),
            event_type="clauses.segmented",
            actor_user_id=user.user_id,
            resource_type="document_version",
            resource_id=version.id,
            metadata={
                "document_version_id": str(version.id),
                "clause_count": len(inserted),
                "classifier_version": ACTIVE_CLASSIFIER_VERSION,
                "previous_clause_count": previous_clause_count,
                "previous_classifier_version": previous_classifier_version,
                "resegmentation": previous_clause_count > 0,
            },
        )
        db.commit()
    except ApiError:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise ApiError(500, "INTERNAL_ERROR", "An unexpected error occurred.") from exc
    return version, inserted


def _organization_id(db: Session, contract_id: UUID) -> UUID:
    """The organisation owning a contract (caller already authorized)."""
    from sqlalchemy import select

    from app.models.tables import Contract

    row = db.execute(
        select(Contract.organization_id).where(Contract.id == contract_id)
    ).scalar_one()
    return row

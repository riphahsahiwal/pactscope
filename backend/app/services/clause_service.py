"""Clause segmentation service (M2-A, docs/m2/01 §5).

Segments one document version: loads its page rows, runs the pure
``segmentation`` module over the version-level concatenated text,
validates every span, and persists the clauses — replacing any
previous segmentation of the same version in ONE transaction.

Idempotent re-segmentation: the same pages + the same pipeline
version (``m2a-rules-2``) always produce identical clause rows,
excluding ``id`` and ``created_at``. Re-segmenting deletes the old
rows and inserts the new ones in a single transaction, so a crash
mid-write rolls back and the version never holds a half-old,
half-new clause set.

Only ``ready`` / ``partial`` versions may be segmented (409
otherwise — the version has no usable extracted text yet). The
service never modifies the source document, its pages, or its
stored bytes. Audit event ``clauses.segmented`` carries
content-free metadata only (version id, clause count, classifier
version) — never clause text.
"""

from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.core.errors import ApiError
from app.database.tenant import set_tenant_context
from app.models.tables import Clause
from app.repositories import audit as audit_repo
from app.repositories import documents as documents_repo
from app.services.segmentation import (
    CLASSIFIER_VERSION,
    join_pages,
    segment_document,
    validate_spans,
)

SEGMENTABLE_STATUSES = ("ready", "partial")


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
    segmented = segment_document(pages)
    try:
        validate_spans(segmented, joined.text)
    except ValueError as exc:
        # An invariant of the pure segmenter broke: never store
        # unverifiable spans. This is an internal error, not a
        # client error, and the message carries no document text.
        raise ApiError(500, "INTERNAL_ERROR", "An unexpected error occurred.") from exc

    try:
        # One transaction: delete the previous segmentation (if any)
        # and insert the new rows. Parent ids are resolved in ordinal
        # order — a parent always precedes its children — so a flush
        # after each insert makes the parent id available.
        db.execute(delete(Clause).where(Clause.document_version_id == version.id))
        inserted: list[Clause] = []
        ordinal_to_id: dict[int, UUID] = {}
        for clause in segmented:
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
            )
            db.add(row)
            db.flush()
            ordinal_to_id[clause.ordinal] = row.id
            inserted.append(row)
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
                "classifier_version": CLASSIFIER_VERSION,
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

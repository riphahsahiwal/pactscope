"""Clause endpoints (M2-A, docs/m2/01 §6).

POST /documents/{version_id}/segment — segment a version (200;
409 unless the version is ``ready``/``partial``).
GET  /documents/{version_id}/clauses — paginated clauses, optional
``clause_type`` filter.
GET  /clauses/{clause_id} — one clause.

Every route requires authentication and a membership check; a
cross-tenant lookup returns 404 (never 403), so existence is not
disclosed. No frontend changes in this workstream.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.errors import ApiError
from app.database.session import get_db
from app.database.tenant import set_tenant_context
from app.repositories import clauses as clauses_repo
from app.repositories import documents as documents_repo
from app.schemas.clauses import ClauseListOut, ClauseOut, SegmentOut
from app.services import clause_service
from app.services.segmentation import ACTIVE_CLASSIFIER_VERSION, CLAUSE_TYPES

router = APIRouter()


def _clause_out(clause) -> ClauseOut:  # type: ignore[no-untyped-def]
    return ClauseOut(
        id=clause.id,
        document_version_id=clause.document_version_id,
        parent_clause_id=clause.parent_clause_id,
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
        # X-03 Option A (M3-C-R1): the persisted classifier rival
        # (read-only; NULL when the classifier produced none).
        secondary_candidate=clause.secondary_candidate,
        created_at=clause.created_at,
    )


@router.post("/documents/{version_id}/segment", response_model=SegmentOut)
def segment_document_version(
    version_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SegmentOut:
    """Segment a version (synchronous; deterministic and fast for
    the M1 size classes). 404 for another tenant's version, 409
    unless the version is ``ready``/``partial``."""
    _version, clauses = clause_service.segment_version(db, user, version_id)
    return SegmentOut(
        document_version_id=version_id,
        clause_count=len(clauses),
        # M2-C: report the version actually used to segment (the
        # service stores ACTIVE_CLASSIFIER_VERSION on every row).
        # CLASSIFIER_VERSION is the frozen m2a-rules-2 baseline and
        # must NOT be returned here — it would misreport the run.
        classifier_version=ACTIVE_CLASSIFIER_VERSION,
    )


@router.get("/documents/{version_id}/clauses", response_model=ClauseListOut)
def list_clauses(
    version_id: UUID,
    clause_type: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClauseListOut:
    """Clauses of a version in ordinal order (paginated; optional
    ``clause_type`` filter validated against the taxonomy)."""
    if clause_type is not None and clause_type not in CLAUSE_TYPES:
        raise ApiError(422, "VALIDATION_ERROR", "Unknown clause type.")
    set_tenant_context(db, user.user_id)
    version = documents_repo.get_version(db, user.user_id, version_id)
    if version is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    items = clauses_repo.list_clauses(
        db, user.user_id, version_id, clause_type=clause_type, limit=limit, offset=offset
    )
    total = clauses_repo.count_clauses(db, user.user_id, version_id, clause_type=clause_type)
    return ClauseListOut(items=[_clause_out(c) for c in items], total=total)


@router.get("/clauses/{clause_id}", response_model=ClauseOut)
def get_clause(
    clause_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClauseOut:
    """One clause with its exact source span (404 otherwise)."""
    set_tenant_context(db, user.user_id)
    clause = clauses_repo.get_clause(db, user.user_id, clause_id)
    if clause is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    return _clause_out(clause)

"""Segmentation-quality endpoint (M3-C workstream D, docs/m3/29).

GET /documents/{version_id}/segmentation-quality — the deterministic,
non-legal segmentation-quality diagnostic for one document version,
computed on read from the stored clauses + pages. No new table, no
migration, no persisted diagnostic rows.

Auth mirrors the clause endpoints exactly: authentication required;
a cross-tenant lookup returns 404 (never 403), so existence is not
disclosed. An unsegmented version returns 200 with band
``incomplete-signals`` (its structure could not be checked), not an
error — the clause list likewise returns 200 with zero items.
"""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.errors import ApiError
from app.database.session import get_db
from app.database.tenant import set_tenant_context
from app.repositories import clauses as clauses_repo
from app.repositories import documents as documents_repo
from app.schemas.segmentation_quality import (
    SegmentationQualityOut,
    SignalEvidenceOut,
    SignalFindingOut,
)
from app.services.segmentation import join_pages
from app.services.segmentation_quality import ClauseInput, diagnose

router = APIRouter()

#: Page/clause fetch page size for the read loops below.
_PAGE_SIZE = 100


@router.get(
    "/documents/{version_id}/segmentation-quality",
    response_model=SegmentationQualityOut,
)
def get_segmentation_quality(
    version_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SegmentationQualityOut:
    """The segmentation-quality diagnostic for a version (200; 401
    unauthenticated; 404 for another tenant's version)."""
    set_tenant_context(db, user.user_id)
    version = documents_repo.get_version(db, user.user_id, version_id)
    if version is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")

    pages: list = []
    offset = 0
    while True:
        batch = documents_repo.list_pages(
            db, user.user_id, version_id, limit=_PAGE_SIZE, offset=offset
        )
        pages.extend(batch)
        if len(batch) < _PAGE_SIZE:
            break
        offset += _PAGE_SIZE

    clauses: list = []
    offset = 0
    while True:
        clause_batch = clauses_repo.list_clauses(
            db, user.user_id, version_id, limit=_PAGE_SIZE, offset=offset
        )
        clauses.extend(clause_batch)
        if len(clause_batch) < _PAGE_SIZE:
            break
        offset += _PAGE_SIZE

    joined = join_pages(pages)
    classifier_version = clauses[0].classifier_version if clauses else None
    inputs = [
        ClauseInput(
            ordinal=clause.ordinal,
            clause_number=clause.clause_number,
            heading=clause.heading,
            clause_type=clause.clause_type,
            text_content=clause.text_content,
            start_char=clause.start_char,
            end_char=clause.end_char,
            start_page=clause.start_page,
            end_page=clause.end_page,
            classification_confidence=clause.classification_confidence,
        )
        for clause in clauses
    ]
    report = diagnose(joined.text, joined.page_starts, inputs, classifier_version)
    return SegmentationQualityOut(
        document_version_id=version_id,
        classifier_version=report.classifier_version,
        clause_count=report.clause_count,
        quality_band=report.quality_band,
        limitation_statement=report.limitation_statement,
        signals=[
            SignalFindingOut(
                signal=signal.signal,
                title=signal.title,
                detail=signal.detail,
                count=signal.count,
                evidence=[
                    SignalEvidenceOut(
                        clause_ordinal=ev.clause_ordinal,
                        page=ev.page,
                        start_char=ev.start_char,
                        detail=ev.detail,
                    )
                    for ev in signal.evidence
                ],
                note=signal.note,
            )
            for signal in report.signals
        ],
        heading_line_count=report.heading_line_count,
    )

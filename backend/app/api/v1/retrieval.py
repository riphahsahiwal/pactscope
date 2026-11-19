"""Retrieval endpoint (M3-A, docs/m3/05).

GET /documents/{version_id}/clauses/search — deterministic keyword
+ exact-text search over ONE document version's clauses (version
scope only; results never cross versions — docs/m3/05 §4).

Every route requires authentication and a membership check; a
cross-tenant lookup returns 404 (never 403), so existence is not
disclosed. Read-only: no write endpoints in this module.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, get_current_user
from app.database.session import get_db
from app.schemas.retrieval import RetrievalHitOut, RetrievalSearchOut
from app.services import retrieval as retrieval_service
from app.services.retrieval import NO_MATCH_MESSAGE

router = APIRouter()


def _hit_out(hit) -> RetrievalHitOut:  # type: ignore[no-untyped-def]
    return RetrievalHitOut(
        id=hit.clause_id,
        document_version_id=hit.document_version_id,
        clause_number=hit.clause_number,
        heading=hit.heading,
        clause_type=hit.clause_type,
        text_content=hit.text_content,
        start_page=hit.start_page,
        end_page=hit.end_page,
        start_char=hit.start_char,
        end_char=hit.end_char,
        ordinal=hit.ordinal,
        score=hit.score,
        match_kind=hit.match_kind,
        matched_terms=list(hit.matched_terms),
        match_start_char=hit.match_start_char,
        match_end_char=hit.match_end_char,
        snippet=hit.snippet,
    )


@router.get("/documents/{version_id}/clauses/search", response_model=RetrievalSearchOut)
def search_clauses(
    version_id: UUID,
    q: str = Query(...),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RetrievalSearchOut:
    """Ranked clause hits for a version (404 for another tenant's
    version; 422 for a blank query; empty list + plain statement
    when nothing matches)."""
    hits, total = retrieval_service.search_clauses(
        db, user, version_id, q, limit=limit, offset=offset
    )
    return RetrievalSearchOut(
        document_version_id=version_id,
        query=q,
        items=[_hit_out(hit) for hit in hits],
        total=total,
        message=NO_MATCH_MESSAGE if total == 0 else None,
    )

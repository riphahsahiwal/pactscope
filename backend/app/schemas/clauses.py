"""Pydantic schemas for clause resources (M2-A, docs/m2/01 §6).

Clause text IS returned here — unlike audit metadata, the clause
endpoints exist precisely so an authorized reviewer can read the
clauses of their own organisation's documents. Cross-tenant reads
return 404 and never leak another tenant's text.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ClauseOut(BaseModel):
    """One segmented clause, with its exact source span."""

    id: UUID
    document_version_id: UUID
    parent_clause_id: UUID | None = None
    clause_number: str | None = None
    heading: str | None = None
    clause_type: str
    text_content: str
    start_page: int
    end_page: int
    start_char: int
    end_char: int
    ordinal: int
    classification_confidence: str
    classifier_version: str
    # X-03 Option A (M3-C-R1, migration 010): the classifier's
    # runner-up taxonomy label for this clause, read-only. Bound to
    # ``classifier_version`` — a rival recorded under one version
    # means nothing under another version's rules. NULL means the
    # classifier produced no rival (or, on a pre-R1 row, that no
    # rival was recorded); it does NOT mean the classification was
    # proven unambiguous. Never client-supplied: no API input
    # accepts it, and it is a model artefact, not a finding.
    secondary_candidate: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ClauseListOut(BaseModel):
    """Paginated clauses of one document version, in ordinal order."""

    items: list[ClauseOut] = Field(default_factory=list)
    total: int = 0


class SegmentOut(BaseModel):
    """The result of segmenting one document version."""

    document_version_id: UUID
    clause_count: int
    classifier_version: str

"""Pydantic schemas for the segmentation-quality diagnostic (M3-C
workstream D, docs/m3/29).

The diagnostic is computed on read from stored clauses + pages; no
rows are persisted. Clause text is NOT returned here — only the
quality band, the per-signal findings, and their exact evidence
(clause ordinals, page numbers, offsets, short verbatim heading
lines). The limitation statement is plain language, never a legal
conclusion, and no completeness percentage exists anywhere in this
response (no denominator exists).
"""

from uuid import UUID

from pydantic import BaseModel, Field


class SignalEvidenceOut(BaseModel):
    """One piece of exact evidence for a signal finding."""

    clause_ordinal: int | None = None
    page: int | None = None
    start_char: int | None = None
    detail: str = ""


class SignalFindingOut(BaseModel):
    """One uncertainty signal (U1–U10) for a version."""

    signal: str
    title: str
    detail: str
    count: int = 0
    evidence: list[SignalEvidenceOut] = Field(default_factory=list)
    note: str | None = None


class SegmentationQualityOut(BaseModel):
    """The segmentation-quality diagnostic for one document version."""

    document_version_id: UUID
    classifier_version: str | None = None
    clause_count: int = 0
    quality_band: str
    limitation_statement: str
    signals: list[SignalFindingOut] = Field(default_factory=list)
    heading_line_count: int = 0

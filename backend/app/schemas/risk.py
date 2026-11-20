"""Pydantic schemas for risk resources (M3-B workstream C2,
docs/m3/07 §8.3, §10.4–§10.5, docs/m3/12).

Severity is shown to reviewers as ``review_priority`` —
"Review priority: <label>" — never as a bare risk score. The
raw ``severity`` label is carried alongside it for filtering
and diagnostics. Every findings view carries the disclaimer:
``disclaimer`` is the first line, always; ``disclaimer_full``
is the provisional §10.4 draft (both paragraphs), one click
away in the frontend — it is marked provisional
(``disclaimer_provisional``) until the D-10 reviewer confirms
it, and must never be presented as settled text.

No schema carries contract text except the finding's own
``explanation``/``title`` and its evidence spans' quoted text —
which an authorized reviewer of the owning organisation is
entitled to read (same rule as the clause endpoints).
"""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

#: API.md §9, verbatim — the first disclaimer line, shown on
#: every findings view.
DISCLAIMER_LINE = "Automated review suggestion; not legal advice."

#: Design §10.4 draft (PROVISIONAL, not approved): the first
#: paragraph plus the risk-specific second paragraph. Final
#: wording is for the D-10 reviewer to confirm and the founder
#: to approve before any report carries it.
DISCLAIMER_FULL = (
    "PactScope extracts and organises contract text. "
    "It does not provide legal advice. "
    "The risk candidates in this report are automated review prompts "
    "based on patterns in the contract text. They are not findings of "
    "illegality, invalidity, unenforceability, or non-compliance, and "
    "they do not assess whether any term is adequate, fair, or "
    "enforceable. Each candidate should be reviewed by a qualified "
    "person with the source text cited. "
    "PactScope does not replace legal advice."
)

#: The full disclaimer text above is a provisional draft.
DISCLAIMER_PROVISIONAL = True


def review_priority_label(severity: str) -> str:
    """The reviewer-facing severity form (design §10.5)."""
    return f"Review priority: {severity}"


class AnalyzeRequest(BaseModel):
    """Start (synchronously run) an analysis over a version."""

    document_version_id: UUID
    purpose: Literal["evaluation", "review"] = "evaluation"


class AnalysisRunOut(BaseModel):
    """One analysis run: status, configuration, summary counts.

    No contract text. ``summary`` is the run's
    ``model_manifest["summary"]``: candidates persisted /
    rejected-verification / abstentions, plus per-category
    counts. A failed run carries a content-free ``error_code``
    (``DATA_INTEGRITY`` for a halt, ``INTERNAL_ERROR`` otherwise).
    """

    id: UUID
    document_version_id: UUID
    contract_id: UUID
    status: str
    error_code: str | None = None
    rule_version: str
    classifier_version: str
    taxonomy_version: str
    rubric_version: str
    verifier_version: str
    run_purpose: str
    summary: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    completed_at: datetime | None = None


class EvidenceSpanOut(BaseModel):
    """One verified evidence span of a finding."""

    id: UUID
    clause_id: UUID | None = None
    document_version_id: UUID
    start_char: int
    end_char: int
    page_number: int
    end_page: int
    quoted_text: str
    verification_status: str
    verifier_version: str
    evidence_role: str | None = None


class RiskFindingOut(BaseModel):
    """One risk candidate (a review prompt, not a verdict)."""

    id: UUID
    analysis_run_id: UUID
    contract_id: UUID
    document_version_id: UUID
    primary_clause_id: UUID | None = None
    risk_category: str
    severity: str
    review_priority: str
    title: str
    explanation: str
    severity_rationale: str
    confidence: str
    source_method: str
    rule_id: str
    rule_version: str
    taxonomy_version: str
    rubric_version: str
    classifier_version: str
    review_status: str
    candidate_status: str
    invalidation_reason: str | None = None
    evidence_verification_status: str
    evidence: list[EvidenceSpanOut] = Field(default_factory=list)
    disclaimer: str = DISCLAIMER_LINE
    disclaimer_full: str = DISCLAIMER_FULL
    disclaimer_provisional: bool = DISCLAIMER_PROVISIONAL
    created_at: datetime


class RiskFindingListOut(BaseModel):
    """Paginated findings of one contract (current only, unless
    a stale/invalidated status is explicitly requested)."""

    items: list[RiskFindingOut] = Field(default_factory=list)
    total: int = 0
    disclaimer: str = DISCLAIMER_LINE
    disclaimer_full: str = DISCLAIMER_FULL
    disclaimer_provisional: bool = DISCLAIMER_PROVISIONAL


class RiskRuleOutcomeOut(BaseModel):
    """One content-free rule outcome (diagnostics, never text)."""

    id: UUID
    analysis_run_id: UUID
    document_version_id: UUID
    rule_id: str
    rule_version: str
    clause_id: UUID | None = None
    outcome: str
    finding_id: UUID | None = None
    candidate_category: str
    abstention_reason: str | None = None
    verification_failure_code: str | None = None
    created_at: datetime


class PerRuleOutcomeOut(BaseModel):
    """Per-rule outcome counts for one run."""

    rule_id: str
    candidates: int = 0
    abstentions: int = 0
    rejected_verification: int = 0


class RunOutcomesOut(BaseModel):
    """Run diagnostics: per-rule counts + per-category
    abstention rates (abstentions / all outcomes in the
    category — design §5.3, the denominator is outcomes, not
    clauses). Content-free."""

    run_id: UUID
    candidates: int = 0
    abstentions: int = 0
    rejected_verification: int = 0
    per_rule: list[PerRuleOutcomeOut] = Field(default_factory=list)
    per_category_abstention_rates: dict[str, float] = Field(default_factory=dict)

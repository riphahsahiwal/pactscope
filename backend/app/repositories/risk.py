"""Risk repository (M3-B workstream C2, docs/m3/10, docs/m3/12).

Thin persistence operations for analysis runs, risk findings,
evidence spans, finding-evidence joins, and rule outcomes. Used
only by ``app.services.analysis`` (and later by the read
endpoints). Every query is tenant-scoped the way
``repositories/clauses.py`` is: membership joins for reads, RLS
enforced in the database for writes. These functions never bypass
RLS and never commit — the service owns transaction boundaries
(one commit per candidate transaction, per design §6).

``set_tenant_context`` is called at the top of every function:
the tenant setting is transaction-local, so a commit by the
service clears it, and a repository call after a commit must
re-establish it before any RLS-protected statement runs.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database.tenant import set_tenant_context
from app.models.tables import (
    AnalysisRun,
    Contract,
    EvidenceSpan,
    FindingEvidence,
    OrganizationMember,
    RiskFinding,
    RiskRuleOutcome,
)


def _set_tenant(db: Session, user_id: UUID) -> None:
    """Re-establish the RLS tenant context for this transaction."""
    set_tenant_context(db, user_id)


def create_run(
    db: Session,
    user_id: UUID,
    *,
    contract_id: UUID,
    document_version_id: UUID,
    input_fingerprint: str,
    model_manifest: dict,
    status: str = "queued",
) -> AnalysisRun:
    """Insert one analysis run (no commit; the caller commits)."""
    _set_tenant(db, user_id)
    run = AnalysisRun(
        contract_id=contract_id,
        document_version_id=document_version_id,
        input_fingerprint=input_fingerprint,
        model_manifest=model_manifest,
        status=status,
    )
    db.add(run)
    return run


def get_run(db: Session, user_id: UUID, run_id: UUID) -> AnalysisRun | None:
    """One run the caller may see, or None (incl. other tenants')."""
    _set_tenant(db, user_id)
    stmt = (
        select(AnalysisRun)
        .join(Contract, Contract.id == AnalysisRun.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(AnalysisRun.id == run_id)
    )
    return db.execute(stmt).scalars().first()


def get_run_by_fingerprint(
    db: Session,
    user_id: UUID,
    *,
    document_version_id: UUID,
    input_fingerprint: str,
    status: str = "completed",
) -> AnalysisRun | None:
    """The run with this fingerprint in the given status, if any.

    Idempotency (design §6 / docs/m3/12 §4): only a COMPLETED run
    satisfies idempotency. A failed (or queued/running) run with
    the same fingerprint never blocks a retry — the partial unique
    index enforces the same rule in the database.
    """
    _set_tenant(db, user_id)
    stmt = (
        select(AnalysisRun)
        .join(Contract, Contract.id == AnalysisRun.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(AnalysisRun.document_version_id == document_version_id)
        .where(AnalysisRun.input_fingerprint == input_fingerprint)
        .where(AnalysisRun.status == status)
    )
    return db.execute(stmt).scalars().first()


def get_latest_completed_run(
    db: Session, user_id: UUID, *, document_version_id: UUID
) -> AnalysisRun | None:
    """The most recent COMPLETED run for a version, if any.

    Used by the P-03 check: a version whose stored ``sha256``
    differs from the one its last completed run recorded has
    changed under the pipeline, and the new run is refused with
    ``VERSION_CHANGED``.
    """
    _set_tenant(db, user_id)
    stmt = (
        select(AnalysisRun)
        .join(Contract, Contract.id == AnalysisRun.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(AnalysisRun.document_version_id == document_version_id)
        .where(AnalysisRun.status == "completed")
        .order_by(AnalysisRun.created_at.desc(), AnalysisRun.id.desc())
        .limit(1)
    )
    return db.execute(stmt).scalars().first()


def update_run_status(
    db: Session,
    user_id: UUID,
    run: AnalysisRun,
    *,
    status: str,
    error_code: str | None = None,
    completed_at: datetime | None = None,
    model_manifest: dict | None = None,
) -> None:
    """Move a run's status (no commit; the caller commits).

    Only ``status`` (+ ``completed_at`` / ``error_code`` /
    ``model_manifest`` when the caller passes them) is ever
    written here — the narrow ``analysis_runs_update`` RLS policy
    allows exactly queued → running → completed/failed/cancelled,
    and the service never updates any other column of a run row
    (docs/m3/10 §5 residual: the policy cannot compare OLD vs
    NEW column values, so the service is the only writer and it
    writes status + completion fields only).
    """
    _set_tenant(db, user_id)
    run.status = status
    if error_code is not None:
        run.error_code = error_code
    if completed_at is not None:
        run.completed_at = completed_at
    if model_manifest is not None:
        run.model_manifest = model_manifest
    db.add(run)


def create_finding(
    db: Session,
    user_id: UUID,
    *,
    analysis_run_id: UUID,
    contract_id: UUID,
    document_version_id: UUID,
    primary_clause_id: UUID | None,
    risk_category: str,
    severity: str,
    severity_rationale: str,
    title: str,
    explanation: str,
    suggested_review_question: str | None,
    confidence: str,
    source_method: str,
    rule_id: str,
    rule_version: str,
    taxonomy_version: str,
    rubric_version: str,
    classifier_version: str,
    review_status: str = "unreviewed",
    candidate_status: str = "proposed",
    invalidation_reason: str | None = None,
    evidence_verification_status: str = "verified",
) -> RiskFinding:
    """Insert one risk finding (no commit; the caller commits)."""
    _set_tenant(db, user_id)
    finding = RiskFinding(
        analysis_run_id=analysis_run_id,
        contract_id=contract_id,
        document_version_id=document_version_id,
        primary_clause_id=primary_clause_id,
        risk_category=risk_category,
        severity=severity,
        severity_rationale=severity_rationale,
        title=title,
        explanation=explanation,
        suggested_review_question=suggested_review_question,
        confidence=confidence,
        source_method=source_method,
        rule_id=rule_id,
        rule_version=rule_version,
        taxonomy_version=taxonomy_version,
        rubric_version=rubric_version,
        classifier_version=classifier_version,
        review_status=review_status,
        candidate_status=candidate_status,
        invalidation_reason=invalidation_reason,
        evidence_verification_status=evidence_verification_status,
    )
    db.add(finding)
    return finding


def create_evidence_span(
    db: Session,
    user_id: UUID,
    *,
    document_version_id: UUID,
    clause_id: UUID | None,
    page_number: int,
    end_page: int,
    start_char: int,
    end_char: int,
    quoted_text: str,
    source_kind: str = "clause_span",
    verification_status: str = "verified",
    verifier_version: str,
    verified_at: datetime | None = None,
    reconstruction_hash: str | None = None,
    rule_id: str | None = None,
) -> EvidenceSpan:
    """Insert one evidence span (no commit; the caller commits)."""
    _set_tenant(db, user_id)
    span = EvidenceSpan(
        document_version_id=document_version_id,
        clause_id=clause_id,
        page_number=page_number,
        end_page=end_page,
        start_char=start_char,
        end_char=end_char,
        quoted_text=quoted_text,
        source_kind=source_kind,
        verification_status=verification_status,
        verifier_version=verifier_version,
        verified_at=verified_at,
        reconstruction_hash=reconstruction_hash,
        rule_id=rule_id,
    )
    db.add(span)
    return span


def create_finding_evidence(
    db: Session,
    user_id: UUID,
    *,
    finding_id: UUID,
    evidence_span_id: UUID,
    evidence_role: str | None,
) -> FindingEvidence:
    """Insert one finding↔span join row (no commit)."""
    _set_tenant(db, user_id)
    join = FindingEvidence(
        finding_id=finding_id,
        evidence_span_id=evidence_span_id,
        evidence_role=evidence_role,
    )
    db.add(join)
    return join


def create_rule_outcome(
    db: Session,
    user_id: UUID,
    *,
    analysis_run_id: UUID,
    document_version_id: UUID,
    rule_id: str,
    rule_version: str,
    clause_id: UUID | None,
    outcome: str,
    finding_id: UUID | None,
    candidate_category: str,
    abstention_reason: str | None = None,
    verification_failure_code: str | None = None,
) -> RiskRuleOutcome:
    """Insert one content-free rule outcome (no commit)."""
    _set_tenant(db, user_id)
    row = RiskRuleOutcome(
        analysis_run_id=analysis_run_id,
        document_version_id=document_version_id,
        rule_id=rule_id,
        rule_version=rule_version,
        clause_id=clause_id,
        outcome=outcome,
        finding_id=finding_id,
        candidate_category=candidate_category,
        abstention_reason=abstention_reason,
        verification_failure_code=verification_failure_code,
    )
    db.add(row)
    return row


def list_findings_for_contract(
    db: Session,
    user_id: UUID,
    contract_id: UUID,
    *,
    severity: str | None = None,
    review_status: str | None = None,
    candidate_status: str | None = None,
    risk_category: str | None = None,
    rule_id: str | None = None,
    limit: int = 20,
    offset: int = 0,
    include_stale: bool = False,
) -> list[RiskFinding]:
    """Current findings of a contract, server-side filtered.

    By default (``include_stale=False``) findings whose
    ``candidate_status`` is ``stale`` or ``invalidated`` are
    excluded — the current-findings view. Passing an explicit
    ``candidate_status`` overrides the default and returns exactly
    that status (so ``candidate_status='stale'`` is the historical
    view, never the default). Deterministic order: severity rank
    is NOT imposed; rows come back in creation order (oldest
    first) so pagination is stable.
    """
    _set_tenant(db, user_id)
    stmt = (
        select(RiskFinding)
        .join(Contract, Contract.id == RiskFinding.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(RiskFinding.contract_id == contract_id)
    )
    if severity is not None:
        stmt = stmt.where(RiskFinding.severity == severity)
    if review_status is not None:
        stmt = stmt.where(RiskFinding.review_status == review_status)
    if risk_category is not None:
        stmt = stmt.where(RiskFinding.risk_category == risk_category)
    if rule_id is not None:
        stmt = stmt.where(RiskFinding.rule_id == rule_id)
    if candidate_status is not None:
        stmt = stmt.where(RiskFinding.candidate_status == candidate_status)
    elif not include_stale:
        stmt = stmt.where(RiskFinding.candidate_status.not_in(("stale", "invalidated")))
    stmt = stmt.order_by(RiskFinding.created_at.asc(), RiskFinding.id.asc())
    return list(db.execute(stmt.limit(limit).offset(offset)).scalars().all())


def count_findings_for_contract(
    db: Session,
    user_id: UUID,
    contract_id: UUID,
    *,
    severity: str | None = None,
    review_status: str | None = None,
    candidate_status: str | None = None,
    risk_category: str | None = None,
    rule_id: str | None = None,
    include_stale: bool = False,
) -> int:
    """How many findings a visible contract has (same filters)."""
    _set_tenant(db, user_id)
    stmt = (
        select(func.count())
        .select_from(RiskFinding)
        .join(Contract, Contract.id == RiskFinding.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(RiskFinding.contract_id == contract_id)
    )
    if severity is not None:
        stmt = stmt.where(RiskFinding.severity == severity)
    if review_status is not None:
        stmt = stmt.where(RiskFinding.review_status == review_status)
    if risk_category is not None:
        stmt = stmt.where(RiskFinding.risk_category == risk_category)
    if rule_id is not None:
        stmt = stmt.where(RiskFinding.rule_id == rule_id)
    if candidate_status is not None:
        stmt = stmt.where(RiskFinding.candidate_status == candidate_status)
    elif not include_stale:
        stmt = stmt.where(RiskFinding.candidate_status.not_in(("stale", "invalidated")))
    return int(db.execute(stmt).scalar_one())


def get_finding(db: Session, user_id: UUID, finding_id: UUID) -> RiskFinding | None:
    """One finding the caller may see, or None (incl. other tenants')."""
    _set_tenant(db, user_id)
    stmt = (
        select(RiskFinding)
        .join(Contract, Contract.id == RiskFinding.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(RiskFinding.id == finding_id)
    )
    return db.execute(stmt).scalars().first()


def list_spans_for_finding(
    db: Session, user_id: UUID, finding_id: UUID
) -> list[tuple[EvidenceSpan, str | None]]:
    """(span, evidence_role) for one finding, in span order.

    Ordered by (start_char, end_char, span id) — deterministic,
    and it keeps the primary (anchor) span first for the rules
    as implemented, whose first evidence span is the primary
    clause. The join rows are immutable, so no insertion-order
    column exists to sort by.
    """
    _set_tenant(db, user_id)
    stmt = (
        select(EvidenceSpan, FindingEvidence.evidence_role)
        .join(FindingEvidence, FindingEvidence.evidence_span_id == EvidenceSpan.id)
        .join(RiskFinding, RiskFinding.id == FindingEvidence.finding_id)
        .join(Contract, Contract.id == RiskFinding.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(FindingEvidence.finding_id == finding_id)
        .order_by(EvidenceSpan.start_char.asc(), EvidenceSpan.end_char.asc(), EvidenceSpan.id.asc())
    )
    return [(span, role) for span, role in db.execute(stmt).all()]


def list_outcomes_for_run(db: Session, user_id: UUID, run_id: UUID) -> list[RiskRuleOutcome]:
    """Every outcome row of a run, deterministically ordered."""
    _set_tenant(db, user_id)
    stmt = (
        select(RiskRuleOutcome)
        .join(AnalysisRun, AnalysisRun.id == RiskRuleOutcome.analysis_run_id)
        .join(Contract, Contract.id == AnalysisRun.contract_id)
        .join(
            OrganizationMember,
            OrganizationMember.organization_id == Contract.organization_id,
        )
        .where(OrganizationMember.user_id == user_id)
        .where(RiskRuleOutcome.analysis_run_id == run_id)
        .order_by(
            RiskRuleOutcome.rule_id.asc(),
            RiskRuleOutcome.outcome.asc(),
            RiskRuleOutcome.created_at.asc(),
            RiskRuleOutcome.id.asc(),
        )
    )
    return list(db.execute(stmt).scalars().all())


def delete_run_findings(db: Session, user_id: UUID, run_id: UUID) -> int:
    """Delete everything a FAILED run persisted, and nothing else.

    Removes the run's findings, their evidence spans (which have
    no run FK — they are found through ``finding_evidence``),
    their join rows (cascade from the finding delete), and their
    ``candidate`` outcome rows (cascade from the finding delete).
    ``abstained`` and ``rejected_verification`` outcome rows are
    KEPT: they are the diagnostics of the failed attempt. The
    caller commits. Returns the number of findings deleted.
    """
    _set_tenant(db, user_id)
    finding_ids = select(RiskFinding.id).where(RiskFinding.analysis_run_id == run_id)
    span_ids = select(FindingEvidence.evidence_span_id).where(
        FindingEvidence.finding_id.in_(finding_ids)
    )
    db.execute(delete(EvidenceSpan).where(EvidenceSpan.id.in_(span_ids)))
    ids = list(db.execute(finding_ids).scalars().all())
    db.execute(delete(RiskFinding).where(RiskFinding.analysis_run_id == run_id))
    # Defence in depth: any candidate outcome whose finding is
    # already gone (or was never linked) is removed too.
    db.execute(
        delete(RiskRuleOutcome).where(
            RiskRuleOutcome.analysis_run_id == run_id,
            RiskRuleOutcome.outcome == "candidate",
        )
    )
    return len(ids)

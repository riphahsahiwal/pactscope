"""Risk-analysis endpoints (M3-B workstream C2, docs/m3/07 §8.3,
docs/m3/12, docs/API.md §5/§8/§9).

POST /contracts/{contract_id}/analyze — run an analysis
  synchronously and return the completed run (200). DEVIATION
  from the design's 202 + background task, recorded in
  docs/m3/12 §6 and API.md §8: analysis is fast and CPU-trivial,
  synchronous execution is deterministically testable with no
  polling flakes, and the run lifecycle is still fully recorded
  as rows. A failed run is returned with status ``failed`` and a
  content-free ``error_code`` (the run resource carries the
  outcome); the caller retries with a fresh POST, which creates
  a new run. 404 for another tenant's contract/version; 409
  ``NOT_SEGMENTED``; 422 ``CLASSIFIER_VERSION_UNKNOWN`` /
  ``REVIEW_NOT_COMPLETE`` / ``VERSION_CHANGED``.
GET  /analysis-runs/{run_id} — run status/configuration +
  per-category outcome counts. 404 cross-tenant.
GET  /contracts/{contract_id}/findings — findings list,
  server-side filtering; by default excludes ``stale`` /
  ``invalidated`` (current findings only). 404 cross-tenant.
GET  /findings/{finding_id} — finding + evidence details.
  404 cross-tenant. Evidence entries carry
  ``verification_status: "verified"``.
GET  /analysis-runs/{run_id}/outcomes — run diagnostics:
  per-rule outcome counts + per-category abstention rates.
  Content-free. 404 cross-tenant.

No ``POST /findings/{finding_id}/decisions`` in M3-B
(founder §8: no approval/rejection decisions).

Every response that shows a severity shows it as
"Review priority: <label>" (``review_priority``). Every
findings view carries the disclaimer (first line always; the
full provisional draft is returned for the frontend's
one-click-away view).
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.errors import ApiError
from app.database.session import get_db
from app.database.tenant import set_tenant_context
from app.models.tables import AnalysisRun, Contract, RiskFinding
from app.repositories import contracts as contracts_repo
from app.repositories import risk as risk_repo
from app.schemas.risk import (
    AnalysisRunOut,
    AnalyzeRequest,
    EvidenceSpanOut,
    PerRuleOutcomeOut,
    RiskFindingListOut,
    RiskFindingOut,
    RunOutcomesOut,
    review_priority_label,
)
from app.services import analysis as analysis_service
from app.services.risk_rules import RULE_REGISTRY

router = APIRouter()

_SEVERITIES = ("informational", "low", "medium", "high", "critical", "unrated")
_REVIEW_STATUSES = ("unreviewed", "accepted", "rejected", "edited", "uncertain")
_CANDIDATE_STATUSES = ("proposed", "verified", "rejected", "uncertain", "stale", "invalidated")
_RISK_CATEGORIES = (
    "liability_cap",
    "indemnity_scope",
    "termination_rights",
    "auto_renewal",
    "payment_terms",
    "confidentiality_survival",
    "ip_ownership",
    "governing_law",
    "limitation_period",
    "change_of_control",
    "missing_provision",
)
_RULE_IDS = frozenset(definition.rule_id for definition in RULE_REGISTRY)


def _not_found() -> ApiError:
    return ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")


def _run_out(run: AnalysisRun) -> AnalysisRunOut:
    manifest = run.model_manifest or {}
    return AnalysisRunOut(
        id=run.id,
        document_version_id=run.document_version_id,
        contract_id=run.contract_id,
        status=run.status,
        error_code=run.error_code,
        rule_version=str(manifest.get("rule_version") or ""),
        classifier_version=str(manifest.get("classifier_version") or ""),
        taxonomy_version=str(manifest.get("taxonomy_version") or ""),
        rubric_version=str(manifest.get("rubric_version") or ""),
        verifier_version=str(manifest.get("verifier_version") or ""),
        run_purpose=str(manifest.get("run_purpose") or ""),
        summary=dict(manifest.get("summary") or {}),
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


def _finding_out(db: Session, user: CurrentUser, finding: RiskFinding) -> RiskFindingOut:
    spans = risk_repo.list_spans_for_finding(db, user.user_id, finding.id)
    return RiskFindingOut(
        id=finding.id,
        analysis_run_id=finding.analysis_run_id,
        contract_id=finding.contract_id,
        document_version_id=finding.document_version_id,
        primary_clause_id=finding.primary_clause_id,
        risk_category=finding.risk_category,
        severity=finding.severity,
        review_priority=review_priority_label(finding.severity),
        title=finding.title,
        explanation=finding.explanation,
        severity_rationale=finding.severity_rationale,
        confidence=finding.confidence,
        source_method=finding.source_method,
        rule_id=finding.rule_id,
        rule_version=finding.rule_version,
        taxonomy_version=finding.taxonomy_version,
        rubric_version=finding.rubric_version,
        classifier_version=finding.classifier_version,
        review_status=finding.review_status,
        candidate_status=finding.candidate_status,
        invalidation_reason=finding.invalidation_reason,
        evidence_verification_status=finding.evidence_verification_status,
        evidence=[
            EvidenceSpanOut(
                id=span.id,
                clause_id=span.clause_id,
                document_version_id=span.document_version_id,
                start_char=span.start_char,
                end_char=span.end_char,
                page_number=span.page_number,
                end_page=span.end_page,
                quoted_text=span.quoted_text,
                verification_status=span.verification_status,
                verifier_version=span.verifier_version,
                evidence_role=role,
            )
            for span, role in spans
        ],
        created_at=finding.created_at,
    )


def _require_contract(db: Session, user: CurrentUser, contract_id: UUID) -> Contract:
    set_tenant_context(db, user.user_id)
    contract = contracts_repo.get_contract(db, user.user_id, contract_id)
    if contract is None:
        raise _not_found()
    return contract


@router.post("/contracts/{contract_id}/analyze", response_model=AnalysisRunOut)
def analyze_contract(
    contract_id: UUID,
    body: AnalyzeRequest,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisRunOut:
    """Run an analysis synchronously; return the completed (or
    failed) run. 404 for another tenant's contract."""
    _require_contract(db, user, contract_id)
    run = analysis_service.run_analysis(
        db,
        user,
        contract_id=contract_id,
        document_version_id=body.document_version_id,
        purpose=body.purpose,
    )
    return _run_out(run)


@router.get("/analysis-runs/{run_id}", response_model=AnalysisRunOut)
def get_analysis_run(
    run_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisRunOut:
    """Run status/configuration + summary counts. 404 cross-tenant."""
    set_tenant_context(db, user.user_id)
    run = risk_repo.get_run(db, user.user_id, run_id)
    if run is None:
        raise _not_found()
    return _run_out(run)


@router.get("/contracts/{contract_id}/findings", response_model=RiskFindingListOut)
def list_findings(
    contract_id: UUID,
    severity: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    candidate_status: str | None = Query(default=None),
    risk_category: str | None = Query(default=None),
    rule_id: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RiskFindingListOut:
    """Findings of a contract, server-side filtered. By default
    excludes ``stale``/``invalidated``; pass an explicit
    ``candidate_status`` for the historical view. 404
    cross-tenant."""
    if severity is not None and severity not in _SEVERITIES:
        raise ApiError(422, "VALIDATION_ERROR", "Unknown severity.")
    if review_status is not None and review_status not in _REVIEW_STATUSES:
        raise ApiError(422, "VALIDATION_ERROR", "Unknown review status.")
    if candidate_status is not None and candidate_status not in _CANDIDATE_STATUSES:
        raise ApiError(422, "VALIDATION_ERROR", "Unknown candidate status.")
    if risk_category is not None and risk_category not in _RISK_CATEGORIES:
        raise ApiError(422, "VALIDATION_ERROR", "Unknown risk category.")
    if rule_id is not None and rule_id not in _RULE_IDS:
        raise ApiError(422, "VALIDATION_ERROR", "Unknown rule id.")
    _require_contract(db, user, contract_id)
    items = risk_repo.list_findings_for_contract(
        db,
        user.user_id,
        contract_id,
        severity=severity,
        review_status=review_status,
        candidate_status=candidate_status,
        risk_category=risk_category,
        rule_id=rule_id,
        limit=limit,
        offset=offset,
    )
    total = risk_repo.count_findings_for_contract(
        db,
        user.user_id,
        contract_id,
        severity=severity,
        review_status=review_status,
        candidate_status=candidate_status,
        risk_category=risk_category,
        rule_id=rule_id,
    )
    return RiskFindingListOut(
        items=[_finding_out(db, user, finding) for finding in items],
        total=total,
    )


@router.get("/findings/{finding_id}", response_model=RiskFindingOut)
def get_finding(
    finding_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RiskFindingOut:
    """One finding + evidence details. 404 cross-tenant."""
    set_tenant_context(db, user.user_id)
    finding = risk_repo.get_finding(db, user.user_id, finding_id)
    if finding is None:
        raise _not_found()
    return _finding_out(db, user, finding)


@router.get("/analysis-runs/{run_id}/outcomes", response_model=RunOutcomesOut)
def get_run_outcomes(
    run_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RunOutcomesOut:
    """Run diagnostics: per-rule outcome counts + per-category
    abstention rates. Content-free. 404 cross-tenant."""
    set_tenant_context(db, user.user_id)
    run = risk_repo.get_run(db, user.user_id, run_id)
    if run is None:
        raise _not_found()
    outcomes = risk_repo.list_outcomes_for_run(db, user.user_id, run_id)
    per_rule: dict[str, PerRuleOutcomeOut] = {}
    per_category: dict[str, dict[str, int]] = {}
    totals = {"candidates": 0, "abstentions": 0, "rejected_verification": 0}
    for outcome in outcomes:
        entry = per_rule.setdefault(outcome.rule_id, PerRuleOutcomeOut(rule_id=outcome.rule_id))
        cat = per_category.setdefault(
            outcome.candidate_category,
            {"candidates": 0, "abstentions": 0, "rejected_verification": 0},
        )
        if outcome.outcome == "candidate":
            entry.candidates += 1
            totals["candidates"] += 1
            cat["candidates"] += 1
        elif outcome.outcome == "abstained":
            entry.abstentions += 1
            totals["abstentions"] += 1
            cat["abstentions"] += 1
        elif outcome.outcome == "rejected_verification":
            entry.rejected_verification += 1
            totals["rejected_verification"] += 1
            cat["rejected_verification"] += 1
    rates = {
        category: (
            counts["abstentions"]
            / (counts["candidates"] + counts["abstentions"] + counts["rejected_verification"])
            if (counts["candidates"] + counts["abstentions"] + counts["rejected_verification"]) > 0
            else 0.0
        )
        for category, counts in per_category.items()
    }
    return RunOutcomesOut(
        run_id=run.id,
        candidates=totals["candidates"],
        abstentions=totals["abstentions"],
        rejected_verification=totals["rejected_verification"],
        per_rule=[per_rule[key] for key in sorted(per_rule)],
        per_category_abstention_rates=rates,
    )

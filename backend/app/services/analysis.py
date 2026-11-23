"""Analysis service (M3-B workstream C2, docs/m3/07 §3/§6, docs/m3/12).

Run orchestration + the transactional verify-before-persist gate.
Reads the C1 engine (``risk_rules``) and the M3-A verifier
(``evidence``) — neither is modified here.

Run flow (``run_analysis``), in order:

1. A dedicated connection takes ``SELECT ... FOR SHARE`` on the
   ``document_versions`` row plus a ``pg_advisory_xact_lock``
   on the version id, and HOLDS both for the whole run. The
   working session does the run's writes on its own connection, so
   per-candidate commits do not release the locks. FOR SHARE
   (not FOR UPDATE) is deliberate: the working session inserts
   FK rows to the version, whose FK check takes ``FOR KEY
   SHARE`` — compatible with FOR SHARE, conflicting with FOR
   UPDATE (a FOR UPDATE lock wedged the first live run
   forever; see ``_acquire_version_lock``). The advisory lock
   supplies the analysis-vs-analysis exclusion that FOR SHARE
   alone cannot (it is shareable). This is the lock protocol
   workstream D's ``segment_version`` shares: it takes FOR
   UPDATE, which conflicts with FOR SHARE, so analysis and
   re-segmentation serialise (docs/m3/12 §5; D landed
   2026-11-20). The gate's fresh reads remain as the fail-closed
   fallback if the lock were ever bypassed (stale clause ids
   reject as STALE).
2. Preconditions P-01–P-07 (after the lock): tenant (404),
   segmented (409 ``NOT_SEGMENTED``), classifier version recorded
   and known (422 ``CLASSIFIER_VERSION_UNKNOWN``), version hash
   unchanged since the last completed run (422
   ``VERSION_CHANGED``), taxonomy/rubric recorded (P-05),
   review purpose without a D-10 record refused (422
   ``REVIEW_NOT_COMPLETE``).
3. Idempotency: a COMPLETED run with the same input fingerprint
   is returned as-is (same run id, same candidate ids, no
   duplicates). A failed/queued/running run never satisfies it.
   The fingerprint covers the brief's five inputs PLUS a
   clause-set hash, so a re-segmentation (new clause ids) yields
   a new run instead of returning findings bound to deleted rows
   (docs/m3/12 §4).
4. The run row is created (``queued`` → ``running``, each step
   committed), the engine runs over the version's clause rows
   (loaded once, ordinal order), then each candidate passes the
   gate in its OWN transaction, in design §6.1 order.
5. Abstentions are recorded, the run completes with a summary
   in ``model_manifest["summary"]``, and a content-free
   ``risk.run_completed`` audit event commits with the status
   update.

Per-candidate gate (``gate_candidate``, separately callable so
tests can drive it directly): assemble whole-clause spans;
re-check exclusions X-01–X-10 against the CURRENT clause rows
(fresh reads — ``db.expire_all()`` first, because the session's
identity map would otherwise return stale rows); verify every
span with ``verify_evidence``; enforce the severity gate
(``critical`` needs >= 2 DISTINCT verified spans); persist the
finding + spans + joins + ``candidate`` outcome + a content-free
``risk.candidate_persisted`` audit event in one transaction. A
rejection persists NOTHING for the candidate — only a
``rejected_verification`` outcome row + a content-free
``risk.candidate_rejected`` audit event, in their own
transaction. The run continues with the remaining candidates.

Data-integrity halt (design §6.3): a clause row the run read
fails its own span invariant (X-05) or the page-text hash
changes mid-run → halt immediately, run ``failed`` with
``error_code = 'DATA_INTEGRITY'``, no findings from the
attempt left behind (see ``_fail_run``).

Failure rule (docs/m3/12 §7): on ANY unexpected exception the
in-flight candidate transaction is rolled back, this run's
already-persisted findings/spans/joins/``candidate`` outcomes
are deleted, the run is marked ``failed`` with a content-free
``error_code``, and the caller may retry cleanly (a new run).
``abstained`` / ``rejected_verification`` outcomes survive as
the diagnostics of the failed attempt. ``run_analysis`` RETURNS
the failed run (it does not raise for a recorded failure) so
the run resource itself carries the outcome; it raises only
for precondition refusals (no run exists yet) and when even
marking the run failed is impossible.

Audit durability (founder §3): an audit event is durable only
in the transaction that commits it — ``risk.candidate_persisted``
commits with its candidate transaction,
``risk.candidate_rejected`` commits in its own rejection
transaction, ``risk.run_completed`` / ``risk.run_failed`` commit
with the run-status update. No event is ever claimed durable
from a rolled-back transaction.

Determinism: same version + classifier version + rule version
→ byte-identical candidate set. The service adds no
nondeterminism: rule outcomes are sorted deterministically, and
no wall-clock value is persisted except ``created_at`` /
``completed_at`` / ``verified_at`` timestamps (metadata, not
content). No contract text is ever logged or written to an
audit event — logs and audit metadata carry ids, rule ids,
categories, severities, span counts, and reason codes only.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.core.errors import ApiError
from app.database.session import get_engine
from app.database.tenant import set_tenant_context
from app.models.tables import AnalysisRun, Clause
from app.repositories import audit as audit_repo
from app.repositories import clauses as clauses_repo
from app.repositories import contracts as contracts_repo
from app.repositories import documents as documents_repo
from app.repositories import risk as risk_repo
from app.services import evidence as evidence_svc
from app.services import risk_rules as risk_rules_module
from app.services.evidence import (
    VERIFIER_VERSION,
    VerificationResult,
    VerificationStatus,
    build_reference,
)
from app.services.risk_rules import (
    KNOWN_CLASSIFIER_VERSIONS,
    KNOWN_RULE_SET_VERSIONS,
    RUBRIC_VERSION,
    RULE_SET_VERSION,
    TAXONOMY_VERSION,
    RuleAbstention,
    RuleCandidate,
    RuleEvidence,
    evaluate_rules,
)
from app.services.segmentation import join_pages

log = logging.getLogger(__name__)

#: Page-load batch size (same as the evidence verifier's).
_PAGE_BATCH = 100

#: How long the version-row lock may wait before the run gives up.
_LOCK_TIMEOUT = "30s"

#: Clause confidences the findings table accepts (migration 009).
_KNOWN_CONFIDENCES = ("high", "medium", "low")

#: Clause types whose appearance as a rival makes the label
#: contested for X-03 (M3-C-R1, docs/m3/36) — the indemnity /
#: confidentiality / liability-cap triangle. Mirrors the engine's
#: ``_X03_CONTESTED_RIVALS`` exactly; the gate and the engine must
#: stay in agreement on every code.
_X03_CONTESTED_RIVALS = frozenset({"indemnity", "confidentiality", "liability_cap"})

#: Sub-clause listing markers, as the engine's X-07 check reads them.
_LISTING_MARKER_RE = re.compile(r"\(\s*[a-z]\s*\)")


class DataIntegrityHalt(Exception):
    """Internal signal: X-05 span-invariant failure or a mid-run
    page-text hash change. The run must fail with error code
    ``DATA_INTEGRITY``; it is never a candidate rejection."""


@dataclass(frozen=True)
class GateResult:
    """The outcome of gating one candidate."""

    outcome: str  # "persisted" | "rejected"
    finding_id: UUID | None
    failure_code: str | None
    span_count: int


def compute_clause_set_hash(clauses: list) -> str:
    """SHA-256 over the version's clause set, in ordinal order.

    One line per clause: id, ordinal, offsets, classifier version,
    and the SHA-256 of its stored text. Re-segmentation deletes
    and re-inserts every clause row with new ids, so the hash
    changes even when the pages and the classifier version do
    not — which is what makes a post-re-segmentation run a NEW
    run instead of an idempotent return of findings bound to
    deleted clause rows (design §7.2).
    """
    lines = []
    for clause in sorted(clauses, key=lambda c: (c.ordinal, str(c.id))):
        text_hash = hashlib.sha256((clause.text_content or "").encode("utf-8")).hexdigest()
        lines.append(
            "|".join(
                [
                    str(clause.id),
                    str(clause.ordinal),
                    str(clause.start_char),
                    str(clause.end_char),
                    str(clause.classifier_version or ""),
                    text_hash,
                ]
            )
        )
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def compute_input_fingerprint(
    *,
    document_version_id: UUID,
    document_sha256: str,
    page_text_hash: str,
    classifier_version: str,
    rule_version: str,
    clause_set_hash: str,
) -> str:
    """Deterministic fingerprint of a run's inputs (design §6).

    SHA-256 over the newline-joined inputs, in fixed order: the
    brief's five inputs (document version, version hash,
    page-text hash, classifier version, rule version) PLUS the
    clause-set hash. The sixth input is a deliberate extension
    (docs/m3/12 §4): without it, a re-segmentation — same pages,
    same classifier version, new clause ids — would produce the
    same fingerprint, and idempotency would return the old run's
    findings, whose clause links re-segmentation nulled out.
    Same inputs → same fingerprint → the same completed run is
    returned instead of re-running.
    """
    joined = "\n".join(
        [
            str(document_version_id),
            document_sha256,
            page_text_hash,
            classifier_version,
            rule_version,
            clause_set_hash,
        ]
    )
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def compute_page_text_hash(pages: list) -> str:
    """SHA-256 over the version-level joined page text."""
    return hashlib.sha256(join_pages(pages).text.encode("utf-8")).hexdigest()


def rule_module_hash() -> str:
    """SHA-256 of the ``risk_rules.py`` file bytes, read from disk
    at run start (design §8.1.6). The engine deliberately does not
    compute this itself; the run record owns it."""
    path = Path(risk_rules_module.__file__ or "")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_rule_version(run: AnalysisRun) -> str:
    """The rule-set version this run actually executes (D-11).

    Read from the run's own manifest, which
    :func:`_run_analysis_locked` writes from the selected version
    before evaluation starts — the same value passed to
    ``evaluate_rules``. Every finding/outcome this run persists
    carries this version, so the recorded version can never be
    the active default when another version was dispatched. A
    manifest without a version (only possible for a hand-built
    test run) falls back to the active version. This mirrors how
    ``classifier_version`` is already read from the manifest in
    :func:`_gate_candidate_inner`."""
    manifest = getattr(run, "model_manifest", None) or {}
    return str(manifest.get("rule_version") or RULE_SET_VERSION)


def _reset_tenant(db: Session, user_id: UUID) -> None:
    """Re-establish the RLS tenant context after a commit/rollback
    (the setting is transaction-local — a commit clears it)."""
    set_tenant_context(db, user_id)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _organization_id(db: Session, contract_id: UUID) -> UUID:
    """The organisation owning a contract (caller already authorized)."""
    from sqlalchemy import select

    from app.models.tables import Contract

    return db.execute(
        select(Contract.organization_id).where(Contract.id == contract_id)
    ).scalar_one()


def _load_all_clauses(db: Session, user_id: UUID, version_id: UUID) -> list[Clause]:
    """Every clause row of a version, in ordinal order (one load)."""
    count = clauses_repo.count_clauses(db, user_id, version_id)
    if count == 0:
        return []
    return clauses_repo.list_clauses(db, user_id, version_id, limit=count, offset=0)


def _load_all_pages(db: Session, user_id: UUID, version_id: UUID) -> list:
    """Every page row of a version, in page order (batched)."""
    pages: list = []
    offset = 0
    while True:
        batch = documents_repo.list_pages(db, user_id, version_id, limit=_PAGE_BATCH, offset=offset)
        pages.extend(batch)
        if len(batch) < _PAGE_BATCH:
            break
        offset += len(batch)
    return pages


def _dedup_evidence(spans: tuple[RuleEvidence, ...]) -> tuple[RuleEvidence, ...]:
    """Deduplicate evidence spans by (clause_id, start_char,
    end_char) — the same span cited twice counts as ONE (design
    §1.3 / A-05). First occurrence wins; order preserved."""
    seen: set[tuple[UUID, int, int]] = set()
    out: list[RuleEvidence] = []
    for span in spans:
        key = (span.clause_id, span.start_char, span.end_char)
        if key not in seen:
            seen.add(key)
            out.append(span)
    return tuple(out)


def _exclusion_reason(
    clause: Clause,
    category: str,
    children_ids: set[UUID],
    page_quality: dict[int, str | None],
) -> str | None:
    """Gate-time exclusion re-check (design §3.2, §4.6.1).

    This is the RULE layer's job, not the verifier's: the
    verifier is classification-independent (``label_endorsed``
    is always False) and cannot decide exclusions. The checks
    mirror the engine's ``_exclusion_reason`` exactly — same
    codes, same order — but run against the CURRENT clause rows
    (re-read at gate time), so a clause that became excluded
    between evaluation and verification rejects the candidate.

    - X-01: ``clause_type`` is ``other`` (or missing).
    - X-02: ``classification_confidence`` is ``low``.
    - X-03: ``medium`` confidence with a rival
      ``secondary_candidate`` naming one of the contested triangle
      labels (indemnity / confidentiality / liability_cap,
      M3-C-R1, docs/m3/36). The rival is read from the persisted
      ``clauses.secondary_candidate`` column (migration 010),
      bound to the row's ``classifier_version``. A rival naming
      any other label is a routine runner-up and does not exclude.
    - X-04: subsumed by X-01/X-02 (the segmenter marks an
      ambiguous region as one ``other``/low clause).
    - X-05: NOT an exclusion here — a row failing its own span
      invariant halts the run (``DataIntegrityHalt``), it does
      not reject one candidate.
    - X-06: a cross-clause rule's second clause is excluded —
      covered because this check runs over EVERY evidence span.
    - X-07: a parent clause whose text still carries sub-clause
      listing markers (operative content lives in the children).
    - X-08: not applicable at gate time (the engine already
      abstained on an unparseable number).
    - X-09: any page the span touches has failed/needs_ocr
      extraction, or its quality is unknown (no page row
      supplied for a touched page — fail closed).
    - X-10: registry-level dormancy (the engine never emits a
      dormant rule's candidate).
    """
    if (clause.clause_type or "other") == "other":
        return "A-01/X-01"
    confidence = clause.classification_confidence
    if confidence == "low":
        return "A-01/X-02"
    if confidence == "medium":
        rival = getattr(clause, "secondary_candidate", None)
        if rival in _X03_CONTESTED_RIVALS and rival != clause.clause_type:
            return "A-01/X-03"
    if clause.id in children_ids and re.search(_LISTING_MARKER_RE, clause.text_content or ""):
        return "A-01/X-07"
    start_page = clause.start_page
    end_page = clause.end_page
    if start_page is not None and end_page is not None:
        for page_number in range(start_page, end_page + 1):
            quality = page_quality.get(page_number)
            if quality in ("failed", "needs_ocr"):
                return "A-01/X-09"
            if quality is None:
                return "A-01/X-09"
    return None


def _reject_candidate(
    db: Session,
    user: CurrentUser,
    *,
    run: AnalysisRun,
    candidate: RuleCandidate,
    failure_code: str,
    span_count: int,
    clause_id: UUID | None,
    exclusion_reason: str | None = None,
) -> GateResult:
    """Record a candidate rejection: NO finding/span/join rows.

    Writes the ``rejected_verification`` outcome row + the
    content-free ``risk.candidate_rejected`` audit event. The
    caller commits them (they commit in the candidate's own
    transaction — the rejection record is durable precisely
    because nothing else was written for that candidate).
    """
    risk_repo.create_rule_outcome(
        db,
        user.user_id,
        analysis_run_id=run.id,
        document_version_id=run.document_version_id,
        rule_id=candidate.rule_id,
        rule_version=_run_rule_version(run),
        clause_id=clause_id,
        outcome="rejected_verification",
        finding_id=None,
        candidate_category=candidate.category,
        verification_failure_code=failure_code,
    )
    metadata: dict[str, object] = {
        "analysis_run_id": str(run.id),
        "rule_id": candidate.rule_id,
        "risk_category": candidate.category,
        "span_count": span_count,
        "failure_code": failure_code,
    }
    if exclusion_reason is not None:
        metadata["exclusion_reason"] = exclusion_reason
    audit_repo.record_event(
        db,
        organization_id=_organization_id(db, run.contract_id),
        event_type="risk.candidate_rejected",
        actor_user_id=user.user_id,
        resource_type="analysis_run",
        resource_id=run.id,
        metadata=metadata,
    )
    log.info(
        "candidate rejected run=%s rule=%s category=%s failure=%s spans=%d",
        run.id,
        candidate.rule_id,
        candidate.category,
        failure_code,
        span_count,
    )
    return GateResult(
        outcome="rejected",
        finding_id=None,
        failure_code=failure_code,
        span_count=span_count,
    )


def _gate_candidate_inner(
    db: Session,
    user: CurrentUser,
    *,
    run: AnalysisRun,
    candidate: RuleCandidate,
    joined_text: str,
    page_quality: dict[int, str | None],
    children_ids: set[UUID],
) -> GateResult:
    """One candidate through the gate (no commit; the caller owns
    the transaction). Steps in design §6.1 order, with the
    brief's binding additions: the exclusion re-check (step 2)
    and the severity gate (step 4) run on the CURRENT rows."""
    _reset_tenant(db, user.user_id)
    # Fresh reads: the session's identity map would otherwise
    # return the clause rows as loaded at run start, even if
    # re-segmentation (or a test) changed or deleted them since.
    db.expire_all()
    run_id = run.id
    contract_id = run.contract_id
    version_id = run.document_version_id
    classifier_version = str(run.model_manifest.get("classifier_version") or "")
    spans = _dedup_evidence(candidate.evidence)

    if not spans:
        # The engine never emits a zero-span active candidate;
        # a forged one fails closed here, it never persists.
        return _reject_candidate(
            db,
            user,
            run=run,
            candidate=candidate,
            failure_code="NO_EVIDENCE",
            span_count=0,
            clause_id=None,
        )

    # (1) Re-read the CURRENT clause rows for every span.
    current: dict[UUID, Clause] = {}
    for span in spans:
        row = clauses_repo.get_clause(db, user.user_id, span.clause_id)
        if row is None:
            # Deleted by re-segmentation, or outside the caller's
            # tenant boundary (RLS makes the two indistinguishable
            # by design) — the candidate cannot be verified.
            return _reject_candidate(
                db,
                user,
                run=run,
                candidate=candidate,
                failure_code="STALE",
                span_count=len(spans),
                clause_id=None,
            )
        current[span.clause_id] = row

    # Version + classifier binding of the current rows.
    for span in spans:
        row = current[span.clause_id]
        if row.document_version_id != version_id:
            return _reject_candidate(
                db,
                user,
                run=run,
                candidate=candidate,
                failure_code="WRONG_VERSION",
                span_count=len(spans),
                clause_id=row.id,
            )
        if (row.classifier_version or "") != classifier_version:
            return _reject_candidate(
                db,
                user,
                run=run,
                candidate=candidate,
                failure_code="STALE",
                span_count=len(spans),
                clause_id=row.id,
            )

    # (2a) The candidate's evidence must still match the stored
    # rows exactly. A candidate whose claimed span no longer
    # matches its clause row (forged reference, or a row edited
    # after evaluation) is rejected — the gate verifies the
    # candidate AS CLAIMED, it does not silently substitute the
    # row's current span.
    for span in spans:
        row = current[span.clause_id]
        if span.start_page is None or span.end_page is None:
            return _reject_candidate(
                db,
                user,
                run=run,
                candidate=candidate,
                failure_code="INVALID_OFFSET",
                span_count=len(spans),
                clause_id=row.id,
            )
        if (
            span.start_char != row.start_char
            or span.end_char != row.end_char
            or span.start_page != row.start_page
            or span.end_page != row.end_page
            or span.quoted_text != row.text_content
        ):
            return _reject_candidate(
                db,
                user,
                run=run,
                candidate=candidate,
                failure_code="TEXT_MISMATCH",
                span_count=len(spans),
                clause_id=row.id,
            )

    # (2b) X-05 data-integrity halt: a CURRENT row that fails its
    # own span invariant halts the whole run (design §6.3), it
    # does not merely reject this candidate. Checked only after
    # (2a) passes, so a candidate that merely disagrees with its
    # row is a rejection, while a row that disagrees with the
    # stored pages is a halt.
    for span in spans:
        row = current[span.clause_id]
        start = row.start_char or 0
        end = row.end_char or 0
        if row.text_content != joined_text[start:end]:
            raise DataIntegrityHalt(f"clause row fails its span invariant (run {run_id})")

    # (2c) Exclusion re-check against the current rows.
    for span in spans:
        row = current[span.clause_id]
        reason = _exclusion_reason(row, candidate.category, children_ids, page_quality)
        if reason is not None:
            return _reject_candidate(
                db,
                user,
                run=run,
                candidate=candidate,
                failure_code="CLAUSE_EXCLUDED",
                span_count=len(spans),
                clause_id=row.id,
                exclusion_reason=reason,
            )

    # The source confidence must be a value the findings table
    # accepts; a row with no recorded confidence cannot carry a
    # candidate (fail closed, visible in diagnostics).
    if candidate.source_confidence not in _KNOWN_CONFIDENCES:
        return _reject_candidate(
            db,
            user,
            run=run,
            candidate=candidate,
            failure_code="INVALID_CONFIDENCE",
            span_count=len(spans),
            clause_id=current[spans[0].clause_id].id,
        )

    # (3) Verify EVERY span with the M3-A verifier, built from
    # the current rows. Any failure rejects the WHOLE candidate.
    verified: list[tuple[RuleEvidence, VerificationResult]] = []
    for span in spans:
        row = current[span.clause_id]
        reference = build_reference(row, contract_id)
        result = evidence_svc.verify_evidence(db, user.user_id, reference)
        if result.status != VerificationStatus.OK:
            return _reject_candidate(
                db,
                user,
                run=run,
                candidate=candidate,
                failure_code=result.status.value,
                span_count=len(spans),
                clause_id=row.id,
            )
        verified.append((span, result))

    # (4) Severity gate: critical needs >= 2 DISTINCT verified
    # spans (dedup already applied — the same span listed twice
    # counts as ONE); any other severity needs >= 1.
    distinct = {(s.clause_id, s.start_char, s.end_char) for s in spans}
    if candidate.severity == "critical" and len(distinct) < 2:
        return _reject_candidate(
            db,
            user,
            run=run,
            candidate=candidate,
            failure_code="CRITICAL_SINGLE_SPAN",
            span_count=len(spans),
            clause_id=current[spans[0].clause_id].id,
        )

    # (5) Persist finding + spans + joins + candidate outcome,
    # (6) audit — all in this one transaction.
    primary = current[spans[0].clause_id]
    finding = risk_repo.create_finding(
        db,
        user.user_id,
        analysis_run_id=run_id,
        contract_id=contract_id,
        document_version_id=version_id,
        primary_clause_id=primary.id,
        risk_category=candidate.category,
        severity=candidate.severity,
        severity_rationale=candidate.severity_rationale,
        title=candidate.title,
        explanation=candidate.explanation,
        suggested_review_question=None,
        confidence=candidate.source_confidence,
        source_method="rule",
        rule_id=candidate.rule_id,
        rule_version=_run_rule_version(run),
        taxonomy_version=TAXONOMY_VERSION,
        rubric_version=RUBRIC_VERSION,
        classifier_version=classifier_version,
        review_status="unreviewed",
        candidate_status="proposed",
        invalidation_reason=None,
        evidence_verification_status="verified",
    )
    db.flush()
    for span, result in verified:
        row = current[span.clause_id]
        evidence_span = risk_repo.create_evidence_span(
            db,
            user.user_id,
            document_version_id=version_id,
            clause_id=row.id,
            page_number=int(span.start_page or 0),
            end_page=int(span.end_page or 0),
            start_char=span.start_char,
            end_char=span.end_char,
            quoted_text=span.quoted_text,
            source_kind="clause_span",
            verification_status="verified",
            verifier_version=VERIFIER_VERSION,
            verified_at=_utcnow(),
            reconstruction_hash=result.reconstructed_sha256,
            rule_id=candidate.rule_id,
        )
        db.flush()
        risk_repo.create_finding_evidence(
            db,
            user.user_id,
            finding_id=finding.id,
            evidence_span_id=evidence_span.id,
            evidence_role=span.role,
        )
    risk_repo.create_rule_outcome(
        db,
        user.user_id,
        analysis_run_id=run_id,
        document_version_id=version_id,
        rule_id=candidate.rule_id,
        rule_version=_run_rule_version(run),
        clause_id=primary.id,
        outcome="candidate",
        finding_id=finding.id,
        candidate_category=candidate.category,
    )
    audit_repo.record_event(
        db,
        organization_id=_organization_id(db, contract_id),
        event_type="risk.candidate_persisted",
        actor_user_id=user.user_id,
        resource_type="risk_finding",
        resource_id=finding.id,
        metadata={
            "analysis_run_id": str(run_id),
            "finding_id": str(finding.id),
            "rule_id": candidate.rule_id,
            "risk_category": candidate.category,
            "severity": candidate.severity,
            "span_count": len(spans),
        },
    )
    log.info(
        "candidate persisted run=%s rule=%s category=%s severity=%s spans=%d",
        run_id,
        candidate.rule_id,
        candidate.category,
        candidate.severity,
        len(spans),
    )
    return GateResult(
        outcome="persisted",
        finding_id=finding.id,
        failure_code=None,
        span_count=len(spans),
    )


def gate_candidate(
    db: Session,
    user: CurrentUser,
    *,
    run: AnalysisRun,
    candidate: RuleCandidate,
    joined_text: str,
    page_quality: dict[int, str | None],
    children_ids: set[UUID],
) -> GateResult:
    """Gate one candidate in its OWN transaction and commit it.

    A persisted candidate, a rejection record, or a
    ``DataIntegrityHalt`` (which rolls the transaction back and
    propagates to the run) — the caller never sees a half-written
    candidate. The tenant context is re-established after the
    commit/rollback, because the setting is transaction-local.
    """
    try:
        result = _gate_candidate_inner(
            db,
            user,
            run=run,
            candidate=candidate,
            joined_text=joined_text,
            page_quality=page_quality,
            children_ids=children_ids,
        )
        db.commit()
    except DataIntegrityHalt:
        db.rollback()
        _reset_tenant(db, user.user_id)
        raise
    except Exception:
        db.rollback()
        _reset_tenant(db, user.user_id)
        raise
    _reset_tenant(db, user.user_id)
    return result


def _record_rejection(
    db: Session,
    user: CurrentUser,
    *,
    run: AnalysisRun,
    candidate: RuleCandidate,
    failure_code: str,
) -> None:
    """Record a rejection for a candidate that never reached the
    gate (today: an engine duplicate) in its own transaction."""
    _reset_tenant(db, user.user_id)
    db.expire_all()
    clause_id: UUID | None = None
    if candidate.evidence:
        row = clauses_repo.get_clause(db, user.user_id, candidate.evidence[0].clause_id)
        clause_id = row.id if row is not None else None
    _reject_candidate(
        db,
        user,
        run=run,
        candidate=candidate,
        failure_code=failure_code,
        span_count=len(_dedup_evidence(candidate.evidence)),
        clause_id=clause_id,
    )
    db.commit()
    _reset_tenant(db, user.user_id)


def record_abstentions(
    db: Session,
    user: CurrentUser,
    *,
    run: AnalysisRun,
    abstentions: list[RuleAbstention],
) -> int:
    """Record every engine abstention as a content-free outcome
    row, in one transaction. Abstentions are recorded per rule
    per run, never folded into accuracy. Returns the count
    recorded. A clause id that no longer exists (re-segmentation
    committed mid-run) is stored as NULL rather than failing the
    insert on the foreign key."""
    _reset_tenant(db, user.user_id)
    db.expire_all()
    version_id = run.document_version_id
    existing_ids = {c.id for c in _load_all_clauses(db, user.user_id, version_id)}
    ordered = sorted(
        abstentions,
        key=lambda a: (a.rule_id, str(a.clause_id or ""), a.reason),
    )
    for abstention in ordered:
        clause_id = abstention.clause_id
        if clause_id is not None and clause_id not in existing_ids:
            clause_id = None
        risk_repo.create_rule_outcome(
            db,
            user.user_id,
            analysis_run_id=run.id,
            document_version_id=version_id,
            rule_id=abstention.rule_id,
            rule_version=_run_rule_version(run),
            clause_id=clause_id,
            outcome="abstained",
            finding_id=None,
            candidate_category=abstention.category,
            abstention_reason=abstention.reason,
        )
    db.commit()
    _reset_tenant(db, user.user_id)
    return len(ordered)


def _fail_run(
    db: Session,
    user: CurrentUser,
    *,
    run: AnalysisRun,
    manifest: dict,
    error_code: str,
    counts: dict,
) -> None:
    """Mark a run failed after rolling back the in-flight work.

    Deletes everything THIS run persisted (findings, spans,
    joins, ``candidate`` outcomes) so no verified finding is
    left behind by a failed attempt; ``abstained`` /
    ``rejected_verification`` outcomes survive as diagnostics.
    Writes the run's ``failed`` status + summary + a content-free
    ``risk.run_failed`` audit event in one transaction. Best
    effort: if even this fails, the caller raises 500 — the run
    row keeps its last committed status.
    """
    summary = _summary(counts, candidates_persisted=0)
    failed_manifest = dict(manifest)
    failed_manifest["summary"] = summary
    try:
        _reset_tenant(db, user.user_id)
        risk_repo.delete_run_findings(db, user.user_id, run.id)
        risk_repo.update_run_status(
            db,
            user.user_id,
            run,
            status="failed",
            error_code=error_code,
            completed_at=_utcnow(),
            model_manifest=failed_manifest,
        )
        audit_repo.record_event(
            db,
            organization_id=_organization_id(db, run.contract_id),
            event_type="risk.run_failed",
            actor_user_id=user.user_id,
            resource_type="analysis_run",
            resource_id=run.id,
            metadata={"analysis_run_id": str(run.id), "error_code": error_code},
        )
        db.commit()
    except Exception:
        db.rollback()
        log.exception("could not mark run failed run=%s", run.id)
    _reset_tenant(db, user.user_id)


def _summary(counts: dict, *, candidates_persisted: int) -> dict:
    """The run summary stored in ``model_manifest["summary"]``."""
    per_category: dict[str, dict[str, int]] = {}
    for category, cat_counts in sorted(counts.get("per_category", {}).items()):
        per_category[category] = {
            "candidates": int(cat_counts.get("candidates", 0)),
            "rejected_verification": int(cat_counts.get("rejected_verification", 0)),
            "abstentions": int(cat_counts.get("abstentions", 0)),
        }
    return {
        "candidates_persisted": int(candidates_persisted),
        "rejected_verification": int(counts.get("rejected", 0)),
        "abstentions": int(counts.get("abstentions", 0)),
        "per_category": per_category,
    }


def _new_counts() -> dict:
    return {"candidates": 0, "rejected": 0, "abstentions": 0, "per_category": {}}


#: Total-count field → per-category summary key.
_CATEGORY_FIELD = {
    "candidates": "candidates",
    "rejected": "rejected_verification",
    "abstentions": "abstentions",
}


def _tally_category(counts: dict, category: str, field: str) -> None:
    """Increment one category's counter for ``field``."""
    per_category = counts.setdefault("per_category", {})
    cat_counts = per_category.setdefault(
        category, {"candidates": 0, "rejected_verification": 0, "abstentions": 0}
    )
    key = _CATEGORY_FIELD[field]
    cat_counts[key] = int(cat_counts.get(key, 0)) + 1


def _tally(counts: dict, category: str, field: str) -> None:
    """Increment a total counter and its per-category counter."""
    counts[field] = int(counts.get(field, 0)) + 1
    _tally_category(counts, category, field)


def _acquire_version_lock(user_id: UUID, version_id: UUID) -> tuple[Connection, UUID]:
    """Open a dedicated connection holding the version lock for
    the whole run.

    Two locks on the same connection, for two different
    exclusions:

    * ``SELECT ... FOR SHARE`` on the ``document_versions``
      row — the lock workstream D's ``segment_version``
      shares (it takes ``FOR UPDATE``, which conflicts with
      ``FOR SHARE``), so analysis and re-segmentation
      serialise. It is FOR SHARE and NOT FOR UPDATE on
      purpose: the working session inserts rows that carry a
      foreign key to the version row (``analysis_runs``,
      ``risk_findings``, ``risk_rule_outcomes``), and every
      such insert takes a ``FOR KEY SHARE`` lock on the
      referenced row as part of its FK check. ``FOR KEY
      SHARE`` conflicts with ``FOR UPDATE`` — a lock
      connection holding ``FOR UPDATE`` wedges the working
      session's very first insert forever (proved live
      2026-11-20: the ``INSERT INTO analysis_runs`` waited
      on ``transactionid`` behind the idle lock holder, and
      the test-suite fixture TRUNCATE queued behind that).
      ``FOR SHARE`` is compatible with ``FOR KEY SHARE``
      and still conflicts with D's ``FOR UPDATE``, so
      serialisation survives without the self-deadlock.
    * ``pg_advisory_xact_lock(hashtext(version_id))`` —
      mutual exclusion between two concurrent analyses of
      the SAME version. ``FOR SHARE`` is shareable, so
      without it two analyses could both proceed and both
      persist the same candidates (the partial unique index
      only covers completed runs, so idempotency would
      break under concurrency). The advisory lock makes the
      second analysis wait until the first finishes, after
      which idempotency returns the first run. Advisory
      locks do not interact with FK checks. ``hashtext`` is
      a 32-bit hash: a collision across two unrelated
      versions only serialises them, never corrupts.

    The lock lives on its own connection precisely so the
    working session's per-candidate commits do not release
    it. Returns (connection, contract_id of the locked
    version). Raises 404 when the version is not visible to
    the caller (P-06 — a foreign version and a nonexistent
    one are indistinguishable by design), 409 when another
    operation already holds the lock past the timeout.
    """
    engine = get_engine()
    conn = engine.connect()
    try:
        conn.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": str(user_id)},
        )
        conn.execute(text(f"SET LOCAL lock_timeout = '{_LOCK_TIMEOUT}'"))
        row = conn.execute(
            text("SELECT id, contract_id FROM document_versions WHERE id = :id FOR SHARE"),
            {"id": str(version_id)},
        ).first()
        if row is None:
            raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:vid))"),
            {"vid": str(version_id)},
        )
        return conn, UUID(str(row.contract_id))
    except ApiError:
        conn.rollback()
        conn.close()
        raise
    except Exception as exc:
        conn.rollback()
        conn.close()
        if "lock timeout" in str(exc).lower():
            raise ApiError(
                409,
                "CONFLICT",
                "Another operation on this document version is in progress.",
            ) from exc
        raise ApiError(500, "INTERNAL_ERROR", "An unexpected error occurred.") from exc


def run_analysis(
    db: Session,
    user: CurrentUser,
    *,
    contract_id: UUID,
    document_version_id: UUID,
    purpose: str = "evaluation",
    d10_review_record: str | None = None,
    rule_set_version: str = RULE_SET_VERSION,
) -> AnalysisRun:
    """Run a synchronous deterministic risk analysis over one
    document version and return the run row (completed, failed,
    or the idempotent previously-completed run).

    ``rule_set_version`` selects the frozen rule implementation
    that executes (D-11): the active ``m3b-rules-4`` by default,
    or the historical ``m3b-rules-3`` for reproduction runs. The
    selected version is recorded in the run manifest and on every
    finding/outcome the run persists; an unknown version is
    refused (422) before any run row exists. The HTTP route does
    not accept a version — selection is a service/harness
    parameter only, never a public API input.

    Precondition refusals raise ``ApiError`` before any run row
    exists (404 cross-tenant, 409 ``NOT_SEGMENTED``, 422
    ``CLASSIFIER_VERSION_UNKNOWN`` / ``REVIEW_NOT_COMPLETE`` /
    ``VERSION_CHANGED``). A run that starts and then fails —
    data-integrity halt or unexpected exception — is RETURNED
    with status ``failed`` and a content-free ``error_code``;
    the caller retries cleanly with a new run.
    """
    if purpose not in ("evaluation", "review"):
        raise ApiError(422, "VALIDATION_ERROR", "Unknown run purpose.")
    lock_conn, _locked_contract_id = _acquire_version_lock(user.user_id, document_version_id)
    try:
        return _run_analysis_locked(
            db,
            user,
            contract_id=contract_id,
            document_version_id=document_version_id,
            purpose=purpose,
            d10_review_record=d10_review_record,
            rule_set_version=rule_set_version,
        )
    finally:
        lock_conn.rollback()
        lock_conn.close()


def _run_analysis_locked(
    db: Session,
    user: CurrentUser,
    *,
    contract_id: UUID,
    document_version_id: UUID,
    purpose: str,
    d10_review_record: str | None,
    rule_set_version: str = RULE_SET_VERSION,
) -> AnalysisRun:
    """The run body, executed while the version-row lock is held."""
    _reset_tenant(db, user.user_id)
    db.expire_all()
    # P-06: tenant authorisation, before any clause row is read.
    contract = contracts_repo.get_contract(db, user.user_id, contract_id)
    if contract is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    version = documents_repo.get_version(db, user.user_id, document_version_id)
    if version is None or version.contract_id != contract_id:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    # D-11: the requested rule-set version must be allowlisted.
    # Refused here (after the 404s, before any run row exists),
    # so an unknown version can never be recorded as a run of a
    # different version. ``evaluate_rules`` re-checks the same
    # allowlist and fails closed.
    if rule_set_version not in KNOWN_RULE_SET_VERSIONS:
        raise ApiError(
            422,
            "RULE_VERSION_UNKNOWN",
            "The requested rule-set version is not recognised.",
        )
    # P-07: a review-purpose run needs a recorded D-10 review.
    # D-10 is deferred with NO record in M3-B, so every review-
    # purpose run is refused; evaluation runs always proceed.
    if purpose == "review" and d10_review_record is None:
        raise ApiError(
            422,
            "REVIEW_NOT_COMPLETE",
            "A review-purpose run requires a recorded D-10 review; none exists.",
        )

    pages = _load_all_pages(db, user.user_id, document_version_id)
    joined = join_pages(pages)
    page_text_hash = hashlib.sha256(joined.text.encode("utf-8")).hexdigest()
    clauses = _load_all_clauses(db, user.user_id, document_version_id)

    # P-01: the version must be segmented.
    if not clauses:
        raise ApiError(409, "NOT_SEGMENTED", "The document version has not been segmented.")
    # P-02: every clause row carries a recorded classifier
    # version, exactly one distinct version across the rows, and
    # a version the engine knows. A NULL, mixed, or unknown
    # version cannot be attributed to a run.
    classifier_versions = {c.classifier_version for c in clauses}
    if len(classifier_versions) != 1 or None in classifier_versions:
        raise ApiError(
            422,
            "CLASSIFIER_VERSION_UNKNOWN",
            "The classifier version that produced the clauses is not recorded.",
        )
    classifier_version = str(next(iter(classifier_versions)))
    if classifier_version not in KNOWN_CLASSIFIER_VERSIONS:
        raise ApiError(
            422,
            "CLASSIFIER_VERSION_UNKNOWN",
            "The classifier version that produced the clauses is not recognised.",
        )
    # P-03: the version must be unchanged since its last completed
    # run. The version row's stored file hash is the only
    # segmentation-time reference that exists in M3-B (no column
    # stores the segmentation-time page-text hash — see
    # docs/m3/12 §3); a differing file hash means the version
    # changed under the pipeline. The page-text hash is recorded
    # here and re-checked mid-run (a change halts with
    # DATA_INTEGRITY, design §6.3).
    latest_completed = risk_repo.get_latest_completed_run(
        db, user.user_id, document_version_id=document_version_id
    )
    if latest_completed is not None:
        recorded_sha = str(latest_completed.model_manifest.get("document_sha256") or "")
        if recorded_sha and recorded_sha != version.sha256:
            raise ApiError(
                422,
                "VERSION_CHANGED",
                "The document version has changed since it was last analysed.",
            )
    # P-05: taxonomy v0.2 + rubric v0.1 are recorded in the
    # manifest (the engine enforces the same constants with its
    # A-07 check at evaluation time).
    manifest: dict = {
        "rule_version": rule_set_version,
        "rule_module_hash": rule_module_hash(),
        "classifier_version": classifier_version,
        "taxonomy_version": TAXONOMY_VERSION,
        "rubric_version": RUBRIC_VERSION,
        "verifier_version": VERIFIER_VERSION,
        "document_sha256": version.sha256,
        "page_text_hash": page_text_hash,
        "run_purpose": purpose,
        "d10_review_record": d10_review_record,
        "missing_provision_playbook": None,
        "missing_provision_reason": "no playbook chosen",
    }
    input_fingerprint = compute_input_fingerprint(
        document_version_id=document_version_id,
        document_sha256=version.sha256,
        page_text_hash=page_text_hash,
        classifier_version=classifier_version,
        rule_version=rule_set_version,
        clause_set_hash=compute_clause_set_hash(clauses),
    )

    # Idempotency: a COMPLETED run with the same fingerprint is
    # returned without re-running (same run id, same candidates).
    existing = risk_repo.get_run_by_fingerprint(
        db,
        user.user_id,
        document_version_id=document_version_id,
        input_fingerprint=input_fingerprint,
    )
    if existing is not None:
        log.info("idempotent run returned run=%s", existing.id)
        return existing

    run = risk_repo.create_run(
        db,
        user.user_id,
        contract_id=contract_id,
        document_version_id=document_version_id,
        input_fingerprint=input_fingerprint,
        model_manifest=manifest,
        status="queued",
    )
    db.commit()
    _reset_tenant(db, user.user_id)
    risk_repo.update_run_status(db, user.user_id, run, status="running")
    db.commit()
    _reset_tenant(db, user.user_id)
    log.info(
        "analysis run started run=%s version=%s classifier=%s",
        run.id,
        document_version_id,
        classifier_version,
    )

    counts = _new_counts()
    try:
        evaluation = evaluate_rules(
            clauses,
            pages,
            document_version_id=document_version_id,
            classifier_version=classifier_version,
            rule_set_version=rule_set_version,
        )
    except Exception:
        db.rollback()
        _reset_tenant(db, user.user_id)
        log.exception("engine failed run=%s", run.id)
        _fail_run(db, user, run=run, manifest=manifest, error_code="INTERNAL_ERROR", counts=counts)
        _refresh_failed_run(db, user, run)
        return run

    # Duplicate handling: the engine emits at most one candidate
    # per (rule_id, sorted evidence clause-id set) per run. A
    # duplicate is an engine bug — the gate drops it visibly
    # (a ``rejected_verification`` outcome with code
    # ``DUPLICATE_CANDIDATE``), never silently.
    seen_keys: set[tuple[str, tuple[str, ...]]] = set()
    deduped: list[RuleCandidate] = []
    duplicates: list[RuleCandidate] = []
    for candidate in evaluation.candidates:
        key = (
            candidate.rule_id,
            tuple(sorted(str(span.clause_id) for span in candidate.evidence)),
        )
        if key in seen_keys:
            duplicates.append(candidate)
        else:
            seen_keys.add(key)
            deduped.append(candidate)

    try:
        # Fresh pages snapshot for the gate: X-05 / X-09 run
        # against the CURRENT pages, and the page-text hash is
        # re-checked here — a change since run start halts.
        fresh_pages = _load_all_pages(db, user.user_id, document_version_id)
        fresh_joined = join_pages(fresh_pages)
        if hashlib.sha256(fresh_joined.text.encode("utf-8")).hexdigest() != page_text_hash:
            raise DataIntegrityHalt("page text changed mid-run")
        page_quality = {
            page.page_number: getattr(page, "extraction_quality", None) for page in fresh_pages
        }
        children_ids = {
            clause.parent_clause_id for clause in clauses if clause.parent_clause_id is not None
        }
        for candidate in deduped:
            result = gate_candidate(
                db,
                user,
                run=run,
                candidate=candidate,
                joined_text=fresh_joined.text,
                page_quality=page_quality,
                children_ids=children_ids,
            )
            if result.outcome == "persisted":
                _tally(counts, candidate.category, "candidates")
            else:
                _tally(counts, candidate.category, "rejected")
        for candidate in duplicates:
            _record_rejection(
                db, user, run=run, candidate=candidate, failure_code="DUPLICATE_CANDIDATE"
            )
            _tally(counts, candidate.category, "rejected")
        recorded = record_abstentions(db, user, run=run, abstentions=list(evaluation.abstentions))
        counts["abstentions"] = recorded
        for abstention in evaluation.abstentions:
            _tally_category(counts, abstention.category, "abstentions")
    except DataIntegrityHalt:
        db.rollback()
        _reset_tenant(db, user.user_id)
        log.warning("data-integrity halt run=%s", run.id)
        _fail_run(db, user, run=run, manifest=manifest, error_code="DATA_INTEGRITY", counts=counts)
        _refresh_failed_run(db, user, run)
        return run
    except Exception:
        db.rollback()
        _reset_tenant(db, user.user_id)
        log.exception("analysis run failed run=%s", run.id)
        _fail_run(db, user, run=run, manifest=manifest, error_code="INTERNAL_ERROR", counts=counts)
        _refresh_failed_run(db, user, run)
        return run

    # Complete the run: status + summary + audit commit together.
    completed_manifest = dict(manifest)
    completed_manifest["summary"] = _summary(counts, candidates_persisted=counts["candidates"])
    _reset_tenant(db, user.user_id)
    risk_repo.update_run_status(
        db,
        user.user_id,
        run,
        status="completed",
        completed_at=_utcnow(),
        model_manifest=completed_manifest,
    )
    audit_repo.record_event(
        db,
        organization_id=_organization_id(db, contract_id),
        event_type="risk.run_completed",
        actor_user_id=user.user_id,
        resource_type="analysis_run",
        resource_id=run.id,
        metadata={
            "analysis_run_id": str(run.id),
            "candidates_persisted": counts["candidates"],
            "rejected_verification": counts["rejected"],
            "abstentions": counts["abstentions"],
        },
    )
    db.commit()
    _reset_tenant(db, user.user_id)
    log.info(
        "analysis run completed run=%s candidates=%d rejected=%d abstentions=%d",
        run.id,
        counts["candidates"],
        counts["rejected"],
        counts["abstentions"],
    )
    return run


def _refresh_failed_run(db: Session, user: CurrentUser, run: AnalysisRun) -> None:
    """Refresh a failed run row after its status transaction, so
    the returned object carries the failed status (rollback
    expires ORM objects; the refresh needs the tenant set)."""
    _reset_tenant(db, user.user_id)
    db.refresh(run)

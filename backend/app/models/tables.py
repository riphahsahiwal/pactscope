"""SQLAlchemy models for the M0 foundation tables.

These models mirror migration 001 exactly (see
``backend/migrations/versions/001_foundation.py``). The migration is the
source of truth for the schema; models are the read/write mapping. Only
the six foundation tables exist in M0: clause, finding, graph, and
embedding tables arrive with the phases that need them.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    """Declarative base for all PactScope models."""


# Metadata-only mirror of the ``auth.users`` table (M1 fix).
#
# Several models declare ForeignKey("auth.users.id") on their
# created_by / user_id / actor_user_id columns, but auth.users is
# managed by the migrations (001 local stub; hosted Supabase owns
# it) and is NOT part of the ORM mapping. SQLAlchemy resolves FK
# targets from the MetaData when the UnitOfWork sorts tables for a
# flush, so any ORM commit touching those tables raised
# NoReferencedTableError — first hit by the M1 writes
# (create_contract, upload_document, run_extraction,
# reset_stale_processing), the first ORM writes in the codebase
# (the seed uses raw SQL and the M0 API only reads). This Table
# exists ONLY so the FKs resolve; it is never created by the ORM
# (nothing calls Base.metadata.create_all()) and never mapped or
# queried.
AuthUsers = Table(
    "users",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    schema="auth",
)


class Organization(Base):
    """A tenant organisation. All customer-owned records hang off one."""

    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now(), onupdate=func.now()
    )


class OrganizationMember(Base):
    """Membership of a user in an organisation, with a role."""

    __tablename__ = "organization_members"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id"),
        CheckConstraint(
            "role IN ('owner', 'admin', 'reviewer', 'viewer')",
            name="organization_members_role_check",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("auth.users.id"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class Contract(Base):
    """A commercial agreement under review, owned by one organisation."""

    __tablename__ = "contracts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'uploaded', 'processing', 'ready', 'failed', 'archived')",
            name="contracts_status_check",
        ),
        Index("ix_contracts_org_status", "organization_id", "status", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    contract_type: Mapped[str | None] = mapped_column(Text)
    counterparty_name: Mapped[str | None] = mapped_column(Text)
    governing_law: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="draft")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth.users.id")
    )
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column()


class DocumentVersion(Base):
    """One immutable uploaded version of a contract's source file."""

    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("contract_id", "version_number"),
        UniqueConstraint("storage_bucket", "storage_object_key"),
        CheckConstraint("file_size_bytes > 0", name="document_versions_size_check"),
        CheckConstraint(
            "extraction_status IN ('queued', 'processing', 'ready', 'partial', 'failed')",
            name="ck_document_versions_extraction_status",
        ),
        Index("ix_document_versions_contract", "contract_id", "version_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("contracts.id"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(nullable=False)
    original_filename: Mapped[str | None] = mapped_column(Text)
    storage_bucket: Mapped[str] = mapped_column(Text, nullable=False)
    storage_object_key: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(Text, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    page_count: Mapped[int | None] = mapped_column()
    extraction_status: Mapped[str | None] = mapped_column(Text)
    # M1 reproducibility record (migration 005): pipeline version,
    # parser name + version, duration, warning counts, and the short
    # error code on failure. Never document text, paths, or secrets.
    extraction_metadata: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth.users.id")
    )
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class DocumentPage(Base):
    """Page-aware extracted text for one page of a document version."""

    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_version_id", "page_number"),
        CheckConstraint("page_number > 0", name="document_pages_number_check"),
        CheckConstraint(
            "extraction_quality IN ('good', 'partial', 'empty', 'needs_ocr', 'failed')",
            name="ck_document_pages_extraction_quality",
        ),
        Index("ix_document_pages_version", "document_version_id", "page_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_versions.id"),
        nullable=False,
    )
    page_number: Mapped[int] = mapped_column(nullable=False)
    text_content: Mapped[str | None] = mapped_column(Text)
    extraction_quality: Mapped[str | None] = mapped_column(Text)
    # Attribute is `metadata_` because SQLAlchemy reserves `metadata` on
    # declarative classes; the column stays named `metadata`.
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB)


class Clause(Base):
    """One deterministic clause segment of a document version (M2-A,
    migration 007, docs/m2/01).

    ``text_content`` is exactly
    ``concatenated_text[start_char:end_char]`` where the concatenated
    text is the version's page rows joined in page order with a single
    ``"\\n"`` separator (``segmentation.join_pages``). ``parent_clause_id``
    links a nested sub-clause to its parent; top-level clauses have
    NULL. ``classification_confidence`` is a deterministic uncertainty
    score, never a probability (RULES.md §7). The migration is the
    source of truth for the schema; this model is the read/write
    mapping.
    """

    __tablename__ = "clauses"
    __table_args__ = (
        UniqueConstraint("document_version_id", "ordinal"),
        CheckConstraint("ordinal >= 0", name="ck_clauses_ordinal"),
        CheckConstraint("start_page > 0", name="ck_clauses_start_page"),
        CheckConstraint("end_page >= start_page", name="ck_clauses_end_page"),
        CheckConstraint("start_char >= 0", name="ck_clauses_start_char"),
        CheckConstraint("end_char > start_char", name="ck_clauses_end_char"),
        CheckConstraint(
            "clause_type IN ('definitions', 'confidentiality', 'term', 'termination', "
            "'renewal', 'payment', 'delivery', 'warranties', 'liability_cap', "
            "'indemnity', 'ip', 'governing_law', 'dispute_resolution', 'assignment', "
            "'force_majeure', 'data_protection', 'non_solicitation', 'notices', "
            "'entire_agreement', 'survival', 'other')",
            name="ck_clauses_clause_type",
        ),
        CheckConstraint(
            "classification_confidence IN ('high', 'medium', 'low')",
            name="ck_clauses_confidence",
        ),
        CheckConstraint(
            # X-03 Option A (M3-C-R1, migration 010): the classifier's
            # runner-up label, or NULL. Mirrors ck_clauses_clause_type
            # verbatim — a rival is a taxonomy label or NULL, nothing
            # else. NULL means "no rival recorded" (pre-R1 rows) or
            # "the classifier produced no rival" — never "proven
            # unambiguous". Valid only under the row's
            # classifier_version; no second version column exists.
            "secondary_candidate IN ('definitions', 'confidentiality', 'term', 'termination', "
            "'renewal', 'payment', 'delivery', 'warranties', 'liability_cap', "
            "'indemnity', 'ip', 'governing_law', 'dispute_resolution', 'assignment', "
            "'force_majeure', 'data_protection', 'non_solicitation', 'notices', "
            "'entire_agreement', 'survival', 'other')",
            name="ck_clauses_secondary_candidate",
        ),
        Index("ix_clauses_version_ordinal", "document_version_id", "ordinal"),
        Index("ix_clauses_version_type", "document_version_id", "clause_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_versions.id"),
        nullable=False,
    )
    parent_clause_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("clauses.id"),
    )
    clause_number: Mapped[str | None] = mapped_column(Text)
    heading: Mapped[str | None] = mapped_column(Text)
    clause_type: Mapped[str | None] = mapped_column(Text)
    text_content: Mapped[str] = mapped_column(Text, nullable=False)
    start_page: Mapped[int | None] = mapped_column()
    end_page: Mapped[int | None] = mapped_column()
    start_char: Mapped[int | None] = mapped_column()
    end_char: Mapped[int | None] = mapped_column()
    ordinal: Mapped[int] = mapped_column(nullable=False)
    classification_confidence: Mapped[str | None] = mapped_column(Text)
    classifier_version: Mapped[str | None] = mapped_column(Text)
    # X-03 Option A (M3-C-R1, migration 010): the classifier's
    # runner-up taxonomy label (tie / close contest / subject-test
    # override), or NULL. Set ONLY by the server-side persist path
    # from ``SegmentedClause.secondary_candidate`` — never from
    # client input, never fabricated. Valid only under this row's
    # ``classifier_version``; re-segmentation overwrites it (rows
    # are deleted and re-inserted). NULL on a pre-R1 row means "not
    # recorded", not "no rival existed".
    secondary_candidate: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class AuditEvent(Base):
    """An append-only audit record. Metadata never holds contract text,
    excerpts, secrets, tokens, or signed URLs."""

    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_org", "organization_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth.users.id")
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str | None] = mapped_column(Text)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


RISK_CATEGORIES = (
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


class AnalysisRun(Base):
    """One risk-analysis run over a document version (M3-B,
    migration 009, docs/m3/07 §8.1.6, docs/m3/10).

    Runs are immutable records: a re-run creates a new run. The
    service moves ``status`` queued → running → completed/failed/
    cancelled through the narrow ``analysis_runs_update`` RLS
    policy; no other column is ever updated. ``model_manifest``
    content (rule/classifier/taxonomy/rubric/verifier versions,
    document + page-text hashes, run purpose, D-10 record) is
    enforced by the service layer, not by a DB CHECK.
    ``input_fingerprint`` is the deterministic fingerprint of the
    run inputs; the partial unique index on
    ``(document_version_id, input_fingerprint) WHERE status =
    'completed'`` makes completed runs idempotent while letting a
    failed run be retried. The migration is the source of truth
    for the schema; this model is the read/write mapping.
    """

    __tablename__ = "analysis_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_analysis_runs_status",
        ),
        Index(
            "uq_analysis_runs_version_fingerprint",
            "document_version_id",
            "input_fingerprint",
            unique=True,
            postgresql_where="status = 'completed'",
        ),
        Index("ix_analysis_runs_version_created", "document_version_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("contracts.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, default="queued")
    error_code: Mapped[str | None] = mapped_column(Text)
    model_manifest: Mapped[dict] = mapped_column(JSONB, nullable=False)
    input_fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column()


class RiskFinding(Base):
    """One deterministic risk candidate (M3-B, migration 009,
    docs/m3/07 §8.1.1, docs/m3/10).

    A candidate is a review prompt, not a verdict. ``confidence``
    is DEFINED as the primary source clause's
    ``classification_confidence`` at run time — a deterministic
    uncertainty label, never a probability. ``candidate_status``
    is the lifecycle state (``proposed`` at persistence;
    ``verified``/``rejected``/``uncertain`` are unreachable in
    M3-B — no decisions API — and exist for forward compatibility
    with M5); ``review_status`` records the human decision and
    stays ``'unreviewed'`` in M3-B because ``review_decisions``
    is not created. ``invalidation_reason`` is set iff
    ``candidate_status = 'stale'``. A persisted candidate is
    always ``evidence_verification_status = 'verified'`` at
    persistence (failed ones are never stored, design §6). The
    clause link nulls out on re-segmentation (ON DELETE SET NULL)
    while the finding and its evidence spans are retained as stale
    history; deleting the document version cascades the finding
    (retention semantics for synthetic data). The migration is the
    source of truth for the schema; this model is the read/write
    mapping.
    """

    __tablename__ = "risk_findings"
    __table_args__ = (
        CheckConstraint(
            "risk_category IN ('liability_cap', 'indemnity_scope', "
            "'termination_rights', 'auto_renewal', 'payment_terms', "
            "'confidentiality_survival', 'ip_ownership', 'governing_law', "
            "'limitation_period', 'change_of_control', 'missing_provision')",
            name="ck_risk_findings_category",
        ),
        CheckConstraint(
            "severity IN ('informational', 'low', 'medium', 'high', 'critical', 'unrated')",
            name="ck_risk_findings_severity",
        ),
        CheckConstraint(
            "confidence IN ('high', 'medium', 'low')",
            name="ck_risk_findings_confidence",
        ),
        CheckConstraint(
            "review_status IN ('unreviewed', 'accepted', 'rejected', 'edited', 'uncertain')",
            name="ck_risk_findings_review_status",
        ),
        CheckConstraint(
            "candidate_status IN ('proposed', 'verified', 'rejected', 'uncertain', "
            "'stale', 'invalidated')",
            name="ck_risk_findings_candidate_status",
        ),
        CheckConstraint(
            "invalidation_reason IN ('RESEGMENTED', 'BOUNDARY_CHANGED', "
            "'CLASSIFIER_VERSION_CHANGED', 'CLAUSE_REMOVED', 'CLAUSE_RETYPE')",
            name="ck_risk_findings_invalidation_reason",
        ),
        CheckConstraint(
            "(candidate_status = 'stale') = (invalidation_reason IS NOT NULL)",
            name="ck_risk_findings_stale_reason",
        ),
        CheckConstraint(
            "evidence_verification_status IN ('verified', 'failed', 'needs_review')",
            name="ck_risk_findings_verification_status",
        ),
        Index("ix_risk_findings_run_severity", "analysis_run_id", "severity", "review_status"),
        Index("ix_risk_findings_contract_status", "contract_id", "candidate_status"),
        Index("ix_risk_findings_rule", "rule_id", "rule_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("contracts.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    primary_clause_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("clauses.id", ondelete="SET NULL"),
    )
    risk_category: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    severity_rationale: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_review_question: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[str] = mapped_column(Text, nullable=False)
    source_method: Mapped[str] = mapped_column(Text, nullable=False, default="rule")
    rule_id: Mapped[str] = mapped_column(Text, nullable=False)
    rule_version: Mapped[str] = mapped_column(Text, nullable=False)
    taxonomy_version: Mapped[str] = mapped_column(Text, nullable=False)
    rubric_version: Mapped[str] = mapped_column(Text, nullable=False)
    classifier_version: Mapped[str] = mapped_column(Text, nullable=False)
    review_status: Mapped[str] = mapped_column(Text, nullable=False, default="unreviewed")
    candidate_status: Mapped[str] = mapped_column(Text, nullable=False, default="proposed")
    invalidation_reason: Mapped[str | None] = mapped_column(Text)
    evidence_verification_status: Mapped[str] = mapped_column(
        Text, nullable=False, default="verified"
    )
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class EvidenceSpan(Base):
    """One verified evidence span for a candidate (M3-B, migration
    009, docs/m3/07 §8.1.2, docs/m3/10).

    The span is the whole clause span (``[start_char:end_char]``
    into the version-level concatenated text), never a sub-span
    the rule carves out. ``page_number``/``end_page`` name the
    pages holding the first and last characters; for DOCX both
    are 1. ``quoted_text`` must equal
    ``concatenated[start_char:end_char]`` exactly (verified by the
    evidence verifier before persistence, never by a DB CHECK).
    The clause link nulls out when the clause row is deleted by
    re-segmentation (ON DELETE SET NULL) — the span keeps its
    offsets + quoted text as the historical record. The migration
    is the source of truth for the schema; this model is the
    read/write mapping.
    """

    __tablename__ = "evidence_spans"
    __table_args__ = (
        CheckConstraint("page_number > 0", name="ck_evidence_spans_page_number"),
        CheckConstraint("end_page >= page_number", name="ck_evidence_spans_end_page"),
        CheckConstraint("start_char >= 0", name="ck_evidence_spans_start_char"),
        CheckConstraint("end_char > start_char", name="ck_evidence_spans_end_char"),
        CheckConstraint(
            "source_kind IN ('clause_span', 'extracted_text', 'reviewer_annotation')",
            name="ck_evidence_spans_source_kind",
        ),
        CheckConstraint(
            "verification_status IN ('verified', 'failed', 'needs_review')",
            name="ck_evidence_spans_verification_status",
        ),
        Index("ix_evidence_spans_version_clause", "document_version_id", "clause_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    clause_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("clauses.id", ondelete="SET NULL"),
    )
    page_number: Mapped[int] = mapped_column(nullable=False)
    end_page: Mapped[int] = mapped_column(nullable=False)
    start_char: Mapped[int] = mapped_column(nullable=False)
    end_char: Mapped[int] = mapped_column(nullable=False)
    quoted_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_kind: Mapped[str] = mapped_column(Text, nullable=False, default="clause_span")
    verification_status: Mapped[str] = mapped_column(Text, nullable=False)
    verifier_version: Mapped[str] = mapped_column(Text, nullable=False)
    verified_at: Mapped[datetime] = mapped_column(nullable=False)
    reconstruction_hash: Mapped[str | None] = mapped_column(String(64))
    rule_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class FindingEvidence(Base):
    """Join between a finding and one of its evidence spans (M3-B,
    migration 009, docs/m3/07 §8.1.3, docs/m3/10).

    Composite PK ``(finding_id, evidence_span_id)``.
    ``evidence_role`` is ``supporting_span`` (a clause span the
    rule read), ``combination_span`` (a span that only counts
    toward a ``critical`` combination), or ``absence`` (an absence
    candidate's inventory check — dormant in M3-B, no absence
    candidates are persisted). Join rows are immutable. The
    migration is the source of truth for the schema; this model is
    the read/write mapping.
    """

    __tablename__ = "finding_evidence"
    __table_args__ = (
        CheckConstraint(
            "evidence_role IN ('supporting_span', 'absence', 'combination_span')",
            name="ck_finding_evidence_role",
        ),
        Index("ix_finding_evidence_span", "evidence_span_id"),
    )

    finding_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("risk_findings.id", ondelete="CASCADE"),
        primary_key=True,
    )
    evidence_span_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evidence_spans.id", ondelete="CASCADE"),
        primary_key=True,
    )
    evidence_role: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())


class RiskRuleOutcome(Base):
    """One rule outcome — candidate, abstention, or rejected
    verification — for a run (M3-B, migration 009, docs/m3/07
    §8.1.5, docs/m3/10).

    Content-free by construction: no contract text in any column.
    ``finding_id`` is set iff ``outcome = 'candidate'``;
    ``abstention_reason`` (an A-01…A-08 code plus a sub-code,
    e.g. ``A-01/X-02``) is set iff ``outcome = 'abstained'``;
    ``verification_failure_code`` is set iff ``outcome =
    'rejected_verification'``. Outcome rows are immutable run
    records. The migration is the source of truth for the schema;
    this model is the read/write mapping.
    """

    __tablename__ = "risk_rule_outcomes"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('candidate', 'abstained', 'rejected_verification')",
            name="ck_risk_rule_outcomes_outcome",
        ),
        CheckConstraint(
            "(outcome = 'abstained') = (abstention_reason IS NOT NULL)",
            name="ck_risk_rule_outcomes_abstention",
        ),
        CheckConstraint(
            "(outcome = 'candidate') = (finding_id IS NOT NULL)",
            name="ck_risk_rule_outcomes_finding",
        ),
        CheckConstraint(
            "(outcome = 'rejected_verification') = (verification_failure_code IS NOT NULL)",
            name="ck_risk_rule_outcomes_failure_code",
        ),
        Index("ix_risk_rule_outcomes_run_rule", "analysis_run_id", "rule_id"),
        Index("ix_risk_rule_outcomes_run_outcome", "analysis_run_id", "outcome"),
        Index("ix_risk_rule_outcomes_version_rule", "document_version_id", "rule_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    rule_id: Mapped[str] = mapped_column(Text, nullable=False)
    rule_version: Mapped[str] = mapped_column(Text, nullable=False)
    clause_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("clauses.id", ondelete="SET NULL"),
    )
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    finding_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("risk_findings.id", ondelete="CASCADE"),
    )
    candidate_category: Mapped[str] = mapped_column(Text, nullable=False)
    abstention_reason: Mapped[str | None] = mapped_column(Text)
    verification_failure_code: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())

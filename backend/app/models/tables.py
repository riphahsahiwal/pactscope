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

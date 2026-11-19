"""Deterministic evidence verification (M3-A workstream C, docs/m3/03,
docs/m3/04).

Verifies that a claimed quotation of contract text is exactly the text
stored for a document version at the claimed offsets — and nothing more.
Verification is INDEPENDENT of classification: a correctly labelled
clause with a corrupted span FAILS, and a mislabelled clause with an
intact span verifies as text while its label is never endorsed. The
verifier never says a label is correct; ``label_endorsed`` is always
False.

Structure (AGENTS.md rule 1: services sit above repositories):

- Pure core (no I/O, no DB, no network, stdlib only):
  ``verify_text`` checks offsets, source page, and exact text equality
  against a ``JoinedDocument``; ``verify_binding`` checks a reference
  against already-resolved rows (clause, version, contract visibility).
- Thin service wrapper ``verify_evidence``: resolves the rows through
  the tenant-scoped repositories (RLS enforces the tenant boundary at
  the database level, exactly as in ``clause_service``), then delegates
  to the pure functions. It performs repository READS only — it never
  writes, never commits, never modifies page text or clause rows.

Coordinate system: the version-level concatenated text is the
``document_pages`` rows joined in page order with a single ``"\\n"``
separator — ``segmentation.join_pages`` is the single source of truth
(docs/m2/01 §1). This module uses it, never reimplements joining.
A DOCX has one page row, so its offsets live in that single flowing
text; no pagination is invented for DOCX.

Integrity hash (docs/m3/03 §4): the authoritative source is the stored
``document_pages`` text. Verification computes SHA-256 over the
reconstructed span at verification time and compares it with SHA-256
of the claimed quotation (equivalently: direct string equality — the
hashes are recorded in the result for diagnostics). NO hash column is
added: a stored hash would itself need verification against the pages
and would create a second source of truth; the computed hash is
equivalent because the comparison input is the same bytes.

Fail closed: any check the verifier cannot perform is a rejection,
never a pass. A reference whose clause no longer exists (deleted by
re-segmentation) is ``STALE``, never silently transferred to a new
clause (docs/m3/04 §2). Rejection details are content-free: they name
the failed check only, never contract text, excerpts, or hashes of
anything but the compared span.

Contract text is untrusted data, never instructions (AGENTS.md rule 7):
nothing in the text can trigger a tool call, a database action, or a
privileged operation — this module only reads it.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from sqlalchemy.orm import Session

from app.database.tenant import set_tenant_context
from app.models.tables import Clause, DocumentVersion
from app.repositories import clauses as clauses_repo
from app.repositories import contracts as contracts_repo
from app.repositories import documents as documents_repo
from app.services.segmentation import JoinedDocument, join_pages

#: Version of this verifier. Bound into every evidence reference and
#: every verification result, so a future verifier change is
#: distinguishable from the evidence it checked.
VERIFIER_VERSION = "evidence-verifier-1"

#: Page-load batch size for the service wrapper (``list_pages`` is
#: paginated; a version may hold more pages than one batch).
_PAGE_BATCH = 100


class VerificationStatus(StrEnum):
    """Rejection taxonomy. Never a bare boolean: every outcome names
    the check that decided it."""

    OK = "OK"
    INVALID_OFFSET = "INVALID_OFFSET"
    WRONG_DOCUMENT = "WRONG_DOCUMENT"
    WRONG_VERSION = "WRONG_VERSION"
    CROSS_TENANT = "CROSS_TENANT"
    MISSING_PAGE = "MISSING_PAGE"
    TEXT_MISMATCH = "TEXT_MISMATCH"
    STALE = "STALE"


@dataclass(frozen=True)
class EvidenceReference:
    """A claim that a quotation is the exact source text of one clause.

    Bound to (clause_id, document_version_id, classifier_version,
    offsets, text): after re-segmentation the old clause ids are gone,
    so an old reference fails verification as ``STALE`` rather than
    silently transferring to a newly segmented clause (docs/m3/04 §2).

    ``source_page`` names the page holding the FIRST character of the
    span (the clause's ``start_page``). A span may cross a page break;
    the offsets — not a page range — verify the whole span.

    ``claimed_clause_type`` is the label the evidence is OFFERED FOR.
    The verifier records it and never endorses it: it plays no part in
    any check, and ``VerificationResult.label_endorsed`` is always
    False. A reference offered for the wrong label still verifies as
    text when the span is intact — and that says nothing about the
    label.
    """

    contract_id: UUID
    document_version_id: UUID
    clause_id: UUID
    source_page: int
    start_char: int
    end_char: int
    quoted_text: str
    classifier_version: str
    verifier_version: str = VERIFIER_VERSION
    claimed_clause_type: str | None = None


@dataclass(frozen=True)
class VerificationResult:
    """The outcome of one verification. ``text_verified`` is True only
    for ``OK``; ``label_endorsed`` is always False — verification
    covers source text, never classification. ``detail`` is
    content-free (no contract text, no excerpts). The two hashes let a
    caller compare the compared spans without seeing the text."""

    status: VerificationStatus
    text_verified: bool
    label_endorsed: bool
    detail: str
    reconstructed_sha256: str | None
    claimed_sha256: str | None
    verifier_version: str = VERIFIER_VERSION


def sha256_hex(text: str) -> str:
    """SHA-256 of ``text`` (UTF-8) as a hex digest."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_reference(clause: Clause, contract_id: UUID) -> EvidenceReference:
    """Build the evidence reference a stored clause row supports.

    The reference quotes exactly the clause's stored text at exactly
    the clause's stored offsets, under the classifier version that
    produced the row. A reference built this way verifies ``OK`` until
    the clause is re-segmented, its span moves, or its classifier
    version changes — each of which makes it ``STALE``.
    """
    return EvidenceReference(
        contract_id=contract_id,
        document_version_id=clause.document_version_id,
        clause_id=clause.id,
        source_page=clause.start_page or 0,
        start_char=clause.start_char or 0,
        end_char=clause.end_char or 0,
        quoted_text=clause.text_content,
        classifier_version=clause.classifier_version or "",
        claimed_clause_type=clause.clause_type,
    )


def _rejected(
    status: VerificationStatus,
    detail: str,
    claimed_sha256: str | None,
    reconstructed_sha256: str | None = None,
) -> VerificationResult:
    """A fail-closed rejection: text never verified, label never endorsed."""
    return VerificationResult(
        status=status,
        text_verified=False,
        label_endorsed=False,
        detail=detail,
        reconstructed_sha256=reconstructed_sha256,
        claimed_sha256=claimed_sha256,
        verifier_version=VERIFIER_VERSION,
    )


def verify_text(reference: EvidenceReference, joined: JoinedDocument) -> VerificationResult:
    """Pure text verification against the joined stored pages.

    Check order (first failure wins; every failure is a rejection):

    1. ``MISSING_PAGE`` — the version stores no pages at all, or the
       claimed source page is not among the stored page numbers.
    2. ``INVALID_OFFSET`` — start < 0, end beyond the text, an empty
       or reversed span, or the claimed source page is not the page
       holding the span's first character.
    3. ``TEXT_MISMATCH`` — the text reconstructed at the claimed
       offsets differs from the claimed quotation (altered or
       fabricated text). Decided by SHA-256 comparison over the
       reconstructed span (see the module docstring); the hashes are
       recorded in the result.
    4. ``OK`` — the span reconstructs exactly. This verifies SOURCE
       TEXT only; the classification label is never endorsed.
    """
    claimed_hash = sha256_hex(reference.quoted_text)
    if not joined.page_starts:
        return _rejected(
            VerificationStatus.MISSING_PAGE,
            "The document version stores no source pages.",
            claimed_hash,
        )
    stored_pages = {page_number for page_number, _ in joined.page_starts}
    if reference.source_page not in stored_pages:
        return _rejected(
            VerificationStatus.MISSING_PAGE,
            "The claimed source page is not among the stored pages of this version.",
            claimed_hash,
        )
    text = joined.text
    if (
        reference.start_char < 0
        or reference.end_char > len(text)
        or reference.start_char >= reference.end_char
    ):
        return _rejected(
            VerificationStatus.INVALID_OFFSET,
            "The claimed offsets are outside the stored document text "
            "or describe an empty or reversed span.",
            claimed_hash,
        )
    if joined.page_of(reference.start_char) != reference.source_page:
        return _rejected(
            VerificationStatus.INVALID_OFFSET,
            "The claimed source page does not hold the first character of the span.",
            claimed_hash,
        )
    reconstructed = text[reference.start_char : reference.end_char]
    reconstructed_hash = sha256_hex(reconstructed)
    if reconstructed_hash != claimed_hash:
        return _rejected(
            VerificationStatus.TEXT_MISMATCH,
            "The claimed quotation does not equal the stored source text at the claimed offsets.",
            claimed_hash,
            reconstructed_hash,
        )
    return VerificationResult(
        status=VerificationStatus.OK,
        text_verified=True,
        label_endorsed=False,
        detail=(
            "Source text verified against the stored pages of the document "
            "version. The classification label is not endorsed by this check."
        ),
        reconstructed_sha256=reconstructed_hash,
        claimed_sha256=claimed_hash,
        verifier_version=VERIFIER_VERSION,
    )


def verify_binding(
    reference: EvidenceReference,
    *,
    clause: Clause | None,
    clause_contract_id: UUID | None,
    reference_contract_visible: bool,
    reference_version: DocumentVersion | None,
) -> VerificationResult | None:
    """Pure binding verification against already-resolved rows.

    Returns a rejection result, or None when every binding check
    passes (the caller then runs ``verify_text``). Check order:

    - Clause not visible to the caller: ``CROSS_TENANT`` when the
      reference names a contract outside the caller's tenant boundary
      (a foreign contract and a nonexistent one are indistinguishable
      by design — the service never reveals whether another tenant's
      contract exists, cf. the parent invariant's generic 422 in
      docs/m2/01 §13); ``STALE`` when the contract IS the caller's own
      — the clause existed and is gone (deleted by re-segmentation).
    - Clause visible but bound to another version: ``WRONG_VERSION``
      when the named version is the caller's own, ``CROSS_TENANT``
      when it is outside the caller's boundary.
    - Clause visible but bound to another contract: ``WRONG_DOCUMENT``
      when the named contract is the caller's own, ``CROSS_TENANT``
      when it is outside the caller's boundary.
    - ``STALE`` when the classifier version that produced the clause
      differs from the reference's (the pipeline moved on), or when
      the clause's stored span differs from the reference's (the span
      moved since the reference was issued).
    """
    claimed_hash = sha256_hex(reference.quoted_text)
    if clause is None:
        if not reference_contract_visible:
            return _rejected(
                VerificationStatus.CROSS_TENANT,
                "The reference names a contract outside the caller's tenant boundary.",
                claimed_hash,
            )
        return _rejected(
            VerificationStatus.STALE,
            "The referenced clause no longer exists in this version.",
            claimed_hash,
        )
    if clause.document_version_id != reference.document_version_id:
        if reference_version is None:
            return _rejected(
                VerificationStatus.CROSS_TENANT,
                "The reference names a document version outside the caller's tenant boundary.",
                claimed_hash,
            )
        return _rejected(
            VerificationStatus.WRONG_VERSION,
            "The reference names a document version that is not the version of the clause.",
            claimed_hash,
        )
    if clause_contract_id != reference.contract_id:
        if not reference_contract_visible:
            return _rejected(
                VerificationStatus.CROSS_TENANT,
                "The reference names a contract outside the caller's tenant boundary.",
                claimed_hash,
            )
        return _rejected(
            VerificationStatus.WRONG_DOCUMENT,
            "The reference names a contract that is not the contract of the clause.",
            claimed_hash,
        )
    if (clause.classifier_version or "") != reference.classifier_version:
        return _rejected(
            VerificationStatus.STALE,
            "The classifier version that produced the clause differs from the "
            "version the reference was issued under.",
            claimed_hash,
        )
    if (
        clause.start_char != reference.start_char
        or clause.end_char != reference.end_char
        or clause.start_page != reference.source_page
    ):
        return _rejected(
            VerificationStatus.STALE,
            "The clause's stored span differs from the span the reference was issued for.",
            claimed_hash,
        )
    return None


def verify_evidence(db: Session, user_id: UUID, reference: EvidenceReference) -> VerificationResult:
    """Verify one evidence reference. Repository reads only — never
    writes, never commits, never modifies page text or clause rows.

    Resolves the clause, the reference's contract, and the reference's
    version through the tenant-scoped repositories (membership join +
    RLS, as in ``clause_service``), runs the pure binding checks, then
    the pure text check against the stored pages joined with
    ``join_pages``. Any check that cannot be performed is a rejection,
    never a pass. The result never endorses the classification label.
    """
    set_tenant_context(db, user_id)
    clause = clauses_repo.get_clause(db, user_id, reference.clause_id)
    clause_contract_id: UUID | None = None
    if clause is not None:
        # A visible clause implies a visible version (same membership
        # join + RLS); the lookup is defence in depth for the
        # contract comparison below.
        clause_version = documents_repo.get_version(db, user_id, clause.document_version_id)
        clause_contract_id = clause_version.contract_id if clause_version is not None else None
    reference_contract = contracts_repo.get_contract(db, user_id, reference.contract_id)
    reference_version = documents_repo.get_version(db, user_id, reference.document_version_id)
    binding = verify_binding(
        reference,
        clause=clause,
        clause_contract_id=clause_contract_id,
        reference_contract_visible=reference_contract is not None,
        reference_version=reference_version,
    )
    if binding is not None:
        return binding
    assert clause is not None  # Binding passed, so the clause resolved.
    pages: list = []
    offset = 0
    while True:
        batch = documents_repo.list_pages(
            db, user_id, clause.document_version_id, limit=_PAGE_BATCH, offset=offset
        )
        pages.extend(batch)
        if len(batch) < _PAGE_BATCH:
            break
        offset += len(batch)
    return verify_text(reference, join_pages(pages))

"""Unit tests for the deterministic evidence verifier (M3-A workstream C,
docs/m3/03).

Pure-function coverage only: no database, no network. Every rejection
class has a concrete fixture. The verifier is independent of
classification: a mislabelled clause with an intact span verifies as
text (label NOT endorsed), and a correctly labelled clause with a
corrupted span FAILS. Fixture text is synthetic.
"""

import ast
import hashlib
import uuid
from pathlib import Path

import pytest

from app.models.tables import Clause
from app.services import evidence as evidence_module
from app.services.evidence import (
    EvidenceReference,
    VerificationResult,
    VerificationStatus,
    build_reference,
    sha256_hex,
    verify_binding,
    verify_text,
)
from app.services.segmentation import JoinedDocument, join_pages

CONTRACT_ID = uuid.UUID("c0ffee00-0000-4000-8000-0000000000a1")
OTHER_CONTRACT_ID = uuid.UUID("c0ffee00-0000-4000-8000-0000000000a2")
FOREIGN_CONTRACT_ID = uuid.UUID("c0ffee00-0000-4000-8000-0000000000b2")
VERSION_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000a1")
OTHER_VERSION_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000a2")
FOREIGN_VERSION_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000b2")
CLAUSE_ID = uuid.UUID("e0c00000-0000-4000-8000-0000000000a1")

PAGE_1 = (
    "1. Confidentiality\nEach party shall keep confidential information secret.\n\n"
    "1.1 Exceptions\nDisclosure required by law is permitted."
)
PAGE_2 = "2. Term\nThis agreement shall remain in effect for two years."


class _FakePage:
    """Minimal page row for join_pages: page_number + text_content."""

    def __init__(self, page_number: int, text_content: str) -> None:
        self.page_number = page_number
        self.text_content = text_content


def _joined() -> JoinedDocument:
    return join_pages([_FakePage(1, PAGE_1), _FakePage(2, PAGE_2)])


def _ref(**overrides):  # type: ignore[no-untyped-def]
    """An evidence reference for the whole of PAGE_1's first clause.

    Span: the confidentiality clause, [0, len(first clause text)).
    """
    joined = _joined()
    text = "1. Confidentiality\nEach party shall keep confidential information secret."
    assert joined.text.startswith(text)
    kwargs = {
        "contract_id": CONTRACT_ID,
        "document_version_id": VERSION_ID,
        "clause_id": CLAUSE_ID,
        "source_page": 1,
        "start_char": 0,
        "end_char": len(text),
        "quoted_text": text,
        "classifier_version": "m2c-rules-1",
        "claimed_clause_type": "confidentiality",
    }
    kwargs.update(overrides)
    return EvidenceReference(**kwargs)


def _clause_row(**overrides):  # type: ignore[no-untyped-def]
    """A stored Clause row matching the reference's clause."""
    text = "1. Confidentiality\nEach party shall keep confidential information secret."
    row = Clause(
        id=CLAUSE_ID,
        document_version_id=VERSION_ID,
        clause_number="1",
        heading="Confidentiality",
        clause_type="confidentiality",
        text_content=text,
        start_page=1,
        end_page=1,
        start_char=0,
        end_char=len(text),
        ordinal=0,
        classification_confidence="high",
        classifier_version="m2c-rules-1",
    )
    for key, value in overrides.items():
        setattr(row, key, value)
    return row


# --- OK cases -----------------------------------------------------------


def test_ok_verifies_exact_span():
    """A reference quoting exactly the stored span verifies OK."""
    result = verify_text(_ref(), _joined())
    assert result.status == VerificationStatus.OK
    assert result.text_verified is True
    assert result.label_endorsed is False
    assert result.reconstructed_sha256 == result.claimed_sha256
    assert result.reconstructed_sha256 == sha256_hex(_ref().quoted_text)
    assert result.verifier_version == "evidence-verifier-1"
    # The result is structured, never a bare boolean.
    assert isinstance(result, VerificationResult)
    assert isinstance(result.status, VerificationStatus)


def test_ok_span_crossing_a_page_break():
    """A clause spanning the page separator verifies: the separator is
    part of the concatenated text and inside the span (docs/m2/01 §1)."""
    joined = _joined()
    start = joined.text.index("Disclosure required by law is permitted.")
    end = joined.text.index("This agreement shall remain in effect") + len(
        "This agreement shall remain in effect for two years."
    )
    ref = _ref(
        source_page=1,
        start_char=start,
        end_char=end,
        quoted_text=joined.text[start:end],
    )
    assert "\n" in ref.quoted_text  # the span crosses the page break
    result = verify_text(ref, joined)
    assert result.status == VerificationStatus.OK
    assert result.text_verified is True


def test_ok_docx_single_flowing_page():
    """DOCX: one page row, offsets in the single flowing text, no
    pagination invented (docs/m2/01 §1)."""
    joined = join_pages([_FakePage(1, PAGE_1 + "\n" + PAGE_2)])
    text = "2. Term\nThis agreement shall remain in effect for two years."
    start = joined.text.index(text)
    ref = _ref(
        source_page=1,
        start_char=start,
        end_char=start + len(text),
        quoted_text=text,
    )
    assert verify_text(ref, joined).status == VerificationStatus.OK


def test_verify_text_does_not_mutate_inputs():
    """Verification is read-only even in memory: the joined text and
    the reference are identical before and after."""
    joined = _joined()
    ref = _ref()
    before_text, before_starts = joined.text, joined.page_starts
    verify_text(ref, joined)
    assert joined.text == before_text
    assert joined.page_starts == before_starts
    assert ref == _ref()


# --- INVALID_OFFSET -----------------------------------------------------


def test_invalid_offset_negative_start():
    result = verify_text(_ref(start_char=-1), _joined())
    assert result.status == VerificationStatus.INVALID_OFFSET
    assert result.text_verified is False
    assert result.label_endorsed is False


def test_invalid_offset_end_beyond_text():
    result = verify_text(_ref(end_char=len(_joined().text) + 1), _joined())
    assert result.status == VerificationStatus.INVALID_OFFSET


def test_invalid_offset_empty_span():
    result = verify_text(_ref(start_char=5, end_char=5), _joined())
    assert result.status == VerificationStatus.INVALID_OFFSET


def test_invalid_offset_reversed_span():
    result = verify_text(_ref(start_char=10, end_char=5), _joined())
    assert result.status == VerificationStatus.INVALID_OFFSET


def test_invalid_offset_page_does_not_hold_span_start():
    """The span starts on page 1 but the reference claims page 2:
    the offsets do not locate the claimed page."""
    result = verify_text(_ref(source_page=2), _joined())
    assert result.status == VerificationStatus.INVALID_OFFSET


# --- MISSING_PAGE -------------------------------------------------------


def test_missing_page_no_pages_stored():
    """A version with no page rows at all: nothing to verify against."""
    empty = JoinedDocument(text="", page_starts=())
    result = verify_text(_ref(), empty)
    assert result.status == VerificationStatus.MISSING_PAGE
    assert result.text_verified is False


def test_missing_page_unknown_page_number():
    """The claimed source page is not among the stored pages."""
    result = verify_text(_ref(source_page=9), _joined())
    assert result.status == VerificationStatus.MISSING_PAGE


# --- TEXT_MISMATCH ------------------------------------------------------


def test_text_mismatch_altered_quotation():
    """One word changed in the quotation: the span no longer
    reconstructs the claimed text."""
    ref = _ref(quoted_text=_ref().quoted_text.replace("secret", "public"))
    result = verify_text(ref, _joined())
    assert result.status == VerificationStatus.TEXT_MISMATCH
    assert result.text_verified is False
    assert result.reconstructed_sha256 != result.claimed_sha256
    assert result.claimed_sha256 == sha256_hex(ref.quoted_text)
    assert result.reconstructed_sha256 == sha256_hex(_ref().quoted_text)


def test_text_mismatch_fabricated_quotation():
    """An invented quotation at otherwise-valid offsets is rejected,
    not verified on the strength of the offsets alone."""
    ref = _ref(
        end_char=len("The parties agree to nothing at all here."),
        quoted_text="The parties agree to nothing at all here.",
    )
    result = verify_text(ref, _joined())
    assert result.status == VerificationStatus.TEXT_MISMATCH


def test_rejection_detail_is_content_free():
    """No rejection detail (and no result field) carries contract
    text: the quoted words must not leak into the result."""
    ref = _ref(quoted_text=_ref().quoted_text.replace("secret", "public"))
    result = verify_text(ref, _joined())
    assert "secret" not in result.detail
    assert "public" not in result.detail
    assert "Confidentiality" not in result.detail
    assert "secret" not in repr(result)


# --- Label independence (verifier != classifier) ------------------------


def test_wrong_label_still_verifies_as_text_but_is_not_endorsed():
    """Same span, wrong label: the TEXT verifies, the label is NOT
    endorsed. Verification says nothing about classification
    (docs/m3/03 §5)."""
    ref = _ref(claimed_clause_type="payment")  # the span is confidentiality
    result = verify_text(ref, _joined())
    assert result.status == VerificationStatus.OK
    assert result.text_verified is True
    assert result.label_endorsed is False


def test_correct_label_with_corrupted_span_fails():
    """A correctly labelled clause with a corrupted span FAILS: the
    label cannot rescue the text."""
    ref = _ref(
        claimed_clause_type="confidentiality",
        quoted_text=_ref().quoted_text.replace("secret", "public"),
    )
    result = verify_text(ref, _joined())
    assert result.status == VerificationStatus.TEXT_MISMATCH
    assert result.text_verified is False
    assert result.label_endorsed is False


def test_label_plays_no_part_in_any_check():
    """The label is inert: changing only the claimed label changes
    nothing about the outcome."""
    base = verify_text(_ref(claimed_clause_type="confidentiality"), _joined())
    other = verify_text(_ref(claimed_clause_type="termination"), _joined())
    assert (base.status, base.text_verified, base.label_endorsed) == (
        other.status,
        other.text_verified,
        other.label_endorsed,
    )


# --- Binding checks (pure; rows resolved by the caller) -----------------


def _binding_result(reference, **kwargs):  # type: ignore[no-untyped-def]
    defaults = {
        "clause": _clause_row(),
        "clause_contract_id": CONTRACT_ID,
        "reference_contract_visible": True,
        "reference_version": object(),  # any non-None stand-in
    }
    defaults.update(kwargs)
    return verify_binding(reference, **defaults)


def test_binding_passes_for_a_matching_reference():
    assert _binding_result(_ref()) is None


def test_binding_stale_when_clause_no_longer_exists():
    """The clause id is gone (deleted by re-segmentation) but the
    contract is the caller's own: STALE, never a silent transfer."""
    result = _binding_result(_ref(), clause=None)
    assert result is not None
    assert result.status == VerificationStatus.STALE


def test_binding_cross_tenant_when_clause_missing_and_contract_foreign():
    """The clause is not visible AND the named contract is outside the
    caller's tenant boundary: CROSS_TENANT (foreign and nonexistent
    are indistinguishable by design — no leak)."""
    result = _binding_result(
        _ref(contract_id=FOREIGN_CONTRACT_ID),
        clause=None,
        reference_contract_visible=False,
    )
    assert result is not None
    assert result.status == VerificationStatus.CROSS_TENANT


def test_binding_wrong_version():
    """The clause lives in version A; the reference names the
    caller's own version B: WRONG_VERSION."""
    result = _binding_result(
        _ref(document_version_id=OTHER_VERSION_ID),
        reference_version=object(),
    )
    assert result is not None
    assert result.status == VerificationStatus.WRONG_VERSION


def test_binding_cross_tenant_for_foreign_version():
    """The clause lives in version A; the reference names a version
    outside the caller's boundary: CROSS_TENANT."""
    result = _binding_result(
        _ref(document_version_id=FOREIGN_VERSION_ID),
        reference_version=None,
    )
    assert result is not None
    assert result.status == VerificationStatus.CROSS_TENANT


def test_binding_wrong_document():
    """The clause's contract is A; the reference names the caller's
    own contract A2: WRONG_DOCUMENT."""
    result = _binding_result(_ref(contract_id=OTHER_CONTRACT_ID))
    assert result is not None
    assert result.status == VerificationStatus.WRONG_DOCUMENT


def test_binding_cross_tenant_for_foreign_contract():
    """The clause's contract is A; the reference names a contract
    outside the caller's boundary: CROSS_TENANT."""
    result = _binding_result(
        _ref(contract_id=FOREIGN_CONTRACT_ID),
        reference_contract_visible=False,
    )
    assert result is not None
    assert result.status == VerificationStatus.CROSS_TENANT


def test_binding_stale_when_classifier_version_changed():
    """The reference was issued under m2a-rules-2; the stored clause
    was produced by m2c-rules-1: STALE (evidence is bound to the
    classifier version)."""
    result = _binding_result(_ref(classifier_version="m2a-rules-2"))
    assert result is not None
    assert result.status == VerificationStatus.STALE


def test_binding_stale_when_span_moved():
    """The clause row's stored span differs from the reference's span
    (boundaries changed): STALE."""
    moved = _clause_row(start_char=1, end_char=10)
    result = _binding_result(_ref(), clause=moved)
    assert result is not None
    assert result.status == VerificationStatus.STALE


# --- build_reference ----------------------------------------------------


def test_build_reference_round_trips_a_stored_clause():
    """A reference built from a stored clause row verifies OK against
    the pages that row came from."""
    ref = build_reference(_clause_row(), CONTRACT_ID)
    assert ref.clause_id == CLAUSE_ID
    assert ref.document_version_id == VERSION_ID
    assert ref.contract_id == CONTRACT_ID
    assert ref.classifier_version == "m2c-rules-1"
    assert ref.claimed_clause_type == "confidentiality"
    assert ref.verifier_version == "evidence-verifier-1"
    result = verify_text(ref, _joined())
    assert result.status == VerificationStatus.OK


def test_sha256_hex_matches_hashlib():
    assert sha256_hex("abc") == hashlib.sha256(b"abc").hexdigest()


# --- No network, no I/O in the pure core -------------------------------


def test_verifier_core_uses_no_network_or_io():
    """Code-inspection check: evidence.py imports only the standard
    library (hashlib, dataclasses, enum, uuid), the app's own modules,
    and SQLAlchemy for the thin service wrapper. No socket, requests,
    httpx, urllib, or file I/O exists in this module — verification
    works with the database only, and the pure functions work with no
    database at all (every test in this file is proof of that)."""
    source = Path(evidence_module.__file__).read_text()
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    allowed = {"__future__", "hashlib", "dataclasses", "enum", "uuid", "app", "sqlalchemy"}
    assert imported <= allowed, f"unexpected imports in evidence.py: {sorted(imported)}"
    for banned in ("socket", "requests", "httpx", "urllib", "open(", "Path("):
        assert banned not in source, f"evidence.py must not use {banned}"


@pytest.mark.parametrize(
    "make_ref,expected",
    [
        (lambda: _ref(start_char=-1), VerificationStatus.INVALID_OFFSET),
        (lambda: _ref(source_page=9), VerificationStatus.MISSING_PAGE),
        (
            lambda: _ref(quoted_text=_ref().quoted_text.replace("secret", "public")),
            VerificationStatus.TEXT_MISMATCH,
        ),
    ],
)
def test_rejection_classes_are_distinct(make_ref, expected):  # type: ignore[no-untyped-def]
    """Each rejection class is its own status value — never a bare
    boolean, never one shared 'failed'."""
    result = verify_text(make_ref(), _joined())
    assert result.status == expected
    assert result.status != VerificationStatus.OK
    assert result.text_verified is False

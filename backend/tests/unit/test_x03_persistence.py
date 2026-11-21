"""Unit tests for X-03 Option A persistence (M3-C-R1 workstream D).

Covers the pure service-layer pieces with no database: the
rival-taxonomy validator (``clause_service.validate_secondary_
candidates``) and the read-only schema exposure (``ClauseOut.
secondary_candidate``). The database behaviour (CHECK, RLS,
upgrade/downgrade/upgrade) lives in
``tests/integration/test_migration_010.py``; the end-to-end persist
path lives in ``tests/integration/test_x03_persistence.py``.
"""

import uuid
from datetime import UTC, datetime

import pytest

from app.core.errors import ApiError
from app.schemas.clauses import ClauseOut
from app.services.clause_service import validate_secondary_candidates
from app.services.segmentation import CLAUSE_TYPES, SegmentedClause


def _clause(rival=None, clause_type="confidentiality"):
    """One minimal segmented clause carrying the given rival."""
    return SegmentedClause(
        ordinal=0,
        clause_number="1",
        heading="Confidentiality",
        clause_type=clause_type,
        text_content="Synthetic clause text.",
        start_page=1,
        end_page=1,
        start_char=0,
        end_char=22,
        classification_confidence="medium",
        classifier_version="m2c-rules-3",
        secondary_candidate=rival,
    )


def test_validate_secondary_candidates_accepts_none_and_every_taxonomy_label():
    """NULL rivals and every one of the 21 taxonomy labels pass —
    including a rival equal to the primary label, which the
    taxonomy does not forbid."""
    validate_secondary_candidates([_clause(None)])
    validate_secondary_candidates([_clause(label) for label in CLAUSE_TYPES])
    validate_secondary_candidates([_clause("indemnity", clause_type="indemnity")])
    validate_secondary_candidates([])


def test_validate_secondary_candidates_rejects_unknown_label():
    """A rival outside the taxonomy fails closed with a 500
    (a classifier bug, never client input) — one bad clause fails
    the whole list, including the valid clauses around it."""
    with pytest.raises(ApiError) as excinfo:
        validate_secondary_candidates([_clause("not_a_type")])
    assert excinfo.value.status_code == 500
    with pytest.raises(ApiError) as excinfo:
        validate_secondary_candidates([_clause("indemnity"), _clause("nope")])
    assert excinfo.value.status_code == 500


def test_validate_secondary_candidates_is_case_sensitive():
    """Taxonomy labels are exact: case variants and padded labels
    are rejected, not normalised."""
    for bad in ("Indemnity", "INDEMNITY", "indemnity ", " indemnity", ""):
        with pytest.raises(ApiError) as excinfo:
            validate_secondary_candidates([_clause(bad)])
        assert excinfo.value.status_code == 500


def test_clause_out_exposes_secondary_candidate_read_only():
    """``ClauseOut`` carries the persisted rival (and NULL by
    default); the field is output-only — no input schema in the
    clause API accepts it (see the integration test proving a
    client-supplied value is ignored)."""
    base = {
        "id": uuid.uuid4(),
        "document_version_id": uuid.uuid4(),
        "clause_type": "confidentiality",
        "text_content": "Synthetic clause text.",
        "start_page": 1,
        "end_page": 1,
        "start_char": 0,
        "end_char": 22,
        "ordinal": 0,
        "classification_confidence": "medium",
        "classifier_version": "m2c-rules-3",
        "created_at": datetime.now(UTC),
    }
    out = ClauseOut(**base, secondary_candidate="indemnity")
    assert out.secondary_candidate == "indemnity"
    assert out.model_dump()["secondary_candidate"] == "indemnity"
    assert ClauseOut(**base).secondary_candidate is None

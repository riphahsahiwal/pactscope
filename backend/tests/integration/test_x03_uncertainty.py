"""M3-C-R1 workstream E: X-03 uncertainty behavior, DB-backed path
(docs/m3/36).

A clause row persisted with a triangle rival (migration 010) drives
the same A-01/X-03 abstention through the real pipeline
(segment -> run_analysis -> findings/outcomes) as the in-memory
engine: the finding is not emitted, and the abstention is recorded
per rule with its reason and clause id. A non-triangle rival on the
same text fires normally. Exact text verification stays separate
from classification correctness: the verifier accepts the exact
span of a triangle-rivalled clause (it never consults the label or
the rival).
"""

from __future__ import annotations

import uuid

from tests.conftest import (
    CONTRACT_A_ID,
    USER_A_ID,
    VERSION_A_ID,
    _super_conn,
)
from tests.integration.test_analysis_api import _auth, _setup_completed_run
from tests.integration.test_analysis_gate import (
    _app_session,
    _set_custom_pages,
)

PAGE = (
    "1. Confidentiality\n"
    "The Supplier must keep the Customer's information confidential.\n\n"
    "2. Confidentiality\n"
    "The Receiver must not disclose the Discloser's information.\n"
)
TEXT_TRIANGLE = "The Supplier must keep the Customer's information confidential."
TEXT_CONTROL = "The Receiver must not disclose the Discloser's information."


def _insert_clause_row(  # type: ignore[no-untyped-def]
    clause_id, ordinal, clause_type, text, start, end, confidence, rival
):
    """Superuser-side fixture: one clause row with an explicit rival
    and confidence (mirrors test_analysis_runs._insert_clause_row,
    which hardcodes liability_cap/high/no rival)."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO clauses (id, document_version_id, clause_number, "
                "heading, clause_type, text_content, start_page, end_page, "
                "start_char, end_char, ordinal, classification_confidence, "
                "classifier_version, secondary_candidate) VALUES (%s, %s, %s, %s, "
                "%s, %s, 1, 1, %s, %s, %s, %s, 'm2c-rules-4', %s)",
                (
                    str(clause_id),
                    str(VERSION_A_ID),
                    str(ordinal + 1),
                    "Confidentiality",
                    clause_type,
                    text,
                    start,
                    end,
                    ordinal,
                    confidence,
                    rival,
                ),
            )
    finally:
        conn.close()


def _setup_two_confidentiality_clauses():  # type: ignore[no-untyped-def]
    """Two CS-01-triggering confidentiality clauses: one with a
    triangle rival (indemnity), one with a routine runner-up rival
    (notices). Returns (triangle_id, control_id)."""
    _set_custom_pages([PAGE])
    triangle_id = uuid.uuid4()
    control_id = uuid.uuid4()
    _insert_clause_row(
        triangle_id,
        0,
        "confidentiality",
        TEXT_TRIANGLE,
        PAGE.index(TEXT_TRIANGLE),
        PAGE.index(TEXT_TRIANGLE) + len(TEXT_TRIANGLE),
        "medium",
        "indemnity",
    )
    _insert_clause_row(
        control_id,
        1,
        "confidentiality",
        TEXT_CONTROL,
        PAGE.index(TEXT_CONTROL),
        PAGE.index(TEXT_CONTROL) + len(TEXT_CONTROL),
        "medium",
        "notices",
    )
    return triangle_id, control_id


def test_persisted_triangle_rival_abstains_and_outcome_recorded(api_client, token_a, seeded_db):  # type: ignore[no-untyped-def]
    triangle_id, control_id = _setup_two_confidentiality_clauses()
    run, _ = _setup_completed_run(api_client, token_a)
    assert run["status"] == "completed"
    assert run["summary"]["abstentions"] >= 3  # CS-01/02/03 on the rivalled clause
    assert run["summary"]["rejected_verification"] == 0

    # Exactly two confidentiality findings (CS-01 + CS-03): the control
    # clause fires both; CS-02 abstains A-02 on it (no survival
    # pattern of its own kind). Both cite only the control clause.
    findings = api_client.get(f"/api/v1/contracts/{CONTRACT_A_ID}/findings", headers=_auth(token_a))
    assert findings.status_code == 200
    cs_findings = [
        f for f in findings.json()["items"] if f["risk_category"] == "confidentiality_survival"
    ]
    assert len(cs_findings) == 2
    assert {f["rule_id"] for f in cs_findings} == {
        "m3b-confidentiality_survival-01",
        "m3b-confidentiality_survival-03",
    }
    cited = {span["clause_id"] for f in cs_findings for span in f["evidence"]}
    assert cited == {str(control_id)}
    assert str(triangle_id) not in cited

    # The abstention is recorded per rule with reason + clause id.
    from app.repositories import risk as risk_repo

    db = _app_session()
    try:
        outcomes = risk_repo.list_outcomes_for_run(db, USER_A_ID, uuid.UUID(run["id"]))
    finally:
        db.close()
    x03 = [o for o in outcomes if o.outcome == "abstained" and o.abstention_reason == "A-01/X-03"]
    assert {o.rule_id for o in x03} == {
        "m3b-confidentiality_survival-01",
        "m3b-confidentiality_survival-02",
        "m3b-confidentiality_survival-03",
    }
    assert all(o.clause_id == triangle_id for o in x03)
    assert all(o.candidate_category == "confidentiality_survival" for o in x03)
    # No X-03 abstention names the control clause.
    assert not any(o.clause_id == control_id for o in x03)


def test_verification_accepts_exact_span_of_rivalled_clause(api_client, token_a, seeded_db):  # type: ignore[no-untyped-def]
    """Exact text verification is separate from classification
    correctness: the verifier accepts the exact span of a clause
    whose label is contested toward indemnity. It never consults
    the label or the rival (``label_endorsed`` stays False)."""
    from app.services.evidence import build_reference, verify_evidence

    triangle_id, _ = _setup_two_confidentiality_clauses()
    run, _ = _setup_completed_run(api_client, token_a)
    assert run["status"] == "completed"
    db = _app_session()
    try:
        from app.models.tables import Clause

        clause = db.get(Clause, triangle_id)
        assert clause is not None
        assert clause.secondary_candidate == "indemnity"
        reference = build_reference(clause, CONTRACT_A_ID)
        result = verify_evidence(db, USER_A_ID, reference)
    finally:
        db.close()
    assert result.text_verified is True
    assert result.label_endorsed is False

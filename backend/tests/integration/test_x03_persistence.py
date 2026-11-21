"""X-03 Option A persistence tests (M3-C-R1 workstream D).

Proves, against the test database through the real API + service:
the classifier's rival is persisted from classifier output (and
``None`` stays NULL); re-segmentation OVERWRITES the rival, never
merges it (a vanished rival becomes NULL, never the stale label);
a rival outside the taxonomy fails the whole operation with
nothing persisted; pre-R1 rows read back with a NULL rival; no API
input can set the field (a client-supplied value is ignored and
the classifier's value stands); STALE invalidation in the same
transaction is unchanged and old findings keep their version
fields; re-segmentation is idempotent under the same classifier
version and version-bound when the version changes; and audit
events stay content-free (taxonomy labels and contract text never
appear in them).

Fixture texts (verified against the real segmenter, ``m2c-rules-3``):

- ``TIE_TEXT``: clause 1 is ``confidentiality`` / medium with rival
  ``indemnity`` (the M3-C failure distinction); clause 2 is
  ``term`` / high with no rival.
- ``RIVAL_B_TEXT``: clause 1 is ``indemnity`` / medium with rival
  ``confidentiality``; clause 2 is ``term`` / high, no rival.
- ``NO_RIVAL_TEXT``: clause 1 is ``confidentiality`` / high with no
  rival; clause 2 is ``term`` / high, no rival.
"""

import dataclasses
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.segmentation import ACTIVE_CLASSIFIER_VERSION
from tests.conftest import (
    VERSION_A_ID,
    _super_conn,
)
from tests.integration.test_migration_009 import _insert_finding, _insert_run

TIE_TEXT = (
    "1. Confidentiality and Indemnity\n"
    "Each party shall keep confidential information secret and shall indemnify the "
    "other party for losses.\n\n"
    "2. Term\nThis agreement shall remain in effect for two years."
)

RIVAL_B_TEXT = (
    "1. Indemnity\n"
    "Each party shall indemnify the other against losses arising from any breach. "
    "The indemnified party must keep confidential information secret and must not "
    "disclose confidential information to any third party.\n\n"
    "2. Term\nThis agreement shall remain in effect for two years."
)

NO_RIVAL_TEXT = (
    "1. Confidentiality\n"
    "Each party shall keep confidential information secret. "
    "The indemnifying party shall indemnify the other party for any breach of this "
    "confidentiality obligation and for any disclosure of confidential information.\n\n"
    "2. Term\nThis agreement shall remain in effect for two years."
)


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _set_page_text(text: str, version_id: uuid.UUID = VERSION_A_ID) -> None:
    """Superuser-side fixture: replace page 1's text and mark the
    version ready (the same pattern as the clause-endpoint tests)."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE document_versions SET extraction_status = 'ready' WHERE id = %s",
                (str(version_id),),
            )
            cur.execute(
                "UPDATE document_pages SET text_content = %s "
                "WHERE document_version_id = %s AND page_number = 1",
                (text, str(version_id)),
            )
    finally:
        conn.close()


def _segment(client, token, version_id: uuid.UUID = VERSION_A_ID, **kwargs):
    resp = client.post(f"/api/v1/documents/{version_id}/segment", headers=_auth(token), **kwargs)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _list_clauses(client, token, version_id: uuid.UUID = VERSION_A_ID):
    resp = client.get(f"/api/v1/documents/{version_id}/clauses", headers=_auth(token))
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


def _row_tuple(clause: dict) -> tuple:
    """A clause row minus the per-insertion fields (id, created_at)."""
    return (
        clause["ordinal"],
        clause["clause_number"],
        clause["heading"],
        clause["clause_type"],
        clause["text_content"],
        clause["start_page"],
        clause["end_page"],
        clause["start_char"],
        clause["end_char"],
        clause["classification_confidence"],
        clause["classifier_version"],
        clause["secondary_candidate"],
    )


@pytest.fixture()
def client(seeded_db, token_a):  # type: ignore[no-untyped-def]
    return TestClient(create_app())


def test_rival_persisted_from_classifier_output(client, token_a):
    """The contested clause persists its rival with the classifier
    version that produced it; the uncontested clause stays NULL —
    and the primary label, spans, and exact text are untouched."""
    _set_page_text(TIE_TEXT)
    body = _segment(client, token_a)
    assert body["classifier_version"] == ACTIVE_CLASSIFIER_VERSION
    assert body["clause_count"] == 2
    items = _list_clauses(client, token_a)
    assert len(items) == 2
    first, second = items
    assert first["clause_type"] == "confidentiality"
    assert first["classification_confidence"] == "medium"
    assert first["secondary_candidate"] == "indemnity"
    assert first["classifier_version"] == ACTIVE_CLASSIFIER_VERSION
    assert second["clause_type"] == "term"
    assert second["classification_confidence"] == "high"
    assert second["secondary_candidate"] is None
    # Primary label + source evidence preserved exactly.
    joined = TIE_TEXT
    assert joined[first["start_char"] : first["end_char"]] == first["text_content"]
    assert joined[second["start_char"] : second["end_char"]] == second["text_content"]
    # Single-clause read exposes the rival too.
    one = client.get(f"/api/v1/clauses/{first['id']}", headers=_auth(token_a))
    assert one.status_code == 200
    assert one.json()["secondary_candidate"] == "indemnity"


def test_no_rival_stays_null(client, token_a):
    """A clean win persists NULL — never a fabricated rival."""
    _set_page_text(NO_RIVAL_TEXT)
    _segment(client, token_a)
    items = _list_clauses(client, token_a)
    assert [c["secondary_candidate"] for c in items] == [None, None]
    assert [c["clause_type"] for c in items] == ["confidentiality", "term"]
    assert [c["classification_confidence"] for c in items] == ["high", "high"]


def test_resegmentation_overwrites_rival_never_merges(client, token_a):
    """Re-segmentation overwrites: a rival that changes carries the
    NEW rival; a rival that disappears carries NULL, never the
    stale label (rows are deleted and re-inserted)."""
    _set_page_text(TIE_TEXT)
    _segment(client, token_a)
    assert _list_clauses(client, token_a)[0]["secondary_candidate"] == "indemnity"

    _set_page_text(RIVAL_B_TEXT)
    _segment(client, token_a)
    items = _list_clauses(client, token_a)
    assert items[0]["clause_type"] == "indemnity"
    assert items[0]["secondary_candidate"] == "confidentiality"

    _set_page_text(NO_RIVAL_TEXT)
    _segment(client, token_a)
    items = _list_clauses(client, token_a)
    assert items[0]["clause_type"] == "confidentiality"
    assert items[0]["secondary_candidate"] is None


def test_invalid_rival_rejected_fail_closed_nothing_persists(client, token_a, monkeypatch):
    """A segmenter output carrying a rival outside the taxonomy
    fails the whole operation (500) and the previous segmentation
    survives untouched — no partial persist, no rival stored."""
    from app.services import segmentation as segmentation_module

    _set_page_text(TIE_TEXT)
    _segment(client, token_a)
    before = _list_clauses(client, token_a)
    assert before[0]["secondary_candidate"] == "indemnity"

    real_segment = segmentation_module.segment_document

    def _bad_segment(pages, classifier_version=None):
        clauses = real_segment(pages, classifier_version=classifier_version)
        return [
            dataclasses.replace(c, secondary_candidate="not_a_type") if c.ordinal == 0 else c
            for c in clauses
        ]

    monkeypatch.setattr("app.services.clause_service.segment_document", _bad_segment)
    resp = client.post(f"/api/v1/documents/{VERSION_A_ID}/segment", headers=_auth(token_a))
    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "INTERNAL_ERROR"
    # The previous segmentation is intact, rival included.
    after = _list_clauses(client, token_a)
    assert [_row_tuple(c) for c in after] == [_row_tuple(c) for c in before]


def test_historical_null_rival_row(client, token_a):
    """A pre-R1 row (segmented under ``m2c-rules-2``, no rival
    recorded) reads back with a NULL rival — 'not recorded', not
    'no rival existed'."""
    conn = _super_conn()
    try:
        clause_id = uuid.uuid4()
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO clauses (id, document_version_id, clause_number, "
                "heading, clause_type, text_content, start_page, end_page, "
                "start_char, end_char, ordinal, classification_confidence, "
                "classifier_version) VALUES (%s, %s, '1', 'Indemnity', "
                "'indemnity', 'Synthetic page text.', 1, 1, 0, 21, 0, "
                "'high', 'm2c-rules-2')",
                (str(clause_id), str(VERSION_A_ID)),
            )
    finally:
        conn.close()
    resp = client.get(f"/api/v1/clauses/{clause_id}", headers=_auth(token_a))
    assert resp.status_code == 200
    data = resp.json()
    assert data["secondary_candidate"] is None
    assert data["classifier_version"] == "m2c-rules-2"
    assert data["clause_type"] == "indemnity"


def test_api_cannot_set_secondary_candidate(client, token_a):
    """No API input accepts the field: a client-supplied rival in
    the segment request body is ignored (the classifier's value
    stands — here NULL), and an unknown ``secondary_candidate``
    query parameter is ignored by the list endpoint."""
    _set_page_text(NO_RIVAL_TEXT)
    body = _segment(client, token_a, json={"secondary_candidate": "indemnity"})
    assert body["clause_count"] == 2
    items = _list_clauses(client, token_a)
    assert [c["secondary_candidate"] for c in items] == [None, None]

    _set_page_text(TIE_TEXT)
    _segment(client, token_a, json={"secondary_candidate": "payment"})
    items = _list_clauses(client, token_a)
    assert items[0]["secondary_candidate"] == "indemnity"

    resp = client.get(
        f"/api/v1/documents/{VERSION_A_ID}/clauses?secondary_candidate=indemnity",
        headers=_auth(token_a),
    )
    assert resp.status_code == 200
    assert resp.json()["total"] == 2


def test_stale_invalidation_unchanged_and_provenance_kept(client, token_a):
    """Re-segmentation still marks every proposed finding stale with
    RESEGMENTED in the SAME transaction (links null out via ON
    DELETE SET NULL) — and the stale finding keeps its version
    fields (rule/taxonomy/classifier versions) untouched."""
    _set_page_text(TIE_TEXT)
    _segment(client, token_a)
    clause_id = uuid.UUID(_list_clauses(client, token_a)[0]["id"])
    conn = _super_conn()
    try:
        run_id = _insert_run(conn)
        finding_id = _insert_finding(conn, run_id, clause_id)
    finally:
        conn.close()

    _set_page_text(RIVAL_B_TEXT)
    _segment(client, token_a)

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT candidate_status, invalidation_reason, "
                "classifier_version, rule_version, taxonomy_version, "
                "primary_clause_id FROM risk_findings WHERE id = %s",
                (str(finding_id),),
            )
            row = cur.fetchone()
    finally:
        conn.close()
    assert row[0] == "stale"
    assert row[1] == "RESEGMENTED"
    assert row[2] == "m2c-rules-1"
    assert row[3] == "m3b-rules-1"
    assert row[4] == "0.2"
    assert row[5] is None
    # The new segmentation carries the new rival.
    assert _list_clauses(client, token_a)[0]["secondary_candidate"] == "confidentiality"


def test_resegmentation_idempotent_same_version_version_bound(client, token_a, monkeypatch):
    """Same pages + same version re-segment to identical rows
    (excluding id/created_at), rival included; changing the
    classifier version produces new rows carrying the NEW version
    (and that version's rival — ``m2c-rules-1`` records no rival
    and labels the tie clause ``indemnity``)."""
    _set_page_text(TIE_TEXT)
    _segment(client, token_a)
    first = _list_clauses(client, token_a)
    _segment(client, token_a)
    second = _list_clauses(client, token_a)
    assert [_row_tuple(c) for c in second] == [_row_tuple(c) for c in first]
    assert second[0]["secondary_candidate"] == "indemnity"

    monkeypatch.setattr("app.services.clause_service.ACTIVE_CLASSIFIER_VERSION", "m2c-rules-1")
    _segment(client, token_a)
    third = _list_clauses(client, token_a)
    assert third[0]["classifier_version"] == "m2c-rules-1"
    assert third[0]["clause_type"] == "indemnity"
    assert third[0]["classification_confidence"] == "high"
    assert third[0]["secondary_candidate"] is None


def test_audit_events_stay_content_free(client, token_a):
    """Audit events carry no rival label and no contract text: the
    ``clauses.segmented`` event (and the ``risk.findings_invalidated``
    event, when a finding goes stale) record ids and counts only."""
    _set_page_text(TIE_TEXT)
    _segment(client, token_a)
    clause_id = uuid.UUID(_list_clauses(client, token_a)[0]["id"])
    conn = _super_conn()
    try:
        run_id = _insert_run(conn)
        _insert_finding(conn, run_id, clause_id)
    finally:
        conn.close()
    _set_page_text(RIVAL_B_TEXT)
    _segment(client, token_a)

    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT event_type, metadata FROM audit_events "
                "WHERE resource_id = %s AND event_type IN "
                "('clauses.segmented', 'risk.findings_invalidated') "
                "ORDER BY created_at",
                (str(VERSION_A_ID),),
            )
            events = cur.fetchall()
    finally:
        conn.close()
    assert sorted(e[0] for e in events) == sorted(
        [
            "clauses.segmented",
            "clauses.segmented",
            "risk.findings_invalidated",
        ]
    )
    # The two events of the re-segmentation share one transaction
    # timestamp, so ORDER BY created_at cannot order them — pick by
    # content instead: the second segmented event (resegmentation)
    # and the invalidation event.
    segmented = next(
        m for t, m in events if t == "clauses.segmented" and m.get("resegmentation") is True
    )
    invalidated = next(m for t, m in events if t == "risk.findings_invalidated")
    assert set(segmented) == {
        "document_version_id",
        "clause_count",
        "classifier_version",
        "previous_clause_count",
        "previous_classifier_version",
        "resegmentation",
    }
    assert set(invalidated) == {"document_version_id", "invalidated_count", "reason"}
    for event_type, metadata in events:
        blob = json.dumps(metadata)
        for forbidden in (
            "indemnity",
            "confidentiality",
            "confidential information",
            "shall indemnify",
        ):
            assert forbidden not in blob, (event_type, metadata, forbidden)

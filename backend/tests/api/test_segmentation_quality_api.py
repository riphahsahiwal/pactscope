"""API tests for the segmentation-quality endpoint (M3-C workstream D,
docs/m3/29).

Covers: 401 without a token; cross-tenant 404 and cross-version 404
(no existence leak, no clause text leaked); unsegmented version →
200 with band ``incomplete-signals``; segmented clean version →
``ok``; segmented version with a clean-sentence joint inside a
clause → ``uncertain`` with the U1 finding and its evidence; the
response carries the classifier version and the limitation
statement, and no completeness percentage anywhere. Fixture text is
synthetic; the version is made ready by a superuser-side fixture
update (the same pattern as the clause endpoint tests), not by a
real upload.
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.segmentation import ACTIVE_CLASSIFIER_VERSION
from tests.conftest import VERSION_A_ID, _super_conn

#: Two numbered single-sentence clauses, no joints: the clean shape.
CLEAN_PAGE = (
    "1. Confidentiality\nEach party shall keep information secret.\n\n"
    "2. Term\nThis agreement shall remain in effect for two years."
)

#: Clause 1 holds two sentences on consecutive single-newline lines:
#: a clean-sentence joint inside one clause (U1).
UNCERTAIN_PAGE = (
    "1. Confidentiality\nEach party shall keep information secret.\n"
    "The receiving party must not disclose it to any other person.\n\n"
    "2. Term\nThis agreement shall remain in effect for two years."
)

VERSION_B_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000b9")


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_ready(page_text: str) -> None:
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE document_versions SET extraction_status = 'ready' WHERE id = %s",
                (str(VERSION_A_ID),),
            )
            cur.execute(
                "UPDATE document_pages SET text_content = %s "
                "WHERE document_version_id = %s AND page_number = 1",
                (page_text, str(VERSION_A_ID)),
            )
    finally:
        conn.close()


@pytest.fixture()
def client(seeded_db, token_a):  # type: ignore[no-untyped-def]
    _make_ready(CLEAN_PAGE)
    return TestClient(create_app())


def _quality(client, token, version_id=VERSION_A_ID):  # type: ignore[no-untyped-def]
    return client.get(
        f"/api/v1/documents/{version_id}/segmentation-quality",
        headers=_auth(token),
    )


def _signal(body, signal: str):  # type: ignore[no-untyped-def]
    return next(s for s in body["signals"] if s["signal"] == signal)


def test_unauthenticated_401(client):
    """No token → 401 UNAUTHENTICATED."""
    assert _quality(client, "").status_code == 401
    resp = client.get(f"/api/v1/documents/{VERSION_A_ID}/segmentation-quality")
    assert resp.status_code == 401


def test_cross_tenant_404_no_leak(client, token_a, token_b):
    """User B reading user A's quality gets 404 with no leak of the
    other tenant's content."""
    resp = _quality(client, token_b)
    assert resp.status_code == 404
    assert "Confidentiality" not in resp.text
    assert "secret" not in resp.text


def test_cross_version_404(client, token_a):
    """An unknown version id 404s identically to a foreign one."""
    resp = _quality(client, token_a, version_id=uuid.uuid4())
    assert resp.status_code == 404


def test_unsegmented_version_is_incomplete_signals(client, token_a):
    """Before segmentation the endpoint still answers 200: the band
    is incomplete-signals, not an error."""
    resp = _quality(client, token_a)
    assert resp.status_code == 200
    body = resp.json()
    assert body["document_version_id"] == str(VERSION_A_ID)
    assert body["quality_band"] == "incomplete-signals"
    assert body["clause_count"] == 0
    assert body["classifier_version"] is None
    assert "not been segmented" in body["limitation_statement"]
    assert [s["signal"] for s in body["signals"]] == [f"U{i}" for i in range(1, 11)]


def test_clean_segmented_version_is_ok(client, token_a):
    """Segment the clean fixture, then the diagnostic is ok with no
    findings, reporting the classifier version that ran."""
    seg = client.post(f"/api/v1/documents/{VERSION_A_ID}/segment", headers=_auth(token_a))
    assert seg.status_code == 200
    # The segment response reports the version actually used (the
    # active rules — m2c-rules-7 since M3-C-R3; the test follows the
    # active version rather than hard-coding it).
    assert seg.json()["classifier_version"] == ACTIVE_CLASSIFIER_VERSION

    resp = _quality(client, token_a)
    assert resp.status_code == 200
    body = resp.json()
    assert body["quality_band"] == "ok"
    assert body["clause_count"] == 2
    assert body["classifier_version"] == ACTIVE_CLASSIFIER_VERSION
    assert all(s["count"] == 0 for s in body["signals"])
    assert "%" not in body["limitation_statement"]
    assert all("%" not in s["detail"] for s in body["signals"])


def test_uncertain_version_reports_u1_with_evidence(client, token_a):
    """Segment the joint fixture: band uncertain, U1 fires once with
    the clause ordinal and page as evidence, and the limitation
    statement says some provisions may not have been identified."""
    _make_ready(UNCERTAIN_PAGE)
    seg = client.post(f"/api/v1/documents/{VERSION_A_ID}/segment", headers=_auth(token_a))
    assert seg.status_code == 200
    assert seg.json()["clause_count"] == 2

    resp = _quality(client, token_a)
    assert resp.status_code == 200
    body = resp.json()
    assert body["quality_band"] == "uncertain"
    assert body["clause_count"] == 2
    assert body["classifier_version"] == ACTIVE_CLASSIFIER_VERSION
    u1 = _signal(body, "U1")
    assert u1["count"] == 1
    assert u1["evidence"][0]["clause_ordinal"] == 0
    assert u1["evidence"][0]["page"] == 1
    assert "may not have been identified" in body["limitation_statement"]
    assert "%" not in body["limitation_statement"]

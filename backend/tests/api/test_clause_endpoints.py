"""API tests for the M2-A clause endpoints (docs/m2/01 §6).

Covers: 401 without a token on all three endpoints; cross-tenant
404 (no existence leak); segment on a non-ready version → 409;
segment happy path + clauses list/filter/pagination + single-clause
read; unknown clause type → 422. Fixture text is synthetic; the
version is made ready by a superuser-side fixture update (the same
pattern as the ingestion state tests), not by a real upload.
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.segmentation import ACTIVE_CLASSIFIER_VERSION
from tests.conftest import (
    CONTRACT_A_ID,
    USER_A_ID,
    VERSION_A_ID,
    _super_conn,
)

PAGE_1 = (
    "1. Confidentiality\nEach party shall keep confidential information secret.\n\n"
    "2. Term\nThis agreement shall remain in effect for two years."
)
PAGE_2 = "3. Governing Law\nThe laws of Pakistan shall apply."

VERSION_QUEUED_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000a9")


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_ready() -> None:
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
                (PAGE_1, str(VERSION_A_ID)),
            )
            cur.execute(
                "INSERT INTO document_pages (id, document_version_id, page_number, "
                "text_content, extraction_quality) VALUES (gen_random_uuid(), %s, 2, %s, 'good')",
                (str(VERSION_A_ID), PAGE_2),
            )
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                "sha256, extraction_status, created_by) VALUES "
                "(%s, %s, 2, 'pactscope-test', 'synthetic-a-queued.pdf', "
                "'application/pdf', 10, %s, 'queued', %s)",
                (str(VERSION_QUEUED_ID), str(CONTRACT_A_ID), "b" * 64, str(USER_A_ID)),
            )
    finally:
        conn.close()


@pytest.fixture()
def client(seeded_db, token_a):  # type: ignore[no-untyped-def]
    _make_ready()
    return TestClient(create_app())


def test_unauthenticated_401_on_all_clause_endpoints(client, token_a):
    """No token → 401 UNAUTHENTICATED on every clause endpoint."""
    assert client.post(f"/api/v1/documents/{VERSION_A_ID}/segment").status_code == 401
    assert client.get(f"/api/v1/documents/{VERSION_A_ID}/clauses").status_code == 401
    assert client.get(f"/api/v1/clauses/{uuid.uuid4()}").status_code == 401


def test_cross_tenant_404(client, token_a, token_b):
    """User B segmenting/listing/reading user A's clauses gets 404
    with no leak of the other tenant's content."""
    resp = client.post(f"/api/v1/documents/{VERSION_A_ID}/segment", headers=_auth(token_b))
    assert resp.status_code == 404
    resp = client.get(f"/api/v1/documents/{VERSION_A_ID}/clauses", headers=_auth(token_b))
    assert resp.status_code == 404
    assert "Confidentiality" not in resp.text
    resp = client.get(f"/api/v1/clauses/{uuid.uuid4()}", headers=_auth(token_b))
    assert resp.status_code == 404


def test_segment_non_ready_version_409(client, token_a):
    """Segmenting a queued version is rejected 409; nothing is stored."""
    resp = client.post(f"/api/v1/documents/{VERSION_QUEUED_ID}/segment", headers=_auth(token_a))
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"
    listed = client.get(f"/api/v1/documents/{VERSION_QUEUED_ID}/clauses", headers=_auth(token_a))
    assert listed.json()["total"] == 0


def test_segment_then_list_filter_paginate_and_read(client, token_a):
    """Happy path: segment → 200 with the count; list returns the
    clauses in ordinal order with exact spans; the type filter and
    pagination work; a single clause reads back by id."""
    resp = client.post(f"/api/v1/documents/{VERSION_A_ID}/segment", headers=_auth(token_a))
    assert resp.status_code == 200
    body = resp.json()
    assert body["document_version_id"] == str(VERSION_A_ID)
    assert body["clause_count"] == 3
    # M3-C: the segment response reports the version actually used
    # (the active rules — m2c-rules-7 since M3-C-R3); m2c-rules-2 is
    # frozen. Asserted against ACTIVE so the test tracks the
    # registration surface without re-pinning the literal; the
    # literal pin lives in test_segmentation_m2c_r2.py.
    assert body["classifier_version"] == ACTIVE_CLASSIFIER_VERSION

    listed = client.get(f"/api/v1/documents/{VERSION_A_ID}/clauses", headers=_auth(token_a))
    assert listed.status_code == 200
    data = listed.json()
    assert data["total"] == 3
    assert [c["clause_number"] for c in data["items"]] == ["1", "2", "3"]
    assert [c["clause_type"] for c in data["items"]] == [
        "confidentiality",
        "term",
        "governing_law",
    ]
    first = data["items"][0]
    assert first["heading"] == "Confidentiality"
    assert first["classification_confidence"] == "high"
    assert first["start_page"] == 1 and first["end_page"] == 1
    joined = PAGE_1 + "\n" + PAGE_2
    assert joined[first["start_char"] : first["end_char"]] == first["text_content"]
    assert first["parent_clause_id"] is None

    # Type filter.
    filtered = client.get(
        f"/api/v1/documents/{VERSION_A_ID}/clauses?clause_type=term",
        headers=_auth(token_a),
    )
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["clause_number"] == "2"

    # Pagination: limit 2 then the remainder by offset.
    page1 = client.get(
        f"/api/v1/documents/{VERSION_A_ID}/clauses?limit=2&offset=0",
        headers=_auth(token_a),
    )
    assert len(page1.json()["items"]) == 2
    page2 = client.get(
        f"/api/v1/documents/{VERSION_A_ID}/clauses?limit=2&offset=2",
        headers=_auth(token_a),
    )
    assert len(page2.json()["items"]) == 1
    assert page2.json()["items"][0]["clause_number"] == "3"

    # Single-clause read, then re-segment is idempotent over the API.
    one = client.get(f"/api/v1/clauses/{first['id']}", headers=_auth(token_a))
    assert one.status_code == 200
    assert one.json()["id"] == first["id"]
    assert one.json()["text_content"] == first["text_content"]
    again = client.post(f"/api/v1/documents/{VERSION_A_ID}/segment", headers=_auth(token_a))
    assert again.json()["clause_count"] == 3
    relisted = client.get(f"/api/v1/documents/{VERSION_A_ID}/clauses", headers=_auth(token_a))
    assert relisted.json()["total"] == 3


def test_unknown_clause_type_422_and_unknown_ids_404(client, token_a):
    """An unknown clause_type filter is a 422; unknown version and
    clause ids are 404."""
    resp = client.get(
        f"/api/v1/documents/{VERSION_A_ID}/clauses?clause_type=nope",
        headers=_auth(token_a),
    )
    assert resp.status_code == 422
    assert (
        client.get(f"/api/v1/documents/{uuid.uuid4()}/clauses", headers=_auth(token_a)).status_code
        == 404
    )
    assert (
        client.post(f"/api/v1/documents/{uuid.uuid4()}/segment", headers=_auth(token_a)).status_code
        == 404
    )
    assert client.get(f"/api/v1/clauses/{uuid.uuid4()}", headers=_auth(token_a)).status_code == 404

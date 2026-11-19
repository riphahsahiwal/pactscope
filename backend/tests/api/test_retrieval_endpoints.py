"""API tests for the M3-A retrieval endpoint (docs/m3/05 §5–§6).

GET /documents/{version_id}/clauses/search — covers: 401 without
a token; cross-tenant 404 (no existence leak, no text leak);
cross-document boundary (a search scoped to version A returns no
clause from version B, even in the same contract/tenant); happy
path with ranking order asserted; zero-result message; blank
``q`` → 422; determinism over HTTP (same request twice →
identical body); pagination after ranking. Fixture text is
synthetic; versions are made ready + segmented through the real
endpoints (the same pattern as the clause endpoint tests).
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import (
    CONTRACT_A_ID,
    USER_A_ID,
    VERSION_A_ID,
    _super_conn,
)

PAGE_A = (
    "1. Confidentiality\nEach party shall keep confidential information secret.\n\n"
    "2. Term\nThis agreement shall remain in effect for two years."
)
PAGE_B = "1. Payment\nThe buyer must pay interest on late amounts within thirty days."

VERSION_B_ID = uuid.UUID("d0c00000-0000-4000-8000-0000000000b1")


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
                (PAGE_A, str(VERSION_A_ID)),
            )
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                "sha256, extraction_status, created_by) VALUES "
                "(%s, %s, 2, 'pactscope-test', 'synthetic-a-v2.pdf', "
                "'application/pdf', 10, %s, 'ready', %s)",
                (str(VERSION_B_ID), str(CONTRACT_A_ID), "c" * 64, str(USER_A_ID)),
            )
            cur.execute(
                "INSERT INTO document_pages (id, document_version_id, page_number, "
                "text_content, extraction_quality) VALUES (gen_random_uuid(), %s, 1, %s, 'good')",
                (str(VERSION_B_ID), PAGE_B),
            )
    finally:
        conn.close()


@pytest.fixture()
def client(seeded_db, token_a):  # type: ignore[no-untyped-def]
    _make_ready()
    app_client = TestClient(create_app())
    for version_id in (VERSION_A_ID, VERSION_B_ID):
        resp = app_client.post(f"/api/v1/documents/{version_id}/segment", headers=_auth(token_a))
        assert resp.status_code == 200, resp.text
    return app_client


def _search(client, version_id, query, token, **params):  # type: ignore[no-untyped-def]
    return client.get(
        f"/api/v1/documents/{version_id}/clauses/search",
        params={"q": query, **params},
        headers=_auth(token),
    )


def test_unauthenticated_401(client, token_a):
    """No token → 401 UNAUTHENTICATED on the search endpoint."""
    assert client.get(f"/api/v1/documents/{VERSION_A_ID}/clauses/search?q=term").status_code == 401


def test_cross_tenant_404_no_leak(client, token_a, token_b):
    """User B searching user A's version gets 404 with no leak of
    the other tenant's clause text."""
    resp = _search(client, VERSION_A_ID, "confidential", token_b)
    assert resp.status_code == 404
    assert "Confidentiality" not in resp.text
    assert "confidential information" not in resp.text


def test_search_happy_path_ranking_and_hit_shape(client, token_a):
    """Ranked hits in score order, with the exact source reference
    on every hit (clause id, version id, page range, absolute
    offsets) and a snippet that is an exact substring of the stored
    text."""
    resp = _search(client, VERSION_A_ID, "confidential information secret", token_a)
    assert resp.status_code == 200
    body = resp.json()
    assert body["document_version_id"] == str(VERSION_A_ID)
    assert body["query"] == "confidential information secret"
    assert body["total"] == 1
    assert body["message"] is None
    hit = body["items"][0]
    assert hit["clause_number"] == "1"
    assert hit["match_kind"] == "exact_phrase"
    assert hit["score"] == 300 + 10 * 3
    assert hit["matched_terms"] == ["confidential", "information", "secret"]
    assert hit["start_page"] == 1 and hit["end_page"] == 1
    joined = PAGE_A
    assert joined[hit["start_char"] : hit["end_char"]] == hit["text_content"]
    assert joined[hit["match_start_char"] : hit["match_end_char"]] == hit["snippet"]
    assert hit["snippet"] in hit["text_content"]
    assert hit["start_char"] <= hit["match_start_char"] < hit["match_end_char"] <= hit["end_char"]


def test_search_ranks_phrase_above_terms(client, token_a):
    """A query matching two clauses ranks the exact-phrase hit
    first and the any-term hit second, with scores visible."""
    resp = _search(client, VERSION_A_ID, "shall remain in effect", token_a)
    assert resp.status_code == 200
    body = resp.json()
    # Clause 2 holds the phrase; clause 1 holds only "shall".
    assert body["total"] == 2
    assert [h["clause_number"] for h in body["items"]] == ["2", "1"]
    assert body["items"][0]["match_kind"] == "exact_phrase"
    assert body["items"][0]["score"] == 300 + 10 * 4
    assert body["items"][1]["match_kind"] == "any_term"
    assert body["items"][1]["score"] == 100 + 10 * 1
    assert body["items"][0]["score"] > body["items"][1]["score"]


def test_cross_document_boundary(client, token_a):
    """A search scoped to version A returns NO clause from version
    B — even though B is the same contract, same tenant, and holds
    the only clause mentioning interest."""
    resp = _search(client, VERSION_A_ID, "pay interest late amounts", token_a)
    assert resp.status_code == 200
    assert resp.json()["total"] == 0
    assert resp.json()["items"] == []
    assert resp.json()["message"] == "No clauses in this document version match the query."
    # The same query against version B finds its clause.
    resp_b = _search(client, VERSION_B_ID, "pay interest late amounts", token_a)
    assert resp_b.status_code == 200
    assert resp_b.json()["total"] == 1
    assert resp_b.json()["items"][0]["clause_number"] == "1"
    assert resp_b.json()["items"][0]["document_version_id"] == str(VERSION_B_ID)


def test_zero_results_plain_statement(client, token_a):
    """Zero matches is an empty list plus a plain statement — never
    a fabricated snippet."""
    resp = _search(client, VERSION_A_ID, "arbitration mediation sydney", token_a)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 0
    assert body["items"] == []
    assert body["message"] == "No clauses in this document version match the query."
    assert "arbitration" not in str(body["items"])


def test_blank_query_422_and_unknown_version_404(client, token_a):
    """A blank query is a 422; an unknown version id is a 404."""
    resp = _search(client, VERSION_A_ID, "   ", token_a)
    assert resp.status_code == 422
    resp = _search(client, uuid.uuid4(), "term", token_a)
    assert resp.status_code == 404


def test_search_determinism_over_http(client, token_a):
    """The same request twice returns a byte-identical body."""
    first = _search(client, VERSION_A_ID, "confidential information", token_a)
    second = _search(client, VERSION_A_ID, "confidential information", token_a)
    assert first.status_code == 200 == second.status_code
    assert first.content == second.content


def test_pagination_applies_after_ranking(client, token_a):
    """limit/offset page through the ranked list in stable order:
    page 1 then page 2 cover the same hits in the same order."""
    full = _search(client, VERSION_A_ID, "agreement", token_a).json()
    assert full["total"] == 1  # only clause 2 mentions "agreement"
    page1 = _search(client, VERSION_A_ID, "agreement", token_a, limit=1, offset=0).json()
    assert [h["id"] for h in page1["items"]] == [full["items"][0]["id"]]
    assert page1["total"] == full["total"]
    page2 = _search(client, VERSION_A_ID, "agreement", token_a, limit=1, offset=1).json()
    assert page2["items"] == []
    assert page2["total"] == full["total"]

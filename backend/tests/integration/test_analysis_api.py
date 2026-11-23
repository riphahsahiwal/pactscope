"""Integration tests for the risk-analysis API (M3-B workstream
C2, docs/m3/07 §8.3, docs/API.md §5/§8/§9).

Covers the five endpoints: POST /contracts/{id}/analyze
(happy path + 401/404/409/422 codes), GET /analysis-runs/{id},
GET /contracts/{id}/findings (server-side filtering,
pagination, stale excluded by default, explicit stale view),
GET /findings/{id}, GET /analysis-runs/{id}/outcomes.
All checks run through the TestClient as ``pactscope_app``.
Fixture text is synthetic.
"""

import uuid

from tests.conftest import (
    CONTRACT_A_ID,
    VERSION_A_ID,
)
from tests.integration.test_analysis_gate import (
    PAGE_X,
    _app_session,
    _segment_version_a,
    _set_custom_pages,
)
from tests.integration.test_analysis_runs import _insert_clause_row


def _auth(token):  # type: ignore[no-untyped-def]
    return {"Authorization": f"Bearer {token}"}


def _analyze_body(version_id=VERSION_A_ID, purpose="evaluation"):  # type: ignore[no-untyped-def]
    return {"document_version_id": str(version_id), "purpose": purpose}


def _setup_completed_run(api_client, token_a):  # type: ignore[no-untyped-def]
    """Segment + analyse via the API; returns (run, findings)."""
    response = api_client.post(
        f"/api/v1/contracts/{CONTRACT_A_ID}/analyze",
        json=_analyze_body(),
        headers=_auth(token_a),
    )
    assert response.status_code == 200, response.text
    run = response.json()
    assert run["status"] == "completed"
    findings = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/findings",
        headers=_auth(token_a),
    )
    assert findings.status_code == 200, findings.text
    return run, findings.json()


def test_analyze_happy_path(api_client, token_a, seeded_db):
    """POST /analyze runs synchronously and returns 200 with the
    completed run + summary."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
    finally:
        db.close()
    response = api_client.post(
        f"/api/v1/contracts/{CONTRACT_A_ID}/analyze",
        json=_analyze_body(),
        headers=_auth(token_a),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["rule_version"] == "m3b-rules-4"  # M3-C-R3 rule fixes (C3, F-17)
    assert body["classifier_version"] == "m2c-rules-7"  # M3-C-R3 classifier fixes
    assert body["taxonomy_version"] == "0.2"
    assert body["rubric_version"] == "0.1"
    assert body["verifier_version"] == "evidence-verifier-1"
    assert body["run_purpose"] == "evaluation"
    assert body["completed_at"] is not None
    assert body["summary"]["candidates_persisted"] == 6
    assert body["summary"]["rejected_verification"] == 0
    assert body["summary"]["abstentions"] == 5


def test_analyze_unauthenticated(api_client, seeded_db):
    """POST /analyze without a token is 401."""
    response = api_client.post(f"/api/v1/contracts/{CONTRACT_A_ID}/analyze", json=_analyze_body())
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_analyze_cross_tenant_is_404(api_client, token_a, token_b, seeded_db):
    """POST /analyze on another tenant's contract is 404."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
    finally:
        db.close()
    response = api_client.post(
        f"/api/v1/contracts/{CONTRACT_A_ID}/analyze",
        json=_analyze_body(),
        headers=_auth(token_b),
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_analyze_not_segmented_is_409(api_client, token_a, seeded_db):
    """POST /analyze on an unsegmented version is 409 NOT_SEGMENTED."""
    response = api_client.post(
        f"/api/v1/contracts/{CONTRACT_A_ID}/analyze",
        json=_analyze_body(),
        headers=_auth(token_a),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NOT_SEGMENTED"


def test_analyze_review_purpose_is_422(api_client, token_a, seeded_db):
    """POST /analyze with purpose=review is 422 REVIEW_NOT_COMPLETE."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
    finally:
        db.close()
    response = api_client.post(
        f"/api/v1/contracts/{CONTRACT_A_ID}/analyze",
        json=_analyze_body(purpose="review"),
        headers=_auth(token_a),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "REVIEW_NOT_COMPLETE"


def test_analyze_unknown_classifier_is_422(api_client, token_a, seeded_db):
    """POST /analyze on clauses with an unknown classifier version
    is 422 CLASSIFIER_VERSION_UNKNOWN."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _insert_clause_row(VERSION_A_ID, 0, PAGE_X[:50], 0, 50, "m9-rules-9")
    finally:
        db.close()
    response = api_client.post(
        f"/api/v1/contracts/{CONTRACT_A_ID}/analyze",
        json=_analyze_body(),
        headers=_auth(token_a),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CLASSIFIER_VERSION_UNKNOWN"


def test_get_run_happy_and_cross_tenant(api_client, token_a, token_b, seeded_db):
    """GET /analysis-runs/{id}: happy path + 404 cross-tenant."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
    finally:
        db.close()
    run, _ = _setup_completed_run(api_client, token_a)
    response = api_client.get(f"/api/v1/analysis-runs/{run['id']}", headers=_auth(token_a))
    assert response.status_code == 200
    assert response.json()["id"] == run["id"]
    assert response.json()["summary"]["candidates_persisted"] == 6
    cross = api_client.get(f"/api/v1/analysis-runs/{run['id']}", headers=_auth(token_b))
    assert cross.status_code == 404
    unknown = api_client.get(f"/api/v1/analysis-runs/{uuid.uuid4()}", headers=_auth(token_a))
    assert unknown.status_code == 404


def test_findings_list_filters_and_pagination(api_client, token_a, seeded_db):
    """GET /findings: server-side filtering + pagination, with the
    review-priority display form and the disclaimer on every view."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
    finally:
        db.close()
    run, listed = _setup_completed_run(api_client, token_a)
    assert listed["total"] == 6
    assert len(listed["items"]) == 6
    assert listed["disclaimer"] == "Automated review suggestion; not legal advice."
    assert listed["disclaimer_provisional"] is True
    assert "does not replace legal advice" in listed["disclaimer_full"]
    for item in listed["items"]:
        assert item["review_priority"] == f"Review priority: {item['severity']}"
        assert item["disclaimer"] == "Automated review suggestion; not legal advice."
        assert all(span["verification_status"] == "verified" for span in item["evidence"])
        assert item["evidence_verification_status"] == "verified"
    critical = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/findings?severity=critical",
        headers=_auth(token_a),
    ).json()
    assert critical["total"] == 1
    assert critical["items"][0]["rule_id"] == "m3b-liability_cap-04"
    assert len(critical["items"][0]["evidence"]) == 3
    indemnity = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/findings?risk_category=indemnity_scope",
        headers=_auth(token_a),
    ).json()
    assert indemnity["total"] == 3
    by_rule = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/findings?rule_id=m3b-payment_terms-01",
        headers=_auth(token_a),
    ).json()
    assert by_rule["total"] == 1
    page1 = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/findings?limit=2&offset=0",
        headers=_auth(token_a),
    ).json()
    page2 = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/findings?limit=2&offset=2",
        headers=_auth(token_a),
    ).json()
    assert page1["total"] == 6 and len(page1["items"]) == 2
    assert len(page2["items"]) == 2
    assert page1["items"][0]["id"] != page2["items"][0]["id"]
    bad = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/findings?severity=bogus",
        headers=_auth(token_a),
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR"


def test_findings_list_excludes_stale_by_default(api_client, token_a, seeded_db):
    """The findings list excludes stale findings by default; an
    explicit candidate_status=stale returns the historical view."""
    from tests.conftest import _super_conn

    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
    finally:
        db.close()
    run, listed = _setup_completed_run(api_client, token_a)
    stale_id = listed["items"][0]["id"]
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE risk_findings SET candidate_status = 'stale', "
                "invalidation_reason = 'RESEGMENTED' WHERE id = %s",
                (stale_id,),
            )
    finally:
        conn.close()
    default = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/findings",
        headers=_auth(token_a),
    ).json()
    assert default["total"] == 5
    assert all(item["id"] != stale_id for item in default["items"])
    historical = api_client.get(
        f"/api/v1/contracts/{CONTRACT_A_ID}/findings?candidate_status=stale",
        headers=_auth(token_a),
    ).json()
    assert historical["total"] == 1
    assert historical["items"][0]["id"] == stale_id
    assert historical["items"][0]["invalidation_reason"] == "RESEGMENTED"


def test_get_finding_happy_and_cross_tenant(api_client, token_a, token_b, seeded_db):
    """GET /findings/{id}: detail + evidence, 404 cross-tenant."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
    finally:
        db.close()
    run, listed = _setup_completed_run(api_client, token_a)
    finding_id = next(
        item["id"] for item in listed["items"] if item["rule_id"] == "m3b-liability_cap-04"
    )
    response = api_client.get(f"/api/v1/findings/{finding_id}", headers=_auth(token_a))
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == finding_id
    assert body["severity"] == "critical"
    assert body["review_priority"] == "Review priority: critical"
    assert body["candidate_status"] == "proposed"
    assert body["invalidation_reason"] is None
    assert body["source_method"] == "rule"
    assert body["classifier_version"] == "m2c-rules-7"  # M3-C-R3 classifier fixes
    assert body["document_version_id"] == str(VERSION_A_ID)
    assert len(body["evidence"]) == 3
    assert all(span["verification_status"] == "verified" for span in body["evidence"])
    assert body["disclaimer"] == "Automated review suggestion; not legal advice."
    cross = api_client.get(f"/api/v1/findings/{finding_id}", headers=_auth(token_b))
    assert cross.status_code == 404
    unknown = api_client.get(f"/api/v1/findings/{uuid.uuid4()}", headers=_auth(token_a))
    assert unknown.status_code == 404


def test_get_run_outcomes(api_client, token_a, token_b, seeded_db):
    """GET /analysis-runs/{id}/outcomes: per-rule counts +
    per-category abstention rates, content-free, 404 cross-tenant."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
    finally:
        db.close()
    run, _ = _setup_completed_run(api_client, token_a)
    response = api_client.get(f"/api/v1/analysis-runs/{run['id']}/outcomes", headers=_auth(token_a))
    assert response.status_code == 200
    body = response.json()
    assert body["run_id"] == run["id"]
    assert body["candidates"] == 6
    assert body["abstentions"] == 5
    assert body["rejected_verification"] == 0
    per_rule = {entry["rule_id"]: entry for entry in body["per_rule"]}
    assert per_rule["m3b-liability_cap-04"]["candidates"] == 1
    assert per_rule["m3b-liability_cap-01"]["abstentions"] == 1
    rates = body["per_category_abstention_rates"]
    assert rates["payment_terms"] == 0.75  # 3 abstentions / (1 + 3) outcomes
    assert rates["liability_cap"] == 0.5  # 2 / (2 + 2)
    assert rates["indemnity_scope"] == 0.0
    cross = api_client.get(f"/api/v1/analysis-runs/{run['id']}/outcomes", headers=_auth(token_b))
    assert cross.status_code == 404


def test_no_decisions_endpoint(api_client, token_a, seeded_db):
    """No approval/rejection decision endpoint exists in M3-B
    (founder §8): POST /findings/{id}/decisions is not routed."""
    db = _app_session()
    try:
        _set_custom_pages([PAGE_X])
        _segment_version_a(db)
    finally:
        db.close()
    run, listed = _setup_completed_run(api_client, token_a)
    response = api_client.post(
        f"/api/v1/findings/{listed['items'][0]['id']}/decisions",
        json={"decision": "accept"},
        headers=_auth(token_a),
    )
    assert response.status_code == 404

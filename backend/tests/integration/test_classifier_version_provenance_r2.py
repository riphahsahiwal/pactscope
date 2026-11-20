"""Version provenance for the M3-B-R2 classifier bump (workstream C,
docs/m3/20 §7).

Previously persisted findings keep the classifier version they were
produced with; a re-run under the new version produces NEW findings
and never silently rewrites old ones. The second test first pinned
the P-02 gate (422 ``CLASSIFIER_VERSION_UNKNOWN``) while workstream
D's registration was pending; D has now added ``"m2c-rules-2"`` to
``risk_rules.KNOWN_CLASSIFIER_VERSIONS``, so it asserts the new run
instead (docs/m3/20 §8).

Setup follows ``test_resegmentation_invalidation.py`` exactly:
segment version A, run a REAL analysis, then re-segment. All checks
run as ``pactscope_app``; tests are SERIAL. Fixture text is synthetic.
"""

from sqlalchemy import select

from app.auth.dependencies import CurrentUser
from app.database.tenant import set_tenant_context
from app.models.tables import Clause
from app.services import clause_service
from tests.conftest import ORG_A_ID, USER_A_EMAIL, USER_A_ID, VERSION_A_ID
from tests.integration.test_evidence_verifier import _segment_a
from tests.integration.test_resegmentation_invalidation import (
    _app_session,
    _create_findings,
    _findings,
)


def _user_a() -> CurrentUser:
    return CurrentUser(user_id=USER_A_ID, email=USER_A_EMAIL, organization_ids=(ORG_A_ID,))


def _clause_versions(db):  # type: ignore[no-untyped-def]
    set_tenant_context(db, USER_A_ID)
    return sorted(
        {
            c.classifier_version
            for c in db.execute(select(Clause).where(Clause.document_version_id == VERSION_A_ID))
            .scalars()
            .all()
        }
    )


def test_old_findings_keep_version_after_v2_resegmentation(seeded_db, monkeypatch):
    """Persist under m2c-rules-1, re-segment under m2c-rules-2: the
    old finding rows keep their version (never rewritten) and go
    ``stale``/``RESEGMENTED`` with clause links nulled; the new
    clause rows carry ``m2c-rules-2``."""
    db = _app_session()
    try:
        # Old version: the real segmenter, pinned to v1 the same way
        # the classifier-version-change test pins it.
        monkeypatch.setattr(clause_service, "ACTIVE_CLASSIFIER_VERSION", "m2c-rules-1")
        first = _segment_a(db)
        assert first, "no clauses segmented under v1"
        assert all(c.classifier_version == "m2c-rules-1" for c in first)
        _, finding_ids, _ = _create_findings(db)
        old = {
            f.id: (f.classifier_version, f.rule_id, f.rule_version, f.title) for f in _findings(db)
        }
        assert old, "analysis produced no findings under v1"
        assert all(v[0] == "m2c-rules-1" for v in old.values())

        # New version: restore ACTIVE (now m2c-rules-2) and re-segment
        # with the real segmenter.
        monkeypatch.setattr(clause_service, "ACTIVE_CLASSIFIER_VERSION", "m2c-rules-2")
        _, second = clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert second, "no clauses segmented under v2"
        assert all(c.classifier_version == "m2c-rules-2" for c in second)
        assert _clause_versions(db) == ["m2c-rules-2"]

        # Old rows: same ids, same version fields — never rewritten.
        # Only the lifecycle state changed, per the founder rule.
        after = {f.id: f for f in _findings(db)}
        assert set(after) == set(finding_ids) == set(old)
        for fid, (version, rule_id, rule_version, title) in old.items():
            f = after[fid]
            assert f.classifier_version == version == "m2c-rules-1"
            assert (f.rule_id, f.rule_version, f.title) == (rule_id, rule_version, title)
            assert f.candidate_status == "stale"
            assert f.invalidation_reason == "RESEGMENTED"
            assert f.primary_clause_id is None
    finally:
        db.close()


def test_new_analysis_run_under_v2_creates_new_versioned_findings(seeded_db, monkeypatch):
    """After re-segmentation under ``m2c-rules-2``, a new analysis
    run succeeds (D has registered the version, so P-02 no longer
    fails closed) and produces NEW findings carrying
    ``m2c-rules-2`` — the old rows keep their ids and version
    fields and go ``stale``/``RESEGMENTED`` with clause links
    nulled. This replaces the earlier P-02 pin test (docs/m3/20
    §8)."""
    db = _app_session()
    try:
        monkeypatch.setattr(clause_service, "ACTIVE_CLASSIFIER_VERSION", "m2c-rules-1")
        _segment_a(db)
        _, finding_ids, _ = _create_findings(db)
        assert finding_ids
        old = {
            f.id: (f.classifier_version, f.rule_id, f.rule_version, f.title) for f in _findings(db)
        }
        assert all(v[0] == "m2c-rules-1" for v in old.values())

        monkeypatch.setattr(clause_service, "ACTIVE_CLASSIFIER_VERSION", "m2c-rules-2")
        clause_service.segment_version(db, _user_a(), VERSION_A_ID)
        assert _clause_versions(db) == ["m2c-rules-2"]

        # New run under v2: new run id, new finding rows, new
        # version — not an idempotent return of the old run (the
        # fingerprint covers the classifier version and the clause
        # set, which re-segmentation replaced).
        _, new_finding_ids, _ = _create_findings(db)
        assert new_finding_ids
        assert not set(new_finding_ids) & set(finding_ids)
        set_tenant_context(db, USER_A_ID)
        new = {f.id: f for f in _findings(db) if f.id in set(new_finding_ids)}
        assert all(f.classifier_version == "m2c-rules-2" for f in new.values())
        assert all(f.candidate_status == "proposed" for f in new.values())

        # Old rows: same ids, same version fields — never rewritten.
        after = {f.id: f for f in _findings(db)}
        assert set(finding_ids) <= set(after)
        for fid, (version, rule_id, rule_version, title) in old.items():
            f = after[fid]
            assert f.classifier_version == version == "m2c-rules-1"
            assert (f.rule_id, f.rule_version, f.title) == (rule_id, rule_version, title)
            assert f.candidate_status == "stale"
            assert f.invalidation_reason == "RESEGMENTED"
            assert f.primary_clause_id is None
    finally:
        db.close()

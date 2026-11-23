"""M3-B-R2 workstream B: end-to-end evaluation + error analysis (corpus author).

Evaluates the risk rules against the independently authored
``m3b-r2-eval-1`` dataset at TWO levels, per ``docs/m3/07`` §9 and
``docs/m3/14-m3b-evaluation.md`` (same two-level methodology as M3-B
and M3-B-R1):

- GOLD level (rule behaviour on correctly specified synthetic gold
  clauses): clause inputs are built from the manifest's gold
  annotations — correct clause type, correct spans, correct text,
  correct clause number and heading taken DIRECTLY from the manifest
  (schema 0.2 carries authored ``clause_number``/``heading``; no
  regex-parsing of numbers from text) — the same reconstruction the
  integrity test (``test_m3b_r2_dataset.py``) uses. ``evaluate_rules``
  runs on them; matching is mechanical (same category AND same
  clause-id SET; severity NOT part of the match).
- END-TO-END level (the real pipeline): for each contract the REAL
  extraction (``parse_document``) + the REAL segmentation
  (``clause_service.segment_version`` — the same function the API's
  segment endpoint calls) + the REAL persistence gate
  (``analysis.run_analysis``) run over the fixture file. No HTTP
  upload is used, so the 10 uploads/hour/user quota is never
  touched; every step below the HTTP layer is the production code
  path (the upload worker runs ``parse_document`` on the stored
  file, the API segment endpoint calls ``segment_version``).

FROZEN THRESHOLDS (unchanged from M3-B; written here and in
``docs/m3/19-m3b-r2-evaluation-corpus.md`` §1 BEFORE any gate run):
overall precision >= 0.80; overall recall >= 0.60; overall FDP <=
0.20; per-category FDP <= 0.30 for adequately supported categories;
evidence-verification rejection <= 0.05; incorrectly verified refs
= 0; cross-tenant leakage = 0; stale-as-current = 0. FDP =
FP/(TP+FP). Abstention threshold UNSET — abstentions + coverage are
reported per category, never gated.

VERSION SELECTION (parameterized, never hard-coded): the classifier
version and the rule-set version are read from the environment at
import time — ``PACTSCOPE_M3B_R2_CLASSIFIER_VERSION`` (default
``m2c-rules-7``) and ``PACTSCOPE_M3B_R2_RULE_VERSION`` (default
``m3b-rules-4``). The defaults track the versions installed on this
branch (updated when the active classifier bumped to
``m2c-rules-3`` in M3-C and to ``m2c-rules-4`` in M3-C-R1 and to
``m2c-rules-5`` in M3-C-R2 and to ``m2c-rules-6`` in M3-C-R3 and to
``m2c-rules-7`` in M3-C-R3 workstream C2, and when the rule version
bumped to ``m3b-rules-4`` in M3-C-R3 workstream C3; the
R2 gate itself ran with
``m2c-rules-2`` / ``m3b-rules-3`` selected explicitly via the env
vars) — the harness itself cannot conjure a
version that is not installed, and it FAILS LOUDLY (before any
evaluation) when the requested versions do not match what is
installed:

- the requested rule version must equal the installed
  ``risk_rules.RULE_SET_VERSION``;
- the requested classifier version must be registered in
  ``risk_rules.KNOWN_CLASSIFIER_VERSIONS`` (``evaluate_rules`` and
  ``run_analysis`` reject unregistered versions, A-07/P-02);
- for any test that segments (end-to-end level and the scenario
  tests), the requested classifier version must equal the installed
  ``segmentation.ACTIVE_CLASSIFIER_VERSION`` (``segment_version``
  always emits the active version; the gate cannot segment with a
  version the segmenter does not emit).

The selected versions are printed in the run header and recorded in
the results JSON, so a result is never read without knowing which
code produced it. The dataset was authored against
``m3b-rules-2`` (recorded in the manifest); evaluating a newer rule
set against it is the point of the parameterization, not a
contradiction — the manifest pins the authored-against version, the
results JSON pins the evaluated version.

Upstream errors are NOT hidden: the 52 deliberately recorded
upstream-classification-error cases are attributed per FP/FN
(segmenter's actual label vs the gold label), and the end-to-end
gap vs gold level is split into upstream error vs rule error.

TEST is evaluated ONCE at the gate (``test_m3b_r2_gold_test`` /
``test_m3b_r2_e2e_test``, both gated behind
``PACTSCOPE_RUN_M3B_R2_EVAL=1`` and skipped without it). No
threshold, label, or harness change is made after seeing TEST
results except to fix a harness bug, and any such fix is re-run on
DEV first and documented in ``docs/m3/19``. The ``m2a``–``m2d-eval-1``
corpora are NOT used here at all, and neither are the spent
``m3b-eval-1`` / ``m3b-r1-eval-1`` corpora (see
``test_no_m2_or_m3b_corpora_used``).

Results are printed (``pytest -s``) AND written as JSON to
``<repo>/.tmp/m3b-r2-eval-results.json`` so the evaluation author can
transcribe the exact tables into ``docs/m3/19``. The JSON file is
scratch, not a deliverable.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.auth.dependencies import CurrentUser
from app.database.session import get_session_factory
from app.database.tenant import set_tenant_context
from app.repositories import clauses as clauses_repo
from app.repositories import documents as documents_repo
from app.repositories import risk as risk_repo
from app.services import analysis as analysis_service
from app.services import clause_service
from app.services import risk_rules as risk_rules_module
from app.services import segmentation as segmentation_module
from app.services.evidence import build_reference, verify_evidence
from app.services.extraction import parse_document
from app.services.risk_rules import evaluate_rules
from app.services.segmentation import join_pages
from tests.conftest import (
    ORG_A_ID,
    ORG_B_ID,
    USER_A_EMAIL,
    USER_A_ID,
    USER_B_EMAIL,
    USER_B_ID,
    _super_conn,
)
from tests.evaluation.m3b_r2_metrics import (
    CategoryMetrics,
    EmittedKey,
    GoldKey,
    dedup_emitted,
    match_emitted_to_gold,
    table_lines,
)
from tests.evaluation.test_m3b_r2_dataset import (
    ACTIVE_CATEGORIES,
    FIXTURES,
    load_manifest,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
RESULTS_JSON = REPO_ROOT / ".tmp" / "m3b-r2-eval-results.json"

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# Deterministic UUID namespace for evaluation-owned rows, so a re-run
# of the harness addresses the same contract/version ids. MUST differ
# from the M3-B namespace (5b3b0000-...-0000000000f1) and the R1
# namespace (...f2): R2 rows must never collide with M3-B or R1
# evaluation rows in a shared test DB.
EVAL_NS = uuid.UUID("5b3b0000-0000-4000-8000-0000000000f3")

# Version selection (see the module docstring): env vars, never
# hard-coded. Defaults are the versions installed on this branch
# (m2c-rules-7 / m3b-rules-4, rule default bumped by the F-17
# coordinator 2026-11-23, classifier bumped by M3-C-R3 workstream C2;
# R2's workstreams C/D landed m2c-rules-2); the gate
# sets them explicitly via the env vars, so the gate run is
# unaffected by these defaults. CI runs without env vars, so the
# defaults MUST match the installed versions or the ungated DEV /
# scenario tests fail the version guard below.
# Amendment 2026-11-23 (F-17 coordinator): rule default
# ``m3b-rules-3`` -> ``m3b-rules-4`` to follow the installed version
# (precedent: commit afe1658, "harness defaults follow the installed
# versions"). The manifest pin (``rule_set_version == "m3b-rules-3"``)
# is the authored-against version and is NOT amended. Note: the
# Amendment 2026-11-23 (F-19 workstream A, D-11): the engine now
# dispatches ``m3b-rules-3`` / ``m3b-rules-4`` (``KNOWN_RULE_SET_VERSIONS``),
# so this harness regains its authored version (``m3b-rules-3``) via the
# env var above; the default stays ``m3b-rules-4`` and the manifest
# pin (authored-against ``m3b-rules-3``) is untouched.
CLASSIFIER = os.environ.get("PACTSCOPE_M3B_R2_CLASSIFIER_VERSION", "m2c-rules-7")
RULE_VERSION = os.environ.get("PACTSCOPE_M3B_R2_RULE_VERSION", "m3b-rules-4")

# Gate env var: TEST tests run ONLY when this is set to "1"
# (coordinator's gate run). Same pattern as PACTSCOPE_RUN_M3B_R1_EVAL.
GATE_ENV_VAR = "PACTSCOPE_RUN_M3B_R2_EVAL"
GATE_SKIP_REASON = (
    "M3-B-R2 TEST evaluation runs ONCE, explicitly, after the corpus "
    "is final, on the coordinator's go-ahead. Set "
    "PACTSCOPE_RUN_M3B_R2_EVAL=1 to run it."
)


# ---------------------------------------------------------------------------
# Version preconditions (fail loudly, before any evaluation)
# ---------------------------------------------------------------------------


def _require_rule_version() -> None:
    """The requested rule version must be a dispatched version.

    D-11 (F-19 workstream A): the engine dispatches by version
    (``risk_rules.KNOWN_RULE_SET_VERSIONS``), so a harness may pin
    its authored version (``m3b-rules-3``) via the env var and the
    run actually executes it — the recorded version is the
    dispatched version. An unregistered version fails here,
    before any evaluation.
    """
    known = risk_rules_module.KNOWN_RULE_SET_VERSIONS
    assert RULE_VERSION in known, (
        f"requested rule version {RULE_VERSION!r} is not registered "
        "in risk_rules.KNOWN_RULE_SET_VERSIONS "
        f"{known}: set the PACTSCOPE_*_RULE_VERSION env var to a "
        "registered version."
    )


def _require_classifier_registered() -> None:
    """The requested classifier version must be known to the rules.

    ``evaluate_rules`` (A-07) and ``run_analysis`` (P-02) both reject
    an unregistered classifier version, so a run that passed an
    unregistered version would die mid-evaluation with a confusing
    error. Fail here instead, naming the gap.
    """
    known = risk_rules_module.KNOWN_CLASSIFIER_VERSIONS
    assert CLASSIFIER in known, (
        f"requested classifier version {CLASSIFIER!r} is not registered "
        f"in risk_rules.KNOWN_CLASSIFIER_VERSIONS {known}: "
        "evaluate_rules/run_analysis will reject it. Set "
        "PACTSCOPE_M3B_R2_CLASSIFIER_VERSION to a registered version, "
        "or wait for workstreams C/D to register the new classifier."
    )


def _require_classifier_active() -> None:
    """The requested classifier version must be the segmenter's active one.

    ``segment_version`` always emits ``ACTIVE_CLASSIFIER_VERSION``;
    the end-to-end level cannot segment with any other version, and
    ``run_analysis`` would then reject the rows (P-02).
    """
    active = segmentation_module.ACTIVE_CLASSIFIER_VERSION
    assert active == CLASSIFIER, (
        f"requested classifier version {CLASSIFIER!r} != segmenter "
        f"ACTIVE_CLASSIFIER_VERSION {active!r}: end-to-end cannot "
        "segment with the requested version. Set "
        f"PACTSCOPE_M3B_R2_CLASSIFIER_VERSION={active!r} to run the "
        "installed segmenter, or wait for workstreams C/D."
    )


def _require_versions_for_gold() -> None:
    """Preconditions for the GOLD level (no segmentation involved)."""
    _require_rule_version()
    _require_classifier_registered()


def _require_versions_for_e2e() -> None:
    """Preconditions for the END-TO-END level and scenario tests."""
    _require_rule_version()
    _require_classifier_registered()
    _require_classifier_active()


# ---------------------------------------------------------------------------
# Manifest / gold-input construction
# ---------------------------------------------------------------------------


def _gold_clause(manifest_clause: dict, ordinal: int) -> SimpleNamespace:
    """One gold clause input: correct type, spans, text (integrity-test
    reconstruction), high confidence (correctly specified), no rival
    (the manifest records rivals per annotation, not per clause).

    Clause number and heading come DIRECTLY from the manifest
    (schema 0.2): ``clause_number`` is None for the two
    unnumbered-heading contracts and ``heading`` is None for
    non-first sub-clauses — both pass through as-is, which is what
    the engine expects (``_cross_ref_to`` returns False for a None
    target; ``operative_text`` keeps the full text for a None
    heading)."""
    return SimpleNamespace(
        id=uuid.uuid5(EVAL_NS, manifest_clause["id"]),
        clause_type=manifest_clause["label"],
        classification_confidence="high",
        secondary_candidate=None,
        text_content=manifest_clause["expected_text"],
        start_char=manifest_clause["start_char"],
        end_char=manifest_clause["end_char"],
        start_page=manifest_clause["start_page"],
        end_page=manifest_clause["end_page"],
        parent_clause_id=None,
        ordinal=ordinal,
        clause_number=manifest_clause["clause_number"],
        heading=manifest_clause["heading"],
    )


def _gold_inputs(contract: dict) -> tuple[list[SimpleNamespace], list[SimpleNamespace]]:
    clauses = [_gold_clause(c, i) for i, c in enumerate(contract["clauses"])]
    pages = [
        SimpleNamespace(page_number=i + 1, extraction_quality="good")
        for i in range(contract["page_count"])
    ]
    return clauses, pages


def _gold_keys(contract: dict) -> list[GoldKey]:
    return [
        GoldKey(
            category=ann["category"],
            clause_ids=frozenset(ann["clause_ids"]),
            severity=ann["severity"],
            annotation_id=ann["id"],
        )
        for ann in contract["risk_annotations"]
    ]


# ---------------------------------------------------------------------------
# Metric assembly (shared by gold and end-to-end levels)
# ---------------------------------------------------------------------------


def _assemble_metrics(
    split: str,
    level: str,
    per_contract: list[dict],
    *,
    raw_candidates_by_cat: dict[str, int],
    abstentions_by_cat: dict[str, int],
    rejected_by_cat: dict[str, int],
    attempted_by_cat: dict[str, int],
) -> tuple[list[CategoryMetrics], CategoryMetrics, dict]:
    """Build per-category + overall metrics from per-contract matches."""
    manifest = load_manifest()
    rows: list[CategoryMetrics] = []
    detail: dict[str, dict] = {}
    for cat in ACTIVE_CATEGORIES:
        tp = sum(c["tp"][cat] for c in per_contract)
        fp = sum(c["fp"][cat] for c in per_contract)
        fn = sum(c["fn"][cat] for c in per_contract)
        support = sum(
            1
            for cid in manifest["splits"][split]
            for ann in manifest["contracts"][cid]["risk_annotations"]
            if ann["category"] == cat
        )
        hn_total = sum(
            1
            for cid in manifest["splits"][split]
            for hn in manifest["contracts"][cid]["hard_negatives"]
            if hn["category"] == cat
        )
        hn_emitted = sum(c["hn_emitted"][cat] for c in per_contract)
        rows.append(
            CategoryMetrics(
                category=cat,
                tp=tp,
                fp=fp,
                fn=fn,
                support=support,
                hard_negatives_total=hn_total,
                hard_negatives_emitted=hn_emitted,
                raw_candidates=raw_candidates_by_cat.get(cat, 0),
                abstentions=abstentions_by_cat.get(cat, 0),
                rejected=rejected_by_cat.get(cat, 0),
                attempted=attempted_by_cat.get(cat, 0),
            )
        )
        detail[cat] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "support": support,
            "hn_emitted": hn_emitted,
            "hn_total": hn_total,
        }
    overall = CategoryMetrics(
        category="OVERALL",
        tp=sum(r.tp for r in rows),
        fp=sum(r.fp for r in rows),
        fn=sum(r.fn for r in rows),
        support=sum(r.support for r in rows),
        hard_negatives_total=sum(r.hard_negatives_total for r in rows),
        hard_negatives_emitted=sum(r.hard_negatives_emitted for r in rows),
        raw_candidates=sum(raw_candidates_by_cat.values()),
        abstentions=sum(abstentions_by_cat.values()),
        rejected=sum(rejected_by_cat.values()),
        attempted=sum(attempted_by_cat.values()),
    )
    return rows, overall, detail


def _print_and_store(split: str, level: str, rows, overall, extra: dict) -> None:
    title = (
        f"M3-B-R2 {level} — {split.upper()}  "
        f"(classifier {CLASSIFIER} / rules {RULE_VERSION}; "
        "FDP = FP/(TP+FP); precision = 1 - FDP)"
    )
    for line in table_lines(rows, title, overall=overall):
        print(line)
    print(
        f"raw candidates: {overall.raw_candidates}  "
        f"distinct emitted keys: {overall.tp + overall.fp}  "
        f"abstentions: {overall.abstentions}  "
        f"rejected at gate: {overall.rejected}/{overall.attempted}  "
        f"severity agreements: {extra.get('severity_agreements')} "
        f"of {overall.tp} TPs"
    )
    RESULTS_JSON.parent.mkdir(exist_ok=True)
    stored = {}
    if RESULTS_JSON.exists():
        stored = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
    stored[f"{split}:{level}"] = {
        "versions": {
            "classifier_version": CLASSIFIER,
            "rule_version": RULE_VERSION,
        },
        "overall": {
            "tp": overall.tp,
            "fp": overall.fp,
            "fn": overall.fn,
            "support": overall.support,
            "precision": overall.precision,
            "recall": overall.recall,
            "f1": overall.f1,
            "fdp": overall.fdp,
            "rejection_rate": overall.rejection_rate,
            "abstention_rate": overall.abstention_rate,
            "coverage": overall.coverage,
            "raw_candidates": overall.raw_candidates,
            "abstentions": overall.abstentions,
            "rejected": overall.rejected,
            "attempted": overall.attempted,
            "hn_emitted": overall.hard_negatives_emitted,
            "hn_total": overall.hard_negatives_total,
        },
        "per_category": {
            r.category: {
                "tp": r.tp,
                "fp": r.fp,
                "fn": r.fn,
                "support": r.support,
                "precision": r.precision,
                "recall": r.recall,
                "f1": r.f1,
                "fdp": r.fdp,
                "rejection_rate": r.rejection_rate,
                "abstention_rate": r.abstention_rate,
                "coverage": r.coverage,
                "raw_candidates": r.raw_candidates,
                "abstentions": r.abstentions,
                "rejected": r.rejected,
                "attempted": r.attempted,
                "hn_emitted": r.hard_negatives_emitted,
                "hn_total": r.hard_negatives_total,
            }
            for r in rows
        },
        "extra": extra,
    }
    RESULTS_JSON.write_text(json.dumps(stored, indent=2), encoding="utf-8")


def _hn_emitted_for_contract(contract: dict, emitted_keys: list[EmittedKey]) -> dict[str, int]:
    """Hard negatives (incorrectly) emitted, per category.

    A hard negative counts as emitted when any emitted key of the
    same category cites its clause id. (The integrity test already
    asserts no hard negative shares a clause with a same-category
    gold annotation, so an emitted key citing it is an FP by
    construction.)
    """
    counts = {cat: 0 for cat in ACTIVE_CATEGORIES}
    for hn in contract["hard_negatives"]:
        for key in emitted_keys:
            if key.category == hn["category"] and hn["clause_id"] in key.clause_ids:
                counts[hn["category"]] += 1
                break
    return counts


# ---------------------------------------------------------------------------
# GOLD level
# ---------------------------------------------------------------------------


def _evaluate_gold_split(split: str) -> dict:
    """Run the gold level over one split; returns the full result dict."""
    _require_versions_for_gold()
    manifest = load_manifest()
    per_contract: list[dict] = []
    raw_by_cat: dict[str, int] = {c: 0 for c in ACTIVE_CATEGORIES}
    abst_by_cat: dict[str, int] = {c: 0 for c in ACTIVE_CATEGORIES}
    fp_list: list[dict] = []
    fn_list: list[dict] = []
    sev_agree = 0
    sev_disagree: list[dict] = []
    double_fires: list[dict] = []
    for contract_id in manifest["splits"][split]:
        contract = manifest["contracts"][contract_id]
        clauses, pages = _gold_inputs(contract)
        result = evaluate_rules(
            clauses,
            pages,
            document_version_id=uuid.uuid5(EVAL_NS, contract_id),
            classifier_version=CLASSIFIER,
            rule_set_version=RULE_VERSION,
        )
        id_map = {c.id: mc["id"] for c, mc in zip(clauses, contract["clauses"], strict=True)}
        raw = [
            (
                cand.category,
                frozenset(id_map[e.clause_id] for e in cand.evidence),
                cand.rule_id,
                cand.severity,
            )
            for cand in result.candidates
        ]
        emitted = dedup_emitted(raw)
        gold = _gold_keys(contract)
        match = match_emitted_to_gold(emitted, gold)
        sev_agree += match.severity_agreements
        for gold_key, sevs in match.severity_disagreements:
            sev_disagree.append(
                {
                    "contract": contract_id,
                    "annotation": gold_key.annotation_id,
                    "category": gold_key.category,
                    "clause_ids": sorted(gold_key.clause_ids),
                    "gold_severity": gold_key.severity,
                    "emitted_severities": sorted(sevs),
                }
            )
        for cand in result.candidates:
            raw_by_cat[cand.category] += 1
        for abst in result.abstentions:
            abst_by_cat[abst.category] += 1
        tp_cat = {c: 0 for c in ACTIVE_CATEGORIES}
        fp_cat = {c: 0 for c in ACTIVE_CATEGORIES}
        fn_cat = {c: 0 for c in ACTIVE_CATEGORIES}
        for key in match.tp_keys:
            tp_cat[key.category] += 1
        for key in match.fp_keys:
            fp_cat[key.category] += 1
            fp_list.append(
                {
                    "contract": contract_id,
                    "category": key.category,
                    "clause_ids": sorted(key.clause_ids),
                    "rule_ids": sorted(key.rule_ids),
                    "severities": sorted(key.severities),
                }
            )
        for key in match.fn_keys:
            fn_cat[key.category] += 1
            fn_list.append(
                {
                    "contract": contract_id,
                    "category": key.category,
                    "clause_ids": sorted(key.clause_ids),
                    "annotation": key.annotation_id,
                    "gold_severity": key.severity,
                }
            )
        # Double-fire: one (category, clause-set) key produced by >1 rule.
        for key in emitted:
            if len(key.rule_ids) > 1:
                double_fires.append(
                    {
                        "contract": contract_id,
                        "category": key.category,
                        "clause_ids": sorted(key.clause_ids),
                        "rule_ids": sorted(key.rule_ids),
                    }
                )
        per_contract.append(
            {
                "tp": tp_cat,
                "fp": fp_cat,
                "fn": fn_cat,
                "hn_emitted": _hn_emitted_for_contract(contract, emitted),
            }
        )
    rows, overall, _detail = _assemble_metrics(
        split,
        "gold",
        per_contract,
        raw_candidates_by_cat=raw_by_cat,
        abstentions_by_cat=abst_by_cat,
        rejected_by_cat={c: 0 for c in ACTIVE_CATEGORIES},
        attempted_by_cat={c: 0 for c in ACTIVE_CATEGORIES},
    )
    extra = {
        "severity_agreements": sev_agree,
        "severity_disagreements": sev_disagree,
        "false_positives": fp_list,
        "false_negatives": fn_list,
        "double_fires": double_fires,
    }
    _print_and_store(split, "gold", rows, overall, extra)
    return {"rows": rows, "overall": overall, "extra": extra}


def test_m3b_r2_gold_dev() -> None:
    """GOLD level, DEV split (development material, reported not gated)."""
    result = _evaluate_gold_split("dev")
    assert result["overall"].support == 150


@pytest.mark.skipif(
    os.environ.get(GATE_ENV_VAR) != "1",
    reason=GATE_SKIP_REASON,
)
def test_m3b_r2_gold_test() -> None:
    """GOLD level, TEST split — the gate run. Evaluated ONCE; see
    the module docstring for the no-changes-after-TEST rule."""
    result = _evaluate_gold_split("test")
    assert result["overall"].support == 166


# ---------------------------------------------------------------------------
# END-TO-END level (real pipeline, test DB)
# ---------------------------------------------------------------------------


def _app_session(user_id: uuid.UUID = USER_A_ID):  # type: ignore[no-untyped-def]
    db = get_session_factory()()
    set_tenant_context(db, user_id)
    return db


def _user_a() -> CurrentUser:
    return CurrentUser(user_id=USER_A_ID, email=USER_A_EMAIL, organization_ids=(ORG_A_ID,))


def _user_b() -> CurrentUser:
    return CurrentUser(user_id=USER_B_ID, email=USER_B_EMAIL, organization_ids=(ORG_B_ID,))


@pytest.fixture()
def eval_seed():  # type: ignore[no-untyped-def]
    """Truncate the test DB (incl. risk tables) and seed orgs/users.

    Same pattern as conftest.seeded_db, extended to the M3-B-R2 risk
    tables, which seeded_db does not truncate. Test DB only.
    """
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE audit_events, risk_findings, evidence_spans, "
                "finding_evidence, risk_rule_outcomes, analysis_runs, "
                "clauses, document_pages, document_versions, contracts, "
                "organization_members, organizations, auth.users "
                "RESTART IDENTITY CASCADE"
            )
            cur.execute(
                "INSERT INTO auth.users (id, email) VALUES (%s, %s), (%s, %s)",
                (
                    str(USER_A_ID),
                    USER_A_EMAIL,
                    str(USER_B_ID),
                    USER_B_EMAIL,
                ),
            )
            cur.execute(
                "INSERT INTO organizations (id, name, slug) VALUES "
                "(%s, 'Synthetic Org A', 'synthetic-org-a'), "
                "(%s, 'Synthetic Org B', 'synthetic-org-b')",
                (str(ORG_A_ID), str(ORG_B_ID)),
            )
            cur.execute(
                "INSERT INTO organization_members (organization_id, user_id, role) "
                "VALUES (%s, %s, 'owner'), (%s, %s, 'owner')",
                (str(ORG_A_ID), str(USER_A_ID), str(ORG_B_ID), str(USER_B_ID)),
            )
    finally:
        conn.close()
    yield


def _eval_contract_id(contract_id: str) -> uuid.UUID:
    return uuid.uuid5(EVAL_NS, f"contract:{contract_id}")


def _eval_version_id(contract_id: str) -> uuid.UUID:
    return uuid.uuid5(EVAL_NS, f"version:{contract_id}")


def _setup_e2e_contract(contract: dict) -> tuple[uuid.UUID, uuid.UUID]:
    """Insert one fixture contract + version + real parsed pages.

    Extraction is the REAL M1 pipeline (``parse_document`` on the
    fixture bytes); pages are stored exactly as the upload worker
    stores them. Segmentation and analysis then run on those rows
    through the service layer.
    """
    contract_id = _eval_contract_id(contract["id"])
    version_id = _eval_version_id(contract["id"])
    data = (FIXTURES / contract["filename"]).read_bytes()
    mime = PDF_MIME if contract["filename"].endswith(".pdf") else DOCX_MIME
    parsed = parse_document(data, mime)
    file_sha = hashlib.sha256(data).hexdigest()
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO contracts (id, organization_id, title, contract_type, "
                "status, created_by) VALUES (%s, %s, %s, %s, 'draft', %s)",
                (
                    str(contract_id),
                    str(ORG_A_ID),
                    f"m3b-r2-eval-1 {contract['id']}",
                    contract["contract_type"],
                    str(USER_A_ID),
                ),
            )
            cur.execute(
                "INSERT INTO document_versions (id, contract_id, version_number, "
                "storage_bucket, storage_object_key, mime_type, file_size_bytes, "
                "sha256, extraction_status, created_by) VALUES (%s, %s, 1, "
                "'pactscope-test', %s, %s, %s, %s, 'ready', %s)",
                (
                    str(version_id),
                    str(contract_id),
                    f"m3b-r2-eval/{contract['filename']}",
                    mime,
                    len(data),
                    file_sha,
                    str(USER_A_ID),
                ),
            )
            for page in parsed.pages:
                cur.execute(
                    "INSERT INTO document_pages (id, document_version_id, "
                    "page_number, text_content, extraction_quality) VALUES "
                    "(gen_random_uuid(), %s, %s, %s, 'good')",
                    (str(version_id), page.page_number, page.text),
                )
    finally:
        conn.close()
    return contract_id, version_id


def _run_e2e_contract(contract: dict) -> dict:
    """Segment + analyse one contract through the real pipeline.

    Returns the per-contract match detail, including the upstream
    attribution for every FP/FN.
    """
    contract_id, version_id = _setup_e2e_contract(contract)
    db = _app_session()
    try:
        _version, clauses = clause_service.segment_version(db, _user_a(), version_id)
        run = analysis_service.run_analysis(
            db,
            _user_a(),
            contract_id=contract_id,
            document_version_id=version_id,
            purpose="evaluation",
            rule_set_version=RULE_VERSION,
        )
        assert run.status == "completed", f"run {run.id} status {run.status}"
        findings = risk_repo.list_findings_for_contract(db, USER_A_ID, contract_id, limit=1000)
        outcomes = risk_repo.list_outcomes_for_run(db, USER_A_ID, run.id)
        # Everything below reads ORM rows: do it while the session is
        # open (attributes expire on commit; detached access fails).
        offset_map: dict[tuple[int, int], dict] = {
            (c["start_char"], c["end_char"]): c for c in contract["clauses"]
        }
        seg_by_manifest: dict[str, str | None] = {}
        unmapped_segments: list[dict] = []
        for clause in clauses:
            key = (clause.start_char, clause.end_char)
            manifest_clause = offset_map.get(key)
            if manifest_clause is None:
                unmapped_segments.append(
                    {
                        "ordinal": clause.ordinal,
                        "clause_type": clause.clause_type,
                        "start_char": clause.start_char,
                        "end_char": clause.end_char,
                    }
                )
            else:
                # Snapshot the label as a plain string: the ORM row
                # is detached after the session closes.
                seg_by_manifest[manifest_clause["id"]] = clause.clause_type
        raw: list[tuple[str, frozenset, str, str]] = []
        for finding in findings:
            spans = risk_repo.list_spans_for_finding(db, USER_A_ID, finding.id)
            clause_keys: set[str | None] = set()
            for span, _role in spans:
                clause_keys.add(_manifest_id_for_span(span, clauses, offset_map))
            raw.append(
                (
                    finding.risk_category,
                    # An unmapped span stays None in the set, so the
                    # key can never match gold: it is an upstream
                    # boundary error, not a rule match.
                    frozenset(clause_keys),
                    finding.rule_id,
                    finding.severity,
                )
            )
        outcome_rows = [(o.outcome, o.candidate_category) for o in outcomes]
        run_id = str(run.id)
        run_status = run.status
        findings_count = len(findings)
        segmented_count = len(clauses)
    finally:
        db.close()
    emitted = dedup_emitted(raw)
    gold = _gold_keys(contract)
    match = match_emitted_to_gold(emitted, gold)
    # Attribution: a segmented clause whose label differs from gold
    # (or which the segmenter did not emit at all) is upstream error;
    # otherwise it is rule error.
    by_manifest = {c["id"]: c for c in contract["clauses"]}

    def _attribution(clause_ids: list[str]) -> str:
        for cid in clause_ids:
            if cid is None:
                return "upstream-error"
            seg_label = seg_by_manifest.get(cid)
            if seg_label is None and cid not in seg_by_manifest:
                return "upstream-error"
            if seg_label != by_manifest[cid]["label"]:
                return "upstream-error"
        return "rule-error"

    fp_list: list[dict] = []
    for key in match.fp_keys:
        # key=str: a key may contain None (unmapped span).
        clause_ids = sorted(key.clause_ids, key=str)
        fp_list.append(
            {
                "contract": contract["id"],
                "category": key.category,
                "clause_ids": clause_ids,
                "rule_ids": sorted(key.rule_ids),
                "severities": sorted(key.severities),
                "attribution": _attribution(clause_ids),
                "segmented_labels": {cid: seg_by_manifest.get(cid) for cid in clause_ids},
                "gold_labels": {
                    cid: by_manifest[cid]["label"] for cid in clause_ids if cid is not None
                },
            }
        )
    fn_list: list[dict] = []
    for key in match.fn_keys:
        clause_ids = sorted(key.clause_ids)
        fn_list.append(
            {
                "contract": contract["id"],
                "category": key.category,
                "clause_ids": clause_ids,
                "annotation": key.annotation_id,
                "gold_severity": key.severity,
                "attribution": _attribution(clause_ids),
                "segmented_labels": {cid: seg_by_manifest.get(cid) for cid in clause_ids},
                "gold_labels": {cid: by_manifest[cid]["label"] for cid in clause_ids},
            }
        )
    sev_disagree = [
        {
            "contract": contract["id"],
            "annotation": g.annotation_id,
            "category": g.category,
            "clause_ids": sorted(g.clause_ids),
            "gold_severity": g.severity,
            "emitted_severities": sorted(s),
        }
        for g, s in match.severity_disagreements
    ]
    tp_cat = {c: 0 for c in ACTIVE_CATEGORIES}
    fp_cat = {c: 0 for c in ACTIVE_CATEGORIES}
    fn_cat = {c: 0 for c in ACTIVE_CATEGORIES}
    for key in match.tp_keys:
        tp_cat[key.category] += 1
    for key in match.fp_keys:
        fp_cat[key.category] += 1
    for key in match.fn_keys:
        fn_cat[key.category] += 1
    abst_by_cat = {c: 0 for c in ACTIVE_CATEGORIES}
    rej_by_cat = {c: 0 for c in ACTIVE_CATEGORIES}
    att_by_cat = {c: 0 for c in ACTIVE_CATEGORIES}
    cand_by_cat = {c: 0 for c in ACTIVE_CATEGORIES}
    for outcome_name, outcome_cat in outcome_rows:
        if outcome_name == "abstained":
            abst_by_cat[outcome_cat] += 1
        elif outcome_name == "rejected_verification":
            rej_by_cat[outcome_cat] += 1
            att_by_cat[outcome_cat] += 1
        elif outcome_name == "candidate":
            cand_by_cat[outcome_cat] += 1
            att_by_cat[outcome_cat] += 1
    return {
        "contract": contract["id"],
        "run_id": run_id,
        "run_status": run_status,
        "segmented_clauses": segmented_count,
        "manifest_clauses": len(contract["clauses"]),
        "unmapped_segments": unmapped_segments,
        "tp": tp_cat,
        "fp": fp_cat,
        "fn": fn_cat,
        "hn_emitted": _hn_emitted_for_contract(contract, emitted),
        "false_positives": fp_list,
        "false_negatives": fn_list,
        "severity_agreements": match.severity_agreements,
        "severity_disagreements": sev_disagree,
        "abstentions": abst_by_cat,
        "rejected": rej_by_cat,
        "attempted": att_by_cat,
        "candidates": cand_by_cat,
        "findings_persisted": findings_count,
    }


def _manifest_id_for_span(span, clauses, offset_map):  # type: ignore[no-untyped-def]
    """Map one persisted evidence span back to a manifest clause id."""
    manifest_clause = offset_map.get((span.start_char, span.end_char))
    return manifest_clause["id"] if manifest_clause is not None else None


def _evaluate_e2e_split(split: str) -> dict:
    _require_versions_for_e2e()
    manifest = load_manifest()
    per_contract: list[dict] = []
    raw_by_cat: dict[str, int] = {c: 0 for c in ACTIVE_CATEGORIES}
    abst_by_cat: dict[str, int] = {c: 0 for c in ACTIVE_CATEGORIES}
    rej_by_cat: dict[str, int] = {c: 0 for c in ACTIVE_CATEGORIES}
    att_by_cat: dict[str, int] = {c: 0 for c in ACTIVE_CATEGORIES}
    fp_list: list[dict] = []
    fn_list: list[dict] = []
    sev_agree = 0
    sev_disagree: list[dict] = []
    upstream_fp = upstream_fn = rule_fp = rule_fn = 0
    for contract_id in manifest["splits"][split]:
        contract = manifest["contracts"][contract_id]
        detail = _run_e2e_contract(contract)
        per_contract.append(detail)
        for cat in ACTIVE_CATEGORIES:
            raw_by_cat[cat] += detail["candidates"][cat]
            abst_by_cat[cat] += detail["abstentions"][cat]
            rej_by_cat[cat] += detail["rejected"][cat]
            att_by_cat[cat] += detail["attempted"][cat]
        fp_list.extend(detail["false_positives"])
        fn_list.extend(detail["false_negatives"])
        sev_agree += detail["severity_agreements"]
        sev_disagree.extend(detail["severity_disagreements"])
        for item in detail["false_positives"]:
            if item["attribution"] == "upstream-error":
                upstream_fp += 1
            else:
                rule_fp += 1
        for item in detail["false_negatives"]:
            if item["attribution"] == "upstream-error":
                upstream_fn += 1
            else:
                rule_fn += 1
    rows, overall, _detail = _assemble_metrics(
        split,
        "end-to-end",
        per_contract,
        raw_candidates_by_cat=raw_by_cat,
        abstentions_by_cat=abst_by_cat,
        rejected_by_cat=rej_by_cat,
        attempted_by_cat=att_by_cat,
    )
    extra = {
        "severity_agreements": sev_agree,
        "severity_disagreements": sev_disagree,
        "false_positives": fp_list,
        "false_negatives": fn_list,
        "upstream_attribution": {
            "fp_upstream": upstream_fp,
            "fp_rule": rule_fp,
            "fn_upstream": upstream_fn,
            "fn_rule": rule_fn,
        },
        "per_contract": [
            {
                "contract": d["contract"],
                "run_id": d["run_id"],
                "segmented_clauses": d["segmented_clauses"],
                "manifest_clauses": d["manifest_clauses"],
                "unmapped_segments": d["unmapped_segments"],
                "findings_persisted": d["findings_persisted"],
            }
            for d in per_contract
        ],
    }
    _print_and_store(split, "end-to-end", rows, overall, extra)
    return {"rows": rows, "overall": overall, "extra": extra}


def test_m3b_r2_e2e_dev(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """END-TO-END level, DEV split (development material, reported not gated)."""
    result = _evaluate_e2e_split("dev")
    assert result["overall"].support == 150


@pytest.mark.skipif(
    os.environ.get(GATE_ENV_VAR) != "1",
    reason=GATE_SKIP_REASON,
)
def test_m3b_r2_e2e_test(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """END-TO-END level, TEST split — the gate run. Evaluated ONCE;
    see the module docstring for the no-changes-after-TEST rule."""
    result = _evaluate_e2e_split("test")
    assert result["overall"].support == 166


# ---------------------------------------------------------------------------
# Stale / invalid-reference scenarios (zero invariants)
# ---------------------------------------------------------------------------


def test_m3b_r2_stale_after_resegmentation(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """Re-segmentation stales old findings; none is exposed as current
    verified (design §7.2). Uses one DEV contract through the real
    pipeline, then re-segments the same version."""
    _require_versions_for_e2e()
    manifest = load_manifest()
    contract = manifest["contracts"]["m3b-r2-nda-01"]
    contract_id, version_id = _setup_e2e_contract(contract)
    db = _app_session()
    try:
        clause_service.segment_version(db, _user_a(), version_id)
        run = analysis_service.run_analysis(
            db,
            _user_a(),
            contract_id=contract_id,
            document_version_id=version_id,
            purpose="evaluation",
            rule_set_version=RULE_VERSION,
        )
        assert run.status == "completed"
        before = risk_repo.list_findings_for_contract(db, USER_A_ID, contract_id, limit=1000)
        assert before, "expected at least one persisted finding to stale"
        # Re-segment the same version (delete + re-insert, new ids).
        clause_service.segment_version(db, _user_a(), version_id)
        current = risk_repo.list_findings_for_contract(db, USER_A_ID, contract_id, limit=1000)
        stale = risk_repo.list_findings_for_contract(
            db,
            USER_A_ID,
            contract_id,
            candidate_status="stale",
            limit=1000,
        )
        assert current == [], f"{len(current)} findings still exposed as current"
        assert len(stale) == len(before), (
            f"{len(stale)} stale vs {len(before)} persisted before re-segmentation"
        )
        assert all(f.candidate_status == "stale" for f in stale)
        assert all(f.invalidation_reason is not None for f in stale)
    finally:
        db.close()


def test_m3b_r2_invalid_reference_rejected(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """A candidate whose quoted text is forged rejects at the gate
    (TEXT_MISMATCH) and persists NO rows (design §6.2)."""
    _require_versions_for_e2e()
    manifest = load_manifest()
    contract = manifest["contracts"]["m3b-r2-nda-01"]
    contract_id, version_id = _setup_e2e_contract(contract)
    db = _app_session()
    try:
        _version, clauses = clause_service.segment_version(db, _user_a(), version_id)
        run = analysis_service.run_analysis(
            db,
            _user_a(),
            contract_id=contract_id,
            document_version_id=version_id,
            purpose="evaluation",
            rule_set_version=RULE_VERSION,
        )
        assert run.status == "completed"
        set_tenant_context(db, USER_A_ID)
        pages = documents_repo.list_pages(db, USER_A_ID, version_id, limit=100, offset=0)
        joined = join_pages(pages)
        page_quality = {p.page_number: p.extraction_quality for p in pages}
        children_ids = {c.parent_clause_id for c in clauses if c.parent_clause_id is not None}
        evaluation = evaluate_rules(
            clauses,
            pages,
            document_version_id=version_id,
            classifier_version=CLASSIFIER,
            rule_set_version=RULE_VERSION,
        )
        assert evaluation.candidates, "expected engine candidates to forge"
        original = evaluation.candidates[0]
        forged_evidence = tuple(
            replace(ev, quoted_text=ev.quoted_text + " FORGED") for ev in original.evidence
        )
        forged = replace(original, evidence=forged_evidence)
        findings_before = risk_repo.list_findings_for_contract(
            db, USER_A_ID, contract_id, limit=1000
        )
        result = analysis_service.gate_candidate(
            db,
            _user_a(),
            run=run,
            candidate=forged,
            joined_text=joined.text,
            page_quality=page_quality,
            children_ids=children_ids,
        )
        assert result.outcome == "rejected", f"forged candidate persisted: {result}"
        assert result.failure_code in ("TEXT_MISMATCH", "INVALID_OFFSET"), result.failure_code
        findings = risk_repo.list_findings_for_contract(db, USER_A_ID, contract_id, limit=1000)
        assert len(findings) == len(findings_before), "forged candidate added a finding row"
        outcomes = risk_repo.list_outcomes_for_run(db, USER_A_ID, run.id)
        forged_rejections = [
            o
            for o in outcomes
            if o.outcome == "rejected_verification"
            and o.verification_failure_code in ("TEXT_MISMATCH", "INVALID_OFFSET")
        ]
        assert forged_rejections, "no rejected_verification outcome for the forgery"
    finally:
        db.close()


def test_m3b_r2_cross_tenant_isolated(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """A second tenant's user cannot analyse or list another tenant's
    contract: 404, no leakage (design §3.1 P-06)."""
    _require_versions_for_e2e()
    manifest = load_manifest()
    contract = manifest["contracts"]["m3b-r2-nda-01"]
    contract_id, version_id = _setup_e2e_contract(contract)
    db = _app_session()
    try:
        clause_service.segment_version(db, _user_a(), version_id)
        run = analysis_service.run_analysis(
            db,
            _user_a(),
            contract_id=contract_id,
            document_version_id=version_id,
            purpose="evaluation",
            rule_set_version=RULE_VERSION,
        )
        assert run.status == "completed"
        from app.core.errors import ApiError

        with pytest.raises(ApiError) as excinfo:
            analysis_service.run_analysis(
                db,
                _user_b(),
                contract_id=contract_id,
                document_version_id=version_id,
                purpose="evaluation",
                rule_set_version=RULE_VERSION,
            )
        assert excinfo.value.status_code == 404
        assert excinfo.value.code == "RESOURCE_NOT_FOUND"
        findings_b = risk_repo.list_findings_for_contract(db, USER_B_ID, contract_id, limit=1000)
        assert findings_b == [], f"cross-tenant leak: {len(findings_b)} findings"
    finally:
        db.close()


def test_m3b_r2_zero_incorrectly_verified_refs(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """Zero-invariant evidence: every persisted evidence span
    re-verifies OK through the M3-A verifier, and no persisted span
    carries a non-'verified' status (design §4.3/§6). Runs the full
    DEV e2e set and re-verifies every span it persisted."""
    result = _evaluate_e2e_split("dev")
    assert result["overall"].support == 150
    manifest = load_manifest()
    db = _app_session()
    try:
        bad: list[str] = []
        checked = 0
        for contract_id in manifest["splits"]["dev"]:
            eval_contract = _eval_contract_id(contract_id)
            findings = risk_repo.list_findings_for_contract(
                db, USER_A_ID, eval_contract, limit=1000
            )
            for finding in findings:
                spans = risk_repo.list_spans_for_finding(db, USER_A_ID, finding.id)
                for span, _role in spans:
                    assert span.verification_status == "verified", (
                        f"span {span.id} status {span.verification_status}"
                    )
                    assert span.clause_id is not None
                    clause = clauses_repo.get_clause(db, USER_A_ID, span.clause_id)
                    assert clause is not None
                    reference = build_reference(clause, eval_contract)
                    outcome = verify_evidence(db, USER_A_ID, reference)
                    checked += 1
                    if outcome.status.value != "OK":
                        bad.append(f"{finding.id}:{span.id}:{outcome.status.value}")
        assert checked > 0, "no spans re-verified"
        assert bad == [], f"incorrectly verified refs: {bad}"
        print(f"re-verified {checked} persisted spans, all OK")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Abstention / exclusion scenarios (design §3.2, §5.1)
# ---------------------------------------------------------------------------


def _with_clause(clauses: list, idx: int, **changes) -> list:  # type: ignore[no-untyped-def]
    """Copy of ``clauses`` with clause ``idx`` replaced by a modified copy."""
    out = list(clauses)
    out[idx] = SimpleNamespace(**{**vars(out[idx]), **changes})
    return out


def _find_firing(split: str, category: str, rule_id: str | None = None):  # type: ignore[no-untyped-def]
    """First firing candidate of a category (optionally one rule) in a
    split's gold baselines, with its contract inputs. Fails loudly
    when the corpus has no firing example — a corpus problem, not a
    harness problem."""
    manifest = load_manifest()
    for contract_id in manifest["splits"][split]:
        contract = manifest["contracts"][contract_id]
        clauses, pages = _gold_inputs(contract)
        result = evaluate_rules(
            clauses,
            pages,
            document_version_id=uuid.uuid5(EVAL_NS, contract_id),
            classifier_version=CLASSIFIER,
            rule_set_version=RULE_VERSION,
        )
        for cand in result.candidates:
            if cand.category == category and (rule_id is None or cand.rule_id == rule_id):
                return contract_id, clauses, pages, cand, result
    raise AssertionError(f"no firing {rule_id or category} candidate in {split} gold baselines")


def _cites(candidates, clause_uuid: uuid.UUID) -> bool:  # type: ignore[no-untyped-def]
    return any(ev.clause_id == clause_uuid for cand in candidates for ev in cand.evidence)


def _abstains(  # type: ignore[no-untyped-def]
    abstentions, clause_uuid: uuid.UUID, reason: str, category: str | None = None
) -> bool:
    return any(
        a.clause_id == clause_uuid
        and a.reason == reason
        and (category is None or a.category == category)
        for a in abstentions
    )


def test_m3b_r2_abstention_scenarios() -> None:
    """Candidate abstentions and rule exclusions (design §3.2, §5.1).

    Baselines are firing gold examples found dynamically in DEV, so
    the test fails loudly if the corpus ever loses its firing
    example. Variants modify ONE input flag at a time:

    - X-01 (``other`` type): no rule iterates an ``other`` clause, so
      the clause is INVISIBLE to its own category's rules — no
      candidate cites it and no abstention cites it (the exclusion
      is implicit at the engine level; see ``_exclusion_reason``).
    - X-02 (low confidence): the rules that would have fired abstain
      with reason ``A-01/X-02`` on the clause.
    - X-03 (medium confidence + rival secondary): abstain with
      ``A-01/X-03``.
    - X-06 (second clause excluded, cross-clause rules): the pair
      abstains with the second clause's reason, carried on the FIRST
      clause's id (``_rule_liability_cap_03``).
    - X-09 (failed page quality): the rules touching that page abstain
      with ``A-01/X-09``.
    """
    _require_versions_for_gold()
    # --- payment_terms baseline: first firing PT candidate in DEV. ---
    _pt_contract, pt_clauses, pt_pages, pt_cand, _pt_result = _find_firing("dev", "payment_terms")
    pt_uuid = pt_cand.evidence[0].clause_id
    pt_idx = next(i for i, c in enumerate(pt_clauses) if c.id == pt_uuid)
    version_id = uuid.uuid5(EVAL_NS, "abstention-probe")

    def _run(clauses, pages):  # type: ignore[no-untyped-def]
        return evaluate_rules(
            clauses,
            pages,
            document_version_id=version_id,
            classifier_version=CLASSIFIER,
            rule_set_version=RULE_VERSION,
        )

    # X-01: retype to "other" — invisible to payment_terms rules.
    res = _run(_with_clause(pt_clauses, pt_idx, clause_type="other"), pt_pages)
    assert not _cites([c for c in res.candidates if c.category == "payment_terms"], pt_uuid), (
        "other-typed clause still cited by a payment_terms candidate"
    )
    assert not _abstains(
        res.abstentions, pt_uuid, "A-01/X-01", category="payment_terms"
    ) and not any(
        a.clause_id == pt_uuid and a.category == "payment_terms" for a in res.abstentions
    ), "other-typed clause produced a payment_terms abstention (expected: invisible)"
    # X-02: low confidence.
    res = _run(_with_clause(pt_clauses, pt_idx, classification_confidence="low"), pt_pages)
    assert _abstains(res.abstentions, pt_uuid, "A-01/X-02", category="payment_terms"), (
        "expected A-01/X-02 abstention on the low-confidence clause; got "
        f"{[(a.rule_id, a.reason) for a in res.abstentions if a.clause_id == pt_uuid]}"
    )
    assert not _cites([c for c in res.candidates if c.category == "payment_terms"], pt_uuid), (
        "low-confidence clause still cited by a payment_terms candidate"
    )
    # X-03: medium confidence + rival secondary (liability_cap != payment).
    res = _run(
        _with_clause(
            pt_clauses,
            pt_idx,
            classification_confidence="medium",
            secondary_candidate="liability_cap",
        ),
        pt_pages,
    )
    assert _abstains(res.abstentions, pt_uuid, "A-01/X-03", category="payment_terms"), (
        "expected A-01/X-03 abstention on the medium-confidence rivalled clause; got "
        f"{[(a.rule_id, a.reason) for a in res.abstentions if a.clause_id == pt_uuid]}"
    )
    assert not _cites([c for c in res.candidates if c.category == "payment_terms"], pt_uuid), (
        "rivalled medium-confidence clause still cited by a payment_terms candidate"
    )
    # X-09: failed page quality.
    failed_pages = [
        SimpleNamespace(page_number=p.page_number, extraction_quality="failed") for p in pt_pages
    ]
    res = _run(pt_clauses, failed_pages)
    assert _abstains(res.abstentions, pt_uuid, "A-01/X-09", category="payment_terms"), (
        "expected A-01/X-09 abstention on the failed-page clause; got "
        f"{[(a.rule_id, a.reason) for a in res.abstentions if a.clause_id == pt_uuid]}"
    )
    assert not _cites([c for c in res.candidates if c.category == "payment_terms"], pt_uuid), (
        "failed-page clause still cited by a payment_terms candidate"
    )

    # --- liability_cap-03 baseline: first firing LC-03 pair in DEV. ---
    _lc_contract, lc_clauses, lc_pages, lc_cand, _lc_result = _find_firing(
        "dev", "liability_cap", rule_id="m3b-liability_cap-03"
    )
    cap_uuid = lc_cand.evidence[0].clause_id
    ind_uuid = lc_cand.evidence[1].clause_id
    cap_idx = next(i for i, c in enumerate(lc_clauses) if c.id == cap_uuid)
    ind_idx = next(i for i, c in enumerate(lc_clauses) if c.id == ind_uuid)
    assert cap_idx != ind_idx, "LC-03 pair must be two distinct clauses"
    # X-06/X-02: second clause low confidence — the pair abstains with
    # the second clause's reason, carried on the FIRST clause's id.
    res = _run(_with_clause(lc_clauses, ind_idx, classification_confidence="low"), lc_pages)
    assert _abstains(res.abstentions, cap_uuid, "A-01/X-02", category="liability_cap"), (
        "expected A-01/X-02 abstention (via X-06) on the LC-03 pair; got "
        f"{[(a.rule_id, a.reason) for a in res.abstentions if a.clause_id == cap_uuid]}"
    )
    assert not _cites(
        [c for c in res.candidates if c.rule_id == "m3b-liability_cap-03"], ind_uuid
    ), "LC-03 still fired with a low-confidence second clause"
    # X-06/X-03: second clause medium confidence + rival secondary
    # naming a contested triangle label (liability_cap; M3-C-R1
    # redefined X-03 to the indemnity/confidentiality/liability-cap
    # triangle, docs/m3/36 — a non-triangle rival no longer excludes).
    res = _run(
        _with_clause(
            lc_clauses,
            ind_idx,
            classification_confidence="medium",
            secondary_candidate="liability_cap",
        ),
        lc_pages,
    )
    assert _abstains(res.abstentions, cap_uuid, "A-01/X-03", category="liability_cap"), (
        "expected A-01/X-03 abstention (via X-06) on the LC-03 pair; got "
        f"{[(a.rule_id, a.reason) for a in res.abstentions if a.clause_id == cap_uuid]}"
    )
    assert not _cites(
        [c for c in res.candidates if c.rule_id == "m3b-liability_cap-03"], ind_uuid
    ), "LC-03 still fired with a rivalled medium-confidence second clause"

    # --- natural A-02: D6 clause 16.3, "payable in due course". ---
    # A payment clause with no amount, no fee pattern and no timing
    # pattern: all four payment_terms rules abstain A-02 and no
    # payment_terms candidate cites the clause. Unlike the X-02/X-03
    # variants above this is the clause as authored, not a flag flip —
    # the corpus's natural A-02 example (docs/m3/19 §6).
    manifest = load_manifest()
    d6 = manifest["contracts"]["m3b-r2-distribution-01"]
    d6_clauses, d6_pages = _gold_inputs(d6)
    d6_target = next(
        c
        for c, mc in zip(d6_clauses, d6["clauses"], strict=True)
        if mc["id"] == "m3b-r2-distribution-01-c33"
    )
    d6_res = _run(d6_clauses, d6_pages)
    assert not _cites(
        [c for c in d6_res.candidates if c.category == "payment_terms"],
        d6_target.id,
    ), "D6 clause 16.3 cited by a payment_terms candidate (expected: A-02 abstention)"
    for rule_id in (
        "m3b-payment_terms-01",
        "m3b-payment_terms-02",
        "m3b-payment_terms-03",
        "m3b-payment_terms-04",
    ):
        assert any(
            a.rule_id == rule_id and a.reason == "A-02" and a.clause_id == d6_target.id
            for a in d6_res.abstentions
        ), f"expected A-02 abstention from {rule_id} on D6 clause 16.3"


def test_no_m2_or_m3b_corpora_used() -> None:
    """The M3-B-R2 evaluation material is ``m3b-r2-eval-1`` ONLY. The
    ``m2a``–``m2d-eval-1`` corpora are not used as training or
    evaluation material here, and neither are the spent ``m3b-eval-1``
    and ``m3b-r1-eval-1`` corpora: this harness reads only the
    m3b-r2 manifest and fixtures, and its generator never imports or
    reads any earlier corpus."""
    manifest = load_manifest()
    assert manifest["dataset_version"] == "m3b-r2-eval-1"
    assert manifest["rule_set_version"] == "m3b-rules-2"
    assert set(manifest["splits"]) == {"dev", "test"}
    fixture_names = {p.name for p in FIXTURES.iterdir() if p.is_file()}
    assert "manifest.json" in fixture_names
    assert not any(name.startswith(("m2a", "m2b", "m2c", "m2d")) for name in fixture_names), (
        fixture_names
    )
    # Every fixture is an m3b-r2 file: no m3b-eval-1 (spent) or
    # m3b-r1-eval-1 material.
    assert all(name == "manifest.json" or name.startswith("m3b-r2-") for name in fixture_names), (
        fixture_names
    )

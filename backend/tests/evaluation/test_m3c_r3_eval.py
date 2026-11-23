"""M3-C-R3 workstream D: end-to-end evaluation + error analysis (corpus author).

Evaluates the risk rules against the independently authored
``m3c-r3-eval-1`` dataset at THREE levels, per ``docs/m3/07`` §9 and
``docs/m3/14-m3b-evaluation.md`` (the two-level methodology of M3-B /
M3-B-R1 / M3-B-R2, plus the segmentation level the M3-C milestone is
about):

- GOLD level (rule behaviour on correctly specified synthetic gold
  clauses): clause inputs are built from the manifest's gold
  annotations — correct clause type, correct spans, correct text,
  correct clause number and heading taken DIRECTLY from the manifest
  (schema 0.2 carries authored ``clause_number``/``heading``; no
  regex-parsing of numbers from text) — the same reconstruction the
  integrity test in this file uses. ``evaluate_rules`` runs on them;
  matching is mechanical (same category AND same clause-id SET;
  severity NOT part of the match).
- END-TO-END level (the real pipeline): for each contract the REAL
  extraction (``parse_document``) + the REAL segmentation
  (``clause_service.segment_version`` — the same function the API's
  segment endpoint calls) + the REAL persistence gate
  (``analysis.run_analysis``) run over the fixture file. No HTTP
  upload is used, so the 10 uploads/hour/user quota is never
  touched; every step below the HTTP layer is the production code
  path (the upload worker runs ``parse_document`` on the stored
  file, the API segment endpoint calls ``segment_version``).
- SEGMENTATION level (the M3-C-R3 question): the REAL segmenter
  (``segment_document``) runs over the real M1 extraction of each
  fixture; exact-boundary P/R/F1, matched-only classification
  accuracy, macro-F1, abstention rate (label ``other`` OR
  confidence < 0.5), completeness (correctly segmented AND
  classified / all expected clauses), per-contract exact-boundary
  recall, the indemnity/confidentiality confusion matrix, rival-label
  availability and correctness, and the targeted unnumbered-ALL-CAPS-PDF
  family's exact-boundary F1 are reported per split.

FROZEN THRESHOLDS (the 10 retained M3-B bars, written here and in
``docs/m3/39-m3c-r3-evaluation-corpus.md`` §1 BEFORE any gate run):
overall precision >= 0.80; overall recall >= 0.60; overall FDP <=
0.20; per-category FDP <= 0.30 for adequately supported categories
(>= 10 gold positives); evidence-verification rejection <= 0.05;
incorrectly verified refs = 0; cross-tenant leakage = 0;
stale-as-current = 0. FDP = FP/(TP+FP). Abstention threshold UNSET
— abstentions + coverage are reported per category, never gated.
PLUS the two R3 gates (also frozen before the gate run, also
asserted in ``_collect_gate_bars``): ``confidentiality_survival``
recall >= 0.80 on fresh TEST (improvement target >= 0.90, reported
against but not asserted as a bar) and ``indemnity_scope`` recall
>= 0.90 on fresh TEST. The R3 extras are REPORTED (never asserted
as bars): no systematic indemnity/confidentiality confusion; no
reintroduction of the old broad-fallback losses; no unjustified
confidentiality false positives; historical versions
reproducible; the three safety invariants zero (the last three
are asserted by their own scenario tests).

EVERY judged threshold is asserted in this file (the M3-C harness
gap is NOT repeated: M3-C's ``test_m3c_e2e_test`` asserted only the
structural gate while the M3-B bars were judged by the coordinator).
``_collect_gate_bars`` computes EVERY frozen bar for one (level,
split) result and returns each bar's pass/fail WITHOUT raising, so
a failing bar never aborts the run before the later bars are
computed — the R2 BAR-7 LESSON: the R2 e2e test aborted at the
CS-recall assertion before reaching its per-contract zero-recall
loop, so bar 7 was computed from JSON, not asserted. Here the
TEST-gated gold and end-to-end tests print every bar, then assert
all of them at once; the zero-recall structural gate is one of the
collected bars in the end-to-end test, and the CS 0.90 improvement
target is printed before the assert, never after it. The
targeted-family F1 is asserted in the TEST-gated segmentation
test; the three zero invariants are asserted by the scenario tests
in this file (``test_m3c_r3_stale_after_resegmentation``,
``test_m3c_r3_invalid_reference_rejected``,
``test_m3c_r3_cross_tenant_isolated``,
``test_m3c_r3_zero_incorrectly_verified_refs``), which run ungated
on DEV material in every suite run. There is NO judged bar without
an assertion in this file: a green suite never stands for a failed
gate.

STRUCTURAL RELIABILITY GATE (prospective, M3-C-R3 only; also frozen
here and in ``docs/m3/39`` §1 BEFORE any gate run): for contracts
with >= 5 gold risk annotations, per-contract end-to-end recall is
reported; NO adequately supported TEST contract may have zero
end-to-end recall (asserted in ``test_m3c_r3_e2e_test``); for the
targeted unnumbered-PDF family, exact-boundary segmentation F1 >=
0.90 (asserted in ``test_m3c_r3_segmentation_test``); the three
zero-invariants remain zero.

VERSION SELECTION (parameterized, never hard-coded): the classifier
version and the rule-set version are read from the environment at
import time — ``PACTSCOPE_M3C_R3_CLASSIFIER_VERSION`` (default
``m2c-rules-7``) and ``PACTSCOPE_M3C_R3_RULE_VERSION`` (default
``m3b-rules-4``). The defaults are the versions in force when this
harness was written, as amended 2026-11-22 by workstream C2 and
2026-11-23 by workstream C3 (see the amendment notes at
``CLASSIFIER`` below): ``m2c-rules-7`` is the installed ACTIVE
classifier version on this branch, ``m3b-rules-4`` is the installed
rule version on this branch, and ``m3b-rules-3`` is the rule set
the corpus was authored against (manifest pin, unchanged). The R3 generator records NO
segmenter label and NO upstream-error case (freeze discipline:
the R2 freeze-process deviation — TEST segmentation aggregated and
``segmented_label`` recorded per clause including TEST — is NOT
repeated; see ``docs/m3/39`` §1). The gate run evaluates the FINAL
classifier version (``m2c-rules-7``, set via the env var; landed by
workstream C2 as the installed ACTIVE version). The harness
itself cannot conjure a version that is not installed, and it FAILS
LOUDLY (before any evaluation) when the requested versions do not
match what is installed:

- the requested rule version must equal the installed
  ``risk_rules.RULE_SET_VERSION``;
- the requested classifier version must be registered in
  ``risk_rules.KNOWN_CLASSIFIER_VERSIONS`` (``evaluate_rules`` and
  ``run_analysis`` reject unregistered versions, A-07/P-02);
- for any test that segments (end-to-end level, segmentation level
  and the scenario tests), the requested classifier version must
  equal the installed ``segmentation.ACTIVE_CLASSIFIER_VERSION``
  (``segment_version`` always emits the active version; the gate
  cannot segment with a version the segmenter does not emit).

The selected versions are printed in the run header and recorded in
the results JSON, so a result is never read without knowing which
code produced it. The dataset was authored against
``m3b-rules-3`` (recorded in the manifest); the manifest pins the
authored-against version, the results JSON pins the evaluated
version.

Upstream errors are NOT hidden: every end-to-end FP/FN is
attributed per case (the LIVE segmenter's label vs the gold label,
observed by this harness at run time — never read from the
manifest, which records no segmenter output), and the end-to-end
gap vs gold level is split into upstream error vs rule error.
The v5 fix works on indemnity (all 36 indemnity clauses label
``indemnity`` under v5, as under v4); the remaining defect is on
the confidentiality side — token-less confidentiality duties
labelled ``term`` / ``other`` — which is exactly the R3 targeted
defect (CS recall 0.778 on R2 TEST under v5).

Rival labels (workstream D): the harness reads the persisted
``clauses.secondary_candidate`` column when it exists (end-to-end
level, per contract) and reports rival availability and correctness;
when the column is absent it records rival availability as
"not persisted" and measures rivals from the in-memory classifier
output only in the segmentation level (DEV sanity path). The gate
test does NOT fail merely because D's migration is absent — the
gate runs on the final integrated tree, where D will have landed.

TEST is evaluated ONCE at the gate (``test_m3c_r3_gold_test`` /
``test_m3c_r3_e2e_test`` / ``test_m3c_r3_segmentation_test``, all gated
behind ``PACTSCOPE_RUN_M3C_R3_EVAL=1`` and skipped without it). No
threshold, label, or harness change is made after seeing TEST
results except to fix a harness bug, and any such fix is re-run on
DEV first and documented in ``docs/m3/39``. The ``m2a``–``m2d-eval-1``
corpora are NOT used here at all, and neither are the spent
``m3b-eval-1`` / ``m3b-r1-eval-1`` / ``m3b-r2-eval-1`` /
``m3c-eval-1`` / ``m3c-r1-eval-1`` corpora (see
``test_no_m2_or_m3b_corpora_used``). The spent ``m3c-r1-eval-1``
is excluded.
Development work by the corpus author never accessed TEST labels
for tuning: DEV sanity runs only (see ``docs/m3/39`` §14).

Results are printed (``pytest -s``) AND written as JSON to
``<repo>/.tmp/m3c-r3-eval-results.json`` so the evaluation author can
transcribe the exact tables into ``docs/m3/39``. The JSON file is
scratch, not a deliverable.

This file is self-contained (workstream D owns only this harness
file): the manifest loader, the dataset-integrity + determinism
tests, and the pure metrics helpers live here rather than in a
separate dataset-test or metrics module — EXCEPT the F-19
workstream B abstention-reporting helpers
(``sorted_gold_keys`` / ``sorted_emitted_keys`` /
``build_abstention_report``), which are imported from
``tests.evaluation.m3b_metrics`` (the shared pure metrics
module; ``tally_abstentions`` lives there too, used inside
``build_abstention_report`` — see ``docs/m3/44`` for the
counting semantics). The metric definitions are
the same as ``m3b_r2_metrics.py`` (founder §5, design §9.2); the
segmentation metric functions are imported from
``tests.evaluation.test_segmentation_eval`` (the shared M2
definitions).
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import uuid
from dataclasses import dataclass, field, replace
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
from tests.evaluation.m3b_metrics import (
    build_abstention_report,
    sorted_emitted_keys,
    sorted_gold_keys,
)
from tests.evaluation.test_segmentation_eval import (
    TAXONOMY_LABELS,
    classification_metrics,
    exact_metrics,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
RESULTS_JSON = REPO_ROOT / ".tmp" / "m3c-r3-eval-results.json"

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "m3c-r3-eval"
GENERATOR = REPO_ROOT / "scripts" / "generate-m3c-r3-eval-dataset.py"
MANIFEST_PATH = FIXTURES / "manifest.json"
DATASET_VERSION = "m3c-r3-eval-1"

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

EXPECTED_CONTRACTS = 12
EXPECTED_CLAUSES = 575
EXPECTED_DEV_CLAUSES = 289
EXPECTED_TEST_CLAUSES = 286
EXPECTED_ANNOTATIONS = 403
EXPECTED_DEV_ANNOTATIONS = 202
EXPECTED_TEST_ANNOTATIONS = 201
EXPECTED_HARD_NEGATIVES = 332

# Deterministic UUID namespace for evaluation-owned rows, so a re-run
# of the harness addresses the same contract/version ids. MUST differ
# from the M3-B namespace (5b3b0000-...-0000000000f1), the M3-B-R1
# namespace (...f2), the M3-B-R2 namespace (...f3), the M3-C namespace
# (...f4), the M3-C-R1 namespace (...f5) and the M3-C-R2 namespace
# (...f6): M3-C-R3 rows must never collide with earlier evaluation
# rows in a shared test DB.
EVAL_NS = uuid.UUID("5b3b0000-0000-4000-8000-0000000000f7")

# Amendment 2026-11-22 (workstream C2): per the coordinator's decision
# of 2026-11-22 ~21:45 PKT, the judged classifier version is
# ``m2c-rules-7`` (M7 paraphrase-duty credit), not ``m2c-rules-6``
# (M1 only, preserved unchanged) and not the as-written default
# ``m2c-rules-5``. Thresholds, labels, and corpus are untouched by
# this amendment, and the gate has not run.
# Amendment 2026-11-23 (workstream C3): per founder decision F-17
# (Option A, 2026-11-23 ~02:59 PKT), the judged rule version is
# ``m3b-rules-4`` (CS-01 positive survival-evidence qualification
# only, docs/m3/43), not ``m3b-rules-3`` (preserved unchanged as
# the behaviour the pre-C3 code implemented). The manifest pin
# (``rule_set_version == "m3b-rules-3"``) is the authored-against
# version and is NOT amended. Thresholds, labels, and corpus are
# untouched by this amendment, and the gate has not run.
# Version selection (see the module docstring): env vars, never
# hard-coded. Defaults are the versions installed on this branch
# (m2c-rules-7 / m3b-rules-4); the gate sets them explicitly via the
# env vars, so the gate run is unaffected by these defaults. CI runs
# without env vars, so the defaults MUST match the installed versions
# or the ungated DEV / scenario tests fail the version guard below.
CLASSIFIER = os.environ.get("PACTSCOPE_M3C_R3_CLASSIFIER_VERSION", "m2c-rules-7")
RULE_VERSION = os.environ.get("PACTSCOPE_M3C_R3_RULE_VERSION", "m3b-rules-4")

# Gate env var: TEST tests run ONLY when this is set to "1"
# (coordinator's gate run). Same pattern as PACTSCOPE_RUN_M3C_EVAL.
GATE_ENV_VAR = "PACTSCOPE_RUN_M3C_R3_EVAL"
GATE_SKIP_REASON = (
    "M3-C-R3 TEST evaluation runs ONCE, explicitly, after the corpus "
    "is final, on the coordinator's go-ahead. Set "
    "PACTSCOPE_RUN_M3C_R3_EVAL=1 to run it."
)

# Frozen judged thresholds (founder §5 / design §9.2; see the module
# docstring). Collected by ``_collect_gate_bars`` and asserted at once
# by ``_assert_gate_bars`` in the TEST-gated gold and end-to-end tests
# — a green suite never stands for a failed gate (the M3-C harness gap
# is not repeated), and no bar aborts the run before the later bars
# are computed (R2 BAR-7 LESSON).
PRECISION_MIN = 0.80
RECALL_MIN = 0.60
FDP_MAX = 0.20
PER_CATEGORY_FDP_MAX = 0.30
REJECTION_MAX = 0.05
# R3 gates (frozen before the gate run; see docs/m3/39 §1): the
# targeted-defect bars. CS_RECALL_TARGET (0.90) is the improvement
# target — reported against, never asserted as a bar; the asserted
# bar is CS_RECALL_MIN (0.80).
CS_RECALL_MIN = 0.80
CS_RECALL_TARGET = 0.90
INDEMNITY_RECALL_MIN = 0.90
# "Adequately supported" for the per-category FDP bar: the frozen-gate
# skill's minimum support (10 gold positives).
ADEQUATE_SUPPORT_MIN = 10

# Structural reliability gate (M3-C-R3 only, frozen before the gate run):
# targeted unnumbered-ALL-CAPS-PDF family exact-boundary F1.
TARGETED_FAMILY_F1_MIN = 0.90
# Segmentation-level reporting thresholds (docs/m2/03 §5, M2-A §6):
# reported, never gated on DEV; the TEST gate asserts only the
# targeted-family F1 above plus the support counts.
SEG_F1_MIN = 0.70
CLS_ACC_MIN = 0.75
CLS_MACRO_F1_MIN = 0.60
ABSTENTION_MAX = 0.25
LOW_CONFIDENCE = 0.5
_CONFIDENCE_WORDS = {"low": 0.3, "medium": 0.7, "high": 0.9}

# Active risk categories (design docs/m3/07 §1.1). ``missing_provision``
# is DORMANT and is deliberately absent: no gold annotation may use it.
ACTIVE_CATEGORIES = [
    "liability_cap",
    "indemnity_scope",
    "termination_rights",
    "auto_renewal",
    "payment_terms",
    "confidentiality_survival",
    "ip_ownership",
    "governing_law",
    "limitation_period",
    "change_of_control",
]
DORMANT_CATEGORIES = ["missing_provision"]
# Six review-priority severity labels (design docs/m3/07 §1.3).
SEVERITIES = {"critical", "high", "medium", "low", "informational", "unrated"}
# Support targets per split: (positives, hard negatives), founder §5.
SUPPORT_TARGETS = {"dev": (5, 5), "test": (10, 10)}

# The targeted unnumbered-ALL-CAPS-PDF family (docs/m3/39 §3): the
# four contracts whose numbering_scheme is "unnumbered" and whose
# kind is "pdf". Asserted in the integrity test, not assumed here.
TARGETED_FAMILY = {
    "m3c-r3-saas-01",
    "m3c-r3-franchise-01",
    "m3c-r3-nda-02",
    "m3c-r3-franchise-02",
}


# ---------------------------------------------------------------------------
# Version preconditions (fail loudly, before any evaluation)
# ---------------------------------------------------------------------------


def _require_rule_version() -> None:
    """The requested rule version must be a dispatched version.

    D-11 (F-19 workstream A): the engine dispatches by version
    (``risk_rules.KNOWN_RULE_SET_VERSIONS``), so a harness may pin
    its authored version (``m3b-rules-4``) or the historical
    ``m3b-rules-3`` via the env var and the run actually executes
    it — the recorded version is the dispatched version. An
    unregistered version fails here, before any evaluation.
    """
    known = risk_rules_module.KNOWN_RULE_SET_VERSIONS
    assert RULE_VERSION in known, (
        f"requested rule version {RULE_VERSION!r} is not registered "
        "in risk_rules.KNOWN_RULE_SET_VERSIONS "
        f"{known}: set the PACTSCOPE_*_RULE_VERSION env var to a "
        "registered version."
    )


# Note 2026-11-23 (F-19 workstream A, D-11): this harness was
# authored at ``m3b-rules-4`` (its default is unchanged); the
# guard now admits ``m3b-rules-3`` as well so the §3.4 gate-2
# v3-reproduction demonstration can run on the fresh DEV
# material, which is the only corpus exhibiting the CS-01
# pairing defect (CS 0.778 under v7+v3). The manifest pin and
# all thresholds are untouched.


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
        "PACTSCOPE_M3C_R3_CLASSIFIER_VERSION to a registered version, "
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
        f"PACTSCOPE_M3C_R3_CLASSIFIER_VERSION={active!r} to run the "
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
# Manifest / fixtures (self-contained: no separate dataset-test module)
# ---------------------------------------------------------------------------


def load_manifest() -> dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["dataset_version"] == DATASET_VERSION, manifest.get("dataset_version")
    assert manifest["generator_version"] == "1.0", manifest.get("generator_version")
    assert manifest["taxonomy_version"] == "0.2", manifest.get("taxonomy_version")
    assert manifest["rubric_version"] == "0.1", manifest.get("rubric_version")
    # The dataset was authored against ``m3b-rules-3`` (the rule set in
    # force when the corpus was written); the harness may evaluate a
    # NEWER rule set against it — see the module docstring, which
    # parameterizes the rule version and records the evaluated version
    # in its results JSON. This assert pins the AUTHORED-AGAINST
    # version, not the evaluated one.
    assert manifest["rule_set_version"] == "m3b-rules-3", manifest.get("rule_set_version")
    assert manifest["schema_version"] == "0.2", manifest.get("schema_version")
    assert manifest["dataset_status"] == {
        "dev": "development",
        "test": "untouched final evaluation material",
    }, manifest.get("dataset_status")
    # The dataset hash is the SHA-256 of the canonical (sorted-key)
    # JSON of the contracts map, computed by the generator before
    # insertion into the manifest. Recompute it here: a mismatch means
    # the manifest was edited after freezing.
    recomputed = hashlib.sha256(
        json.dumps(manifest["contracts"], sort_keys=True).encode("utf-8")
    ).hexdigest()
    assert manifest["dataset_hash"] == recomputed, manifest.get("dataset_hash")
    return manifest


def document_text(filename: str) -> str:
    """Extract a fixture with the real M1 pipeline; join pages with one ``"\\n"``."""
    data = (FIXTURES / filename).read_bytes()
    mime = PDF_MIME if filename.endswith(".pdf") else DOCX_MIME
    result = parse_document(data, mime)
    return "\n".join(p.text for p in result.pages)


def _fixture_hashes() -> dict[str, str]:
    """SHA-256 of every file in the fixture directory, by filename."""
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(FIXTURES.iterdir())
        if p.is_file()
    }


# ---------------------------------------------------------------------------
# Pure metrics helpers (same definitions as m3b_r2_metrics.py, founder §5)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EmittedKey:
    """One distinct emitted (category, clause-set) key."""

    category: str
    clause_ids: frozenset
    rule_ids: tuple[str, ...] = ()
    severities: tuple[str, ...] = ()


@dataclass(frozen=True)
class GoldKey:
    """One gold annotation, keyed the same way."""

    category: str
    clause_ids: frozenset
    severity: str
    annotation_id: str


@dataclass
class MatchResult:
    """One-to-one matching of distinct emitted keys to gold keys."""

    tp_keys: set[EmittedKey] = field(default_factory=set)
    fp_keys: set[EmittedKey] = field(default_factory=set)
    fn_keys: set[GoldKey] = field(default_factory=set)
    severity_agreements: int = 0
    severity_disagreements: list[tuple[GoldKey, tuple[str, ...]]] = field(default_factory=list)


def _clause_sort_key(clause_id: str | None) -> tuple[int, str]:
    """Sort key for clause ids that may include ``None``.

    A live segment whose ``(start_char, end_char)`` matches no manifest
    clause maps to ``None`` (an upstream-boundary miss, not a rule
    match), so a clause-id set can contain ``None`` alongside real ids
    and plain ``sorted`` raises ``TypeError`` comparing ``str`` with
    ``NoneType``. ``None`` sorts first, deterministically; it is never
    dropped or reclassified — it stays in the frozenset, so the key
    can never match gold.
    """
    return (0, "") if clause_id is None else (1, clause_id)


def dedup_emitted(
    candidates: list[tuple[str, frozenset, str, str]],
) -> list[EmittedKey]:
    """Deduplicate raw candidates to distinct (category, clause-set) keys.

    Each input tuple is ``(category, clause_id_set, rule_id, severity)``.
    Rule ids and severities of all candidates sharing a key are kept,
    so the double-fire and severity-disagreement analyses can use them.
    """
    grouped: dict[tuple[str, frozenset], dict[str, list[str]]] = {}
    for category, clause_ids, rule_id, severity in candidates:
        slot = grouped.setdefault((category, clause_ids), {"rules": [], "sevs": []})
        slot["rules"].append(rule_id)
        slot["sevs"].append(severity)
    return [
        EmittedKey(
            category=category,
            clause_ids=clause_ids,
            rule_ids=tuple(sorted(set(info["rules"]))),
            severities=tuple(sorted(set(info["sevs"]))),
        )
        for (category, clause_ids), info in sorted(
            grouped.items(),
            # Sort on the (int, str) sort keys, not the raw ids: the
            # sorted ids themselves still contain None, which cannot
            # be compared with str when two keys share a category.
            key=lambda kv: (
                kv[0][0],
                tuple(sorted(_clause_sort_key(c) for c in kv[0][1])),
            ),
        )
    ]


def match_emitted_to_gold(emitted: list[EmittedKey], gold: list[GoldKey]) -> MatchResult:
    """Mechanical adjudication (design §9.2): category + clause-set equal.

    Severity is NOT part of the match. A true positive whose emitted
    severities do not include the gold severity is a severity
    disagreement, recorded separately — never a false positive.
    """
    gold_by_key: dict[tuple[str, frozenset], GoldKey] = {
        (g.category, g.clause_ids): g for g in gold
    }
    result = MatchResult()
    for key in emitted:
        gold_match = gold_by_key.get((key.category, key.clause_ids))
        if gold_match is None:
            result.fp_keys.add(key)
        else:
            result.tp_keys.add(key)
            if gold_match.severity in key.severities:
                result.severity_agreements += 1
            else:
                result.severity_disagreements.append((gold_match, key.severities))
    matched_gold = {(k.category, k.clause_ids) for k in result.tp_keys}
    result.fn_keys = {g for g in gold if (g.category, g.clause_ids) not in matched_gold}
    return result


def safe_div(numerator: float, denominator: float) -> float | None:
    """Divide, returning None (not 0, not 1) when the denominator is 0."""
    if denominator == 0:
        return None
    return numerator / denominator


def _precision(tp: int, fp: int) -> float | None:
    return safe_div(tp, tp + fp)


def _recall(tp: int, fn: int) -> float | None:
    return safe_div(tp, tp + fn)


def _f1_score(prec: float | None, rec: float | None) -> float | None:
    if prec is None or rec is None or (prec + rec) == 0:
        return None
    return 2 * prec * rec / (prec + rec)


def _fdp(tp: int, fp: int) -> float | None:
    """False-discovery proportion, founder §5: FP / (TP + FP).

    This is NOT the conventional false-positive rate FP / (FP + TN).
    FDP = 1 - precision by construction.
    """
    return safe_div(fp, tp + fp)


@dataclass
class CategoryMetrics:
    """Per-category metrics for one split at one level."""

    category: str
    tp: int
    fp: int
    fn: int
    support: int  # gold annotations in this category
    hard_negatives_total: int
    hard_negatives_emitted: int
    raw_candidates: int  # engine candidates before dedup (gold level) / outcome rows (e2e)
    abstentions: int
    rejected: int  # verification-rejected candidates (e2e only; 0 at gold level)
    attempted: int  # candidates attempted at the gate (e2e only; 0 at gold level)

    @property
    def precision(self) -> float | None:
        return _precision(self.tp, self.fp)

    @property
    def recall(self) -> float | None:
        return _recall(self.tp, self.fn)

    @property
    def f1(self) -> float | None:
        return _f1_score(self.precision, self.recall)

    @property
    def fdp(self) -> float | None:
        return _fdp(self.tp, self.fp)

    @property
    def abstention_rate(self) -> float | None:
        """Abstentions / all rule outcomes (design §5.3)."""
        return safe_div(self.abstentions, self.raw_candidates + self.abstentions)

    @property
    def rejection_rate(self) -> float | None:
        """Rejected / attempted candidates (founder §5; e2e only)."""
        if self.attempted == 0:
            return None
        return safe_div(self.rejected, self.attempted)

    @property
    def coverage(self) -> float | None:
        """Effective coverage: distinct emitted keys / (keys + abstentions)."""
        emitted_keys = self.tp + self.fp
        return safe_div(emitted_keys, emitted_keys + self.abstentions)

    @property
    def hard_negative_emission_rate(self) -> float | None:
        return safe_div(self.hard_negatives_emitted, self.hard_negatives_total)


def fmt(value: float | None) -> str:
    """Format a metric for the tables: 3 decimals, or '—' when undefined."""
    if value is None:
        return "—"
    return f"{value:.3f}"


def table_lines(
    rows: list[CategoryMetrics], title: str, *, overall: CategoryMetrics | None = None
) -> list[str]:
    """Render the per-category metric table as plain-text lines."""
    lines = [
        title,
        "category               P       R       F1      support  FDP     rej     "
        "abst    cover   HN-emit",
    ]
    for row in rows:
        lines.append(
            f"{row.category:<22} {fmt(row.precision):>6} {fmt(row.recall):>6} "
            f"{fmt(row.f1):>6} {row.support:>7} {fmt(row.fdp):>6} "
            f"{fmt(row.rejection_rate):>6} {fmt(row.abstention_rate):>6} "
            f"{fmt(row.coverage):>6} "
            f"{row.hard_negatives_emitted:>2}/{row.hard_negatives_total:<5}"
        )
    if overall is not None:
        lines.append(
            f"{'OVERALL':<22} {fmt(overall.precision):>6} {fmt(overall.recall):>6} "
            f"{fmt(overall.f1):>6} {overall.support:>7} {fmt(overall.fdp):>6} "
            f"{fmt(overall.rejection_rate):>6} {fmt(overall.abstention_rate):>6} "
            f"{fmt(overall.coverage):>6} "
            f"{overall.hard_negatives_emitted:>2}/{overall.hard_negatives_total:<5}"
        )
    return lines


# ---------------------------------------------------------------------------
# Manifest / gold-input construction
# ---------------------------------------------------------------------------


def _gold_clause(manifest_clause: dict, ordinal: int) -> SimpleNamespace:
    """One gold clause input: correct type, spans, text (integrity-test
    reconstruction), high confidence (correctly specified), no rival
    (the manifest records rivals per annotation, not per clause).

    Clause number and heading come DIRECTLY from the manifest
    (schema 0.2): ``clause_number`` is None for the four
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


def _fn_list_sort_key(item: dict) -> tuple:
    """Deterministic order for a false-negative record (F-19 B).

    Mirrors ``m3b_metrics.sorted_gold_keys`` on the stored dict
    form: contract, category, clause ids, annotation id. Clause
    ids may be ``None`` (unmapped end-to-end spans) — compare by
    string form, never fail.
    """
    return (
        item["contract"],
        item["category"],
        tuple(str(c) for c in item["clause_ids"]),
        item["annotation"],
    )


def _fp_list_sort_key(item: dict) -> tuple:
    """Deterministic order for a false-positive record (F-19 B).

    Mirrors ``m3b_metrics.sorted_emitted_keys`` on the stored
    dict form: contract, category, clause ids, rule ids.
    """
    return (
        item["contract"],
        item["category"],
        tuple(str(c) for c in item["clause_ids"]),
        tuple(item["rule_ids"]),
    )


def _print_and_store(split: str, level: str, rows, overall, extra: dict) -> None:
    title = (
        f"M3-C-R3 {level} — {split.upper()}  "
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
    report = extra.get("abstention_report")
    if report is not None:
        # Per-reason breakdown (F-19 workstream B): rows only, keys
        # sorted by the report builder. Each breakdown sums to the
        # same abstention total — never add the two together.
        print(
            "abstentions by reason: "
            + ", ".join(f"{r}={n}" for r, n in report["abstentions_by_reason"].items())
            + f"  (total {report['abstentions']}, source {report['source']})"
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
# Gate assertions (frozen thresholds — see the module docstring)
# ---------------------------------------------------------------------------


def _collect_gate_bars(result: dict, level: str) -> list[tuple[str, bool, str]]:
    """Compute EVERY frozen judged threshold for one (level, split) result.

    Returns one ``(bar id, passed, message)`` tuple per bar WITHOUT
    raising, so a failing bar never aborts the run before the later
    bars are computed — the R2 BAR-7 LESSON: the R2 e2e test aborted
    at the CS-recall assertion inside ``_assert_gate_bars`` before
    reaching its per-contract zero-recall loop, so bar 7 was computed
    from JSON, not asserted. Here every bar is collected first and
    asserted once, at the end, by ``_assert_gate_bars``.

    Bars (docs/m3/39 §1): 1 overall precision >= 0.80; 2 overall
    recall >= 0.60; 3 overall FDP <= 0.20; 4 per-category FDP <= 0.30
    for every adequately supported category (>= 10 gold positives),
    one bar per category; 5 evidence-verification rejection <= 0.05
    (end-to-end level only — the gold level attempts nothing at the
    gate, so its rejection rate is None and the bar is recorded as a
    vacuous pass there); 11 ``confidentiality_survival`` recall >=
    0.80; 12 ``indemnity_scope`` recall >= 0.90. Bar 7 (zero-recall
    structural gate) is collected separately by
    ``_collect_zero_recall_bar`` — it needs the per-contract
    end-to-end table, which only the e2e level has. Bar 6
    (targeted-family F1) lives in the segmentation test; bars 8–10
    (the three zero invariants) live in their own scenario tests.
    """
    bars: list[tuple[str, bool, str]] = []
    overall = result["overall"]
    bars.append(
        (
            "1-overall-precision",
            overall.precision is not None and overall.precision >= PRECISION_MIN,
            f"{level} gate: overall precision {overall.precision} vs bar >= {PRECISION_MIN}",
        )
    )
    bars.append(
        (
            "2-overall-recall",
            overall.recall is not None and overall.recall >= RECALL_MIN,
            f"{level} gate: overall recall {overall.recall} vs bar >= {RECALL_MIN}",
        )
    )
    bars.append(
        (
            "3-overall-fdp",
            overall.fdp is not None and overall.fdp <= FDP_MAX,
            f"{level} gate: overall FDP {overall.fdp} vs bar <= {FDP_MAX}",
        )
    )
    for row in result["rows"]:
        if row.support >= ADEQUATE_SUPPORT_MIN:
            bars.append(
                (
                    f"4-per-category-fdp-{row.category}",
                    row.fdp is not None and row.fdp <= PER_CATEGORY_FDP_MAX,
                    f"{level} gate: {row.category} FDP {row.fdp} vs bar <= "
                    f"{PER_CATEGORY_FDP_MAX} (support {row.support})",
                )
            )
    if overall.rejection_rate is not None:
        bars.append(
            (
                "5-evidence-rejection",
                overall.rejection_rate <= REJECTION_MAX,
                f"{level} gate: evidence-verification rejection rate "
                f"{overall.rejection_rate} vs bar <= {REJECTION_MAX}",
            )
        )
    else:
        bars.append(
            (
                "5-evidence-rejection",
                True,
                f"{level} gate: evidence-verification rejection rate not "
                "attempted at this level (vacuous pass)",
            )
        )
    # R3 gates (frozen before the gate run; docs/m3/39 §1 bars 11–12).
    by_cat = {row.category: row for row in result["rows"]}
    cs = by_cat["confidentiality_survival"]
    bars.append(
        (
            "11-confidentiality-survival-recall",
            cs.recall is not None and cs.recall >= CS_RECALL_MIN,
            f"{level} gate: confidentiality_survival recall {cs.recall} vs bar >= "
            f"{CS_RECALL_MIN} (support {cs.support}; improvement target "
            f"{CS_RECALL_TARGET})",
        )
    )
    ind = by_cat["indemnity_scope"]
    bars.append(
        (
            "12-indemnity-scope-recall",
            ind.recall is not None and ind.recall >= INDEMNITY_RECALL_MIN,
            f"{level} gate: indemnity_scope recall {ind.recall} vs bar >= "
            f"{INDEMNITY_RECALL_MIN} (support {ind.support})",
        )
    )
    return bars


def _collect_zero_recall_bar(result: dict, level: str) -> tuple[str, bool, str]:
    """Bar 7: no supported TEST contract has zero end-to-end recall.

    Computed from the same result dict the other bars use, so it is
    collected alongside them and asserted by the same single assert —
    never computed from a results JSON after the fact (R2 BAR-7 LESSON).
    """
    per_contract = result["extra"]["per_contract"]
    zero = [
        entry["contract"]
        for entry in per_contract
        if entry["gold_annotations"] >= 5
        and (entry["e2e_recall"] is None or entry["e2e_recall"] <= 0)
    ]
    worst = min(
        (entry["e2e_recall"] for entry in per_contract if entry["e2e_recall"] is not None),
        default=None,
    )
    return (
        "7-zero-recall-contracts",
        not zero,
        f"{level} gate: supported contracts with zero end-to-end recall: "
        f"{zero if zero else 'none'} (min per-contract recall {worst})",
    )


def _assert_gate_bars(
    result: dict, level: str, extra_bars: list[tuple[str, bool, str]] | None = None
) -> None:
    """Print EVERY collected bar, then assert all of them at once.

    One assert, after every bar has been computed and printed: a
    failure on bar 1 (or 11) can no longer hide the outcome of bar 7
    or the CS 0.90 target line, which the caller prints before this
    call. A green suite never stands for a failed gate, and a failed
    gate names every failing bar in one message.
    """
    bars = _collect_gate_bars(result, level) + list(extra_bars or [])
    for bar_id, passed, message in bars:
        print(f"gate bar {bar_id}: {'PASS' if passed else 'FAIL'} — {message}")
    failed = [message for _bar_id, passed, message in bars if not passed]
    assert not failed, f"{level} gate FAILED on {len(failed)} bar(s):\n" + "\n".join(failed)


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
    # Abstention rows for the per-reason report (F-19 B): one
    # (reason, category) pair per engine abstention, in contract
    # order. The gold level never persists outcomes, so these are
    # in-memory engine rows (source "engine"), not DB rows.
    abst_records: list[tuple[str, str]] = []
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
            abst_records.append((abst.reason, abst.category))
        tp_cat = {c: 0 for c in ACTIVE_CATEGORIES}
        fp_cat = {c: 0 for c in ACTIVE_CATEGORIES}
        fn_cat = {c: 0 for c in ACTIVE_CATEGORIES}
        for key in match.tp_keys:
            tp_cat[key.category] += 1
        # F-19 workstream B: fn_keys / fp_keys are SETS — iterating
        # them yields hash order, which varies between runs. Sort
        # on stable identification fields so the same logical
        # inputs always produce the same ordered lists. Scores are
        # untouched: this only orders the diagnostic lists.
        for key in sorted_emitted_keys(match.fp_keys):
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
        for key in sorted_gold_keys(match.fn_keys):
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
    # F-19 workstream B: belt-and-braces — the per-contract lists
    # are already built in sorted-key order; sort the combined
    # lists once more so the stored order depends on record
    # content alone, never on iteration order.
    fp_list.sort(key=_fp_list_sort_key)
    fn_list.sort(key=_fn_list_sort_key)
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
        # F-19 workstream B: structured per-reason abstention
        # report (engine rows — the gold level persists nothing).
        # Reconciled: the builder raises if the row count disagrees
        # with overall.abstentions.
        "abstention_report": build_abstention_report(
            raw_candidates=overall.raw_candidates,
            emitted_findings=overall.tp + overall.fp,
            rejected_verification=overall.rejected,
            abstention_records=abst_records,
            rule_version=RULE_VERSION,
            classifier_version=CLASSIFIER,
            analysis_run_ids=(),
            source="engine",
            total_abstentions=overall.abstentions,
        ),
    }
    _print_and_store(split, "gold", rows, overall, extra)
    return {"rows": rows, "overall": overall, "extra": extra}


def test_m3c_r3_gold_dev() -> None:
    """GOLD level, DEV split (development material, reported not gated)."""
    result = _evaluate_gold_split("dev")
    assert result["overall"].support == EXPECTED_DEV_ANNOTATIONS


@pytest.mark.skipif(
    os.environ.get(GATE_ENV_VAR) != "1",
    reason=GATE_SKIP_REASON,
)
def test_m3c_r3_gold_test() -> None:
    """GOLD level, TEST split — the gate run. Evaluated ONCE; see
    the module docstring for the no-changes-after-TEST rule.

    Gold-authoring guard: the rules run on correctly specified gold
    clauses must clear the same frozen bars as the end-to-end level
    (overall precision/recall/FDP + per-category FDP) — a gold-level
    miss is an authoring error, not a classifier error, and it must
    fail the gate here, not surface as an end-to-end mystery.
    """
    result = _evaluate_gold_split("test")
    assert result["overall"].support == EXPECTED_TEST_ANNOTATIONS
    _assert_gate_bars(result, "gold")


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

    Same pattern as conftest.seeded_db, extended to the M3-C risk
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
                    f"m3c-r3-eval-1 {contract['id']}",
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
                    f"m3c-r3-eval/{contract['filename']}",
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
    attribution for every FP/FN and the per-contract end-to-end
    recall (structural reliability gate, M3-C-R3 only).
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
        # Rival labels (workstream D): read the persisted
        # ``clauses.secondary_candidate`` column when it exists.
        # On this branch the column is absent (D's migration has not
        # landed), so ``rival_persisted`` is False and availability is
        # recorded as "not persisted" — the gate must NOT fail merely
        # because the migration is absent. When the column exists,
        # rival availability/correctness are measured on the persisted
        # rows (a rival is correct when it equals the gold label).
        rival_persisted = False
        rival_available = 0
        rival_correct = 0
        if clauses:
            try:
                rival_persisted = "secondary_candidate" in type(clauses[0]).__table__.c
            except Exception:
                rival_persisted = False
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
                if rival_persisted:
                    rival = getattr(clause, "secondary_candidate", None)
                    if rival is not None:
                        rival_available += 1
                        if rival == manifest_clause["label"]:
                            rival_correct += 1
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
        # F-19 workstream B: snapshot the abstention reason with
        # each outcome row (persisted ``risk_rule_outcomes`` rows
        # are the reconciliation source for the e2e report — the
        # reason is read here, while the session is open).
        outcome_rows = [(o.outcome, o.candidate_category, o.abstention_reason) for o in outcomes]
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
    for key in sorted_emitted_keys(match.fp_keys):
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
    for key in sorted_gold_keys(match.fn_keys):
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
    # F-19 workstream B: one (reason, category) pair per PERSISTED
    # abstained outcome row — the e2e report reconciles against
    # these rows, not against in-memory engine output.
    abst_records: list[tuple[str, str]] = []
    for outcome_name, outcome_cat, outcome_reason in outcome_rows:
        if outcome_name == "abstained":
            abst_by_cat[outcome_cat] += 1
            # The outcome CHECK constraint guarantees a reason on
            # abstained rows (tables.py ck_risk_rule_outcomes_
            # abstention); assert rather than silently counting a
            # reason-less row.
            assert outcome_reason is not None, (
                f"persisted abstained outcome for run {run_id} "
                f"category {outcome_cat} has no abstention_reason"
            )
            abst_records.append((outcome_reason, outcome_cat))
        elif outcome_name == "rejected_verification":
            rej_by_cat[outcome_cat] += 1
            att_by_cat[outcome_cat] += 1
        elif outcome_name == "candidate":
            cand_by_cat[outcome_cat] += 1
            att_by_cat[outcome_cat] += 1
    tp_total = sum(tp_cat.values())
    fn_total = sum(fn_cat.values())
    return {
        "contract": contract["id"],
        "run_id": run_id,
        "run_status": run_status,
        "segmented_clauses": segmented_count,
        "manifest_clauses": len(contract["clauses"]),
        "gold_annotations": len(contract["risk_annotations"]),
        "e2e_recall": (tp_total / (tp_total + fn_total)) if (tp_total + fn_total) else None,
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
        "abstention_records": abst_records,
        "rejected": rej_by_cat,
        "attempted": att_by_cat,
        "candidates": cand_by_cat,
        "findings_persisted": findings_count,
        "rival_persisted": rival_persisted,
        "rival_available": rival_available,
        "rival_correct": rival_correct,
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
    # F-19 workstream B: persisted abstention rows + run identity,
    # aggregated across contracts for the per-run report.
    abst_records: list[tuple[str, str]] = []
    run_ids: list[str] = []
    for contract_id in manifest["splits"][split]:
        contract = manifest["contracts"][contract_id]
        detail = _run_e2e_contract(contract)
        per_contract.append(detail)
        abst_records.extend(detail["abstention_records"])
        run_ids.append(detail["run_id"])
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
    # F-19 workstream B: the per-contract FP/FN lists are already
    # built in sorted-key order, but the split-level lists are an
    # EXTEND of per-contract lists — sort once more on the stored
    # dict form so the combined list is deterministic regardless
    # of contract iteration order.
    fp_list.sort(key=_fp_list_sort_key)
    fn_list.sort(key=_fn_list_sort_key)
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
        # F-19 workstream B: structured per-reason abstention
        # report, reconciled against PERSISTED outcome rows
        # (abstention_records carry the persisted reason of every
        # abstained row; the builder raises if the row count
        # disagrees with overall.abstentions).
        "abstention_report": build_abstention_report(
            raw_candidates=overall.raw_candidates,
            emitted_findings=sum(d["findings_persisted"] for d in per_contract),
            rejected_verification=overall.rejected,
            abstention_records=abst_records,
            rule_version=RULE_VERSION,
            classifier_version=CLASSIFIER,
            analysis_run_ids=run_ids,
            source="persisted_outcomes",
            total_abstentions=overall.abstentions,
            attempted_candidates=overall.attempted,
        ),
        "upstream_attribution": {
            "fp_upstream": upstream_fp,
            "fp_rule": rule_fp,
            "fn_upstream": upstream_fn,
            "fn_rule": rule_fn,
        },
        "rival_labels": {
            # "not persisted" when D's migration has not landed:
            # persisted=False and available/correct 0 by construction.
            "persisted": per_contract[0]["rival_persisted"] if per_contract else False,
            "available": sum(d["rival_available"] for d in per_contract),
            "correct": sum(d["rival_correct"] for d in per_contract),
        },
        "per_contract": [
            {
                "contract": d["contract"],
                "run_id": d["run_id"],
                "segmented_clauses": d["segmented_clauses"],
                "manifest_clauses": d["manifest_clauses"],
                "gold_annotations": d["gold_annotations"],
                "e2e_recall": d["e2e_recall"],
                "unmapped_segments": d["unmapped_segments"],
                "findings_persisted": d["findings_persisted"],
            }
            for d in per_contract
        ],
    }
    _print_and_store(split, "end-to-end", rows, overall, extra)
    return {"rows": rows, "overall": overall, "extra": extra}


def test_m3c_r3_e2e_dev(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """END-TO-END level, DEV split (development material, reported not gated)."""
    result = _evaluate_e2e_split("dev")
    assert result["overall"].support == EXPECTED_DEV_ANNOTATIONS


@pytest.mark.skipif(
    os.environ.get(GATE_ENV_VAR) != "1",
    reason=GATE_SKIP_REASON,
)
def test_m3c_r3_e2e_test(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """END-TO-END level, TEST split — the gate run. Evaluated ONCE;
    see the module docstring for the no-changes-after-TEST rule.

    Asserts EVERY frozen judged threshold (the M3-C gap is not
    repeated): overall precision >= 0.80, overall recall >= 0.60,
    overall FDP <= 0.20, per-category FDP <= 0.30 (every adequately
    supported category), evidence-verification rejection <= 0.05 —
    via ``_collect_gate_bars`` + ``_assert_gate_bars`` — plus the
    structural reliability gate, collected as bar 7 in the same
    pass. The three zero invariants (incorrectly verified refs = 0,
    cross-tenant leakage = 0, stale-as-current = 0) are asserted by
    the scenario tests in this file, which run ungated on DEV
    material in every suite run.

    Structural reliability gate (M3-C-R3 only, frozen before the gate):
    every TEST contract carries >= 5 gold risk annotations, so every
    TEST contract must have non-zero end-to-end recall — a contract
    whose issues are all missed end-to-end fails the gate even when
    the overall recall bar is met. Collect-then-assert (R2 BAR-7
    LESSON): the CS target line is printed FIRST, every bar is
    collected, and only then does the single assert run — no bar
    can abort the run before bar 7 is computed and reported.
    """
    result = _evaluate_e2e_split("test")
    assert result["overall"].support == EXPECTED_TEST_ANNOTATIONS
    for entry in result["extra"]["per_contract"]:
        assert entry["gold_annotations"] >= 5, entry
    # R3 reporting (not bars): CS recall against the 0.90 improvement
    # target, and per-category recall for ALL categories (already in
    # the printed rows). No systematic indemnity/confidentiality
    # confusion and no unsupported confidentiality findings from
    # broader duty patterns are judged from the CS FDP bar (asserted
    # below, <= 0.30) together with the FP attribution in the printed
    # false-positive list. Printed BEFORE the assert, so it is
    # reported even when an earlier bar fails.
    by_cat = {row.category: row for row in result["rows"]}
    cs_row = by_cat["confidentiality_survival"]
    print(
        f"R3 target: confidentiality_survival recall {fmt(cs_row.recall)} "
        f"vs improvement target {CS_RECALL_TARGET} (asserted bar "
        f"{CS_RECALL_MIN}); indemnity_scope recall "
        f"{fmt(by_cat['indemnity_scope'].recall)} vs bar "
        f"{INDEMNITY_RECALL_MIN}"
    )
    _assert_gate_bars(
        result,
        "end-to-end",
        extra_bars=[_collect_zero_recall_bar(result, "end-to-end")],
    )


# ---------------------------------------------------------------------------
# SEGMENTATION level (the M3-C-R3 question: real segmenter, real M1 text)
# ---------------------------------------------------------------------------


def _versioned_segmenter(version: str):
    """Adapter over ``segment_document(pages, classifier_version=version)``.

    Mirrors the M2-C harness ``_versioned_segmenter`` (same dict
    protocol, same confidence-word mapping) but pins the rule version
    explicitly, so the frozen and the new rule sets can be run side
    by side over the same corpus without touching the module default.
    """

    from app.services.segmentation import segment_document

    def run(pages: list, text: str) -> list[dict]:
        return [
            {
                "start_char": c.start_char,
                "end_char": c.end_char,
                "clause_type": c.clause_type,
                "confidence": _CONFIDENCE_WORDS.get(c.classification_confidence, 0.9),
                # Rival label, in-memory only (``SegmentedClause.
                # secondary_candidate``, m2c-rules-2+): the runner-up
                # type on a tie or close contest. Carried through so
                # the segmentation level can report rival availability
                # and correctness over exactly-matched pairs.
                "secondary_candidate": getattr(c, "secondary_candidate", None),
            }
            for c in segment_document(pages, classifier_version=version)
        ]

    return run


def _document_text_and_pages(filename: str) -> tuple[str, list]:
    """Extract a fixture with the real M1 pipeline.

    Returns (joined text, extracted pages). The joined text uses the
    dataset coordinate system: page texts joined with a single
    ``"\\n"`` separator (docs/m2/03 §3). A DOCX is one page, so its
    text is unchanged.
    """
    data = (FIXTURES / filename).read_bytes()
    mime = PDF_MIME if filename.endswith(".pdf") else DOCX_MIME
    result = parse_document(data, mime)
    return "\n".join(p.text for p in result.pages), result.pages


def _evaluate_segmentation_split(split: str) -> dict:
    """Run the segmenter over one split; return segmentation metrics.

    Same metric definitions as the M2-A / M2-C harnesses (docs/m2/03
    §5): exact-boundary segmentation P/R/F1 (headline),
    classification over exactly-matched pairs only, abstentions
    (label ``other`` or confidence < 0.5) over all valid predicted
    segments (the M2-B corrected denominator, docs/m2/03 §12.6),
    completeness (correctly segmented AND classified clauses / all
    expected clauses). Additionally: exact-boundary recall per
    contract, and the targeted unnumbered-ALL-CAPS-PDF family's
    exact-boundary F1.
    """
    _require_versions_for_e2e()
    manifest = load_manifest()
    segmenter = _versioned_segmenter(CLASSIFIER)
    expected_all: list[dict] = []
    predicted_all: list[dict] = []
    matched_pairs: list[tuple[dict, dict]] = []
    abstentions = 0
    invalid_predictions = 0
    per_contract: dict[str, dict] = {}
    targeted_expected: list[dict] = []
    targeted_predicted: list[dict] = []
    for contract_id in manifest["splits"][split]:
        contract = manifest["contracts"][contract_id]
        text, pages = _document_text_and_pages(contract["filename"])
        expected = contract["clauses"]
        predicted_raw = segmenter(pages, text)
        predicted: list[dict] = []
        for p in predicted_raw:
            start, end = p["start_char"], p["end_char"]
            if not (0 <= start < end <= len(text)):
                invalid_predictions += 1
                continue
            predicted.append(p)
        expected_all.extend(expected)
        predicted_all.extend(predicted)
        if contract_id in TARGETED_FAMILY:
            targeted_expected.extend(expected)
            targeted_predicted.extend(predicted)
        for p in predicted:
            if p["clause_type"] == "other" or p["confidence"] < LOW_CONFIDENCE:
                abstentions += 1
        for e in expected:
            span = (e["start_char"], e["end_char"])
            match = next(
                (p for p in predicted if (p["start_char"], p["end_char"]) == span),
                None,
            )
            if match is not None:
                matched_pairs.append((e, match))
        per_contract[contract_id] = exact_metrics(expected, predicted)
    seg = exact_metrics(expected_all, predicted_all)
    cls = classification_metrics(matched_pairs)
    abstention_rate = abstentions / len(predicted_all) if predicted_all else 0.0
    correctly_segmented_and_classified = sum(
        1 for e, p in matched_pairs if e["label"] == p["clause_type"]
    )
    completeness = correctly_segmented_and_classified / len(expected_all) if expected_all else 0.0
    targeted = exact_metrics(targeted_expected, targeted_predicted)
    # Rival labels (in-memory classifier output): availability and
    # correctness over exactly-matched pairs — the X-03 signal. A
    # rival is "correct" when it equals the gold label (the
    # classifier's runner-up was right). The targeted defect shows
    # here as a high indemnity→confidentiality confusion cell with
    # the rival (indemnity) correct.
    rival_available = sum(1 for _e, p in matched_pairs if p.get("secondary_candidate"))
    rival_correct = sum(
        1
        for e, p in matched_pairs
        if p.get("secondary_candidate") and p["secondary_candidate"] == e["label"]
    )
    ind_to_conf = cls["confusion"].get("indemnity", {}).get("confidentiality", 0)
    conf_to_ind = cls["confusion"].get("confidentiality", {}).get("indemnity", 0)
    print(
        f"M3-C-R3 segmentation — {split.upper()}  "
        f"(classifier {CLASSIFIER}; abstention = label 'other' OR confidence < 0.5)"
    )
    print(
        f"exact-boundary: P={seg['precision']:.3f} R={seg['recall']:.3f} "
        f"F1={seg['f1']:.3f}  (TP {seg['true_positives']}/{seg['expected']} "
        f"expected, {seg['predicted']} predicted, {invalid_predictions} invalid)"
    )
    print(
        f"matched-only classification: accuracy={cls['accuracy']:.3f} "
        f"macro-F1={cls['macro_f1']:.3f}  (matched {cls['matched']}, "
        f"correct {cls['correct']})"
    )
    print(
        f"abstentions: {abstentions} ({abstention_rate:.1%} of predictions)  "
        f"completeness: {completeness:.3f} "
        f"({correctly_segmented_and_classified}/{len(expected_all)})"
    )
    print(
        f"targeted unnumbered-PDF family: P={targeted['precision']:.3f} "
        f"R={targeted['recall']:.3f} F1={targeted['f1']:.3f}  "
        f"(TP {targeted['true_positives']}/{targeted['expected']} expected, "
        f"{targeted['predicted']} predicted)"
    )
    print(
        f"rival labels (matched pairs): available {rival_available}/"
        f"{len(matched_pairs)}, correct {rival_correct}  "
        f"indemnity→confidentiality confusion: {ind_to_conf}, "
        f"confidentiality→indemnity: {conf_to_ind}"
    )
    for contract_id, vals in sorted(per_contract.items()):
        print(
            f"  {contract_id}: exact F1={vals['f1']:.3f} "
            f"(P={vals['precision']:.3f} R={vals['recall']:.3f})"
        )
    stored = {}
    if RESULTS_JSON.exists():
        stored = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
    stored[f"{split}:segmentation"] = {
        "versions": {"classifier_version": CLASSIFIER, "rule_version": RULE_VERSION},
        "exact": seg,
        "classification": {
            "accuracy": cls["accuracy"],
            "macro_f1": cls["macro_f1"],
            "matched": cls["matched"],
            "correct": cls["correct"],
            "per_class": cls["per_class"],
            "confusion": cls["confusion"],
        },
        "abstentions": abstentions,
        "abstention_rate": abstention_rate,
        "completeness": completeness,
        "targeted_family_exact": targeted,
        "per_contract_exact": per_contract,
        "invalid_predictions": invalid_predictions,
        "rival_labels": {
            "available": rival_available,
            "correct": rival_correct,
            "matched_pairs": len(matched_pairs),
        },
        "indemnity_confidentiality_confusion": {
            "indemnity_to_confidentiality": ind_to_conf,
            "confidentiality_to_indemnity": conf_to_ind,
        },
    }
    RESULTS_JSON.parent.mkdir(exist_ok=True)
    RESULTS_JSON.write_text(json.dumps(stored, indent=2), encoding="utf-8")
    return {
        "exact": seg,
        "classification": cls,
        "abstentions": abstentions,
        "abstention_rate": abstention_rate,
        "completeness": completeness,
        "targeted_family_exact": targeted,
        "per_contract": per_contract,
        "expected_clauses": len(expected_all),
        "rival_labels": {
            "available": rival_available,
            "correct": rival_correct,
            "matched_pairs": len(matched_pairs),
        },
        "indemnity_confidentiality_confusion": {
            "indemnity_to_confidentiality": ind_to_conf,
            "confidentiality_to_indemnity": conf_to_ind,
        },
    }


def test_m3c_r3_segmentation_dev() -> None:
    """SEGMENTATION level, DEV split (development material, reported not gated)."""
    result = _evaluate_segmentation_split("dev")
    assert result["expected_clauses"] == EXPECTED_DEV_CLAUSES


@pytest.mark.skipif(
    os.environ.get(GATE_ENV_VAR) != "1",
    reason=GATE_SKIP_REASON,
)
def test_m3c_r3_segmentation_test() -> None:
    """SEGMENTATION level, TEST split — the gate run. Evaluated ONCE;
    see the module docstring for the no-changes-after-TEST rule.

    Structural reliability gate (M3-C-R3 only, frozen before the gate):
    the targeted unnumbered-ALL-CAPS-PDF family must reach
    exact-boundary segmentation F1 >= 0.90 — the family whose
    section-level merging destroyed R2 franchise-02 (16 segments
    vs 40 gold clauses).
    """
    result = _evaluate_segmentation_split("test")
    assert result["expected_clauses"] == EXPECTED_TEST_CLAUSES
    assert result["targeted_family_exact"]["f1"] >= TARGETED_FAMILY_F1_MIN, (
        f"structural gate: targeted-family exact-boundary F1 "
        f"{result['targeted_family_exact']['f1']:.3f} < {TARGETED_FAMILY_F1_MIN}"
    )


# ---------------------------------------------------------------------------
# Stale / invalid-reference scenarios (zero invariants)
# ---------------------------------------------------------------------------


def test_m3c_r3_stale_after_resegmentation(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """Re-segmentation stales old findings; none is exposed as current
    verified (design §7.2). Uses one DEV contract through the real
    pipeline, then re-segments the same version."""
    _require_versions_for_e2e()
    manifest = load_manifest()
    contract = manifest["contracts"]["m3c-r3-nda-01"]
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


def test_m3c_r3_invalid_reference_rejected(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """A candidate whose quoted text is forged rejects at the gate
    (TEXT_MISMATCH) and persists NO rows (design §6.2)."""
    _require_versions_for_e2e()
    manifest = load_manifest()
    contract = manifest["contracts"]["m3c-r3-nda-01"]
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


def test_m3c_r3_cross_tenant_isolated(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """A second tenant's user cannot analyse or list another tenant's
    contract: 404, no leakage (design §3.1 P-06)."""
    _require_versions_for_e2e()
    manifest = load_manifest()
    contract = manifest["contracts"]["m3c-r3-nda-01"]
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


def test_m3c_r3_zero_incorrectly_verified_refs(eval_seed) -> None:  # type: ignore[no-untyped-def]
    """Zero-invariant evidence: every persisted evidence span
    re-verifies OK through the M3-A verifier, and no persisted span
    carries a non-'verified' status (design §4.3/§6). Runs the full
    DEV e2e set and re-verifies every span it persisted."""
    result = _evaluate_e2e_split("dev")
    assert result["overall"].support == EXPECTED_DEV_ANNOTATIONS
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


def test_m3c_r3_abstention_scenarios() -> None:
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

    # --- natural A-02: distribution-01's "shall pay ... in due course". ---
    # A payment clause with no amount, no fee pattern and no timing
    # pattern: all four payment_terms rules abstain A-02 and no
    # payment_terms candidate cites the clause. Unlike the X-02/X-03
    # variants above this is the clause as authored, not a flag flip —
    # the corpus's natural A-02 example (docs/m3/39 §6). Found by its
    # text, never by a hardcoded clause id: the id shifted with the
    # R1 skeleton (it was m3c-distribution-01-c45 in M3-C).
    manifest = load_manifest()
    d6 = manifest["contracts"]["m3c-r3-distribution-01"]
    d6_clauses, d6_pages = _gold_inputs(d6)
    d6_target = next(
        c
        for c, mc in zip(d6_clauses, d6["clauses"], strict=True)
        if "in due course" in mc["expected_text"]
    )
    d6_res = _run(d6_clauses, d6_pages)
    assert not _cites(
        [c for c in d6_res.candidates if c.category == "payment_terms"],
        d6_target.id,
    ), (
        "distribution-01 'in due course' clause cited by a payment_terms "
        "candidate (expected: A-02 abstention)"
    )
    for rule_id in (
        "m3b-payment_terms-01",
        "m3b-payment_terms-02",
        "m3b-payment_terms-03",
        "m3b-payment_terms-04",
    ):
        assert any(
            a.rule_id == rule_id and a.reason == "A-02" and a.clause_id == d6_target.id
            for a in d6_res.abstentions
        ), f"expected A-02 abstention from {rule_id} on the 'in due course' clause"


def test_no_m2_or_m3b_corpora_used() -> None:
    """The M3-C-R3 evaluation material is ``m3c-r3-eval-1`` ONLY. The
    ``m2a``–``m2d-eval-1`` corpora are not used as training or
    evaluation material here, and neither are the spent ``m3b-eval-1``,
    ``m3b-r1-eval-1``, ``m3b-r2-eval-1``, ``m3c-eval-1``,
    ``m3c-r1-eval-1`` or ``m3c-r2-eval-1`` corpora:
    this harness reads only the m3c-r3 manifest and fixtures, and its
    generator never imports or reads any earlier corpus."""
    manifest = load_manifest()
    assert manifest["dataset_version"] == "m3c-r3-eval-1"
    assert manifest["rule_set_version"] == "m3b-rules-3"
    assert set(manifest["splits"]) == {"dev", "test"}
    fixture_names = {p.name for p in FIXTURES.iterdir() if p.is_file()}
    assert "manifest.json" in fixture_names
    assert not any(name.startswith(("m2a", "m2b", "m2c", "m2d")) for name in fixture_names), (
        fixture_names
    )
    # Every fixture is an m3c-r3 file: no m3b-eval-1 (spent),
    # m3b-r1-eval-1, m3b-r2-eval-1, m3c-eval-1 or m3c-r2-eval-1 (spent) material.
    assert all(name == "manifest.json" or name.startswith("m3c-r3-") for name in fixture_names), (
        fixture_names
    )


# ---------------------------------------------------------------------------
# Dataset integrity + determinism (self-contained: no separate dataset test)
# ---------------------------------------------------------------------------


def test_m3c_r3_dataset_integrity() -> None:
    """Manifest + fixtures are internally consistent (no rule code needed).

    Checks: version fields, per-file SHA-256, dataset hash recomputed
    from the canonical contracts map, document-text SHA-256 via the
    real M1 extraction, every annotated clause span reconstructs its
    expected text exactly from real M1 extraction, spans in document
    order and non-overlapping, labels inside the taxonomy,
    annotations referencing existing clause ids in the same contract
    with severities in the six review-priority labels, no duplicate
    (category, clause-set) per contract, hard negatives referencing
    existing clauses with no same-category collision against a gold
    annotation, the FREEZE DISCIPLINE (no ``segmented_label`` /
    ``segmented_confidence`` / ``upstream_errors`` key anywhere in the
    manifest — the R2 deviation is not repeated), every
    confidentiality clause carrying a duty-shape tag with at least
    10 distinct token-less shapes per split, the manifest's
    ``clause_shapes`` table recomputed from the clauses, coverage gaps recorded for
    the dormant rules, at least one deliberately ambiguous ``other``
    region per split, clause ``number``/``heading`` fields present
    (schema 0.2 — the harness uses them directly instead of
    regex-parsing numbers from text), per-category support asserted
    (TEST >= 10 positives + 10 hard negatives, DEV >= 5 + 5 per
    ACTIVE category) — if the dataset is short the test FAILS and
    the dataset is fixed, never the test — and the M3-C-R1 typesetting
    record: every PDF contract carries real layout signals
    (paragraph gap strictly larger than line pitch; heading larger
    than body or bold), and the targeted unnumbered-ALL-CAPS-PDF
    family is exactly the four contracts named in ``TARGETED_FAMILY``.
    """
    manifest = load_manifest()
    assert set(manifest["splits"]) == {"dev", "test"}
    dev = manifest["splits"]["dev"]
    test = manifest["splits"]["test"]
    assert len(dev) == 6 and len(test) == 6
    assert not (set(dev) & set(test)), "DEV/TEST must be disjoint at contract level"
    assert len(manifest["contracts"]) == EXPECTED_CONTRACTS
    contract_types = {
        "nda": 2,
        "service": 2,
        "supply": 2,
        "saas": 2,
        "franchise": 2,
        "distribution": 2,
    }
    seen_types: dict[str, int] = {}
    total_clauses = 0
    total_annotations = 0
    total_hard_negatives = 0
    clauses_per_split = {"dev": 0, "test": 0}
    ambiguous_per_split: dict[str, list[str]] = {"dev": [], "test": []}
    targeted_seen: set[str] = set()
    support: dict[str, dict[str, list[int]]] = {
        split: {cat: [0, 0] for cat in ACTIVE_CATEGORIES} for split in ("dev", "test")
    }
    for contract_id, contract in manifest["contracts"].items():
        split = contract["split"]
        assert split in ("dev", "test")
        assert contract_id in manifest["splits"][split]
        assert contract["id"] == contract_id
        seen_types[contract["contract_type"]] = seen_types.get(contract["contract_type"], 0) + 1
        path = FIXTURES / contract["filename"]
        assert path.exists(), path
        assert hashlib.sha256(path.read_bytes()).hexdigest() == contract["sha256"], contract_id
        text = document_text(contract["filename"])
        assert (
            hashlib.sha256(text.encode("utf-8")).hexdigest() == contract["document_text_sha256"]
        ), contract_id
        # M3-C typesetting (docs/m3/25 F8/F9): PDFs carry real layout
        # signals; DOCX controls carry none by design.
        if contract["kind"] == "pdf":
            ts = contract["typesetting_params"]
            assert ts["paragraph_gap"] > ts["line_pitch"], contract_id
            assert ts["heading_size"] > ts["body_size"] or "Bold" in ts["heading_font"], contract_id
            assert contract["typesetting"] in ("generous", "tight", "bold-small"), contract_id
        if contract["numbering_scheme"] == "unnumbered-caps" and contract["kind"] == "pdf":
            targeted_seen.add(contract_id)
        clause_ids: set[str] = set()
        prev_end = -1
        for clause in contract["clauses"]:
            assert clause["id"] not in clause_ids, clause["id"]
            clause_ids.add(clause["id"])
            assert clause["label"] in TAXONOMY_LABELS, clause
            assert isinstance(clause["ambiguous"], bool), clause["id"]
            # Freeze discipline (R3): the manifest records NO segmenter
            # output of any kind — no label, no confidence, no
            # upstream-error observation. A key's presence means the
            # freeze was broken at authoring time.
            assert "segmented_label" not in clause, clause["id"]
            assert "segmented_confidence" not in clause, clause["id"]
            # Clause shapes: every confidentiality clause carries one.
            if clause["label"] == "confidentiality":
                assert isinstance(clause.get("shape"), str) and clause["shape"], clause["id"]
            # Schema 0.2: authored clause number + heading, used by the
            # harness directly (no regex-parsing of numbers from text).
            # ``clause_number`` is None for the four unnumbered-heading
            # contracts — the engine tolerates it (``_cross_ref_to``
            # returns False for a None target). ``heading`` is the
            # attached section title for the first sub-clause under a
            # section and None for later sub-clauses (no section title
            # attaches there); the harness passes it through as-is —
            # ``operative_text`` keeps the full text for a None
            # heading, exactly as for a body-like fragment.
            assert clause["clause_number"] is None or (
                isinstance(clause["clause_number"], str) and clause["clause_number"]
            ), clause
            assert clause["heading"] is None or isinstance(clause["heading"], str), clause
            assert 0 <= clause["start_char"] < clause["end_char"] <= len(text)
            assert clause["start_char"] >= prev_end, f"spans out of order: {clause['id']}"
            assert text[clause["start_char"] : clause["end_char"]] == clause["expected_text"], (
                clause["id"]
            )
            assert clause["start_page"] <= clause["end_page"]
            if clause["ambiguous"]:
                ambiguous_per_split[split].append(clause["id"])
            prev_end = clause["end_char"]
            total_clauses += 1
            clauses_per_split[split] += 1
        seen_annotations: set[tuple[str, frozenset]] = set()
        positive_clauses: dict[str, set[str]] = {}
        for ann in contract["risk_annotations"]:
            assert ann["category"] in ACTIVE_CATEGORIES, ann
            assert ann["category"] not in DORMANT_CATEGORIES, ann
            assert ann["severity"] in SEVERITIES, ann
            assert 1 <= len(ann["clause_ids"]) <= 3, ann
            assert len(set(ann["clause_ids"])) == len(ann["clause_ids"]), ann
            for clause_id in ann["clause_ids"]:
                assert clause_id in clause_ids, ann
            key = (ann["category"], frozenset(ann["clause_ids"]))
            assert key not in seen_annotations, f"duplicate annotation: {ann}"
            seen_annotations.add(key)
            assert ann["rival"] is None or isinstance(ann["rival"], str), ann
            assert ann["note"], ann
            positive_clauses.setdefault(ann["category"], set()).update(ann["clause_ids"])
            support[split][ann["category"]][0] += 1
            total_annotations += 1
        for hn in contract["hard_negatives"]:
            assert hn["category"] in ACTIVE_CATEGORIES, hn
            assert hn["clause_id"] in clause_ids, hn
            assert hn["clause_id"] not in positive_clauses.get(hn["category"], set()), (
                f"hard negative collides with a same-category annotation: {hn}"
            )
            assert hn["note"], hn
            support[split][hn["category"]][1] += 1
            total_hard_negatives += 1
        for gap in contract["coverage_gaps"]:
            assert isinstance(gap["rule"], str) and gap["rule"], gap
            assert isinstance(gap["note"], str) and gap["note"], gap
        # Freeze discipline (R3): no upstream-error record exists on
        # any contract. (The key's absence is asserted here so a
        # future generator change that re-adds it fails loudly.)
        assert "upstream_errors" not in contract, contract_id
    assert seen_types == contract_types, seen_types
    assert total_clauses == EXPECTED_CLAUSES, total_clauses
    assert clauses_per_split["dev"] == EXPECTED_DEV_CLAUSES, clauses_per_split
    assert clauses_per_split["test"] == EXPECTED_TEST_CLAUSES, clauses_per_split
    assert total_annotations == EXPECTED_ANNOTATIONS, total_annotations
    assert total_hard_negatives == EXPECTED_HARD_NEGATIVES, total_hard_negatives
    # No gold annotation for any dormant category, anywhere.
    for contract in manifest["contracts"].values():
        assert not any(
            ann["category"] in DORMANT_CATEGORIES for ann in contract["risk_annotations"]
        ), contract["id"]
    # At least one deliberately ambiguous ``other`` region per split.
    for split, ids in ambiguous_per_split.items():
        assert ids, f"split {split} has no ambiguous region"
    # Founder §5 support targets, per split per active category.
    for split, target in SUPPORT_TARGETS.items():
        for cat in ACTIVE_CATEGORIES:
            pos, neg = support[split][cat]
            assert pos >= target[0], f"{split} {cat}: {pos} positives, target {target[0]}"
            assert neg >= target[1], f"{split} {cat}: {neg} hard negatives, target {target[1]}"
    # The targeted unnumbered-ALL-CAPS-PDF family is exactly the four
    # contracts the harness gates on.
    assert targeted_seen == TARGETED_FAMILY, targeted_seen
    # The no-governing-law contract records the dormant absence as a
    # coverage gap, never as an annotation.
    gaps = manifest["contracts"]["m3c-r3-distribution-02"]["coverage_gaps"]
    assert {g["rule"] for g in gaps} == {"m3b-governing_law-01", "m3b-missing_provision-01"}, gaps
    # Clause shapes (R3): the manifest's clause_shapes table is
    # recomputed from the clauses and hard negatives, not trusted.
    shapes = manifest["clause_shapes"]
    for split in ("dev", "test"):
        duty = shapes["confidentiality_duty_shapes"][split]
        token_less = {shape for shape in duty if shape != "regard-as-confidential"}
        assert len(token_less) >= 10, f"{split} has {len(token_less)} token-less duty shapes"
        assert sum(duty.values()) == 24, f"{split} duty-shape clauses: {sum(duty.values())}"
        misleading = shapes["misleading_prohibition_hard_negatives"][split]
        assert len(misleading) >= 8, f"{split} has {len(misleading)} misleading-prohibition shapes"
        assert sum(misleading.values()) == 54, (
            f"{split} misleading-prohibition hard negatives: {sum(misleading.values())}"
        )
    # Recompute both shape tables from the manifest clauses / HNs.
    recomputed_duty: dict[str, dict[str, int]] = {"dev": {}, "test": {}}
    recomputed_misleading: dict[str, dict[str, int]] = {"dev": {}, "test": {}}
    for _contract_id, contract in manifest["contracts"].items():
        split = contract["split"]
        for clause in contract["clauses"]:
            if clause["label"] == "confidentiality":
                bucket = recomputed_duty[split]
                bucket[clause["shape"]] = bucket.get(clause["shape"], 0) + 1
        for hn in contract["hard_negatives"]:
            if hn["category"] == "confidentiality_survival" and hn.get("shape"):
                bucket = recomputed_misleading[split]
                bucket[hn["shape"]] = bucket.get(hn["shape"], 0) + 1
    assert recomputed_duty == shapes["confidentiality_duty_shapes"], recomputed_duty
    assert recomputed_misleading == shapes["misleading_prohibition_hard_negatives"], (
        recomputed_misleading
    )


def test_m3c_r3_dataset_determinism() -> None:
    """Two consecutive regenerations produce byte-identical SHA-256s."""
    tmpdir = REPO_ROOT / ".tmp"
    tmpdir.mkdir(exist_ok=True)
    env = dict(os.environ, TMPDIR=str(tmpdir))
    before = _fixture_hashes()
    assert MANIFEST_PATH.name in before, "manifest missing before regeneration"
    for run in (1, 2):
        result = subprocess.run(
            [sys.executable, str(GENERATOR)],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        after = _fixture_hashes()
        assert after == before, (
            f"regeneration {run} changed fixture bytes: "
            f"{sorted(set(before) ^ set(after)) or [k for k in before if before[k] != after[k]]}"
        )

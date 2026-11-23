"""Deterministic risk-rules engine (M3-C-R3, ``m3b-rules-4``).

Pure functions only: no I/O, no database, no network, no model, no
randomness, no wall-clock. Standard library only (``re``,
``unicodedata``, ``dataclasses``). Implements the rule definitions in
``docs/m3/07-m3b-risk-design.md`` §2 (all active rules) with the
exclusions of §3.2 and the abstention taxonomy of §5.1.

Design notes that bind this module (see ``docs/m3/11`` for the full
implementation record):

- The engine reads clause rows the way the segmenter emits them
  (``docs/m2/01`` §1 offset system; ``backend/app/services/
  segmentation.py``): heading is a hint, body is the evidence — no
  rule fires on a heading alone. That contract is enforced by the
  heading/body interface in :mod:`app.services.risk_text`
  (``docs/m3/16``): matchable text is the full clause text, and
  only a genuine title heading is removed (:func:`_operative_text`
  delegates there). The segmenter's ``heading`` field conflates
  titles with body text (first sentence / first line), so the old
  unconditional strip deleted body text and lost 17 of 20 gold
  true positives end-to-end in M3-B.
- Cross-clause rules find the second clause by ``clause_type``,
  never by scanning raw document text, and never fire on a clause
  the segmenter did not emit.
- Evidence is always the WHOLE clause span (``text_content``,
  never trimmed, never a sub-span), exactly as the clause row
  stores it.
- ``RULE_MODULE_HASH`` is deliberately NOT computed here: an
  import-time file read is fragile, and the hash belongs to the
  persistence gate / analysis run record (design §8.1.6), which
  reads the file bytes once and records the SHA-256. This module
  exposes only the version constants.
- Rule counts (verified against design §2.2–§2.11): the design
  tables list 33 rules in §2.2–§2.11; ``m3b-governing_law-01`` is
  dormant, so the active count is **32**, plus the dormant
  ``m3b-missing_provision-01`` (§2.12) — **34 registry entries**,
  not 35. The brief's "33 active + 2 dormant" over-counts by one;
  no rule was invented to fill the gap (see ``docs/m3/11`` §1).
- Thresholds fixed in the rule definitions (design §2.5/§2.7,
  OQ-05): opt-out notice below 30 days (``OPT_OUT_DAYS``) and
  survival below 1 year (``SURVIVAL_MONTHS``). These are rule
  parameters set before evaluation, not legal judgements that
  30 days or 1 year is "enough".
- Determinism: clauses are processed in ordinal order, candidates
  and abstentions are sorted before return, every set is sorted
  before iteration, and no dict-order dependence on unordered
  sources exists.

Contract text is untrusted data, never instructions (project
AGENTS.md rule 7): nothing in the text can trigger a tool call, a
database action, or a privileged operation — this module only
reads it.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.services.risk_text import operative_text

#: ``m3b-rules-4`` (2026-11-23, M3-C-R3 workstream C3, founder
#: decision F-17 Option A, docs/m3/43): the CS-01 partner-selection
#: change ONLY — a survival-labelled clause is a partner candidate
#: only when its own operative text states a survival obligation
#: (:func:`_has_positive_survival_evidence`); when survival-labelled
#: clauses exist but none qualifies, CS-01 abstains with the new
#: reason ``A-08`` instead of emitting a finding with a wrong
#: partner. ``m3b-rules-3`` is preserved as the behaviour the
#: pre-C3 code implemented; one version string never means two
#: behaviours. Every other rule, severity, threshold and exclusion
#: is unchanged.
RULE_SET_VERSION = "m3b-rules-4"
TAXONOMY_VERSION = "0.2"
RUBRIC_VERSION = "0.1"

#: ``m3b-rules-3`` (M3-B-R2, frozen 2026-11-23, M3 closure
#: hardening workstream A, founder decision F-19, D-11): the
#: pre-F-17 CS-01 behaviour — last survival-labelled partner, no
#: positive-evidence qualification, no ``A-08`` abstention. It is
#: preserved as RUNNABLE code in
#: :func:`_rule_confidentiality_survival_01_v3`, reconstructed
#: verbatim from the pre-C3 head (commit ``e4f3b45^``; the v4
#: change touched only CS-01, so every other rule function is
#: shared between the versions — the e4f3b45 diff proves the
#: identity). Never edit the frozen v3 path to "fix" it: its
#: wrong-partner behaviour IS the recorded historical behaviour.
RULE_SET_VERSION_V3 = "m3b-rules-3"

#: Active (default) rule-set version. Callers that do not select a
#: version get this behaviour, byte-identical to the pre-D-11
#: engine. ``RULE_SET_VERSION`` is the same value, kept as the
#: historical name.
ACTIVE_RULE_SET_VERSION = RULE_SET_VERSION

#: Allowlisted rule-set versions (D-11, mirrors the classifier's
#: ``KNOWN_CLASSIFIER_VERSIONS`` in ``segmentation.py``). Only a
#: string in this tuple may be dispatched — never an arbitrary
#: function, module path, or dynamic import derived from a version
#: string. Unknown versions fail closed (ValueError in
#: :func:`evaluate_rules`, 422 in ``analysis.run_analysis``).
KNOWN_RULE_SET_VERSIONS = (
    RULE_SET_VERSION_V3,
    RULE_SET_VERSION,
)

#: Known classifier versions that may have produced the input
#: clauses (``docs/m2/01`` §14). Any other ``classifier_version``
#: fails closed (ValueError) — the A-07 version check.
#: ``m2c-rules-2`` registered 2026-11-20 (M3-B-R2 workstream C):
#: it is the active classifier version (``segmentation.
#: ACTIVE_CLASSIFIER_VERSION``); without this registration
#: ``analysis.run_analysis`` rejects its clauses at P-02.
#: ``m2c-rules-3`` registered 2026-11-21 (M3-C workstream C):
#: it was then the active classifier version; ``m2c-rules-2``
#: stays registered (preserved, runnable, selectable).
#: ``m2c-rules-4`` registered 2026-11-21 (M3-C-R1 workstream C):
#: it was then the active classifier version; ``m2c-rules-3``
#: stays registered (preserved, runnable, selectable).
#: ``m2c-rules-5`` registered 2026-11-22 (M3-C-R2 workstream C):
#: it was then the active classifier version; ``m2c-rules-4``
#: stays registered (preserved, runnable, selectable).
#: ``m2c-rules-6`` registered 2026-11-22 (M3-C-R3 workstream C):
#: it was then the active classifier version; ``m2c-rules-5``
#: stays registered (preserved, runnable, selectable).
#: ``m2c-rules-7`` registered 2026-11-22 (M3-C-R3 workstream C2):
#: it is now the active classifier version (``segmentation.
#: ACTIVE_CLASSIFIER_VERSION``); ``m2c-rules-6`` stays registered
#: (preserved, runnable, selectable).
KNOWN_CLASSIFIER_VERSIONS = (
    "m2a-rules-2",
    "m2c-rules-1",
    "m2c-rules-2",
    "m2c-rules-3",
    "m2c-rules-4",
    "m2c-rules-5",
    "m2c-rules-6",
    "m2c-rules-7",
)

#: Fixed numeric thresholds, part of the rule definitions
#: (design §2.5 rule -02, §2.7 rule -02; OQ-05). Recorded here
#: and in the registry; they are not legal judgements.
OPT_OUT_DAYS = 30
SURVIVAL_MONTHS = 12

#: Forbidden phrases (design §10.5). No rendered candidate title
#: or explanation may contain any of these (checked with word
#: boundaries by :func:`contains_forbidden_phrase`; the unit test
#: asserts it over a broad fixture set). Morphological variants
#: are listed explicitly so the check is a plain substring test
#: on word boundaries, not a stemmer.
FORBIDDEN_PHRASES = (
    "illegal",
    "illegally",
    "illegality",
    "unlawful",
    "unlawfully",
    "void",
    "unenforceable",
    "non-compliant",
    "noncompliant",
    "compliant",
    "legally safe",
    "breach of the law",
    "breaches the law",
    "breaching the law",
)

#: The ten active risk categories (design §1.1, excluding the
#: dormant ``missing_provision``).
CATEGORIES = (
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
)

SEVERITIES = ("critical", "high", "medium", "low", "informational", "unrated")

#: Primary clause type each category reads (design §1.1).
PRIMARY_TYPE_BY_CATEGORY = {
    "liability_cap": "liability_cap",
    "indemnity_scope": "indemnity",
    "termination_rights": "termination",
    "auto_renewal": "renewal",
    "payment_terms": "payment",
    "confidentiality_survival": "confidentiality",
    "ip_ownership": "ip",
    "governing_law": "governing_law",
    "limitation_period": "notices",
    "change_of_control": "assignment",
}


@dataclass(frozen=True)
class RuleEvidence:
    clause_id: UUID
    start_char: int
    end_char: int
    start_page: int | None
    end_page: int | None
    quoted_text: str  # EXACTLY clause.text_content — whole span, never trimmed
    role: str  # "supporting_span" | "combination_span"


@dataclass(frozen=True)
class RuleCandidate:
    rule_id: str
    category: str
    severity: str
    title: str  # "Potential issue: <category in plain words>"
    explanation: str  # "This clause appears to ... Review priority: <severity>." + reason
    severity_rationale: str
    detection_basis: str  # always "pattern" for m3b-rules-4
    interpretation_status: str  # always "provisional" for m3b-rules-4
    evidence: tuple[RuleEvidence, ...]  # 1 span, or 2-3; critical MUST have >= 2
    source_confidence: str  # primary clause's classification_confidence


@dataclass(frozen=True)
class RuleAbstention:
    rule_id: str
    category: str
    clause_id: UUID | None  # None for absence rules that abstained
    reason: str  # "A-01/X-02" form


@dataclass(frozen=True)
class RuleEvaluation:
    candidates: tuple[RuleCandidate, ...]
    abstentions: tuple[RuleAbstention, ...]
    # The rule-set version that ACTUALLY executed (D-11): the
    # dispatched version, never the active default when another
    # version was selected. Callers record this value as the run's
    # provenance, not ``RULE_SET_VERSION``.
    rule_set_version: str = RULE_SET_VERSION


@dataclass(frozen=True)
class RuleDefinition:
    rule_id: str
    category: str
    severity: str
    status: str  # "active" | "dormant"
    trigger_summary: str
    evidence_spans: tuple[int, int]  # (min, max) spans carried
    thresholds: tuple[tuple[str, int], ...] = ()
    dormant_reason: str | None = None


def _def(
    rule_id: str,
    category: str,
    severity: str,
    trigger: str,
    spans: tuple[int, int],
    thresholds: tuple[tuple[str, int], ...] = (),
    status: str = "active",
    dormant_reason: str | None = None,
) -> RuleDefinition:
    return RuleDefinition(
        rule_id=rule_id,
        category=category,
        severity=severity,
        status=status,
        trigger_summary=trigger,
        evidence_spans=spans,
        thresholds=thresholds,
        dormant_reason=dormant_reason,
    )


#: The single source of truth for the rule set (design §2). 32
#: active + 2 dormant = 34 entries. Every active rule id has a
#: corresponding implementation in ``_RULE_FUNCTIONS``; every
#: dormant rule id has none (the registry test asserts both).
RULE_REGISTRY: tuple[RuleDefinition, ...] = (
    _def(
        "m3b-liability_cap-01",
        "liability_cap",
        "medium",
        "liability_cap clause with no cap-amount pattern and no exclusion pattern",
        (1, 1),
    ),
    _def(
        "m3b-liability_cap-02",
        "liability_cap",
        "low",
        "liability_cap clause with a cap amount and an exclusion naming no recognised category",
        (1, 1),
    ),
    _def(
        "m3b-liability_cap-03",
        "liability_cap",
        "high",
        "uncapped indemnity + cap clause with no cross-reference to the indemnity",
        (2, 2),
    ),
    _def(
        "m3b-liability_cap-04",
        "liability_cap",
        "critical",
        "uncapped indemnity + cap amount below the fees figure in a payment clause "
        "(same currency token)",
        (2, 3),
    ),
    _def(
        "m3b-indemnity_scope-01",
        "indemnity_scope",
        "high",
        "indemnity clause with a broad-trigger phrase and no limiting pattern",
        (1, 1),
    ),
    _def(
        "m3b-indemnity_scope-02",
        "indemnity_scope",
        "high",
        "indemnity clause with no cap pattern and no cross-reference to a liability_cap clause",
        (1, 2),
    ),
    _def(
        "m3b-indemnity_scope-03",
        "indemnity_scope",
        "medium",
        "indemnity clause naming one indemnified party with no reciprocal indemnity clause",
        (1, 1),
    ),
    _def(
        "m3b-termination_rights-01",
        "termination_rights",
        "high",
        "termination clause naming an exit right for one party only",
        (1, 1),
    ),
    _def(
        "m3b-termination_rights-02",
        "termination_rights",
        "medium",
        "termination clause with an exit right and no notice-period or immediate-effect phrase",
        (1, 1),
    ),
    _def(
        "m3b-termination_rights-03",
        "termination_rights",
        "medium",
        "termination clause with an exit right and one-sided payment consequences",
        (1, 1),
    ),
    _def(
        "m3b-termination_rights-04",
        "termination_rights",
        "medium",
        "termination clause with a breach trigger and no cure-period pattern",
        (1, 1),
    ),
    _def(
        "m3b-auto_renewal-01",
        "auto_renewal",
        "high",
        "renewal clause with an automatic-renewal phrase and no opt-out pattern",
        (1, 1),
    ),
    _def(
        "m3b-auto_renewal-02",
        "auto_renewal",
        "high",
        "renewal clause with an automatic-renewal phrase and an opt-out notice below the "
        "fixed threshold",
        (1, 1),
        thresholds=(("opt_out_days", OPT_OUT_DAYS),),
    ),
    _def(
        "m3b-auto_renewal-03",
        "auto_renewal",
        "low",
        "renewal clause with an automatic-renewal phrase and opt-out but no written-notice method",
        (1, 1),
    ),
    _def(
        "m3b-payment_terms-01",
        "payment_terms",
        "medium",
        "payment clause with a fee pattern and no timing pattern",
        (1, 1),
    ),
    _def(
        "m3b-payment_terms-02",
        "payment_terms",
        "medium",
        "payment clause with a late-payment phrase and no consequence pattern",
        (1, 1),
    ),
    _def(
        "m3b-payment_terms-03",
        "payment_terms",
        "low",
        "payment clause with a set-off/withholding phrase and no stated limit or condition",
        (1, 1),
    ),
    _def(
        "m3b-payment_terms-04",
        "payment_terms",
        "medium",
        "two payment amounts in different currency tokens with no conversion pattern, "
        "joined by positive evidence (same clause, cross-reference, or same payment section)",
        (1, 2),
    ),
    _def(
        "m3b-confidentiality_survival-01",
        "confidentiality_survival",
        "medium",
        "confidentiality clause with no survival pattern and no survival clause listing it",
        (1, 2),
    ),
    _def(
        "m3b-confidentiality_survival-02",
        "confidentiality_survival",
        "low",
        "confidentiality clause with a survival duration below the fixed threshold",
        (1, 1),
        thresholds=(("survival_months", SURVIVAL_MONTHS),),
    ),
    _def(
        "m3b-confidentiality_survival-03",
        "confidentiality_survival",
        "low",
        "confidentiality clause with no exceptions pattern",
        (1, 1),
    ),
    _def(
        "m3b-ip_ownership-01",
        "ip_ownership",
        "medium",
        "ip clause with created-work ownership and no pre-existing-material pattern",
        (1, 1),
    ),
    _def(
        "m3b-ip_ownership-02",
        "ip_ownership",
        "medium",
        "ip clause with a licence grant and no scope pattern",
        (1, 1),
    ),
    _def(
        "m3b-ip_ownership-03",
        "ip_ownership",
        "high",
        "two ip clauses (or one clause) with conflicting ownership naming both parties",
        (1, 2),
    ),
    _def(
        "m3b-governing_law-01",
        "governing_law",
        "medium",
        "no governing_law clause exists in the version (absence candidate)",
        (0, 0),
        status="dormant",
        dormant_reason="Absence candidate: the M3-A evidence verifier has no absence "
        "support (design §4.6.1) and the founder has not decided OQ-06; default dormant.",
    ),
    _def(
        "m3b-governing_law-02",
        "governing_law",
        "low",
        "governing_law clause naming a governing law but no forum/jurisdiction pattern",
        (1, 1),
    ),
    _def(
        "m3b-governing_law-03",
        "governing_law",
        "high",
        "governing_law clause and dispute_resolution clause naming different forums",
        (2, 2),
    ),
    _def(
        "m3b-limitation_period-01",
        "limitation_period",
        "high",
        "two deadline-bearing spans stating different numbers for the same duty "
        "(label-agnostic; DEFINED to fire on inconsistency)",
        (2, 2),
    ),
    _def(
        "m3b-limitation_period-02",
        "limitation_period",
        "medium",
        "termination notice period shorter than the notices clause deemed-received period",
        (2, 2),
    ),
    _def(
        "m3b-limitation_period-03",
        "limitation_period",
        "low",
        "notices clause with no address/method pattern",
        (1, 1),
    ),
    _def(
        "m3b-change_of_control-01",
        "change_of_control",
        "high",
        "assignment clause with no restriction pattern and no change-of-control pattern",
        (1, 1),
    ),
    _def(
        "m3b-change_of_control-02",
        "change_of_control",
        "medium",
        "assignment clause with a change-of-control pattern and no exit right for the other party",
        (1, 2),
    ),
    _def(
        "m3b-change_of_control-03",
        "change_of_control",
        "low",
        "assignment clause with a consent exception for group-company/buyer assignment "
        "and no notice duty",
        (1, 1),
    ),
    _def(
        "m3b-missing_provision-01",
        "missing_provision",
        "medium",
        "the chosen playbook names an expected clause type and no clause of that type "
        "exists (absence candidate)",
        (0, 0),
        status="dormant",
        dormant_reason="No reviewed playbook chosen (design §2.12 + founder §1); "
        "no playbook exists, so the category is dormant by design.",
    ),
)

# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

#: Word numbers the rules recognise when parsing a duration or an
#: amount written in words (design §3.2 X-08: a number the rule
#: cannot parse abstains instead of being guessed — these are the
#: only word forms parsed; anything else is unparseable).
_WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "hundred": 100,
}

_FORBIDDEN_RES = tuple(
    re.compile(r"\b" + re.escape(phrase).replace(r"\ ", r"\s+") + r"\b")
    for phrase in FORBIDDEN_PHRASES
)


def contains_forbidden_phrase(text: str) -> bool:
    """True when ``text`` contains any §10.5 forbidden phrase
    (word-boundary match, case-insensitive). Used by the unit test
    over every rendered candidate string."""
    lowered = unicodedata.normalize("NFKC", text).casefold()
    return any(pattern.search(lowered) for pattern in _FORBIDDEN_RES)


def _norm(text: str) -> str:
    """Normalise text for matching: NFKC, casefold, collapse
    whitespace (including newlines) to single spaces."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text).casefold()).strip()


def _has(text: str, *phrases: str) -> bool:
    """True when any literal phrase (case-insensitive, word
    boundaries at both ends where the phrase ends in a word
    character) occurs in ``text``."""
    lowered = _norm(text)
    for phrase in phrases:
        pattern = r"\b" + re.escape(_norm(phrase)) + r"\b"
        if re.search(pattern, lowered):
            return True
    return False


def _search(text: str, pattern: str) -> re.Match[str] | None:
    return re.search(pattern, _norm(text))


def _parse_number_token(token: str) -> float | None:
    """Parse a digit token (``"1,250"``, ``"30"``, ``"2.5"``) or a
    word number (``"thirty"``, ``"twenty-one"``). None when the
    token is not a number the rules recognise (X-08)."""
    cleaned = token.replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        pass
    parts = re.split(r"[\s-]+", cleaned.lower())
    total = 0
    for part in parts:
        value = _WORD_NUMBERS.get(part)
        if value is None:
            return None
        total += value
    return float(total) if total else None


_NUMBER_TOKEN = r"(\d+(?:,\d+)*(?:\.\d+)?|[a-z]+(?:-[a-z]+)?)"

#: Three-letter ISO 4217 currency codes the amount parser
#: recognises (M3-B-R1 workstream C — the M3-B corpus used SGD,
#: which the old four-code list missed entirely, and the fresh
#: corpus uses NZD with USD/AUD bare mentions). The list is
#: curated, NOT the full ISO table: codes that collide with
#: ordinary English words (ALL, BOB, MAD, PEN, SOS, TOP, TRY,
#: RON, GEL, COP, ...) are deliberately excluded, so a bare word
#: + number ("pay all 500 invoices", "shall try 500 samples")
#: is never read as an amount (tested). A code is recognised
#: only adjacent to a number, in either order.
_CURRENCY_CODES = frozenset(
    {
        "USD",
        "GBP",
        "EUR",
        "PKR",
        "SGD",
        "NZD",
        "AUD",
        "CAD",
        "JPY",
        "CHF",
        "CNY",
        "HKD",
        "INR",
        "KRW",
        "SEK",
        "NOK",
        "DKK",
        "ZAR",
        "BRL",
        "MXN",
        "AED",
        "SAR",
        "THB",
        "MYR",
        "IDR",
        "PHP",
        "VND",
        "PLN",
        "CZK",
        "HUF",
        "ILS",
        "QAR",
        "KWD",
        "BHD",
        "OMR",
        "JOD",
        "LKR",
        "BDT",
        "NPR",
        "NGN",
        "KES",
        "EGP",
        "UAH",
        "BGN",
        "ISK",
        "KZT",
        "UZS",
        "TWD",
        "CLP",
        "UYU",
        "DOP",
        "GTQ",
        "HNL",
        "NIO",
        "CRC",
        "PAB",
        "JMD",
        "TTD",
        "BBD",
        "XCD",
        "BSD",
        "BZD",
        "FJD",
    }
)

#: Currency tokens, normalised to a three-letter code. The bare
#: ``$``/``£``/``€`` symbols and the spelled-out names map to the
#: same code, so a cap in "$" and fees in "USD" compare as the
#: same currency (design §2.2 rule -04: "same currency token").
#: "dollar(s)" alone maps to USD, as before — a bare "dollars"
#: with no qualifier is ambiguous (NZD/AUD/SGD all use it) and
#: the pre-existing mapping is kept rather than guessed.
_CURRENCY_ALIASES = {
    "$": "USD",
    "usd": "USD",
    "dollar": "USD",
    "dollars": "USD",
    "£": "GBP",
    "gbp": "GBP",
    "pound": "GBP",
    "pounds": "GBP",
    "€": "EUR",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "pkr": "PKR",
    "rupee": "PKR",
    "rupees": "PKR",
}
_CURRENCY_ALIASES.update({code.lower(): code for code in _CURRENCY_CODES})

_CODE_ALT = "|".join(sorted(code.lower() for code in _CURRENCY_CODES))

_AMOUNT_RE = re.compile(
    r"(?:(" + _CODE_ALT + r"|\$|£|€)\s*(\d+(?:,\d+)*(?:\.\d+)?)"
    r"|(\d+(?:,\d+)*(?:\.\d+)?)\s*(" + _CODE_ALT + r"|dollars?|pounds?|euros?|rupees?))",
    re.IGNORECASE,
)

#: Multi-word spelled-out currency names ("Singapore dollars",
#: "New Zealand dollars") — handled separately because the token
#: after the number is the qualifier, not "dollars".
_MULTIWORD_CURRENCY_NAMES = {
    "singapore": "SGD",
    "new zealand": "NZD",
    "australian": "AUD",
    "canadian": "CAD",
    "hong kong": "HKD",
    "us": "USD",
    "nz": "NZD",
}
_MULTIWORD_NAME_ALT = "|".join(sorted(_MULTIWORD_CURRENCY_NAMES, key=len, reverse=True))
_MULTIWORD_AMOUNT_RES = (
    re.compile(
        r"(" + _MULTIWORD_NAME_ALT + r")\s+dollars?\s*(\d+(?:,\d+)*(?:\.\d+)?)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(" + _MULTIWORD_NAME_ALT + r")\s+dollars?\b",
        re.IGNORECASE,
    ),
)


def _find_amounts(text: str) -> list[tuple[str, float]]:
    """(currency code, value) for every amount in ``text``.
    Amounts with no currency token are not returned — a number
    without a currency cannot satisfy the same-currency
    comparison of ``m3b-liability_cap-04`` (A-06)."""
    found: list[tuple[str, float]] = []
    for match in _AMOUNT_RE.finditer(text):
        token = (match.group(1) or match.group(4) or "").lower()
        code = _CURRENCY_ALIASES.get(token)
        digits = match.group(2) or match.group(3) or ""
        try:
            value = float(digits.replace(",", ""))
        except ValueError:
            continue
        if code is not None:
            found.append((code, value))
    for pattern in _MULTIWORD_AMOUNT_RES:
        for match in pattern.finditer(text):
            if pattern is _MULTIWORD_AMOUNT_RES[0]:
                name, digits = match.group(1), match.group(2)
            else:
                digits, name = match.group(1), match.group(2)
            code = _MULTIWORD_CURRENCY_NAMES.get(name.lower())
            try:
                value = float(digits.replace(",", ""))
            except ValueError:
                continue
            if code is not None:
                found.append((code, value))
    return found


def _find_currency_codes(text: str) -> set[str]:
    """Every currency code mentioned in ``text`` — from amounts
    plus bare mentions ("invoiced in USD", "billed in AUD") with
    no figure attached. Used by ``m3b-payment_terms-04``: the
    design's trigger needs amounts in two currency tokens, and
    the corpora state the second currency as a bare mention
    (docs/m3/14 §6.2.4; fresh corpus "billed in USD/AUD").
    A bare "dollars" maps to USD, as in :data:`_CURRENCY_ALIASES`."""
    codes = {code for code, _value in _find_amounts(text)}
    lowered = _norm(text)
    for code in _CURRENCY_CODES:
        if re.search(r"\b" + code.lower() + r"\b", lowered):
            codes.add(code)
    for name, code in _MULTIWORD_CURRENCY_NAMES.items():
        if re.search(r"\b" + re.escape(name) + r"\s+dollars?\b", lowered):
            codes.add(code)
    if re.search(r"\bdollars?\b", lowered):
        codes.add("USD")
    if re.search(r"\bpounds?\b", lowered):
        codes.add("GBP")
    if re.search(r"\beuros?\b", lowered):
        codes.add("EUR")
    if re.search(r"\brupees?\b", lowered):
        codes.add("PKR")
    return codes


_DURATION_RE = re.compile(_NUMBER_TOKEN + r"\s*(days?|months?|years?)\b", re.IGNORECASE)


def _find_durations_months(text: str) -> list[float]:
    """Every duration in ``text``, converted to months (days / 30,
    years * 12). Unparseable numbers are skipped here; callers
    that need a duration to apply a threshold treat an empty list
    as unappliable (A-06 / A-01/X-08)."""
    months: list[float] = []
    for match in _DURATION_RE.finditer(text):
        value = _parse_number_token(match.group(1))
        if value is None:
            continue
        unit = match.group(2).lower()
        if unit.startswith("day"):
            months.append(value / 30.0)
        elif unit.startswith("month"):
            months.append(value)
        else:
            months.append(value * 12.0)
    return months


def _find_durations_days(text: str) -> list[float]:
    """Every duration in ``text``, converted to days (months * 30,
    years * 365)."""
    days: list[float] = []
    for match in _DURATION_RE.finditer(text):
        value = _parse_number_token(match.group(1))
        if value is None:
            continue
        unit = match.group(2).lower()
        if unit.startswith("day"):
            days.append(value)
        elif unit.startswith("month"):
            days.append(value * 30.0)
        else:
            days.append(value * 365.0)
    return days


#: Party-name phrases used ONLY for one-sidedness checks
#: (``termination_rights-01``, ``indemnity_scope-03``,
#: ``ip_ownership-03``). A party name by itself never fires a
#: rule — the keyword-trap discipline: ``Provider`` as a defined
#: party name carries no signal on its own (design §2.1).
_PARTY_PHRASES = (
    "the company",
    "the customer",
    "the supplier",
    "the provider",
    "the client",
    "the licensor",
    "the licensee",
    "the seller",
    "the buyer",
    "the franchisor",
    "the franchisee",
    "the manufacturer",
    "the distributor",
    "the contractor",
    "the consultant",
    "the disclosing party",
    "the receiving party",
    "party a",
    "party b",
)


def _parties_in(text: str) -> tuple[str, ...]:
    """Distinct party-name phrases present in ``text``, sorted
    (deterministic order)."""
    lowered = _norm(text)
    found = {
        phrase for phrase in _PARTY_PHRASES if re.search(r"\b" + re.escape(phrase) + r"\b", lowered)
    }
    return tuple(sorted(found))


def _clause_ref_numbers(text: str) -> set[str]:
    """Clause numbers cited as ``clause N`` / ``clauses N, M`` in
    ``text`` (normalised: no spaces, lowercased)."""
    refs = set()
    for match in re.finditer(r"\bclauses?\s+(\d+(?:\.\d+)*(?:\([a-z]\))?)", _norm(text)):
        refs.add(match.group(1))
    return refs


def _normalise_clause_number(number: str | None) -> str | None:
    if number is None:
        return None
    return re.sub(r"\s+", "", number.strip().lower()) or None


def _operative_text(clause: Any) -> str:
    """The clause's matchable text (see :mod:`app.services.risk_text`).

    The full clause text, except that a genuine title heading is
    removed. A body-like stored heading (first sentence / first
    line of the clause) is kept verbatim, so no rule pattern can
    be deleted or split by the heading/operative boundary. Kept as
    a thin wrapper so the ~40 rule call sites are untouched.
    """
    return operative_text(clause.text_content or "", clause.heading or None)


# ---------------------------------------------------------------------------
# Evaluation context + evidence / candidate construction
# ---------------------------------------------------------------------------


class _Ctx:
    """Precomputed, deterministic view of one evaluation's inputs."""

    def __init__(self, clauses: list[Any], pages: list[Any]) -> None:
        self.clauses: list[Any] = sorted(clauses, key=lambda c: (c.ordinal, str(c.id)))
        self.by_id: dict[UUID, Any] = {c.id: c for c in self.clauses}
        self.by_type: dict[str, list[Any]] = {}
        for clause in self.clauses:
            self.by_type.setdefault(clause.clause_type or "other", []).append(clause)
        self.ordinal_by_id: dict[UUID, int] = {c.id: c.ordinal for c in self.clauses}
        children: dict[UUID, list[Any]] = {}
        for clause in self.clauses:
            parent = getattr(clause, "parent_clause_id", None)
            if parent is not None:
                children.setdefault(parent, []).append(clause)
        self.children_by_id: dict[UUID, list[Any]] = children
        self.page_quality: dict[int, str | None] = {
            p.page_number: getattr(p, "extraction_quality", None) for p in pages
        }

    def of_type(self, clause_type: str) -> list[Any]:
        return list(self.by_type.get(clause_type, []))

    def evidence(self, clause: Any, role: str = "supporting_span") -> RuleEvidence:
        return RuleEvidence(
            clause_id=clause.id,
            start_char=clause.start_char,
            end_char=clause.end_char,
            start_page=clause.start_page,
            end_page=clause.end_page,
            quoted_text=clause.text_content,
            role=role,
        )


def _dedup_evidence(spans: list[RuleEvidence]) -> tuple[RuleEvidence, ...]:
    """Deduplicate evidence spans by (clause_id, start_char,
    end_char) — the same span cited twice counts as ONE (design
    §1.3 / A-05). First occurrence wins; order preserved."""
    seen: set[tuple[UUID, int, int]] = set()
    out: list[RuleEvidence] = []
    for span in spans:
        key = (span.clause_id, span.start_char, span.end_char)
        if key not in seen:
            seen.add(key)
            out.append(span)
    return tuple(out)


def _make_candidate(
    rule_id: str,
    category: str,
    severity: str,
    plain_words: str,
    pattern: str,
    reason: str,
    severity_rationale: str,
    evidence: list[RuleEvidence],
    primary: Any,
) -> RuleCandidate | None:
    """Build a candidate, enforcing the critical >= 2 spans rule
    (design §1.3 / A-05): a critical candidate with fewer than
    two distinct spans is malformed — return None and let the
    caller record an A-05 abstention instead."""
    spans = _dedup_evidence(evidence)
    if severity == "critical" and len(spans) < 2:
        return None
    title = f"Potential issue: {plain_words}"
    explanation = f"This clause appears to {pattern}. Review priority: {severity}. {reason}"
    return RuleCandidate(
        rule_id=rule_id,
        category=category,
        severity=severity,
        title=title,
        explanation=explanation,
        severity_rationale=severity_rationale,
        detection_basis="pattern",
        interpretation_status="provisional",
        evidence=spans,
        source_confidence=primary.classification_confidence,
    )


def _abstain(rule_id: str, category: str, clause: Any | None, reason: str) -> RuleAbstention:
    return RuleAbstention(
        rule_id=rule_id,
        category=category,
        clause_id=clause.id if clause is not None else None,
        reason=reason,
    )


# ---------------------------------------------------------------------------
# Exclusions X-01–X-10 (design §3.2) — applied BEFORE firing, per
# clause (and per second clause for cross-clause rules, X-06).
# Returns the abstention reason, or None when the clause is
# readable. Priority order follows design §5.1 (A-01 first).
# ---------------------------------------------------------------------------

#: Clause types whose appearance as a rival makes the label
#: contested for X-03 (M3-C-R1, docs/m3/36): the indemnity /
#: confidentiality / liability-cap triangle. A medium-confidence
#: clause whose ``secondary_candidate`` names one of these three is
#: treated as uncertain for label-dependent findings — whichever
#: family the clause itself belongs to. A rival naming any other
#: label (``notices``, ``term``, ``payment``, ``delivery``, ``ip``,
#: ...) is a routine runner-up, not a contested triangle label:
#: on DEV it is always carried by a correctly labelled clause, and
#: the old any-primary-type trigger suppressed 38 genuine findings
#: across the three DEV corpora while preventing no false positive
#: on them. The rival is the classifier's statement that the clause
#: might be one of these three; the check trusts exactly that.
_X03_CONTESTED_RIVALS = frozenset({"indemnity", "confidentiality", "liability_cap"})


def _exclusion_reason(clause: Any, ctx: _Ctx, own_category: str) -> str | None:
    """A-01/X-0n reason when ``clause`` is excluded, else None.

    X-04 (ambiguous region) is subsumed here: the segmenter marks
    an ambiguous region as one ``other``/low clause (``docs/m2/01``
    §4), so it is caught by X-01/X-02. The engine never reads an
    ``ambiguous`` attribute — the clause-row interface it is
    given has none. X-05 (span invariant) cannot be checked by a
    pure engine with no joined text; it is the persistence gate's
    check (design §4.3/§6.3). X-10 is registry-level dormancy.
    """
    if (clause.clause_type or "other") == "other":
        return "A-01/X-01"
    confidence = clause.classification_confidence
    if confidence == "low":
        return "A-01/X-02"
    if confidence == "medium":
        rival = getattr(clause, "secondary_candidate", None)
        if rival in _X03_CONTESTED_RIVALS and rival != clause.clause_type:
            return "A-01/X-03"
    # X-07: a parent clause whose text still carries sub-clause
    # listing markers — the operative content lives in the
    # sub-clause rows, not in the parent's aggregate span.
    if clause.id in ctx.children_by_id and re.search(r"\(\s*[a-z]\s*\)", clause.text_content or ""):
        return "A-01/X-07"
    # X-09: any page the span touches has failed/needs_ocr
    # extraction, or its quality is unknown (no page row supplied
    # for a touched page — fail closed).
    start_page = clause.start_page
    end_page = clause.end_page
    if start_page is not None and end_page is not None:
        for page_number in range(start_page, end_page + 1):
            quality = ctx.page_quality.get(page_number)
            if quality in ("failed", "needs_ocr"):
                return "A-01/X-09"
            if quality is None:
                return "A-01/X-09"
    return None


def _second_clause_excluded(second: Any, ctx: _Ctx, own_category: str) -> str | None:
    """X-06: a cross-clause rule's second clause is excluded by
    X-01–X-05 — the combination abstains, it does not fire on one
    span alone."""
    return _exclusion_reason(second, ctx, own_category)


# ---------------------------------------------------------------------------
# Shared pattern helpers (one definition per design pattern, used by
# the rules that cite it — design §2.1 rule-shape conventions).
# ---------------------------------------------------------------------------

#: Cap-amount pattern (design §2.2): a currency amount, a number
#: + "times"/"multiple of" + fees, or a stated maximum with a
#: number. Trap: the bare word "cap" alone is NOT an amount — a
#: clause that only says "subject to the cap" states no amount.
_CAP_AMOUNT_RES = (
    re.compile(r"\b\d+(?:,\d+)*(?:\.\d+)?\s*(?:times|x)\b[^.;]{0,60}?\bfees?\b"),
    re.compile(r"\bmultiple of\b[^.;]{0,60}?\bfees?\b"),
    re.compile(r"\b(?:maximum|shall not exceed|up to)\b[^.;]{0,80}?\d"),
    # M3-B-R1 workstream C (docs/m3/14 §6.1.3): the cap can be
    # stated as "shall exceed" with "Neither" carrying the
    # negation, or as "no more than" / "must/may not exceed".
    # These are maximum wordings with no currency amount attached.
    re.compile(r"\bneither\b[^.;]{0,60}?\bshall exceed\b[^.;]{0,80}?\d"),
    re.compile(r"\b(?:must not|may not|shall not)\s+exceed\b[^.;]{0,80}?\d"),
    re.compile(r"\bno more than\b[^.;]{0,80}?\d"),
    re.compile(r"\bnot(?:\s+be)?\s+more than\b[^.;]{0,80}?\d"),
)


def _has_cap_amount(text: str) -> bool:
    if _find_amounts(text):
        return True
    lowered = _norm(text)
    return any(pattern.search(lowered) for pattern in _CAP_AMOUNT_RES)


_EXCLUSION_PHRASES = (
    "excludes",
    "does not apply to",
    "carve-out",
    "carve out",
    "except for",
    "excluding",
)

#: Recognised exclusion categories (design §2.2 rule -02, list
#: fixed in the rule): fees, wilful misconduct, IP, data,
#: death/personal injury. "fraud" is a recognised category word
#: in the same family as wilful misconduct and is included here;
#: anything else in the exception segment is unrecognised.
_RECOGNISED_EXCLUSION_WORDS = (
    "fee",
    "wilful",
    "willful",
    "misconduct",
    "intellectual property",
    "personal injury",
    "data",
    "death",
    "fraud",
)


def _has_exclusion_pattern(text: str) -> bool:
    return _has(text, *_EXCLUSION_PHRASES)


def _exception_segment(text: str) -> str:
    """Text after the first exclusion marker, up to the sentence
    end — the segment rule -02 inspects for a recognised
    category word."""
    lowered = _norm(text)
    for marker in (
        "except for",
        "excluding",
        "carve-out",
        "carve out",
        "excludes",
        "does not apply to",
    ):
        index = lowered.find(marker)
        if index >= 0:
            segment = lowered[index + len(marker) :]
            return segment.split(".")[0].split(";")[0]
    return ""


#: Automatic-renewal phrases (design §2.5). Trap: "continues
#: for" is NOT a renewal signal (a force-majeure sense), and the
#: bare word "renew" inside "renewal by agreement" is not
#: automatic — only the listed automatic phrases count.
_AUTO_RENEWAL_PHRASES = (
    "renews automatically",
    "automatically renewed",
    "shall renew",
    "auto-renew",
    "will renew automatically",
    "automatically renew",
    # "Shall continue for successive periods" states the same
    # automatic extension as "shall renew" (docs/m3/14 §6.2:
    # m3b-service-01-c02 "shall continue for successive periods
    # of one year each unless ... notice of non-renewal").
    "continue for successive periods",
    "continues for successive periods",
)

#: Opt-out patterns (design §2.5): a number + days/months +
#: "notice" + an opt-out phrase, in either word order — "give 30
#: days notice if it does not wish to renew" and "opt out by
#: giving 30 days written notice" are both the same pattern. The
#: number may be digits or a word number ("thirty days") — both
#: parse; a duration with no number at all is not an opt-out
#: pattern (A-02 for -02/-03, and -01 fires instead). The unit
#: may carry a possessive apostrophe ("60 days' written notice",
#: docs/m3/14 §6.1.2) — every number+days+notice pattern in this
#: module allows it, as does every other duration pattern below.
_OPT_OUT_RE_A = re.compile(
    _NUMBER_TOKEN + r"\s*(days?|months?)['\u2019]?\s+(?:prior\s+)?(?:written\s+)?notice\b"
    r"[^.;]{0,80}?\b(?:not wish to renew|does not wish to renew|opt out|"
    r"not to renew|does not want to renew)\b",
    re.IGNORECASE,
)
_OPT_OUT_RE_B = re.compile(
    r"\b(?:not wish to renew|does not wish to renew|opt out|not to renew|"
    r"does not want to renew)\b[^.;]{0,80}?"
    + _NUMBER_TOKEN
    + r"\s*(days?|months?)['\u2019]?\s+(?:prior\s+)?(?:written\s+)?notice\b",
    re.IGNORECASE,
)

#: "Notice of non-renewal" shapes (docs/m3/14 §6.2:
#: m3b-service-01-c02, fresh m3b-r1-service-01-c03): the number
#: follows the phrase ("notice of non-renewal at least 14 days
#: before the end of the Term") or precedes it ("give 14 days'
#: written notice of non-renewal"). The A/B patterns need the
#: number adjacent to "notice" plus a separate opt-out phrase,
#: so neither shape matches them.
_OPT_OUT_RE_C = re.compile(
    r"\bnotice of non-renewal\b[^.;]{0,60}?" + _NUMBER_TOKEN + r"\s*(days?|months?)['\u2019]?\b",
    re.IGNORECASE,
)
_OPT_OUT_RE_D = re.compile(
    _NUMBER_TOKEN + r"\s*(days?|months?)['\u2019]?\s+(?:prior\s+)?(?:written\s+)?"
    r"notice of non-renewal\b",
    re.IGNORECASE,
)

#: Every opt-out pattern, used by _opt_out_days, _has_opt_out
#: and m3b-auto_renewal-02 alike.
_OPT_OUT_RES = (_OPT_OUT_RE_A, _OPT_OUT_RE_B, _OPT_OUT_RE_C, _OPT_OUT_RE_D)


def _opt_out_days(text: str) -> float | None:
    """Opt-out notice in days, or None when no opt-out pattern
    is present. A present-but-unparseable number returns None
    and the caller abstains (A-01/X-08) rather than guessing."""
    for pattern in _OPT_OUT_RES:
        match = pattern.search(text)
        if match is None:
            continue
        groups = match.groups()
        number_token, unit = groups[0], groups[1]
        value = _parse_number_token(number_token)
        if value is None:
            return None
        return value if unit.lower().startswith("day") else value * 30.0
    return None


def _has_opt_out(text: str) -> bool:
    return _opt_out_days(text) is not None or any(pattern.search(text) for pattern in _OPT_OUT_RES)


#: Survival/duration pattern (design §2.7): a number + years/
#: months + "after" + ends/terminates/expiry, or "survives" /
#: "continues after" / "survive termination".
_SURVIVAL_RES = (
    re.compile(r"\bsurviv\w*\b"),
    re.compile(r"\bcontinues?\s+after\b"),
    re.compile(
        _NUMBER_TOKEN + r"\s*(years?|months?)['\u2019]?\s+after\b[^.;]{0,40}?"
        r"\b(?:ends?|terminates?|termination|expiry|expires?)\b",
        re.IGNORECASE,
    ),
)


def _has_survival_pattern(text: str) -> bool:
    lowered = _norm(text)
    return any(pattern.search(lowered) for pattern in _SURVIVAL_RES)


def _survival_months(text: str) -> float | None:
    """Stated survival duration in months, or None when no
    duration number is present (threshold unappliable, A-06)."""
    months = _find_durations_months(text)
    return months[0] if months else None


def _cross_ref_to(text: str, target_number: str | None) -> bool:
    """True when ``text`` cites the target clause by number
    (``clause N`` matching the target's ``clause_number``)."""
    target = _normalise_clause_number(target_number)
    if target is None:
        return False
    return target in _clause_ref_numbers(text)


def _notice_period_days(text: str) -> float | None:
    """A number + days/months + "notice" period in days, or None."""
    match = re.search(
        _NUMBER_TOKEN + r"\s*(days?|months?)['\u2019]?\s+(?:prior\s+)?(?:written\s+)?notice\b",
        text,
        re.IGNORECASE,
    )
    if match is None:
        return None
    value = _parse_number_token(match.group(1))
    if value is None:
        return None
    return value if match.group(2).lower().startswith("day") else value * 30.0


# ---------------------------------------------------------------------------
# Rule implementations. Each function takes the context and returns
# (candidates, abstentions) for its rule. One outcome per primary
# clause considered: a firing rule produces one candidate, a
# non-firing rule records one A-02 abstention for that clause
# (design §5.3: the denominator is outcomes, not clauses), and an
# excluded clause records one A-01 abstention. Cross-clause rules
# anchor on the primary clause with the smallest ordinal and take
# the first later clause of the partner type that satisfies the
# condition, so a pair is never emitted twice.
# ---------------------------------------------------------------------------

Outcome = tuple[list[RuleCandidate], list[RuleAbstention]]


def _rule_liability_cap_01(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("liability_cap"):
        reason = _exclusion_reason(clause, ctx, "liability_cap")
        if reason is not None:
            abstentions.append(_abstain("m3b-liability_cap-01", "liability_cap", clause, reason))
            continue
        body = _operative_text(clause)
        if not _has_cap_amount(body) and not _has_exclusion_pattern(body):
            candidate = _make_candidate(
                "m3b-liability_cap-01",
                "liability_cap",
                "medium",
                "liability cap wording appears unclear",
                "state no cap amount and no exclusion for the cap",
                "No cap amount pattern (a currency amount, a number of times the fees, "
                'or a stated maximum) and no exclusion pattern ("excludes", "does not '
                'apply to", "carve-out", "except for") was found in the clause.',
                "cap amount and scope are both unstated in the clause text",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-liability_cap-01", "liability_cap", clause, "A-02"))
    return candidates, abstentions


def _rule_liability_cap_02(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("liability_cap"):
        reason = _exclusion_reason(clause, ctx, "liability_cap")
        if reason is not None:
            abstentions.append(_abstain("m3b-liability_cap-02", "liability_cap", clause, reason))
            continue
        body = _operative_text(clause)
        if _has_cap_amount(body) and _has_exclusion_pattern(body):
            segment = _exception_segment(body)
            if not _has(segment, *_RECOGNISED_EXCLUSION_WORDS):
                candidate = _make_candidate(
                    "m3b-liability_cap-02",
                    "liability_cap",
                    "low",
                    "liability cap wording appears unclear",
                    "state a cap amount with an exclusion naming a category the rule "
                    "does not recognise",
                    'The exclusion after "except" names no recognised category '
                    "(fees, wilful misconduct, intellectual property, data, "
                    "death or personal injury).",
                    "exclusion category is not one the rule recognises",
                    [ctx.evidence(clause)],
                    clause,
                )
                if candidate is not None:
                    candidates.append(candidate)
                continue
        abstentions.append(_abstain("m3b-liability_cap-02", "liability_cap", clause, "A-02"))
    return candidates, abstentions


def _uncapped_indemnity(ctx: _Ctx) -> Any | None:
    """First indemnity clause (ordinal order) whose body contains
    no cap pattern, or None. Exclusion is NOT applied here: the
    caller applies X-06 to the chosen second clause, so an
    excluded indemnity produces a visible X-06 abstention
    instead of silently vanishing."""
    for clause in ctx.of_type("indemnity"):
        if not _has_cap_amount(_operative_text(clause)):
            return clause
    return None


def _rule_liability_cap_03(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("liability_cap"):
        reason = _exclusion_reason(clause, ctx, "liability_cap")
        if reason is not None:
            abstentions.append(_abstain("m3b-liability_cap-03", "liability_cap", clause, reason))
            continue
        body = _operative_text(clause)
        indemnity = _uncapped_indemnity(ctx)
        if indemnity is None:
            abstentions.append(_abstain("m3b-liability_cap-03", "liability_cap", clause, "A-02"))
            continue
        second_reason = _second_clause_excluded(indemnity, ctx, "liability_cap")
        if second_reason is not None:
            abstentions.append(
                _abstain("m3b-liability_cap-03", "liability_cap", clause, second_reason)
            )
            continue
        # Trap: the bare "indemnif" stem must match "indemnify" /
        # "indemnification" — a whole-word match on "indemnif"
        # would never match, so the stem is matched explicitly;
        # the noun "indemnity" is listed separately (design §2.1).
        cross_ref = (
            _cross_ref_to(body, indemnity.clause_number)
            or bool(re.search(r"\bindemnif\w*", _norm(body)))
            or _has(body, "indemnity")
        )
        if not cross_ref:
            candidate = _make_candidate(
                "m3b-liability_cap-03",
                "liability_cap",
                "high",
                "liability cap and indemnity appear unlinked",
                "state a cap with no cross-reference to the indemnity clause, "
                "while the indemnity clause states no cap of its own",
                "The indemnity clause contains no cap pattern and the cap clause "
                "contains no reference to the indemnity (no matching clause "
                "number, no indemnity wording).",
                "uncapped indemnity with no link to the cap",
                [ctx.evidence(clause), ctx.evidence(indemnity)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-liability_cap-03", "liability_cap", clause, "A-02"))
    return candidates, abstentions


def _rule_liability_cap_04(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("liability_cap"):
        reason = _exclusion_reason(clause, ctx, "liability_cap")
        if reason is not None:
            abstentions.append(_abstain("m3b-liability_cap-04", "liability_cap", clause, reason))
            continue
        body = _operative_text(clause)
        indemnity = _uncapped_indemnity(ctx)
        if indemnity is None:
            abstentions.append(_abstain("m3b-liability_cap-04", "liability_cap", clause, "A-02"))
            continue
        second_reason = _second_clause_excluded(indemnity, ctx, "liability_cap")
        if second_reason is not None:
            abstentions.append(
                _abstain("m3b-liability_cap-04", "liability_cap", clause, second_reason)
            )
            continue
        cap_amounts = _find_amounts(body)
        if not cap_amounts:
            abstentions.append(
                _abstain("m3b-liability_cap-04", "liability_cap", clause, "A-01/X-08")
            )
            continue
        payment = None
        payment_fees: tuple[str, float] | None = None
        for pay in ctx.of_type("payment"):
            if _exclusion_reason(pay, ctx, "liability_cap") is not None:
                continue
            amounts = _find_amounts(_operative_text(pay))
            if amounts:
                payment = pay
                payment_fees = amounts[0]
                break
        if payment is None or payment_fees is None:
            abstentions.append(_abstain("m3b-liability_cap-04", "liability_cap", clause, "A-02"))
            continue
        currency, fees_value = payment_fees
        matching = [(c, v) for c, v in cap_amounts if c == currency]
        if not matching:
            abstentions.append(_abstain("m3b-liability_cap-04", "liability_cap", clause, "A-06"))
            continue
        cap_value = matching[0][1]
        if cap_value < fees_value:
            evidence = [
                ctx.evidence(clause),
                ctx.evidence(indemnity, "combination_span"),
                ctx.evidence(payment, "combination_span"),
            ]
            candidate = _make_candidate(
                "m3b-liability_cap-04",
                "liability_cap",
                "critical",
                "liability cap appears low against the fees with an uncapped indemnity",
                f"state a cap of {currency} {cap_value:g} below the fees figure of "
                f"{currency} {fees_value:g} in the payment clause, while the "
                "indemnity clause states no cap of its own",
                "The cap amount is below the stated fees figure in the same "
                "currency, and the indemnity is uncapped.",
                "two spans: uncapped indemnity + cap below fees",
                evidence,
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
            else:
                abstentions.append(
                    _abstain("m3b-liability_cap-04", "liability_cap", clause, "A-05")
                )
        else:
            abstentions.append(_abstain("m3b-liability_cap-04", "liability_cap", clause, "A-02"))
    return candidates, abstentions


_BROAD_TRIGGER_PHRASES = (
    "any and all losses",
    "all claims",
    "howsoever arising",
    "whether direct or indirect",
)
_LIMITING_PATTERNS = (
    "third-party claim",
    "third party claim",
    "intellectual property",
    "personal injury",
    "property damage",
)


def _rule_indemnity_scope_01(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("indemnity"):
        reason = _exclusion_reason(clause, ctx, "indemnity_scope")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-indemnity_scope-01", "indemnity_scope", clause, reason)
            )
            continue
        body = _operative_text(clause)
        broad = _has(body, *_BROAD_TRIGGER_PHRASES)
        limiting = (
            _has_cap_amount(body)
            or _has(body, *_LIMITING_PATTERNS)
            or (_has(body, "notice") and _has(body, "control", "defend"))
        )
        if broad and not limiting:
            candidate = _make_candidate(
                "m3b-indemnity_scope-01",
                "indemnity_scope",
                "high",
                "indemnity wording appears broad",
                "state a broad trigger phrase with no limiting pattern",
                "The clause uses a broad trigger phrase and states no cap, "
                "no named claim type, no third-party-claim restriction, and "
                "no notice or control condition.",
                "broad trigger with no stated limit",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(
                _abstain("m3b-indemnity_scope-01", "indemnity_scope", clause, "A-02")
            )
    return candidates, abstentions


def _rule_indemnity_scope_02(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("indemnity"):
        reason = _exclusion_reason(clause, ctx, "indemnity_scope")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-indemnity_scope-02", "indemnity_scope", clause, reason)
            )
            continue
        body = _operative_text(clause)
        if _has_cap_amount(body):
            abstentions.append(
                _abstain("m3b-indemnity_scope-02", "indemnity_scope", clause, "A-02")
            )
            continue
        caps = ctx.of_type("liability_cap")
        linked = False
        checked_cap = None
        for cap in caps:
            if _exclusion_reason(cap, ctx, "indemnity_scope") is not None:
                continue
            checked_cap = cap
            cap_body = _operative_text(cap)
            # The link may be stated in either direction: the
            # indemnity clause citing the cap ("limited to SGD
            # 50,000 under Clause 7.1"), or the cap clause citing
            # the indemnity ("The cap in this Clause 4.1 applies
            # to the indemnity in Clause 5.1" — docs/m3/14 §6.1,
            # m3b-saas-01-c05/c06). A bare "indemnity" mention in
            # the cap clause does NOT count — only a numbered
            # cross-reference to this indemnity clause does.
            if (
                _cross_ref_to(body, cap.clause_number)
                or _has(body, "liability")
                or _cross_ref_to(cap_body, clause.clause_number)
            ):
                linked = True
                break
        if linked:
            abstentions.append(
                _abstain("m3b-indemnity_scope-02", "indemnity_scope", clause, "A-02")
            )
            continue
        evidence = [ctx.evidence(clause)]
        if checked_cap is not None:
            evidence.append(ctx.evidence(checked_cap))
        absence_note = (
            "No liability cap clause exists in the version."
            if not caps
            else "The liability cap clause was checked and no cross-reference to it was found."
        )
        candidate = _make_candidate(
            "m3b-indemnity_scope-02",
            "indemnity_scope",
            "high",
            "indemnity appears uncapped",
            "state no cap pattern and no cross-reference to a liability cap clause",
            absence_note,
            "indemnity with no cap and no link to a cap",
            evidence,
            clause,
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates, abstentions


def _indemnified_party(text: str) -> str | None:
    """The indemnified party (beneficiary) named by an indemnity
    clause: the party after "indemnify/indemnifies ... the X".
    The actor ("The Supplier shall indemnify ...") is NOT the
    beneficiary — confusing the two would make every indemnity
    look two-sided, since both parties are named in most
    indemnity clauses. Returns the party phrase ("the customer")
    or None when no beneficiary is named."""
    match = re.search(
        r"\bindemnif\w*\s+(?:and\s+hold\s+harmless\s+)?the\s+([a-z]+)\b",
        _norm(text),
    )
    if match is None:
        return None
    phrase = f"the {match.group(1)}"
    return phrase if phrase in _PARTY_PHRASES else None


def _rule_indemnity_scope_03(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    indemnities = ctx.of_type("indemnity")
    for clause in indemnities:
        reason = _exclusion_reason(clause, ctx, "indemnity_scope")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-indemnity_scope-03", "indemnity_scope", clause, reason)
            )
            continue
        body = _operative_text(clause)
        beneficiary = _indemnified_party(body)
        if beneficiary is None:
            abstentions.append(
                _abstain("m3b-indemnity_scope-03", "indemnity_scope", clause, "A-02")
            )
            continue
        reciprocal = False
        for other in indemnities:
            if other.id == clause.id:
                continue
            if _exclusion_reason(other, ctx, "indemnity_scope") is not None:
                continue
            other_beneficiary = _indemnified_party(_operative_text(other))
            if other_beneficiary is not None and other_beneficiary != beneficiary:
                reciprocal = True
                break
        if reciprocal:
            abstentions.append(
                _abstain("m3b-indemnity_scope-03", "indemnity_scope", clause, "A-02")
            )
            continue
        candidate = _make_candidate(
            "m3b-indemnity_scope-03",
            "indemnity_scope",
            "medium",
            "indemnity appears one-sided as written",
            f"name {beneficiary} as the indemnified party with no second indemnity "
            "clause naming the other party",
            "Only one party is named as the indemnified party and no "
            "second indemnity clause names the other party.",
            "one indemnified party named, no reciprocal indemnity",
            [ctx.evidence(clause)],
            clause,
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates, abstentions


_EXIT_RIGHT_PHRASES = (
    "may terminate",
    "may end",
    "right to terminate",
    "terminate this agreement",
    "end this agreement",
    "terminate the agreement",
    "end the agreement",
)

#: Negation markers that deny an exit right (M3-B-R1 workstream C,
#: docs/m3/16 §4 case 4): "shall have no right to end" states NO
#: exit right, and a termination rule must not read it as one. A
#: marker counts only in the same sentence, immediately before the
#: exit-right phrase.
_EXIT_NEGATION_PHRASES = (
    "no right to",
    "shall not",
    "may not",
    "must not",
    "does not have",
    "do not have",
    "not entitled to",
    "no entitlement to",
    "not have the right to",
)


def _exit_phrase_matches(text: str) -> list[tuple[int, int, bool]]:
    """(start, end, negated) for every exit-right phrase in
    ``text``. A phrase is negated when a negation marker appears
    in the same sentence immediately before it."""
    lowered = _norm(text)
    matches: list[tuple[int, int, bool]] = []
    for phrase in _EXIT_RIGHT_PHRASES:
        pattern = r"\b" + re.escape(_norm(phrase)) + r"\b"
        for match in re.finditer(pattern, lowered):
            before = lowered[max(0, match.start() - 60) : match.start()]
            before = before.split(".")[-1].split(";")[-1]
            # A trailing "no" belongs to the phrase itself ("shall
            # have no right to terminate" — the "no" precedes
            # "right to terminate", so it is not inside `before`).
            negated = _has(before, *_EXIT_NEGATION_PHRASES) or bool(re.search(r"\bno\s*$", before))
            matches.append((match.start(), match.end(), negated))
    return matches


def _has_exit_right(text: str) -> bool:
    """True when ``text`` states an exit right that is NOT negated
    ("shall have no right to end" is a denial, not a right)."""
    return any(not negated for _start, _end, negated in _exit_phrase_matches(text))


def _exit_right_holders(text: str) -> tuple[str, ...]:
    """Parties holding an exit right in ``text``: for each
    un-negated exit-right phrase, the party phrase nearest before
    it in the same sentence (the subject — "The Supplier may
    end"). A party named only as the notice recipient ("giving
    notice to the Customer") or in a denial ("The Customer shall
    have no right to end") is NOT a holder. This is what
    ``m3b-termination_rights-01`` counts (design §2.4 says "one
    party-name pattern present, the other absent" — the corpora
    routinely name the other party as the notice recipient, which
    the letter would misread as two-sided; see docs/m3/11 §6)."""
    lowered = _norm(text)
    holders: set[str] = set()
    for start, _end, negated in _exit_phrase_matches(text):
        if negated:
            continue
        before = lowered[max(0, start - 80) : start]
        before = before.split(".")[-1].split(";")[-1]
        best: str | None = None
        best_index = -1
        for phrase in _PARTY_PHRASES:
            index = before.rfind(phrase)
            if index > best_index:
                best_index = index
                best = phrase
        if best is not None:
            holders.add(best)
    return tuple(sorted(holders))


def _rule_termination_rights_01(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    terminations = ctx.of_type("termination")
    for clause in terminations:
        reason = _exclusion_reason(clause, ctx, "termination_rights")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-termination_rights-01", "termination_rights", clause, reason)
            )
            continue
        body = _operative_text(clause)
        if not _has_exit_right(body):
            abstentions.append(
                _abstain("m3b-termination_rights-01", "termination_rights", clause, "A-02")
            )
            continue
        if _has(body, "either party", "both parties"):
            abstentions.append(
                _abstain("m3b-termination_rights-01", "termination_rights", clause, "A-02")
            )
            continue
        parties = _exit_right_holders(body)
        if len(parties) != 1:
            abstentions.append(
                _abstain("m3b-termination_rights-01", "termination_rights", clause, "A-02")
            )
            continue
        other_names_exit = False
        for other in terminations:
            if other.id == clause.id:
                continue
            if _exclusion_reason(other, ctx, "termination_rights") is not None:
                continue
            other_body = _operative_text(other)
            other_holders = _exit_right_holders(other_body)
            if any(h not in parties for h in other_holders):
                other_names_exit = True
                break
            # Residual limitation (docs/m3/17): an "either party"
            # / "the other party" grant in the other clause has no
            # extractable holder, so it does not suppress the
            # anchor — the same blind spot the old party-count
            # check had ("either party" is not a party phrase).
            # On both DEV corpora such grants are breach-
            # conditional, and gold still counts the anchor
            # one-sided, so the blind spot matches gold here.
        if other_names_exit:
            abstentions.append(
                _abstain("m3b-termination_rights-01", "termination_rights", clause, "A-02")
            )
            continue
        candidate = _make_candidate(
            "m3b-termination_rights-01",
            "termination_rights",
            "high",
            "termination rights appear one-sided as written",
            f"name an exit right for {parties[0]} only, with no exit right for the other party",
            "One party is named with an exit right, the other party is "
            "not named with one, and no second termination clause names "
            "the other party's exit right.",
            "exit right named for one party only",
            [ctx.evidence(clause)],
            clause,
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates, abstentions


def _rule_termination_rights_02(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("termination"):
        reason = _exclusion_reason(clause, ctx, "termination_rights")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-termination_rights-02", "termination_rights", clause, reason)
            )
            continue
        body = _operative_text(clause)
        if not _has_exit_right(body):
            abstentions.append(
                _abstain("m3b-termination_rights-02", "termination_rights", clause, "A-02")
            )
            continue
        has_notice = _notice_period_days(body) is not None
        immediate = _has(body, "immediate", "with immediate effect")
        if not has_notice and not immediate:
            candidate = _make_candidate(
                "m3b-termination_rights-02",
                "termination_rights",
                "medium",
                "termination notice appears unstated",
                "state an exit right with no notice-period pattern and no immediate-effect phrase",
                "The exit right states no notice period (a number of days "
                "or months plus notice) and no immediate-effect phrase.",
                "exit right with no notice period stated",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(
                _abstain("m3b-termination_rights-02", "termination_rights", clause, "A-02")
            )
    return candidates, abstentions


#: Consequence phrases (design §2.4 rule -03). "shall pay" is
#: the same payment-duty shape as "must pay" in the corpora's
#: formal voice ("the Customer shall pay all subscription fees").
_CONSEQUENCE_PHRASES = ("must pay", "shall pay", "payment for work completed", "return of")

#: A negated duty ("shall have no duty to refund") is NOT a duty:
#: a party named only inside one must not count as a consequences
#: party (docs/m3/14 §6.2, m3b-saas-01-r04 — the Provider's "no
#: duty to refund" sits next to the Customer's payment duty).
_NEGATED_DUTY_RE = re.compile(
    r"[^,;.]*\b(?:have no duty to|has no duty to|no obligation to|"
    r"under no obligation to)\b[^,;.]*"
)


def _parties_near_consequence(text: str) -> tuple[str, ...]:
    """Party names in a window around the first consequences
    phrase. The one-sidedness test of design §2.4 rule -03 is
    about whose payment duty the consequences pattern names —
    not about every party named anywhere in the clause (the
    terminating party is named by the exit right, not by the
    consequences). Negated-duty spans are removed first, so a
    party named only by a "no duty to ..." denial does not count."""
    lowered = _norm(text)
    index = -1
    for phrase in _CONSEQUENCE_PHRASES:
        found = lowered.find(_norm(phrase))
        if found >= 0 and (index < 0 or found < index):
            index = found
    if index < 0:
        return ()
    window = lowered[max(0, index - 40) : index + 160]
    window = _NEGATED_DUTY_RE.sub("", window)
    return _parties_in(window)


def _rule_termination_rights_03(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("termination"):
        reason = _exclusion_reason(clause, ctx, "termination_rights")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-termination_rights-03", "termination_rights", clause, reason)
            )
            continue
        body = _operative_text(clause)
        if not _has_exit_right(body) or not _has(body, *_CONSEQUENCE_PHRASES):
            abstentions.append(
                _abstain("m3b-termination_rights-03", "termination_rights", clause, "A-02")
            )
            continue
        if _has(body, "either party", "both parties"):
            abstentions.append(
                _abstain("m3b-termination_rights-03", "termination_rights", clause, "A-02")
            )
            continue
        parties = _parties_near_consequence(body)
        if len(parties) != 1:
            abstentions.append(
                _abstain("m3b-termination_rights-03", "termination_rights", clause, "A-02")
            )
            continue
        candidate = _make_candidate(
            "m3b-termination_rights-03",
            "termination_rights",
            "medium",
            "termination consequences appear one-sided as written",
            f"state an exit right with a consequences pattern naming only {parties[0]}",
            "The consequences pattern names only one party's payment "
            "duty and no corresponding duty for the other party appears "
            "in the same span.",
            "consequences name one party's payment duty only",
            [ctx.evidence(clause)],
            clause,
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates, abstentions


#: Cure-period patterns (design §2.4): a number + days/months +
#: remedy/cure/rectify, in either word order — "remedy within 14
#: days" and "14 days to remedy" are both cure periods.
_CURE_RES = (
    re.compile(
        _NUMBER_TOKEN + r"\s*(days?|months?)['\u2019]?\b[^.;]{0,40}?\b(?:remedy|cure|rectify)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:remedy|cure|rectify)\b[^.;]{0,40}?" + _NUMBER_TOKEN + r"\s*(days?|months?)[’]?\b",
        re.IGNORECASE,
    ),
)


def _rule_termination_rights_04(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("termination"):
        reason = _exclusion_reason(clause, ctx, "termination_rights")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-termination_rights-04", "termination_rights", clause, reason)
            )
            continue
        body = _operative_text(clause)
        if not _has(body, "breach", "default", "insolvency"):
            abstentions.append(
                _abstain("m3b-termination_rights-04", "termination_rights", clause, "A-02")
            )
            continue
        # The cure-period pattern is a number + days + remedy /
        # cure / rectify (design §2.4), in either word order. A
        # bare "cure" with no number is NOT a cure-period pattern
        # — the rule fires.
        if not any(pattern.search(_norm(body)) for pattern in _CURE_RES):
            candidate = _make_candidate(
                "m3b-termination_rights-04",
                "termination_rights",
                "medium",
                "termination for breach appears to state no cure period",
                "state a termination-for-breach trigger with no cure-period pattern",
                "The clause names a breach, default or insolvency trigger "
                "and states no cure period (a number of days plus remedy, "
                "cure or rectify).",
                "breach trigger with no cure period stated",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(
                _abstain("m3b-termination_rights-04", "termination_rights", clause, "A-02")
            )
    return candidates, abstentions


def _rule_auto_renewal_01(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("renewal"):
        reason = _exclusion_reason(clause, ctx, "auto_renewal")
        if reason is not None:
            abstentions.append(_abstain("m3b-auto_renewal-01", "auto_renewal", clause, reason))
            continue
        body = _operative_text(clause)
        if not _has(body, *_AUTO_RENEWAL_PHRASES):
            abstentions.append(_abstain("m3b-auto_renewal-01", "auto_renewal", clause, "A-02"))
            continue
        if not _has_opt_out(body):
            candidate = _make_candidate(
                "m3b-auto_renewal-01",
                "auto_renewal",
                "high",
                "automatic renewal appears to state no opt-out",
                "state an automatic-renewal phrase with no opt-out pattern",
                "The clause renews automatically and states no opt-out "
                "pattern (a number of days or months plus notice plus "
                "an opt-out phrase).",
                "automatic renewal with no opt-out stated",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-auto_renewal-01", "auto_renewal", clause, "A-02"))
    return candidates, abstentions


def _rule_auto_renewal_02(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("renewal"):
        reason = _exclusion_reason(clause, ctx, "auto_renewal")
        if reason is not None:
            abstentions.append(_abstain("m3b-auto_renewal-02", "auto_renewal", clause, reason))
            continue
        body = _operative_text(clause)
        if not _has(body, *_AUTO_RENEWAL_PHRASES):
            abstentions.append(_abstain("m3b-auto_renewal-02", "auto_renewal", clause, "A-02"))
            continue
        if not any(pattern.search(body) for pattern in _OPT_OUT_RES):
            abstentions.append(_abstain("m3b-auto_renewal-02", "auto_renewal", clause, "A-02"))
            continue
        days = _opt_out_days(body)
        if days is None:
            # Opt-out pattern present but its number cannot be
            # parsed — the threshold cannot be applied (X-08).
            abstentions.append(_abstain("m3b-auto_renewal-02", "auto_renewal", clause, "A-01/X-08"))
            continue
        if days < OPT_OUT_DAYS:
            candidate = _make_candidate(
                "m3b-auto_renewal-02",
                "auto_renewal",
                "high",
                "automatic renewal opt-out notice appears short",
                f"state an automatic-renewal phrase with an opt-out notice of {days:g} days",
                f"The opt-out notice is {days:g} days, below the fixed "
                f"rule threshold of {OPT_OUT_DAYS} days. The threshold is "
                "part of the rule definition, not a judgement that "
                f"{OPT_OUT_DAYS} days is enough.",
                f"opt-out notice {days:g} days, below the fixed {OPT_OUT_DAYS}-day threshold",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-auto_renewal-02", "auto_renewal", clause, "A-02"))
    return candidates, abstentions


def _rule_auto_renewal_03(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("renewal"):
        reason = _exclusion_reason(clause, ctx, "auto_renewal")
        if reason is not None:
            abstentions.append(_abstain("m3b-auto_renewal-03", "auto_renewal", clause, reason))
            continue
        body = _operative_text(clause)
        if not _has(body, *_AUTO_RENEWAL_PHRASES) or not _has_opt_out(body):
            abstentions.append(_abstain("m3b-auto_renewal-03", "auto_renewal", clause, "A-02"))
            continue
        if not _has(body, "in writing", "written notice"):
            candidate = _make_candidate(
                "m3b-auto_renewal-03",
                "auto_renewal",
                "low",
                "automatic renewal opt-out method appears unstated",
                "state an automatic-renewal phrase and an opt-out pattern "
                "with no written-notice method",
                'The opt-out states no method (no "in writing" or "written notice" phrase).',
                "opt-out with no written-notice method stated",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-auto_renewal-03", "auto_renewal", clause, "A-02"))
    return candidates, abstentions


#: Payment-timing patterns (design §2.6 rule -01). Month-end
#: timing ("within 14 days after the end of each month", docs/m3/14
#: §6.1: m3b-franchise-01-c03, fresh m3b-r1-saas-01-c06) and the
#: remainder-of-period shape ("shall pay all subscription fees
#: for the remainder of the then-current Subscription Period",
#: docs/m3/16 §4 case 8: m3b-saas-01-c08) are stated timings.
_TIMING_RES = (
    re.compile(
        _NUMBER_TOKEN + r"\s*(days?)['\u2019]?\b[^.;]{0,50}?"
        r"\b(?:of receiving|after invoice|of the invoice date|after the invoice|"
        r"following receipt|of receipt|after the end of (?:each|the) month|"
        r"after month end)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bfor the remainder of\b[^.;]{0,40}?"
        r"\b(?:subscription period|term|period)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b\d{1,2}\s+(?:january|february|march|april|may|june|july|august|"
        r"september|october|november|december)\s+\d{4}\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
)


def _rule_payment_terms_01(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("payment"):
        reason = _exclusion_reason(clause, ctx, "payment_terms")
        if reason is not None:
            abstentions.append(_abstain("m3b-payment_terms-01", "payment_terms", clause, reason))
            continue
        body = _operative_text(clause)
        # "levy" is a fee word (docs/m3/14 §6.2: m3b-franchise-01-r01,
        # fresh m3b-r1-supply-01-r02 and m3b-r1-franchise-01-r01 state
        # an advertising/marketing levy with no timing pattern).
        if not _has(body, "fee", "fees", "price", "payable", "payment of", "charges", "levy"):
            abstentions.append(_abstain("m3b-payment_terms-01", "payment_terms", clause, "A-02"))
            continue
        lowered = _norm(body)
        if not any(pattern.search(lowered) for pattern in _TIMING_RES):
            candidate = _make_candidate(
                "m3b-payment_terms-01",
                "payment_terms",
                "medium",
                "payment timing appears unstated",
                "state a fee or price pattern with no timing pattern",
                "The clause states a fee or price and no timing pattern "
                "(a number of days after invoice or receipt, or a stated date).",
                "fee stated with no payment timing",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-payment_terms-01", "payment_terms", clause, "A-02"))
    return candidates, abstentions


def _rule_payment_terms_02(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("payment"):
        reason = _exclusion_reason(clause, ctx, "payment_terms")
        if reason is not None:
            abstentions.append(_abstain("m3b-payment_terms-02", "payment_terms", clause, reason))
            continue
        body = _operative_text(clause)
        if not _has(body, "late", "overdue", "fails to pay", "failure to pay"):
            abstentions.append(_abstain("m3b-payment_terms-02", "payment_terms", clause, "A-02"))
            continue
        if not _has(body, "interest", "charge", "suspend", "terminate"):
            candidate = _make_candidate(
                "m3b-payment_terms-02",
                "payment_terms",
                "medium",
                "late-payment consequences appear unstated",
                "state a late-payment phrase with no consequence pattern",
                "The clause names late or overdue payment and states no "
                "consequence (interest, charge, suspension or ending).",
                "late payment named with no consequence stated",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-payment_terms-02", "payment_terms", clause, "A-02"))
    return candidates, abstentions


def _rule_payment_terms_03(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("payment"):
        reason = _exclusion_reason(clause, ctx, "payment_terms")
        if reason is not None:
            abstentions.append(_abstain("m3b-payment_terms-03", "payment_terms", clause, reason))
            continue
        body = _operative_text(clause)
        if not _has(body, "set off", "set-off", "withhold", "deduct"):
            abstentions.append(_abstain("m3b-payment_terms-03", "payment_terms", clause, "A-02"))
            continue
        if not _has(
            body, "up to", "not exceed", "provided that", "only if", "subject to", "maximum"
        ):
            candidate = _make_candidate(
                "m3b-payment_terms-03",
                "payment_terms",
                "low",
                "set-off rights appear to state no limit",
                "state a set-off or withholding phrase with no stated limit or condition",
                "The clause allows set-off or withholding and states no "
                "limit or condition in the same span.",
                "set-off with no stated limit or condition",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-payment_terms-03", "payment_terms", clause, "A-02"))
    return candidates, abstentions


#: Payment vocabulary for ``m3b-payment_terms-04`` (M3-B-R2,
#: ``docs/m3/21``): a currency mention counts only in a sentence
#: that states a payment — a fee/price/cost noun or a
#: pay/bill/invoice verb. A bare currency code in a sentence with
#: no payment wording ("the USD figure in schedule 2 is shown for
#: reference only") is a passing mention, not a payment term.
_PAYMENT_WORDS = (
    "fee",
    "fees",
    "price",
    "prices",
    "cost",
    "costs",
    "amount",
    "amounts",
    "charge",
    "charges",
    "payment",
    "payments",
    "invoice",
    "invoices",
    "bill",
    "bills",
    "levy",
    "levies",
    "royalty",
    "royalties",
    "instalment",
    "instalments",
    "installment",
    "installments",
    "subscription",
    "pay",
    "pays",
    "paid",
    "payable",
    "billed",
    "invoiced",
    "reimburse",
    "reimburses",
    "reimbursed",
)
_PAYMENT_WORD_RE = re.compile(r"\b(?:" + "|".join(_PAYMENT_WORDS) + r")\b")

#: A sentence stating a ceiling ("the total amount payable must
#: not exceed USD 10,000") states a limit, not the currency the
#: payment is made in — its currency does not count for PT-04.
#: ("maximum"/"cap" are deliberately NOT markers: "the maximum
#: fee is USD 5,000" still states the fee's own currency.)
_PT04_CAP_MARKERS = (
    "not exceed",
    "no more than",
    "not more than",
    "up to",
)


def _attached_currencies(text: str) -> tuple[set[str], list[tuple[str, float]]]:
    """(currency codes, amounts) stated in payment sentences of
    ``text``: a sentence counts when it contains a payment word
    and no cap/limit marker. Amounts and bare mentions in other
    sentences — a passing mention, or a currency stated only as a
    ceiling — do not count (M3-B-R2, ``docs/m3/21``)."""
    codes: set[str] = set()
    amounts: list[tuple[str, float]] = []
    for sentence in re.split(r"[.;]", _norm(text)):
        if not _PAYMENT_WORD_RE.search(sentence):
            continue
        if any(marker in sentence for marker in _PT04_CAP_MARKERS):
            continue
        codes |= _find_currency_codes(sentence)
        amounts.extend(_find_amounts(sentence))
    return codes, amounts


def _top_section(clause_number: str | None) -> str | None:
    """Top-level section of a clause number ("4.1" -> "4",
    "4" -> "4"). None when the clause carries no parseable
    number — a section relationship cannot be established
    without one."""
    if clause_number is None:
        return None
    match = re.match(r"\s*(\d+)", clause_number)
    return match.group(1) if match else None


def _pt04_positive_evidence(anchor: Any, partner: Any, anchor_body: str, partner_body: str) -> bool:
    """Positive evidence that two payment clauses state terms of
    one payment relationship (M3-B-R2, ``docs/m3/21``): the same
    clause, an explicit cross-reference either way, or the same
    top-level section. A shared currency, amount, party name or
    date alone is NOT evidence."""
    if partner.id == anchor.id:
        return True
    if _cross_ref_to(anchor_body, partner.clause_number) or _cross_ref_to(
        partner_body, anchor.clause_number
    ):
        return True
    anchor_section = _top_section(anchor.clause_number)
    partner_section = _top_section(partner.clause_number)
    return anchor_section is not None and anchor_section == partner_section


def _rule_payment_terms_04(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    payments = ctx.of_type("payment")
    emitted_anchors: set[UUID] = set()
    for clause in payments:
        reason = _exclusion_reason(clause, ctx, "payment_terms")
        if reason is not None:
            abstentions.append(_abstain("m3b-payment_terms-04", "payment_terms", clause, reason))
            continue
        body = _operative_text(clause)
        # Currencies count only where they are the currency of a
        # stated payment (see _attached_currencies): a bare
        # mention in a sentence with no payment wording, or a
        # currency stated only as a ceiling, is not a payment
        # term. The design's trigger needs an amount in a
        # currency token, so at least one span in the pair must
        # state an actual amount — two bare mentions alone do
        # not fire.
        currencies, amounts = _attached_currencies(body)
        if not currencies:
            # The anchor states no payment currency at all —
            # there is nothing to compare currencies on (A-02).
            abstentions.append(_abstain("m3b-payment_terms-04", "payment_terms", clause, "A-02"))
            continue
        partner = None
        partner_body = ""
        partner_currencies: set[str] = set()
        if len(currencies) >= 2 and amounts:
            partner = clause  # same clause states two currencies
            partner_body = body
            partner_currencies = currencies
        else:
            for other in payments:
                if ctx.ordinal_by_id[other.id] <= ctx.ordinal_by_id[clause.id]:
                    continue
                if _exclusion_reason(other, ctx, "payment_terms") is not None:
                    continue
                other_body = _operative_text(other)
                other_currencies, other_amounts = _attached_currencies(other_body)
                if other_currencies - currencies and (amounts or other_amounts):
                    # The pair must be positively linked — a
                    # partner that merely mentions another
                    # currency is skipped, not paired.
                    if not _pt04_positive_evidence(clause, other, body, other_body):
                        continue
                    partner = other
                    partner_body = other_body
                    partner_currencies = other_currencies
                    break
        if partner is None:
            abstentions.append(_abstain("m3b-payment_terms-04", "payment_terms", clause, "A-02"))
            continue
        if _has(body, "convert", "conversion", "exchange rate", "equivalent") or _has(
            partner_body, "convert", "conversion", "exchange rate", "equivalent"
        ):
            abstentions.append(_abstain("m3b-payment_terms-04", "payment_terms", clause, "A-02"))
            continue
        if clause.id in emitted_anchors:
            continue
        emitted_anchors.add(clause.id)
        other_codes = partner_currencies - currencies
        evidence = [ctx.evidence(clause)]
        if partner.id != clause.id:
            evidence.append(ctx.evidence(partner))
        candidate = _make_candidate(
            "m3b-payment_terms-04",
            "payment_terms",
            "medium",
            "payment currencies appear mixed with no conversion stated",
            f"state {sorted(currencies)[0]} and "
            f"{sorted(other_codes)[0] if other_codes else sorted(currencies)[-1]} "
            "with no currency-conversion pattern",
            "Two different currency tokens appear (as amounts or "
            "as bare mentions) and neither span states a conversion "
            "pattern.",
            "two currencies with no conversion pattern",
            evidence,
            clause,
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates, abstentions


# Positive survival-evidence qualification (M3-C-R3 workstream C3,
# ``m3b-rules-4``, founder decision F-17 Option A, docs/m3/43 §6.3):
# a survival-labelled clause is a CS-01 partner candidate only when
# its own operative text states a survival obligation. Duration
# wording alone is NOT evidence; the noun "survival" is NOT
# evidence. The sentence split is defined locally here
# (deliberately — do not import the segmenter's split and do not
# import ``segmentation``); the 40-char windows are the measured
# values from docs/m3/43 §6.3 (negation widened 20 → 40 on the
# S-X2 battery case; definition guard 40 on S-F2). Do not widen any
# window without a fresh attested gap and a re-run of the battery +
# census. Known residual S-M3 (docs/m3/43 §6.4/§11 R1): the
# continues-after arm fires on a listing sentence ("The Survival
# section lists the clauses that continue after the end of the
# term"); pinned as measured behaviour in the unit battery.
_POSITIVE_SURVIVAL_FRAMES = (
    re.compile(r"\b(survive|survives|survived|surviving)\b", re.IGNORECASE),
    re.compile(r"\bcontinues?\s+after\b", re.IGNORECASE),
    re.compile(
        r"\b(stay|stays|remain|remains|continue|continues)\b[^.;]{0,50}?"
        r"\b(in\s+force|in\s+effect|binding)\b[^.;]{0,60}?"
        r"\bafter\b[^.;]{0,50}?\b(ends?|terminat\w*|expir\w*)\b",
        re.IGNORECASE,
    ),
)
_POSITIVE_SURVIVAL_NEGATION = re.compile(r"\b(not|never|no)\b", re.IGNORECASE)
_POSITIVE_SURVIVAL_DEFINED_TERM = re.compile(
    r"\b(survive|survives|survived|surviving)\b[^.;]{0,40}\bmeans\b", re.IGNORECASE
)
_SENTENCE_SPLIT_RE_CS01 = re.compile(r"(?<=[.!?])\s+")


def _has_positive_survival_evidence(operative_text: str) -> bool:
    """True when one sentence of `operative_text` states a survival
    obligation through a bounded frame (docs/m3/43 §6.3). A heading
    is never evidence: callers pass `_operative_text(clause)`,
    which strips a genuine title heading."""
    for sentence in _SENTENCE_SPLIT_RE_CS01.split(operative_text):
        if _POSITIVE_SURVIVAL_DEFINED_TERM.search(sentence):
            continue
        for frame in _POSITIVE_SURVIVAL_FRAMES:
            match = frame.search(sentence)
            if match is None:
                continue
            if _POSITIVE_SURVIVAL_NEGATION.search(
                sentence[max(0, match.start() - 40) : match.start()]
            ):
                continue
            return True
    return False


# ---------------------------------------------------------------------------
# FROZEN ``m3b-rules-3`` CS-01 (D-11, F-19 workstream A): the
# pre-F-17 ``_rule_confidentiality_survival_01`` reconstructed
# VERBATIM from commit ``e4f3b45^`` (the head before the v4
# change). Last survival-labelled partner wins, no positive-
# evidence qualification, no ``A-08``. DO NOT EDIT this function:
# its wrong-partner behaviour (e.g. pairing the 13.2
# entire-agreement decoy) IS the recorded historical v3
# behaviour. Any future rule change is a NEW version with its
# own frozen path, never an edit here.
# ---------------------------------------------------------------------------
def _rule_confidentiality_survival_01_v3(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("confidentiality"):
        reason = _exclusion_reason(clause, ctx, "confidentiality_survival")
        if reason is not None:
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-01", "confidentiality_survival", clause, reason
                )
            )
            continue
        body = _operative_text(clause)
        if _has_survival_pattern(body):
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-01", "confidentiality_survival", clause, "A-02"
                )
            )
            continue
        survivals = ctx.of_type("survival")
        listed = False
        checked = None
        for survival in survivals:
            if _exclusion_reason(survival, ctx, "confidentiality_survival") is not None:
                continue
            checked = survival
            if _cross_ref_to(_operative_text(survival), clause.clause_number):
                listed = True
                break
        if listed:
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-01", "confidentiality_survival", clause, "A-02"
                )
            )
            continue
        evidence = [ctx.evidence(clause)]
        if checked is not None:
            evidence.append(ctx.evidence(checked))
        candidate = _make_candidate(
            "m3b-confidentiality_survival-01",
            "confidentiality_survival",
            "medium",
            "confidentiality survival appears unstated",
            "state no survival or duration pattern, with no survival clause listing it",
            "The clause states no survival pattern and no survival "
            "clause in the version lists this clause.",
            "confidentiality with no survival pattern and no listing survival clause",
            evidence,
            clause,
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates, abstentions


def _rule_confidentiality_survival_01(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("confidentiality"):
        reason = _exclusion_reason(clause, ctx, "confidentiality_survival")
        if reason is not None:
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-01", "confidentiality_survival", clause, reason
                )
            )
            continue
        body = _operative_text(clause)
        if _has_survival_pattern(body):
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-01", "confidentiality_survival", clause, "A-02"
                )
            )
            continue
        survivals = ctx.of_type("survival")
        listed = False
        checked = None
        for survival in survivals:
            if _exclusion_reason(survival, ctx, "confidentiality_survival") is not None:
                continue
            checked = survival
            if _cross_ref_to(_operative_text(survival), clause.clause_number):
                listed = True
                break
        if listed:
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-01", "confidentiality_survival", clause, "A-02"
                )
            )
            continue
        # M3-C-R3 workstream C3 (``m3b-rules-4``, F-17 Option A,
        # docs/m3/43 §6.3): a survival-labelled clause is a partner
        # candidate only when its own operative text states a
        # survival obligation. Last among qualified wins (the
        # existing ordering convention). When survival-labelled
        # clauses exist but none qualifies, abstain with the new
        # reason A-08 instead of emitting a finding with a wrong
        # partner — never fall back to the last survival-labelled
        # clause. When NO survival-labelled clause exists at all,
        # the conf-only emission below is preserved (confirmation
        # point 2, minimal reading: the pre-existing positive
        # fixture pins it, and CS-03 independently emits the
        # single-clause key on DEV).
        qualified = [
            survival
            for survival in survivals
            if _exclusion_reason(survival, ctx, "confidentiality_survival") is None
            and _has_positive_survival_evidence(_operative_text(survival))
        ]
        checked = qualified[-1] if qualified else None
        if checked is None and survivals:
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-01",
                    "confidentiality_survival",
                    clause,
                    "A-08",
                )
            )
            continue
        evidence = [ctx.evidence(clause)]
        if checked is not None:
            evidence.append(ctx.evidence(checked))
        candidate = _make_candidate(
            "m3b-confidentiality_survival-01",
            "confidentiality_survival",
            "medium",
            "confidentiality survival appears unstated",
            "state no survival or duration pattern, with no survival clause listing it",
            "The clause states no survival pattern and no survival "
            "clause in the version lists this clause.",
            "confidentiality with no survival pattern and no listing survival clause",
            evidence,
            clause,
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates, abstentions


def _rule_confidentiality_survival_02(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("confidentiality"):
        reason = _exclusion_reason(clause, ctx, "confidentiality_survival")
        if reason is not None:
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-02", "confidentiality_survival", clause, reason
                )
            )
            continue
        body = _operative_text(clause)
        if not _has_survival_pattern(body):
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-02", "confidentiality_survival", clause, "A-02"
                )
            )
            continue
        months = _survival_months(body)
        if months is None:
            # Survival stated with no duration number — the
            # threshold cannot be applied (A-06).
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-02", "confidentiality_survival", clause, "A-06"
                )
            )
            continue
        if months < SURVIVAL_MONTHS:
            candidate = _make_candidate(
                "m3b-confidentiality_survival-02",
                "confidentiality_survival",
                "low",
                "confidentiality survival appears short",
                f"state a survival duration of {months:g} months",
                f"The stated survival duration is {months:g} months, below "
                f"the fixed rule threshold of {SURVIVAL_MONTHS} months. The "
                "threshold is part of the rule definition, not a judgement "
                f"that {SURVIVAL_MONTHS} months is enough.",
                f"survival {months:g} months, below the fixed {SURVIVAL_MONTHS}-month threshold",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-02", "confidentiality_survival", clause, "A-02"
                )
            )
    return candidates, abstentions


def _rule_confidentiality_survival_03(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("confidentiality"):
        reason = _exclusion_reason(clause, ctx, "confidentiality_survival")
        if reason is not None:
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-03", "confidentiality_survival", clause, reason
                )
            )
            continue
        body = _operative_text(clause)
        if not _has(
            body,
            "does not apply",
            "except",
            "already public",
            "required by law",
            "independently developed",
            "public domain",
        ):
            candidate = _make_candidate(
                "m3b-confidentiality_survival-03",
                "confidentiality_survival",
                "low",
                "confidentiality exceptions appear unstated",
                "state no exceptions pattern",
                "The clause states no exceptions pattern (does not apply, "
                "except, already public, required by law, independently "
                "developed).",
                "confidentiality with no exceptions pattern",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(
                _abstain(
                    "m3b-confidentiality_survival-03", "confidentiality_survival", clause, "A-02"
                )
            )
    return candidates, abstentions


#: Ownership phrases (design §2.8 rule -01/-03 trigger). The
#: plainest ownership wordings belong here: "owns" / "shall own"
#: and "is the owner/property of" state ownership just as
#: "belongs to" does (M3-B-R2, docs/m3/21 — the held-out IP gap
#: was largely these phrasings). Bare "own" is deliberately NOT
#: listed: "own business" (an IP-02 scope phrase) would match it.
_OWNERSHIP_PHRASES = (
    "belong to",
    "belongs to",
    "owned by",
    "vests in",
    "vest in",
    "shall be owned by",
    "owns",
    "shall own",
    "will own",
    "must own",
    "is the owner of",
    "are the owner of",
    "be the owner of",
    "is the property of",
    "are the property of",
    "be the property of",
    "becomes the property of",
    "become the property of",
)

#: Qualifier markers that end a work noun phrase ("packaging
#: designs created under this Agreement" -> "packaging designs").
_HEAD_NOUN_CUT_MARKERS = (
    " created",
    " made",
    " as soon as",
    " for ",
    " under ",
    " before ",
    " that ",
    " which ",
    " it makes",
    " it made",
    " once paid",
    # A following clause ("... and gives the Customer a licence")
    # ends the work phrase.
    " and ",
)

#: Leading words stripped from a work noun phrase.
_HEAD_NOUN_DETERMINERS = (
    "all",
    "the",
    "its",
    "their",
    "same",
    "any",
    "each",
    "every",
    "this",
    "that",
    "these",
    "those",
    "a",
    "an",
)

#: Trailing auxiliaries left over when the work phrase precedes
#: "shall be owned by" / "is owned by".
_HEAD_NOUN_AUXILIARIES = (
    "shall",
    "be",
    "is",
    "are",
    "was",
    "were",
    "will",
    "would",
    "must",
    "should",
)


def _work_key(work: str) -> tuple[str | None, str | None]:
    """(head noun, modifier) of a work noun phrase, lightly
    singularised ("packaging designs" -> ("design", "packaging"),
    "earlier templates" -> ("template", "earlier"), "the
    Deliverables" -> ("deliverable", None)). (None, None) when the
    phrase is a pronoun ("them"/"it") or empty — a pronoun work
    cannot be compared, so the statement is unextractable and
    callers fall back. The modifier matters for the conflict
    test: two statements about "packaging designs" and "product
    designs" share the head noun but name different work
    (M3-B-R2, docs/m3/21)."""
    text = _norm(work).strip()
    cut_at = len(text)
    for marker in _HEAD_NOUN_CUT_MARKERS:
        at = text.find(marker)
        if 0 <= at < cut_at:
            cut_at = at
    text = text[:cut_at]
    words = [word for word in text.split() if word]
    while words and words[0] in _HEAD_NOUN_DETERMINERS + ("and", "or", "but"):
        words.pop(0)
    while words and words[-1] in _HEAD_NOUN_AUXILIARIES:
        words.pop()
    if not words:
        return None, None
    head = words[-1]
    if head in ("them", "it", "they", "those", "these"):
        return None, None
    if head.endswith("s") and not head.endswith(("ss", "us", "is")):
        head = head[:-1]
    modifier = words[-2] if len(words) >= 2 else None
    return head, modifier


def _head_noun(work: str) -> str | None:
    """The head noun of a work noun phrase (see :func:`_work_key`).
    Kept as the single-word accessor for the head only."""
    return _work_key(work)[0]


#: Single-word role names, for party phrases whose first word
#: is a qualifier ("the service provider" -> "the provider").
#: The global party vocabulary deliberately has no "the service
#: provider" entry (adding it would change _parties_in, and
#: hence TR-01 holders, everywhere); statement extraction maps
#: the qualified form to the role word locally.
_PARTY_ROLE_WORDS = (
    "company",
    "customer",
    "supplier",
    "provider",
    "client",
    "licensor",
    "licensee",
    "seller",
    "buyer",
    "franchisor",
    "franchisee",
    "manufacturer",
    "distributor",
    "contractor",
    "consultant",
)


def _party_after(text: str, start: int) -> str | None:
    """The party phrase at ``start`` in normalised ``text``
    ("the customer", "the service provider"): longest match
    first, so "the service provider" wins over "the service",
    and a qualified two-word role falls back to its role word
    ("the service provider" -> "the provider")."""
    rest = _norm(text)[start:]
    match = re.match(r"the\s+([a-z]+)(?:\s+([a-z]+))?", rest)
    if match is None:
        return None
    candidates = []
    if match.group(2):
        candidates.append(f"the {match.group(1)} {match.group(2)}")
    candidates.append(f"the {match.group(1)}")
    if match.group(2):
        candidates.append(f"the {match.group(2)}")
    for candidate in candidates:
        if candidate in _PARTY_PHRASES:
            return candidate
    return None


def _nearest_party_before(text: str, end: int) -> str | None:
    """The party phrase nearest before ``end`` in normalised
    ``text`` (the subject of the verb that follows), including
    qualified role names ("the service provider")."""
    before = _norm(text)[:end]
    best: str | None = None
    best_index = -1
    for phrase in _PARTY_PHRASES:
        index = before.rfind(phrase)
        if index > best_index:
            best_index = index
            best = phrase
    for match in re.finditer(r"\bthe\s+[a-z]+\s+([a-z]+)\b", before):
        if match.group(1) in _PARTY_ROLE_WORDS and match.start() > best_index:
            best_index = match.start()
            best = f"the {match.group(1)}"
    return best


#: Lookahead ending a work capture: the work phrase stops before
#: a second ownership statement joined by "and" in the same
#: sentence ("The Customer owns the Deliverables and the Supplier
#: owns the Deliverables" carries two statements, not one work
#: phrase). A bare "(.+)$" capture would swallow the second
#: statement whole, so every work capture below uses this
#: terminator instead of "$" alone.
_WORK_CAPTURE_END = (
    r"(?=\s+and\s+the\s+[a-z]+\s+(?:owns|shall|will|must|retain|retains|keep|keeps|is|are|be)\b|$)"
)


def _split_transfer_tail(work: str) -> tuple[str, str | None]:
    """Split a trailing "to <party>" off a work phrase ("the
    Deliverables to the Customer" -> ("the Deliverables",
    "the customer")). The party after "to" is the recipient of
    the transfer — the owner — not the transferor named before
    the verb. Returns (work, None) when no party tail is found."""
    lowered = _norm(work)
    match = re.search(r"\s+to\s+(the\s+[a-z]+(?:\s+[a-z]+)?)\s*$", lowered)
    if match is None:
        return work, None
    candidate = match.group(1)
    if candidate in _PARTY_PHRASES:
        return lowered[: match.start()], candidate
    words = candidate.split()
    if len(words) == 3 and f"the {words[2]}" in _PARTY_PHRASES:
        return lowered[: match.start()], f"the {words[2]}"
    return work, None


def _ownership_statements(text: str) -> list[tuple[str, str | None, str | None]]:
    """(party, work head noun, work modifier) for every ownership
    statement in ``text`` (docs/m3/14 §6.2, P2-11/P2-13; extended
    M3-B-R2, docs/m3/21). Shapes: "<work> belong(s) to <party>",
    "<work> (shall be) owned by <party>", "<work> vests in
    <party>", "<work> is/be/becomes the property of <party>",
    "<party> own(s)/shall own <work>", "<party> is the owner of
    <work>", "the owner of <work> is <party>", "<party>
    keep(s)/retain(s) ownership of <work>", "<party> grant(s) /
    assign(s) / transfer(s) ... ownership of <work> (to <party>)",
    "<party> assign(s)/transfer(s) ... in <work> to <party>" and
    "... to <party> ... in <work>" (the recipient owns). A
    statement whose work is a pronoun yields head None and is
    unextractable. Bare "owns"/"keeps ownership" without a
    statement shape are deliberately NOT statements — but the
    shapes above cover them; what stays out is bare "own" ("own
    business" is a licence-scope phrase, not ownership) and any
    negated form ("shall not own" does not match "shall own";
    "does not own" has no "owns"). A licence grant ("grants a
    licence to use") is NOT an ownership statement: only a grant
    of ownership is."""
    lowered = _norm(text)
    statements: list[tuple[str, str | None, str | None]] = []
    for sentence in re.split(r"[.;]", lowered):
        if not sentence.strip():
            continue
        # "<work> belong(s)/owned by/vests in/is the property of
        # <party>". Matches are walked in order: the work of a
        # later match is the segment since the previous
        # statement's party ("X belong to A and belong to B" —
        # the second work is the same X, elided, so an empty
        # segment reuses the previous key).
        last_key: tuple[str | None, str | None] = (None, None)
        segment_start = 0
        for pattern in (
            r"\bbelongs?\s+to\s+",
            r"\bowned by\s+",
            r"\bvests?\s+in\s+",
            r"\b(?:is|are|be|becomes?)\s+the property of\s+",
        ):
            for match in re.finditer(pattern, sentence):
                party = _party_after(sentence, match.end())
                if party is None:
                    continue
                key = _work_key(sentence[segment_start : match.start()])
                if key[0] is None:
                    key = last_key
                statements.append((party, key[0], key[1]))
                last_key = key
                # The next work segment starts after this party
                # phrase (it begins at match.end()).
                segment_start = match.end() + len(party)
        # "<party> own(s)/shall own <work>".
        for pattern in (
            r"\bowns\s+(.+?)" + _WORK_CAPTURE_END,
            r"\b(?:shall|will|must)\s+own\s+(.+?)" + _WORK_CAPTURE_END,
        ):
            for match in re.finditer(pattern, sentence):
                party = _nearest_party_before(sentence, match.start())
                if party is None:
                    continue
                head, modifier = _work_key(match.group(1))
                statements.append((party, head, modifier))
        # "<party> is the owner of <work>".
        for match in re.finditer(r"\bthe owner of\b\s+(.+?)" + _WORK_CAPTURE_END, sentence):
            party = _nearest_party_before(sentence, match.start())
            if party is None:
                continue
            head, modifier = _work_key(match.group(1))
            statements.append((party, head, modifier))
        # "The owner of <work> is <party>".
        for match in re.finditer(r"\bthe owner of\s+(.+?)\s+(?:is|shall be|will be)\s+", sentence):
            party = _party_after(sentence, match.end())
            if party is None:
                continue
            head, modifier = _work_key(match.group(1))
            statements.append((party, head, modifier))
        # "<party> keep(s)/retain(s) ownership of <work>".
        for match in re.finditer(
            r"\b(?:retain|retains|keep|keeps)\s+ownership of\b\s+(.+?)" + _WORK_CAPTURE_END,
            sentence,
        ):
            party = _nearest_party_before(sentence, match.start())
            if party is None:
                continue
            head, modifier = _work_key(match.group(1))
            statements.append((party, head, modifier))
        # "<party> grant(s) ... ownership of <work>" (the grantee
        # owns), including a trailing "to <party>" recipient.
        for match in re.finditer(
            r"\bgrants?\b([^.;]{0,40}?)\bownership of\b\s+(.+?)" + _WORK_CAPTURE_END,
            sentence,
        ):
            work, tail_party = _split_transfer_tail(match.group(2))
            party = tail_party
            if party is None:
                party = _nearest_party_before(match.group(1), len(match.group(1)))
            if party is None:
                continue
            head, modifier = _work_key(work)
            statements.append((party, head, modifier))
        # "<party> assign(s)/transfer(s) ownership of <work> to
        # <party>": the recipient owns. With no recipient named,
        # no owner is stated, so no statement is recorded.
        for match in re.finditer(
            r"\b(?:assigns?|transfers?)\b[^.;]{0,40}?\bownership of\b\s+(.+?)" + _WORK_CAPTURE_END,
            sentence,
        ):
            work, tail_party = _split_transfer_tail(match.group(1))
            if tail_party is None:
                continue
            head, modifier = _work_key(work)
            statements.append((tail_party, head, modifier))
        # "<party> assign(s)/transfer(s) ... in <work> to <party>"
        # ("assigns all right, title and interest in the
        # Deliverables to the Customer").
        for verb in ("assign", "transfer"):
            for match in re.finditer(
                r"\b" + verb + r"s?\b[^.;]{0,80}?\bin\b\s+(.+?)\s+to\s+", sentence
            ):
                party = _party_after(sentence, match.end())
                if party is None:
                    continue
                head, modifier = _work_key(match.group(1))
                statements.append((party, head, modifier))
            # "... to <party> ... in <work>" ("assigns to the
            # Customer all right, title and interest in the
            # Deliverables").
            for match in re.finditer(r"\b" + verb + r"s?\b[^.;]{0,80}?\bto\s+", sentence):
                party = _party_after(sentence, match.end())
                if party is None:
                    continue
                rest = sentence[match.end() :]
                work_match = re.search(r"\bin\s+(.+?)" + _WORK_CAPTURE_END, rest)
                if work_match is None:
                    continue
                head, modifier = _work_key(work_match.group(1))
                statements.append((party, head, modifier))
    return statements


def _has_ownership_content(text: str) -> bool:
    """True when ``text`` states ownership — a listed ownership
    phrase or an ownership statement ("retain ownership",
    "grants ... ownership" are statement shapes, not listed
    phrases)."""
    return _has(text, *_OWNERSHIP_PHRASES) or bool(_ownership_statements(text))


def _rule_ip_ownership_01(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("ip"):
        reason = _exclusion_reason(clause, ctx, "ip_ownership")
        if reason is not None:
            abstentions.append(_abstain("m3b-ip_ownership-01", "ip_ownership", clause, reason))
            continue
        body = _operative_text(clause)
        if not _has(body, *_OWNERSHIP_PHRASES):
            abstentions.append(_abstain("m3b-ip_ownership-01", "ip_ownership", clause, "A-02"))
            continue
        if not _has(
            body,
            "pre-existing",
            "background ip",
            "background intellectual property",
            # Bare "background" covers background materials /
            # technology / work — any mention of background
            # material addresses pre-existing material.
            "background",
            "retains ownership",
            # The bare infinitives are the same patterns as the
            # third-person forms ("shall retain ownership").
            "retain ownership",
            "keeps ownership",
            "keep ownership",
            # Retaining rights or title in background material is
            # the same pre-existing position as retaining
            # ownership of it.
            "retains all rights",
            "retain all rights",
            "retains title",
            "retain title",
            "remains the property of",
            "remain the property of",
            "existing intellectual property",
            "prior intellectual property",
            "existing ip",
            "prior ip",
            # Verb-qualified "before/prior to this agreement"
            # only: bare "before this agreement" would also
            # match work created during the agreement ("created
            # before this agreement ends"), which is created work.
            "made before this agreement",
            "created before this agreement",
            "developed before this agreement",
            "produced before this agreement",
            "written before this agreement",
            "existing before this agreement",
            "made prior to this agreement",
            "created prior to this agreement",
            "developed prior to this agreement",
            "existing prior to this agreement",
        ):
            candidate = _make_candidate(
                "m3b-ip_ownership-01",
                "ip_ownership",
                "medium",
                "pre-existing rights appear unstated",
                "state ownership for created work with no pattern for pre-existing material",
                "The clause states who owns created work and says nothing "
                "about pre-existing material (no pre-existing, background "
                "IP, or retains-ownership phrase).",
                "created-work ownership with no pre-existing-material pattern",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-ip_ownership-01", "ip_ownership", clause, "A-02"))
    return candidates, abstentions


def _rule_ip_ownership_02(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("ip"):
        reason = _exclusion_reason(clause, ctx, "ip_ownership")
        if reason is not None:
            abstentions.append(_abstain("m3b-ip_ownership-02", "ip_ownership", clause, reason))
            continue
        body = _operative_text(clause)
        # Trap: the bare "licence"/"license" stem matches the
        # defined term "Licensed Software" — only the grant
        # phrases below count (design §2.1; segmenter m2c fix).
        if not _has(
            body,
            "grants a licence",
            "grants a license",
            "licence to use",
            "license to use",
            "grant of licence",
            "grant of license",
        ):
            abstentions.append(_abstain("m3b-ip_ownership-02", "ip_ownership", clause, "A-02"))
            continue
        if not _has(
            body,
            "for the purpose of",
            "own business",
            "solely for",
            "for a period of",
            "for the term of",
        ):
            candidate = _make_candidate(
                "m3b-ip_ownership-02",
                "ip_ownership",
                "medium",
                "licence scope appears unstated",
                "state a licence grant with no scope pattern",
                "The clause grants a licence and states no scope pattern "
                "(a stated purpose, duration, or own-business limitation).",
                "licence grant with no scope pattern",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-ip_ownership-02", "ip_ownership", clause, "A-02"))
    return candidates, abstentions


def _ownership_conflict(
    first: list[tuple[str, str | None, str | None]],
    second: list[tuple[str, str | None, str | None]],
) -> bool:
    """True when two ownership-statement lists conflict: two
    statements, different parties, the SAME work — the same head
    noun, and (where both sides state one) the same modifier.
    "packaging designs" vs "product designs" share the head noun
    "design" but name different work, so they do not conflict; a
    side with no modifier ("the Deliverables") conflicts with any
    modifier, since the unmodified phrase does not distinguish
    the work. A statement with an unextractable head (a pronoun
    work) never conflicts — it cannot be compared."""
    for party_a, head_a, mod_a in first:
        if head_a is None:
            continue
        for party_b, head_b, mod_b in second:
            if (
                party_a != party_b
                and head_a == head_b
                and (mod_a is None or mod_b is None or mod_a == mod_b)
            ):
                return True
    return False


def _rule_ip_ownership_03(ctx: _Ctx) -> Outcome:
    """Conflicting ownership (design §2.1 rule -03): two
    ownership statements, different parties, the same work
    (same head noun, and the same modifier where both sides
    state one — M3-B-R2, docs/m3/21).
    The old implementation counted parties named anywhere in
    the clause, which reads a denial ("the Supplier has no right
    in them") or a different work ("keeps ownership of its
    earlier templates") as a second owner (docs/m3/14 §6.2,
    P2-11/P2-13). The same-clause branch is STRICT — only a
    statement conflict fires, with no party-count fallback. The
    cross-clause branch falls back to the old test (ownership
    phrase + party difference) when extraction fails on either
    side, so unparseable statements still surface."""
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    ips = ctx.of_type("ip")
    emitted: set[frozenset[UUID]] = set()
    for clause in ips:
        reason = _exclusion_reason(clause, ctx, "ip_ownership")
        if reason is not None:
            abstentions.append(_abstain("m3b-ip_ownership-03", "ip_ownership", clause, reason))
            continue
        body = _operative_text(clause)
        if not _has_ownership_content(body):
            abstentions.append(_abstain("m3b-ip_ownership-03", "ip_ownership", clause, "A-02"))
            continue
        statements = _ownership_statements(body)
        if _ownership_conflict(statements, statements):
            # Same clause states both parties own the same work.
            key = frozenset({clause.id})
            if key in emitted:
                continue
            emitted.add(key)
            candidate = _make_candidate(
                "m3b-ip_ownership-03",
                "ip_ownership",
                "high",
                "ownership appears to name both parties",
                "state ownership statements naming both parties for the same work",
                "The same clause states both parties own the same work.",
                "conflicting ownership in one clause",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
            continue
        parties = _parties_in(body)
        partner = None
        for other in ips:
            if ctx.ordinal_by_id[other.id] <= ctx.ordinal_by_id[clause.id]:
                continue
            if _exclusion_reason(other, ctx, "ip_ownership") is not None:
                continue
            other_body = _operative_text(other)
            if not _has_ownership_content(other_body):
                continue
            other_statements = _ownership_statements(other_body)
            if statements and other_statements:
                if _ownership_conflict(statements, other_statements):
                    partner = other
                    break
                continue
            # Extraction failed on at least one side: fall back
            # to the old test (ownership phrase + party
            # difference) rather than dropping the pair silently.
            other_parties = _parties_in(other_body)
            if _has(other_body, *_OWNERSHIP_PHRASES) and any(
                p not in parties for p in other_parties
            ):
                partner = other
                break
        if partner is None:
            abstentions.append(_abstain("m3b-ip_ownership-03", "ip_ownership", clause, "A-02"))
            continue
        key = frozenset({clause.id, partner.id})
        if key in emitted:
            continue
        emitted.add(key)
        candidate = _make_candidate(
            "m3b-ip_ownership-03",
            "ip_ownership",
            "high",
            "ownership appears to name both parties",
            "state an ownership pattern for created work while a second "
            "ip clause names the other party as owner",
            "Two ip clauses name different parties as owner of the created work.",
            "conflicting ownership across two clauses",
            [ctx.evidence(clause), ctx.evidence(partner)],
            clause,
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates, abstentions


#: Forum-place pattern. The place name is captured case-
#: sensitively as one or two capitalised words ("London",
#: "New York") — a case-insensitive capture would swallow the
#: next lowercase word ("London shall") and make equal forums
#: look different.
_FORUM_RE = re.compile(
    r"\b(?:courts of|jurisdiction of|exclusive jurisdiction of|"
    r"seat of arbitration in|arbitration in)\s+([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)?)"
)


def _forum_place(text: str) -> str | None:
    match = _FORUM_RE.search(text)
    if match is None:
        return None
    return _norm(match.group(1))


def _rule_governing_law_02(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("governing_law"):
        reason = _exclusion_reason(clause, ctx, "governing_law")
        if reason is not None:
            abstentions.append(_abstain("m3b-governing_law-02", "governing_law", clause, reason))
            continue
        body = _operative_text(clause)
        if not _has(body, "laws of", "governed by", "governing law"):
            abstentions.append(_abstain("m3b-governing_law-02", "governing_law", clause, "A-02"))
            continue
        if not _has(body, "courts of", "jurisdiction", "exclusive", "non-exclusive"):
            candidate = _make_candidate(
                "m3b-governing_law-02",
                "governing_law",
                "low",
                "governing law appears to name no forum",
                "name a governing law with no forum or jurisdiction pattern",
                "The clause names a governing law and states no forum "
                "(no courts, jurisdiction, or exclusive/non-exclusive phrase).",
                "governing law with no forum stated",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-governing_law-02", "governing_law", clause, "A-02"))
    return candidates, abstentions


def _rule_governing_law_03(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("governing_law"):
        reason = _exclusion_reason(clause, ctx, "governing_law")
        if reason is not None:
            abstentions.append(_abstain("m3b-governing_law-03", "governing_law", clause, reason))
            continue
        body = _operative_text(clause)
        place = _forum_place(body)
        if place is None:
            abstentions.append(_abstain("m3b-governing_law-03", "governing_law", clause, "A-02"))
            continue
        partner = None
        partner_place = None
        for other in ctx.of_type("dispute_resolution"):
            if _exclusion_reason(other, ctx, "governing_law") is not None:
                continue
            other_place = _forum_place(_operative_text(other))
            if other_place is not None:
                partner = other
                partner_place = other_place
                break
        if partner is None or partner_place is None:
            abstentions.append(_abstain("m3b-governing_law-03", "governing_law", clause, "A-02"))
            continue
        if partner_place != place:
            candidate = _make_candidate(
                "m3b-governing_law-03",
                "governing_law",
                "high",
                "governing law and dispute forum appear to differ",
                f"name the forum {place} while the dispute resolution clause names {partner_place}",
                "The governing-law clause and the dispute-resolution clause name different forums.",
                "different forum in governing law and dispute resolution",
                [ctx.evidence(clause), ctx.evidence(partner)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(_abstain("m3b-governing_law-03", "governing_law", clause, "A-02"))
    return candidates, abstentions


_DEADLINE_VERBS = ("notify", "give notice", "provide notice", "report", "claim", "raise")

#: "within"-form deadline: verb ... within N days/hours/months.
_DEADLINE_WITHIN_RE = re.compile(
    r"\b(" + "|".join(_DEADLINE_VERBS) + r")\b"
    r"[^.;]{0,60}?\bwithin\s+" + _NUMBER_TOKEN + r"\s*(days?|hours?|months?)['\u2019]?\b",
    re.IGNORECASE,
)

#: Notice-period form: giving/give N days' (written) notice.
#: The period IS the notice deadline — the same "give notice"
#: duty as the effectiveness form below (docs/m3/14 §6.2:
#: m3b-nda-01-r13, m3b-supply-01-r12 state the termination
#: notice as "giving 30 days' written notice" in one clause).
_DEADLINE_NOTICE_PERIOD_RE = re.compile(
    r"\b(?:giving|give|gives|given)\s+"
    + _NUMBER_TOKEN
    + r"\s*(days?|months?)['\u2019]?\s+(?:written\s+)?notice\b",
    re.IGNORECASE,
)

#: Effectiveness form: a notice ... effective / takes effect /
#: becomes effective N days after it is sent. The effectiveness
#: period IS the notice period for that notice (docs/m3/14
#: §6.2: m3b-nda-01-c16 "shall be effective 14 days after it is
#: sent", fresh m3b-r1-nda-01-c16 "takes effect 14 days after it
#: is sent").
_DEADLINE_EFFECTIVE_RE = re.compile(
    r"\bnotice\b[^.;]{0,120}?\b(?:shall be effective|is effective|"
    r"will be effective|takes effect|becomes effective|become effective)\b"
    r"[^.;]{0,40}?" + _NUMBER_TOKEN + r"\s*(days?|hours?|months?)['\u2019]?\s+after it is sent\b",
    re.IGNORECASE,
)

#: Notice-within form: a notice (of breach, of termination) ...
#: shall be given in writing within N days. The duty is the
#: notification the notice carries, so the key is "notify"
#: (docs/m3/14 §6.2: m3b-franchise-01-c18 "A notice of breach
#: ... shall be given in writing within 30 days" against c07
#: "shall notify the Party in breach within 14 days").
_DEADLINE_NOTICE_WITHIN_RE = re.compile(
    r"\bnotice\b[^.;]{0,60}?\bwithin\s+" + _NUMBER_TOKEN + r"\s*(days?|hours?|months?)['\u2019]?\b",
    re.IGNORECASE,
)

#: A deadline shaped as a renewal opt-out is a different duty
#: from a termination/breach notice deadline and must not pair
#: with one (docs/m3/14 §6.2). Checked in a +/-120-char window
#: around the match.
_OPT_OUT_DEADLINE_PHRASES = (
    "does not wish to renew",
    "not wish to renew",
    "opt out",
    "does not want to renew",
    "not to renew",
    "non-renewal",
    "before the renewal date",
)


def _deadline_unit_days(number: float, unit: str) -> float:
    """A deadline number in its unit, as days: hours count as
    N/24 and months as N*30, so "within 72 hours" and "within
    48 hours" are the same duty with different numbers
    (docs/m3/14 §6.2)."""
    if unit.startswith("hour"):
        return number / 24.0
    if unit.startswith("month"):
        return number * 30.0
    return number


def _deadlines_in(text: str) -> list[tuple[str, float, str]]:
    """(duty key, days, form) for every deadline shape in
    ``text``: the "within" form, the notice-period form ("giving
    N days' written notice"), the effectiveness form ("shall be
    effective N days after it is sent"), and the notice-within
    form ("a notice ... shall be given ... within N days"). The
    duty key is the verb alone — notify, give notice, ... — and
    keys stay distinct (a notify deadline never pairs with a
    give-notice deadline). The form matters for "give notice":
    two notice-period forms are different duties when their
    termination triggers differ (fresh m3b-r1-franchise-01-c08
    "at any time ... 90 days" vs c10 "for late delivery ... 30
    days" is NOT an LP-01 pair in gold), while a notice-period
    form against an effectiveness form is the same notice
    measured two ways (m3b-nda-01-r13). A deadline shaped as a
    renewal opt-out is a different duty and is excluded."""
    lowered = _norm(text)
    found: list[tuple[str, float, str]] = []

    def _is_opt_out(start: int, end: int) -> bool:
        window = lowered[max(0, start - 120) : end + 120]
        return any(phrase in window for phrase in _OPT_OUT_DEADLINE_PHRASES)

    for match in _DEADLINE_WITHIN_RE.finditer(lowered):
        value = _parse_number_token(match.group(2))
        if value is None or _is_opt_out(match.start(), match.end()):
            continue
        found.append(
            (match.group(1).lower(), _deadline_unit_days(value, match.group(3).lower()), "within")
        )

    for match in _DEADLINE_NOTICE_PERIOD_RE.finditer(lowered):
        value = _parse_number_token(match.group(1))
        if value is None or _is_opt_out(match.start(), match.end()):
            continue
        found.append(("give notice", _deadline_unit_days(value, match.group(2).lower()), "period"))

    for match in _DEADLINE_EFFECTIVE_RE.finditer(lowered):
        value = _parse_number_token(match.group(1))
        if value is None or _is_opt_out(match.start(), match.end()):
            continue
        found.append(
            ("give notice", _deadline_unit_days(value, match.group(2).lower()), "effective")
        )

    for match in _DEADLINE_NOTICE_WITHIN_RE.finditer(lowered):
        value = _parse_number_token(match.group(1))
        if value is None or _is_opt_out(match.start(), match.end()):
            continue
        found.append(
            ("notify", _deadline_unit_days(value, match.group(2).lower()), "notice-within")
        )

    return found


def _deadline_pair_forms(form_a: str, form_b: str) -> bool:
    """Whether two deadline forms may pair as the same duty.
    Every form pairs with every other form — except that two
    "give notice" deadlines pair only when one is a notice-period
    form and the other an effectiveness form: two notice-period
    forms with different triggers are different duties (fresh
    m3b-r1-franchise-01-c08/c10, 90 vs 30 days), while a period
    against an effectiveness form is the same notice measured
    two ways (m3b-nda-01-r13)."""
    if form_a == "period" and form_b == "period":
        return False
    if form_a == "effective" and form_b == "effective":
        return False
    return True


def _rule_limitation_period_01(ctx: _Ctx) -> Outcome:
    """Label-agnostic cross-clause deadline comparison (design
    §2.10): any clause type may carry the deadline pattern. This
    rule is DEFINED to fire on inconsistency, so A-04 never
    applies to it (design §5.1). It has no single primary clause.
    A deadline-bearing clause that is excluded (X-01–X-09) records
    its own A-01 abstention — this is the rule through which X-01
    is observable, since the type-filtered rules never read an
    ``other`` clause at all. When no inconsistent pair exists but
    at least one readable deadline was considered, one A-02
    abstention (clause_id None) is recorded; with no deadlines at
    all there is no outcome to record."""
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    by_verb: dict[str, list[tuple[Any, float, str]]] = {}
    for clause in ctx.clauses:
        exclusion = _exclusion_reason(clause, ctx, "limitation_period")
        deadlines = _deadlines_in(_operative_text(clause))
        if exclusion is not None:
            if deadlines:
                abstentions.append(
                    _abstain("m3b-limitation_period-01", "limitation_period", clause, exclusion)
                )
            continue
        for verb, days, form in deadlines:
            by_verb.setdefault(verb, []).append((clause, days, form))
    for verb in sorted(by_verb):
        entries = by_verb[verb]
        # An effectiveness period that agrees with a stated
        # notice period is explained by that route and is not an
        # inconsistency against any period form (fresh
        # m3b-r1-franchise-01: effective 30 agrees with the
        # 30-day notice period, so it does not pair with the
        # 90-day one). An effectiveness period that agrees with
        # NO stated period pairs with the first period form
        # (m3b-nda-01-r13: effective 14 against period 30).
        period_values = {days for _clause, days, form in entries if form == "period"}
        first: tuple[Any, float, str] | None = None
        second: tuple[Any, float, str] | None = None
        for clause, days, form in entries:
            if first is None:
                first = (clause, days, form)
                continue
            if days == first[1] or not _deadline_pair_forms(first[2], form):
                continue
            if first[2] == "effective" and first[1] in period_values:
                continue
            if form == "effective" and days in period_values:
                continue
            second = (clause, days, form)
            break
        if first is not None and second is not None:
            clause_a, days_a, _form_a = first
            clause_b, days_b, _form_b = second
            candidate = _make_candidate(
                "m3b-limitation_period-01",
                "limitation_period",
                "high",
                "notice deadlines appear inconsistent",
                f"state the same {verb} duty within {days_a:g} days in one span "
                f"and within {days_b:g} days in another",
                "Two spans state the same deadline duty with different numbers of days.",
                "same deadline duty with two different numbers",
                [ctx.evidence(clause_a), ctx.evidence(clause_b)],
                clause_a,
            )
            if candidate is not None:
                candidates.append(candidate)
    if not candidates and by_verb:
        abstentions.append(_abstain("m3b-limitation_period-01", "limitation_period", None, "A-02"))
    return candidates, abstentions


#: Deemed-receipt form (docs/m3/14 §6.2, fresh
#: m3b-r1-supply-01-r13): "counts as received 30 days after
#: posting" is the same deemed-receipt shape as "after sending".
_DEEMED_RE = re.compile(
    _NUMBER_TOKEN + r"\s*(days?|months?)['\u2019]?\b[^.;]{0,60}?"
    r"\b(?:after sending|after delivery|after posting|deemed received|deemed to be received)\b",
    re.IGNORECASE,
)


def _deemed_days(text: str) -> float | None:
    match = _DEEMED_RE.search(text)
    if match is None:
        return None
    value = _parse_number_token(match.group(1))
    if value is None:
        return None
    return value if match.group(2).lower().startswith("day") else value * 30.0


def _rule_limitation_period_02(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("termination"):
        reason = _exclusion_reason(clause, ctx, "limitation_period")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-limitation_period-02", "limitation_period", clause, reason)
            )
            continue
        body = _operative_text(clause)
        notice_days = _notice_period_days(body)
        if notice_days is None:
            abstentions.append(
                _abstain("m3b-limitation_period-02", "limitation_period", clause, "A-02")
            )
            continue
        partner = None
        deemed: float | None = None
        for other in ctx.of_type("notices"):
            if _exclusion_reason(other, ctx, "limitation_period") is not None:
                continue
            value = _deemed_days(_operative_text(other))
            if value is not None:
                partner = other
                deemed = value
                break
        if partner is None or deemed is None:
            abstentions.append(
                _abstain("m3b-limitation_period-02", "limitation_period", clause, "A-02")
            )
            continue
        if deemed > notice_days:
            candidate = _make_candidate(
                "m3b-limitation_period-02",
                "limitation_period",
                "medium",
                "termination notice timing appears inconsistent with deemed receipt",
                f"state a termination notice period of {notice_days:g} days while the "
                f"notices clause deems receipt after {deemed:g} days",
                "The deemed-received period is longer than the termination "
                "notice period, so a notice sent in time could take effect "
                "after its own deadline.",
                "deemed-received period longer than the termination notice period",
                [ctx.evidence(clause), ctx.evidence(partner)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(
                _abstain("m3b-limitation_period-02", "limitation_period", clause, "A-02")
            )
    return candidates, abstentions


_ADDRESS_RE = re.compile(
    r"\b\d+\s+[A-Z][A-Za-z]+\s+(?:street|road|avenue|lane|drive|square)\b",
    re.IGNORECASE,
)


def _rule_limitation_period_03(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("notices"):
        reason = _exclusion_reason(clause, ctx, "limitation_period")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-limitation_period-03", "limitation_period", clause, reason)
            )
            continue
        body = _operative_text(clause)
        has_method = _ADDRESS_RE.search(body) is not None or _has(
            body,
            "email",
            "post",
            "hand delivery",
            "delivered by hand",
            "registered post",
            "address",
        )
        if not has_method:
            candidate = _make_candidate(
                "m3b-limitation_period-03",
                "limitation_period",
                "low",
                "notice method appears unstated",
                "state a notices clause with no address or method pattern",
                "The clause states no destination or method (no postal "
                "address, email, post, or hand delivery).",
                "notices clause with no address or method",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(
                _abstain("m3b-limitation_period-03", "limitation_period", clause, "A-02")
            )
    return candidates, abstentions


_RESTRICTION_PHRASES = (
    "without consent",
    "may not assign",
    "only with consent",
    "requires consent",
    "shall not assign",
    "must not assign",
    "may not transfer",
)
_COC_PHRASES = ("change of control", "change in control", "ownership changes", "taken over")

#: Prohibition markers that gate a non-adjacent "consent"
#: mention (docs/m3/14 §6.1: "without the other Party's written
#: consent" is a restriction when the sentence prohibits the
#: assignment — "Neither Party may assign ..."). Bare "without"
#: is NOT a marker: "may do so without the consent" is a
#: permission, and "without asking ... for consent" likewise.
_COC_PROHIBITION_MARKERS = (
    "neither",
    "may not",
    "shall not",
    "must not",
    "not assign",
    "not transfer",
    "no right to assign",
    "no right to transfer",
    "cannot assign",
    "no party may",
)

#: Targets that make an assignment group-only.
_COC_GROUP_TARGETS = (
    "company in the same group",
    "group company",
    "affiliate",
    "subsidiary",
)

#: Assignees that make an assignment general, not group-only.
_COC_GENERAL_ASSIGNEES = (
    "any other person",
    "any person",
    "anyone",
    "any third party",
)


def _has_assignment_restriction(text: str) -> bool:
    """True when ``text`` restricts assignment (design §2.11
    rule -01: the clause states a restriction on assignment).
    Beyond the adjacent phrases in :data:`_RESTRICTION_PHRASES`:
    (a) a sentence that mentions "consent" with a prohibition
    marker before it ("Neither Party may assign ... without the
    other Party's written consent"); (b) "only ... with ...
    consent" / "requires ... consent" with intervening words;
    (c) a group-only assignment — some sentence assigns to a
    group target and no sentence permits a general assignee
    ("may assign ... to a company in the same group",
    m3b-franchise-01-c17). A permission to assign "without the
    consent" with no prohibition marker is NOT a restriction."""
    lowered = _norm(text)
    if _has(lowered, *_RESTRICTION_PHRASES):
        return True
    sentences = re.split(r"[.;]", lowered)
    for sentence in sentences:
        consent_at = sentence.find("consent")
        if consent_at < 0:
            continue
        before = sentence[:consent_at]
        if any(
            re.search(r"\b" + re.escape(marker) + r"\b", before)
            for marker in _COC_PROHIBITION_MARKERS
        ):
            return True
        if re.search(r"\bonly\b", before) and re.search(r"\bwith\b", before):
            return True
        if re.search(r"\brequires?\b", before) or re.search(r"\brequired\b", before):
            return True
    general = any(
        ("assign" in sentence or "transfer" in sentence)
        and any(assignee in sentence for assignee in _COC_GENERAL_ASSIGNEES)
        for sentence in sentences
    )
    if not general:
        for sentence in sentences:
            if ("assign" in sentence or "transfer" in sentence) and any(
                target in sentence for target in _COC_GROUP_TARGETS
            ):
                return True
    return False


#: Notice-duty verbs for m3b-change_of_control-03: notify, give
#: (written) notice, inform, tell(s). "Tells" is the corpora's
#: wording ("if it tells the Provider at least 30 days before").
_NOTICE_DUTY_RES = (
    re.compile(r"\bnotif(?:y|ies|ied)\b", re.IGNORECASE),
    re.compile(r"\bgiv(?:e|es|ing)\b[^.;]{0,40}?\bnotice\b", re.IGNORECASE),
    re.compile(r"\binform\w*\b", re.IGNORECASE),
    re.compile(r"\btell\w*\b", re.IGNORECASE),
)

#: Markers that negate a notice duty in the same sentence
#: immediately before the verb ("need not tell", "no duty to
#: notify" state NO duty).
_NOTICE_NEGATIONS = (
    "need not",
    "does not need to",
    "do not need to",
    "not required to",
    "is not required to",
    "no duty to",
    "no obligation to",
    "without",
    "needn't",
    "shall not",
    "must not",
    "may not",
    "not obliged to",
)


def _has_notice_duty(text: str) -> bool:
    """True when ``text`` states a duty to notify/inform/tell
    the other party — an un-negated notice-duty verb. A negated
    verb ("need not tell the Supplier") is not a duty."""
    lowered = _norm(text)
    for pattern in _NOTICE_DUTY_RES:
        for match in pattern.finditer(lowered):
            before = lowered[max(0, match.start() - 40) : match.start()]
            before = before.split(".")[-1].split(";")[-1]
            if not any(negation in before for negation in _NOTICE_NEGATIONS):
                return True
    return False


def _rule_change_of_control_01(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("assignment"):
        reason = _exclusion_reason(clause, ctx, "change_of_control")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-change_of_control-01", "change_of_control", clause, reason)
            )
            continue
        body = _operative_text(clause)
        if not _has_assignment_restriction(body) and not _has(body, *_COC_PHRASES):
            candidate = _make_candidate(
                "m3b-change_of_control-01",
                "change_of_control",
                "high",
                "assignment appears unrestricted",
                "state no assignment restriction and no change-of-control pattern",
                "The clause states no restriction on assignment (no "
                "consent requirement) and no change-of-control pattern.",
                "assignment with no restriction and no change-of-control pattern",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(
                _abstain("m3b-change_of_control-01", "change_of_control", clause, "A-02")
            )
    return candidates, abstentions


def _rule_change_of_control_02(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("assignment"):
        reason = _exclusion_reason(clause, ctx, "change_of_control")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-change_of_control-02", "change_of_control", clause, reason)
            )
            continue
        body = _operative_text(clause)
        if not _has(body, *_COC_PHRASES):
            abstentions.append(
                _abstain("m3b-change_of_control-02", "change_of_control", clause, "A-02")
            )
            continue
        exit_in_span = _has(body, "may end", "may terminate") and (
            _notice_period_days(body) is not None or _has(body, "days")
        )
        checked_termination = None
        exit_in_termination = False
        for other in ctx.of_type("termination"):
            if _exclusion_reason(other, ctx, "change_of_control") is not None:
                continue
            checked_termination = other
            if _has(_operative_text(other), "may end", "may terminate"):
                exit_in_termination = True
                break
        if exit_in_span or exit_in_termination:
            abstentions.append(
                _abstain("m3b-change_of_control-02", "change_of_control", clause, "A-02")
            )
            continue
        evidence = [ctx.evidence(clause)]
        if checked_termination is not None:
            evidence.append(ctx.evidence(checked_termination))
        candidate = _make_candidate(
            "m3b-change_of_control-02",
            "change_of_control",
            "medium",
            "change of control appears to state no exit right",
            "state a change-of-control pattern with no exit-right pattern for the other party",
            "The clause names a change of control and neither it nor "
            "a termination clause in the version states an exit right "
            "for the other party.",
            "change of control with no exit right for the other party",
            evidence,
            clause,
        )
        if candidate is not None:
            candidates.append(candidate)
    return candidates, abstentions


def _rule_change_of_control_03(ctx: _Ctx) -> Outcome:
    candidates: list[RuleCandidate] = []
    abstentions: list[RuleAbstention] = []
    for clause in ctx.of_type("assignment"):
        reason = _exclusion_reason(clause, ctx, "change_of_control")
        if reason is not None:
            abstentions.append(
                _abstain("m3b-change_of_control-03", "change_of_control", clause, reason)
            )
            continue
        body = _operative_text(clause)
        if not _has(body, "except", "other than"):
            abstentions.append(
                _abstain("m3b-change_of_control-03", "change_of_control", clause, "A-02")
            )
            continue
        if not _has(
            body,
            "group company",
            "company in the same group",
            "in the same group",
            "affiliate",
            "subsidiary",
            "buyer",
            "purchaser",
            "successor",
        ):
            abstentions.append(
                _abstain("m3b-change_of_control-03", "change_of_control", clause, "A-02")
            )
            continue
        if not _has_notice_duty(body):
            candidate = _make_candidate(
                "m3b-change_of_control-03",
                "change_of_control",
                "low",
                "assignment exception appears to state no notice duty",
                "state a consent exception for group-company or buyer assignment "
                "with no notice duty to the other party",
                "The clause permits assignment to a group company or "
                "buyer by exception and states no duty to notify the "
                "other party.",
                "consent exception with no notice duty",
                [ctx.evidence(clause)],
                clause,
            )
            if candidate is not None:
                candidates.append(candidate)
        else:
            abstentions.append(
                _abstain("m3b-change_of_control-03", "change_of_control", clause, "A-02")
            )
    return candidates, abstentions


# ---------------------------------------------------------------------------
# Registry ↔ implementation correspondence (the registry test asserts
# this mapping is complete: every active rule id maps to exactly one
# function, and no function exists for a dormant rule).
# ---------------------------------------------------------------------------

_RULE_FUNCTIONS: dict[str, Any] = {
    "m3b-liability_cap-01": _rule_liability_cap_01,
    "m3b-liability_cap-02": _rule_liability_cap_02,
    "m3b-liability_cap-03": _rule_liability_cap_03,
    "m3b-liability_cap-04": _rule_liability_cap_04,
    "m3b-indemnity_scope-01": _rule_indemnity_scope_01,
    "m3b-indemnity_scope-02": _rule_indemnity_scope_02,
    "m3b-indemnity_scope-03": _rule_indemnity_scope_03,
    "m3b-termination_rights-01": _rule_termination_rights_01,
    "m3b-termination_rights-02": _rule_termination_rights_02,
    "m3b-termination_rights-03": _rule_termination_rights_03,
    "m3b-termination_rights-04": _rule_termination_rights_04,
    "m3b-auto_renewal-01": _rule_auto_renewal_01,
    "m3b-auto_renewal-02": _rule_auto_renewal_02,
    "m3b-auto_renewal-03": _rule_auto_renewal_03,
    "m3b-payment_terms-01": _rule_payment_terms_01,
    "m3b-payment_terms-02": _rule_payment_terms_02,
    "m3b-payment_terms-03": _rule_payment_terms_03,
    "m3b-payment_terms-04": _rule_payment_terms_04,
    "m3b-confidentiality_survival-01": _rule_confidentiality_survival_01,
    "m3b-confidentiality_survival-02": _rule_confidentiality_survival_02,
    "m3b-confidentiality_survival-03": _rule_confidentiality_survival_03,
    "m3b-ip_ownership-01": _rule_ip_ownership_01,
    "m3b-ip_ownership-02": _rule_ip_ownership_02,
    "m3b-ip_ownership-03": _rule_ip_ownership_03,
    "m3b-governing_law-02": _rule_governing_law_02,
    "m3b-governing_law-03": _rule_governing_law_03,
    "m3b-limitation_period-01": _rule_limitation_period_01,
    "m3b-limitation_period-02": _rule_limitation_period_02,
    "m3b-limitation_period-03": _rule_limitation_period_03,
    "m3b-change_of_control-01": _rule_change_of_control_01,
    "m3b-change_of_control-02": _rule_change_of_control_02,
    "m3b-change_of_control-03": _rule_change_of_control_03,
}

#: Frozen ``m3b-rules-3`` dispatch map (D-11): identical to
#: :data:`_RULE_FUNCTIONS` except CS-01, which points at the
#: frozen v3 implementation. Every other rule function is shared
#: between the versions because the e4f3b45 diff proves the v3→v4
#: change touched no other rule; the map is built once, at import,
#: and never mutated at run time — dispatch selects a map, it
#: never rewrites one.
_RULE_FUNCTIONS_V3 = {
    **_RULE_FUNCTIONS,
    "m3b-confidentiality_survival-01": _rule_confidentiality_survival_01_v3,
}


def evaluate_rules(
    clauses: Iterable[Any],
    pages: Iterable[Any],
    *,
    document_version_id: UUID,
    classifier_version: str,
    rule_set_version: str = RULE_SET_VERSION,
    taxonomy_version: str = TAXONOMY_VERSION,
    rubric_version: str = RUBRIC_VERSION,
) -> RuleEvaluation:
    """Evaluate every active rule over one document version's
    clause rows, under the selected rule-set version (D-11).

    ``rule_set_version`` selects the frozen implementation that
    executes: ``"m3b-rules-4"`` (the default, active version) or
    ``"m3b-rules-3"`` (the frozen pre-F-17 CS-01). The returned
    :class:`RuleEvaluation` records the dispatched version in
    ``rule_set_version``. An unknown version fails closed
    (ValueError) — it never silently runs another version's rules.

    Fail-closed validation (design §3.1 P-02/P-05, §5.1 A-07):

    - ``pages`` empty → ValueError: extraction quality (X-09)
      cannot be evaluated without page rows; the gate treats this
      as a run failure, not a silent abstention.
    - ``document_version_id`` not a UUID, or ``classifier_version``
      empty / not a known classifier version → ValueError.
    - ``rule_set_version`` not in ``KNOWN_RULE_SET_VERSIONS`` →
      ValueError.
    - ``taxonomy_version`` / ``rubric_version`` differing from
      this module's constants → ValueError (A-07).

    The run-level preconditions P-01–P-07 (segmented version,
    recorded classifier version, immutability, frozen rule set,
    tenant authorisation, D-10 gate) are the persistence gate's
    job, not the engine's — the engine only sees the clause and
    page rows it is given. An empty ``clauses`` list yields an
    empty evaluation (no candidates, no abstentions); refusing an
    unsegmented version is P-01, enforced by the gate.

    Deterministic: same clauses + pages + versions →
    byte-identical output (``repr``-comparable). Candidates sort
    by (rule_id, evidence ordinals); abstentions by (rule_id,
    clause ordinal, reason).
    """
    if not isinstance(document_version_id, UUID):
        raise ValueError("document_version_id must be a UUID")
    if not isinstance(classifier_version, str) or not classifier_version:
        raise ValueError("classifier_version must be a non-empty string")
    if classifier_version not in KNOWN_CLASSIFIER_VERSIONS:
        raise ValueError(f"unknown classifier version: {classifier_version!r}")
    if rule_set_version not in KNOWN_RULE_SET_VERSIONS:
        raise ValueError(f"unknown rule set version: {rule_set_version!r}")
    if taxonomy_version != TAXONOMY_VERSION:
        raise ValueError(
            f"taxonomy version mismatch: run {taxonomy_version!r} != "
            f"rules {TAXONOMY_VERSION!r} (A-07)"
        )
    if rubric_version != RUBRIC_VERSION:
        raise ValueError(
            f"rubric version mismatch: run {rubric_version!r} != rules {RUBRIC_VERSION!r} (A-07)"
        )
    clause_list = list(clauses)
    page_list = list(pages)
    if not page_list:
        raise ValueError("pages must not be empty (X-09 cannot be evaluated)")

    # D-11 dispatch: select the frozen per-version function map.
    # The maps are built once at import and never mutated; the
    # v3 map differs from the v4 map in exactly one entry (CS-01).
    rule_functions = (
        _RULE_FUNCTIONS_V3 if rule_set_version == RULE_SET_VERSION_V3 else _RULE_FUNCTIONS
    )
    ctx = _Ctx(clause_list, page_list)
    all_candidates: list[RuleCandidate] = []
    all_abstentions: list[RuleAbstention] = []
    for definition in RULE_REGISTRY:
        if definition.status != "active":
            continue
        func = rule_functions[definition.rule_id]
        candidates, abstentions = func(ctx)
        all_candidates.extend(candidates)
        all_abstentions.extend(abstentions)

    def candidate_key(candidate: RuleCandidate) -> tuple[Any, ...]:
        ordinals = tuple(ctx.ordinal_by_id.get(span.clause_id, 0) for span in candidate.evidence)
        return (candidate.rule_id, ordinals, candidate.title)

    def abstention_key(abstention: RuleAbstention) -> tuple[Any, ...]:
        ordinal = (
            ctx.ordinal_by_id.get(abstention.clause_id, -1)
            if abstention.clause_id is not None
            else -1
        )
        return (abstention.rule_id, ordinal, abstention.reason)

    # Deduplicate identical outcomes (a pair rule anchored twice
    # must not double-count), then sort deterministically.
    seen_candidates: set[tuple[str, tuple[UUID, ...]]] = set()
    unique_candidates: list[RuleCandidate] = []
    for candidate in all_candidates:
        key = (candidate.rule_id, tuple(span.clause_id for span in candidate.evidence))
        if key not in seen_candidates:
            seen_candidates.add(key)
            unique_candidates.append(candidate)
    seen_abstentions: set[tuple[str, UUID | None, str]] = set()
    unique_abstentions: list[RuleAbstention] = []
    for abstention in all_abstentions:
        ab_key = (abstention.rule_id, abstention.clause_id, abstention.reason)
        if ab_key not in seen_abstentions:
            seen_abstentions.add(ab_key)
            unique_abstentions.append(abstention)

    return RuleEvaluation(
        candidates=tuple(sorted(unique_candidates, key=candidate_key)),
        abstentions=tuple(sorted(unique_abstentions, key=abstention_key)),
        rule_set_version=rule_set_version,
    )

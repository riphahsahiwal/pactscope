"""Deterministic clause segmentation + keyword classification (M2-A,
docs/m2/01, docs/m2/02, docs/m2/03).

PURE functions: no I/O, no database, no network, no model. Standard
library only (``re``). The input is the page rows of one document
version; the output is a list of clauses with exact character spans
into the version-level concatenated text (docs/m2/01 §1).

Offset coordinate system (the single source of truth, shared with
span verification): the version-level concatenated text is the
``document_pages`` rows joined in page order with a SINGLE ``"\\n"``
separator between pages (``join_pages``). A DOCX has one page row, so
its offsets live in that single flowing text — no pagination is
invented for DOCX. Every clause satisfies
``text_content == concatenated_text[start_char:end_char]`` exactly,
with ``start_page``/``end_page`` naming the pages that hold the first
and last characters of the span.

Segmentation rules (docs/m1/06 §2.4, docs/m2/02 §3, as implemented):

- A clause boundary is a structural fact: a numbered heading
  (``1.``, ``1.1``, ``1.1(a)``, ``Clause 5`` …), a lettered
  sub-clause marker (``(a)`` …), or an ALL-CAPS unnumbered heading.
  Never a fixed word window.
- A bare section heading (``1. DEFINITIONS``) is NOT a clause by
  itself: it attaches to the first sub-clause under it, which starts
  at the heading line (docs/m2/02 §3.3). The sub-clause keeps its own
  number (``1.1``); the section heading becomes its ``heading``.
  A heading with no body and no sub-clause under it is not a clause
  at all (docs/m2/02 §3.4) and is dropped.
- Titles, party lines, and recital paragraphs before the first
  boundary are NOT clauses (docs/m2/02 §3.2) and are dropped. A
  document with no boundaries at all is one clause covering the
  whole text.
- Numbering and hierarchy are preserved, never re-numbered; nested
  sub-clauses keep their ``parent_clause_id`` via ``parent_ordinal``.
  (A sub-clause under an attached section heading has no parent row
  — the heading is not a clause — so its parent is NULL.)
- Tables are the containing clause's content: extraction already
  flattens tables into the page text, so no table-aware splitting
  happens here.
- A trailing signature block (``Signed for …``) is not a clause
  (docs/m2/02 §3.2): the final clause ends before it.
- Ambiguous boundaries are NOT split. A line that looks like a
  heading but fails the strict heading test (bare number, lowercase
  continuation, heading text over the length cap) stays body text.
  A top-level number that repeats an already-seen top-level number
  is treated as ambiguous too: the region is kept whole as ONE
  clause with low confidence and type ``other``. Uncertainty is
  expressed through low ``classification_confidence`` — there is no
  second catch-all label (docs/m2/01 §4). A wrapped continuation
  line that merely starts with a digit (``2 and the insurance …``)
  is NOT a failed split attempt: the weak-boundary rule only fires
  on a number followed by ``.`` or ``)`` (or a bare number line).
- A numbered line whose remainder begins with a quoted defined term
  (``1.1 "Confidential Information" means …``) IS a boundary; the
  quoted term is body text, not a heading, so it cannot steer
  classification on its own.

Classification is deterministic keyword matching only (no TF-IDF,
no embeddings, no LLM — those are later milestones). The label set
is the doc 06 v0.1 / taxonomy v0.2 set: 20 content types plus
``other``. ``classifier_version`` is ``"m2a-rules-2"`` (v2: heading
attachment, preamble/signature handling, re-weighted scoring with
phrase weight and heading tie-break, parent/section label
inheritance).

M2-C adds ``"m2c-rules-1"`` (docs/m2/01 §14, docs/m2/08 §2):
lettered section numbering (``A.`` / ``a.`` / ``A.1`` /
``A.1(a)``), title-case unnumbered headings, section headings
with their own operative body text (the section-body clause),
long single-line DOCX sub-clauses, parent-first label
inheritance, and the keyword fixes the DEV / M2-B evidence
required (``pay=``, ``interest=``, ``carry out``, ``availab``,
``belong``, ``publish``, ``employ``, ``delivered by hand``;
``provide`` no longer matches ``Provider`` or the ``provided``
conjunction). ``segment_document`` takes a ``classifier_version``
parameter: the default is the FROZEN ``"m2a-rules-2"`` so every
existing evaluation harness keeps measuring the frozen baseline
unchanged; the production service passed ``"m2c-rules-1"``
explicitly (``ACTIVE_CLASSIFIER_VERSION`` at the time). The old rule set is
never edited — new behaviour is branched on the version, and the
baseline reproduction is pinned by test.

M3-B-R2 adds ``"m2c-rules-2"`` (docs/m3/20): the classifier-side
fix for the R1 failed gate (force-majeure clauses landing in
``termination``, renewal in ``term``, notices in ``delivery``,
delivery in ``payment``, ip in ``delivery``/``other`` — all
scoring contests lost on attested phrasing, docs/m3/18 §4). New
in v2, branched on the version exactly as v1 was from the frozen
rules: attested form-variant keywords (``ends this agreement``,
``event goes on``/``event lasts``, ``notify``, ``owns``,
``extend``, ``data breach``, ``raise any claim``,
``give access``, ``ownership change``); subject tests that apply
the taxonomy's operative-effect test (docs/m2/02 §3.1 step 2,
§4.1) after keyword scoring — an event-list + relief pattern
beats an exit sentence, an automatic-renewal pattern beats a
term tie unless the span's subject is the initial term, a
notice-method pattern beats a delivery topic word, an ownership
statement beats a delivery topic noun, a negated exit right
keeps a change-of-control clause in ``assignment``, and
``carry out`` + a duty is a breach trigger, not delivery;
heading-once scoring (a genuine title heading, per
``risk_text.operative_text``, scores once, not twice); ties and
close contests cap confidence at medium and record the rival in
``SegmentedClause.secondary_candidate`` (in-memory only — there
is no such column on ``clauses``, so X-03 still cannot fire on
a persisted row; docs/m3/20 §4); and a wrapped date line
(``14 January 2031.``) is body text, not a section heading
(docs/m3/20 §3). ``m2c-rules-1`` stays preserved and runnable.

M3-C adds ``"m2c-rules-3"`` (docs/m3/28): the segmentation rules
are ``m2c-rules-2`` unchanged — the fix is upstream, in
extraction (``extraction._layout_paragraph_breaks`` inserts a
blank line at layout-detected paragraph breaks, so the v2
paragraph expansion operates on PDFs exactly as on DOCX), plus
two segmenter-side additions branched on the version: a
page-boundary guard in the paragraph expansion (a blank line
that is only the ``join_pages`` artefact never splits a region —
audit F4), and per-clause uncertainty flags
(``SegmentedClause.uncertainty_flags``, U1–U10 as defined in
docs/m3/28 §5, mirroring the workstream-D diagnostic's
definitions in ``segmentation_quality.py`` so the two agree
clause-for-clause). ``m2c-rules-2`` stays preserved and runnable.

M3-C-R1 adds ``"m2c-rules-4"`` (docs/m3/35): classification-only
corrections for the indemnity / confidentiality / liability-cap
distinction (docs/m3/32), branched on the version — an indemnity
subject test in ``_subject_override`` (an operative cover-promise
beats a topic word in the loss trigger), a secrecy-duty
requirement for the bare ``confidential`` stem (a defined-term
mention with no secrecy duty scores nothing for
confidentiality), and "hold harmless" as an indemnity phrase
keyword. Boundaries are unchanged by v4 (docs/m3/35 §5):
the same extraction input produces identical clause spans under
v3 and v4. ``m2c-rules-3`` stays preserved and runnable.

M3-C-R2 adds ``"m2c-rules-5"`` (docs/m3/37): classification-only
correction of the v4 secrecy-duty gate's miss (docs/m3/33) — the
gate's duty list did not contain the fresh corpus's two dominant
duty phrasings ("hold … in confidence", "treat [long noun phrase]
as confidential"), so it stripped the only confidentiality
evidence from 20/24 DEV confidentiality-gold clauses and the
clauses fell to ``other`` or to a single stray keyword
(``term``/``force_majeure``/``delivery``/``notices``). v5 widens
the duty regex to the attested phrasings (``_SECRECY_DUTY_RE_V5``)
with windows grounded in the attested gap distribution, and keeps
the v4 indemnity subject test + position guards intact (the
subject test's duty guard now reads the v5 regex). The gate
fallback decision (docs/m3/37 §2.5) and the deliberately-not-
changed list (docs/m3/37 §8) are recorded there. Boundaries are
unchanged by v5 (docs/m3/37 §4): the same extraction input
produces identical clause spans under v4 and v5.
``m2c-rules-4`` stays preserved and runnable.

M3-C-R3 adds ``"m2c-rules-6"`` (docs/m3/38, docs/m3/40):
classification-only correction of the token-less prohibition
defect (docs/m3/38 §1) — a confidentiality clause that states
its duty purely as a prohibition ("must not use or disclose …,
and must prohibit any unauthorised use or disclosure … by its
staff") carries no ``confidential`` stem, so the v5 gate has
nothing to restore and the clause falls to a single stray
keyword (``term``) at high confidence with no rival. v6 awards
confidentiality +2 (body-phrase weight) when a clause matches
BOTH a direct prohibition (v5 duty alternative 2, reused
verbatim) AND a bounded enforcement duty (``prohibit|prevent|
forbid`` within 40 chars of "unauthorised/unauthorized use or
disclosure" in either order), AND the confidentiality row's
matched list is empty after the v6 gate (stem-less only), AND no
data-protection keyword matched. The indemnity protection is
the subject test's ordering, not a credit block (docs/m3/40
§9, defect D-1: a blanket indemnity-verb guard would contradict
the design's own both-provisions cases H6/H7, so combined
clauses are decided by the indemnity test exactly as in v5).
A label resting solely on the credit is capped at medium and
records the runner-up as rival. Boundaries are unchanged by v6
(docs/m3/40 §4). ``m2c-rules-5`` stays preserved and runnable.

M3-C-R3 adds ``"m2c-rules-7"`` (docs/m3/41, docs/m3/42): the
coordinator decision (``~/workspace/pactscope-verify/logs/
r3-coordinator-decision-v7.md``) records v6 as the M1-only
implementation and judges v7 at the gate. v7 keeps M1 unchanged
and adds mechanism M7, a bounded paraphrase-duty credit: a
clause that states its secrecy duty in one of nine attested
paraphrase idioms — keeping information to itself, handing it
to no outsider, shielding it from being seen, using it only
and copying nothing, circulating nothing beyond staff, giving
it back and keeping no copies, treating it as private business,
not publishing it, or regarding it as confidential — with no
confidentiality keyword credit surviving the gate, gains
confidentiality +2 (body-phrase weight), capped at medium with
the runner-up as rival. Two deviations from doc 41 §3.2 as
specified, both measured on DEV and recorded in docs/m3/42 §3:
(i) every M7 arm is evaluated within a SINGLE SENTENCE, not
merely within one clause — the H13/H14 cross-sentence splits
(doc 41 §4.2) are blocked at zero DEV cost (no attested arm
match spans a sentence boundary on any DEV split); (ii) the
arm-8 secondary arm ("not publish … anywhere") is DROPPED — it
fires on the H5 IP-licence hard negative while the primary arm
("not publish or post") recovers both DEV not-publish clauses
alone. The DP guard and the D-1 variant (b) indemnity ordering
are load-bearing and unchanged from v6. Boundaries are
unchanged by v7 (docs/m3/42 §4). ``m2c-rules-6`` stays
preserved and runnable.

Scoring (docs/m2/02 §3.4 — the heading is a hint, the body is the
evidence): each keyword pattern that matches counts once per region
— heading hits weigh 1, body single-word hits weigh 1, body
multi-word phrase hits weigh 2. The winner is the highest score;
ties go to a type whose keyword matched in the heading, then to the
earliest type in taxonomy order. A sub-clause with no keyword
signal at all inherits the label of the nearest earlier clause in
the same section (its parent, or the previous sub-clause of that
section — docs/m2/02 §3.5, "a sub-clause that only elaborates the
parent keeps the parent's label"), capped at medium confidence.

Confidence is a deterministic uncertainty score, NOT a probability
(RULES.md §7):

- ``high`` — a numbered heading AND a keyword match;
- ``medium`` — a heading without a number and a keyword match, a
  keyword match with no heading, or an inherited label;
- ``low`` — no keyword match, or an ambiguous region.

Contract text is untrusted data, never instructions (AGENTS.md
rule 7): nothing in the text can trigger a tool call, a database
action, or a privileged operation — this module only reads it.
"""

import re
import statistics
from dataclasses import dataclass, replace
from typing import Any

from app.services.risk_text import operative_text

CLASSIFIER_VERSION = "m2a-rules-2"

#: The preserved M2-C version (docs/m2/01 §14). Runnable and
#: reproducible exactly as before; the production service no longer
#: passes it, but every historical evaluation re-run selects it by
#: name (docs/m3/20 §6).
CLASSIFIER_VERSION_V1 = "m2c-rules-1"

#: The preserved M3-B-R2 version (docs/m2/01 §15, docs/m3/20).
#: Runnable and reproducible exactly as before; the production
#: service no longer passes it, but every historical evaluation
#: re-run selects it by name.
CLASSIFIER_VERSION_V2 = "m2c-rules-2"

#: The preserved M3-C version (docs/m2/01 §16, docs/m3/28).
#: Runnable and reproducible exactly as before; the production
#: service no longer passes it, but every historical evaluation
#: re-run selects it by name.
CLASSIFIER_VERSION_V3 = "m2c-rules-3"

#: The preserved M3-C-R1 version (docs/m2/01 §17, docs/m3/35).
#: Runnable and reproducible exactly as before; the production
#: service no longer passes it, but every historical evaluation
#: re-run selects it by name.
CLASSIFIER_VERSION_V4 = "m2c-rules-4"

#: The preserved M3-C-R2 version (docs/m2/01 §18, docs/m3/37).
#: Runnable and reproducible exactly as before; the production
#: service no longer passes it, but every historical evaluation
#: re-run selects it by name.
CLASSIFIER_VERSION_V5 = "m2c-rules-5"

#: The preserved M3-C-R3 version (docs/m2/01 §19, docs/m3/40).
#: Runnable and reproducible exactly as before; the production
#: service no longer passes it, but every historical evaluation
#: re-run selects it by name.
CLASSIFIER_VERSION_V6 = "m2c-rules-6"

#: Production (active) classifier version (M3-C-R3, docs/m3/42).
#: The service passes this explicitly to ``segment_document``;
#: the ``segment_document`` default stays ``CLASSIFIER_VERSION``
#: (the frozen baseline) so the evaluation harnesses keep
#: measuring ``m2a-rules-2`` unchanged unless they ask for the
#: new rules by name.
ACTIVE_CLASSIFIER_VERSION = "m2c-rules-7"

KNOWN_CLASSIFIER_VERSIONS = (
    CLASSIFIER_VERSION,
    CLASSIFIER_VERSION_V1,
    CLASSIFIER_VERSION_V2,
    CLASSIFIER_VERSION_V3,
    CLASSIFIER_VERSION_V4,
    CLASSIFIER_VERSION_V5,
    CLASSIFIER_VERSION_V6,
    ACTIVE_CLASSIFIER_VERSION,
)

#: The single separator between pages in the version-level
#: concatenated text. See the module docstring / docs/m2/01 §1.
PAGE_SEPARATOR = "\n"

#: Clause types, in taxonomy order (docs/m1/06 §2.2). Ties that the
#: heading cannot break resolve to the earliest type in this order,
#: so classification is deterministic. ``other`` is last and is also
#: the zero-score label.
CLAUSE_TYPES = (
    "definitions",
    "confidentiality",
    "term",
    "termination",
    "renewal",
    "payment",
    "delivery",
    "warranties",
    "liability_cap",
    "indemnity",
    "ip",
    "governing_law",
    "dispute_resolution",
    "assignment",
    "force_majeure",
    "data_protection",
    "non_solicitation",
    "notices",
    "entire_agreement",
    "survival",
    "other",
)

CONFIDENCE_LEVELS = ("high", "medium", "low")

# ---------------------------------------------------------------------------
# Keyword rules: (clause_type, [keywords]). A keyword is a literal
# word/phrase matched case-insensitively on word boundaries in the
# heading (weight 1) and in the clause body (weight 1 for a
# single word, 2 for a multi-word phrase — the operative phrase is
# stronger evidence than a passing mention). Each pattern counts at
# most once per region. Stems are deliberate: "defin" matches
# definition(s), "terminat" matches terminate/termination,
# "indemnif" matches indemnify (the noun "indemnity" is listed
# separately — it does not contain that stem), "surviv" matches
# survive/survival. A keyword ending in "=" is a WHOLE-WORD match:
# "term=" matches "term" but not "termination"/"terminate" — the
# leading boundary alone does not prevent that, so the bare stem
# must never be used for "term". "continues for" is NOT a term
# keyword: "the event continues for more than 60 days" is a
# force-majeure sense, not a term. "service"/"services" are NOT
# delivery keywords: as a defined term they appear in nearly every
# clause of a services agreement (and double-count against the
# "service" stem), so they carry no signal.
# ---------------------------------------------------------------------------

_KEYWORD_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("definitions", ("defin", "shall mean", "means ", "defined as")),
    ("confidentiality", ("confidential", "non-disclosure", "proprietary information")),
    (
        "term",
        (
            "term=",
            "initial term",
            "starts on",
            "duration",
            "shall remain in effect",
            "commence",
        ),
    ),
    ("termination", ("terminat", "may end", "end this agreement", "end the agreement")),
    ("renewal", ("renew", "automatically renew", "auto-renew")),
    ("payment", ("payment", "invoice", "payable", "late payment", "fees")),
    (
        "delivery",
        (
            "deliver",
            "shipment",
            "supply of",
            "performance of the services",
            "provide",
        ),
    ),
    ("warranties", ("warrant", "represent and warrant")),
    (
        "liability_cap",
        (
            "limitation of liability",
            "liability shall not exceed",
            "aggregate liability",
            "liability cap",
            "liability",
        ),
    ),
    ("indemnity", ("indemnif", "indemnity")),
    ("ip", ("intellectual property", "copyright", "licence", "license", "ownership of")),
    ("governing_law", ("governing law", "jurisdiction", "laws of")),
    ("dispute_resolution", ("dispute", "arbitration", "mediation")),
    ("assignment", ("assign", "change of control")),
    ("force_majeure", ("force majeure", "act of god", "event", "event continues")),
    ("data_protection", ("personal data", "data protection", "data privacy")),
    ("non_solicitation", ("non-solicit", "non-compete", "shall not solicit")),
    ("notices", ("notice", "notices shall")),
    ("entire_agreement", ("entire agreement", "amendment")),
    ("survival", ("surviv", "continue after", "continues after")),
)


def _compile_keyword(keyword: str) -> tuple[re.Pattern[str], bool]:
    """Compile one keyword. A trailing ``=`` means whole-word match
    (``term=`` matches "term" but not "termination"/"terminate");
    otherwise the keyword is a stem matched as a prefix after a word
    boundary. Returns (pattern, is_phrase)."""
    whole_word = keyword.endswith("=")
    core = keyword[:-1] if whole_word else keyword
    pattern = r"\b" + re.escape(core).replace(r"\ ", r"\s+")
    if whole_word:
        pattern += r"\b"
    return re.compile(pattern), " " in core


# Precompiled matchers, in taxonomy order. Every pattern is anchored
# on a word boundary at its start so "delivery" does not match
# inside another word. A pattern is a phrase when its keyword
# contains a space.
_KEYWORD_PATTERNS: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...] = tuple(
    (
        clause_type,
        tuple(_compile_keyword(keyword) for keyword in keywords),
    )
    for clause_type, keywords in _KEYWORD_RULES
)

# --- m2c-rules-1 keyword changes (docs/m2/08 §2) -----------------------
# Derived from the FROZEN rules by replacing whole type entries
# only; the frozen tuple above is never edited. Evidence (DEV /
# m2b gold texts — see §2 for the per-word audit):
# - payment += "pay=" (whole word: "must pay", "pay rent" — the
#   "pay" stem would also match "payment" and double-count it)
#   and "interest=" ("bear interest", "charge interest" — the only
#   payment signal in the M2-B supply/licence late-payment clauses;
#   "paid" is deliberately NOT added: "fees paid" would flip the
#   M2-B consult liability-cap clause to payment on a tie).
# - delivery: "provide" is replaced by "provide=" + "provides" +
#   "providing". The bare stem matched two things it must not:
#   the defined party term "Provider" (in nearly every clause of
#   a services agreement — the same trap as "service"/"services",
#   docs/m2/01 §4) and the "provided that" conjunction (which
#   flipped force-majeure, indemnity and ip clauses to delivery).
#   += "carry out" (research 2.1's only delivery signal) and
#   "availab" (service-availability clauses: SaaS Service
#   Availability, support Support Hours).
# - ip += "belong" (research 2.2's only ip signal: "the Project
#   Results belong jointly to the parties") and "publish"
#   (research 5.1: "may publish the Project Results"; the
#   confidentiality clause that also contains "publish" still
#   wins on its heading + body "confidential" hits). "licence" /
#   "license" are WHOLE-WORD in v1 ("licence=" / "license="): the
#   bare stems matched "Licensed Software" — a defined term that
#   appears in nearly every clause of a licence agreement (the
#   same defined-term trap as "Provider") — and the first wrapped
#   line of a clause, which becomes its heading, double-counted
#   it, flipping the M2-B licence 4.1/4.2 delivery clauses to ip
#   (docs/m2/03 §13.5). The genuine grant word ("a licence to
#   sell", "the right to license them") still matches whole-word;
#   clauses whose only ip signal was "Licensed Software" now reach
#   ip by inheritance from their section (licence 2.2/2.2(a)).
#   += "trade mark" / "trademark" (the franchise grant clauses'
#   only ip signal; the warranties clause that also mentions trade
#   marks still wins via the "warrants that" phrase below).
# - warranties += "warrants that" (phrase, weight 2: "The
#   Manufacturer warrants that the Components will conform ..." —
#   without it the trailing "from delivery" ties warranties 1–1
#   with delivery and the taxonomy tie-break picks delivery;
#   the phrase is the operative warranties signal in every
#   DEV/m2b warranties clause).
# - delivery += "install" (licence 4.2's only delivery signal:
#   "shall install the Licensed Software ..."; "installation"
#   likewise) and "fault" (support Service Levels' only delivery
#   signal after the "provide" fix: "fix critical faults ...",
#   "every fault raised"; the definitions clause that quotes
#   "Critical Fault" still wins on its "means" hits). Caveat:
#   the "install" stem also matches US "installment"; the
#   DEV/m2b corpora spell it "instalment" (one L), so no clash
#   was observed — a US-spelled instalment clause would score
#   delivery 1, which the payment heading/body hits outweigh.
# - non_solicitation += "employ" ("may employ any researcher /
#   person" is the operative phrase of the research 4.2 and
#   consult G.1 non-solicitation clauses; the definitions and
#   confidentiality clauses that mention "employees" still win
#   on their own heading/body hits or the taxonomy tie-break).
# - notices += "delivered by hand" (phrase, weight 2: the
#   service-of-notices phrase that the "deliver" stem otherwise
#   scores for delivery — M2-B reseller 11.4).
# NOT added: "funding" (would flip research 5.1, ip, to payment;
#   research 3.2 reaches payment by inheritance from 3.1),
#   "instalment" (every DEV/m2b instalment clause also carries
#   "pay"/"interest"), "paid" (see above).
_KEYWORD_RULES_V1: tuple[tuple[str, tuple[str, ...]], ...] = tuple(
    (
        clause_type,
        {
            "payment": (
                "payment",
                "invoice",
                "payable",
                "late payment",
                "fees",
                "pay=",
                "interest=",
            ),
            "delivery": (
                "deliver",
                "shipment",
                "supply of",
                "performance of the services",
                "provide=",
                "provides",
                "providing",
                "carry out",
                "availab",
                "install",
                "fault",
            ),
            "warranties": ("warrant", "represent and warrant", "warrants that"),
            "ip": (
                "intellectual property",
                "copyright",
                "licence=",
                "license=",
                "ownership of",
                "belong",
                "publish",
                "trade mark",
                "trademark",
            ),
            "non_solicitation": ("non-solicit", "non-compete", "shall not solicit", "employ"),
            "notices": ("notice", "notices shall", "delivered by hand"),
        }.get(clause_type, keywords),
    )
    for clause_type, keywords in _KEYWORD_RULES
)

_KEYWORD_PATTERNS_V1: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...] = tuple(
    (
        clause_type,
        tuple(_compile_keyword(keyword) for keyword in keywords),
    )
    for clause_type, keywords in _KEYWORD_RULES_V1
)

# --- m2c-rules-2 keyword changes (docs/m3/20 §2) -----------------------
# Derived from the FROZEN v1 rules by replacing whole type entries
# only; the frozen and v1 tuples above are never edited. Evidence
# is the attested phrasing in the R1 DEV corpus (``m3b-r1-eval-1``
# DEV split) and the m2a–m2d DEV corpora — every addition below is
# a form variant of an existing label's vocabulary, never a new
# label and never a new word chosen from imagination:
# - force_majeure += "event goes on", "event lasts" (the R1
#   corpus's "the event goes on" / "the event lasts" never matched
#   "event continues"); "outside a party's control" /
#   "outside its control" / "outside its reasonable control" /
#   "outside the party's control" (the R1 heading, and the m2c/m2d
#   DEV "event outside its reasonable control"); "stops a party
#   from performing" / "prevents a party from performing" (the R1
#   relief sentence); "liable for the delay" / "liable for a
#   failure to perform" (the R1 "not liable for the delay" and the
#   m2c DEV "is liable for a failure to perform" — the phrase is
#   the relief, with or without "not"). Deliberately NOT added:
#   bare event-list words ("flood", "fire", "war") as standalone
#   keywords — they are evidence only inside the subject test
#   below, so a clause that merely mentions a flood does not
#   become force majeure; and "event continues for" — it overlaps
#   "event continues" and would double-count one phrase.
# - termination += "ends this agreement" (the -s form of "end this
#   agreement": R1 supply-02 c38 shape; the audit's attested-form
#   list, docs/m3/18 §5.2).
# - renewal += "extend" (R1 DEV nda-01 c06: "may agree in writing
#   to extend this agreement"). Deliberately NOT added: "renews
#   automatically" / "automatically renew" as keywords — the m2a
#   DEV gold-TERM clause dev-service-01-c14 also says "renews
#   automatically", so the phrase must go through the subject test
#   (which excludes initial-term subjects), not through keyword
#   arithmetic; and NOT "successive periods" / "further terms of"
#   — the same trap clause carries "successive 12-month periods".
# - payment += "instalment" (R1 DEV supply-01 c03: "The annual
#   fee for the produce is NZD 240,000, paid in monthly
#   instalments of NZD 20,000" — no payment keyword at all under
#   v1, so it reached ``payment`` only by inheriting its
#   (mislabelled) sibling's label; under v2 the sibling is
#   correctly ``delivery`` and the inheritance hands c03 the wrong
#   label. The v1 note claimed every instalment clause also
#   carries ``pay``/``interest`` — c03 is the counterexample. The
#   US spelling "installment" is deliberately NOT added: the
#   ``install`` stem already matches it as delivery (the v1 UK/US
#   asymmetry, docs/m2/08 §2.5); no US-spelled instalment clause
#   is attested in any DEV corpus.
# - delivery += "access to" (R1 DEV saas-01 c02: "must give the
#   Customer access to the scheduling software" — no keyword at
#   all under v1; the R1 DEV definitions clause saas-01 c01 also
#   says "access to", but "means" still outscores it there).
# - ip += "owns" (R1 "owns all rights"; m2c DEV saas-01 c05 "owns
#   the HarbourStock platform") and "right to run" (R1 DEV
#   franchise-01 c02: "gives the Franchisee the right to run a
#   burger restaurant"). Deliberately NOT added: "brand" — it
#   occurs in no DEV corpus; "ownership of" already covers the
#   noun form. "owns" is safe against the two DEV warranties
#   clauses that use it ("warrants that it owns ...") because
#   "warrant" still outscores it and the heading tie-break favours
#   warranties there.
# - notices += "notify" (R1 DEV: "must notify the other party
#   within 7 days" scored zero under v1), "raise a claim" /
#   "raise any claim" (R1 DEV supply-01 c17/c18: "must raise any
#   claim about the produce"). "notify" is safe against the m2a
#   DEV delivery clause that tells the seller about a defect
#   ("notify the Seller of any defect") because "deliver" still
#   outscores it there; the subject test below is what separates
#   a notice-method clause from a delivery topic word.
# - data_protection += "data breach" (R1 DEV franchise-01 c24;
#   m2b support-01 c06 and m2c saas-01 c03, both gold
#   data_protection — the taxonomy §2.18 exclusion keeps such a
#   notice out of ``notices``), "personal information" (R2 DEV:
#   nda-01 c18, service-01 c23, supply-01 c24, saas-01 c22,
#   franchise-01 c24, distribution-01 c20 — all gold
#   data_protection, zero other-label hits in any DEV corpus; the
#   exclusion in the notices test carries the same two phrases, so
#   the notify sentence about \"a breach of that security\" does not
#   flip such a clause to ``notices`` even when the keywords do not
#   win outright).
# - definitions += "will have the meaning" (R2 DEV service-01
#   c01, franchise-01 c01 — both gold definitions; the phrase is
#   the clause's only definitions signal besides the heading word,
#   and the heading-once strip leaves the heading word scoring
#   once, so delivery's \"supply of\" phrase outscored it 2–1).
# - confidentiality += "secret" (R2 DEV nda-01 c03: \"will keep
#   the pricing schedules … secret\" — no \"confidential\" word in
#   the clause at all. \"secret\" is confidentiality in every DEV
#   corpus: m2b 1, m2c 2, m2d 1, R1 1, R2 12, zero other-label
#   hits; the tie with \"term\" breaks for confidentiality by
#   taxonomy order).
# - assignment += "ownership change" (matches "ownership
#   changes": R1 DEV service-01 c15 / distribution-01 c26, and
#   m2d DEV construction-01 c13, all gold assignment),
#   "transfer this agreement" (R2 DEV: the transfer paragraph
#   under 16.1 in service-01 c34, supply-01 c37, franchise-01
#   c36, distribution-01 c32, saas-01 c35 — all gold assignment,
#   zero hits in m2b/m2c/R1. Bare "transfer" stays out: it is
#   payment/ip in the older corpora.)
_KEYWORD_RULES_V2: tuple[tuple[str, tuple[str, ...]], ...] = tuple(
    (
        clause_type,
        {
            "force_majeure": (
                "force majeure",
                "act of god",
                "event",
                "event continues",
                "event goes on",
                "event lasts",
                "outside a party's control",
                "outside its control",
                "outside its reasonable control",
                "outside the party's control",
                "stops a party from performing",
                "prevents a party from performing",
                "liable for the delay",
                "liable for a failure to perform",
            ),
            "termination": (
                "terminat",
                "may end",
                "end this agreement",
                "end the agreement",
                "ends this agreement",
            ),
            "renewal": ("renew", "automatically renew", "auto-renew", "extend"),
            "definitions": (
                "defin",
                "shall mean",
                "means ",
                "defined as",
                "will have the meaning",
            ),
            "confidentiality": (
                "confidential",
                "non-disclosure",
                "proprietary information",
                "secret",
            ),
            "payment": (
                "payment",
                "paying",
                "invoice",
                "payable",
                "late payment",
                "fees",
                "pay=",
                "interest=",
                "instalment",
            ),
            "delivery": (
                "deliver",
                "shipment",
                "supply of",
                "performance of the services",
                "provide=",
                "provides",
                "providing",
                "carry out",
                "availab",
                "install",
                "fault",
                "access to",
            ),
            "ip": (
                "intellectual property",
                "copyright",
                "licence=",
                "license=",
                "ownership of",
                "belong",
                "publish",
                "trade mark",
                "trademark",
                "owns",
                "right to run",
            ),
            "notices": (
                "notice",
                "notices shall",
                "delivered by hand",
                "notify",
                "raise a claim",
                "raise any claim",
            ),
            "data_protection": (
                "personal data",
                "personal information",
                "data protection",
                "data privacy",
                "data breach",
            ),
            "assignment": (
                "assign",
                "change of control",
                "ownership change",
                "transfer this agreement",
            ),
        }.get(clause_type, keywords),
    )
    for clause_type, keywords in _KEYWORD_RULES_V1
)

_KEYWORD_PATTERNS_V2: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...] = tuple(
    (
        clause_type,
        tuple(_compile_keyword(keyword) for keyword in keywords),
    )
    for clause_type, keywords in _KEYWORD_RULES_V2
)

# --- m2c-rules-4 keyword changes (docs/m3/35 §2) -----------------------
# Derived from the FROZEN v2 rules by replacing whole type entries
# only; the frozen, v1 and v2 tuples above are never edited. One
# addition, attested on DEV (m3c DEV + R2 DEV, probe
# ~/workspace/r1c-scratch/probe_attest.py):
# - indemnity += "hold harmless" (phrase, weight 2 in the body):
#   the operative phrase of the failing cover-promise clauses
#   ("shall indemnify and hold harmless ... for any and all
#   losses"). It occurs ONLY in indemnity-gold clauses on DEV
#   (8 matched m3c clauses; 0 occurrences in any other gold label
#   across m3c + R2 DEV, and 0 occurrences anywhere in the m2a–m2d
#   / R1 / M3-B fixture manifests). It fixes the m3c c19 shape on
#   keyword arithmetic alone (indemnity 3 vs confidentiality 1,
#   or 0 after the §2 gate); the R2 c12 shape ("will indemnify",
#   no "hold harmless") still needs the subject test / gate.
# NOT added: "cover" (generic — insurance cover, "cover" as a verb
# elsewhere; docs/m3/32 §4 ranks a heading keyword for it last and
# does not recommend it); any "loss(es)" / "any and all losses"
# keyword (too generic — liability_cap clauses talk about loss of
# profits); "reimburse" / "defend" (ambiguous with payment / the
# defence of a claim, not attested as indemnity-only on DEV);
# re-weighting "indemnif" to 2 (docs/m3/32 §4 mechanism 6, ranked
# last — the subject test achieves the same fix with the
# operative-subject guard).
_KEYWORD_RULES_V4: tuple[tuple[str, tuple[str, ...]], ...] = tuple(
    (
        clause_type,
        {
            "indemnity": ("indemnif", "indemnity", "hold harmless"),
        }.get(clause_type, keywords),
    )
    for clause_type, keywords in _KEYWORD_RULES_V2
)

_KEYWORD_PATTERNS_V4: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...] = tuple(
    (
        clause_type,
        tuple(_compile_keyword(keyword) for keyword in keywords),
    )
    for clause_type, keywords in _KEYWORD_RULES_V4
)

# --- m2c-rules-5 keyword changes (docs/m3/37 §2) -----------------------
# NONE: v5 changes no keyword. ``_KEYWORD_RULES_V5`` is the v4
# rules object itself, and ``_KEYWORD_PATTERNS_V5`` is a fresh
# compilation of the same rules — a DISTINCT patterns object, so
# the identity gates (``patterns is _KEYWORD_PATTERNS_V5``) in
# ``_classify_v2`` select the v5 gate and the v5 duty regex while
# every older version keeps exactly its recorded behaviour.
# The v5 delta is the secrecy-duty regex alone
# (``_SECRECY_DUTY_RE_V5`` below); keyword arithmetic is identical
# under v4 and v5.
_KEYWORD_RULES_V5: tuple[tuple[str, tuple[str, ...]], ...] = _KEYWORD_RULES_V4

_KEYWORD_PATTERNS_V5: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...] = tuple(
    (
        clause_type,
        tuple(_compile_keyword(keyword) for keyword in keywords),
    )
    for clause_type, keywords in _KEYWORD_RULES_V5
)

# --- m2c-rules-6 keyword changes (docs/m3/40 §2) -----------------------
# NONE: v6 changes no keyword. ``_KEYWORD_RULES_V6`` is the v5
# rules object itself, and ``_KEYWORD_PATTERNS_V6`` is a fresh
# compilation of the same rules — a DISTINCT patterns object, so
# the identity gates (``patterns is _KEYWORD_PATTERNS_V6``) in
# ``_classify_v2`` select the v6 gate and the v6 credit step while
# every older version keeps exactly its recorded behaviour.
# The v6 delta is the prohibition-duty conjunction credit alone
# (``_apply_v6_prohibition_credit`` below); keyword arithmetic is
# identical under v5 and v6.
_KEYWORD_RULES_V6: tuple[tuple[str, tuple[str, ...]], ...] = _KEYWORD_RULES_V5

_KEYWORD_PATTERNS_V6: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...] = tuple(
    (
        clause_type,
        tuple(_compile_keyword(keyword) for keyword in keywords),
    )
    for clause_type, keywords in _KEYWORD_RULES_V6
)

# --- m2c-rules-7 keyword changes (docs/m3/42 §2) -----------------------
# NONE: v7 changes no keyword. ``_KEYWORD_RULES_V7`` is the v6
# rules object itself, and ``_KEYWORD_PATTERNS_V7`` is a fresh
# compilation of the same rules — a DISTINCT patterns object, so
# the identity gates (``patterns is _KEYWORD_PATTERNS_V7``) in
# ``_classify_v2`` select the v7 gate and the v7 credit steps while
# every older version keeps exactly its recorded behaviour.
# The v7 delta is the paraphrase-duty credit alone
# (``_apply_v7_paraphrase_credit`` below, on top of the preserved
# v6 prohibition-duty conjunction credit); keyword arithmetic is
# identical under v6 and v7.
_KEYWORD_RULES_V7: tuple[tuple[str, tuple[str, ...]], ...] = _KEYWORD_RULES_V6

_KEYWORD_PATTERNS_V7: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...] = tuple(
    (
        clause_type,
        tuple(_compile_keyword(keyword) for keyword in keywords),
    )
    for clause_type, keywords in _KEYWORD_RULES_V7
)

_HEADING_WEIGHT = 1
_BODY_WORD_WEIGHT = 1
_BODY_PHRASE_WEIGHT = 2
_MAX_HEADING_CHARS = 200
_MAX_UNNUMBERED_HEADING_CHARS = 80

# A numbered heading: "1. Confidentiality", "1.1 Definitions",
# "1.1(a) Sub-clause", "Clause 5 — Term", "Section 2: Payment".
_NUMBERED_RE = re.compile(
    r"^(?:(?:Clause|Section|Article)\s+)?"
    r"(\d+(?:\.\d+)*(?:\([a-z]\))?)[.)]?\s*[:.\-–—]?\s+(.+)$"
)
# A numbered line whose number is followed by "." or ")" — a
# genuine numbered line, as opposed to a wrapped sentence
# continuation that merely starts with a digit ("2 and the …").
_NUMBERED_PUNCT_RE = re.compile(
    r"^(?:(?:Clause|Section|Article)\s+)?\d+(?:\.\d+)*(?:\([a-z]\))?[.)]"
)
# A lettered sub-clause marker: "(a) ..." or "a. ...".
_SUBCLAUSE_RE = re.compile(r"^(?:\(([a-z])\)|([a-z])\.)\s+(.+)$")
# A bare number line ("2.") — a weak pattern, never a boundary.
_BARE_NUMBER_RE = re.compile(r"^\d+[.)]\s*$")
# An ALL-CAPS unnumbered heading: "CONFIDENTIALITY", "TERM AND
# TERMINATION". Letters, digits and a small punctuation set only.
_UNNUMBERED_RE = re.compile(r"^[A-Z][A-Z0-9 ,&/()'\-]{2,79}$")
# A trailing signature block: "Signed for X Ltd: ____ Date: ____".
# Signatures are not clauses (docs/m2/02 §3.2).
_SIGNATURE_RE = re.compile(r"^(Signed for|Signed by|Signature|For and on behalf of)\b")
# A lettered heading (m2c-rules-1 only): "A. Definitions",
# "B. Grant of Franchise", "A.1 ...", "a.1 ...", "B.1(a) ...".
# Group 1 is the section letter; group 2 (optional) is the dotted
# sub-clause number, e.g. "1" / "1(a)".
_LETTERED_RE = re.compile(r"^([A-Za-z])\.(\d+(?:\.\d+)*(?:\([a-z]\))?)?[.)]?\s+(.+)$")
# Small words that may stay lowercase inside a title-case heading
# ("Term and Renewal", "Limitation of Liability").
_TITLE_SMALL_WORDS = frozenset(
    {"of", "and", "the", "for", "to", "in", "on", "with", "by", "from", "at", "as"}
)


def _is_title_like(text: str) -> bool:
    """True when ``text`` looks like a short section title rather
    than a body sentence: 1–5 words, each word capitalized (or an
    all-caps word, a small word, or a bare number), no terminal
    punctuation, at most 80 characters. "Grant of Franchise",
    "Term and Renewal", "Definitions" are title-like; "The
    Franchisee must use the trade marks ..." is not (lowercase
    content words), and neither is a sentence ending in ".".
    """
    stripped = text.strip()
    if not stripped or len(stripped) > _MAX_UNNUMBERED_HEADING_CHARS:
        return False
    if stripped[-1] in ".,:;!?":
        return False
    words = stripped.split()
    if not 1 <= len(words) <= 5:
        return False
    for word in words:
        clean = word.strip("()'\"")
        if not clean:
            return False
        if clean.lower() in _TITLE_SMALL_WORDS:
            continue
        if clean.isdigit():
            continue
        # Hyphenated words ("Non-Solicitation"): every part must
        # be capitalized.
        parts = clean.split("-")
        if all(
            part and part[0].isupper() and (len(part) == 1 or part[1:].islower() or part.isupper())
            for part in parts
        ):
            continue
        return False
    return True


@dataclass(frozen=True)
class JoinedDocument:
    """Version-level concatenated text plus the page offset map."""

    text: str
    # (page_number, start_offset) in page order; the page's text runs
    # from start_offset to the next page's start_offset (minus the
    # separator) or to len(text).
    page_starts: tuple[tuple[int, int], ...]

    def page_of(self, offset: int) -> int:
        """Page number holding the character at ``offset``."""
        page = self.page_starts[0][0]
        for page_number, start in self.page_starts:
            if start <= offset:
                page = page_number
            else:
                break
        return page


@dataclass(frozen=True)
class SegmentedClause:
    """One clause produced by segmentation (not yet persisted)."""

    ordinal: int
    clause_number: str | None
    heading: str | None
    clause_type: str
    text_content: str
    start_page: int
    end_page: int
    start_char: int
    end_char: int
    classification_confidence: str
    classifier_version: str = CLASSIFIER_VERSION
    # Rival label, ``m2c-rules-2`` and later (docs/m3/20 §4): the
    # runner-up type on a tie or close contest, or the keyword
    # winner a subject test overrode. Persisted on ``clauses``
    # since migration 010 (M3-C-R1, docs/m3/34), bound to the
    # row's ``classifier_version``; the engine's X-03 check reads
    # the persisted rival (docs/m3/36). ``None`` for every older
    # version.
    secondary_candidate: str | None = None
    # Ordinal of the parent clause, or None for a top-level clause.
    # Resolved to ``parent_clause_id`` at persist time.
    parent_ordinal: int | None = None
    # True when the region contained a failed split attempt (a
    # duplicate top-level number or a bare-number line): the region
    # was kept whole instead of split (docs/m2/01 §4).
    ambiguous: bool = False
    # Per-clause uncertainty flags, ``m2c-rules-3`` and later
    # (docs/m3/28 §5): the U1–U10 signals of the PDF-structure audit
    # (docs/m3/25 §6) that this clause exhibits, as short codes
    # (``"U1"`` … ``"U10"``). In-memory only — there is no such column on
    # ``clauses``, so persisted rows carry no flags and the
    # workstream-D diagnostic recomputes the same signals from the
    # stored text (``segmentation_quality.diagnose``); the two
    # definitions are kept identical so they agree clause-for-clause.
    # ``()`` for every older version (frozen outputs unchanged).
    uncertainty_flags: tuple[str, ...] = ()


@dataclass
class _Boundary:
    """A detected clause boundary (a line that starts a clause)."""

    line_start: int  # offset of the first character of the line
    clause_number: str | None
    heading: str | None
    depth: int
    numbered: bool
    # True for a lettered sub-clause marker ("(a)" / "a."): its depth
    # is resolved against the parent stack (parent + 1), and sibling
    # markers share the same parent instead of nesting under each
    # other.
    is_marker: bool = False
    # Section-heading attachment (docs/m2/02 §3.3): when a bare
    # section heading line ("1. DEFINITIONS") precedes this boundary
    # with only whitespace between, this clause starts at the heading
    # line and the heading becomes its heading.
    attached_start: int | None = None
    attached_heading: str | None = None
    # True for a depth-1 boundary whose remainder is operative body
    # text rather than a short title ("Article 4 The parties must
    # keep ...", "B. The Franchisor grants ..."). In m2c-rules-1 a
    # bare section heading attaches to such a following boundary
    # with the same top-level number/letter (docs/m2/01 §14).
    is_section_body: bool = False

    @property
    def effective_start(self) -> int:
        """Where this clause's span starts (heading line if attached)."""
        return self.attached_start if self.attached_start is not None else self.line_start


def _page_text(page) -> str:  # type: ignore[no-untyped-def]
    """The text of a page row: ``ExtractedPage.text`` for the pure
    segmenter, ``DocumentPage.text_content`` for persisted rows
    (both share ``page_number``)."""
    text = getattr(page, "text", None)
    if text is None:
        text = getattr(page, "text_content", None)
    return text or ""


def join_pages(pages: list[Any]) -> JoinedDocument:
    """Join page rows into the version-level concatenated text.

    Pages are joined in page order with a single ``"\\n"`` separator
    between them (``PAGE_SEPARATOR``). This function is the single
    source of truth for the offset system: segmentation and span
    verification both use its output. Accepts ``ExtractedPage``
    objects (``.text``) or persisted ``DocumentPage`` rows
    (``.text_content``).
    """
    ordered = sorted(pages, key=lambda p: p.page_number)
    parts: list[str] = []
    starts: list[tuple[int, int]] = []
    offset = 0
    for index, page in enumerate(ordered):
        if index > 0:
            parts.append(PAGE_SEPARATOR)
            offset += len(PAGE_SEPARATOR)
        starts.append((page.page_number, offset))
        page_text = _page_text(page)
        parts.append(page_text)
        offset += len(page_text)
    return JoinedDocument(text="".join(parts), page_starts=tuple(starts))


def _line_spans(text: str) -> list[tuple[int, int, str]]:
    """(start, end_exclusive, line_without_newline) for every line."""
    spans: list[tuple[int, int, str]] = []
    start = 0
    for line in text.splitlines(keepends=True):
        end = start + len(line)
        spans.append((start, end, line.rstrip("\r\n")))
        start = end
    return spans


def _split_heading_body(rest: str) -> str:
    """Heading label for a numbered heading's remainder.

    When the heading and the first body sentence share one line
    ("1. Confidentiality. Each party shall ..."), the heading is the
    short title before the first sentence break; otherwise the whole
    remainder is the heading.
    """
    if len(rest) <= _MAX_HEADING_CHARS:
        return rest.strip()
    match = re.search(r"\.\s+[A-Z]", rest)
    if match and match.start() <= _MAX_HEADING_CHARS:
        return rest[: match.start()].strip()
    return rest[:_MAX_HEADING_CHARS].strip()


def _detect_boundary(
    line: str,
    line_start: int,
    line_index: int,
    first_content_idx: int | None,
    new_rules: bool = False,
    lines: list[tuple[int, int, str]] | None = None,
    new_rules_v2: bool = False,
) -> _Boundary | None:
    """A strong structural boundary, or None when the line is body.

    Returns None for weak/ambiguous lines (bare number, lowercase
    continuation, over-long heading): those stay body text and never
    split a clause. A numbered line whose remainder begins with a
    quoted defined term (``1.1 "Goods" means …``) IS a boundary; the
    quoted term is body text, so the clause keeps no heading from
    that line (a section heading attached later may supply one).
    An ALL-CAPS line on the document's first content line is the
    title ("MUTUAL NON-DISCLOSURE AGREEMENT"), not a section
    heading — titles are preamble, never clauses (docs/m2/02 §3.2).

    ``new_rules`` selects the m2c-rules-1 additions (docs/m2/01
    §14): lettered headings (``A.`` / ``a.`` / ``A.1`` /
    ``A.1(a)``), title-case unnumbered headings, and long
    single-line DOCX sub-clauses. With ``new_rules`` False the
    function is exactly the frozen m2a-rules-2 detector.
    ``new_rules_v2`` selects the m2c-rules-2 additions
    (docs/m3/20 §3): a wrapped date line is not a boundary.
    With both False the function is exactly the frozen detector.
    """
    stripped = line.strip()
    if not stripped:
        return None
    numbered = _NUMBERED_RE.match(stripped)
    if numbered:
        number, rest = numbered.group(1), numbered.group(2).strip()
        if not rest:
            return None
        if new_rules_v2 and _DATE_FRAGMENT_RE.match(rest):
            # A wrapped date line ("14 January 2031.") is the
            # continuation of the previous clause's sentence, not a
            # numbered heading: the number is a day, the rest is a
            # month + year. R1 DEV nda-01 c04/c05 (docs/m3/20 §3).
            return None
        if not new_rules and len(rest) > _MAX_HEADING_CHARS and ". " not in rest:
            # Frozen rule: a long remainder with no sentence break
            # is not a heading. In m2c-rules-1 this rejection is
            # dropped for sub-clauses: DOCX flowing text puts a
            # whole clause body on one line, so a long single
            # sentence is the normal shape there (m2c DEV
            # manufacturing §4/§5, §2, §7 — see docs/m2/08 §2).
            return None
        if rest[0] in ('"', "'"):
            # Quoted defined term: a definitions sub-clause.
            depth = number.count(".") + (1 if "(" in number else 0) + 1
            return _Boundary(
                line_start=line_start,
                clause_number=number,
                heading=None,
                depth=depth,
                numbered=True,
            )
        if not rest[0].isupper():
            # Lowercase continuation ("1. the parties agree ...") is
            # body text, not a heading — do not split.
            return None
        depth = number.count(".") + (1 if "(" in number else 0) + 1
        return _Boundary(
            line_start=line_start,
            clause_number=number,
            heading=_split_heading_body(rest),
            depth=depth,
            numbered=True,
            # Section-body marking exists only in m2c-rules-1; the
            # frozen path must not see the flag at all.
            is_section_body=new_rules and depth == 1 and not _is_title_like(rest),
        )
    if new_rules:
        lettered = _LETTERED_RE.match(stripped)
        if lettered:
            letter, digits, rest = (
                lettered.group(1),
                lettered.group(2),
                lettered.group(3).strip(),
            )
            if rest and (rest[0].isupper() or rest[0] in ('"', "'")):
                if digits is not None:
                    # Lettered sub-clause: "A.1 ...", "a.1 ...",
                    # "B.1(a) ...". Depth counts the letter level
                    # plus the dotted levels.
                    number = f"{letter}.{digits}"
                    if rest[0] in ('"', "'"):
                        return _Boundary(
                            line_start=line_start,
                            clause_number=number,
                            heading=None,
                            depth=2 + digits.count(".") + (1 if "(" in digits else 0),
                            numbered=True,
                        )
                    return _Boundary(
                        line_start=line_start,
                        clause_number=number,
                        heading=_split_heading_body(rest),
                        depth=2 + digits.count(".") + (1 if "(" in digits else 0),
                        numbered=True,
                    )
                if _is_title_like(rest):
                    # Lettered section heading: "A. Definitions",
                    # "b. Sponsorship Fee and Rights".
                    return _Boundary(
                        line_start=line_start,
                        clause_number=letter,
                        heading=rest,
                        depth=1,
                        numbered=True,
                    )
                if letter.isupper():
                    # Uppercase letter + body sentence: a section
                    # with its own operative text ("B. The
                    # Franchisor grants ..."). A lowercase letter
                    # with a body sentence falls through to the
                    # list-marker rule below — it is a sub-clause
                    # marker, not a section.
                    return _Boundary(
                        line_start=line_start,
                        clause_number=letter,
                        heading=_split_heading_body(rest),
                        depth=1,
                        numbered=True,
                        is_section_body=True,
                    )
                # Lowercase letter + body sentence: fall through to
                # the marker rule (old behaviour).
    sub = _SUBCLAUSE_RE.match(stripped)
    if sub:
        marker = f"({sub.group(1)})" if sub.group(1) else f"{sub.group(2)}."
        rest = sub.group(3).strip()
        if not rest or not rest[0].isupper():
            return None
        return _Boundary(
            line_start=line_start,
            clause_number=marker,
            heading=_split_heading_body(rest),
            depth=0,  # resolved against the parent stack (parent + 1)
            numbered=False,
            is_marker=True,
        )
    if (
        line_index != first_content_idx
        and _UNNUMBERED_RE.match(stripped)
        and len(stripped) <= _MAX_UNNUMBERED_HEADING_CHARS
    ):
        return _Boundary(
            line_start=line_start,
            clause_number=None,
            heading=stripped,
            depth=1,
            numbered=False,
        )
    if new_rules and lines is not None and _is_title_case_heading(line, line_index, lines):
        return _Boundary(
            line_start=line_start,
            clause_number=None,
            heading=stripped,
            depth=1,
            numbered=False,
        )
    return None


def _is_title_case_heading(line: str, line_index: int, lines: list[tuple[int, int, str]]) -> bool:
    """True for a title-case unnumbered section heading (m2c-rules-1
    only): "Service Description", "Term", "General Notes".

    Structural guards, because a wrapped body line can look
    title-case in isolation: the line must be title-like, at most
    60 characters, and short; the previous non-empty line must
    end a sentence (or be blank — the DOCX paragraph gap), so the
    heading never continues a sentence; and the next non-empty
    line must be longer body text, not another heading-like line.
    Table rows (``|``), signature lines, and lines starting with
    a number are never headings.
    """
    stripped = line.strip()
    if not stripped or len(stripped) > 60 or "|" in stripped:
        return False
    if stripped[0].isdigit() or _SIGNATURE_RE.match(stripped):
        return False
    if not _is_title_like(stripped):
        return False
    if line_index == 0:
        return False
    # The line directly before must be blank (the DOCX paragraph
    # gap) or must end a sentence (PDF: the previous clause's last
    # line). Anything else means this line continues a sentence.
    prev_line = lines[line_index - 1][2].strip()
    if prev_line and not prev_line.endswith((".", "!", "?", ":")):
        return False
    nxt: str | None = None
    for _s, _e, text in lines[line_index + 1 :]:
        if text.strip():
            nxt = text.strip()
            break
    if nxt is None or len(nxt) <= len(stripped):
        return False
    if _is_title_like(nxt) or _UNNUMBERED_RE.match(nxt) or _NUMBERED_RE.match(nxt):
        return False
    return True


def _is_weak_boundary_line(line: str) -> bool:
    """True for a line that looks like a boundary but fails the strict
    test — a failed split attempt, marking the region ambiguous.

    Only a genuine numbered line counts: the number must be followed
    by ``.`` or ``)`` (or stand alone as a bare number line). A
    wrapped sentence continuation that merely starts with a digit
    (``2 and the insurance each party is expected to hold.``) is body
    text, not a failed split attempt.
    """
    stripped = line.strip()
    if not stripped:
        return False
    if _BARE_NUMBER_RE.match(stripped):
        return True
    if not _NUMBERED_PUNCT_RE.match(stripped):
        return False
    numbered = _NUMBERED_RE.match(stripped)
    if numbered:
        rest = numbered.group(2).strip()
        return not rest or not rest[0].isupper()
    return False


def _attach_section_headings(
    boundaries: list[_Boundary],
    lines: list[tuple[int, int, str]],
    text: str,
    new_rules: bool = False,
) -> list[_Boundary]:
    """Attach bare section headings to the first sub-clause under
    them (docs/m2/02 §3.3) and drop them as separate boundaries.

    A boundary is a section heading when it is a numbered depth-1
    heading and the next boundary is deeper (a sub-clause or a
    lettered marker) with only whitespace between the heading line
    and that boundary. The heading then starts the following clause
    and becomes its heading. A heading with body text of its own
    (non-whitespace between it and the next boundary) stays a clause
    in its own right.

    In m2c-rules-1 a heading also attaches to a following
    section-body boundary with the SAME top-level number or letter
    ("Article 4: Sharing and Confidentiality" + "Article 4 The
    parties must keep ..."; "B. Grant of Franchise" + "B. The
    Franchisor grants ..."). Without this the duplicate-number
    rule would treat the body line as a failed split attempt and
    force the whole section to ``other``/low (the research
    Article 4 / licence Article 4 case, docs/m2/03 §13.5).
    """
    line_end = {start: end for start, end, _line in lines}
    kept: list[_Boundary] = []
    index = 0
    while index < len(boundaries):
        boundary = boundaries[index]
        nxt = boundaries[index + 1] if index + 1 < len(boundaries) else None
        # A boundary that already carries an attached heading is a
        # clause, never a heading for the next boundary: without
        # this guard a depth-1 section-body clause ("B. The
        # Franchisor grants ...") would attach the following
        # sub-clause to itself and be dropped (m2c-rules-1).
        if (
            boundary.numbered
            and boundary.depth == 1
            and boundary.attached_start is None
            and nxt is not None
            and (
                nxt.depth > 1
                or nxt.is_marker
                or (
                    new_rules
                    and not boundary.is_section_body
                    and nxt.is_section_body
                    and nxt.depth == 1
                    and _top_level_number(nxt.clause_number)
                    == _top_level_number(boundary.clause_number)
                )
            )
            and text[line_end[boundary.line_start] : nxt.line_start].strip() == ""
        ):
            nxt.attached_start = boundary.line_start
            nxt.attached_heading = boundary.heading
            index += 1  # drop the heading boundary; keep nxt
            continue
        kept.append(boundary)
        index += 1
    return kept


def _classify(
    heading: str | None,
    body: str,
    patterns: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...] = _KEYWORD_PATTERNS,
) -> tuple[str, int]:
    """(clause_type, score) by deterministic keyword matching.

    Heading hits weigh 1, body single-word hits weigh 1, body
    multi-word phrase hits weigh 2; each pattern counts at most once
    per region. Zero score → ``other``. Ties go to a type whose
    keyword matched in the heading, then to the earliest type in
    taxonomy order. ``patterns`` defaults to the FROZEN
    m2a-rules-2 matchers; m2c-rules-1 passes
    ``_KEYWORD_PATTERNS_V1`` (the default must stay frozen: the
    M2-B comparison harness calls ``_classify`` with two arguments
    and checks the scorer against the stored frozen labels).
    """
    heading_text = (heading or "").lower()
    body_text = body.lower()
    best_type = "other"
    best_key: tuple[int, int, int] = (0, 0, 0)
    for index, (clause_type, type_patterns) in enumerate(patterns):
        score = 0
        heading_hit = 0
        for pattern, is_phrase in type_patterns:
            if pattern.search(heading_text):
                score += _HEADING_WEIGHT
                heading_hit = 1
            if pattern.search(body_text):
                score += _BODY_PHRASE_WEIGHT if is_phrase else _BODY_WORD_WEIGHT
        key = (score, heading_hit, -index)
        if key > best_key:
            best_key = key
            best_type = clause_type
    return best_type, best_key[0]


# --- m2c-rules-2 subject tests (docs/m3/20 §2) -------------------------
# Keyword arithmetic alone cannot apply the taxonomy's
# operative-effect test (docs/m2/02 §3.1 step 2, §4.1): "ask what
# the provision would lose if removed". These tests run AFTER
# keyword scoring, on the full clause text (heading included —
# operative text can live in a single-line heading), and override
# the keyword winner only when their own evidence is present.
# Each test names its evidence in its docstring; a test that does
# not match changes nothing. The order is fixed and first-match
# wins: force majeure first (a duty to tell about an event belongs
# to the event's type, taxonomy §2.18), then renewal, notices,
# indemnity (m2c-rules-4, m2c-rules-5, m2c-rules-6 and
# m2c-rules-7), ip, assignment-negation, carry-out,
# and the two payment contests.

#: An event outside a party's control, named as such.
_FM_EVENT_LIST_RE = re.compile(
    r"\b(flood|fire|war|government order|epidemic|natural disaster|earthquake|strike"
    r"|severe storm|wildfire|bushfire)\b"
)
#: Relief from performance: prevented/stopped from performing or
#: working, non-liability for the delay or the failure, suspension
#: while the event lasts, or the event going on / lasting /
#: continuing. An event word or an event-list word WITHOUT relief
#: is not force majeure (a standalone ending right that merely
#: mentions a flood as its trigger stays ``termination``).
_FM_RELIEF_RE = re.compile(
    r"(prevents?|stops?)\b.{0,40}\bfrom (performing|working)\b"
    r"|liable for (the delay|a failure to perform)\b"
    r"|while (the|that) event\b"
    r"|event (goes on|lasts|continues)\b"
    r"|suspension of performance\b"
)
#: Automatic renewal as the operative mechanism: "renews
#: automatically", "automatically renew(s)", "auto-renew", a
#: "notice of non-renewal", or an agreed extension of the
#: agreement/period.
_RENEWAL_OPERATIVE_RE = re.compile(
    r"\b(renews? automatically|automatically renews?|auto-renew\w*)\b"
    r"|\bnotice of non-renewal\b"
    r"|\bextend\w*\b.{0,40}\b(agreement|period)\b"
)
#: The span's subject is the FIRST period, not its renewal:
#: "initial term" or "starts on". The m2a DEV gold-TERM clause
#: dev-service-01-c14 says "renews automatically" AND "continues
#: for an initial term of 24 months" — the exclusion is what keeps
#: it ``term`` while the R1 DEV renewal clauses (which state no
#: initial term) become ``renewal``.
#: The first period, as the clause's subject: the initial term is
#: described with a duration (\"continues for an initial term of 24
#: months\", \"starts on …\") — the m2a dev-service-01 c14 gold
#: ``term`` trap. It is NOT the first period when \"initial term\"
#: is only the time a renewal takes effect (\"At the end of the
#: initial term, this agreement will renew automatically…\" — R2
#: DEV c05 in all five contracts, gold ``renewal``): the operative
#: sentence is the renewal, so the exclusion must not fire there.
#: The bare phrase \"initial term\" on its own is therefore NOT
#: enough; a duration or a start is required.
_RENEWAL_INITIAL_TERM_RE = re.compile(
    r"\binitial term of\b|\bcontinues for an initial term\b|\bstarts on\b"
)
#: A notice method: the clause states HOW a communication must be
#: sent, not merely that something must be told. "notify the
#: Seller of any defect" (m2a DEV delivery) matches none of these.
_NOTICES_METHOD_RE = re.compile(
    r"must be sent\b|sent to\b|by email\b|deemed received\b|delivered by hand\b"
    r"|must notify\b.{0,30}\bwithin\b|raise (a|any) claim\b"
)
_NOTICES_WORD_RE = re.compile(r"\bnotice\b|\bnotify\b")
#: Taxonomy §2.18 exclusion: a duty to tell about a specific event
#: belongs to that event's type, not ``notices``. \"personal
#: information\" / \"a breach of that security\" are the R2 DEV
#: data-protection phrasings (nda-01 c18, franchise-01 c24,
#: supply-01 c24): the notify sentence is about a security breach
#: of personal information, so the notices test must not fire even
#: when the data-protection keywords do not win outright.
_NOTICES_EXCLUSION_RE = re.compile(
    r"\bdata breach\b|\bpersonal data\b|\bpersonal information\b"
    r"|\bbreach of (that |the )?security\b"
)
#: Delivery as an operative duty (as opposed to a topic word such
#: as "delivery" in "notice about a delivery" or "delivery
#: dockets").
_DELIVERY_OPERATIVE_RE = re.compile(
    r"\bmust (deliver|supply|provide)\b|\bdeliver (the|these|those|all|any)\b.{0,30}\bto\b"
)
#: Payment as an operative duty (as opposed to a price mention
#: inside a clause about something else, taxonomy §2.6 exclusion).
_PAYMENT_OPERATIVE_RE = re.compile(
    r"\binvoice\b|\blate payment\b|\binterest\b|\bpayable within\b"
    r"|\bmust pay\b.{0,30}\bwithin\b|\bpay\b.{0,30}\bwithin \d+ days\b"
)
#: An ownership statement: who owns created work or pre-existing
#: material (taxonomy §2.11). The 20-character window on "owns …
#: rights" matters: the DEV warranties clauses say "owns the
#: Licensed Software or has the right to licence it" (38 chars
#: between "owns" and "right"), so they do not match.
_IP_OWNERSHIP_RE = re.compile(
    r"\bowns\b.{0,20}\brights?\b|\bbelong\w* to\b|\bownership of\b|\ball rights in\b"
)
#: A change-of-control clause that expressly denies the exit right.
_ASSIGNMENT_NO_EXIT_RE = re.compile(r"\bno right to (end|terminate)\b")
#: Change of control, including the R2 DEV phrasing \"ownership of
#: the Distributor/Customer changes\" (a gap, not the contiguous
#: \"ownership change\"). The gap form is assignment in every DEV
#: hit (R2 distribution-01 c24, saas-01 c26, both gold assignment);
#: the IP ownership statements (\"keeps/retains ownership of its
#: background platform / pre-existing materials\") contain no change
#: word within 40 chars, so the window keeps them out.
_CHANGE_OF_CONTROL_RE = re.compile(
    r"\bchange of control\b|\bownership change\w*\b|\bownership\b.{0,40}\bchang\w*\b"
)
#: "Carry out" whose object is an abstract duty, not a concrete
#: deliverable — a breach trigger, not delivery performance.
_CARRY_OUT_DUTY_RE = re.compile(r"\bcarry out\b.{0,40}\b(duty|duties|obligation)\b")
#: An operative ending right. \"bring … to an end\" is the R2 DEV
#: assignment phrasing (\"will be entitled to bring this agreement
#: to an end\") — an ending right by any reading; it joins the test
#: 6 / test 8 conditions alongside the existing forms.
_TERMINATION_OPERATIVE_RE = re.compile(
    r"\bright to terminate\b|\bmay (end|terminate)\b|\bends? this (agreement|contract)\b"
    r"|\bbring\b.{0,40}\bto an end\b"
)
#: A wrapped date line that is body text, not a heading: a day
#: number followed by a month name and a year ("14 January
#: 2031."). R1 DEV nda-01 c04/c05: the line is the continuation of
#: clause 3.1's sentence ("ending on / 14 January 2031."), and the
#: old detector made it a depth-1 "section heading" that attached
#: to 3.2, truncating 3.1 and extending 3.2.
_DATE_FRAGMENT_RE = re.compile(
    r"^(January|February|March|April|May|June|July|August|September|October|November"
    r"|December)\s+\d{4}\b"
)


# --- m2c-rules-4 subject-test patterns (docs/m3/35 §2) -----------------
# A secrecy duty, for the confidentiality gate and for the
# indemnity subject test's ordering guard. Attested on 50/50
# confidentiality-gold DEV clauses across m3c (18/18), R2 (12/12),
# m2c (3/3), m3b (7/7) and R1 (10/10) — probe
# ~/workspace/r1c-scratch/probe_duty.py — and on 0 indemnity-gold
# clauses BEFORE the indemnify verb in any of those corpora. The
# "keep" window is 120 characters because the object list can be
# long ("keep the ... price lists and customer lists confidential",
# ~60 chars, docs/m3/32 §4 risk (f)) and can span a line break
# (``[\\s\\S]`` crosses newlines; ``.`` does not). "shall not
# apply" is deliberately NOT a duty verb: an exceptions sentence
# ("This duty shall not apply to information that is already
# public") states no secrecy duty, so it must not keep the
# ``confidential`` stem's credit.
_SECRECY_DUTY_RE = re.compile(
    r"\bkeep\w*\b[\s\S]{0,120}\b(confidential|secret)\b"
    r"|\b(must|shall|will|should)\s+not\s+(disclose|reveal|use|share|publish|divulge|communicate)\b"
    r"|\bnot(\s+to)?\s+(disclose|reveal|use|share|publish|divulge)\b"
    r"|\bnever\s+(disclose|reveal|share|publish)\b"
    r"|\bduty of confid\w*\b"
    r"|\b(safeguard|protect)\b[\s\S]{0,40}\b(confidential|confidentiality)\b"
    r"|\btreat\b[\s\S]{0,40}\bas confidential\b"
)
#: An operative cover-promise: an indemnify / hold-harmless verb
#: with a loss / claim / cost / liability object within 80
#: characters. The 80-char window covers every attested form —
#: "shall indemnify and hold harmless the Disclosing Party for any
#: and all losses" is 54 chars verb-to-object — and crosses
#: newlines. The noun forms ("indemnity", "indemnification") are
#: deliberately NOT verbs here: the subject test needs the
#: operative VERB (taxonomy §2.10), and the nouns are already
#: keywords. "against" and "for" both occur as the preposition
#: ("indemnify ... against any claim", "indemnify ... for all
#: claims"), so no preposition is required. Every "indemnif"
#: occurrence in every DEV corpus (m2b 3, m2c 3, m3b 15, R1 19,
#: m3c 8, R2 8 — all indemnity-gold, zero other-label) is a verb
#: of this shape.
_INDEMNITY_VERB_RE = re.compile(
    r"\b(indemnif(?:y|ies|ied|ying)|hold\w*\s+harmless)\b"
    r"[\s\S]{0,80}?"
    r"\b(loss\w*|claim\w*|cost\w*|expense\w*|liabilit\w*|damage\w*|fees?)\b"
)
#: A liability-cap statement, for the indemnity subject test's
#: ordering guard: the cap blocks the test only when it comes
#: BEFORE the cover-promise verb (the cap is then the clause's
#: operative subject — taxonomy §4.1 worked overlap). A cap AFTER
#: the verb is the indemnity carrying its own cap (taxonomy
#: §2.10 inclusion) and does not block it.
_INDEMNITY_CAP_GUARD_RE = re.compile(
    r"\blimited to\b"
    r"|\b(shall|will|must)\s+not\s+exceed\b"
    r"|\baggregate liabilit\w*\b"
    r"|\bliabilit\w*\b[\s\S]{0,20}\bcapped\b"
    r"|\bmaximum\b[\s\S]{0,20}\bliabilit\w*\b"
)


def _apply_v4_confidentiality_gate(
    scored: list[dict[str, Any]],
    heading: str | None,
    body: str,
    patterns: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...],
    rules: tuple[tuple[str, tuple[str, ...]], ...],
    text: str,
) -> None:
    """m2c-rules-4 only: the bare ``confidential`` stem scores only
    when the clause states a secrecy duty (``_SECRECY_DUTY_RE``).
    A bare defined-term mention ("Confidential Material" as the
    object of a loss, the subject of a definition, or a word in a
    survival / warranties / notices clause) with no secrecy duty
    scores nothing for confidentiality. The other confidentiality
    keywords ("non-disclosure", "proprietary information",
    "secret") keep their credit — they are themselves secrecy
    language, not topic nouns. Mutates the ``confidentiality`` row
    of ``scored`` in place; a no-op when a duty is present or when
    the stem did not match."""
    if _SECRECY_DUTY_RE.search(text):
        return
    heading_text = (heading or "").lower()
    body_text = body.lower()
    for row, (_ptype, type_patterns), (_rtype, keywords) in zip(
        scored, patterns, rules, strict=True
    ):
        if row["type"] != "confidentiality":
            continue
        if "confidential" not in row["matched"]:
            return
        score = 0
        heading_hit = 0
        matched: list[str] = []
        for (pattern, is_phrase), keyword in zip(type_patterns, keywords, strict=True):
            if keyword == "confidential":
                continue
            if pattern.search(heading_text):
                score += _HEADING_WEIGHT
                heading_hit = 1
                matched.append(keyword)
            if pattern.search(body_text):
                score += _BODY_PHRASE_WEIGHT if is_phrase else _BODY_WORD_WEIGHT
                if keyword not in matched:
                    matched.append(keyword)
        row["score"] = score
        row["heading_hit"] = heading_hit
        row["matched"] = matched
        return


# --- m2c-rules-5 secrecy-duty widening (docs/m3/37 §2, docs/m3/33 §4
# mechanism 1) --------------------------------------------------------
# ``_SECRECY_DUTY_RE`` (v4, frozen) does not contain the fresh
# corpus's two dominant duty phrasings: it has no ``hold … in
# confidence`` alternative (verb "hold" unlisted, object
# "confidence" unlisted) and its ``treat … as confidential``
# alternative is windowed at 40 characters against noun phrases of
# 43–55 characters, with a literal single-space tail that a line
# break defeats (docs/m3/33 §2.1/§2.6). The v5 regex is the v4
# regex with B's simulated widenings applied as ONE set (probe 6b
# COMBINED_ALL, measured: DEV conf-gold 24/24, 0/259 non-conf
# disturbed, gold-NDA 5/7, synthetic 31/32 — the one miss is an
# ~80-char hold object, fixed by the hold-80 window below):
# - ``hold … in confidence``, window 80 (attested genuine gap 27;
#   80 covers the synthetic ~80-char object with 0 DEV
#   disturbance; "held" is NOT added — no DEV attestation for a
#   "held" duty in a confidentiality clause, docs/m3/37 §8);
# - ``treat … as confidential``, window 40 → 80 (attested gaps
#   33–55; 80 is margin) AND newline-tolerant tail
#   (``as\s+confidential`` — franchise-01-c03 fails on the newline
#   alone at gap 38);
# - ``(safeguard|protect) … (confidential|confidentiality)``,
#   window 40 → 120 (attested gap 55, gold-nda 2.2);
# - ``not (pass|give|show|send|provide) … to any person`` within
#   40 (c03's non-disclosure duty, "shall not pass them to any
#   person");
# - ``disclose … only the minimum`` within 40 (gold-nda 3.2);
# - ``use … only for`` within 60 (gold-nda 2.2);
# - ``(return|destroy) … confidential`` within 40 (gold-nda 4.1).
# Windows are BOUNDED and grounded in the attested gap
# distribution (docs/m3/33 §2.6) — no unlimited regex. The
# indemnity protections are unchanged: the hold alternative needs
# the literal words "in confidence" (no indemnity-gold DEV clause
# contains them), and the subject test's position guard decides by
# ORDER when a duty phrase does occur in an indemnity clause
# (the indemnify verb must precede any duty match). "shall not
# apply" stays deliberately NOT a duty verb.
_SECRECY_DUTY_RE_V5 = re.compile(
    r"\bkeep\w*\b[\s\S]{0,120}\b(confidential|secret)\b"
    r"|\b(must|shall|will|should)\s+not\s+(disclose|reveal|use|share|publish|divulge|communicate)\b"
    r"|\bnot(\s+to)?\s+(disclose|reveal|use|share|publish|divulge)\b"
    r"|\bnever\s+(disclose|reveal|share|publish)\b"
    r"|\bduty of confid\w*\b"
    r"|\b(safeguard|protect)\b[\s\S]{0,120}\b(confidential|confidentiality)\b"
    r"|\btreat\b[\s\S]{0,80}\bas\s+confidential\b"
    r"|\bhold\w*\b[\s\S]{0,80}\bin confidence\b"
    r"|\bnot\s+(pass|give|show|send|provide)\b[\s\S]{0,40}\bto any person\b"
    r"|\bdisclose\b[\s\S]{0,40}\bonly the minimum\b"
    r"|\buse\b[\s\S]{0,60}\bonly for\b"
    r"|\b(return|destroy)\b[\s\S]{0,40}\bconfidential\b"
)


def _apply_v5_confidentiality_gate(
    scored: list[dict[str, Any]],
    heading: str | None,
    body: str,
    patterns: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...],
    rules: tuple[tuple[str, tuple[str, ...]], ...],
    text: str,
) -> None:
    """m2c-rules-5 only: the bare ``confidential`` stem scores only
    when the clause states a secrecy duty (``_SECRECY_DUTY_RE_V5``).
    Identical to ``_apply_v4_confidentiality_gate`` except for the
    duty regex (docs/m3/37 §2): the v4 gate is frozen and untouched,
    so the v5 gate is a separate function rather than a shared
    helper. A bare defined-term mention with no secrecy duty scores
    nothing for confidentiality; the other confidentiality keywords
    ("non-disclosure", "proprietary information", "secret") keep
    their credit. Mutates the ``confidentiality`` row of ``scored``
    in place; a no-op when a duty is present or when the stem did
    not match."""
    if _SECRECY_DUTY_RE_V5.search(text):
        return
    heading_text = (heading or "").lower()
    body_text = body.lower()
    for row, (_ptype, type_patterns), (_rtype, keywords) in zip(
        scored, patterns, rules, strict=True
    ):
        if row["type"] != "confidentiality":
            continue
        if "confidential" not in row["matched"]:
            return
        score = 0
        heading_hit = 0
        matched: list[str] = []
        for (pattern, is_phrase), keyword in zip(type_patterns, keywords, strict=True):
            if keyword == "confidential":
                continue
            if pattern.search(heading_text):
                score += _HEADING_WEIGHT
                heading_hit = 1
                matched.append(keyword)
            if pattern.search(body_text):
                score += _BODY_PHRASE_WEIGHT if is_phrase else _BODY_WORD_WEIGHT
                if keyword not in matched:
                    matched.append(keyword)
        row["score"] = score
        row["heading_hit"] = heading_hit
        row["matched"] = matched
        return


def _apply_v6_confidentiality_gate(
    scored: list[dict[str, Any]],
    heading: str | None,
    body: str,
    patterns: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...],
    rules: tuple[tuple[str, tuple[str, ...]], ...],
    text: str,
) -> None:
    """m2c-rules-6 only: the bare ``confidential`` stem scores only
    when the clause states a secrecy duty (``_SECRECY_DUTY_RE_V5``).
    Identical to ``_apply_v5_confidentiality_gate`` except for the
    version it serves (docs/m3/40 §2): the v6 gate uses the SAME
    duty regex as v5 (the v5 regex is frozen), and the v5 gate is
    frozen and untouched, so the v6 gate is a separate function
    rather than a shared helper — the same duplication rationale
    as docs/m3/37 §2.3. Mutates the ``confidentiality`` row of
    ``scored`` in place; a no-op when a duty is present or when
    the stem did not match."""
    if _SECRECY_DUTY_RE_V5.search(text):
        return
    heading_text = (heading or "").lower()
    body_text = body.lower()
    for row, (_ptype, type_patterns), (_rtype, keywords) in zip(
        scored, patterns, rules, strict=True
    ):
        if row["type"] != "confidentiality":
            continue
        if "confidential" not in row["matched"]:
            return
        score = 0
        heading_hit = 0
        matched: list[str] = []
        for (pattern, is_phrase), keyword in zip(type_patterns, keywords, strict=True):
            if keyword == "confidential":
                continue
            if pattern.search(heading_text):
                score += _HEADING_WEIGHT
                heading_hit = 1
                matched.append(keyword)
            if pattern.search(body_text):
                score += _BODY_PHRASE_WEIGHT if is_phrase else _BODY_WORD_WEIGHT
                if keyword not in matched:
                    matched.append(keyword)
        row["score"] = score
        row["heading_hit"] = heading_hit
        row["matched"] = matched
        return


# --- m2c-rules-6 prohibition-duty conjunction credit (docs/m3/38 §3,
# docs/m3/40 §2 — workstream A mechanism M1) --------------------------
# A token-less prohibition clause states its secrecy duty purely as
# a prohibition ("must not use or disclose …, and must prohibit
# any unauthorised use or disclosure … by its staff") and carries
# no ``confidential`` stem, so the v5/v6 gate has nothing to
# restore and the clause falls to a single stray keyword. The
# credit CREATES confidentiality credit from a recognised
# prohibition duty — a new semantic, not a wider duty list
# (docs/m3/38 §1.3): it must NOT live inside the gate, whose
# contract is restoration-only.
#: Half-A — direct prohibition. VERBATIM v5 duty alternative 2
#: (``_SECRECY_DUTY_RE_V5`` second alternative): a modal + "not"
#: + a use/disclosure verb. No new verb list, no window — the
#: verb is adjacent to its object verb by construction. "is
#: required not to" / "agrees not to" forms are NOT included (no
#: attestation; a v7 question — docs/m3/38 §3.2). Pinned by
#: ``test_half_a_is_v5_duty_alternative_2_verbatim``.
_PROHIBITION_DUTY_RE_V6 = re.compile(
    r"\b(must|shall|will|should)\s+not\s+(disclose|reveal|use|share|publish|divulge|communicate)\b"
)
#: Half-B — enforcement duty. NEW, one regex: an enforcement verb
#: within 40 chars of "unauthorised/unauthorized use or
#: disclosure" in either order. Window 40: the attested gap is 4
#: chars ("prohibit any unauthorised"); 40 admits staff-object
#: insertions ("prohibit its staff from any unauthorised …")
#: with margin, while staying far short of the 80–120 windows
#: that span sentences. Both spellings are included; the PAIR
#: ("use or disclosure" in either order) is required — a lone
#: "unauthorised use" or "unauthorised disclosure" does NOT
#: match. "ensure"/"require … not to" enforcement forms are NOT
#: included (no attestation — docs/m3/38 §3.2).
_ENFORCEMENT_DUTY_RE_V6 = re.compile(
    r"\b(prohibit|prevent|forbid)\b[\s\S]{0,40}"
    r"\bunauthori[sz]ed\s+(use\s+or\s+disclosure|disclosure\s+or\s+use)\b"
)
#: Marker recorded in the confidentiality row's ``matched`` list
#: when the credit fires, so the decision stays explainable in
#: the scored rows. It is not a keyword: no keyword pattern
#: produces it, and no subject test reads it.
_PROHIBITION_CREDIT_MARKER = "prohibition-duty-conjunction"


def _apply_v6_prohibition_credit(
    scored: list[dict[str, Any]],
    text: str,
) -> bool:
    """m2c-rules-6 only: award confidentiality +2 (body-phrase
    weight) when a clause matches BOTH halves of the
    prohibition-duty conjunction (docs/m3/38 §3.2, docs/m3/40
    §2), and ONLY then. All four conditions must hold:

    1. Half-A (``_PROHIBITION_DUTY_RE_V6``) AND half-B
       (``_ENFORCEMENT_DUTY_RE_V6``) match the clause text
       (same clause — the conjunction is evaluated within one
       clause's text, never across clauses).
    2. The confidentiality row's ``matched`` list is EMPTY after
       the v6 gate — the clause is token-less for
       confidentiality purposes. If any confidentiality keyword
       matched, the existing keyword/gate machinery owns the
       label and no credit is added (no double-counting on
       stem-bearing clauses).
    3. Data-protection guard: the data_protection row's
       ``matched`` list is empty. Read from the already-computed
       scored row — the keyword list is NOT duplicated here.
       Load-bearing: without it, a DP conjunction clause ties
       2–2 and confidentiality wins the tie by taxonomy order
       (docs/m3/38 §2.2).
    4. Indemnity: there is NO blanket indemnity-verb block on
       the credit. The design's §3.2 condition 4 as literally
       worded (``_INDEMNITY_VERB_RE`` does not match) contradicts
       the design's own §4 cases H6/H7 — see docs/m3/40 §9
       defect D-1 for the traces. Combined clauses are decided
       by the indemnity subject test's ordering (test 4 in
       ``_subject_override``, which runs after this step): an
       indemnify verb preceding any duty match still wins the
       clause for indemnity, exactly as in v5 (docs/m3/37 §3(h)
       both-orders precedent). A pure indemnity clause fails
       half-A anyway (its operative verb is "indemnify", not
       "shall not use/disclose").

    Returns True when the credit fired. Mutates the
    confidentiality row in place (score += 2, marker appended
    to ``matched``). +2, not +1: the prohibited-verb side
    effects (``publish`` → ip 1, ``employees`` → the ``employ``
    stem → non_solicitation 1) mean +1 would tie and win only
    by taxonomy order (docs/m3/38 §2.1)."""
    if not _PROHIBITION_DUTY_RE_V6.search(text):
        return False
    if not _ENFORCEMENT_DUTY_RE_V6.search(text):
        return False
    conf_row = next(row for row in scored if row["type"] == "confidentiality")
    if conf_row["matched"]:
        return False
    dp_row = next(row for row in scored if row["type"] == "data_protection")
    if dp_row["matched"]:
        return False
    conf_row["score"] += _BODY_PHRASE_WEIGHT
    conf_row["matched"].append(_PROHIBITION_CREDIT_MARKER)
    return True


def _apply_v7_confidentiality_gate(
    scored: list[dict[str, Any]],
    heading: str | None,
    body: str,
    patterns: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...],
    rules: tuple[tuple[str, tuple[str, ...]], ...],
    text: str,
) -> None:
    """m2c-rules-7 only: the bare ``confidential`` stem scores only
    when the clause states a secrecy duty (``_SECRECY_DUTY_RE_V5``).
    Identical to ``_apply_v6_confidentiality_gate`` except for the
    version it serves (docs/m3/42 §2): the v7 gate uses the SAME
    duty regex as v5/v6 (the v5 regex is frozen), and the v5/v6
    gates are frozen and untouched, so the v7 gate is a separate
    function rather than a shared helper — the same duplication
    rationale as docs/m3/37 §2.3. Mutates the ``confidentiality``
    row of ``scored`` in place; a no-op when a duty is present or
    when the stem did not match."""
    if _SECRECY_DUTY_RE_V5.search(text):
        return
    heading_text = (heading or "").lower()
    body_text = body.lower()
    for row, (_ptype, type_patterns), (_rtype, keywords) in zip(
        scored, patterns, rules, strict=True
    ):
        if row["type"] != "confidentiality":
            continue
        if "confidential" not in row["matched"]:
            return
        score = 0
        heading_hit = 0
        matched: list[str] = []
        for (pattern, is_phrase), keyword in zip(type_patterns, keywords, strict=True):
            if keyword == "confidential":
                continue
            if pattern.search(heading_text):
                score += _HEADING_WEIGHT
                heading_hit = 1
                matched.append(keyword)
            if pattern.search(body_text):
                score += _BODY_PHRASE_WEIGHT if is_phrase else _BODY_WORD_WEIGHT
                if keyword not in matched:
                    matched.append(keyword)
        row["score"] = score
        row["heading_hit"] = heading_hit
        row["matched"] = matched
        return


# --- m2c-rules-7 paraphrase-duty credit (docs/m3/41 §3.2,
# docs/m3/42 §2 — workstream A2 mechanism M7) ------------------------
# A token-less paraphrase clause states its secrecy duty in one of
# nine attested idioms and carries no ``confidential`` stem (or a
# stem the gate zeroes), so the v5/v6/v7 gate has nothing to
# restore and the clause falls to the zero-score default or to a
# single stray keyword. The credit CREATES confidentiality credit
# from a recognised paraphrase duty — a new semantic, not a wider
# duty list (docs/m3/41 §2.4): it must NOT live inside the gate,
# whose contract is restoration-only, and must NOT widen
# ``_SECRECY_DUTY_RE_V5`` (frozen) or add a keyword (M7c).
#: Sentence terminator: ".", "!" or "?" followed by whitespace or
#: end of text. Every M7 arm is evaluated within ONE sentence
#: (docs/m3/42 §3, R1 resolution): the attested arm matches never
#: span a sentence boundary on any DEV split, and same-sentence
#: scoping blocks the H13/H14 cross-sentence different-object
#: splits that same-clause scoping would credit. A split is a
#: fail-closed miss, never a spurious match: a period followed by
#: a digit ("2.1", "72 hours" has none) does not split.
_SENTENCE_SPLIT_RE_V7 = re.compile(r"(?<=[.!?])\s+")
#: Arm 1 — keep-to-itself. Window 80: attested gaps 60, 68.
_PARAPHRASE_ARM1_RE_V7 = re.compile(r"\bkeep\b[\s\S]{0,80}\bto\s+itself\b")
#: Arm 2 — hand-over-to-no-outsider. Window 60: attested gaps 43, 50.
_PARAPHRASE_ARM2_RE_V7 = re.compile(r"\bnot\s+hand\s+over\b[\s\S]{0,60}\bto\s+any\s+outsider\b")
#: Arm 3 — safeguard/protect-from-being-seen. Window 80: attested
#: gaps 55–69. BOTH prepositions are required: the protect shape
#: uses "from", the safeguard shape uses "against".
_PARAPHRASE_ARM3_RE_V7 = re.compile(
    r"\b(safeguard|protect)\b[\s\S]{0,80}\b(from|against)\s+being\s+seen\b"
)
#: Arm 4 — use-only-and-copy-nothing (CONJUNCTION, same sentence).
#: First half window 120: the attested object noun phrases run
#: 86–88 chars. Neither half alone is a confidentiality signal.
_PARAPHRASE_ARM4A_RE_V7 = re.compile(r"\buse\b[\s\S]{0,120}\bonly\s+for\b")
_PARAPHRASE_ARM4B_RE_V7 = re.compile(r"\bnot\s+copy\b")
#: Arm 5 — circulate-nothing-beyond-staff. Window 60: attested
#: gaps 47, 49. The "beyond its own staff" tail is load-bearing.
_PARAPHRASE_ARM5_RE_V7 = re.compile(
    r"\bnot\s+circulate\b[\s\S]{0,60}\bbeyond\s+its\s+own\s+staff\b"
)
#: Arm 6 — give-back-and-keep-no-copies (CONJUNCTION, same
#: sentence, no window between the halves — the attested
#: inter-half gaps are 102–114 chars, beyond any bounded window).
_PARAPHRASE_ARM6A_RE_V7 = re.compile(r"\bgive\s+back\b")
_PARAPHRASE_ARM6B_RE_V7 = re.compile(r"\bnot\s+keep\s+any\s+copy\b")
#: Arm 7 — private-business. Window 80: attested gaps 67, 71.
#: The "as the private business" tail is load-bearing.
_PARAPHRASE_ARM7_RE_V7 = re.compile(r"\btreat\b[\s\S]{0,80}\bas\s+the\s+private\s+business\b")
#: Arm 8 — not-publish, PRIMARY arm only (docs/m3/42 §3, R2
#: resolution): "not publish or post", adjacent, no window. The
#: secondary arm ("not publish … anywhere", window 60) is DROPPED:
#: it fires on the H5 IP-licence hard negative ("shall not publish
#: the licensed software anywhere") while the primary arm alone
#: recovers both DEV not-publish clauses. Do NOT re-add it without
#: a coordinator decision and a fresh census.
_PARAPHRASE_ARM8_RE_V7 = re.compile(r"\bnot\s+publish\s+or\s+post\b")
#: Arm 9 — regard-as-confidential. Window 80: the sibling alt-7
#: window (attested gap 27). A credit pattern, NOT a duty-list
#: widening: the frozen v5 duty regex stays untouched.
_PARAPHRASE_ARM9_RE_V7 = re.compile(r"\bregard\b[\s\S]{0,80}\bas\s+confidential\b")
#: Single-pattern arms, in spec order (docs/m3/41 §3.2). The two
#: conjunction arms (4, 6) are evaluated separately below.
_PARAPHRASE_SINGLE_ARMS_V7: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("keep-to-itself", _PARAPHRASE_ARM1_RE_V7),
    ("hand-over-to-no-outsider", _PARAPHRASE_ARM2_RE_V7),
    ("safeguard-protect-from-being-seen", _PARAPHRASE_ARM3_RE_V7),
    ("circulate-nothing-beyond-staff", _PARAPHRASE_ARM5_RE_V7),
    ("private-business", _PARAPHRASE_ARM7_RE_V7),
    ("not-publish", _PARAPHRASE_ARM8_RE_V7),
    ("regard-as-confidential", _PARAPHRASE_ARM9_RE_V7),
)
#: Conjunction arms: (arm name, first-half regex, second-half
#: regex). Both halves must match within the SAME sentence.
_PARAPHRASE_CONJUNCTION_ARMS_V7: tuple[tuple[str, re.Pattern[str], re.Pattern[str]], ...] = (
    ("use-only-and-copy-nothing", _PARAPHRASE_ARM4A_RE_V7, _PARAPHRASE_ARM4B_RE_V7),
    ("give-back-and-keep-no-copies", _PARAPHRASE_ARM6A_RE_V7, _PARAPHRASE_ARM6B_RE_V7),
)
#: Marker prefix recorded in the confidentiality row's ``matched``
#: list when the credit fires, suffixed with the arm name
#: (``paraphrase-duty-credit:<arm>``), so the decision stays
#: explainable in the scored rows and firings are countable per
#: arm. It is not a keyword: no keyword pattern produces it, and
#: no subject test reads it.
_PARAPHRASE_CREDIT_MARKER_PREFIX = "paraphrase-duty-credit:"


def _apply_v7_paraphrase_credit(
    scored: list[dict[str, Any]],
    text: str,
) -> str | None:
    """m2c-rules-7 only: award confidentiality +2 (body-phrase
    weight) when a clause matches ANY ONE of the nine bounded
    paraphrase arms (docs/m3/41 §3.2, docs/m3/42 §2), and ONLY
    then. All four conditions must hold:

    1. Any M7 arm matches the clause text WITHIN ONE SENTENCE
       (docs/m3/42 §3, R1 resolution — same-sentence scoping,
       a measured deviation from doc 41 §3.2 as specified, which
       said same-clause: no attested arm match spans a sentence
       boundary on any DEV split, and same-sentence scoping
       blocks the H13/H14 cross-sentence different-object splits
       at zero DEV cost). The two conjunction arms (use-only,
       give-back) need BOTH halves in the same sentence; the
       windowed arms need anchor and target in the same sentence.
       No object vocabulary appears in any pattern (docs/m3/41
       §3.2 design rule): the arms are anchored on verbs,
       restrictions, and frames only.
    2. The confidentiality row's ``matched`` list is EMPTY after
       the v7 gate — the clause is token-less for
       confidentiality purposes. If any confidentiality keyword
       matched, the existing keyword/gate machinery owns the
       label and no credit is added (no double-counting on
       stem-bearing clauses, and no stacking on a clause the v6
       M1 credit already credited — M1 runs first and appends
       its own marker, so M7 does not fire on it; the two
       credits are disjoint by construction).
    3. Data-protection guard: the data_protection row's
       ``matched`` list is empty. Read from the already-computed
       scored row — the keyword list is NOT duplicated here.
       Defence-in-depth on current evidence (on DEV it blocks 0
       clauses); load-bearing against a DP clause phrased with
       an M7 idiom AND a DP keyword (docs/m3/41 §5 R3). It is
       blind to a DP paraphrase that evades the DP keyword list
       entirely (H3) — that residual is documented, not hidden.
    4. Indemnity: there is NO blanket indemnity-verb block on
       the credit. Combined clauses are decided by the indemnity
       subject test's ordering (test 4 in ``_subject_override``,
       which runs after this step), exactly as for M1 (docs/m3/40
       §9 defect D-1, variant (b); docs/m3/41 §3.2 condition 4).
       Documented deviation from the H7 analogue: the M7
       patterns are NOT in ``_SECRECY_DUTY_RE_V5``, so a
       paraphrase-first combined clause does NOT block the
       indemnity test — the clause goes indemnity, the safe
       direction (H16 pins it).

    Returns the arm name that fired, or None. Mutates the
    confidentiality row in place (score += 2, marker appended
    to ``matched``). +2, not +1: the side-effect points
    (``publish`` → ip 1, ``pay`` → payment 1) mean +1 would tie
    1–1 and win only by taxonomy order (docs/m3/41 §3.2)."""
    conf_row = next(row for row in scored if row["type"] == "confidentiality")
    if conf_row["matched"]:
        return None
    dp_row = next(row for row in scored if row["type"] == "data_protection")
    if dp_row["matched"]:
        return None
    sentences = [s for s in _SENTENCE_SPLIT_RE_V7.split(text) if s.strip()]
    if not sentences:
        return None
    for sentence in sentences:
        for arm_name, pattern in _PARAPHRASE_SINGLE_ARMS_V7:
            if pattern.search(sentence):
                conf_row["score"] += _BODY_PHRASE_WEIGHT
                conf_row["matched"].append(_PARAPHRASE_CREDIT_MARKER_PREFIX + arm_name)
                return arm_name
        for arm_name, first_half, second_half in _PARAPHRASE_CONJUNCTION_ARMS_V7:
            if first_half.search(sentence) and second_half.search(sentence):
                conf_row["score"] += _BODY_PHRASE_WEIGHT
                conf_row["matched"].append(_PARAPHRASE_CREDIT_MARKER_PREFIX + arm_name)
                return arm_name
    return None


def _score_types(
    heading: str | None,
    body: str,
    patterns: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...],
    rules: tuple[tuple[str, tuple[str, ...]], ...],
) -> list[dict[str, Any]]:
    """Per-type keyword scores for one clause: (score, heading hit,
    matched keyword strings). Same weighting as ``_classify``
    (heading 1, body word 1, body phrase 2, once per pattern per
    region); the matched-keyword list is what the v2 subject tests
    use to tell a topic-word score from an operative-pattern
    score. Used by ``_classify_v2`` only — ``_classify`` is frozen
    and keeps its own loop. ``patterns`` and ``rules`` are parallel
    tuples (same types, same order, same keywords)."""
    heading_text = (heading or "").lower()
    body_text = body.lower()
    scored: list[dict[str, Any]] = []
    for (clause_type, type_patterns), (_rule_type, keywords) in zip(patterns, rules, strict=True):
        score = 0
        heading_hit = 0
        matched: list[str] = []
        for (pattern, is_phrase), keyword in zip(type_patterns, keywords, strict=True):
            if pattern.search(heading_text):
                score += _HEADING_WEIGHT
                heading_hit = 1
                matched.append(keyword)
            if pattern.search(body_text):
                score += _BODY_PHRASE_WEIGHT if is_phrase else _BODY_WORD_WEIGHT
                if keyword not in matched:
                    matched.append(keyword)
        scored.append(
            {"type": clause_type, "score": score, "heading_hit": heading_hit, "matched": matched}
        )
    return scored


def _subject_override(
    text: str,
    winner: str,
    scored: list[dict[str, Any]],
    indemnity_test: bool = False,
    duty_re: re.Pattern[str] = _SECRECY_DUTY_RE,
) -> str | None:
    """The taxonomy operative-effect override for one clause, or
    None when no subject test fires. ``text`` is the full clause
    text, lower-cased. ``winner`` is the keyword winner; ``scored``
    is the ``_score_types`` output (used to check what a score was
    built from). First match wins, in the fixed order below.
    ``indemnity_test`` enables the m2c-rules-4 indemnity test
    (docs/m3/35 §2); it is False for every older version, so the
    frozen rule sets keep exactly their recorded behaviour.
    ``duty_re`` is the secrecy-duty regex the indemnity test's
    ordering guard reads: the v4 regex by default (v4 behaviour
    unchanged), ``_SECRECY_DUTY_RE_V5`` under m2c-rules-5
    (docs/m3/37 §2 — a confidentiality-first clause whose duty is
    "hold … in confidence" must still block the test, so the guard
    must see the widened duty list) and under m2c-rules-6
    (docs/m3/40 §2 — the v6 gate uses the same frozen v5 regex,
    so the guard reads the same list) and under m2c-rules-7
    (docs/m3/42 §2 — the v7 gate uses the same frozen v5 regex)."""
    matched_by_type = {row["type"]: set(row["matched"]) for row in scored}

    # 1. Force majeure: an event-list word TOGETHER WITH relief
    # language. The R1 clauses have both ("a flood, fire or
    # government order stops a party from performing … not liable
    # for the delay while the event goes on"); a standalone ending
    # right that merely mentions a flood has the list but no
    # relief and stays termination.
    if _FM_EVENT_LIST_RE.search(text) and _FM_RELIEF_RE.search(text):
        return "force_majeure"
    # 2. Renewal: an automatic-renewal / non-renewal / agreed-
    # extension mechanism, unless the span's subject is the first
    # period (a duration for the initial term, or "starts on").
    # "At the end of the initial term, … will renew automatically"
    # is renewal, not the first period: the initial term is only
    # the time the renewal takes effect (R2 DEV c05, all five
    # contracts).
    if _RENEWAL_OPERATIVE_RE.search(text) and not _RENEWAL_INITIAL_TERM_RE.search(text):
        return "renewal"
    # 3. Notices: a notice word AND a notice method, no delivery
    # operative duty, and not a duty to tell about a specific
    # event that belongs to another type (data breach / personal
    # data — taxonomy §2.18). The winner guard matters: a
    # confidentiality clause with a subordinate breach-notification
    # sentence ("must keep … confidential … and must notify …
    # within 72 hours after finding any unauthorised sharing",
    # R1 DEV nda-01 c03 / saas-01 c12) is confidentiality, not
    # notices — the test only rescues clauses the keywords gave
    # to delivery / other / termination.
    if (
        winner in ("delivery", "other", "termination")
        and _NOTICES_WORD_RE.search(text)
        and _NOTICES_METHOD_RE.search(text)
        and not _DELIVERY_OPERATIVE_RE.search(text)
        and not _NOTICES_EXCLUSION_RE.search(text)
    ):
        return "notices"
    # 4. Indemnity (m2c-rules-4, m2c-rules-5, m2c-rules-6, m2c-rules-7):
    # an operative cover-promise — an indemnify / hold-harmless verb
    # with a loss / claim / cost / liability object — is the clause's
    # operative subject, and beats
    # a topic word in the loss trigger ("Confidential Material",
    # "failure to deliver", trade marks, personal data) however the
    # keywords scored it: the R2 supply-01-c16 delivery tie (1-1)
    # and the R2 franchise-01-c17 ip contest (indemnity 1 vs ip 2)
    # are both decided here, as is every c19 (docs/m3/32 §2.2: the
    # probe pattern fires on 8/8 indemnity and 0/455 other DEV
    # clauses across both corpora). The verb must come BEFORE any
    # secrecy-duty verb (a confidentiality clause whose first duty
    # is secrecy and whose second sentence states a cover-promise
    # stays confidentiality — taxonomy §4.1, one primary + rival)
    # and BEFORE any cap statement (a cap-first clause is a cap,
    # taxonomy §4.1 worked overlap; a cap AFTER the verb is the
    # indemnity carrying its own cap, taxonomy §2.10). Placed after
    # notices so a notice-method clause is not re-labelled, and
    # before ip so an indemnity whose loss trigger names trade
    # marks stays indemnity (taxonomy §2.11 exclusion).
    if indemnity_test:
        verb = _INDEMNITY_VERB_RE.search(text)
        if verb is not None:
            duty = duty_re.search(text)
            cap = _INDEMNITY_CAP_GUARD_RE.search(text)
            if (duty is None or verb.start() < duty.start()) and (
                cap is None or verb.start() < cap.start()
            ):
                return "indemnity"
    # 5. IP: an ownership statement, where the rival's score is a
    # topic word, not an operative duty (no "must deliver"). Same
    # winner guard as notices: the test rescues delivery / other /
    # termination winners, it does not re-label a clause whose
    # subject is already another type. And an ownership statement
    # in a change-of-control context ("ownership of the Distributor
    # changes") is assignment, not IP — test 6 decides those.
    if (
        winner in ("delivery", "other", "termination")
        and _IP_OWNERSHIP_RE.search(text)
        and not _DELIVERY_OPERATIVE_RE.search(text)
        and not _CHANGE_OF_CONTROL_RE.search(text)
    ):
        return "ip"
    # 6. Assignment: a change-of-control clause. Either it
    # expressly denies the exit right ("no right to end this
    # agreement", R1 DEV service-01 c15 / distribution-01 c26) or
    # the ending right is CONDITIONED on the ownership change
    # ("If the ownership of the Distributor changes, the Supplier
    # will be entitled to bring this agreement to an end", R2 DEV
    # distribution-01 c24 / saas-01 c26) — the condition is what
    # makes it assignment, not termination. The winner guard
    # covers both attested keyword winners (termination, ip).
    if (
        winner in ("termination", "ip")
        and _CHANGE_OF_CONTROL_RE.search(text)
        and (_ASSIGNMENT_NO_EXIT_RE.search(text) or _TERMINATION_OPERATIVE_RE.search(text))
    ):
        return "assignment"
    # 7. Termination via carry-out: delivery's whole score is the
    # "carry out" phrase, its object is a duty, and an operative
    # ending right is present ("fails to carry out an important
    # duty … right to terminate").
    if (
        winner == "delivery"
        and matched_by_type.get("delivery", set()) == {"carry out"}
        and _CARRY_OUT_DUTY_RE.search(text)
        and _TERMINATION_OPERATIVE_RE.search(text)
    ):
        return "termination"
    # 8. Delivery vs payment: the keyword winner is payment, but
    # payment has no operative pattern (price / "payable" mention
    # only) while delivery does ("must deliver … to … by the
    # dates" — taxonomy §2.6 exclusion).
    if (
        winner == "payment"
        and not _PAYMENT_OPERATIVE_RE.search(text)
        and _DELIVERY_OPERATIVE_RE.search(text)
    ):
        return "delivery"
    # 9. Termination vs payment: the keyword winner is payment,
    # but an operative ending right is present and payment has no
    # operative pattern — the ending right is the subject and the
    # payment words are the ground or the consequence. The ground
    # need not be non-payment: R2 DEV saas-01 c07 is a voluntary
    # termination right whose consequence is paying out the
    # remaining subscription fees, and no gold-payment clause in
    # any DEV corpus contains an operative ending right, so the
    # broader form cannot flip a genuine payment clause (the
    # payment-operative guard still holds those).
    if (
        winner == "payment"
        and _TERMINATION_OPERATIVE_RE.search(text)
        and not _PAYMENT_OPERATIVE_RE.search(text)
    ):
        return "termination"
    return None


def _classify_v2(
    heading: str | None,
    content: str,
    patterns: tuple[tuple[str, tuple[tuple[re.Pattern[str], bool], ...]], ...] = (
        _KEYWORD_PATTERNS_V2
    ),
) -> tuple[str, int, str | None, bool]:
    """(clause_type, keyword_winner_score, rival, overridden) under
    ``m2c-rules-2`` — and under ``m2c-rules-4`` when called with
    ``_KEYWORD_PATTERNS_V4`` (docs/m3/35 §2) and under
    ``m2c-rules-5`` when called with ``_KEYWORD_PATTERNS_V5``
    (docs/m3/37 §2).

    Heading-once scoring (Task 3a): the body region is
    ``operative_text`` — the full text minus a genuine title
    heading (``risk_text``), so a title word scores once, in the
    heading region. A body-like heading (a whole first sentence)
    is returned unchanged, so its operative words still score as
    body — the R1 heading-strip lesson (docs/m3/16): deleting
    body text loses recall.

    Rival + confidence (Task 3b/4): a tie, a close contest (the
    runner-up scored >= 2), or any subject-test override records
    the rival and caps confidence at medium (the caller applies
    the cap) — a tie is never high-confidence (taxonomy §5.3).
    A clean win (margin >= 2 over a runner-up below 2) records
    no rival. ``score`` is the keyword winner's score (0 when no
    keyword matched); an override can therefore return a label
    with score 0, which the caller must not overwrite with label
    inheritance.

    ``m2c-rules-4`` only: after keyword scoring, the
    secrecy-duty gate (``_apply_v4_confidentiality_gate``) removes
    the bare ``confidential`` stem's credit when the clause states
    no secrecy duty, and the indemnity subject test
    (``_subject_override`` with ``indemnity_test=True``) may
    override the keyword winner. Both are gated on the v4
    patterns object, so every older version keeps exactly its
    recorded behaviour.

    ``m2c-rules-5`` only: the same shape with the widened duty
    list — ``_apply_v5_confidentiality_gate`` (``_SECRECY_DUTY_RE_V5``)
    and the indemnity subject test reading the v5 regex for its
    ordering guard — gated on the v5 patterns object. Keyword
    arithmetic is identical under v4 and v5; only the duty regex
    differs.

    ``m2c-rules-7`` only: the same shape with the v6 gate
    (``_apply_v7_confidentiality_gate``, same regex) PLUS the
    prohibition-duty conjunction credit
    (``_apply_v6_prohibition_credit``, preserved unchanged) PLUS
    the paraphrase-duty credit (``_apply_v7_paraphrase_credit``)
    — gated on the v7 patterns object. Keyword arithmetic is
    identical under v6 and v7; only the credit step differs. M1
    runs first, then M7; the two are disjoint by condition 2 (a
    clause M1 credited has a non-empty matched list, so M7 does
    not fire on it). When the label rests solely on either
    credit, the return is ``(label, score, runner-up,
    True)``: the ``True`` is a sole-credit flag, not a subject
    override — it drives the medium cap in ``segment_document``
    (which caps confidence whenever ``overridden`` is True) and
    the runner-up is recorded as the rival even though its score
    is below the usual rival threshold (docs/m3/41 §3.2).
    """
    body = operative_text(content, heading)
    text = content.lower()
    rules = (
        _KEYWORD_RULES_V7
        if patterns is _KEYWORD_PATTERNS_V7
        else _KEYWORD_RULES_V6
        if patterns is _KEYWORD_PATTERNS_V6
        else _KEYWORD_RULES_V5
        if patterns is _KEYWORD_PATTERNS_V5
        else _KEYWORD_RULES_V4
        if patterns is _KEYWORD_PATTERNS_V4
        else _KEYWORD_RULES_V2
        if patterns is _KEYWORD_PATTERNS_V2
        else _KEYWORD_RULES_V1
        if patterns is _KEYWORD_PATTERNS_V1
        else _KEYWORD_RULES
    )
    scored = _score_types(heading, body, patterns, rules)
    credit_fired = False
    if patterns is _KEYWORD_PATTERNS_V7:
        _apply_v7_confidentiality_gate(scored, heading, body, patterns, rules, text)
        # After the v7 gate, before winner selection
        # (docs/m3/41 §3.2, docs/m3/42 §2): the v6 conjunction
        # credit runs first (M1, preserved unchanged), then the
        # v7 paraphrase credit (M7). The two are disjoint by
        # condition 2 — M1's marker makes the matched list
        # non-empty, so M7 cannot stack on an M1-credited clause.
        credit_fired = _apply_v6_prohibition_credit(scored, text)
        if _apply_v7_paraphrase_credit(scored, text) is not None:
            credit_fired = True
    elif patterns is _KEYWORD_PATTERNS_V6:
        _apply_v6_confidentiality_gate(scored, heading, body, patterns, rules, text)
        # After the v6 gate, before winner selection
        # (docs/m3/38 §3.2): the conjunction credit is the only
        # v6 step that creates credit.
        credit_fired = _apply_v6_prohibition_credit(scored, text)
    elif patterns is _KEYWORD_PATTERNS_V5:
        _apply_v5_confidentiality_gate(scored, heading, body, patterns, rules, text)
    elif patterns is _KEYWORD_PATTERNS_V4:
        _apply_v4_confidentiality_gate(scored, heading, body, patterns, rules, text)
    best_index = 0
    best_key: tuple[int, int, int] = (0, 0, 0)
    for index, row in enumerate(scored):
        key = (row["score"], row["heading_hit"], -index)
        if key > best_key:
            best_key = key
            best_index = index
    winner = scored[best_index]["type"]
    winner_score = scored[best_index]["score"]
    override = _subject_override(
        text,
        winner,
        scored,
        indemnity_test=(
            patterns is _KEYWORD_PATTERNS_V4
            or patterns is _KEYWORD_PATTERNS_V5
            or patterns is _KEYWORD_PATTERNS_V6
            or patterns is _KEYWORD_PATTERNS_V7
        ),
        duty_re=(
            _SECRECY_DUTY_RE_V5
            if patterns is _KEYWORD_PATTERNS_V5
            or patterns is _KEYWORD_PATTERNS_V6
            or patterns is _KEYWORD_PATTERNS_V7
            else _SECRECY_DUTY_RE
        ),
    )
    if override is not None and override != winner:
        return override, winner_score, winner, True
    label = override if override is not None else winner
    runner: dict[str, Any] | None = None
    for index, row in enumerate(scored):
        if index == best_index:
            continue
        if runner is None or (row["score"], row["heading_hit"], -index) > (
            runner["score"],
            runner["heading_hit"],
            -runner["index"],
        ):
            runner = {**row, "index": index}
    rival: str | None = None
    if winner_score == 0:
        rival = None
    elif runner is not None and (runner["score"] == winner_score or runner["score"] >= 2):
        rival = runner["type"]
    if credit_fired and label == "confidentiality":
        # Sole-credit win (docs/m3/38 §3.2 / docs/m3/41 §3.2
        # confidence treatment): the label rests entirely on a
        # credit (the v6 prohibition credit or the v7 paraphrase
        # credit), so cap confidence at medium and record the
        # runner-up as the rival. The cap is driven by returning True in the
        # overridden position — ``segment_document`` caps at
        # medium whenever it is True — and the rival is the best
        # other row when it scored at least 1 (a 0-scoring row is
        # no contest, so no rival is recorded for it, but the
        # medium cap still applies). This branch is reached only
        # when the subject test did NOT override to another
        # label: a combined clause the indemnity test wins (H6)
        # already returned above with the keyword winner as rival.
        if runner is not None and runner["score"] >= 1:
            rival = runner["type"]
        return label, winner_score, rival, True
    return label, winner_score, rival, False


def _top_level_number(clause_number: str | None) -> str | None:
    """Top-level component of a number ("1" for "1", "1.1", "1.1(a)";
    "A" for "A", "A.1", "A.1(a)")."""
    if clause_number is None:
        return None
    match = re.match(r"([A-Za-z]|\d+)", clause_number)
    return match.group(1) if match else None


#: A leading number/label prefix on a heading line ("3. ",
#: "Clause 1: ", "16. ") — stripped before the heading test so
#: the dot in the number is not read as a sentence terminator.
_HEADING_LIKE_PREFIX_RE = re.compile(
    r"^\s*(clause|article|section)?\s*\d+(\.\d+)*\.?\s*:?\s*", re.IGNORECASE
)
#: A sentence terminator: ".", "!" or "?" followed by whitespace
#: or end of text. A paragraph clause always has one; a heading
#: line ("Clause 1: General Provisions", "TERM AND RENEWAL")
#: never does.
_SENTENCE_TERMINATOR_RE = re.compile(r"[.!?](\s|$)")


def _is_heading_like_block(block_text: str) -> bool:
    """True when a paragraph block is really a heading line, not a
    clause: a single short line with no sentence in it. The
    discriminator that keeps the paragraph split from splitting
    continuations: in the m2c title-case fixture the trailing
    block "Clause 1: General Provisions" is a section label, not
    a clause, while every R2 DEV gold paragraph is a full
    sentence ending in "."."""
    text = block_text.strip()
    if "\n" in text or len(text) > 80:
        return False
    text = _HEADING_LIKE_PREFIX_RE.sub("", text, count=1).strip()
    return not _SENTENCE_TERMINATOR_RE.search(text)


def _paragraph_blocks(
    region_start: int,
    region_end: int,
    lines: list[tuple[int, int, str]],
    skip_blank_starts: frozenset[int] = frozenset(),
) -> list[tuple[int, int]]:
    """Blank-line-separated non-empty line blocks in
    ``[region_start, region_end)``. Each block is ``(start, end)``
    covering its non-blank lines (the caller trims whitespace at
    the edges, so a trailing blank line in a block is harmless).
    A blank line whose start is in ``skip_blank_starts`` does not
    end a block (``m2c-rules-3`` page-boundary guard: a blank line
    that is only the ``join_pages`` artefact is not a paragraph
    break — audit F4)."""
    blocks: list[tuple[int, int]] = []
    block_start: int | None = None
    block_end: int | None = None
    for line_start, line_end, line in lines:
        if line_start < region_start or line_start >= region_end:
            continue
        if not line.strip() and line_start in skip_blank_starts:
            continue
        if line.strip():
            if block_start is None:
                block_start = line_start
            block_end = line_end
        elif block_start is not None:
            blocks.append((block_start, block_end if block_end is not None else line_start))
            block_start = None
            block_end = None
    if block_start is not None:
        blocks.append((block_start, block_end if block_end is not None else region_end))
    return blocks


def _is_clean_paragraph_break(prev_text: str, next_text: str) -> bool:
    """True when a blank-line break between two blocks is a real
    paragraph break, not a line wrap: the previous block ends a
    sentence (terminal punctuation, ignoring a closing quote or
    parenthesis) and the next block starts a new sentence (a
    capital letter or digit, ignoring an opening quote or
    parenthesis). A blank line inside a sentence — "limited to
    250,000 / it was advised that such loss was possible" (m2a
    dev-service-01 4.2), "during business / hours, shall fix"
    (m2b support-01 c01), "an event / outside its reasonable
    control" (m2b supply-01 5.1) — is a wrap, and splitting
    there breaks a single gold clause."""
    prev = prev_text.strip().rstrip("\"'”’)]").rstrip()
    if not prev or prev[-1] not in ".!?":
        return False
    nxt = next_text.strip().lstrip("\"'“‘(").lstrip()
    return bool(nxt) and (nxt[0].isupper() or nxt[0].isdigit())


def _is_different_provision(
    block_text: str,
    heading: str | None,
    first_label: str | None,
) -> bool:
    """True when a continuation paragraph is a genuinely different
    provision from the region's first paragraph (numbered
    documents only): on its own it classifies to a real label
    (keyword winner score >= 2) different from the first
    paragraph's label. No score bar on the first paragraph: a
    provision whose first paragraph carries no keyword at all —
    R2 service-01 15.2 severability, which scores 0 — is still a
    provision, and its transfer continuation is still a different
    one; the continuation's own score >= 2 is the signal. The bar
    is what keeps R1 franchise-01 3.1 whole (second paragraph
    scores payment 2, same as the first) and m2a dev-supply-01
    c03/c06 whole (continuations score 0–1), while letting R2
    franchise-01 16.2 split off (assignment 2 vs warranties 1)."""
    if first_label is None:
        return False
    label, score, _rival, _overridden = _classify_v2(heading, block_text)
    return score >= 2 and label != first_label


def _expand_paragraph_regions(
    regions: list[tuple[int, int, _Boundary | None]],
    text: str,
    lines: list[tuple[int, int, str]],
    ambiguous_lines: set[int],
    page_boundary_blank_starts: frozenset[int] = frozenset(),
) -> list[tuple[int, int, _Boundary | None]]:
    """Split a region into one clause per blank-line-separated
    paragraph (``m2c-rules-2`` only).

    The R2 DEV corpus (workstream B) numbers paragraphs as
    clauses: an unnumbered DOCX section under an ALL-CAPS heading
    holds several paragraph clauses (saas-01: 17 sections, 35
    gold clauses), and a numbered sub-clause can hold a second
    paragraph that gold numbers as the next sub-clause
    (franchise-01 16.1 warranties + 16.2 assignment). The v1
    segmenter emits one clause per section, so those paragraphs
    were never measured at all (overlap 1.00, inexact span).

    Rules: only regions with a real (non-marker) boundary; never
    a region containing an ambiguous line (ambiguous regions do
    not split, by design); never the whole-document fallback
    region. A heading-like block (single short line, no sentence
    in it — "Clause 1: General Provisions", "TERM AND RENEWAL")
    is not a clause: it attaches to the next paragraph as its
    heading, or, if it is the last block, merges backward into
    the previous clause (the v1 behaviour — the label line was
    part of that clause's text). A continuation paragraph gets a
    synthetic boundary with no number and no heading unless a
    heading-like block precedes it — the number is not in the
    text, so it is not fabricated (gold calls it 16.2; the
    evaluation matches spans, not numbers) — at the region's
    depth, so the parent stack treats it as a sibling of the
    first paragraph.

    Two guards keep the split from breaking the older corpora,
    whose gold convention is one clause per section, not per
    paragraph: (1) a blank line splits only at a clean sentence
    boundary (``_is_clean_paragraph_break``) — a wrap inside a
    sentence never splits; (2) in a document that HAS numbered
    boundaries, a clean-sentence continuation splits only when
    it is a genuinely different provision
    (``_is_different_provision``) — a second paragraph of the
    same provision stays part of its clause. In a document with
    no numbered boundaries at all (saas-01), every clean
    sentence boundary splits, because paragraphs are the only
    clause unit the document has.
    """
    has_numbered = any(boundary is not None and boundary.numbered for _, _, boundary in regions)
    expanded: list[tuple[int, int, _Boundary | None]] = []
    for region_start, region_end, boundary in regions:
        if (
            boundary is None
            or boundary.is_marker
            or any(region_start <= ls < region_end for ls in ambiguous_lines)
        ):
            expanded.append((region_start, region_end, boundary))
            continue
        blocks = _paragraph_blocks(region_start, region_end, lines, page_boundary_blank_starts)
        if len(blocks) < 2 or all(_is_heading_like_block(text[s:e]) for s, e in blocks):
            expanded.append((region_start, region_end, boundary))
            continue
        # Groups: (start, end, heading-or-None), one per paragraph.
        groups: list[tuple[int, int, str | None]] = []
        pending: tuple[int, int, str] | None = None
        prev_block_text: str | None = None
        first_label: str | None = None
        for block_start, block_end in blocks:
            block_text = text[block_start:block_end]
            if _is_heading_like_block(block_text):
                if pending is None:
                    pending = (block_start, block_end, block_text.strip())
                else:
                    pending = (
                        pending[0],
                        block_end,
                        text[pending[0] : block_end].strip(),
                    )
                continue
            if pending is not None:
                group_start, group_heading = pending[0], pending[2]
                pending = None
            else:
                group_start, group_heading = block_start, None
            if not groups:
                groups.append((group_start, block_end, group_heading))
                first_label, _score, _rival, _overridden = _classify_v2(
                    boundary.heading, block_text
                )
            elif (
                prev_block_text is not None
                and _is_clean_paragraph_break(prev_block_text, block_text)
                and (
                    not has_numbered
                    or _is_different_provision(block_text, group_heading, first_label)
                )
            ):
                groups.append((group_start, block_end, group_heading))
            else:
                # Continuation of the current paragraph: extend it.
                start, end, heading = groups[-1]
                groups[-1] = (start, block_end, heading)
            prev_block_text = block_text
        if pending is not None and groups:
            # Trailing heading-like block(s): merge backward.
            start, end, heading = groups[-1]
            groups[-1] = (start, pending[1], heading)
        if not groups:
            expanded.append((region_start, region_end, boundary))
            continue
        expanded.append((region_start, groups[0][1], boundary))
        for group_start, group_end, group_heading in groups[1:]:
            expanded.append(
                (
                    group_start,
                    group_end,
                    _Boundary(
                        line_start=group_start,
                        clause_number=None,
                        heading=group_heading,
                        depth=boundary.depth,
                        numbered=False,
                    ),
                )
            )
    return expanded


#: Sentence terminators, for the sentence count (a terminator
#: followed by whitespace or end of text).
_SENTENCE_COUNT_RE = re.compile(r"[.!?]+(?=\s|$)")
#: A leading clause number on one line (``1.``, ``1.1(a)``) — not
#: a sentence, so it is stripped before counting.
_NUMBERED_PREFIX_RE = re.compile(r"^\d+(?:\.\d+)*(?:\([a-z]\))?[.)]\s*")
#: U2 long-clause bar and minimum clause count (docs/m3/28 §5):
#: a clause at least this many times the document median (length
#: or sentence count), assessed only with at least this many
#: clauses in the document.
_U2_LONG_RATIO = 3.0
_U2_MIN_CLAUSES = 4


def _sentence_count(text: str) -> int:
    """Sentence count by terminator: a ``.``/``!``/``?`` followed by
    whitespace or end of text. A leading clause number (``1.``) is
    not a sentence, so the numbered prefix of each line is stripped
    before counting. Deterministic; abbreviations count as sentences,
    which only ever over-counts. Identical to
    ``segmentation_quality._sentence_count`` — the two must agree,
    because the workstream-D diagnostic recomputes the same U2/U8
    signals from the stored text."""
    stripped = [_NUMBERED_PREFIX_RE.sub("", line) for line in text.splitlines()]
    return len(_SENTENCE_COUNT_RE.findall("\n".join(stripped)))


def _clause_text_blocks(clause_text: str, clause_start: int) -> list[tuple[int, str]]:
    """Blank-line-separated blocks of one clause's text, as
    ``(start_offset, text)`` in joined-text coordinates. Identical
    to ``segmentation_quality._paragraph_blocks``: the same split
    the D diagnostic uses for U9/U10, so the flags agree with it."""
    blocks: list[tuple[int, str]] = []
    offset = clause_start
    for part in clause_text.split("\n\n"):
        blocks.append((offset, part))
        offset += len(part) + 2  # the "\n\n" separator
    return blocks


def _is_heading_shaped(line: str) -> bool:
    """True for a line shaped like a heading: numbered (with a
    capitalised or quoted rest — a lowercase rest is a wrapped
    continuation, not a heading), ALL-CAPS, or a lettered marker
    with a capitalised rest. The segmenter's own shape test, used
    by ``unrecognised_heading_lines``; the D diagnostic mirrors
    it as ``segmentation_quality._is_heading_shaped``."""
    stripped = line.strip()
    if not stripped:
        return False
    numbered = _NUMBERED_RE.match(stripped)
    if numbered:
        rest = numbered.group(2).strip()
        return bool(rest) and (rest[0].isupper() or rest[0] in ('"', "'"))
    if _UNNUMBERED_RE.match(stripped):
        return True
    sub = _SUBCLAUSE_RE.match(stripped)
    return bool(sub and sub.group(3).strip() and sub.group(3).strip()[0].isupper())


def _uncertainty_flags_for_clause(
    clause: SegmentedClause,
    text: str,
    lines: list[tuple[int, int, str]],
    ambiguous_lines: set[int],
    page_start_set: set[int],
    median_len: float,
    median_sents: float,
    clause_count: int,
) -> tuple[str, ...]:
    """The U1–U10 uncertainty flags (docs/m3/28 §5, audit §6) for
    one clause, ``m2c-rules-3`` only. Every definition mirrors the
    workstream-D diagnostic (``segmentation_quality.diagnose``)
    signal-for-signal, so the segmenter's flags and the
    diagnostic's recomputation agree clause-for-clause:

    - U1: a clean-sentence single-newline joint inside the clause
      (``_is_clean_paragraph_break`` on adjacent lines; a blank
      line between the lines is a paragraph break, a next line
      starting at a page start is a page break).
    - U2: length or sentence count >= 3.0x the document median
      (assessed only with >= 4 clauses).
    - U3: an ALL-CAPS heading with U1 joints beneath it.
    - U5: the clause spans a page break.
    - U6: an ambiguous boundary inside the region
      (``clause.ambiguous`` — the segmenter's own rule, identical
      to the diagnostic's "weak line with more content after it").
    - U7: a weak-boundary line inside the clause, with more
      content after it, other than the clause's own opening line.
    - U8: type ``other`` + low confidence + more than one
      sentence.
    - U9: a heading-like block after the first blank-line block
      of the clause's text (blocks starting at a page start are
      page continuations, not paragraphs).
    - U10: a later blank-line block that stayed whole under the
      same-label guard (clean joint, not a different provision).

    Two deliberate deviations from the diagnostic, both
    documented in docs/m3/28 §5: the flags use the segmenter's
    own ``_is_heading_like_block`` (which strips a "Clause 1:"
    prefix before testing for a sentence — the diagnostic's
    mirror does not, so it misses a block like "Clause 1. General
    Provisions"), and the U10 joint test guards empty blocks
    (the diagnostic indexes ``splitlines()[-1]`` / ``[0]``
    unguarded and raises on an empty interior block)."""
    flags: list[str] = []
    cls_lines = [
        (start, end, line)
        for start, end, line in lines
        if clause.start_char <= start < clause.end_char
    ]
    has_u1 = False
    for (prev_start, _pe, prev_line), (next_start, _ne, next_line) in zip(
        cls_lines, cls_lines[1:], strict=False
    ):
        if next_start in page_start_set:
            continue
        gap = text[prev_start:next_start]
        if "\n\n" in gap:
            continue
        if _is_clean_paragraph_break(prev_line, next_line):
            has_u1 = True
            break
    if has_u1:
        flags.append("U1")
    if clause_count >= _U2_MIN_CLAUSES:
        length = len(clause.text_content)
        sents = _sentence_count(clause.text_content)
        len_ratio = length / median_len if median_len else 0.0
        sent_ratio = sents / median_sents if median_sents else 0.0
        if max(len_ratio, sent_ratio) >= _U2_LONG_RATIO:
            flags.append("U2")
    heading = (clause.heading or "").strip()
    if has_u1 and heading and _UNNUMBERED_RE.match(heading):
        flags.append("U3")
    if clause.end_page > clause.start_page:
        flags.append("U5")
    if clause.ambiguous:
        flags.append("U6")
    last_content_start = clause.start_char
    for line_start, _le, line in cls_lines:
        if line.strip():
            last_content_start = line_start
    if any(clause.start_char < ls < last_content_start for ls in ambiguous_lines):
        flags.append("U7")
    if (
        clause.clause_type == "other"
        and clause.classification_confidence == "low"
        and _sentence_count(clause.text_content) > 1
    ):
        flags.append("U8")
    blocks = _clause_text_blocks(clause.text_content, clause.start_char)
    if any(
        _is_heading_like_block(block_text)
        for block_start, block_text in blocks[1:]
        if block_start not in page_start_set
    ):
        flags.append("U9")
    if len(blocks) >= 2:
        first_label, _score, _rival, _overridden = _classify_v2(clause.heading, blocks[0][1])
        for index in range(1, len(blocks)):
            block_start, block_text = blocks[index]
            if block_start in page_start_set:
                continue
            prev_lines = blocks[index - 1][1].splitlines()
            block_lines = block_text.splitlines()
            if not prev_lines or not block_lines:
                continue
            if _is_clean_paragraph_break(prev_lines[-1], block_lines[0]) and not (
                _is_different_provision(block_text, clause.heading, first_label)
            ):
                flags.append("U10")
                break
    return tuple(flags)


def _attach_uncertainty_flags(
    clauses: list[SegmentedClause],
    text: str,
    lines: list[tuple[int, int, str]],
    ambiguous_lines: set[int],
    joined: JoinedDocument,
) -> list[SegmentedClause]:
    """Attach the U1–U10 flags to every clause (``m2c-rules-3``
    only). Pure: returns new ``SegmentedClause`` rows with
    ``uncertainty_flags`` set; the input rows are unchanged.
    Document medians for U2 are computed once over all clauses."""
    if not clauses:
        return clauses
    lengths = [len(clause.text_content) for clause in clauses]
    sent_counts = [_sentence_count(clause.text_content) for clause in clauses]
    median_len = statistics.median(lengths)
    median_sents = statistics.median(sent_counts)
    page_start_set = {start for _page, start in joined.page_starts}
    return [
        replace(
            clause,
            uncertainty_flags=_uncertainty_flags_for_clause(
                clause,
                text,
                lines,
                ambiguous_lines,
                page_start_set,
                median_len,
                median_sents,
                len(clauses),
            ),
        )
        for clause in clauses
    ]


def summarize_uncertainty(clauses: list[SegmentedClause]) -> dict[str, list[int]]:
    """Flag → clause ordinals carrying it, for one segmentation
    (``m2c-rules-3`` rows; older versions carry no flags, so the
    result is empty). Pure; the ordinals are sorted."""
    summary: dict[str, list[int]] = {}
    for clause in clauses:
        for flag in clause.uncertainty_flags:
            summary.setdefault(flag, []).append(clause.ordinal)
    for ordinals in summary.values():
        ordinals.sort()
    return summary


def unrecognised_heading_lines(text: str, clauses: list[SegmentedClause]) -> list[tuple[int, str]]:
    """Heading-shaped lines that produced no clause boundary (U4,
    docs/m3/28 §5), as ``(line_start_offset, line_text)``. The
    document-level companion to the per-clause flags: U4 has no
    clause to attach to, so it is exposed as a pure function over
    the segmentation output. Mirrors the D diagnostic's U4:
    heading-shaped lines (``_is_heading_shaped`` or
    ``_is_title_like``) minus recognised boundary lines (a clause
    starts there, or the line is the containing clause's own
    boundary line — its number equals the clause's number, or its
    lettered marker is the suffix of the clause's number), minus
    the first-content ALL-CAPS title line (a document title, not
    a section heading). Pure."""
    lines = _line_spans(text)
    first_content_idx = next(
        (idx for idx, (_s, _e, line) in enumerate(lines) if line.strip()), None
    )
    clause_starts = {clause.start_char for clause in clauses}

    def containing_clause(line_start: int) -> SegmentedClause | None:
        for clause in clauses:
            if clause.start_char <= line_start < clause.end_char:
                return clause
        return None

    def is_recognised(line_start: int, line: str) -> bool:
        if line_start in clause_starts:
            return True
        clause = containing_clause(line_start)
        if clause is None or not clause.clause_number:
            return False
        numbered = _NUMBERED_RE.match(line.strip())
        if numbered and numbered.group(1) == clause.clause_number:
            return True
        sub = _SUBCLAUSE_RE.match(line.strip())
        if sub:
            marker = f"({sub.group(1)})" if sub.group(1) else f"{sub.group(2)}."
            if clause.clause_number.endswith(marker):
                return True
        return False

    result: list[tuple[int, str]] = []
    for idx, (start, _end, line) in enumerate(lines):
        if idx == first_content_idx and _UNNUMBERED_RE.match(line.strip()):
            continue
        if _is_heading_shaped(line) or _is_title_like(line.strip()):
            if not is_recognised(start, line):
                result.append((start, line.strip()))
    return result


def _is_heading_only_region(boundary: _Boundary | None, content: str) -> bool:
    """True when a region is a lone heading line with no body under
    it (docs/m2/02 §3.4) — not a clause. A single-line region whose
    heading is ALL-CAPS (``1. DEFINITIONS``, ``TERM``) has no
    operative content; a single line that carries body text after
    its number (``1.1 Short clause.``) is a real clause."""
    if boundary is None or "\n" in content:
        return False
    if boundary.numbered:
        return boundary.heading is not None and bool(_UNNUMBERED_RE.match(boundary.heading))
    return boundary.heading is not None and boundary.clause_number is None


def segment_document(
    pages: list[Any], classifier_version: str = CLASSIFIER_VERSION
) -> list[SegmentedClause]:
    """Segment one document version's pages into clauses.

    Deterministic: the same pages always produce the same clauses.
    Returns [] for an empty document (no text at all). Titles,
    recitals, and lone headings are not clauses and are dropped; a
    document with no boundaries at all is one clause covering the
    whole text.

    ``classifier_version`` selects the rule set: ``"m2a-rules-2"``
    (the default, FROZEN — every existing evaluation harness calls
    with no argument and keeps measuring the frozen baseline),
    ``"m2c-rules-1"`` (preserved — historical evaluations re-run
    under it by name), ``"m2c-rules-2"`` (preserved — historical
    evaluations re-run under it by name), ``"m2c-rules-3"``
    (preserved — historical evaluations re-run under it by name),
    ``"m2c-rules-4"`` (preserved — historical evaluations re-run
    under it by name), ``"m2c-rules-5"`` (preserved — historical
    evaluations re-run under it by name), ``"m2c-rules-6"``
    (preserved — historical evaluations re-run under it by name),
    or ``"m2c-rules-7"`` (``ACTIVE_CLASSIFIER_VERSION``; the
    production service passes it explicitly). Any other value raises
    ValueError. The frozen rule set is never edited: all m2c-rules-1
    behaviour is branched on ``new_rules``, all m2c-rules-2 behaviour
    on ``new_rules_v2``, all m2c-rules-3 behaviour on ``new_rules_v3``,
    all m2c-rules-4 behaviour on ``new_rules_v4``, all m2c-rules-5
    behaviour on ``new_rules_v5``, all m2c-rules-6 behaviour on
    ``new_rules_v6``, all m2c-rules-7 behaviour on ``new_rules_v7``.
    """
    if classifier_version not in KNOWN_CLASSIFIER_VERSIONS:
        raise ValueError(f"unknown classifier version: {classifier_version!r}")
    # v1 features (lettered headings, title-case headings,
    # section-body clauses, parent-first inheritance) are shared by
    # v1, v2, v3, v4, v5, v6 and v7; v2 adds its own behaviour on top,
    # v3 adds the page-boundary guard + uncertainty flags on top
    # of v2, v4 adds the classification mechanisms (docs/m3/35 §2)
    # on top of v3, v5 widens the v4 secrecy-duty list
    # (docs/m3/37 §2) on top of v4, v6 adds the
    # prohibition-duty conjunction credit (docs/m3/40 §2) on top
    # of v5, and v7 adds the paraphrase-duty credit (docs/m3/42 §2)
    # on top of v6. The frozen path (neither flag) is untouched.
    new_rules = classifier_version in (
        CLASSIFIER_VERSION_V1,
        CLASSIFIER_VERSION_V2,
        CLASSIFIER_VERSION_V3,
        CLASSIFIER_VERSION_V4,
        CLASSIFIER_VERSION_V5,
        CLASSIFIER_VERSION_V6,
        ACTIVE_CLASSIFIER_VERSION,
    )
    new_rules_v2 = classifier_version in (
        CLASSIFIER_VERSION_V2,
        CLASSIFIER_VERSION_V3,
        CLASSIFIER_VERSION_V4,
        CLASSIFIER_VERSION_V5,
        CLASSIFIER_VERSION_V6,
        ACTIVE_CLASSIFIER_VERSION,
    )
    new_rules_v3 = classifier_version in (
        CLASSIFIER_VERSION_V3,
        CLASSIFIER_VERSION_V4,
        CLASSIFIER_VERSION_V5,
        CLASSIFIER_VERSION_V6,
        ACTIVE_CLASSIFIER_VERSION,
    )
    new_rules_v4 = classifier_version == CLASSIFIER_VERSION_V4
    new_rules_v5 = classifier_version == CLASSIFIER_VERSION_V5
    new_rules_v6 = classifier_version == CLASSIFIER_VERSION_V6
    new_rules_v7 = classifier_version == ACTIVE_CLASSIFIER_VERSION
    if new_rules_v7:
        patterns = _KEYWORD_PATTERNS_V7
    elif new_rules_v6:
        patterns = _KEYWORD_PATTERNS_V6
    elif new_rules_v5:
        patterns = _KEYWORD_PATTERNS_V5
    elif new_rules_v4:
        patterns = _KEYWORD_PATTERNS_V4
    elif new_rules_v2:
        patterns = _KEYWORD_PATTERNS_V2
    elif new_rules:
        patterns = _KEYWORD_PATTERNS_V1
    else:
        patterns = _KEYWORD_PATTERNS
    joined = join_pages(pages)
    text = joined.text
    if not text.strip():
        return []

    lines = _line_spans(text)
    first_content_idx = next(
        (idx for idx, (_s, _e, line) in enumerate(lines) if line.strip()), None
    )
    raw_boundaries: list[_Boundary] = []
    ambiguous_lines: set[int] = set()  # line starts that failed to split
    for idx, (line_start, _line_end, line) in enumerate(lines):
        boundary = _detect_boundary(
            line,
            line_start,
            idx,
            first_content_idx,
            new_rules=new_rules,
            lines=lines,
            new_rules_v2=new_rules_v2,
        )
        if boundary is not None:
            raw_boundaries.append(boundary)
        elif _is_weak_boundary_line(line):
            ambiguous_lines.add(line_start)
    boundaries = _attach_section_headings(raw_boundaries, lines, text, new_rules=new_rules)

    # Duplicate top-level numbers (on the boundaries that will become
    # clauses): ambiguous, do not split — the whole region stays one
    # clause (docs/m2/01 §4).
    seen_top_numbers: set[str] = set()
    live_boundaries: list[_Boundary] = []
    for boundary in boundaries:
        top = _top_level_number(boundary.clause_number)
        if (
            boundary.numbered
            and boundary.depth == 1
            and top is not None
            and top in seen_top_numbers
        ):
            ambiguous_lines.add(boundary.line_start)
            continue
        if boundary.numbered and boundary.depth == 1 and top is not None:
            seen_top_numbers.add(top)
        live_boundaries.append(boundary)
    boundaries = live_boundaries

    # Regions: one per boundary, each running to the next boundary's
    # effective start or to the end of the text. Text before the first
    # boundary (title, parties, recitals) is not a clause and is
    # dropped. With no boundaries at all, the whole document is one
    # region.
    regions: list[tuple[int, int, _Boundary | None]] = []
    if not boundaries:
        regions.append((0, len(text), None))
    else:
        for index, boundary in enumerate(boundaries):
            end = (
                boundaries[index + 1].effective_start if index + 1 < len(boundaries) else len(text)
            )
            regions.append((boundary.effective_start, end, boundary))

    # A trailing signature block ends the final clause (docs/m2/02
    # §3.2): truncate the last region at its first signature line.
    if regions:
        last_start, last_end, last_boundary = regions[-1]
        for line_start, _line_end, line in lines:
            if last_start <= line_start < last_end and _SIGNATURE_RE.match(line.strip()):
                regions[-1] = (last_start, line_start, last_boundary)
                break

    # m2c-rules-2: split a region into one clause per blank-line
    # paragraph (R2 DEV corpus shape — see _expand_paragraph_regions).
    # m2c-rules-3 adds the page-boundary guard (audit F4): a blank
    # line whose end is a page start is only the ``join_pages``
    # artefact, never a paragraph break. A genuine paragraph break
    # coinciding with a page end is unknowable from the text, so v3
    # under-segments there and flags the clause U5 instead.
    if new_rules_v2:
        boundary_blanks: frozenset[int] = frozenset()
        if new_rules_v3:
            page_start_set = {start for _page, start in joined.page_starts}
            boundary_blanks = frozenset(
                line_start
                for line_start, line_end, line in lines
                if not line.strip() and line_end in page_start_set
            )
        regions = _expand_paragraph_regions(regions, text, lines, ambiguous_lines, boundary_blanks)

    clauses: list[SegmentedClause] = []
    stack: list[tuple[int, int, bool]] = []  # (depth, ordinal, is_marker)
    for region_start, region_end, boundary in regions:
        # Trim the region to its non-whitespace content; the span
        # must equal exactly text[start:end].
        start = region_start
        while start < region_end and text[start].isspace():
            start += 1
        end = region_end
        while end > start and text[end - 1].isspace():
            end -= 1
        if start >= end:
            continue
        content = text[start:end]
        if _is_heading_only_region(boundary, content):
            continue

        if boundary is None:
            clause_number = None
            heading = None
            depth = 1
            numbered = False
            is_marker = False
        elif boundary.is_marker:
            # Lettered sub-clause: depth is parent depth + 1; the
            # number is the parent's number plus the marker. Sibling
            # markers share a parent, so pop any marker clauses
            # first — (b) nests under (a)'s parent, not under (a).
            while stack and stack[-1][2]:
                stack.pop()
            parent_depth, parent_ordinal = stack[-1][:2] if stack else (0, None)
            depth = parent_depth + 1
            if parent_ordinal is not None:
                parent_number = clauses[parent_ordinal].clause_number
                clause_number = (
                    f"{parent_number}{boundary.clause_number}"
                    if parent_number
                    else boundary.clause_number
                )
            else:
                clause_number = boundary.clause_number
            heading = boundary.attached_heading or boundary.heading
            numbered = False
            is_marker = True
        else:
            clause_number = boundary.clause_number
            heading = boundary.attached_heading or boundary.heading
            depth = boundary.depth
            numbered = boundary.numbered
            is_marker = False

        # Parent: nearest earlier clause with a smaller depth, in
        # the SAME section. In m2c-rules-1 a stack entry whose
        # top-level number differs from this clause's is skipped:
        # the depth stack otherwise makes the most recent depth-1
        # clause the parent of every later depth-2 clause, even
        # across sections (the M2-B licence 5.1–11.4 clauses all
        # pointed at the Article 4 section-body clause; the m2a
        # test-service-02 1.1–2.2 clauses all pointed at the
        # unnumbered SERVICES clause — and parent-first inheritance
        # then handed 2.2 the SERVICES delivery label). A clause
        # whose section heading attached to it has no parent row
        # (the heading is not a clause), so its parent is NULL —
        # exactly the gold parent_number rule (docs/m2/03 §3.3).
        # The frozen path keeps the old stack behaviour.
        while stack and stack[-1][0] >= depth:
            stack.pop()
        if new_rules:
            child_top = _top_level_number(clause_number)
            while (
                stack
                and child_top is not None
                and _top_level_number(clauses[stack[-1][1]].clause_number) != child_top
            ):
                stack.pop()
        parent_ordinal = stack[-1][1] if stack else None

        # A weak line only makes the region ambiguous when more
        # content follows it in the same region: a bare number on
        # the region's last line is a wrapped sentence fragment
        # ("... in the case of clause\n4."), not a failed split
        # attempt, so it must not force the clause to other/low.
        last_content_start = region_start
        for ls, _le, lt in lines:
            if region_start <= ls < region_end and lt.strip():
                last_content_start = ls
        region_ambiguous = any(
            region_start <= line_start < last_content_start for line_start in ambiguous_lines
        )
        if new_rules_v2:
            clause_type, score, rival, overridden = _classify_v2(heading, content, patterns)
        else:
            clause_type, score = _classify(heading, content, patterns)
            rival = None
            overridden = False
        if region_ambiguous:
            # Ambiguous region: do not split (already one region) and
            # do not force a label — one clause, low confidence, other.
            clause_type = "other"
            confidence = "low"
            rival = None
        elif score == 0 and not overridden:
            # No keyword signal: inherit a label (docs/m2/02 §3.5) —
            # a sub-clause that only elaborates its parent keeps the
            # parent's label. In m2c-rules-1 the PARENT comes first:
            # the frozen rule took the nearest earlier clause in the
            # same section, which is often a sibling with a different
            # label (research 4.2 inherited data_protection from its
            # sibling 4.1 instead of confidentiality from its parent
            # Article 4). A parent labelled ``other`` has no label
            # to pass on, so it falls through to the sibling rule.
            # Capped at medium: the evidence is second-hand.
            clause_type = "other"
            confidence = "low"
            inherited_from: SegmentedClause | None = None
            if new_rules and parent_ordinal is not None:
                parent_clause = clauses[parent_ordinal]
                parent_top = _top_level_number(parent_clause.clause_number)
                child_top = _top_level_number(clause_number)
                if (
                    parent_clause.clause_type != "other"
                    and parent_top is not None
                    and parent_top == child_top
                ):
                    inherited_from = parent_clause
            if inherited_from is not None:
                clause_type = inherited_from.clause_type
                confidence = (
                    "medium"
                    if inherited_from.classification_confidence in ("high", "medium")
                    else "low"
                )
            else:
                top = _top_level_number(clause_number)
                if top is not None:
                    for earlier in reversed(clauses):
                        if _top_level_number(earlier.clause_number) == top:
                            clause_type = earlier.clause_type
                            confidence = (
                                "medium"
                                if earlier.classification_confidence in ("high", "medium")
                                else "low"
                            )
                            break
        elif overridden or rival is not None:
            # m2c-rules-2: a subject-test override or a tie / close
            # contest is never high-confidence (taxonomy §5.3) — the
            # rival is recorded in ``secondary_candidate`` instead
            # of being silently resolved by taxonomy order.
            confidence = "medium"
        elif numbered:
            confidence = "high"
        else:
            confidence = "medium"

        ordinal = len(clauses)
        clauses.append(
            SegmentedClause(
                ordinal=ordinal,
                clause_number=clause_number,
                heading=heading,
                clause_type=clause_type,
                text_content=content,
                start_page=joined.page_of(start),
                end_page=joined.page_of(end - 1),
                start_char=start,
                end_char=end,
                classification_confidence=confidence,
                classifier_version=classifier_version,
                secondary_candidate=rival if new_rules_v2 else None,
                parent_ordinal=parent_ordinal,
                ambiguous=region_ambiguous,
            )
        )
        stack.append((depth, ordinal, is_marker))

    if new_rules_v3:
        clauses = _attach_uncertainty_flags(clauses, text, lines, ambiguous_lines, joined)

    return clauses


def validate_spans(clauses: list[SegmentedClause], text: str) -> None:
    """Fail closed on any span that cannot be verified against the
    concatenated text. Raises ValueError; never silently stores a
    span that does not reconstruct its exact supporting text."""
    total = len(text)
    for clause in clauses:
        if clause.start_char < 0 or clause.end_char > total:
            raise ValueError(f"clause {clause.ordinal}: span outside the document text")
        if clause.start_char >= clause.end_char:
            raise ValueError(f"clause {clause.ordinal}: empty or reversed span")
        if clause.text_content != text[clause.start_char : clause.end_char]:
            raise ValueError(f"clause {clause.ordinal}: text does not match its span")
        if clause.start_page < 1 or clause.end_page < clause.start_page:
            raise ValueError(f"clause {clause.ordinal}: invalid page range")
        if clause.clause_type not in CLAUSE_TYPES:
            raise ValueError(f"clause {clause.ordinal}: unknown clause type")
        if clause.classification_confidence not in CONFIDENCE_LEVELS:
            raise ValueError(f"clause {clause.ordinal}: unknown confidence level")

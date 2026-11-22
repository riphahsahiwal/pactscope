"""Deterministic segmentation-quality diagnostic (M3-C workstream D,
docs/m3/29).

A NON-LEGAL, structural check over one document version. It examines
the signals listed in the PDF-structure audit (docs/m3/25 §6, U1–U10)
that are computable from the segmenter's own inputs and outputs
today — the version-level joined text, the page map, and the stored
clauses — and returns a quality band plus the per-signal findings
with their exact evidence (clause ordinals, page numbers, offsets).
These are QUALITY INDICATORS, not proof that every clause has been
found: no completeness percentage is defined here (no denominator
exists), and nothing in this module is a legal assessment.

PURE functions: no I/O, no database, no network, no randomness, no
wall-clock. The same inputs always produce the same report. The
diagnostic consumes segmentation output, not version-specific
internals, so it works with any classifier version
(``m2c-rules-1``/``2``/``3`` — the version a segmentation was
produced with is carried through and reported, never assumed).

Band rules (set in writing before any measurement, docs/m3/29 §2):

- ``ok`` — at least one clause, and no signal fired. A clean
  structural read; still not a completeness guarantee.
- ``uncertain`` — at least one signal fired. The document's
  structure could not be fully resolved in that place; some
  provisions may not have been identified.
- ``incomplete-signals`` — the version has no clauses (not
  segmented yet, or empty text), so its structure could not be
  checked at all.

Thresholds (also set before measuring; ratios, never fixed cuts):

- U2 "long unbroken region": a clause whose character length is
  >= 3x the document's median clause length, or whose sentence
  count is >= 3x the document's median sentence count. Assessed
  only when the document has >= 4 clauses — with fewer, the median
  has no basis and the signal reports "not assessed" instead of a
  verdict.

Signals overlap by design (one weak line can fire both U6 and U7);
each signal is an indicator, not a separate count of missing
clauses. Contract text is untrusted data, never instructions: this
module only reads it.
"""

import re
import statistics
from dataclasses import dataclass, field

from app.services.segmentation import KNOWN_CLASSIFIER_VERSIONS

#: Quality bands (see the module docstring for the rules).
QUALITY_BAND_OK = "ok"
QUALITY_BAND_UNCERTAIN = "uncertain"
QUALITY_BAND_INCOMPLETE = "incomplete-signals"
QUALITY_BANDS = (QUALITY_BAND_OK, QUALITY_BAND_UNCERTAIN, QUALITY_BAND_INCOMPLETE)

#: A clause is "long" at this multiple of the document's own median
#: (U2). A ratio, never a fixed character cut: genuine single clauses
#: reach ~500 chars in DEV (docs/m3/25 §4, S5). Mirrors the
#: segmenter's ``_U2_LONG_RATIO`` (docs/m3/28 §5).
LONG_RATIO = 3.0

#: Minimum clause count for the U2 median to have a basis. Mirrors
#: the segmenter's ``_U2_MIN_CLAUSES``.
MIN_CLAUSES_FOR_MEDIAN = 4

#: Classifier versions whose segmenter applies the same-label
#: guard in the paragraph expansion, so U10 can be assessed. The
#: guard exists in ``m2c-rules-2`` and ``m2c-rules-3`` (v3 keeps the
#: v2 rules unchanged); v4 keeps the v3 paragraph-expansion rules
#: unchanged (classification-only delta; boundaries proven
#: identical v3 vs v4, docs/m3/35 §9); v5 keeps the v4
#: paragraph-expansion rules unchanged (classification-only delta;
#: boundaries proven identical v4 vs v5, docs/m3/37 §4); v6 keeps
#: the v5 paragraph-expansion rules unchanged
#: (classification-only delta; boundaries proven identical v5 vs
#: v6, docs/m3/40 §4); v7 keeps the v6 paragraph-expansion rules
#: unchanged (classification-only delta; boundaries proven
#: identical v6 vs v7, docs/m3/42 §4). Older versions have no guard to decline.
SAME_LABEL_GUARD_VERSIONS = (
    "m2c-rules-2",
    "m2c-rules-3",
    "m2c-rules-4",
    "m2c-rules-5",
    "m2c-rules-6",
    "m2c-rules-7",
)

#: Classifier versions whose segmenter computes per-clause
#: uncertainty flags (``SegmentedClause.uncertainty_flags``,
#: docs/m3/28 §5). Only for these versions are supplied flags
#: authoritative in :func:`diagnose`; older versions carry no flags.
#: v4 computes flags identically to v3 (classification-only delta;
#: U10 proven identical v3 vs v4, docs/m3/35 §9); v5 computes flags
#: identically to v4 (classification-only delta; U10 proven identical
#: v4 vs v5, docs/m3/37 — workstream C probe; U8 differs legitimately
#: on fixed clauses); v6 computes flags identically to v5
#: (classification-only delta; U10 proven identical v5 vs v6,
#: docs/m3/40 — workstream C probe; U8 differs legitimately on
#: fixed clauses); v7 computes flags identically to v6
#: (classification-only delta; U10 proven identical v6 vs v7,
#: docs/m3/42 — workstream C2 probe; U8 differs legitimately on
#: fixed clauses).
FLAG_VERSIONS = ("m2c-rules-3", "m2c-rules-4", "m2c-rules-5", "m2c-rules-6", "m2c-rules-7")

#: Evidence lists are capped per signal so one pathological document
#: cannot blow up the response; the cap is deterministic (first N in
#: document order) and the detail string says when it applied.
MAX_EVIDENCE_PER_SIGNAL = 25

#: The plain-language limitation statement, per band. The viewer
#: renders the statement for the band the diagnostic returned;
#: nothing here claims a completeness percentage or a legal
#: conclusion.
LIMITATION_STATEMENTS = {
    QUALITY_BAND_OK: (
        "No structural uncertainty signals were found in this "
        "segmentation. This is a structural check only — it does not "
        "assess whether every provision was found, and it is not a "
        "legal assessment."
    ),
    QUALITY_BAND_UNCERTAIN: (
        "The structure of this document could not be fully resolved. "
        "Some provisions may not have been identified, so the absence "
        "of a potential issue is not evidence that the contract is "
        "safe. This is a structural check only, not a legal "
        "assessment. Review the document text directly."
    ),
    QUALITY_BAND_INCOMPLETE: (
        "This document has not been segmented yet, so its structure "
        "could not be checked. No conclusion can be drawn from the "
        "absence of clauses or of potential issues. This is a "
        "structural check only, not a legal assessment."
    ),
}

# --- Line-shape mirrors -------------------------------------------------
# These mirror the segmenter's own rules (segmentation.py) so the
# diagnostic can recognise the same shapes from the stored text
# without depending on the segmenter's private helpers: the
# diagnostic must keep working if workstream C refactors them.
# They are checked against the segmenter by the unit tests, not by
# import.

#: ALL-CAPS heading line (mirrors ``_UNNUMBERED_RE``).
_ALL_CAPS_RE = re.compile(r"^[A-Z][A-Z0-9 ,&/()'\-]{2,79}$")
#: Numbered heading line (mirrors ``_NUMBERED_RE``).
_NUMBERED_RE = re.compile(
    r"^(?:(?:Clause|Section|Article)\s+)?"
    r"(\d+(?:\.\d+)*(?:\([a-z]\))?)[.)]?\s*[:.\-–—]?\s+(.+)$"
)
#: A numbered line whose number is followed by "." or ")" (mirrors
#: ``_NUMBERED_PUNCT_RE``) — a genuine numbered line, as opposed to
#: a wrapped continuation that merely starts with a digit.
_NUMBERED_PUNCT_RE = re.compile(
    r"^(?:(?:Clause|Section|Article)\s+)?\d+(?:\.\d+)*(?:\([a-z]\))?[.)]"
)
#: A bare number line (mirrors ``_BARE_NUMBER_RE``).
_BARE_NUMBER_RE = re.compile(r"^\d+[.)]\s*$")
#: A lettered sub-clause marker (mirrors ``_SUBCLAUSE_RE``).
_SUBCLAUSE_RE = re.compile(r"^(?:\(([a-z])\)|([a-z])\.)\s+(.+)$")
#: Sentence terminators, for the sentence count (a terminator
#: followed by whitespace or end of text).
_SENTENCE_RE = re.compile(r"[.!?]+(?=\s|$)")
#: A sentence terminator inside a heading-like block (mirrors
#: ``_SENTENCE_TERMINATOR_RE``).
_BLOCK_SENTENCE_RE = re.compile(r"[.!?](\s|$)")

#: "Clause 1:"-style prefix stripped before the heading-like test
#: (mirrors the segmenter's ``_HEADING_LIKE_PREFIX_RE``): a block
#: like "Clause 1: General Provisions" is a heading line, not a
#: clause, even though it contains a number and a colon.
_HEADING_LIKE_PREFIX_RE = re.compile(
    r"^\s*(clause|article|section)?\s*\d+(\.\d+)*\.?\s*:?\s*", re.IGNORECASE
)

_TITLE_SMALL_WORDS = frozenset(
    {"of", "and", "the", "for", "to", "in", "on", "with", "by", "from", "at", "as"}
)


def _is_title_like(text: str) -> bool:
    """Mirror of the segmenter's title-like test (docs/m2/01 §14):
    1–5 words, each capitalised (or a small word / bare number), no
    terminal punctuation, at most 80 characters."""
    stripped = text.strip()
    if not stripped or len(stripped) > 80:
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
        if clean.lower() in _TITLE_SMALL_WORDS or clean.isdigit():
            continue
        parts = clean.split("-")
        if all(
            part and part[0].isupper() and (len(part) == 1 or part[1:].islower() or part.isupper())
            for part in parts
        ):
            continue
        return False
    return True


def _is_heading_shaped(line: str) -> bool:
    """True for a line shaped like a heading: numbered (with a
    capitalised or quoted rest — a lowercase rest is a wrapped
    continuation, not a heading), ALL-CAPS, or a lettered marker
    with a capitalised rest."""
    stripped = line.strip()
    if not stripped:
        return False
    numbered = _NUMBERED_RE.match(stripped)
    if numbered:
        rest = numbered.group(2).strip()
        return bool(rest) and (rest[0].isupper() or rest[0] in ('"', "'"))
    if _ALL_CAPS_RE.match(stripped):
        return True
    sub = _SUBCLAUSE_RE.match(stripped)
    return bool(sub and sub.group(3).strip() and sub.group(3).strip()[0].isupper())


def _is_weak_boundary_line(line: str) -> bool:
    """Mirror of the segmenter's weak-boundary test: a line that
    looks like a boundary but fails the strict test — a bare number
    line, or a numbered line whose remainder is empty or starts
    lowercase. A wrapped continuation that merely starts with a
    digit is NOT a weak line."""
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
        # A quoted defined term ("1.1 \"Goods\" means …") IS a
        # boundary (the segmenter's quoted-term rule), never a weak
        # line. A lowercase rest is a wrapped continuation, not a
        # failed split either — only an empty rest is weak here.
        if rest and rest[0] in ('"', "'"):
            return False
        return not rest or not rest[0].isupper()
    return False


def _is_heading_like_block(block_text: str) -> bool:
    """Mirror of ``_is_heading_like_block``: a single short line
    with no sentence in it — a section label, not a clause. A
    "Clause 1:"-style prefix is stripped first, so "Clause 1:
    General Provisions" counts as heading-like."""
    text = block_text.strip()
    if "\n" in text or len(text) > 80:
        return False
    text = _HEADING_LIKE_PREFIX_RE.sub("", text, count=1).strip()
    return not _BLOCK_SENTENCE_RE.search(text)


def _top_level_number(clause_number: str | None) -> str | None:
    """Top-level number/letter of a clause number (``"1.1"`` → ``"1"``,
    ``"A.1"`` → ``"A"``), or None for unnumbered clauses."""
    if not clause_number:
        return None
    head = clause_number.split(".")[0].split("(")[0]
    return head or None


def _is_clean_joint(prev_line: str, next_line: str) -> bool:
    """True for a clean-sentence single-newline joint (audit S1):
    the previous line ends with terminal punctuation and the next
    starts with a capital letter or digit. Closing/opening quotes
    and parentheses are ignored, as in the segmenter's clean-break
    test."""
    prev = prev_line.strip().rstrip("\"'”’)]").rstrip()
    if not prev or prev[-1] not in ".!?":
        return False
    nxt = next_line.strip().lstrip("\"'“‘(").lstrip()
    return bool(nxt) and (nxt[0].isupper() or nxt[0].isdigit())


def _sentence_count(text: str) -> int:
    """Sentence count by terminator: a ``.``/``!``/``?`` followed by
    whitespace or end of text. A leading clause number (``1.``) is
    not a sentence, so the numbered prefix of each line is stripped
    before counting. Deterministic; abbreviations count as sentences,
    which only ever over-counts — the diagnostic reports the count,
    it never splits on it."""
    stripped_lines = [
        re.sub(r"^\d+(?:\.\d+)*(?:\([a-z]\))?[.)]\s*", "", line) for line in text.splitlines()
    ]
    return len(_SENTENCE_RE.findall("\n".join(stripped_lines)))


def _line_spans(text: str) -> list[tuple[int, int, str]]:
    """(start, end_exclusive, line_without_newline) for every line."""
    spans: list[tuple[int, int, str]] = []
    start = 0
    for line in text.splitlines(keepends=True):
        end = start + len(line)
        spans.append((start, end, line.rstrip("\r\n")))
        start = end
    return spans


@dataclass(frozen=True)
class ClauseInput:
    """One stored clause, as the diagnostic sees it.

    ``ambiguous`` and ``secondary_candidate`` are the interface
    offered to workstream C (docs/m3/29 §5): if a future segmenter
    version exposes per-clause uncertainty flags, the endpoint
    passes them through here and the diagnostic uses them; today
    ``SegmentedClause.ambiguous`` is in-memory only, while
    ``secondary_candidate`` has been persisted since migration 010
    (M3-C-R1, docs/m3/34) — but the endpoint does not pass the
    persisted rival through yet, so it defaults to absent here and
    U6 is recomputed from the text instead. Wiring the persisted
    rival through is a follow-up (docs/m3/34 §7).

    ``uncertainty_flags`` is the interface workstream C actually
    landed (docs/m3/28 §5): ``SegmentedClause.uncertainty_flags``,
    the U1–U10 codes a ``m2c-rules-3`` or ``m2c-rules-4``
    segmentation computed for this clause, in-memory only — there
    is no such column on ``clauses``, so the endpoint passes
    ``None`` (absent) and the diagnostic recomputes. ``None`` means
    "not supplied"; a tuple (possibly empty) means "supplied by the
    segmenter". When supplied for a ``m2c-rules-3`` or
    ``m2c-rules-4`` segmentation, the flags are authoritative for
    the per-clause signals (U1, U2, U3, U5, U6, U7, U8, U9, U10)
    and override the recomputation clause by clause; U4 is
    document-level and is always recomputed (C
    exposes it separately as ``unrecognised_heading_lines``).
    Supplied flags for any other classifier version are ignored —
    older versions compute no flags, so a tuple there can only be
    a caller error. Do NOT pass C's flags until C populates them:
    until then they are always ``()`` and would wrongly report a
    v3 document clean.
    """

    ordinal: int
    clause_number: str | None
    heading: str | None
    clause_type: str
    text_content: str
    start_char: int
    end_char: int
    start_page: int
    end_page: int
    classification_confidence: str
    ambiguous: bool = False
    secondary_candidate: str | None = None
    uncertainty_flags: tuple[str, ...] | None = None


@dataclass(frozen=True)
class SignalEvidence:
    """One piece of exact evidence for a signal finding: the clause
    ordinal and/or page and/or offset it was found at, plus a short
    verbatim detail (a heading line, a page range). Never a bare
    verdict."""

    clause_ordinal: int | None = None
    page: int | None = None
    start_char: int | None = None
    detail: str = ""


@dataclass
class SignalFinding:
    """One uncertainty signal (U1–U10) for a version."""

    signal: str
    title: str
    detail: str
    count: int = 0
    evidence: list[SignalEvidence] = field(default_factory=list)
    #: Why the signal was not assessed, when it was not (e.g. too
    #: few clauses for a median, or a guard that exists only in one
    #: classifier version). None when assessed.
    note: str | None = None


@dataclass(frozen=True)
class QualityReport:
    """The diagnostic's structured result."""

    quality_band: str
    clause_count: int
    classifier_version: str | None
    limitation_statement: str
    signals: tuple[SignalFinding, ...]
    #: Heading-shaped lines found in the text (context for U3/U4).
    heading_line_count: int = 0

    @property
    def total_findings(self) -> int:
        """Total signal findings across all signals."""
        return sum(signal.count for signal in self.signals)


_SIGNAL_TITLES = {
    "U1": "Possible merged provisions (sentence joints inside a clause)",
    "U2": "Long unbroken sections",
    "U3": "Headings with a single clause beneath them",
    "U4": "Heading-shaped lines that produced no clause",
    "U5": "Page breaks inside a clause",
    "U6": "Ambiguous sections kept whole",
    "U7": "Possible headings the segmenter declined to split on",
    "U8": "Unclassified multi-sentence sections",
    "U9": "Heading-like blocks that produced no clause",
    "U10": "Paragraphs kept together by the same-label guard",
}


def _finding(signal: str) -> SignalFinding:
    return SignalFinding(signal=signal, title=_SIGNAL_TITLES[signal], detail="")


def _cap(evidence: list[SignalEvidence]) -> list[SignalEvidence]:
    return evidence[:MAX_EVIDENCE_PER_SIGNAL]


def diagnose(
    text: str,
    page_starts: tuple[tuple[int, int], ...],
    clauses: list[ClauseInput],
    classifier_version: str | None,
) -> QualityReport:
    """Run the diagnostic over one version.

    ``text`` is the version-level joined text (``join_pages``
    output: pages joined with a single ``"\\n"``). ``page_starts``
    is the ``JoinedDocument.page_starts`` map. ``clauses`` are the
    version's stored clauses in ordinal order. ``classifier_version``
    is the version the stored clauses were produced with (None
    when there are no clauses); unknown versions are reported, not
    rejected — the diagnostic consumes segmentation output, not
    version internals.
    """
    lines = _line_spans(text)
    first_content_idx = next(
        (idx for idx, (_s, _e, line) in enumerate(lines) if line.strip()), None
    )
    clause_starts = {clause.start_char for clause in clauses}
    page_numbers = {start for _page, start in page_starts}

    def page_of(offset: int) -> int:
        page = page_starts[0][0] if page_starts else 1
        for page_number, start in page_starts:
            if start <= offset:
                page = page_number
            else:
                break
        return page

    findings: dict[str, SignalFinding] = {key: _finding(key) for key in _SIGNAL_TITLES}

    # --- Shared per-clause line scan ----------------------------------
    # For each clause: its lines, its clean-sentence joints (U1), its
    # weak-boundary lines (U6/U7), and its blank-line blocks (U9/U10).
    # Lines are attributed by line start offset falling inside the
    # clause span; a joint belongs to the clause holding both lines.
    clause_lines: dict[int, list[tuple[int, int, str]]] = {}
    for clause in clauses:
        clause_lines[clause.ordinal] = [
            (start, end, line)
            for start, end, line in lines
            if clause.start_char <= start < clause.end_char
        ]

    # --- U1: clean-sentence single-newline joints inside one region --
    u1_evidence: list[SignalEvidence] = []
    u1_total = 0
    for clause in clauses:
        joints: list[tuple[int, int]] = []
        cls_lines = clause_lines[clause.ordinal]
        for (prev_start, _pe, prev_line), (next_start, _ne, next_line) in zip(
            cls_lines, cls_lines[1:], strict=False
        ):
            # A blank line between the lines is a paragraph break,
            # not a single-newline joint (U9/U10 territory); a page
            # boundary is a page break (U5 territory).
            if next_start in page_numbers:
                continue
            gap = text[prev_start:next_start]
            if "\n\n" in gap:
                continue
            if _is_clean_joint(prev_line, next_line):
                joints.append((prev_start, next_start))
        if joints:
            u1_total += len(joints)
            first_start, _ = joints[0]
            u1_evidence.append(
                SignalEvidence(
                    clause_ordinal=clause.ordinal,
                    page=page_of(first_start),
                    start_char=first_start,
                    detail=f"{len(joints)} clean-sentence joint(s)",
                )
            )
    findings["U1"].count = u1_total
    findings["U1"].evidence = _cap(u1_evidence)
    findings["U1"].detail = (
        f"{u1_total} clean-sentence single-newline joint(s) inside clauses — "
        "each may be a merged provision, or an ordinary wrapped line that "
        "happens to fall at a sentence end; text alone cannot tell them apart."
        if u1_total
        else "No clean-sentence single-newline joints inside any clause."
    )

    # --- U2: long unbroken region (ratio vs this document's median) --
    if len(clauses) >= MIN_CLAUSES_FOR_MEDIAN:
        lengths = [len(clause.text_content) for clause in clauses]
        sent_counts = [_sentence_count(clause.text_content) for clause in clauses]
        median_len = statistics.median(lengths)
        median_sents = statistics.median(sent_counts)
        u2_evidence: list[SignalEvidence] = []
        for clause, length, sents in zip(clauses, lengths, sent_counts, strict=False):
            len_ratio = length / median_len if median_len else 0.0
            sent_ratio = sents / median_sents if median_sents else 0.0
            ratio = max(len_ratio, sent_ratio)
            if ratio >= LONG_RATIO:
                u2_evidence.append(
                    SignalEvidence(
                        clause_ordinal=clause.ordinal,
                        page=clause.start_page,
                        start_char=clause.start_char,
                        detail=(
                            f"{length} chars, {sents} sentence(s); "
                            f"median is {int(median_len)} chars, "
                            f"{median_sents:g} sentence(s) — "
                            f"ratio {ratio:.1f}x"
                        ),
                    )
                )
        findings["U2"].count = len(u2_evidence)
        findings["U2"].evidence = _cap(u2_evidence)
        findings["U2"].detail = (
            f"{len(u2_evidence)} clause(s) at least {LONG_RATIO:g}x the "
            f"document's median clause ({int(median_len)} chars, "
            f"{median_sents:g} sentences) — a long unbroken region may "
            "hold several provisions under one heading."
            if u2_evidence
            else (
                f"No clause reaches {LONG_RATIO:g}x the document's median "
                f"clause ({int(median_len)} chars, {median_sents:g} sentences)."
            )
        )
    else:
        findings["U2"].note = (
            f"Not assessed: the median needs at least {MIN_CLAUSES_FOR_MEDIAN} "
            f"clauses and this document has {len(clauses)}."
        )
        findings["U2"].detail = "Too few clauses to compare lengths against a median."

    # --- Heading-shaped lines (context for U3/U4) ---------------------
    heading_lines: list[tuple[int, str]] = []
    for idx, (start, _end, line) in enumerate(lines):
        if idx == first_content_idx and _ALL_CAPS_RE.match(line.strip()):
            continue  # the first content line, when ALL-CAPS, is the
            # document title ("MUTUAL NON-DISCLOSURE AGREEMENT"),
            # not a section heading. A numbered first line IS a
            # genuine heading and counts.
        if _is_heading_shaped(line) or _is_title_like(line.strip()):
            heading_lines.append((start, line.strip()))
    heading_line_count = len(heading_lines)

    # --- U3: ALL-CAPS heading producing exactly one clause -----------
    # The frozen failure's shape (docs/m3/25, R2 report §14): one
    # clause per section under an unnumbered ALL-CAPS heading, with
    # clean-sentence joints inside it — the provisions under the
    # heading have no heading of their own.
    u3_evidence: list[SignalEvidence] = []
    u1_by_clause = {ev.clause_ordinal: ev for ev in u1_evidence}
    for clause in clauses:
        heading = (clause.heading or "").strip()
        if heading and _ALL_CAPS_RE.match(heading) and clause.ordinal in u1_by_clause:
            u3_evidence.append(
                SignalEvidence(
                    clause_ordinal=clause.ordinal,
                    page=clause.start_page,
                    start_char=clause.start_char,
                    detail=f"Heading {heading[:80]!r} with "
                    f"{u1_by_clause[clause.ordinal].detail} beneath it",
                )
            )
    findings["U3"].count = len(u3_evidence)
    findings["U3"].evidence = _cap(u3_evidence)
    findings["U3"].detail = (
        f"{heading_line_count} heading-shaped line(s), {len(clauses)} clause(s); "
        f"{len(u3_evidence)} ALL-CAPS-headed clause(s) contain clean-sentence "
        "joints — one clause under one heading, possibly holding several provisions."
        if u3_evidence
        else (
            f"{heading_line_count} heading-shaped line(s), {len(clauses)} clause(s); "
            "no ALL-CAPS-headed clause contains a clean-sentence joint."
        )
    )

    # --- U4: unrecognised heading-shaped lines ------------------------
    # A heading-shaped line is recognised when a clause starts there
    # OR when it is the containing clause's own boundary line: a
    # sub-clause under an attached section heading ("1. DEFINITIONS"
    # + "1.1 ...") starts at the heading line, so the sub-clause's
    # own line sits inside its span while still being a boundary
    # (its number equals the clause's number). The same holds for a
    # lettered marker line whose marker is the suffix of the
    # clause's number.
    def _containing_clause(line_start: int) -> ClauseInput | None:
        for clause in clauses:
            if clause.start_char <= line_start < clause.end_char:
                return clause
        return None

    def _is_recognised_boundary_line(line_start: int, line: str) -> bool:
        if line_start in clause_starts:
            return True
        clause = _containing_clause(line_start)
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

    u4_evidence: list[SignalEvidence] = []
    for start, line in heading_lines:
        if _is_recognised_boundary_line(start, line):
            continue  # recognised: a clause starts here, or this is
            # the clause's own boundary line under an attached heading
        u4_evidence.append(
            SignalEvidence(
                clause_ordinal=None,
                page=page_of(start),
                start_char=start,
                detail=line[:80],
            )
        )
    findings["U4"].count = len(u4_evidence)
    findings["U4"].evidence = _cap(u4_evidence)
    findings["U4"].detail = (
        f"{len(u4_evidence)} heading-shaped line(s) produced no clause — "
        "each is a place the segmenter declined to split."
        if u4_evidence
        else "Every heading-shaped line starts a clause."
    )

    # --- U5: page break inside a region --------------------------------
    u5_evidence: list[SignalEvidence] = []
    for clause in clauses:
        if clause.end_page > clause.start_page:
            u5_evidence.append(
                SignalEvidence(
                    clause_ordinal=clause.ordinal,
                    page=clause.start_page,
                    start_char=clause.start_char,
                    detail=f"Clause spans pages {clause.start_page}–{clause.end_page}",
                )
            )
    findings["U5"].count = len(u5_evidence)
    findings["U5"].evidence = _cap(u5_evidence)
    findings["U5"].detail = (
        f"{len(u5_evidence)} clause(s) span a page break — the break is a "
        "candidate paragraph break the text cannot confirm or deny."
        if u5_evidence
        else "No clause spans a page break."
    )

    # --- U6/U7: weak-boundary lines inside a region -------------------
    # A weak line only marks a region when more content follows it in
    # the same region (the segmenter's own rule: a bare number on the
    # region's last line is a wrapped sentence fragment, not a failed
    # split). Duplicate top-level numbers are weak too: the segmenter
    # drops the duplicate boundary, so the heading line sits inside
    # the previous clause's span.
    seen_tops: set[str] = set()
    duplicate_starts: set[int] = set()
    for line_start, _end, line in lines:
        numbered_all = _NUMBERED_RE.match(line.strip())
        if numbered_all and numbered_all.group(1).count(".") == 0:
            top = _top_level_number(numbered_all.group(1))
            if top is not None:
                if top in seen_tops:
                    duplicate_starts.add(line_start)
                seen_tops.add(top)
    u7_evidence: list[SignalEvidence] = []
    u6_ordinals: set[int] = set()
    for clause in clauses:
        cls_lines = clause_lines[clause.ordinal]
        last_content_start = cls_lines[-1][0] if cls_lines else clause.start_char
        for line_start, _end, line in cls_lines:
            if line_start == clause.start_char:
                continue  # the clause's own opening line is a boundary
            weak = _is_weak_boundary_line(line)
            duplicate = line_start in duplicate_starts
            if (weak or duplicate) and line_start < last_content_start:
                u7_evidence.append(
                    SignalEvidence(
                        clause_ordinal=clause.ordinal,
                        page=page_of(line_start),
                        start_char=line_start,
                        detail=line.strip()[:80],
                    )
                )
                u6_ordinals.add(clause.ordinal)
    # A supplied per-clause ambiguous flag (the workstream-C
    # interface) counts even when no weak line was recomputed.
    for clause in clauses:
        if clause.ambiguous:
            u6_ordinals.add(clause.ordinal)
    findings["U7"].count = len(u7_evidence)
    findings["U7"].evidence = _cap(u7_evidence)
    findings["U7"].detail = (
        f"{len(u7_evidence)} weak-boundary line(s) inside clauses did not "
        "split — each is a split the segmenter considered and refused."
        if u7_evidence
        else "No weak-boundary lines inside any clause."
    )
    findings["U6"].count = len(u6_ordinals)
    findings["U6"].evidence = _cap(
        [
            SignalEvidence(
                clause_ordinal=ordinal,
                page=next((c.start_page for c in clauses if c.ordinal == ordinal), None),
                start_char=next((c.start_char for c in clauses if c.ordinal == ordinal), None),
                detail="Region kept whole (ambiguous boundary inside it)",
            )
            for ordinal in sorted(u6_ordinals)
        ]
    )
    findings["U6"].detail = (
        f"{len(u6_ordinals)} clause(s) contain an ambiguous boundary and "
        "were kept whole at low confidence."
        if u6_ordinals
        else "No clause contains an ambiguous boundary."
    )

    # --- U8: `other` + low-confidence multi-sentence region -----------
    u8_evidence: list[SignalEvidence] = []
    for clause in clauses:
        sents = _sentence_count(clause.text_content)
        if (
            clause.clause_type == "other"
            and clause.classification_confidence == "low"
            and sents > 1
        ):
            u8_evidence.append(
                SignalEvidence(
                    clause_ordinal=clause.ordinal,
                    page=clause.start_page,
                    start_char=clause.start_char,
                    detail=f"{sents} sentences, type other, low confidence",
                )
            )
    findings["U8"].count = len(u8_evidence)
    findings["U8"].evidence = _cap(u8_evidence)
    findings["U8"].detail = (
        f"{len(u8_evidence)} clause(s) are unclassified (other, low "
        "confidence) and hold more than one sentence — unclassified as "
        "well as un-split."
        if u8_evidence
        else "No unclassified low-confidence multi-sentence clause."
    )

    # --- U9: heading-like block with no number -------------------------
    # Blank-line blocks inside a clause (DOCX shape): a block after
    # the first that is heading-like produced no synthetic boundary.
    # Blocks starting exactly at a page start are page continuations,
    # not paragraph blocks, and are excluded.
    u9_evidence: list[SignalEvidence] = []
    for clause in clauses:
        blocks = _paragraph_blocks(clause.text_content, clause.start_char)
        for block_start, _block_end, block_text in blocks[1:]:
            if block_start in page_numbers:
                continue
            if not block_text.strip():
                continue  # an empty block is not a heading-like block
            if _is_heading_like_block(block_text):
                u9_evidence.append(
                    SignalEvidence(
                        clause_ordinal=clause.ordinal,
                        page=page_of(block_start),
                        start_char=block_start,
                        detail=block_text.strip()[:80],
                    )
                )
    findings["U9"].count = len(u9_evidence)
    findings["U9"].evidence = _cap(u9_evidence)
    findings["U9"].detail = (
        f"{len(u9_evidence)} heading-like block(s) inside clauses produced no synthetic boundary."
        if u9_evidence
        else "No heading-like block inside any clause produced no boundary."
    )

    # --- U10: same-label paragraph pairs (DOCX, v2/v3 guard only) ----
    if classifier_version in SAME_LABEL_GUARD_VERSIONS:
        u10_evidence: list[SignalEvidence] = []
        labels_available = _u10_labels_available()
        for clause in clauses:
            blocks = _paragraph_blocks(clause.text_content, clause.start_char)
            if len(blocks) < 2:
                continue
            first_label = (
                _classify_block(clause.heading, blocks[0][2]) if labels_available else None
            )
            for block_index, (_bs, _be, block_text) in enumerate(blocks[1:], start=1):
                if blocks[block_index][0] in page_numbers:
                    continue  # a page continuation, not a paragraph block
                if not block_text.strip():
                    continue  # an empty block is not a paragraph
                prev_text = blocks[block_index - 1][2]
                prev_lines = prev_text.splitlines()
                block_lines = block_text.splitlines()
                if not prev_lines or not block_lines:
                    continue  # an empty block has no joint to test
                if not _is_clean_joint(prev_lines[-1], block_lines[0]):
                    continue
                declined = True
                if labels_available and first_label is not None:
                    declined = not _is_different_provision(block_text, clause.heading, first_label)
                if declined:
                    u10_evidence.append(
                        SignalEvidence(
                            clause_ordinal=clause.ordinal,
                            page=clause.start_page,
                            start_char=blocks[block_index][0],
                            detail=(
                                f"Paragraph block {block_index + 1} stayed whole"
                                + (
                                    f" (same label as the first block: {first_label})"
                                    if first_label is not None
                                    else " (label comparison unavailable)"
                                )
                            ),
                        )
                    )
        findings["U10"].count = len(u10_evidence)
        findings["U10"].evidence = _cap(u10_evidence)
        findings["U10"].detail = (
            f"{len(u10_evidence)} paragraph block(s) stayed whole because "
            "the same-label guard declined to split them — a known "
            "conservative merge, not a bug."
            if u10_evidence
            else "No paragraph block stayed whole under the same-label guard."
        )
    else:
        findings["U10"].note = (
            "Not assessed: the same-label guard exists only in "
            f"{', '.join(SAME_LABEL_GUARD_VERSIONS)}; this version was segmented with "
            f"{classifier_version or 'no classifier'}."
        )
        findings["U10"].detail = "The same-label guard does not exist in this classifier version."

    # --- Segmenter flags override (m2c-rules-3 and m2c-rules-4) ----
    # When a clause carries supplied uncertainty flags from a
    # ``m2c-rules-3`` or ``m2c-rules-4`` segmentation, the flags are authoritative for
    # the per-clause signals and override the recomputation clause
    # by clause (docs/m3/28 §5). U4 is document-level and is always
    # recomputed. Clauses with no supplied flags (``None`` — the
    # endpoint case, where no flags are persisted) keep their
    # recomputed membership. If the override changes a signal's
    # count, the signal records that the flags took precedence.
    if classifier_version in FLAG_VERSIONS:
        per_clause_signals = ("U1", "U2", "U3", "U5", "U6", "U7", "U8", "U9", "U10")
        for signal in per_clause_signals:
            finding = findings[signal]
            recomputed_ordinals = {
                ev.clause_ordinal for ev in finding.evidence if ev.clause_ordinal is not None
            }
            recomputed_by_ordinal = {
                ev.clause_ordinal: ev for ev in finding.evidence if ev.clause_ordinal is not None
            }
            overridden: set[int] = set()
            changed = False
            by_ordinal = {clause.ordinal: clause for clause in clauses}
            # Clauses with no supplied flags keep their recomputed
            # membership; only flagged clauses are overridden.
            overridden = {
                ordinal
                for ordinal in recomputed_ordinals
                if by_ordinal[ordinal].uncertainty_flags is None
            }
            for clause in clauses:
                if clause.uncertainty_flags is None:
                    continue
                flagged = signal in clause.uncertainty_flags
                if flagged:
                    overridden.add(clause.ordinal)
                else:
                    overridden.discard(clause.ordinal)
                if flagged != (clause.ordinal in recomputed_ordinals):
                    changed = True
            if not any(clause.uncertainty_flags is not None for clause in clauses):
                continue
            finding.count = len(overridden)
            finding.evidence = _cap(
                [
                    recomputed_by_ordinal.get(
                        ordinal,
                        SignalEvidence(
                            clause_ordinal=ordinal,
                            page=next(
                                (c.start_page for c in clauses if c.ordinal == ordinal),
                                None,
                            ),
                            start_char=next(
                                (c.start_char for c in clauses if c.ordinal == ordinal),
                                None,
                            ),
                            detail=f"Flagged by the segmenter ({classifier_version})",
                        ),
                    )
                    for ordinal in sorted(overridden)
                ]
            )
            if changed:
                finding.note = (
                    f"Per-clause segmenter flags ({classifier_version}) take precedence "
                    "over recomputation for this signal."
                )

    ordered = tuple(findings[key] for key in sorted(findings, key=lambda k: int(k[1:])))
    total = sum(signal.count for signal in ordered)
    if not clauses or not text.strip():
        band = QUALITY_BAND_INCOMPLETE
    elif total > 0:
        band = QUALITY_BAND_UNCERTAIN
    else:
        band = QUALITY_BAND_OK
    return QualityReport(
        quality_band=band,
        clause_count=len(clauses),
        classifier_version=classifier_version,
        limitation_statement=LIMITATION_STATEMENTS[band],
        signals=ordered,
        heading_line_count=heading_line_count,
    )


def _paragraph_blocks(clause_text: str, clause_start: int) -> list[tuple[int, int, str]]:
    """Blank-line-separated blocks of one clause's text, as
    (start_offset, end_offset, text) in joined-text coordinates."""
    blocks: list[tuple[int, int, str]] = []
    parts = clause_text.split("\n\n")
    offset = clause_start
    for part in parts:
        blocks.append((offset, offset + len(part), part))
        offset += len(part) + 2  # the "\n\n" separator
    return blocks


def _u10_labels_available() -> bool:
    """True when the segmenter's own guard helpers can be imported
    for the U10 label comparison. They are private to
    ``segmentation.py``; if workstream C refactors them away, U10
    degrades to counting stayed-whole blocks instead of failing."""
    try:
        from app.services.segmentation import (  # noqa: F401
            _classify_v2,
            _is_different_provision,
        )

        return True
    except (ImportError, AttributeError):
        return False


def _classify_block(heading: str | None, block_text: str) -> str | None:
    """The segmenter's v2 label for one paragraph block, or None
    when the helpers are unavailable."""
    try:
        from app.services.segmentation import _classify_v2

        label, _score, _rival, _overridden = _classify_v2(heading, block_text)
        return label
    except (ImportError, AttributeError, ValueError):
        return None


def _is_different_provision(block_text: str, heading: str | None, first_label: str) -> bool:
    """The segmenter's own different-provision guard, or False when
    its helpers are unavailable (conservative: treat the block as
    stayed whole)."""
    try:
        from app.services.segmentation import (
            _is_different_provision as _guard,
        )

        return bool(_guard(block_text, heading, first_label))
    except (ImportError, AttributeError, ValueError):
        return False


# Referenced so the version constants are part of this module's
# contract (the diagnostic reports whatever version the stored
# clauses carry; unknown versions are reported, never rejected).
KNOWN_CLASSIFIER_VERSIONS = KNOWN_CLASSIFIER_VERSIONS

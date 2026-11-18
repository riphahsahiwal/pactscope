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
from dataclasses import dataclass
from typing import Any

CLASSIFIER_VERSION = "m2a-rules-2"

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
    # Ordinal of the parent clause, or None for a top-level clause.
    # Resolved to ``parent_clause_id`` at persist time.
    parent_ordinal: int | None = None
    # True when the region contained a failed split attempt (a
    # duplicate top-level number or a bare-number line): the region
    # was kept whole instead of split (docs/m2/01 §4).
    ambiguous: bool = False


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
    line: str, line_start: int, line_index: int, first_content_idx: int | None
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
    """
    stripped = line.strip()
    if not stripped:
        return None
    numbered = _NUMBERED_RE.match(stripped)
    if numbered:
        number, rest = numbered.group(1), numbered.group(2).strip()
        if not rest or len(rest) > _MAX_HEADING_CHARS and ". " not in rest:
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
        )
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
    return None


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
    boundaries: list[_Boundary], lines: list[tuple[int, int, str]], text: str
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
    """
    line_end = {start: end for start, end, _line in lines}
    kept: list[_Boundary] = []
    index = 0
    while index < len(boundaries):
        boundary = boundaries[index]
        nxt = boundaries[index + 1] if index + 1 < len(boundaries) else None
        if (
            boundary.numbered
            and boundary.depth == 1
            and nxt is not None
            and (nxt.depth > 1 or nxt.is_marker)
            and text[line_end[boundary.line_start] : nxt.line_start].strip() == ""
        ):
            nxt.attached_start = boundary.line_start
            nxt.attached_heading = boundary.heading
            index += 1  # drop the heading boundary; keep nxt
            continue
        kept.append(boundary)
        index += 1
    return kept


def _classify(heading: str | None, body: str) -> tuple[str, int]:
    """(clause_type, score) by deterministic keyword matching.

    Heading hits weigh 1, body single-word hits weigh 1, body
    multi-word phrase hits weigh 2; each pattern counts at most once
    per region. Zero score → ``other``. Ties go to a type whose
    keyword matched in the heading, then to the earliest type in
    taxonomy order.
    """
    heading_text = (heading or "").lower()
    body_text = body.lower()
    best_type = "other"
    best_key: tuple[int, int, int] = (0, 0, 0)
    for index, (clause_type, patterns) in enumerate(_KEYWORD_PATTERNS):
        score = 0
        heading_hit = 0
        for pattern, is_phrase in patterns:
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


def _top_level_number(clause_number: str | None) -> str | None:
    """Top-level component of a number ("1" for "1", "1.1", "1.1(a)")."""
    if clause_number is None:
        return None
    match = re.match(r"(\d+)", clause_number)
    return match.group(1) if match else None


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


def segment_document(pages: list[Any]) -> list[SegmentedClause]:
    """Segment one document version's pages into clauses.

    Deterministic: the same pages always produce the same clauses.
    Returns [] for an empty document (no text at all). Titles,
    recitals, and lone headings are not clauses and are dropped; a
    document with no boundaries at all is one clause covering the
    whole text.
    """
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
        boundary = _detect_boundary(line, line_start, idx, first_content_idx)
        if boundary is not None:
            raw_boundaries.append(boundary)
        elif _is_weak_boundary_line(line):
            ambiguous_lines.add(line_start)
    boundaries = _attach_section_headings(raw_boundaries, lines, text)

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

        # Parent: nearest earlier clause with a smaller depth.
        while stack and stack[-1][0] >= depth:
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
        clause_type, score = _classify(heading, content)
        if region_ambiguous:
            # Ambiguous region: do not split (already one region) and
            # do not force a label — one clause, low confidence, other.
            clause_type = "other"
            confidence = "low"
        elif score == 0:
            # No keyword signal: inherit the label of the nearest
            # earlier clause in the same section (docs/m2/02 §3.5) —
            # a sub-clause that only elaborates its parent keeps the
            # parent's label. Capped at medium: the evidence is
            # second-hand.
            clause_type = "other"
            confidence = "low"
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
                parent_ordinal=parent_ordinal,
                ambiguous=region_ambiguous,
            )
        )
        stack.append((depth, ordinal, is_marker))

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

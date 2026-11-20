"""Heading/body interface for the deterministic risk-rules engine
(M3-B-R1, ``m3b-rules-2``).

The problem this module solves (``docs/m3/16``): the segmenter
stores, in the clause ``heading`` field, either a genuine short
title (``"Termination"``, ``"Payment"``) or body text — the first
sentence (up to 200 chars) of a single-line DOCX sub-clause, or
the first line of a PDF clause, where the line break can fall
mid-phrase. The old interface deleted the stored heading from the
matchable text unconditionally, so it deleted body text: the very
patterns the rules need (``"shall renew automatically"``,
``"20 days' written notice"``, ``"fails to pay"``, ``"licence"``,
forum phrases) vanished before matching. Seventeen of the twenty
gold true positives lost end-to-end in M3-B were this mechanism
(``docs/m3/14`` §5.1/§6.5).

The interface decision: **matchable text is the full clause text;
the heading is never deleted from it, UNLESS it is a genuine
title.** A rule may not fire on heading text alone — but "heading
alone" now means a genuine title, determined structurally by
:func:`is_title_heading`, not by the segmenter's ``heading`` field
(which conflates titles with body text). The segmenter is
unchanged: ``heading`` keeps its current meaning for display and
provenance, and the classifier keeps reading it as a hint.

A heading is a genuine title iff ALL of the following hold:

1. It is short (at most 40 characters — every genuine section
   title in ``m3b-eval-1`` is at most 23 characters).
2. It contains no sentence punctuation (``.``) — titles do not
   contain periods; a body sentence always does, or is caught by
   (3)/(4).
3. It contains no finite verb (closed set below) — titles are noun
   phrases; a body sentence states a proposition. The set is
   auxiliaries plus the finite forms that cannot appear in a noun
   phrase ("agrees", "renews", "pays" — the nouns are "agreement",
   "renewal", "payment").
4. It is a small fraction of the clause (under half the clause
   text) — a title never constitutes the clause. This is the guard
   for a verbless fragment that IS the whole clause ("USD 100 per
   month" as a one-sentence clause).
5. It is followed, in the clause text, by a boundary (end of text,
   a line break, a sentence-ending period, or title punctuation
   ``— - : (``) — a title is followed by a boundary; body text
   continues mid-sentence after the stored fragment.

The strip direction is conservative throughout: any doubt classifies
the heading as body (no deletion). Deleting body text loses recall;
leaving a title matchable is harmless in practice because no rule
trigger is a bare title word (every trigger is a verb phrase —
proven by the DEV probe in ``docs/m3/16`` §4, which found zero
title-only false positives, and pinned by
``test_heading_alone_never_fires``).

Known residual (documented, not hidden): a short (<= 40-char)
verbless noun-phrase fragment as a PDF first line (e.g. "The fee
for the Services" with the sentence continuing on the next line)
is classified as a title and stripped; only that fragment's own
words are lost — the continuation of the sentence stays matchable.
No such case occurs in ``m3b-eval-1`` DEV (heading census in
``docs/m3/16`` §4).

Pure functions only: no I/O, no database, no network, no model, no
randomness, no wall-clock. Standard library only (``re``).
Deterministic: same inputs give byte-identical outputs.
"""

import re

#: Maximum length of a genuine title heading, in characters.
#: Every genuine section title in ``m3b-eval-1`` is at most 23
#: characters; 40 leaves room for longer real-world titles while
#: staying far below the shortest body heading observed (57 chars
#: for a PDF first-line fragment, 72+ for a DOCX first sentence).
MAX_TITLE_CHARS = 40

#: A title is a small fraction of its clause: under half the clause
#: text. A heading that constitutes half or more of the clause is
#: the clause's substance, not its title.
MAX_TITLE_FRACTION = 0.5

#: Finite verbs (word-boundary, case-insensitive). Auxiliaries plus
#: the finite forms that cannot appear inside a noun-phrase title.
#: Deliberately NOT included: participles and adjectives that do
#: appear in titles ("payable" in "Fees payable on delivery",
#: "governing" in "Governing Law", "created" in "Created Work") —
#: including them would misclassify titles as body. "may" is
#: included although it is also a month name: a contract sentence
#: never starts with auxiliary "may", and a month-named heading
#: ("May 2026 Fees") carries its own timing, so no rule fires on
#: it either way.
_FINITE_VERBS = (
    "shall",
    "must",
    "will",
    "would",
    "may",
    "might",
    "can",
    "could",
    "should",
    "is",
    "are",
    "was",
    "were",
    "has",
    "have",
    "had",
    "agrees",
    "indemnifies",
    "renews",
    "pays",
    "belongs",
    "grants",
    "fails",
    "gives",
    "provides",
    "ends",
    "terminates",
    "continues",
    "requires",
    "applies",
    "covers",
    "exceeds",
    "survives",
    "governs",
    "limits",
    "states",
)

_VERB_RE = re.compile(r"\b(?:" + "|".join(_FINITE_VERBS) + r")\b", re.IGNORECASE)

#: Punctuation that may follow a genuine title: end of text, a line
#: break, a sentence-ending period, or title punctuation.
_TITLE_FOLLOWING = ("", "\n", "\r", ".", "—", "-", ":", "(")


def _heading_offset(text: str, heading: str) -> int:
    """Offset of the heading's first occurrence in ``text``
    (case-insensitive), or -1 when it does not occur."""
    return text.lower().find(heading.lower())


def is_title_heading(heading: str | None, text: str) -> bool:
    """True when ``heading`` is a genuine title of the clause whose
    full text is ``text`` — i.e. when it is safe to exclude it from
    matchable text. Any doubt returns False (body: never deleted)."""
    if heading is None:
        return False
    stripped = heading.strip()
    if not stripped:
        return False
    if len(stripped) > MAX_TITLE_CHARS:
        return False
    if "." in stripped:
        return False
    if _VERB_RE.search(stripped) is not None:
        return False
    if len(stripped) >= MAX_TITLE_FRACTION * len(text):
        return False
    offset = _heading_offset(text, stripped)
    if offset < 0:
        # The heading does not occur in the text at all: there is
        # nothing to strip, so the title question is moot — report
        # False so callers keep the full text.
        return False
    following = text[offset + len(stripped) :].lstrip(" \t")
    if not following:
        return True
    return following.startswith(_TITLE_FOLLOWING)


def operative_text(text: str, heading: str | None) -> str:
    """The matchable text of a clause: the full clause text, except
    that a genuine title heading is removed (only its occurrence
    inside the first line; body text sharing that line is kept).

    For a body-like heading this returns ``text`` unchanged —
    byte-identical — so no rule pattern can be deleted or split by
    the heading/operative boundary.
    """
    if heading is None:
        return text
    stripped = heading.strip()
    if not stripped:
        return text
    if not is_title_heading(stripped, text):
        return text
    first_line = text.split("\n", 1)[0]
    offset = _heading_offset(text, stripped)
    if offset < 0 or offset > len(first_line):
        return text
    return text[:offset] + text[offset + len(stripped) :]

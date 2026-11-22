"""Generate the M3-C-R2 risk evaluation dataset (``m3c-r2-eval-1``).

Synthetic-only, deterministic, no external data. This is a TENTH
authoring voice, separate from ``m2a-eval-1``, ``m2b-eval-1``,
``m2c-eval-1``, ``m2d-eval-1``, ``m3b-eval-1``, ``m3b-r1-eval-1``,
``m3b-r2-eval-1`` and ``m3c-eval-1`` (SPENT — never re-used for
tuning): fresh invented Kenyan parties (Kenyan
companies, "Ltd"), amounts in KES (with USD second-currency
pairs), dates in 2033, Kenyan governing law
(Nairobi / Mombasa / Kisumu / Nakuru / Eldoret
forums), and fresh clause bodies written in a different drafter's
voice — plain Kenyan commercial English: the operative
verb is "shall", defined terms sit in quotes, cross-references
read "Clause 4.2" / "Schedule 1", sentences are direct and
unadorned, with qualifications stated in full sentences rather
than parentheticals. Numbering is plain ``1.`` / ``1.1`` in most
contracts, and unnumbered ALL-CAPS descriptive headings in four
contracts (the targeted PDF family: two DEV, two TEST). Section
orderings and sub-clause depths differ per contract. No text is
copied from any earlier generator or corpus, and no earlier
corpus's failing clause is copied verbatim — the failing SHAPES
recur (they are the point of the fix round) but every clause is
written fresh, with different parties, numbers, amounts and
wording. The generator fails on any forbidden token from the
earlier voices (Irish, Australian, New Zealand, Singapore,
Pakistan, England & Wales, Canada/Ontario, South Africa).

The targeted defect of this round is the v4 classifier's
confidentiality-recall defect: ``confidentiality_survival`` recall
0.333 on TEST / 0.444 on DEV under ``m2c-rules-4`` (the founder
does NOT accept it). The v4 secrecy-duty gate misses "hold ...
in confidence" and "treat [long noun phrase] as confidential"
(the 40-char window). This corpus therefore carries MANY
confidentiality duties phrased in the families the fix must
recognise — hold information in confidence; keep information
confidential; treat specified information as confidential
(INCLUDING long noun phrases, 43–60+ chars, as natural drafting);
protect confidential information; restrict disclosure; prohibit
unauthorised use or disclosure; surviving confidentiality
obligations; and common equivalent drafting forms — written as a
drafter would write them, with varied word order, punctuation,
and line breaks, rotated across three drafting variants so no
single phrasing dominates either split. Every contract also
carries TWO indemnity clauses (a reciprocal pair), each carrying
indemnity_scope gold, and THREE confidentiality clauses each;
two extra clauses per contract carry deliberately misleading
headings — an indemnity clause headed "Confidentiality" and a
confidentiality clause headed "Cover for Loss" — both clean of
any risk trigger, so they test heading/body separation
(taxonomy v0.2 §3.4: the body decides) without adding gold.
Genuine confidentiality clauses carry no indemnity obligation,
and genuine indemnity clauses carry confidentiality vocabulary
(the Confidential Material), so the distinction must be made on
operative effect, never on a keyword. Hard cases included:
indemnification for confidentiality breaches; hold-harmless
obligations involving confidential information; losses resulting
from disclosure; liability caps affecting indemnification;
confidentiality clauses mentioning damages; defined terms
containing "Confidential Material"; multiple obligations within
one clause; definitions/exceptions without operative obligations
(a Clause 2.4 that states what is NOT Confidential Material);
and deliberately misleading headings as hard negatives.

Contract types: the three taxonomy types (NDA, service agreement,
supply agreement) plus SaaS subscription, franchise and
distribution — two contracts of each type, one in DEV and one in
TEST.

Authoring method (same as M2-A/M2-B/M2-C/M2-D/M3-B/M3-B-R1/M3-B-R2,
non-negotiable): each expected clause is authored EXPLICITLY as
its own record (number, heading line, label, body, optional
table). Gold risk annotations are authored by the dataset author
(a human following the annotation discipline of ``docs/m2/02``
§3: read the whole provision, decide by operative effect, record
the rival) AND the written triggers of ``docs/m3/07`` §2 (the risk
design) — they are NEVER produced by running the risk rules.
Where a design trigger is ambiguous, the annotation follows the
design's letter and the case is recorded in ``docs/m3/34``. This
generator does not import or run any risk-rule code; it does not
even know the rule module exists. The generator DOES run the real
M1 extraction (``app.services.extraction``) and the real
``m2c-rules-4`` segmentation (``app.services.segmentation``) over
each fixture, but only to RECORD the segmenter's actual label per
clause (``segmented_label``) — never to compute expected offsets,
which come from exact search in the real extracted text, exactly
as in the M2/M3-B generators. Clauses flagged ``upstream_error``
are asserted to be actually mislabelled by the segmenter;
generation fails loudly if the segmenter labels one correctly, so
no upstream error is ever invented unobserved.

Support targets (founder authorisation §5, enforced here at
generation time — generation FAILS if a split is short, so a
shortfall can never be hidden by padding with weak examples):
TEST — at least 10 positives AND 10 hard negatives per ACTIVE
category; DEV — at least 5 + 5. ACTIVE categories are all ten
except ``missing_provision`` (DORMANT — no playbook exists, so no
annotations for it, ever) and the absence rule
``m3b-governing_law-01`` (DORMANT — the M3-A evidence verifier
has no absence support, so the rule is dormant by the design
default; a contract with no governing-law clause IS included,
recorded as a ``coverage_gap``, never as a gold annotation).

Determinism follows the M1/M2/M3-B generator pattern: PDF creation
dates and document IDs are pinned by length-preserving
replacement, DOCX zips are rewritten with fixed entry timestamps.
Generate twice and the bytes (and SHA-256s) are identical.

Output: ``backend/tests/fixtures/m3c-r2-eval/`` — one file per
contract plus ``manifest.json`` (SHA-256, page counts,
document-text SHA-256, expected clauses with offsets, gold risk
annotations, hard negatives, coverage gaps, upstream-error cases).
Generated files are committed, never hand-edited; fix this script
and regenerate.

Splits (contract-level only, AGENTS.md rule 12): DEV contracts
are for rule development (the M3-C fix round works against DEV
only); TEST contracts are the final untouched evaluation material.
Each split holds 6 contracts.

Usage: ``backend/.venv/bin/python scripts/generate-m3c-r2-eval-dataset.py``
from the repository root.
"""

from __future__ import annotations

import collections
import hashlib
import io
import itertools
import json
import re
import sys
import textwrap
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND = REPO_ROOT / "backend"
OUT = BACKEND / "tests" / "fixtures" / "m3c-r2-eval"

sys.path.insert(0, str(BACKEND))

DATASET_VERSION = "m3c-r2-eval-1"
GENERATOR_VERSION = "1.0"
TAXONOMY_VERSION = "0.2"  # docs/m2/02-taxonomy-annotation.md §5
RUBRIC_VERSION = "0.1"  # docs/m1/06 §3 risk rubric (draft)
RULE_SET_VERSION = (
    "m3b-rules-3"  # version the gold triggers were read from, reference only
)
SCHEMA_VERSION = "0.2"  # docs/m2/02 §5.2 annotation schema
FIXED_DATE = b"D:20260101000000+00'00'"
FIXED_ID = b"0" * 32
WRAP_WIDTH = 78
LINES_PER_PAGE = 40

# Active risk categories (design docs/m3/07 §1.1). ``missing_provision``
# is DORMANT (no playbook) and is deliberately absent from this list.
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
SEVERITIES = {"critical", "high", "medium", "low", "informational", "unrated"}
# Support targets per split: (positives, hard negatives).
SUPPORT_TARGETS = {"dev": (5, 5), "test": (10, 10)}

# Day-first date-fragment exemption for the phantom-boundary guard:
# a wrapped line whose rest is a month + year ("1 April 2033 ...")
# is the continuation of a date, and the segmenter's own
# date-fragment rule already ignores it — it is not a boundary.
_DATE_WORD = re.compile(
    r"^(January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+\d{4}\b"
)

# Anti-copy guard: no earlier voice token may appear in any authored
# body. KES/USD are the corpus currencies; EUR and the earlier place
# names, company names and distinctive words belong to the spent
# corpora (M3-C Ireland, M3-B-R2 Australia, M3-B-R1 New Zealand,
# M3-B Singapore, M2 Pakistan / England & Wales / Canada-Ontario,
# M3-C-R1 South Africa).
FORBIDDEN_TOKENS = (
    "EUR",
    "Ireland",
    "Irish",
    "Dublin",
    "Cork",
    "Galway",
    "Limerick",
    "Waterford",
    "Shannon",
    "Claddagh",
    "Liffey",
    "Boyne",
    "Suir",
    "Nore",
    "Corrib",
    "Avoca",
    "Slaney",
    "Barrow",
    "Erne",
    "Wicklow",
    "Dundalk",
    "Athlone",
    "Kilkenny",
    "Tralee",
    "Ennis",
    "Sligo",
    "Drogheda",
    "Carlow",
    "Tullamore",
    "SGD",
    "Singapore",
    "Pte. Ltd.",
    "Merlion",
    "Raffles",
    "NZD",
    "New Zealand",
    "Aoraki",
    "Canterbury",
    "Auckland",
    "Wellington",
    "Christchurch",
    "Tasman",
    "AUD",
    "Pty Ltd",
    "Wattle",
    "Blue Gum",
    "Ironbark",
    "Mallee",
    "Sydney",
    "Melbourne",
    "Brisbane",
    "Adelaide",
    "New South Wales",
    "Queensland",
    "Pakistan",
    "PKR",
    "rupees",
    "Lahore",
    "Karachi",
    "Ontario",
    "Toronto",
    "ZAR",
    "South Africa",
    "Johannesburg",
    "Cape Town",
    "Durban",
    "Pretoria",
    "Bloemfontein",
    "Vaal",
    "Drakensberg",
    "Karoo",
    "Outeniqua",
    "Kalahari",
    "Table Mountain",
    "Garden Route",
    "Highveld",
    "Lowveld",
    "Cederberg",
    "Namaqua",
    "Kogelberg",
    "Swartland",
    "Baviaanskloof",
    "Sneeuberg",
    "Magalies",
    "Waterberg",
    "Boland",
    "Overberg",
    "Limpopo",
    "Mpumalanga",
    "Roggeveld",
    "Tankwa",
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pin_pdf_bytes(data: bytes) -> bytes:
    """Length-preserving pin of the variable PDF metadata (M1 pattern)."""
    out = re.sub(rb"D:\d{14}[+-]\d{2}'\d{2}'", FIXED_DATE, data)
    out = re.sub(
        rb"/ID\s*\[\s*<([0-9A-Fa-f]{32})>\s*<([0-9A-Fa-f]{32})>\s*\]",
        b"/ID [<" + FIXED_ID + b"> <" + FIXED_ID + b">]",
        out,
    )
    return out


def _pin_docx_bytes(data: bytes) -> bytes:
    """Rewrite a DOCX zip with fixed timestamps (M1 pattern)."""
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for info in src.infolist():
            fixed = zipfile.ZipInfo(info.filename, date_time=(1980, 1, 1, 0, 0, 0))
            fixed.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(fixed, src.read(info.filename))
    return out.getvalue()


# ---------------------------------------------------------------------------
# Clause records. Each record IS one expected clause (explicit
# authoring, as in M2-B/M2-C/M2-D/M3-B/M3-B-R1/M3-B-R2): number is
# the clause's own number as it appears at the start of its first
# body paragraph; heading_line is the exact section-heading line
# rendered before the body, carried only on the first clause of a
# section (02 §3.3); heading is the heading text for the manifest.
# ---------------------------------------------------------------------------


def _parent_number(number: str | None) -> str | None:
    """Parent section number for a clause number (v0.2 §3.5)."""
    if number is None:
        return None
    bare = re.sub(r"^(Article|Clause|Section)\s+", "", number)
    if "(" in bare:
        return bare.split("(")[0]
    if "." in bare:
        return bare.split(".")[0]
    return None


def clause(
    label: str,
    body: list[str],
    number: str | None = None,
    heading_line: str | None = None,
    heading: str | None = None,
    table: list[list[str]] | None = None,
    ambiguous: bool = False,
    span_page_break: bool = False,
    secondary: str | None = None,
    notes: str | None = None,
) -> dict:
    """One expected clause, authored explicitly."""
    if notes is None:
        if ambiguous:
            notes = "Ambiguous region: no taxonomy label fits; one clause, low confidence (02 §4.4)."
        elif number is None:
            notes = "Unnumbered section; labelled on its body alone."
        elif heading_line is not None:
            notes = "Section heading attached to first sub-clause (02 §3.3)."
        else:
            notes = "Sub-clause; labelled on its own content (02 §4.2)."
    return {
        "number": number,
        "heading": heading,
        "heading_line": heading_line,
        "label": label,
        "secondary_candidate": secondary,
        "body": body,
        "table": table or [],
        "ambiguous": ambiguous,
        "parent_number": _parent_number(number),
        "span_page_break": span_page_break,
        "classification_confidence": (
            0.3 if ambiguous else (0.7 if number is None else 0.9)
        ),
        "notes": notes,
    }


def pdf_lines(c: dict) -> list[str]:
    """Display lines for a clause in a PDF: heading + wrapped body."""
    lines: list[str] = []
    if c["heading_line"]:
        lines.append(c["heading_line"])
    for para in c["body"]:
        lines.extend(
            textwrap.wrap(
                para, width=WRAP_WIDTH, break_long_words=False, break_on_hyphens=False
            )
        )
    for row in c["table"]:
        lines.append(" | ".join(row))
    return lines


def docx_parts(c: dict) -> list[str]:
    """Body parts for a clause in a DOCX: heading + paragraphs + table rows."""
    parts: list[str] = []
    if c["heading_line"]:
        parts.append(c["heading_line"])
    parts.extend(c["body"])
    for row in c["table"]:
        parts.append(" | ".join(row))
    return parts


# ---------------------------------------------------------------------------
# PDF typesetting (M3-C audit docs/m3/25 findings F8/F9).
#
# All earlier corpora are uniform Helvetica 12 pt, 14.0 pt line
# pitch, x = 72.0 for every line, so no layout-aware rule can be
# validated on them: the vertical gap between successive text
# lines and the heading font size/bold exist in the PDF only when
# the generator puts them there. M3-C PDFs therefore carry REAL
# layout signals, varied across contracts:
#
# - "generous": body Helvetica 10 pt, line pitch 14 pt, paragraph
#   gap 26 pt (12 pt extra over the pitch), headings Helvetica-Bold
#   14 pt — bold + larger.
# - "tight": body Helvetica 11 pt, line pitch 15 pt, paragraph gap
#   21 pt (6 pt extra), headings Helvetica 14 pt — larger only.
# - "bold-small": body Helvetica 10 pt, line pitch 14 pt, paragraph
#   gap 22 pt (8 pt extra), headings Helvetica-Bold 12 pt — bold +
#   slightly larger.
#
# A paragraph break (new clause, new paragraph inside a clause, or
# a section heading) is always a vertical gap clearly larger than
# the within-paragraph line pitch; a wrapped line inside a
# paragraph is exactly one line pitch. The targeted unnumbered
# ALL-CAPS family carries these signals (generous / bold-small).
# pypdf plain extract_text() still returns one "\\n" per drawn line
# whatever the gaps and fonts (verified by probe) — but the M1
# extractor (``_layout_paragraph_breaks``) now inserts a blank line
# at layout-detected paragraph breaks, so the extracted text DOES
# carry the layout signal as "\\n\\n". ``expected_text`` replicates
# that rule from the drawn gaps (see its docstring): the expectation
# tracks the real extraction exactly, and the generator's
# exact-once assertion fails loudly if the extractor ever changes
# its threshold. DOCX controls stay flowing text with no invented
# pagination.
# ---------------------------------------------------------------------------

TYPESETTING = {
    "generous": {
        "body_font": "Helvetica",
        "body_size": 10,
        "line_pitch": 14.0,
        "paragraph_gap": 26.0,
        "heading_font": "Helvetica-Bold",
        "heading_size": 14,
        "heading_body_gap": 24.0,
    },
    "tight": {
        "body_font": "Helvetica",
        "body_size": 11,
        "line_pitch": 15.0,
        "paragraph_gap": 21.0,
        "heading_font": "Helvetica",
        "heading_size": 14,
        "heading_body_gap": 20.0,
    },
    "bold-small": {
        "body_font": "Helvetica",
        "body_size": 10,
        "line_pitch": 14.0,
        "paragraph_gap": 22.0,
        "heading_font": "Helvetica-Bold",
        "heading_size": 12,
        "heading_body_gap": 22.0,
    },
}

PAGE_TOP = 750.0
PAGE_BOTTOM = 72.0


def _wrap_para(para: str) -> list[str]:
    return textwrap.wrap(
        para, width=WRAP_WIDTH, break_long_words=False, break_on_hyphens=False
    )


def _pdf_items(contract: dict, clauses: list[dict]) -> list[dict]:
    """Ordered draw items for a PDF contract.

    Each item is ``{"idx", "line", "heading", "gap", "force_new"}``:
    ``gap`` is the vertical distance from the previous baseline
    (line pitch inside a paragraph, paragraph gap at a paragraph
    break, heading-body gap after a heading); ``force_new`` starts
    a new page. Paragraph-aware: the first wrapped line of every
    body paragraph (and of every table) takes the paragraph gap,
    continuation lines take the line pitch.
    """
    ts = TYPESETTING[contract["typesetting"]]
    pitch = ts["line_pitch"]
    para_gap = ts["paragraph_gap"]
    head_body_gap = ts["heading_body_gap"]
    items: list[dict] = []

    def add(idx, line, heading, gap, force_new=False):
        items.append(
            {
                "idx": idx,
                "line": line,
                "heading": heading,
                "gap": gap,
                "force_new": force_new,
            }
        )

    add(None, contract["title"], True, 0.0)
    add(None, contract["parties"], False, head_body_gap)
    for para in contract["preamble"]:
        for j, line in enumerate(_wrap_para(para)):
            add(None, line, False, para_gap if j == 0 else pitch)
    for idx, c in enumerate(clauses):
        lines = pdf_lines(c)
        # Re-split the clause's display lines into paragraph-aware
        # items: heading line, then per body paragraph / table row.
        pos = 0
        if c["heading_line"]:
            add(idx, lines[0], True, para_gap)
            pos = 1
        # Body paragraphs, in order; table rows follow the body.
        for para_no, para in enumerate(c["body"]):
            wrapped = _wrap_para(para)
            for j, line in enumerate(wrapped):
                if j == 0:
                    gap = head_body_gap if (pos == 1 and para_no == 0) else para_gap
                else:
                    gap = pitch
                add(idx, line, False, gap)
            pos += len(wrapped)
        for r, row in enumerate(c["table"]):
            add(idx, " | ".join(row), False, para_gap if r == 0 else pitch)
        if c.get("span_page_break"):
            # Split this clause's items at their midpoint across two
            # pages: the second half starts a new page.
            positions = [k for k, it in enumerate(items) if it["idx"] == idx]
            mid = positions[len(positions) // 2]
            items[mid]["force_new"] = True
    if contract.get("trailer"):
        for j, line in enumerate(contract["trailer"]):
            add(None, line, False, para_gap if j == 0 else pitch)
    return items


def build_pdf(
    contract: dict, clauses: list[dict]
) -> tuple[bytes, list[list[tuple[int | None, str, float | None]]]]:
    """Render a contract to PDF with real layout signals (see the
    typesetting note above). Pagination is by vertical position:
    a line whose baseline would fall below the bottom margin starts
    a new page, except a clause flagged ``span_page_break``, whose
    second half is forced onto a new page at its midpoint.
    Returns (pdf_bytes, page_layout)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    ts = TYPESETTING[contract["typesetting"]]
    items = _pdf_items(contract, clauses)
    pages: list[list[tuple[int | None, str, bool, float]]] = []
    current: list[tuple[int | None, str, bool, float]] = []
    y = PAGE_TOP
    first_on_page = True
    for it in items:
        gap = 0.0 if first_on_page else it["gap"]
        if it["force_new"] or (not first_on_page and y - gap < PAGE_BOTTOM):
            pages.append(current)
            current = []
            y = PAGE_TOP
            gap = 0.0
            first_on_page = True
        y -= gap
        current.append((it["idx"], it["line"], it["heading"], y))
        first_on_page = False
    if current:
        pages.append(current)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for page in pages:
        for _, line, is_heading, yy in page:
            if is_heading:
                c.setFont(ts["heading_font"], ts["heading_size"])
            else:
                c.setFont(ts["body_font"], ts["body_size"])
            c.drawString(72, yy, line)
        c.showPage()
    c.save()
    # Layout with the gap BEFORE each line (baseline distance from
    # the previous line on the same page, rounded to 0.1 pt exactly
    # as the extractor rounds its gaps; None for the first line of a
    # page, which has no preceding line). ``expected_text`` needs the
    # gaps to replicate the extractor's layout paragraph breaks.
    layout: list[list[tuple[int | None, str, float | None]]] = []
    for page in pages:
        page_layout: list[tuple[int | None, str, float | None]] = []
        prev_y: float | None = None
        for idx, line, _, yy in page:
            gap = None if prev_y is None else round(prev_y - yy, 1)
            page_layout.append((idx, line, gap))
            prev_y = yy
        layout.append(page_layout)
    return _pin_pdf_bytes(buf.getvalue()), layout


def build_docx(contract: dict, clauses: list[dict]) -> bytes:
    """Render a contract to DOCX (M3-B pattern: real python-docx tables
    in body order, so the M1 extractor flattens them as cell rows)."""
    from docx import Document

    doc = Document()
    doc.add_paragraph(contract["title"])
    doc.add_paragraph(contract["parties"])
    for para in contract["preamble"]:
        doc.add_paragraph(para)
    for c in clauses:
        if c["heading_line"]:
            doc.add_paragraph(c["heading_line"])
        for para in c["body"]:
            doc.add_paragraph(para)
        if c["table"]:
            table = doc.add_table(rows=len(c["table"]), cols=len(c["table"][0]))
            for row, values in zip(table.rows, c["table"], strict=False):
                for cell, value in zip(row.cells, values, strict=False):
                    cell.text = value
    for para in contract.get("trailer", []):
        doc.add_paragraph(para)
    raw = io.BytesIO()
    doc.save(raw)
    return _pin_docx_bytes(raw.getvalue())


# ---------------------------------------------------------------------------
# Expected-offset computation (independent of any segmentation code)
# ---------------------------------------------------------------------------


def join_page_texts(pages: list) -> str:
    """The dataset's document-text coordinate system, stated independently.

    Extracted page texts are joined with a single ``"\\n"`` separator
    between pages (a PDF page's own text already ends in ``"\\n"``, so a
    page break inside a clause appears as ``"\\n\\n"``). Same convention
    as the M2/M3-B offset system (``join_pages``) — written out here in
    full so the dataset builder never imports segmentation code to
    compute expectations.
    """
    return "\n".join(p.text for p in pages)


def expected_text(
    contract: dict,
    c: dict,
    clause_index: int,
    page_layout: list[list[tuple[int | None, str, float | None]]] | None,
) -> str:
    """The exact text a clause occupies in the extracted document text.

    PDF: the clause's display lines joined by ``"\\n"``, with ``"\\n\\n"``
    where a page break falls inside the clause, where the M1 layout
    extractor inserts a paragraph break (see below), and a trailing
    ``"\\n"`` after the last line. DOCX: body parts joined by ``"\\n\\n"``.

    Layout breaks (``backend/app/services/extraction.py``,
    ``_layout_paragraph_breaks``): the extractor inserts a blank line
    after a visual line whose following gap is at least
    ``max(1.4 * modal_pitch, modal_pitch + 4.0)`` pt, where the modal
    pitch is the most common between-line gap on that page (ties take
    the smallest). This is replicated here from the drawn gaps — the
    generator knows every gap it drew — so the expectation tracks the
    real extraction exactly. Which gaps break, per family (modal pitch
    in brackets): generous [14.0] breaks at 24.0 and 26.0 (threshold
    19.6); bold-small [14.0] breaks at 22.0 (threshold 19.6); tight
    [15.0] breaks at paragraph gaps of 21.0 but NOT at heading-body
    gaps of 20.0 (threshold 21.0). A page with fewer than two gaps
    cannot break (the single gap is below its own threshold).
    """
    if contract["kind"] == "pdf":
        assert page_layout is not None
        # Per-page layout threshold, replicating the extractor.
        thresholds: list[float] = []
        for page in page_layout:
            gaps = [g for _, _, g in page if g is not None]
            if len(gaps) < 1:
                thresholds.append(float("inf"))
                continue
            counts = collections.Counter(gaps)
            most = max(counts.values())
            modal = min(g for g, n in counts.items() if n == most)
            thresholds.append(max(1.4 * modal, modal + 4.0))
        placed: list[tuple[int, str, float | None]] = []
        for page_no, page in enumerate(page_layout, start=1):
            for idx, line, gap in page:
                if idx == clause_index:
                    placed.append((page_no, line, gap))
        text = placed[0][1]
        for (prev_page, _, _), (page_no, line, gap) in itertools.pairwise(placed):
            if page_no != prev_page or (
                gap is not None and gap >= thresholds[page_no - 1]
            ):
                sep = "\n\n"
            else:
                sep = "\n"
            text += sep + line
        return text + "\n"
    return "\n\n".join(docx_parts(c))


def compute_expected(
    contract: dict,
    clauses: list[dict],
    pages: list,
    page_layout: list | None,
) -> tuple[list[dict], str]:
    """Locate every clause in the extracted text; return entries + text.

    Each expected clause text must occur exactly once; spans must be in
    document order and non-overlapping. Any violation fails generation.
    Spans are trimmed to non-whitespace content.
    """
    doc_text = join_page_texts(pages)
    page_starts: list[int] = []
    offset = 0
    for i, p in enumerate(pages):
        page_starts.append(offset)
        offset += len(p.text) + (1 if i + 1 < len(pages) else 0)

    def page_of(char_offset: int) -> int:
        page = 1
        for i, start in enumerate(page_starts, start=1):
            if char_offset >= start:
                page = i
        return page

    entries: list[dict] = []
    prev_end = -1
    for index, c in enumerate(clauses):
        raw = expected_text(contract, c, index, page_layout)
        count = doc_text.count(raw)
        if count != 1:
            raise SystemExit(
                f"{contract['id']}: clause {index + 1} ({c['label']}) expected "
                f"text found {count} times in extracted text, expected "
                f"exactly 1.\nExpected text: {raw[:160]!r}"
            )
        start = doc_text.index(raw)
        trimmed = raw.rstrip()
        end = start + len(trimmed)
        if start < prev_end:
            raise SystemExit(
                f"{contract['id']}: clause {index + 1} overlaps or is out of "
                f"order (start {start} < previous end {prev_end})."
            )
        prev_end = end
        entries.append(
            {
                "id": f"{contract['id']}-c{index + 1:02d}",
                "ordinal": index + 1,
                "clause_number": c["number"],
                "heading": c["heading"],
                "label": c["label"],
                "secondary_candidate": c["secondary_candidate"],
                "ambiguous": c["ambiguous"],
                "parent_number": c["parent_number"],
                "parent_clause_id": None,
                "classification_confidence": c["classification_confidence"],
                "taxonomy_version": TAXONOMY_VERSION,
                "schema_version": SCHEMA_VERSION,
                "annotator": (
                    "m3c-r2-eval-1 dataset generator (human-authored synthetic gold)"
                ),
                "review_status": "unreviewed",
                "notes": c["notes"],
                "start_char": start,
                "end_char": end,
                "start_page": page_of(start),
                "end_page": page_of(max(end - 1, start)),
                "expected_text": trimmed,
            }
        )
    return entries, doc_text


# ---------------------------------------------------------------------------
# M3-C-R2 authoring helpers (fresh Kenyan voice — tenth voice)
#
# Contracts are built with the ``B`` builder, which tracks clause
# indices so annotations and hard negatives cite the right clauses.
# Every contract follows one skeleton (same section order, same
# risk-bearing shapes) with per-contract parameters — parties,
# amounts (KES), dates (2033), forums, work nouns, and variant
# flags — so the trigger shapes recur but every clause text is
# written fresh for its own contract. "Clean" filler clauses
# (definitions, term, warranties, data protection,
# non-solicitation, entire agreement, plain delivery, survival
# listings, severability) come from the small ``H_*`` helpers
# below, each with two drafting variants. "Dirty" risk-bearing
# clauses (caps, indemnities, terminations, renewals, payments,
# confidentiality, IP, assignment, notices, force majeure,
# governing law) are written inline at each call site, so every
# trigger is visible where it is authored. Every contract carries
# a reciprocal indemnity pair (the targeted defect needs many
# indemnity provisions), and two extra clauses per contract carry
# deliberately misleading headings (§18 indemnity headed
# "Confidentiality", §19 confidentiality headed "Cover for Loss").
#
# Parties go by role (the Customer, the Supplier, ...); company
# names, amounts (KES), dates (2033) and places are invented per
# contract. The operative verb is "shall"; defined terms sit in
# quotes; cross-references read "Clause 4.2" / "Schedule 1".
# ---------------------------------------------------------------------------


class B:
    """Per-contract builder: tracks clause indices for annotations."""

    def __init__(self, cid, split, kind, ctype, scheme, title, parties, preamble):
        self.cid = cid
        self.split = split
        self.kind = kind
        self.ctype = ctype
        self.scheme = scheme
        self.title = title
        self.parties = parties
        self.preamble = preamble
        self.clauses: list[dict] = []
        self.anns: list[dict] = []
        self.hns: list[dict] = []
        self.gaps: list[dict] = []
        self.ues: list[dict] = []

    def add(
        self,
        label,
        body,
        number=None,
        heading_line=None,
        heading=None,
        table=None,
        ambiguous=False,
        span_page_break=False,
        secondary=None,
        notes=None,
    ):
        self.clauses.append(
            clause(
                label,
                body,
                number=number,
                heading_line=heading_line,
                heading=heading,
                table=table,
                ambiguous=ambiguous,
                span_page_break=span_page_break,
                secondary=secondary,
                notes=notes,
            )
        )
        return len(self.clauses) - 1

    def ann(self, cat, sev, idxs, note, rival=None):
        self.anns.append(
            {
                "category": cat,
                "clauses": [int(i) for i in idxs],
                "severity": sev,
                "note": note,
                "rival": rival,
            }
        )

    def hn(self, cat, idx, note):
        self.hns.append({"category": cat, "clause": int(idx), "note": note})

    def gap(self, rule, note):
        self.gaps.append({"rule": rule, "note": note})

    def ue(self, idx, seg, note):
        self.ues.append({"clause": int(idx), "segmented_label": seg, "note": note})

    def build(self, trailer, typesetting):
        return {
            "id": self.cid,
            "split": self.split,
            "kind": self.kind,
            "contract_type": self.ctype,
            "numbering_scheme": self.scheme,
            "title": self.title,
            "parties": self.parties,
            "preamble": self.preamble,
            "clauses": self.clauses,
            "risk_annotations": self.anns,
            "hard_negatives": self.hns,
            "coverage_gaps": self.gaps,
            "upstream_errors": self.ues,
            "trailer": trailer,
            "typesetting": typesetting,
        }


def _sent_cap(para: str) -> str:
    """Capitalize every sentence start in a body paragraph.

    Role phrases (``the Customer``) are lowercase mid-sentence by
    design, but a sentence opened by one must still start capital
    ("... Agreement. The Customer shall ..."). Only a letter
    immediately after a sentence-ending ". " / "! " / "? " is
    touched, so decimals, clause numbers and abbreviations without
    a following space are unaffected.
    """
    return re.sub(
        r"([.!?]\s+)([a-z])",
        lambda m: m.group(1) + m.group(2).upper(),
        para,
    )


class Num:
    """Section/clause numbering for one contract.

    Numbered contracts use plain ``1.`` / ``1.1``; unnumbered
    contracts carry no numbers and ALL-CAPS section headings.
    """

    def __init__(self, numbered: bool):
        self.numbered = numbered
        self.sec = 0
        self.sub = 0

    def section(self, title: str) -> tuple[str | None, str, str]:
        """Start a section; returns (clause number, heading line, heading)."""
        self.sec += 1
        self.sub = 1
        if self.numbered:
            return f"{self.sec}.1", f"{self.sec}. {title}", title
        return None, title.upper(), title.upper()

    def clause_no(self) -> str | None:
        """Next sub-clause number within the current section."""
        self.sub += 1
        return f"{self.sec}.{self.sub}" if self.numbered else None


def H_defs(term, meaning):
    return [f'"{term}" means {meaning}.']


def H_term(start, yrs, end):
    return [
        f"This Agreement shall begin on {start} and shall run for "
        f"{yrs} years. It shall come to an end on {end}, unless it is "
        "brought to an end sooner under the provisions of this "
        "Agreement that deal with termination."
    ]


def H_warranty_share(pa, pb):
    return [
        f"{pa} warrants that it is entitled to pass the Confidential "
        f"Material to {pb}."
    ]


def H_warranty_licence(pa):
    return [
        f"{pa} warrants that it has the authority to grant the licence "
        "under this Agreement and that the services shall be carried "
        "out with reasonable skill and care."
    ]


def H_dataprot(pa, pb, hours):
    return [
        f"{pa} shall process the personal information of {pb}'s "
        f"employees only on {pb}'s instructions, shall protect that "
        f"information with reasonable security measures, shall notify "
        f"{pb} within {hours} hours of learning of a breach affecting "
        "that information, and shall erase the information within 30 "
        "days after this Agreement ends."
    ]


def H_nonsol(months):
    return [
        f"For {months} months after this Agreement ends, neither party "
        "shall take on a senior employee of the other party who worked "
        "on this Agreement, or approach the other party's customers "
        "directly for competing work."
    ]


def H_entire():
    return [
        "This Agreement is the entire agreement between the parties "
        "on its subject matter. It takes the place of all earlier talks "
        "and agreements on that subject. It may be changed only by a "
        "document in writing signed by both parties."
    ]


def H_severability():
    return [
        "If any part of this Agreement is found to be invalid, that part "
        "shall be cut out and the remainder of this Agreement shall stay "
        "in force."
    ]


def H_goodfaith():
    return [
        "The parties shall act together in support of the aims of "
        "this Agreement and shall treat one another fairly in all "
        "their dealings under it."
    ]


# ---------------------------------------------------------------------------
# One skeleton, twelve parameter sets.
#
# Section order (numbered): 1 Definitions; 2 Confidentiality;
# 3 Term and Renewal; 4 Ending the Agreement; 5 Payment;
# 6 Liability; 7 Cover for Loss; 8 Intellectual Property;
# 9 Law and Disputes; 10 Events Beyond Control and Data;
# 11 Notices; 12 Assignment; 13 Survival and General;
# 14 Staff and Severability; 15 Warranties; 16 Delivery;
# 17 Cooperation (ambiguous good-faith clause only, 2 contracts);
# 18 Confidentiality (misleading heading: an indemnity clause);
# 19 Cover for Loss (misleading heading: a confidentiality clause).
# Unnumbered contracts use the same sections with ALL-CAPS
# headings and no numbers; their survival clause and warranty
# clause carry no "Clause N" references (none exist to cite).
#
# Gold conventions (design docs/m3/07 §2, read against
# backend/app/services/risk_rules.py — the triggers, not the code,
# are what gold follows; see docs/m3/34 §5 for the full list):
# LC-03 fires once per cap clause against the FIRST uncapped
# indemnity; LC-04 is [cap-b, indemnity, first payment clause
# with amounts], cap below that payment clause's FIRST amount,
# same currency. IS-02 evidence is [indemnity, LAST cap clause];
# every contract carries a reciprocal indemnity naming the other
# party, which defeats IS-03 everywhere, so IS-01 stands alone on
# each indemnity. TR-01 uses exit-right holders ("either party"
# names none, so it never suppresses; the same holder does not
# suppress). TR-02 needs exit + no notice-period pattern + no
# "immediate". AR-02 needs opt-out days < 30; AR-03 needs opt-out
# with no "in writing"/"written notice". PT-04 fires ONCE per
# unordered pair, partner search only over LATER payment clauses,
# and needs positive evidence (same top-level section here) — so at
# most two currency-bearing payment clauses per contract, and NONE
# in the unnumbered contracts (no clause numbers, so no
# same-section evidence and no cross-reference: PT-04 cannot fire
# there). CS-01 evidence is [confidentiality, LAST survival
# clause]; the survival clause lists Clause 2.1 and Clause 2.3
# only. LP-01 pairs the FIRST deadline-bearing clause per verb key
# with the first later clause with a different number and
# compatible form (period + effective pair; two period forms never
# pair); renewal opt-out deadlines are excluded. LP-02 pairs each
# termination notice period with the FIRST notices clause with a
# deemed value. CoC-02 scans only termination-labelled clauses,
# so NO termination clause in any contract uses "may end" or
# "may terminate" — exits are phrased "shall have the right to
# terminate" / "shall be entitled to end" throughout (the force
# majeure clause's "may end" is safe: it is not termination).
# The two misleading-heading clauses (§18/§19) are clean of every
# trigger: the indemnity states a third-party-claim limit and its
# own cap amount, and the confidentiality clause states a
# three-year survival period with exceptions — so neither adds a
# gold annotation, and each is a hard negative for its own
# category instead.
# ---------------------------------------------------------------------------


def build_standard(spec: dict) -> dict:
    """Build one contract from its parameter set; returns the B dict."""
    RA = f"the {spec['a_role']}"
    RB = f"the {spec['b_role']}"
    numbered = spec["scheme"] == "numbered-1.1"
    _b = B(
        spec["id"],
        spec["split"],
        spec["kind"],
        spec["ctype"],
        spec["scheme"],
        spec["title"],
        f"Between {spec['a_co']} ({RA}) and {spec['b_co']} ({RB}).",
        [
            f"This Agreement is made on {spec['date']} between "
            f"{spec['a_co']} ({RA}) and {spec['b_co']} ({RB}). "
            f"{spec['purpose'][0].upper() + spec['purpose'][1:]}"
        ],
    )
    n = Num(numbered)
    ix: dict[str, int] = {}

    def C(
        label,
        paras,
        section=None,
        table=None,
        ambiguous=False,
        span=False,
        secondary=None,
        notes=None,
    ):
        if section is not None:
            num, head_line, head = n.section(section)
        else:
            num = n.clause_no()
            head_line, head = None, None
        body = list(paras)
        # Every clause body is a sentence start, so its first letter
        # is capital. This matters, not just for drafting: the
        # segmenter's numbered-boundary rule only splits a numbered
        # line whose text after the number starts uppercase
        # (``rest[0].isupper()``) — a body beginning "the ..." would
        # never split and whole sections would merge into one
        # "other" segment. The same rule is applied to every
        # sentence start inside the body (role phrases such as
        # "the Customer" render lowercase mid-sentence by design,
        # but a sentence must still open capital).
        body = [_sent_cap(p) for p in body]
        body[0] = body[0][0].upper() + body[0][1:]
        if num is not None:
            body[0] = f"{num} " + body[0]
        return _b.add(
            label,
            body,
            number=num,
            heading_line=head_line,
            heading=head,
            table=table,
            ambiguous=ambiguous,
            span_page_break=span,
            secondary=secondary,
            notes=notes,
        )

    # --- 1 Definitions ---------------------------------------------------
    ix["defs"] = C(
        "definitions",
        H_defs(
            "Confidential Material",
            f"all business information {RA} gives to {RB} under this "
            "Agreement, including price lists, customer lists, sales plans "
            "and product designs, in any form, but not information that is "
            "already public",
        ),
        section="Definitions",
    )

    # --- 2 Confidentiality ----------------------------------------------
    # Three drafting variants rotate across the twelve contracts
    # (spec["conf_variant"] = position in SPECS % 3), so the
    # confidentiality families the R2 fix must recognise are spread
    # across both splits instead of one phrasing dominating. Every
    # variant keeps the gold triggers exact:
    #   conf1 — a 6-month survival pattern (CS-02) + exceptions stated
    #     (so CS-03 does NOT fire); the survival pattern also defeats
    #     CS-01 regardless of the survival-clause listing.
    #   conf2 — NO survival pattern and NO exceptions pattern
    #     (CS-01 + CS-03 both fire; the survival clause lists
    #     Clauses 2.1 and 2.3 only, never this clause).
    #   conf3 — a 3-year survival pattern + exceptions stated
    #     (clean: no CS rule fires; also listed in the survival clause).
    # Families covered: hold in confidence (V0 conf1, V0 mis_conf),
    # keep confidential (V0 conf2, V1 mis_conf), treat ... as
    # confidential incl. long noun phrases 43–60+ chars (V1 conf1,
    # V1 conf2, V2 mis_conf), protect (V0 conf3, V2 conf1),
    # restrict disclosure (V1 conf3), prohibit unauthorised use or
    # disclosure (V2 conf2), surviving obligations (V2 conf3).
    # V1 conf2 also mentions damages for a disclosure in breach —
    # a confidentiality clause mentioning damages, as natural
    # drafting, with no extra risk trigger (CS rules read only
    # survival/exceptions patterns).
    _cv = spec.get("conf_variant", 0)
    if _cv == 0:
        _conf1 = [
            f"{RB} shall keep the Confidential Material in confidence for "
            "6 months after this Agreement ends. This duty shall not cover "
            "information that is already public.",
        ]
        _conf2 = [
            f"{RA} shall keep {RB}'s methods and pricing confidential, "
            "and shall not pass them to any person outside its own staff "
            "who need them for the work under this Agreement. The duty "
            "shall run for the term of this Agreement.",
        ]
        _conf3 = [
            f"{RB} shall protect {RA}'s price lists and customer lists "
            "as confidential for three years after this Agreement ends. "
            "This duty shall not cover information that is already public "
            "or information that must be disclosed because the law "
            "requires it.",
        ]
    elif _cv == 1:
        _conf1 = [
            f"{RB} shall treat the Confidential Material as confidential "
            "for 6 months after this Agreement ends, and shall not "
            "disclose it to any other person in that period. This duty "
            "shall not cover information that is already public.",
        ]
        _conf2 = [
            f"{RA} shall treat {RB}'s detailed pricing schedules, "
            "customer account records and product development plans as "
            "confidential, and shall not use them for any purpose other "
            "than the work under this Agreement. The duty shall run for "
            "the term of this Agreement. If "
            f"{RA} discloses any of that information in breach of this "
            "clause, "
            f"{RA} shall be responsible for the loss that disclosure causes.",
        ]
        _conf3 = [
            f"{RB} shall restrict disclosure of {RA}'s price lists and "
            "customer lists, and shall keep them confidential for three "
            "years after this Agreement ends. This duty shall not cover "
            "information that is already public or information that must "
            "be disclosed because the law requires it.",
        ]
    else:
        _conf1 = [
            f"{RB} shall protect the Confidential Material from "
            "unauthorised disclosure for 6 months after this Agreement "
            "ends. This duty shall not cover information that is already "
            "public.",
        ]
        _conf2 = [
            f"{RA} shall not use or disclose {RB}'s methods and pricing, "
            "and shall prohibit any unauthorised use or disclosure of "
            "them by its staff. The duty shall run for the term of this "
            "Agreement.",
        ]
        _conf3 = [
            "The duty to keep "
            f"{RA}'s price lists, customer lists and sales plans "
            "confidential shall survive the ending of this Agreement for "
            "three years. This duty shall not cover information that is "
            "already public or information that must be disclosed "
            "because the law requires it.",
        ]
    ix["conf1"] = C(
        "confidentiality",
        _conf1,
        section="Confidentiality",
    )
    ix["conf2"] = C(
        "confidentiality",
        _conf2,
    )
    ix["conf3"] = C(
        "confidentiality",
        _conf3,
    )
    # Clause 2.4 (unnumbered: no number): definitions/exceptions with
    # NO operative obligation — what is NOT Confidential Material.
    # Gold label ``definitions``; a hard negative for
    # confidentiality_survival (no confidentiality duty is stated
    # here, so no CS rule may cite it). The numbered form cites
    # Clause 1.1 (the definition clause); the unnumbered form cites
    # no clause number (none exists to cite).
    if numbered:
        _conf_ex = [
            '"Confidential Material" means the business information '
            "described in Clause 1.1, and does not include information "
            "that is already public, information developed independently "
            "of this Agreement, or information that a party must "
            "disclose because the law requires it.",
        ]
    else:
        _conf_ex = [
            '"Confidential Material" means the business information '
            "described above, and does not include information that is "
            "already public, information developed independently of this "
            "Agreement, or information that a party must disclose "
            "because the law requires it.",
        ]
    ix["conf_ex"] = C("definitions", _conf_ex)

    # --- 3 Term and Renewal ----------------------------------------------
    ix["term"] = C(
        "term",
        H_term(
            spec["start"],
            spec["years"],
            spec["end"],
        ),
        section="Term and Renewal",
    )
    ix["ren_a"] = C(
        "renewal",
        [
            "When the initial period comes to an end, this Agreement shall "
            "renew automatically for further periods of one year each. The "
            "renewal shall happen without the parties having to do "
            "anything more.",
        ],
    )
    if spec["term_first"]:
        ix["ren_b"] = C(
            "renewal",
            [
                "The term of this Agreement is two years. When that term "
                "comes to an end, this Agreement shall renew automatically "
                "for further periods of one year each, unless "
                f"{RA} gives notice that it does not wish to renew at least "
                "14 days before the term ends.",
            ],
        )
    else:
        ix["ren_b"] = C(
            "renewal",
            [
                "This Agreement shall renew automatically for further "
                "periods of one year each, unless "
                f"{RA} gives notice that it does not wish to renew at least "
                "14 days before the term ends.",
            ],
        )
    ix["ren_c"] = C(
        "renewal",
        [
            "This Agreement shall renew automatically for further periods "
            "of one year each, unless either party gives 90 days' notice "
            "in writing before the renewal date that it does not wish to renew.",
        ],
    )

    # --- 4 Ending the Agreement ------------------------------------------
    ix["term_a"] = C(
        "termination",
        [
            f"{RA} shall have the right to terminate this Agreement by "
            "giving written notice.",
        ],
        section="Ending the Agreement",
    )
    ix["term_b"] = C(
        "termination",
        [
            "Either party shall be entitled to end this Agreement if the "
            "other party is in breach of a material obligation under this "
            "Agreement, by giving 30 days' written notice.",
        ],
    )
    ix["term_c"] = C(
        "termination",
        [
            f"{RA} shall have the right to terminate this Agreement at any "
            f"time. If {RA} ends this Agreement under this clause, {RA} "
            "shall pay for all work completed up to the end date.",
        ],
    )

    # --- 5 Payment --------------------------------------------------------
    ix["pay_a"] = C(
        "payment",
        [
            f"{RA} shall pay {RB} a fee of KES {spec['fee']:,} "
            f"{spec['fee_purpose']}. The fee is payable in advance for each "
            "year of the term.",
        ],
        section="Payment",
    )
    ix["pay_b"] = C(
        "payment",
        [
            f"If {RA} is late in paying an invoice, {RB} shall raise the "
            f"matter with {RA} at their next meeting and the parties shall "
            "agree a new date for payment between themselves.",
        ],
    )
    ix["pay_c"] = C(
        "payment",
        [
            f"{RA} may deduct any amount {RB} owes it from sums due under "
            "this Agreement.",
        ],
    )
    ix["pay_d"] = C(
        "payment",
        [
            f"{RB} shall charge USD {spec['usd']:,} for extra work "
            f"requested by {RA} outside the scope of Schedule 1.",
        ],
    )
    ix["pay_e"] = C(
        "payment",
        [
            f"{RA} shall pay for reasonable expenses within 14 days of "
            "receiving a correct invoice. If payment is more than 7 days "
            "late, interest shall be charged at 1.5% per month on the "
            "unpaid amount.",
        ],
    )


    # --- 6 Liability ------------------------------------------------------
    ix["cap_a"] = C(
        "liability_cap",
        [
            "The total liability of either party under this Agreement shall "
            "be limited to a sum that is just and reasonable in all the "
            "circumstances. Neither party shall be liable for loss of "
            "profits or for indirect loss.",
        ],
        section="Liability",
    )
    ix["cap_b"] = C(
        "liability_cap",
        [
            "The total liability of either party shall not exceed "
            f"KES {spec['cap']:,}. This cap does not apply to claims about "
            "the shade of the sample cartons.",
        ],
    )

    # --- 7 Cover for Loss --------------------------------------------------
    ix["ind_a"] = C(
        "indemnity",
        [
            f"{RB} shall indemnify and hold harmless {RA} for any and all "
            "losses howsoever arising from the use of the Confidential "
            f"Material. {RB} shall meet its own costs of any claim.",
        ],
        section="Cover for Loss",
    )
    ix["ind_b"] = C(
        "indemnity",
        [
            f"{RA} shall indemnify and hold harmless {RB} for all "
            f"claims arising from {RA}'s breach of this Agreement and "
            "from any disclosure of the Confidential Material by "
            f"{RA}. {RA} shall meet the costs of any such claim.",
        ],
    )

    # --- 8 Intellectual Property -------------------------------------------
    ix["ip_a"] = C(
        "ip",
        [
            f"All {spec['work']} created by {RB} for {RA} under this "
            f"Agreement shall belong to {RA} once paid for.",
        ],
        section="Intellectual Property",
    )
    ix["ip_b"] = C(
        "ip",
        [
            f"{RB} grants a licence to use its {spec['tool']} for the "
            f"project, and {RA} shall use that {spec['tool']} only as "
            f"directed by {RB}.",
        ],
    )
    ix["ip_c"] = C(
        "ip",
        [
            f"All {spec['work']} created by {RB} for {RA} under this "
            f"Agreement shall belong to {RB}.",
        ],
    )
    ix["ip_d"] = C(
        "ip",
        [
            f"{RB} shall keep ownership of its pre-existing templates "
            f"and grants {RA} a licence to use them for {RA}'s own "
            "business.",
        ],
    )

    # --- 9 Law and Disputes ------------------------------------------------
    if spec["no_gov"]:
        ix["dis_a"] = C(
            "dispute_resolution",
            [
                "Any dispute arising under this Agreement shall be settled "
                "by negotiation for 30 days, and if that fails, by "
                "arbitration in Nairobi.",
            ],
            section="Law and Disputes",
        )
        ix["dis_b"] = C(
            "dispute_resolution",
            [
                "Any dispute about the scope of the work may also be "
                "settled by arbitration in Nairobi.",
            ],
        )
    else:
        ix["gov_a"] = C(
            "governing_law",
            [
                "This Agreement is governed by the laws of Kenya.",
            ],
            section="Law and Disputes",
        )
        ix["gov_b"] = C(
            "governing_law",
            [
                "This Agreement is governed by the laws of Kenya. The "
                f"courts of {spec['gov_forum']} shall have exclusive "
                "jurisdiction over any dispute arising under this Agreement.",
            ],
        )
        if spec["gov_c"] == "clean":
            ix["gov_c"] = C(
                "governing_law",
                [
                    "This Agreement is governed by the laws of Kenya. The "
                    "courts of Nairobi shall have "
                    "exclusive jurisdiction over any dispute arising under "
                    "this Agreement.",
                ],
            )
        elif spec["gov_c"] == "firing":
            ix["gov_c"] = C(
                "governing_law",
                [
                    "This Agreement is governed by the laws of Kenya. "
                    f"The courts of {spec['gov_forum2']} shall have "
                    "exclusive jurisdiction over any dispute arising under "
                    "this Agreement.",
                ],
            )
        ix["dis_a"] = C(
            "dispute_resolution",
            [
                "Any dispute arising under this Agreement shall be settled "
                "by negotiation for 30 days, and if that fails, by "
                "arbitration in Nairobi.",
            ],
        )
        ix["dis_b"] = C(
            "dispute_resolution",
            [
                "Any dispute about the scope of the work may also be "
                "settled by arbitration in Nairobi.",
            ],
        )
    if spec["dispute_c"]:
        ix["dis_c"] = C(
            "dispute_resolution",
            [
                "Any dispute about delivery dates may also be settled by "
                "arbitration in Nairobi.",
            ],
        )

    # --- 10 Events Beyond Control and Data ----------------------------------
    ix["fm"] = C(
        "force_majeure",
        [
            f"If {spec['fm_event']} prevents a party from performing, that "
            "party shall not be liable for the delay while the event "
            "continues, provided it notifies the other party within 5 "
            "business days. If the event lasts more than 60 days, either "
            "party may end this Agreement.",
        ],
        section="Events Beyond Control and Data",
        span=(spec["kind"] == "pdf"),
        secondary="termination",
    )
    ix["dp"] = C("data_protection", H_dataprot(RB, RA, "72"))

    # --- 11 Notices ----------------------------------------------------------
    ix["not_a"] = C(
        "notices",
        [
            "Any notice under this Agreement must be given in writing. A "
            "notice sent by post shall be treated as received 45 days "
            "after posting. A notice sent by email shall be effective 14 "
            "days after it is sent.",
        ],
        section="Notices",
    )
    ix["not_b"] = C(
        "notices",
        [
            "A notice of a claim under this Agreement shall be treated as "
            "given when it reaches the other party.",
        ],
    )
    ix["not_c"] = C(
        "notices",
        [
            f"{RA} shall notify {RB} within 14 days of discovering a "
            "defect in the work supplied.",
        ],
    )


    # --- 12 Assignment -------------------------------------------------------
    ix["asg_a"] = C(
        "assignment",
        [
            "Either party may assign its rights under this Agreement to "
            "any person, and may transfer its obligations in the same way.",
        ],
        section="Assignment",
    )
    ix["asg_b"] = C(
        "assignment",
        [
            f"If {RA}'s ownership changes, {RB} shall be told about the "
            "change within 14 days.",
        ],
    )
    ix["asg_c"] = C(
        "assignment",
        [
            "Neither party may assign this Agreement without the other "
            f"party's written consent, except that {RA} may assign to a "
            "company in the same group.",
        ],
    )
    ix["asg_d"] = C(
        "assignment",
        [
            f"{RB} may assign this Agreement to a company in the same "
            f"group if it gives {RA} 30 days' written notice before the "
            "assignment.",
        ],
    )
    if spec["assign_e"]:
        ix["asg_e"] = C(
            "assignment",
            [
                "Neither party may assign this Agreement without the other "
                f"party's written consent, except that {RB} may assign to "
                "a buyer of its business if it gives 30 days' written "
                "notice before the assignment.",
            ],
        )

    # --- 13 Survival and General ----------------------------------------------
    if numbered:
        ix["surv"] = C(
            "survival",
            [
                "Clause 2.1 and Clause 2.3 shall continue in force after "
                "this Agreement ends, and shall bind the parties for the "
                "periods stated in those provisions.",
            ],
            section="Survival and General",
        )
    else:
        ix["surv"] = C(
            "survival",
            [
                "The confidentiality duties set out above shall continue in "
                "force after this Agreement ends, and shall bind the "
                "parties for the periods stated in those provisions.",
            ],
            section="Survival and General",
        )
    ix["entire"] = C("entire_agreement", H_entire())

    # --- 14 Staff and Severability ----------------------------------------------
    ix["nonsol"] = C(
        "non_solicitation", H_nonsol("12"), section="Staff and Severability"
    )
    ix["sev"] = C("other", H_severability())

    # --- 15 Warranties ------------------------------------------------------------
    if spec["ctype"] == "nda":
        ix["warr"] = C("warranties", H_warranty_share(RB, RA), section="Warranties")
    else:
        ix["warr"] = C("warranties", H_warranty_licence(RB), section="Warranties")

    # --- 16 Delivery ----------------------------------------------------------------
    deliv = spec["deliv_by"]
    recip = spec["deliv_to"]
    if spec["kind"] == "docx":
        ix["deliv"] = C(
            "delivery",
            [
                f"{deliv} shall deliver {spec['deliv_what']} to {recip} at "
                f"{spec['deliv_where']} by {spec['deliv_when']}, and "
                "delivery shall be completed on that date. "
                f"{recip} shall pay KES 25,000 on delivery of the first batch.",
            ],
            section="Delivery",
            table=[
                ["Batch", "Delivery date", "Amount"],
                ["First batch", spec["deliv_when"], "KES 25,000"],
                ["Second batch", spec["deliv_when2"], "KES 25,000"],
            ],
        )
    elif spec["multipara"]:
        ix["deliv"] = C(
            "delivery",
            [
                f"{deliv} shall deliver {spec['deliv_what']} to {recip} at "
                f"{spec['deliv_where']} by {spec['deliv_when']}, and "
                "delivery shall be completed on that date. "
                f"{recip} shall pay KES 25,000 on delivery of the first batch.",
                f"{recip} may inspect what is delivered within 5 business "
                "days and may reject anything that is damaged or does not "
                "match the description in Schedule 1.",
            ],
            section="Delivery",
        )
    else:
        ix["deliv"] = C(
            "delivery",
            [
                f"{deliv} shall deliver {spec['deliv_what']} to {recip} at "
                f"{spec['deliv_where']} by {spec['deliv_when']}, and "
                "delivery shall be completed on that date. "
                f"{recip} shall pay KES 25,000 on delivery of the first batch. "
                f"{recip} may inspect what is delivered within 5 business "
                "days and may reject anything that is damaged or does not "
                "match the description in Schedule 1.",
            ],
            section="Delivery",
        )
    if spec["id"] == "m3c-r2-distribution-01":
        ix["a02"] = C(
            "payment",
            [
                f"{RA} shall pay {RB} in due course for any extra services "
                f"{RB} provides at {RA}'s request.",
            ],
        )

    # --- 17 Cooperation (ambiguous only, 2 contracts) ------------------------------
    if spec["ambiguous"]:
        ix["good"] = C("other", H_goodfaith(), section="Cooperation", ambiguous=True)

    # --- 18/19 Misleading headings (targeted defect) ------------------------------
    # Heading/body mismatch by design (taxonomy v0.2 §3.4: the body
    # decides the label, the heading is only a hint). Both clauses
    # are clean of every risk trigger, so neither adds a gold
    # annotation; each is a hard negative for its own category.
    # The indemnity clause carries confidentiality vocabulary (the
    # Confidential Material) and a confidentiality heading; the
    # confidentiality clause carries a "Cover for Loss" heading.
    ix["mis_ind"] = C(
        "indemnity",
        [
            f"{RB} shall indemnify and hold harmless {RA} for any "
            "third-party claim arising from the disclosure of the "
            f"Confidential Material. {RB} shall inform {RA} promptly of "
            "any such claim and shall let "
            f"{RA} control the defence of the claim. This indemnity is "
            "limited to KES 50,000.",
        ],
        section="Confidentiality",
        secondary="confidentiality",
        notes=(
            "Heading says 'Confidentiality'; body indemnifies — labelled "
            "indemnity on operative effect (02 §3.4). Clean of every "
            "indemnity trigger: third-party-claim limit and its own cap."
        ),
    )
    if _cv == 0:
        _mis_conf = [
            f"{RA} shall hold the Confidential Material in confidence for "
            "three years after this Agreement ends. This duty shall not "
            "cover information that is already public or information that "
            "must be disclosed because the law requires it.",
        ]
    elif _cv == 1:
        _mis_conf = [
            f"{RA} shall keep the Confidential Material confidential for "
            "three years after this Agreement ends, and shall not permit "
            "any other person to use it. This duty shall not cover "
            "information that is already public or information that must "
            "be disclosed because the law requires it.",
        ]
    else:
        _mis_conf = [
            f"{RA} shall treat the Confidential Material as confidential "
            "for three years after this Agreement ends, and shall take "
            "reasonable steps to protect it from disclosure. This duty "
            "shall not cover information that is already public or "
            "information that must be disclosed because the law requires it.",
        ]
    ix["mis_conf"] = C(
        "confidentiality",
        _mis_conf,
        section="Cover for Loss",
        secondary="indemnity",
        notes=(
            "Heading says 'Cover for Loss'; body states a confidentiality "
            "duty — labelled confidentiality on operative effect "
            "(02 §3.4). Clean of every confidentiality trigger: three-year "
            "survival period with exceptions stated."
        ),
    )

    # --- Annotations ----------------------------------------------------------
    _b.ann(
        "confidentiality_survival",
        "low",
        [ix["conf1"]],
        "Confidentiality duty states 6 months after the end, below "
        "the fixed 12-month threshold (CS-02).",
    )
    _b.ann(
        "confidentiality_survival",
        "medium",
        [ix["conf2"], ix["surv"]],
        "Confidentiality clause states no survival pattern and the "
        "survival clause lists Clause 2.1 and Clause 2.3 only, not "
        "this clause (CS-01).",
    )
    _b.ann(
        "confidentiality_survival",
        "low",
        [ix["conf2"]],
        "Confidentiality clause states no exceptions pattern (CS-03).",
    )
    _b.ann(
        "auto_renewal",
        "high",
        [ix["ren_a"]],
        "Automatic renewal with no opt-out pattern at all (AR-01).",
    )
    _b.ann(
        "auto_renewal",
        "high",
        [ix["ren_b"]],
        "Automatic renewal with a 14-day opt-out, below the fixed "
        "30-day threshold, and no written-notice method "
        "(AR-02 + AR-03, merged).",
    )
    _b.ann(
        "termination_rights",
        "high",
        [ix["term_a"]],
        "Exit right named for the first party only, with no notice "
        "period and no immediate-effect phrase (TR-01 + TR-02, "
        "merged).",
    )
    _b.ann(
        "termination_rights",
        "medium",
        [ix["term_b"]],
        "Termination for breach with no cure-period pattern (TR-04).",
    )
    _b.ann(
        "termination_rights",
        "high",
        [ix["term_c"]],
        "Exit right named for the first party only, with no notice "
        "period, and one-sided payment consequences "
        "(TR-01 + TR-02 + TR-03, merged).",
    )
    _b.ann(
        "payment_terms",
        "medium",
        [ix["pay_a"]],
        "Fee stated with no timing pattern (PT-01).",
    )
    _b.ann(
        "payment_terms",
        "medium",
        [ix["pay_b"]],
        "Late payment named with no consequence pattern (PT-02).",
    )
    _b.ann(
        "payment_terms",
        "low",
        [ix["pay_c"]],
        "Set-off stated with no limit or condition pattern (PT-03).",
    )
    if numbered:
        _b.ann(
            "payment_terms",
            "medium",
            [ix["pay_a"], ix["pay_d"]],
            "Amounts stated in KES and in USD with no conversion "
            "pattern, in the same top-level payment section (PT-04).",
        )
    _b.ann(
        "liability_cap",
        "medium",
        [ix["cap_a"]],
        "Cap clause states no cap amount and no exclusion pattern (LC-01).",
    )
    _b.ann(
        "liability_cap",
        "low",
        [ix["cap_b"]],
        "Cap amount with an exclusion naming a category the rule "
        "does not recognise (shade of the sample cartons) (LC-02).",
    )
    _b.ann(
        "liability_cap",
        "high",
        [ix["cap_a"], ix["ind_a"]],
        "Cap clause with no reference to the indemnity, while the "
        "indemnity states no cap of its own (LC-03).",
    )
    _b.ann(
        "liability_cap",
        "high",
        [ix["cap_b"], ix["ind_a"]],
        "Second cap clause, also with no reference to the indemnity (LC-03).",
    )
    if not spec["high_cap"]:
        _b.ann(
            "liability_cap",
            "critical",
            [ix["cap_b"], ix["ind_a"], ix["pay_a"]],
            "Cap below the fees figure, with an uncapped indemnity (LC-04).",
        )
    _b.ann(
        "indemnity_scope",
        "high",
        [ix["ind_a"]],
        "Broad trigger (any and all losses, howsoever arising) "
        "with no limiting pattern (IS-01). The reciprocal indemnity "
        "defeats IS-03, so IS-01 stands alone here.",
    )
    _b.ann(
        "indemnity_scope",
        "high",
        [ix["ind_a"], ix["cap_b"]],
        "Indemnity states no cap and no link to the last cap clause (IS-02).",
    )
    _b.ann(
        "indemnity_scope",
        "high",
        [ix["ind_b"]],
        "Broad trigger (all claims) with no limiting pattern (IS-01).",
    )
    _b.ann(
        "indemnity_scope",
        "high",
        [ix["ind_b"], ix["cap_b"]],
        "Second indemnity states no cap and no link to the last "
        "cap clause (IS-02).",
    )
    _b.ann(
        "ip_ownership",
        "medium",
        [ix["ip_a"]],
        "Created-work ownership with no pre-existing-material pattern (IP-01).",
    )
    _b.ann(
        "ip_ownership",
        "medium",
        [ix["ip_b"]],
        "Licence grant with no scope pattern (IP-02).",
    )
    _b.ann(
        "ip_ownership",
        "medium",
        [ix["ip_c"]],
        "Second created-work ownership statement with no "
        "pre-existing-material pattern (IP-01).",
    )
    _b.ann(
        "ip_ownership",
        "high",
        [ix["ip_a"], ix["ip_c"]],
        "Two ownership statements, different parties, same work (IP-03).",
    )
    if not spec["no_gov"]:
        _b.ann(
            "governing_law",
            "low",
            [ix["gov_a"]],
            "Governing law named with no forum pattern (GL-02).",
        )
        _b.ann(
            "governing_law",
            "high",
            [ix["gov_b"], ix["dis_a"]],
            "Governing-law forum differs from the first dispute "
            "clause's forum (GL-03).",
        )
        if spec["gov_c"] == "firing":
            _b.ann(
                "governing_law",
                "high",
                [ix["gov_c"], ix["dis_a"]],
                "Second governing-law clause names a forum that "
                "differs from the first dispute clause's forum "
                "(GL-03).",
            )
    _b.ann(
        "limitation_period",
        "high",
        [ix["dp"], ix["not_c"]],
        "Same notify duty within 72 hours in one span and within "
        "14 days in another (LP-01).",
    )
    _b.ann(
        "limitation_period",
        "high",
        [ix["term_b"], ix["not_a"]],
        "30-day termination notice period against a 14-day "
        "effective period, and the deemed-received period "
        "(45 days) is longer than the notice period "
        "(LP-01 + LP-02, merged).",
    )
    _b.ann(
        "limitation_period",
        "low",
        [ix["not_b"]],
        "Notices clause states no address or method (LP-03).",
    )
    _b.ann(
        "limitation_period",
        "low",
        [ix["not_c"]],
        "Notices clause states no address or method (LP-03).",
    )
    _b.ann(
        "change_of_control",
        "high",
        [ix["asg_a"]],
        "Assignment with no restriction and no change-of-control pattern (CoC-01).",
    )
    _b.ann(
        "change_of_control",
        "medium",
        [ix["asg_b"], ix["term_c"]],
        "Change-of-control pattern with no exit right for the other "
        "party in the assignment span or in any termination clause "
        "(CoC-02).",
    )
    _b.ann(
        "change_of_control",
        "low",
        [ix["asg_c"]],
        "Consent exception for group-company assignment with no notice duty (CoC-03).",
    )

    # --- Hard negatives --------------------------------------------------------
    _b.hn(
        "liability_cap",
        ix["pay_e"],
        "Payment clause states expenses only; no cap amount or exclusion pattern.",
    )
    _b.hn(
        "liability_cap",
        ix["deliv"],
        "Delivery clause states a delivery amount; it is not a liability-cap clause.",
    )
    _b.hn(
        "indemnity_scope",
        ix["cap_a"],
        "Cap clause states a cap; it is not an indemnity.",
    )
    _b.hn(
        "indemnity_scope",
        ix["fm"],
        "Force-majeure span states no liability for delay but no "
        "party covers the other's loss.",
    )
    _b.hn(
        "indemnity_scope",
        ix["mis_ind"],
        "Misleading-heading indemnity: third-party-claim limit and "
        "its own cap amount, so no indemnity-scope rule fires on it.",
    )
    _b.hn(
        "termination_rights",
        ix["fm"],
        "Ending right sits inside a force-majeure span; the "
        "termination rules do not read force-majeure spans.",
    )
    _b.hn(
        "termination_rights",
        ix["term"],
        "Term clause states duration only; no exit right.",
    )
    _b.hn("auto_renewal", ix["term"], "Term clause states duration only; no renewal.")
    _b.hn(
        "auto_renewal",
        ix["ren_c"],
        "Clean renewal clause: 90-day written opt-out, above the "
        "fixed threshold and with a written-notice method.",
    )
    _b.hn(
        "payment_terms",
        ix["pay_e"],
        "Clean payment clause: timing and late-payment consequence both stated.",
    )
    _b.hn(
        "payment_terms",
        ix["deliv"],
        "Delivery clause states a delivery amount; it is not a payment clause.",
    )
    _b.hn(
        "confidentiality_survival",
        ix["conf3"],
        "Clean confidentiality clause: three years after the end, "
        "with exceptions stated.",
    )
    _b.hn(
        "confidentiality_survival",
        ix["dp"],
        "Data-protection duty (keep personal information safe, "
        "notify within 72 hours), not a confidentiality duty, so no "
        "confidentiality-survival candidate.",
    )
    _b.hn(
        "confidentiality_survival",
        ix["mis_conf"],
        "Misleading-heading confidentiality clause: three-year "
        "survival period with exceptions stated, so no "
        "confidentiality-survival rule fires on it.",
    )
    _b.hn(
        "confidentiality_survival",
        ix["conf_ex"],
        "Definitions/exceptions clause: states what is NOT "
        "Confidential Material, with no operative confidentiality "
        "duty, so no confidentiality-survival rule fires on it.",
    )
    _b.hn(
        "ip_ownership",
        ix["warr"],
        "Warranty of authority to grant a licence, not an ownership "
        "or licence provision.",
    )
    _b.hn(
        "ip_ownership",
        ix["ip_d"],
        "Pre-existing-material ownership with a scoped licence "
        "grant; no IP rule fires.",
    )
    if not spec["no_gov"]:
        _b.hn(
            "governing_law",
            ix["dis_b"],
            "Dispute clause names a forum but no governing-law "
            "candidate cites it (only the FIRST dispute clause is "
            "cited).",
        )
        if spec["gov_c"] == "clean":
            _b.hn(
                "governing_law",
                ix["gov_c"],
                "Governing-law clause names the same forum as the "
                "first dispute clause, so no governing-law rule "
                "fires on it.",
            )
    else:
        _b.hn(
            "governing_law",
            ix["dis_b"],
            "Dispute clause names a forum; the contract has no "
            "governing-law clause at all, so no governing-law "
            "candidate cites it.",
        )
    if spec["dispute_c"]:
        _b.hn(
            "governing_law",
            ix["dis_c"],
            "Second uncited dispute clause; no governing-law candidate cites it.",
        )
    _b.hn(
        "limitation_period",
        ix["dis_a"],
        "Dispute clause states a negotiation period, not a notice deadline.",
    )
    _b.hn("limitation_period", ix["pay_e"], "Payment timing is not a notice deadline.")
    _b.hn(
        "change_of_control",
        ix["asg_d"],
        "Group-only assignment with a notice duty; no CoC rule fires.",
    )
    if spec["assign_e"]:
        _b.hn(
            "change_of_control",
            ix["asg_e"],
            "Consent exception for buyer assignment WITH a notice "
            "duty; no CoC rule fires.",
        )
    if spec["id"] == "m3c-r2-distribution-01":
        _b.hn(
            "payment_terms",
            ix["a02"],
            "Natural A-02 clause: no amount, fee or timing pattern, "
            "so all four payment rules abstain.",
        )

    # --- Coverage gaps -----------------------------------------------------------
    if spec["no_gov"]:
        _b.gap(
            "m3b-governing_law-01",
            "This contract has no governing-law clause; the dormant "
            "absence rule is recorded as a coverage gap, never as an "
            "annotation.",
        )
        _b.gap(
            "m3b-missing_provision-01",
            "Missing-provision category is dormant (no playbook); "
            "recorded as a coverage gap, never as an annotation.",
        )

    # --- Upstream errors (observed m2c-rules-4 behaviour, DEV + TEST) --------
    # Recorded from the segmenter's actual labels on these clauses
    # (see the mismatch record, docs/m3/34 §7). Gold is right in
    # every case; the classifier is wrong, and the generator asserts
    # each prediction below matches the segmenter exactly, so a
    # classifier/extractor change breaks generation loudly instead of
    # silently changing the corpus. The predictions below were
    # confirmed by a probe run over the frozen text with the ACTIVE
    # classifier ``m2c-rules-4`` (``~/workspace/probe-r2.py``,
    # scratch, not a deliverable): 30 mismatches in total, of which
    # the 22 consistent ones are recorded here and the 8
    # layout-dependent ones are documented in docs/m3/34 §7 but NOT
    # recorded (same policy as R1's ind_b).
    #
    # (a) The v4 fix WORKS on indemnity: all 36 indemnity clauses
    # (ind_a, ind_b, mis_ind) label ``indemnity`` under v4, so the
    # R1 upstream errors (indemnity -> confidentiality, 24 cases)
    # are GONE and are NOT recorded here. The remaining defect is
    # on the confidentiality side (see (e) below): v4 still misses
    # confidentiality duties phrased without an explicit
    # "confidential" token, which is exactly the R2 targeted defect
    # (CS recall 0.333 TEST under v4).
    # (e) The variant-2 confidentiality clause (conf2, "shall not
    # use or disclose ... and shall prohibit any unauthorised use or
    # disclosure of them by its staff. The duty shall run for the
    # term of this Agreement.") is labelled ``term`` (high
    # confidence) in all four variant-2 contracts (supply-01,
    # distribution-01, supply-02, distribution-02): the clause
    # carries no "confidential"/"confidence" token, and "shall run
    # for the term of this Agreement" carries the term keyword.
    if _cv == 2:
        _b.ue(
            ix["conf2"],
            "term",
            "Variant-2 confidentiality clause (prohibit unauthorised "
            "use or disclosure, no 'confidential' token) labelled "
            "term by the classifier (high confidence).",
        )
    # (b) The severability clause (gold other) is labelled
    # non_solicitation in the eight NUMBERED contracts only: it
    # inherits the "Staff and Severability" section heading, whose
    # words carry the label. In the four unnumbered contracts the
    # layout breaks split it into its own segment and it scores
    # "other" correctly.
    if numbered:
        _b.ue(
            ix["sev"],
            "non_solicitation",
            "Severability clause (gold other) labelled "
            "non_solicitation from the shared 'Staff and "
            "Severability' heading.",
        )
    if not numbered:
        # (c) The two short payment clauses score "other" (low
        # confidence) once split from the PAYMENT heading: the
        # set-off clause ("may deduct any amount ...") and the
        # second-currency clause ("shall charge USD ...") carry too
        # few payment keywords on their own. In numbered contracts
        # the same texts label payment correctly. (Probe run over
        # the frozen text: all four unnumbered contracts split them
        # from the heading — the generator asserts the frozen
        # behaviour, so any future layout shift fails loudly.)
        _b.ue(
            ix["pay_c"],
            "other",
            "Unnumbered: set-off payment clause split from the "
            "PAYMENT heading scores 'other' (low confidence).",
        )
        _b.ue(
            ix["pay_d"],
            "other",
            "Unnumbered: second-currency payment clause split "
            "from the PAYMENT heading scores 'other' (low "
            "confidence).",
        )
        # (d) Governing-law clauses merged into the LAW AND DISPUTES
        # section segment, labelled dispute_resolution — observed in
        # franchise-01 only. In franchise-01, page 3 is a short page
        # (the force-majeure clause forces a page break at its
        # midpoint) where the paragraph gaps outnumber the line-pitch
        # gaps, so the extractor's modal pitch flips to the paragraph
        # gap (22.0 pt) and it inserts ZERO layout breaks on that
        # page — the section still merges. Saas-01's page-3 layout
        # keeps modal pitch 14.0, its gov clauses split, and they
        # label governing_law correctly, so no error is recorded for
        # saas-01 at all. Nda-02's page 3 likewise keeps modal pitch
        # 14.0, so no error is recorded for it either. Franchise-02
        # also labels its gov clauses governing_law correctly, so
        # no error is recorded for it either. The franchise gov_c
        # clause (clean, no forum) labels correctly in both
        # franchise contracts.
        if spec["id"] == "m3c-r2-franchise-01":
            _b.ue(
                ix["gov_a"],
                "dispute_resolution",
                "Unnumbered: governing-law clause merged into the "
                "LAW AND DISPUTES section segment, labelled "
                "dispute_resolution (page-3 modal-pitch flip: the "
                "extractor inserts no layout breaks on that page).",
            )
            _b.ue(
                ix["gov_b"],
                "dispute_resolution",
                "Unnumbered: governing-law clause merged into the "
                "LAW AND DISPUTES section segment, labelled "
                "dispute_resolution (page-3 modal-pitch flip).",
            )

    return _b.build(
        [
            f"Signed for and on behalf of {spec['a_co']} by its director.",
            f"Signed for and on behalf of {spec['b_co']} by its director.",
        ],
        spec["typesetting"],
    )


# ---------------------------------------------------------------------------
# Twelve contract parameter sets (all invented; Kenya, KES, 2033).
# ---------------------------------------------------------------------------

BASE = {
    "gov_c": None,
    "gov_forum2": None,
    "dispute_c": False,
    "assign_e": False,
    "ambiguous": False,
    "term_first": False,
    "high_cap": False,
    "no_gov": False,
    "multipara": False,
    "start": "1 April 2033",
    "years": "2",
    "end": "31 March 2034",
    "date": "14 February 2033",
}


def _spec(
    cid,
    split,
    kind,
    ctype,
    scheme,
    title,
    a_co,
    b_co,
    a_role,
    b_role,
    purpose,
    fee,
    cap,
    usd,
    work,
    tool,
    gov_forum,
    fm_event,
    deliv_by,
    deliv_to,
    deliv_what,
    deliv_where,
    deliv_when,
    deliv_when2,
    fee_purpose,
    typesetting,
    **over,
):
    spec = dict(BASE)
    spec.update(
        {
            "id": cid,
            "split": split,
            "kind": kind,
            "ctype": ctype,
            "scheme": scheme,
            "title": title,
            "a_co": a_co,
            "b_co": b_co,
            "a_role": a_role,
            "b_role": b_role,
            "purpose": purpose,
            "fee": fee,
            "cap": cap,
            "usd": usd,
            "work": work,
            "tool": tool,
            "gov_forum": gov_forum,
            "fm_event": fm_event,
            "deliv_by": deliv_by,
            "deliv_to": deliv_to,
            "deliv_what": deliv_what,
            "deliv_where": deliv_where,
            "deliv_when": deliv_when,
            "deliv_when2": deliv_when2,
            "fee_purpose": fee_purpose,
            "typesetting": typesetting,
        }
    )
    spec.update(over)
    return spec


SPECS = [
    _spec(
        "m3c-r2-nda-01",
        "dev",
        "pdf",
        "nda",
        "numbered-1.1",
        "NON-DISCLOSURE AGREEMENT",
        "Mara Foods Ltd",
        "Aberdare Analytics Ltd",
        "Disclosing Party",
        "Receiving Party",
        "The Disclosing Party has agreed to give business information "
        "to the Receiving Party so the Receiving Party can look at a "
        "proposed food-safety analytics project, on the terms set out "
        "below.",
        937000,
        418000,
        12800,
        "project reports",
        "assessment tools",
        "Mombasa",
        "a flood, storm, or government order",
        "the Receiving Party",
        "the Disclosing Party",
        "the completed assessment report",
        "the Disclosing Party's offices in Nairobi",
        "30 June 2033",
        "30 September 2033",
        "for the assessment work",
        "generous",
        gov_c="clean",
        assign_e=True,
        conf_variant=0,
    ),
    _spec(
        "m3c-r2-service-01",
        "dev",
        "docx",
        "service",
        "numbered-1.1",
        "SERVICES AGREEMENT",
        "Rift Valley Logistics Ltd",
        "Mount Kenya Engineering Ltd",
        "Customer",
        "Provider",
        "The Provider has agreed to carry out engineering services for "
        "the Customer, on the terms set out below.",
        1062000,
        471000,
        15100,
        "training manuals",
        "diagnostic software",
        "Kisumu",
        "an earthquake, flood, or government direction",
        "the Provider",
        "the Customer",
        "the diagnostic kits",
        "the Customer's warehouse in Mombasa",
        "30 June 2033",
        "30 September 2033",
        "for the engineering services",
        "generous",
        term_first=True,
        dispute_c=True,
        assign_e=True,
        conf_variant=1,
    ),
    _spec(
        "m3c-r2-supply-01",
        "dev",
        "pdf",
        "supply",
        "numbered-1.1",
        "SUPPLY AGREEMENT",
        "Tana River Manufacturing Ltd",
        "Turkana Retail Ltd",
        "Supplier",
        "Buyer",
        "The Supplier has agreed to provide goods to the Buyer, on "
        "the terms set out below.",
        796000,
        328000,
        10700,
        "design drawings",
        "design software",
        "Nakuru",
        "a cyclone, flood, or government order",
        "the Supplier",
        "the Buyer",
        "the packaging machinery",
        "the Buyer's warehouse in Kisumu",
        "30 June 2033",
        "30 September 2033",
        "for the goods supplied",
        "tight",
        gov_c="clean",
        assign_e=True,
        multipara=True,
        conf_variant=2,
    ),
    _spec(
        "m3c-r2-saas-01",
        "dev",
        "pdf",
        "saas",
        "unnumbered-caps",
        "SOFTWARE LICENCE AGREEMENT",
        "Ngong Hills Software Ltd",
        "Lamu Business Systems Ltd",
        "Licensor",
        "Licensee",
        "The Licensor has agreed to let the Licensee use its software "
        "under licence, on the terms set out below.",
        1195000,
        581000,
        15900,
        "software modules",
        "platform software",
        "Mombasa",
        "a flood, storm, or government order",
        "the Licensor",
        "the Licensee",
        "the software modules",
        "the Licensee's offices in Nairobi",
        "30 June 2033",
        "30 September 2033",
        "for the subscription",
        "generous",
        gov_c="firing",
        gov_forum2="Kisumu",
        ambiguous=True,
        conf_variant=0,
    ),
    _spec(
        "m3c-r2-franchise-01",
        "dev",
        "pdf",
        "franchise",
        "unnumbered-caps",
        "FRANCHISE AGREEMENT",
        "Kisii Foods Ltd",
        "Nyeri Hospitality Ltd",
        "Franchisor",
        "Franchisee",
        "The Franchisor has agreed to let the Franchisee run a food "
        "business under its franchise, on the terms set out below.",
        733000,
        1320000,
        9800,
        "marketing materials",
        "brand toolkit",
        "Eldoret",
        "a storm, flood, or industrial action",
        "the Franchisor",
        "the Franchisee",
        "the franchise starter pack",
        "the Franchisee's premises in Mombasa",
        "30 June 2033",
        "30 September 2033",
        "for the franchise",
        "bold-small",
        high_cap=True,
        dispute_c=True,
        assign_e=True,
        conf_variant=1,
    ),
    _spec(
        "m3c-r2-distribution-01",
        "dev",
        "docx",
        "distribution",
        "numbered-1.1",
        "DISTRIBUTION AGREEMENT",
        "Kericho Pharma Ltd",
        "Naivasha Distribution Ltd",
        "Manufacturer",
        "Distributor",
        "The Manufacturer has agreed to appoint the Distributor to "
        "distribute its products, on the terms set out below.",
        874000,
        349000,
        11500,
        "technical guides",
        "testing equipment",
        "Kisumu",
        "an earthquake, flood, or government direction",
        "the Manufacturer",
        "the Distributor",
        "the first shipment of products",
        "the Distributor's warehouse in Nakuru",
        "30 June 2033",
        "30 September 2033",
        "for the distribution services",
        "generous",
        gov_c="clean",
        assign_e=True,
        conf_variant=2,
    ),
    _spec(
        "m3c-r2-nda-02",
        "test",
        "pdf",
        "nda",
        "unnumbered-caps",
        "NON-DISCLOSURE AGREEMENT",
        "Kilifi Foods Ltd",
        "Machakos Analytics Ltd",
        "Disclosing Party",
        "Receiving Party",
        "The Disclosing Party has agreed to give business information "
        "to the Receiving Party so the Receiving Party can look at a "
        "proposed logistics analytics project, on the terms set out "
        "below.",
        993000,
        479000,
        13700,
        "assessment reports",
        "review tools",
        "Nakuru",
        "a flood, storm, or government order",
        "the Receiving Party",
        "the Disclosing Party",
        "the completed assessment report",
        "the Disclosing Party's offices in Mombasa",
        "31 July 2033",
        "31 October 2033",
        "for the assessment work",
        "generous",
        gov_c="firing",
        gov_forum2="Eldoret",
        assign_e=True,
        conf_variant=0,
    ),
    _spec(
        "m3c-r2-service-02",
        "test",
        "docx",
        "service",
        "numbered-1.1",
        "SERVICES AGREEMENT",
        "Narok Logistics Ltd",
        "Meru Engineering Ltd",
        "Customer",
        "Provider",
        "The Provider has agreed to carry out surveying services for "
        "the Customer, on the terms set out below.",
        951000,
        398000,
        13100,
        "engineering drawings",
        "survey software",
        "Mombasa",
        "a cyclone, flood, or government order",
        "the Provider",
        "the Customer",
        "the survey kits",
        "the Customer's depot in Eldoret",
        "31 July 2033",
        "31 October 2033",
        "for the surveying services",
        "generous",
        term_first=True,
        dispute_c=True,
        assign_e=True,
        conf_variant=1,
    ),
    _spec(
        "m3c-r2-supply-02",
        "test",
        "pdf",
        "supply",
        "numbered-1.1",
        "SUPPLY AGREEMENT",
        "Thika Manufacturing Ltd",
        "Kitale Retail Ltd",
        "Supplier",
        "Buyer",
        "The Supplier has agreed to provide packaging to the Buyer, "
        "on the terms set out below.",
        763000,
        308000,
        10100,
        "product designs",
        "modelling software",
        "Eldoret",
        "a storm, flood, or industrial action",
        "the Supplier",
        "the Buyer",
        "the labelling machinery",
        "the Buyer's warehouse in Nairobi",
        "31 July 2033",
        "31 October 2033",
        "for the goods supplied",
        "tight",
        gov_c="clean",
        assign_e=True,
        multipara=True,
        conf_variant=2,
    ),
    _spec(
        "m3c-r2-saas-02",
        "test",
        "docx",
        "saas",
        "numbered-1.1",
        "SOFTWARE LICENCE AGREEMENT",
        "Embu Software Ltd",
        "Kakamega Business Systems Ltd",
        "Licensor",
        "Licensee",
        "The Licensor has agreed to let the Licensee use its software "
        "under licence, on the terms set out below.",
        1253000,
        631000,
        16700,
        "training courses",
        "course platform",
        "Kisumu",
        "an earthquake, flood, or government direction",
        "the Licensor",
        "the Licensee",
        "the training courses",
        "the Licensee's offices in Kisumu",
        "31 July 2033",
        "31 October 2033",
        "for the subscription",
        "generous",
        gov_c="firing",
        gov_forum2="Mombasa",
        ambiguous=True,
        assign_e=True,
        conf_variant=0,
    ),
    _spec(
        "m3c-r2-franchise-02",
        "test",
        "pdf",
        "franchise",
        "unnumbered-caps",
        "FRANCHISE AGREEMENT",
        "Garissa Foods Ltd",
        "Malindi Hospitality Ltd",
        "Franchisor",
        "Franchisee",
        "The Franchisor has agreed to let the Franchisee run a "
        "catering business under its franchise, on the terms set out "
        "below.",
        824000,
        1365000,
        11000,
        "brand materials",
        "menu system",
        "Mombasa",
        "a flood, storm, or government order",
        "the Franchisor",
        "the Franchisee",
        "the catering starter pack",
        "the Franchisee's premises in Kisumu",
        "31 July 2033",
        "31 October 2033",
        "for the franchise",
        "generous",
        high_cap=True,
        dispute_c=True,
        assign_e=True,
        conf_variant=1,
    ),
    _spec(
        "m3c-r2-distribution-02",
        "test",
        "pdf",
        "distribution",
        "numbered-1.1",
        "DISTRIBUTION AGREEMENT",
        "Voi Pharma Ltd",
        "Isiolo Distribution Ltd",
        "Manufacturer",
        "Distributor",
        "The Manufacturer has agreed to appoint the Distributor to "
        "distribute its products, on the terms set out below.",
        903000,
        379000,
        11900,
        "packaging designs",
        "labelling software",
        "Nakuru",
        "a cyclone, flood, or government order",
        "the Manufacturer",
        "the Distributor",
        "the first shipment of products",
        "the Distributor's warehouse in Nairobi",
        "31 July 2033",
        "31 October 2033",
        "for the distribution services",
        "tight",
        no_gov=True,
        dispute_c=True,
        conf_variant=2,
    ),
]

CONTRACTS = [build_standard(spec) for spec in SPECS]



def _clause_id(contract_id: str, index: int) -> str:
    """Manifest clause id for a 0-based clause index (ids are 1-based)."""
    return f"{contract_id}-c{index + 1:02d}"


def _match_segmented(entry: dict, segmented: list) -> tuple:
    """Best-overlapping segmented clause for one expected clause.

    The segmenter works in the same document-text coordinates (its
    ``join_pages`` uses the same single-"\\n" page separator), so char
    offsets are directly comparable. Returns (segmented_clause, overlap)
    or (None, 0) when the segmenter produced no overlapping span at all.
    """
    best = None
    best_overlap = 0
    for seg in segmented:
        lo = max(entry["start_char"], seg.start_char)
        hi = min(entry["end_char"], seg.end_char)
        overlap = max(0, hi - lo)
        if overlap > best_overlap:
            best_overlap = overlap
            best = seg
    return best, best_overlap


def _resolve_annotations(contract: dict, entries: list[dict]) -> list[dict]:
    """Resolve author annotation indices to manifest clause ids.

    One gold annotation per (category, clause-id-set) per contract:
    two annotations with the same category and the same clause set
    would be indistinguishable to the adjudicator (design §9.2), so
    duplicates fail generation. Categories must be active; severities
    must be in the six review-priority labels; clause sets are 1–3
    clauses, all in this contract.
    """
    contract_id = contract["id"]
    seen: set[tuple[str, frozenset]] = set()
    resolved: list[dict] = []
    for number, ann in enumerate(contract["risk_annotations"], start=1):
        category = ann["category"]
        if category not in ACTIVE_CATEGORIES:
            raise SystemExit(
                f"{contract_id}: annotation {number} uses dormant or unknown category {category!r}."
            )
        if ann["severity"] not in SEVERITIES:
            raise SystemExit(
                f"{contract_id}: annotation {number} severity "
                f"{ann['severity']!r} is not one of the six labels."
            )
        indices = ann["clauses"]
        if not 1 <= len(indices) <= 3:
            raise SystemExit(
                f"{contract_id}: annotation {number} names {len(indices)} clauses; 1–3 required."
            )
        clause_ids = [_clause_id(contract_id, i) for i in indices]
        key = (category, frozenset(clause_ids))
        if key in seen:
            raise SystemExit(
                f"{contract_id}: duplicate annotation for category "
                f"{category} on clause set {sorted(clause_ids)}."
            )
        seen.add(key)
        rival = ann.get("rival")
        if rival is not None and not isinstance(rival, str):
            raise SystemExit(
                f"{contract_id}: annotation {number} rival must be a string or null."
            )
        resolved.append(
            {
                "id": f"{contract_id}-r{number:02d}",
                "category": category,
                "clause_ids": clause_ids,
                "severity": ann["severity"],
                "note": ann["note"],
                "rival": rival,
            }
        )
    return resolved


def _resolve_hard_negatives(contract: dict, annotations: list[dict]) -> list[dict]:
    """Resolve hard-negative indices to manifest clause ids.

    A hard negative must never collide with a same-category gold
    annotation citing the same clause: a clause cannot be both a
    positive and a hard negative for one category.
    """
    contract_id = contract["id"]
    positive_clauses: dict[str, set[str]] = {}
    for ann in annotations:
        positive_clauses.setdefault(ann["category"], set()).update(ann["clause_ids"])
    resolved: list[dict] = []
    for hn in contract["hard_negatives"]:
        category = hn["category"]
        if category not in ACTIVE_CATEGORIES:
            raise SystemExit(
                f"{contract_id}: hard negative uses dormant or unknown category {category!r}."
            )
        clause_id = _clause_id(contract_id, hn["clause"])
        if clause_id in positive_clauses.get(category, set()):
            raise SystemExit(
                f"{contract_id}: hard negative for {category} on "
                f"{clause_id} collides with a same-category annotation."
            )
        resolved.append(
            {
                "clause_id": clause_id,
                "category": category,
                "note": hn["note"],
            }
        )
    return resolved


def _support_table(
    contracts_manifest: dict,
) -> dict[str, dict[str, tuple[int, int]]]:
    """Per-split per-category (positives, hard negatives)."""
    table: dict[str, dict[str, tuple[int, int]]] = {
        "dev": {cat: (0, 0) for cat in ACTIVE_CATEGORIES},
        "test": {cat: (0, 0) for cat in ACTIVE_CATEGORIES},
    }
    for entry in contracts_manifest.values():
        split = entry["split"]
        for ann in entry["risk_annotations"]:
            pos, neg = table[split][ann["category"]]
            table[split][ann["category"]] = (pos + 1, neg)
        for hn in entry["hard_negatives"]:
            pos, neg = table[split][hn["category"]]
            table[split][hn["category"]] = (pos, neg + 1)
    return table


def _check_support(table: dict[str, dict[str, tuple[int, int]]]) -> None:
    """Enforce the founder §5 support targets; fail loudly if short.

    A shortfall is never hidden by weakening a target or padding
    with weak examples — generation stops and the dataset author
    fixes the contracts.
    """
    lines: list[str] = []
    for split, target in SUPPORT_TARGETS.items():
        for cat in ACTIVE_CATEGORIES:
            pos, neg = table[split][cat]
            if pos < target[0] or neg < target[1]:
                lines.append(
                    f"  {split} {cat}: {pos} positives / {neg} hard "
                    f"negatives, target {target[0]} / {target[1]}"
                )
    if lines:
        raise SystemExit(
            "support targets not met — fix the contracts, never the targets:\n"
            + "\n".join(lines)
        )


def _check_forbidden_tokens() -> None:
    """Anti-copy guard: no earlier voice may leak into this corpus.

    Every authored string (title, parties, preamble, clause bodies,
    trailer) is scanned for the forbidden tokens. A hit fails
    generation — the clause is rewritten, never excepted.
    """
    hits: list[str] = []
    for contract in CONTRACTS:
        texts: list[str] = [contract["title"], contract["parties"]]
        texts.extend(contract["preamble"])
        texts.extend(contract.get("trailer") or [])
        for c in contract["clauses"]:
            texts.extend(c["body"])
        for text in texts:
            for token in FORBIDDEN_TOKENS:
                if token in text:
                    hits.append(
                        f"{contract['id']}: forbidden token {token!r} in {text[:80]!r}"
                    )
    if hits:
        raise SystemExit(
            "forbidden tokens found (earlier voice leaked into M3-C):\n"
            + "\n".join(hits)
        )


def _check_cross_references() -> None:
    """Every 'clause N' reference resolves inside its own contract.

    A reference must name an existing clause number, or a section
    number that is a prefix of an existing clause number (e.g. 'clause
    5' where 5.1 and 5.2 exist). Unnumbered contracts have no clause
    numbers, so any 'clause N' reference in one of them fails.
    Schedule references ('schedule 1') are not clause references and
    are ignored.
    """
    ref_re = re.compile(r"clauses? (\d+(?:\.\d+)?(?:\([a-z]\))?)")
    for contract in CONTRACTS:
        numbers = {c["number"] for c in contract["clauses"] if c["number"] is not None}
        for index, c in enumerate(contract["clauses"]):
            for text in c["body"]:
                for ref in ref_re.findall(text):
                    ok = ref in numbers or any(
                        n == ref or n.startswith((ref + ".", ref + "("))
                        for n in numbers
                    )
                    if not ok:
                        raise SystemExit(
                            f"{contract['id']}: clause {index + 1} references "
                            f"clause {ref!r}, which does not exist in this contract."
                        )


def main() -> None:
    from app.services.extraction import parse_document
    from app.services.segmentation import segment_document

    _check_forbidden_tokens()
    _check_cross_references()
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_contracts: dict[str, dict] = {}
    splits: dict[str, list[str]] = {"dev": [], "test": []}
    total_clauses = 0
    total_annotations = 0
    total_hard_negatives = 0
    for contract in CONTRACTS:
        contract_id = contract["id"]
        filename = f"{contract_id}.{'pdf' if contract['kind'] == 'pdf' else 'docx'}"
        page_layout = None
        clauses = contract["clauses"]
        if contract["kind"] == "pdf":
            data, page_layout = build_pdf(contract, clauses)
            mime = "application/pdf"
        else:
            data = build_docx(contract, clauses)
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        result = parse_document(data, mime)
        entries, doc_text = compute_expected(
            contract, clauses, result.pages, page_layout
        )
        # Phantom-boundary guard (docs/m3/34 §11): a wrapped line that
        # starts with a number followed by an uppercase sentence is
        # read by the segmenter as a NUMBERED clause boundary, which
        # flips an unnumbered document to has_numbered and merges
        # every section (m3c-r2-nda-02, first probe run: "2033. The
        # Disclosing Party shall pay ..." and, after the first fix,
        # "1. Delivery shall be completed ..." from a "Schedule 1."
        # wrap). A genuine numbered line is always the first line of
        # a paragraph in an entry's expected text (section heading or
        # clause-body start); a wrapped line is mid-paragraph, so it
        # can never be legitimate. Day-first date wraps ("1 April
        # 2033 ...") are exempt: the segmenter's own date-fragment
        # rule already ignores them.
        _legit = set()
        for _e in entries:
            _lines = _e["expected_text"].split("\n")
            _legit.add(_lines[0].strip())
            for _i, _ln in enumerate(_lines):
                if _i > 0 and _lines[_i - 1].strip() == "":
                    _legit.add(_ln.strip())
                # The line right after a section-heading line: the
                # heading is the entry's first line ("2. Confidentiality")
                # and the clause body starts on the very next line
                # (single newline, no blank line between heading and
                # body in the expected text).
                if (
                    _i == 1
                    and _e.get("heading")
                    and re.match(r"^\d+\.\s", _lines[0])
                    and _lines[0].strip().endswith(_e["heading"])
                ):
                    _legit.add(_ln.strip())
        for _page in result.pages:
            for _line in _page.text.splitlines():
                _s = _line.strip()
                _m = re.match(r"^(\d+(?:\.\d+)*)[.)]?\s+([A-Z].*)$", _s)
                if _m and not _DATE_WORD.match(_m.group(2)) and _s not in _legit:
                    raise SystemExit(
                        f"{contract_id}: phantom numbered boundary in "
                        f"extracted text, page {_page.page_number}: "
                        f"{_s[:80]!r} — rewrite the clause so no wrapped "
                        "line opens with a number + capital."
                    )
        # Record the real m2c-rules-4 segmentation per clause
        # (observational only — expected offsets never depend on it).
        segmented = segment_document(result.pages, classifier_version="m2c-rules-4")
        manifest_clauses: list[dict] = []
        for entry in entries:
            seg, overlap = _match_segmented(entry, segmented)
            if seg is None or overlap == 0:
                raise SystemExit(
                    f"{contract_id}: clause {entry['id']} "
                    f"({entry['label']}) has no overlapping segmented "
                    "span — the segmenter missed a whole expected clause."
                )
            manifest_clauses.append(
                {
                    "id": entry["id"],
                    "label": entry["label"],
                    "clause_number": entry["clause_number"],
                    "heading": entry["heading"],
                    "secondary_candidate": entry["secondary_candidate"],
                    "start_char": entry["start_char"],
                    "end_char": entry["end_char"],
                    "start_page": entry["start_page"],
                    "end_page": entry["end_page"],
                    "expected_text": entry["expected_text"],
                    "ambiguous": entry["ambiguous"],
                    "segmented_label": seg.clause_type,
                    "segmented_confidence": seg.classification_confidence,
                }
            )
        # Upstream errors: assert the segmenter REALLY mislabels each
        # flagged clause, with exactly the label the author predicted.
        # An unobserved upstream error fails generation.
        upstream_errors: list[dict] = []
        for ue in contract["upstream_errors"]:
            idx = ue["clause"]
            entry = manifest_clauses[idx]
            gold_label = clauses[idx]["label"]
            actual = entry["segmented_label"]
            if actual == gold_label:
                raise SystemExit(
                    f"{contract_id}: upstream error NOT observed for "
                    f"clause {entry['id']} ({gold_label}): segmenter "
                    f"labelled it {actual!r} (expected "
                    f"{ue['segmented_label']!r})"
                )
            if actual != ue["segmented_label"]:
                raise SystemExit(
                    f"{contract_id}: upstream error WRONG for clause "
                    f"{entry['id']}: segmenter {actual!r}, predicted "
                    f"{ue['segmented_label']!r}"
                )
            upstream_errors.append(
                {
                    "clause_id": entry["id"],
                    "gold_label": gold_label,
                    "segmented_label": actual,
                    "note": ue["note"],
                }
            )
        annotations = _resolve_annotations(contract, entries)
        hard_negatives = _resolve_hard_negatives(contract, annotations)
        for idx, c in enumerate(clauses):
            if c.get("span_page_break"):
                entry = entries[idx]
                if entry["start_page"] == entry["end_page"]:
                    raise SystemExit(
                        f"{contract_id}: clause {c['number']} was flagged "
                        "span_page_break but does not span a page break."
                    )
        path = OUT / filename
        path.write_bytes(data)
        manifest_contracts[contract_id] = {
            "id": contract_id,
            "filename": filename,
            "sha256": sha256(data),
            "document_text_sha256": sha256(doc_text.encode("utf-8")),
            "split": contract["split"],
            "contract_type": contract["contract_type"],
            "kind": contract["kind"],
            "numbering_scheme": contract["numbering_scheme"],
            "size_bytes": len(data),
            "page_count": result.page_count,
            "clauses": manifest_clauses,
            "risk_annotations": annotations,
            "hard_negatives": hard_negatives,
            "coverage_gaps": contract["coverage_gaps"],
            "upstream_errors": upstream_errors,
            "typesetting": contract["typesetting"],
            "typesetting_params": TYPESETTING[contract["typesetting"]],
        }
        splits[contract["split"]].append(contract_id)
        total_clauses += len(entries)
        total_annotations += len(annotations)
        total_hard_negatives += len(hard_negatives)
        spanning = [e["id"] for e in entries if e["start_page"] != e["end_page"]]
        print(
            f"{filename}: {len(data)} bytes, {result.page_count} pages, "
            f"{len(entries)} clauses, {len(annotations)} annotations, "
            f"{len(hard_negatives)} hard negatives"
            + (f", spanning page break: {spanning}" if spanning else "")
            + (
                f", upstream errors: {[u['clause_id'] for u in upstream_errors]}"
                if upstream_errors
                else ""
            )
        )

    table = _support_table(manifest_contracts)
    print("\nSupport table (positives / hard negatives):")
    for split in ("dev", "test"):
        target = SUPPORT_TARGETS[split]
        for cat in ACTIVE_CATEGORIES:
            pos, neg = table[split][cat]
            print(
                f"  {split:4} {cat:24} {pos:2} / {neg:2}  (target {target[0]} / {target[1]})"
            )
    _check_support(table)

    dataset_hash = sha256(
        json.dumps(manifest_contracts, sort_keys=True).encode("utf-8")
    )
    manifest = {
        "dataset_version": DATASET_VERSION,
        "generator_version": GENERATOR_VERSION,
        "taxonomy_version": TAXONOMY_VERSION,
        "rubric_version": RUBRIC_VERSION,
        "rule_set_version": RULE_SET_VERSION,
        "schema_version": SCHEMA_VERSION,
        "dataset_hash": dataset_hash,
        "dataset_status": {
            "dev": "development",
            "test": "untouched final evaluation material",
        },
        "splits": splits,
        "contracts": manifest_contracts,
    }
    manifest_path = OUT / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        f"wrote {manifest_path}: {len(CONTRACTS)} contracts, "
        f"{total_clauses} clauses, {total_annotations} annotations, "
        f"{total_hard_negatives} hard negatives, "
        f"{len(splits['dev'])} dev + {len(splits['test'])} test"
    )
    print(f"dataset hash: {dataset_hash}")


if __name__ == "__main__":
    main()

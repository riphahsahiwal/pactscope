"""Generate the M3-B-R2 risk evaluation dataset (``m3b-r2-eval-1``).

Synthetic-only, deterministic, no external data. This is a SEVENTH
authoring voice, separate from ``m2a-eval-1``, ``m2b-eval-1``,
``m2c-eval-1``, ``m2d-eval-1``, ``m3b-eval-1`` and ``m3b-r1-eval-1``:
fresh invented Australian parties (Australian companies), amounts
in AUD, dates in 2030, Australian governing law, and fresh clause
bodies written in a different drafter's voice — formal Australian
legal English: the operative verb is "will", defined terms sit in
quotes ("Confidential Material"), cross-references read
"clause 4.2" / "schedule 2", and sentences run longer with
"subject to" qualifications. Numbering is ``Clause 1.`` /
``1.1`` in most contracts, plain ``1.`` / ``1.1`` in others, and
unnumbered ALL-CAPS descriptive headings in two contracts; section
orderings and sub-clause depths differ per contract. No text is
copied from any earlier generator or corpus, and no earlier
corpus's failing clause is copied verbatim — the failing SHAPES
recur (they are the point of the fix round) but every clause is
written fresh, with different parties, numbers, amounts and
wording. The generator fails on any forbidden token from the
Singapore (m3b-eval-1) or New Zealand (m3b-r1-eval-1) voices.

Contract types: the three taxonomy types (NDA, service agreement,
supply agreement) plus SaaS subscription, franchise and distribution
— two contracts of each type, one in DEV and one in TEST.

Authoring method (same as M2-A/M2-B/M2-C/M2-D/M3-B/M3-B-R1,
non-negotiable): each expected clause is authored EXPLICITLY as its
own record (number, heading line, label, body, optional table).
Gold risk annotations are authored by the dataset author (a human
following the annotation discipline of ``docs/m2/02`` §3: read the
whole provision, decide by operative effect, record the rival) AND
the written triggers of ``docs/m3/07`` §2 (the risk design) — they
are NEVER produced by running the risk rules. Where a design
trigger is ambiguous, the annotation follows the design's letter
and the case is recorded in ``docs/m3/19``. This generator does
not import or run any risk-rule code; it does not even know the
rule module exists. The generator DOES run the real M1 extraction
(``app.services.extraction``) and the real ``m2c-rules-1``
segmentation (``app.services.segmentation``) over each fixture, but
only to RECORD the segmenter's actual label per clause
(``segmented_label``) — never to compute expected offsets, which
come from exact search in the real extracted text, exactly as in
the M2/M3-B generators. Clauses flagged ``upstream_error`` are
asserted to be actually mislabelled by the segmenter; generation
fails loudly if the segmenter labels one correctly, so no upstream
error is ever invented unobserved.

Support targets (founder authorisation §5, enforced here at
generation time — generation FAILS if a split is short, so a
shortfall can never be hidden by padding with weak examples):
TEST — at least 10 positives AND 10 hard negatives per ACTIVE
category; DEV — at least 5 + 5. ACTIVE categories are all ten
except ``missing_provision`` (DORMANT — no playbook exists, so no
annotations for it, ever) and the absence rule
``m3b-governing_law-01`` (DORMANT — the M3-A evidence verifier has
no absence support, so the rule is dormant by the design default;
a contract with no governing-law clause IS included, recorded as a
``coverage_gap``, never as a gold annotation).

Determinism follows the M1/M2/M3-B generator pattern: PDF creation
dates and document IDs are pinned by length-preserving
replacement, DOCX zips are rewritten with fixed entry timestamps.
Generate twice and the bytes (and SHA-256s) are identical.

Output: ``backend/tests/fixtures/m3b-r2-eval/`` — one file per
contract plus ``manifest.json`` (SHA-256, page counts,
document-text SHA-256, expected clauses with offsets, gold risk
annotations, hard negatives, coverage gaps, upstream-error cases).
Generated files are committed, never hand-edited; fix this script
and regenerate.

Splits (contract-level only, AGENTS.md rule 12): DEV contracts
are for rule development (the M3-B-R2 fix round works against DEV
only); TEST contracts are the final untouched evaluation material.
Each split holds 6 contracts.

Usage: ``backend/.venv/bin/python scripts/generate-m3b-r2-eval-dataset.py``
from the repository root.
"""

from __future__ import annotations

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
OUT = BACKEND / "tests" / "fixtures" / "m3b-r2-eval"

sys.path.insert(0, str(BACKEND))

DATASET_VERSION = "m3b-r2-eval-1"
GENERATOR_VERSION = "1.0"
TAXONOMY_VERSION = "0.2"  # docs/m2/02-taxonomy-annotation.md §5
RUBRIC_VERSION = "0.1"  # docs/m1/06 §3 risk rubric (draft)
RULE_SET_VERSION = (
    "m3b-rules-2"  # version the gold triggers were read from, reference only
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

# Anti-copy guard: no M3-B voice token may appear in any authored
# body. NZD is the corpus currency; SGD/Singapore belong to m3b-eval-1.
FORBIDDEN_TOKENS = (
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
# authoring, as in M2-B/M2-C/M2-D/M3-B): number is the clause's own
# number as it appears at the start of its first body paragraph;
# heading_line is the exact section-heading line rendered before the
# body, carried only on the first clause of a section (02 §3.3);
# heading is the heading text for the manifest.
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
            notes = (
                "Ambiguous region: no taxonomy label fits; one clause, low confidence (02 §4.4)."
            )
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


def build_pdf(
    contract: dict, clauses: list[dict]
) -> tuple[bytes, list[list[tuple[int | None, str]]]]:
    """Render a contract to PDF (M3-B pattern: whole clause blocks per
    page, except a clause flagged ``span_page_break``, split at its
    midpoint across two pages). Returns (pdf_bytes, page_layout)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    preamble_lines: list[str] = [contract["title"], contract["parties"]]
    for para in contract["preamble"]:
        preamble_lines.extend(
            textwrap.wrap(
                para, width=WRAP_WIDTH, break_long_words=False, break_on_hyphens=False
            )
        )

    blocks: list[tuple[int | None, list[str], bool]] = [(None, preamble_lines, False)]
    for idx, c in enumerate(clauses):
        lines = pdf_lines(c)
        if c.get("span_page_break"):
            mid = len(lines) // 2
            blocks.append((idx, lines[:mid], False))
            blocks.append((idx, lines[mid:], True))  # 2nd half starts a new page
        else:
            blocks.append((idx, lines, False))
    if contract.get("trailer"):
        blocks.append((None, list(contract["trailer"]), False))

    pages: list[list[tuple[int | None, str]]] = []
    current: list[tuple[int | None, str]] = []
    current_len = 0
    for idx, lines, force_new_page in blocks:
        if force_new_page or (current and current_len + len(lines) > LINES_PER_PAGE):
            pages.append(current)
            current = []
            current_len = 0
        current.extend((idx, line) for line in lines)
        current_len += len(lines)
    if current:
        pages.append(current)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for page in pages:
        y = 750
        for _, line in page:
            c.drawString(72, y, line)
            y -= 14
        c.showPage()
    c.save()
    return _pin_pdf_bytes(buf.getvalue()), pages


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
    page_layout: list[list[tuple[int | None, str]]] | None,
) -> str:
    """The exact text a clause occupies in the extracted document text.

    PDF: the clause's display lines joined by ``"\\n"``, with ``"\\n\\n"``
    where a page break falls inside the clause, and a trailing ``"\\n"``
    after the last line. DOCX: body parts joined by ``"\\n\\n"``.
    """
    if contract["kind"] == "pdf":
        assert page_layout is not None
        placed: list[tuple[int, str]] = []
        for page_no, page in enumerate(page_layout, start=1):
            for idx, line in page:
                if idx == clause_index:
                    placed.append((page_no, line))
        text = placed[0][1]
        for (prev_page, _), (page_no, line) in itertools.pairwise(placed):
            text += ("\n\n" if page_no != prev_page else "\n") + line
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
                    "m3b-r2-eval-1 dataset generator (human-authored synthetic gold)"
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
# R2 authoring helpers (fresh Australian voice — seventh voice)
#
# Contracts are built with the ``B`` builder, which tracks clause
# indices so annotations and hard negatives cite the right clauses.
# "Clean" filler clauses (definitions, term, warranties, data
# protection, non-solicitation, entire agreement, plain delivery,
# survival listings, severability) come from the small ``H_*``
# helpers below, each with two drafting variants. "Dirty"
# risk-bearing clauses (caps, indemnities, terminations, renewals,
# payments, confidentiality, IP, assignment, notices, force
# majeure, governing law) are written inline at each call site, so
# every trigger is visible where it is authored.
#
# Parties go by role (the Customer, the Supplier, ...); company
# names, amounts (AUD), dates (2030) and places are invented per
# contract. The operative verb is "will"; defined terms sit in
# quotes; cross-references read "clause 4.2" / "schedule 2".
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

    def add(self, label, body, number=None, heading_line=None, heading=None,
            table=None, ambiguous=False, span_page_break=False,
            secondary=None, notes=None):
        self.clauses.append(
            clause(
                label, body, number=number, heading_line=heading_line,
                heading=heading, table=table, ambiguous=ambiguous,
                span_page_break=span_page_break, secondary=secondary,
                notes=notes,
            )
        )
        return len(self.clauses) - 1

    def ann(self, cat, sev, idxs, note, rival=None):
        self.anns.append(
            {"category": cat, "clauses": [int(i) for i in idxs],
             "severity": sev, "note": note, "rival": rival}
        )

    def hn(self, cat, idx, note):
        self.hns.append({"category": cat, "clause": int(idx), "note": note})

    def gap(self, rule, note):
        self.gaps.append({"rule": rule, "note": note})

    def ue(self, idx, seg, note):
        self.ues.append(
            {"clause": int(idx), "segmented_label": seg, "note": note}
        )

    def build(self, trailer):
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
        }


def _pfx(num):
    """Clause-number prefix, empty for unnumbered-heading contracts."""
    return f"{num} " if num is not None else ""



def H_defs(num, v, term, meaning):
    p = _pfx(num)
    if v == 0:
        return [f'{p} "{term}" means {meaning}.']
    return [f'{p} In this agreement, "{term}" will have the meaning set out in {meaning}.']


def H_term(num, v, start, yrs, end):
    p = _pfx(num)
    if v == 0:
        return [
            f"{p} This agreement will start on {start} and will continue "
            f"for {yrs} years, ending on {end}, unless it is brought to an "
            "end earlier under the termination provisions of this agreement."
        ]
    return [
        f"{p} The term of this agreement will begin on {start}. It will "
        f"run for a period of {yrs} years and will come to an end on {end}, "
        "subject to any earlier ending under the termination provisions."
    ]


def H_warranty(num, v, pa, promise):
    p = _pfx(num)
    if v == 0:
        return [
            f"{p} {pa} warrants that {promise}. {pa} will perform its "
            "obligations under this agreement with reasonable skill and care."
        ]
    return [
        f"{p} {pa} gives the following warranty: {promise}. The warranty "
        "will be given on the date this agreement is signed and will not be "
        "repeated at any later date."
    ]


def H_dataprot(num, v, pa, pb, hours):
    p = _pfx(num)
    if v == 0:
        return [
            f"{p} {pa} will handle the personal information of {pb}'s staff "
            f"only as {pb} directs, will keep that information secure, will "
            f"notify {pb} within {hours} hours of discovering a breach of "
            "that security, and will delete the information within 30 days "
            "after this agreement comes to an end."
        ]
    return [
        f"{p} Where {pa} processes personal information for {pb}, it will "
        f"do so only on {pb}'s instructions. If a data breach is discovered, "
        f"{pa} will notify {pb} within {hours} hours. On the ending of this "
        "agreement, the information will be deleted within 30 days."
    ]


def H_nonsol(num, v, pa, pb, months):
    p = _pfx(num)
    if v == 0:
        return [
            f"{p} For {months} months after this agreement comes to an end, "
            f"neither party will employ a senior employee of the other party "
            "who worked on this agreement, or directly approach the other "
            "party's customers for competing work."
        ]
    return [
        f"{p} During the term and for {months} months after it, each party "
        f"will refrain from soliciting the other party's senior staff who "
        f"worked on this agreement, and from soliciting its customers for "
        "the same kind of work."
    ]


def H_entire(num, v):
    p = _pfx(num)
    if v == 0:
        return [
            f"{p} This agreement is the entire agreement between the "
            "parties about its subject matter. It replaces all earlier "
            "discussions and agreements on that subject. It may only be "
            "changed by a document in writing signed by both parties."
        ]
    return [
        f"{p} The parties agree that this document records the whole of "
        "their agreement on its subject matter, and that no earlier "
        "representation will form part of it. A change to this agreement "
        "will have effect only if it is made in writing and signed."
    ]


def H_delivery(num, v, pa, pb, what, when, where):
    p = _pfx(num)
    if v == 0:
        return [
            f"{p} {pa} will deliver {what} to {pb} at {where} by {when}. "
            f"{pb} may inspect what is delivered within 5 business days and "
            "may reject anything that is damaged or does not match the "
            "description in the schedule."
        ]
    return [
        f"{p} Delivery of {what} will be made by {pa} to {where}, no later "
        f"than {when}. {pb} will have 5 business days from delivery to "
        "inspect the goods and to reject any item that is damaged."
    ]


def H_survival(num, v, refs):
    p = _pfx(num)
    if v == 0:
        return [
            f"{p} {refs} will continue in force after this agreement comes "
            "to an end, and will bind the parties for the periods stated in "
            "those provisions."
        ]
    return [
        f"{p} The ending of this agreement will not bring {refs} to an "
        "end. Those provisions will survive and will continue to apply "
        "after the agreement ends."
    ]


def H_severability(num, v):
    p = _pfx(num)
    if v == 0:
        return [
            f"{p} If a part of this agreement is held to be invalid, that "
            "part will be removed and the rest of the agreement will "
            "continue in force."
        ]
    return [
        f"{p} A provision of this agreement that cannot be enforced will "
        "be read down to the extent needed to make it enforceable, and if "
        "it cannot be read down it will be severed, leaving the remaining "
        "provisions in force."
    ]


def H_goodfaith(num, v):
    p = _pfx(num)
    if v == 0:
        return [
            f"{p} The parties will cooperate to give effect to the purpose "
            "of this agreement and will act towards one another in a manner "
            "consistent with the commercial aims recorded in the preamble."
        ]
    return [
        f"{p} Each party will deal with the other in a spirit of "
        "cooperation, and will take the steps reasonably needed to carry "
        "out the shared purpose of this agreement."
    ]


# ---------------------------------------------------------------------------
# DEV contracts
# ---------------------------------------------------------------------------

# --- D1: NDA (PDF, numbered 1./1.1, DEV) -----------------------------------
# Wattle Bay Foods Pty Ltd (Disclosing Party) / Blue Gum Analytics Pty
# Ltd (Receiving Party). NSW law, Sydney forum. Carries the DEV
# low-cap + uncapped-indemnity critical triple, the 6-month survival
# CS-02, the FM ending-right hard negative, and the 30-day period /
# 14-day effective LP-01 pair (with the 45-day deemed LP-02 on the
# same clause set).

_b = B(
    "m3b-r2-nda-01", "dev", "pdf", "nda", "numbered-1.1",
    "NON-DISCLOSURE AGREEMENT",
    "Between Wattle Bay Foods Pty Ltd (the Disclosing Party) and "
    "Blue Gum Analytics Pty Ltd (the Receiving Party).",
    [
        "This agreement is made on 14 February 2030 between Wattle Bay "
        "Foods Pty Ltd (the Disclosing Party) and Blue Gum Analytics Pty "
        "Ltd (the Receiving Party). The Disclosing Party has agreed to "
        "share business information with the Receiving Party so the "
        "Receiving Party can assess a proposed food-safety analytics "
        "project, on the terms set out below."
    ],
)
_b.add("definitions", H_defs("1.1", 0, "Confidential Material",
    "all business information the Disclosing Party gives the Receiving "
    "Party under this agreement, including price lists, customer lists, "
    "sales plans, product designs and software tools, in any form, but "
    "not information that is already public"),
    number="1.1", heading_line="1. Definitions", heading="Definitions")
_b.add("confidentiality", [
    "2.1 The Receiving Party will keep the Confidential Material secret "
    "for 6 months after this agreement ends. This duty does not apply to "
    "information that is already public.",
], number="2.1", heading_line="2. Confidentiality", heading="Confidentiality")
_b.add("confidentiality", [
    "2.2 The Receiving Party will keep the pricing schedules and customer "
    "lists of the Disclosing Party secret, and will not disclose them to "
    "any person outside its own staff who need them for the assessment. "
    "The duty will apply during the term of this agreement.",
], number="2.2")
_b.add("term", H_term("3.1", 0, "12 March 2030", "3", "11 March 2033"),
    number="3.1", heading_line="3. Term and Renewal", heading="Term and Renewal")
_b.add("renewal", [
    "3.2 At the end of the initial term, this agreement will renew "
    "automatically for further periods of one year each. The renewal will "
    "take effect without any further action by the parties.",
], number="3.2")
_b.add("termination", [
    "4.1 The Disclosing Party may terminate this agreement by giving "
    "written notice.",
], number="4.1", heading_line="4. Ending the Agreement", heading="Ending the Agreement")
_b.add("termination", [
    "4.2 Either party will be entitled to end this agreement if the other "
    "party is in breach of a material obligation under this agreement, by "
    "giving 30 days' written notice.",
], number="4.2")
_b.add("payment", [
    "5.1 The Receiving Party will pay the Disclosing Party a fee of "
    "AUD 18,000 for the assessment work. The fee is payable on "
    "presentation of the Disclosing Party's invoice.",
], number="5.1", heading_line="5. Payment", heading="Payment")
_b.add("payment", [
    "5.2 The Receiving Party will pay AUD 6,000 within 14 days of "
    "receiving a correct invoice. If payment is more than 14 days late, "
    "interest will be charged at 1% per month on the unpaid amount.",
], number="5.2")
_b.add("liability_cap", [
    "6.1 The total liability of either party under this agreement will be "
    "limited to an amount that is fair and reasonable in the "
    "circumstances. Neither party will be liable for indirect losses.",
], number="6.1", heading_line="6. Liability", heading="Liability")
_b.add("liability_cap", [
    "6.2 The total liability of either party will not exceed AUD 12,000. "
    "This cap does not apply to claims about the colour of the packaging "
    "used for the samples.",
], number="6.2")
_b.add("indemnity", [
    "7.1 The Receiving Party will indemnify the Disclosing Party for any "
    "and all losses howsoever arising from the use of the Confidential "
    "Material. The Receiving Party will bear its own costs of any claim.",
], number="7.1", heading_line="7. Cover for Loss", heading="Cover for Loss")
_b.add("ip", [
    "8.1 All reports and designs created by the Receiving Party for the "
    "Disclosing Party under this agreement belong to the Disclosing Party "
    "once paid for.",
], number="8.1", heading_line="8. Intellectual Property", heading="Intellectual Property")
_b.add("ip", [
    "8.2 The Disclosing Party grants a licence to use its assessment "
    "tools for the project, and the Receiving Party will use those tools "
    "only as directed by the Disclosing Party.",
], number="8.2")
_b.add("governing_law", [
    "9.1 This agreement is governed by the laws of New South Wales.",
], number="9.1", heading_line="9. Law and Disputes", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "9.2 Any dispute arising under this agreement will be resolved by "
    "negotiation for 30 days, and if that fails, by arbitration in Sydney.",
], number="9.2")
_b.add("force_majeure", [
    "10.1 If a flood, bushfire, cyclone or government order prevents a "
    "party from performing, that party will not be liable for the delay "
    "while the event continues, provided it notifies the other party "
    "within 5 business days. If the event lasts more than 60 days, either "
    "party may end this agreement.",
], number="10.1", heading_line="10. Events Beyond Control and Data",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot("10.2", 0, "The Receiving Party",
    "the Disclosing Party", "72"), number="10.2")
_b.add("notices", [
    "11.1 Any notice under this agreement must be given in writing. A "
    "notice sent by post will be treated as received 45 days after "
    "posting. A notice sent by email takes effect 14 days after it is sent.",
], number="11.1", heading_line="11. Notices", heading="Notices")
_b.add("notices", [
    "11.2 A notice of a claim under this agreement will be treated as "
    "given when it reaches the other party.",
], number="11.2")
_b.add("notices", [
    "11.3 The Receiving Party must notify the Disclosing Party within 14 "
    "days of discovering a defect in the Confidential Material.",
], number="11.3")
_b.add("assignment", [
    "12.1 Either party may assign its rights under this agreement to any "
    "person, and may transfer its obligations in the same way.",
], number="12.1", heading_line="12. Assignment", heading="Assignment")
_b.add("assignment", [
    "12.2 Neither party may assign this agreement without the other "
    "party's written consent, except that the Receiving Party may assign "
    "to a company in the same group.",
], number="12.2")
_b.add("assignment", [
    "12.3 The Receiving Party may assign this agreement to a company in "
    "the same group if it gives the Disclosing Party 30 days' written "
    "notice before the assignment.",
], number="12.3")
_b.add("survival", [
    "13.1 Clause 2.1 will continue in force for two years after this "
    "agreement ends. The duties in clause 2.1 will bind the Receiving "
    "Party for that period.",
], number="13.1", heading_line="13. Survival and General", heading="Survival and General")
_b.add("entire_agreement", H_entire("13.2", 0), number="13.2")
_b.add("non_solicitation", H_nonsol("14.1", 0, "neither party",
    "the other party", "12"), number="14.1",
    heading_line="14. Staff and Severability", heading="Staff and Severability")
_b.add("other", H_severability("14.2", 0), number="14.2")
_b.add("warranties", H_warranty("15.1", 0, "The Disclosing Party",
    "it has the right to share the Confidential Material with the "
    "Receiving Party"), number="15.1", heading_line="15. Warranties",
    heading="Warranties")
# Annotations D1 (indices are 0-based clause positions above).
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality duty states 6 months after the end, below the "
       "fixed 12-month threshold (CS-02).")
_b.ann("confidentiality_survival", "medium", [2, 24],
       "Confidentiality clause states no survival pattern and the "
       "survival clause lists clause 2.1 only, not this clause (CS-01).")
_b.ann("confidentiality_survival", "low", [2],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("auto_renewal", "high", [4],
       "Automatic renewal with no opt-out pattern at all (AR-01).")
_b.ann("termination_rights", "high", [5],
       "Exit right named for the Disclosing Party only, with no notice "
       "period and no immediate-effect phrase (TR-01 + TR-02, merged).")
_b.ann("termination_rights", "medium", [6],
       "Termination for breach with no cure-period pattern (TR-04).")
_b.ann("payment_terms", "medium", [7],
       "Fee stated with no timing pattern (PT-01).")
_b.ann("liability_cap", "medium", [9],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [9, 11],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "low", [10],
       "Cap amount with an exclusion naming a category the rule does not "
       "recognise (colour of packaging) (LC-02).")
_b.ann("liability_cap", "high", [10, 11],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("liability_cap", "critical", [10, 11, 7],
       "Cap of AUD 12,000 below the AUD 18,000 fees figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("indemnity_scope", "high", [11],
       "Broad trigger (any and all losses, howsoever arising) with no "
       "limiting pattern, and one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("indemnity_scope", "high", [11, 10],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("ip_ownership", "medium", [12],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [13],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("governing_law", "low", [14],
       "Governing law named with no forum pattern (GL-02).")
_b.ann("limitation_period", "high", [6, 18],
       "30-day termination notice period against a 14-day effective "
       "period, and the deemed-received period (45 days) is longer than "
       "the notice period (LP-01 + LP-02, merged).")
_b.ann("limitation_period", "low", [19],
       "Notices clause states no address or method (LP-03).")
_b.ann("limitation_period", "low", [20],
       "Notices clause states no address or method (LP-03).")
_b.ann("limitation_period", "high", [17, 20],
       "Same notify duty within 72 hours in one span and within 14 days "
       "in another (LP-01).")
_b.ann("change_of_control", "high", [21],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
_b.ann("change_of_control", "low", [22],
       "Consent exception for group-company assignment with no notice "
       "duty (CoC-03).")
# Hard negatives D1.
_b.hn("liability_cap", 8, "Payment clause states fees only; no cap amount "
     "or exclusion pattern.")
_b.hn("payment_terms", 8, "Clean payment clause: timing and late-payment "
     "consequence both stated.")
_b.hn("limitation_period", 8, "Payment timing is not a notice deadline.")
_b.hn("auto_renewal", 3, "Term clause states duration only; no renewal.")
_b.hn("termination_rights", 16, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 16, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("indemnity_scope", 9, "Cap clause states a cap; it is not an indemnity.")
_b.hn("governing_law", 15, "Dispute clause names a forum but no governing-law "
     "candidate cites it (the governing-law clause names no forum).")
_b.hn("limitation_period", 15, "Dispute clause states a negotiation period, "
     "not a notice deadline.")
_b.hn("ip_ownership", 28, "Warranty of authority to share, not an ownership "
     "or licence provision.")
_b.hn("change_of_control", 23, "Group-only assignment with a notice duty; "
     "no CoC rule fires.")
_b.hn("confidentiality_survival", 17, "Data-protection duty (keep personal "
     "information safe, notify within 72 hours), not a confidentiality "
     "duty, so no confidentiality-survival candidate.")
# Upstream errors (observed, rule-relevant) m3b-r2-nda-01.
_b.ue(
    2,
    "term",
    "Gold confidentiality clause segmented as term end-to-end, so the confidentiality-survival "
    "rules miss it.",
)
_b.ue(
    4,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    11,
    "confidentiality",
    "Gold indemnity clause segmented as confidentiality end-to-end, so the indemnity-scope rules "
    "(and the liability-cap rules that link to it) miss it.",
)
_b.ue(
    14,
    "dispute_resolution",
    "Gold governing-law clause segmented as dispute_resolution end-to-end, so the governing-law "
    "rules miss it.",
)
_b.ue(
    17,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
_b.ue(
    20,
    "confidentiality",
    "Gold notices clause segmented as confidentiality end-to-end, so the limitation-period rules "
    "miss it.",
)
NDA_01 = _b.build([
    "Signed for and on behalf of Wattle Bay Foods Pty Ltd by its director.",
    "Signed for and on behalf of Blue Gum Analytics Pty Ltd by its director.",
])

# --- D2: service (DOCX, numbered 1./1.1, DEV) --------------------------------
# Ironbark Logistics Pty Ltd (Customer) / Mallee Engineering Pty Ltd
# (Provider). Victorian law, Melbourne forum. Carries the DEV
# term-first renewal shape (first sentence states the term length),
# the conflicting-ownership IP-03 pair, the AUD/USD PT-04 pair, and
# two separate LP-02 pairs on one deemed-receipt clause.

_b = B(
    "m3b-r2-service-01", "dev", "docx", "service", "numbered-1.1",
    "SERVICES AGREEMENT",
    "Between Ironbark Logistics Pty Ltd (the Customer) and Mallee "
    "Engineering Pty Ltd (the Provider).",
    [
        "This agreement is made on 3 March 2030 between Ironbark Logistics "
        "Pty Ltd (the Customer) and Mallee Engineering Pty Ltd (the "
        "Provider). The Provider has agreed to provide engineering "
        "services to the Customer, on the terms set out below."
    ],
)
_b.add("definitions", H_defs("1.1", 1, "Services",
    "the engineering services described in schedule 1, including the "
    "supply of diagnostic kits and the training described in that schedule"),
    number="1.1", heading_line="Clause 1. Definitions", heading="Definitions")
_b.add("confidentiality", [
    "2.1 The Provider will keep the Customer's route plans and pricing "
    "secret, and will not disclose them to any person outside its own "
    "staff who need them to provide the Services.",
], number="2.1", heading_line="Clause 2. Confidentiality", heading="Confidentiality")
_b.add("confidentiality", [
    "2.2 The Customer will keep the Provider's methods and pricing secret "
    "for three years after this agreement ends. This duty does not apply "
    "to information that is already public or that is required by law to "
    "be disclosed.",
], number="2.2")
_b.add("term", H_term("3.1", 1, "1 April 2030", "2", "31 March 2032"),
    number="3.1", heading_line="Clause 3. Term and Renewal", heading="Term and Renewal")
_b.add("renewal", [
    "3.2 The term of this agreement is two years. At the end of that term, "
    "this agreement will renew automatically for further periods of one "
    "year each unless the Customer gives notice of non-renewal at least "
    "14 days before the end of the term.",
], number="3.2")
_b.add("renewal", [
    "3.3 The maintenance period will renew automatically for further "
    "periods of one year each unless either party gives 60 days' written "
    "notice before the renewal date that it does not wish to renew.",
], number="3.3")
_b.add("termination", [
    "4.1 The Customer may end this agreement by giving 45 days' written "
    "notice. If the Customer ends the agreement under this clause, the "
    "Customer must pay for all work completed up to the end date.",
], number="4.1", heading_line="Clause 4. Ending the Agreement",
    heading="Ending the Agreement")
_b.add("termination", [
    "4.2 The Customer may end this agreement at any time. No notice period "
    "applies to an ending under this clause.",
], number="4.2")
_b.add("termination", [
    "4.3 Either party will be entitled to end this agreement if the other "
    "party is in breach of this agreement or becomes insolvent, by giving "
    "20 days' written notice.",
], number="4.3")
_b.add("payment", [
    "5.1 The Customer will pay the Provider a fee of AUD 90,000 per year "
    "for the engineering services. The fee is payable in advance for each "
    "year of the term.",
], number="5.1", heading_line="Clause 5. Payment", heading="Payment")
_b.add("payment", [
    "5.2 If the Customer is late in paying an invoice, the Provider will "
    "raise the matter with the Customer at their next meeting and the "
    "parties will discuss a revised payment date.",
], number="5.2")
_b.add("payment", [
    "5.3 The Provider will charge USD 12,000 for additional work requested "
    "by the Customer outside the scope of the schedule.",
], number="5.3")
_b.add("payment", [
    "5.4 The Customer will pay for reasonable expenses within 14 days of "
    "receiving a correct invoice. If payment is more than 7 days late, "
    "interest will be charged at 1.5% per month on the unpaid amount.",
], number="5.4")
_b.add("liability_cap", [
    "6.1 The liability of either party under this agreement will be "
    "limited to an amount that is fair and reasonable in the circumstances.",
], number="6.1", heading_line="Clause 6. Liability", heading="Liability")
_b.add("liability_cap", [
    "6.2 The total liability of either party will not exceed AUD 40,000. "
    "This cap does not apply to fees payable for work already performed.",
], number="6.2")
_b.add("indemnity", [
    "7.1 The Provider will indemnify the Customer for all claims arising "
    "from the Provider's breach of this agreement. The Provider will meet "
    "the costs of defending such a claim.",
], number="7.1", heading_line="Clause 7. Cover for Loss", heading="Cover for Loss")
_b.add("ip", [
    "8.1 The training materials created under this agreement belong to the "
    "Customer.",
], number="8.1", heading_line="Clause 8. Intellectual Property",
    heading="Intellectual Property")
_b.add("ip", [
    "8.2 The training materials created under this agreement belong to the "
    "Provider.",
], number="8.2")
_b.add("ip", [
    "8.3 The Provider grants a licence to use its diagnostic software for "
    "the project.",
], number="8.3")
_b.add("governing_law", [
    "9.1 This agreement is governed by the laws of Victoria. The courts "
    "of Melbourne have exclusive jurisdiction over any dispute arising "
    "under this agreement.",
], number="9.1", heading_line="Clause 9. Law and Disputes", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "9.2 Any dispute will be referred to arbitration in Melbourne under "
    "the rules of the Australian Centre for International Commercial "
    "Arbitration.",
], number="9.2")
_b.add("force_majeure", [
    "10.1 If a cyclone, flood, earthquake or government direction prevents "
    "a party from performing, that party will not be liable for the delay "
    "while the event continues, provided it tells the other party within "
    "5 business days. If the event lasts more than 90 days, either party "
    "may end this agreement.",
], number="10.1", heading_line="Clause 10. Events Beyond Control and Data",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot("10.2", 1, "the Provider",
    "the Customer", "48"), number="10.2")
_b.add("notices", [
    "11.1 Any notice under this agreement must be in writing and sent by "
    "post or email. A notice sent by post will be treated as received 60 "
    "days after posting.",
], number="11.1", heading_line="Clause 11. Notices", heading="Notices")
_b.add("notices", [
    "11.2 A notice sent by email takes effect 20 days after it is sent.",
], number="11.2")
_b.add("notices", [
    "11.3 The Customer must notify the Provider within 10 days of "
    "discovering a fault in the delivered kits.",
], number="11.3")
_b.add("assignment", [
    "12.1 The Provider may assign this agreement to any person without "
    "the consent of the Customer.",
], number="12.1", heading_line="Clause 12. Assignment", heading="Assignment")
_b.add("assignment", [
    "12.2 Neither party may assign this agreement without the other "
    "party's written consent, except that the Customer may assign to a "
    "buyer of its business.",
], number="12.2")
_b.add("delivery", [
    "13.1 The Provider will deliver the diagnostic kits to the Customer's "
    "warehouse in Brisbane by 30 June 2030. The Customer will pay "
    "AUD 25,000 on delivery of the first batch of kits.",
], number="13.1", heading_line="Clause 13. Delivery", heading="Delivery",
    table=[["Batch", "Delivery date", "Amount"],
           ["First batch", "30 June 2030", "AUD 25,000"],
           ["Second batch", "30 September 2030", "AUD 25,000"]])
_b.add("survival", H_survival("14.1", 0, "Clause 2.2"),
    number="14.1", heading_line="Clause 14. Survival and General",
    heading="Survival and General")
_b.add("entire_agreement", H_entire("14.2", 1), number="14.2")
_b.add("non_solicitation", H_nonsol("15.1", 1, "each party",
    "the other party", "12"), number="15.1",
    heading_line="Clause 15. Staff and Severability", heading="Staff and Severability")
_b.add("other", H_severability("15.2", 1), number="15.2")
_b.add("assignment", [
    "The Provider may transfer this agreement to a company in the same group, provided it tells "
    "the Customer 30 days before the transfer.",
], number="16.2")
# Annotations D2.
_b.ann("confidentiality_survival", "medium", [1, 29],
       "Confidentiality clause states no survival pattern and the "
       "survival clause lists clause 2.2 only (CS-01).")
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("auto_renewal", "high", [4],
       "Automatic renewal with a 14-day opt-out, below the fixed 30-day "
       "threshold, and no written-notice method (AR-02 + AR-03, merged).")
_b.ann("termination_rights", "high", [6],
       "Exit right and payment consequences named for the Customer only "
       "(TR-01 + TR-03, merged).")
_b.ann("termination_rights", "high", [7],
       "Exit right named for the Customer only, with no notice period "
       "(TR-01 + TR-02, merged).")
_b.ann("termination_rights", "medium", [8],
       "Termination for breach or insolvency with no cure-period pattern "
       "(TR-04).")
_b.ann("payment_terms", "medium", [9],
       "Fee stated with no timing pattern (PT-01).")
_b.ann("payment_terms", "medium", [9, 11],
       "Amounts stated in AUD and in USD with no conversion pattern (PT-04).")
_b.ann("payment_terms", "medium", [10],
       "Late payment named with no consequence pattern (PT-02).")
_b.ann("liability_cap", "medium", [13],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [13, 15],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "high", [14, 15],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("liability_cap", "critical", [14, 15, 9],
       "Cap of AUD 40,000 below the AUD 90,000 fees figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("indemnity_scope", "high", [15],
       "Broad trigger (all claims) with no limiting pattern, and "
       "one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("indemnity_scope", "high", [15, 14],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("ip_ownership", "medium", [16],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [17],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "high", [16, 17],
       "Conflicting ownership: the same training materials belong to the "
       "Customer in one clause and to the Provider in another (IP-03).")
_b.ann("ip_ownership", "medium", [18],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("limitation_period", "high", [22, 25],
       "Same notify duty within 48 hours in one span and within 10 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [6, 24],
       "45-day termination notice period against a 20-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [6, 23],
       "Deemed-received period of 60 days is longer than the 45-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "medium", [8, 23],
       "Deemed-received period of 60 days is longer than the 20-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [25],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "high", [26],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
_b.ann("change_of_control", "low", [27],
       "Consent exception for assignment to a buyer, with no notice duty "
       "(CoC-03).")
# Hard negatives D2.
_b.hn("auto_renewal", 5, "Automatic renewal with a 60-day written opt-out; "
     "no AR rule fires.")
_b.hn("payment_terms", 12, "Clean payment clause: timing and late-payment "
     "consequence both stated.")
_b.hn("payment_terms", 28, "Delivery clause: amounts are delivery conditions "
     "for batches, not payment terms.")
_b.hn("confidentiality_survival", 2, "Confidentiality duty survives three "
     "years with exceptions stated.")
_b.hn("governing_law", 19, "Governing law and forum both stated; the dispute "
     "clause names the same forum.")
_b.hn("governing_law", 20, "Dispute clause names the same forum as the "
     "governing-law clause; no GL candidate cites it.")
_b.hn("limitation_period", 20, "Dispute clause states an arbitration forum, "
     "not a notice deadline.")
_b.hn("termination_rights", 21, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 21, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("liability_cap", 12, "Payment clause states expenses only; no cap "
     "amount or exclusion pattern.")
_b.hn("limitation_period", 12, "Payment timing is not a notice deadline.")
_b.hn("change_of_control", 33, "Group-only transfer with a notice duty; no CoC rule fires.")
# Upstream errors (observed, rule-relevant) m3b-r2-service-01.
_b.ue(
    4,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    14,
    "payment",
    "Gold cap clause segmented as payment end-to-end, so the liability-cap rules miss it (and the "
    "indemnity-scope rule loses its cap link).",
)
_b.ue(
    22,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
_b.ue(
    25,
    "delivery",
    "Gold notices clause segmented as delivery end-to-end, so the limitation-period rules miss it.",
)
SERVICE_01 = _b.build([
    "Signed for and on behalf of Ironbark Logistics Pty Ltd by its director.",
    "Signed for and on behalf of Mallee Engineering Pty Ltd by its director.",
])

# --- D3: supply (PDF, numbered 1./1.1, DEV) -----------------------------------
# Red Gum Wholesale Pty Ltd (Buyer) / Saltbush Produce Pty Ltd
# (Supplier). Queensland law, Brisbane forum, London arbitration
# forum (GL-03). Carries reciprocal indemnities (IS-03 defeated),
# the levy PT-01, the split-ownership IP hard negative, and a
# 90-day deemed-receipt clause feeding two LP-02 pairs.

_b = B(
    "m3b-r2-supply-01", "dev", "pdf", "supply", "numbered-1.1",
    "SUPPLY AGREEMENT",
    "Between Red Gum Wholesale Pty Ltd (the Buyer) and Saltbush "
    "Produce Pty Ltd (the Supplier).",
    [
        "This agreement is made on 20 January 2030 between Red Gum "
        "Wholesale Pty Ltd (the Buyer) and Saltbush Produce Pty Ltd (the "
        "Supplier). The Supplier has agreed to supply fresh produce to the "
        "Buyer, on the terms set out below."
    ],
)
_b.add("definitions", H_defs("1.1", 0, "Goods",
    "the fresh produce listed in schedule 2, in the quantities stated in "
    "that schedule"),
    number="1.1", heading_line="1. Definitions", heading="Definitions")
_b.add("confidentiality", [
    "2.1 The Supplier will keep the Buyer's customer lists and sales "
    "targets secret, and will not disclose them to any person outside its "
    "own staff who need them to supply the Goods.",
], number="2.1", heading_line="2. Confidentiality", heading="Confidentiality")
_b.add("confidentiality", [
    "2.2 The Buyer will keep the Supplier's pricing secret for 6 months "
    "after this agreement ends. This duty does not apply to pricing that "
    "is already public.",
], number="2.2")
_b.add("term", H_term("3.1", 0, "1 February 2030", "2", "31 January 2032"),
    number="3.1", heading_line="3. Term and Renewal", heading="Term and Renewal")
_b.add("renewal", [
    "3.2 At the end of the initial term, this agreement will renew "
    "automatically for further periods of two years each. No further "
    "action will be needed for the renewal to take effect.",
], number="3.2")
_b.add("renewal", [
    "3.3 This agreement will renew automatically for further periods of "
    "one year each unless the Buyer gives 45 days notice before the "
    "renewal date that it does not wish to renew.",
], number="3.3")
_b.add("termination", [
    "4.1 The Buyer may end this agreement at any time. No notice period "
    "applies to an ending under this clause.",
], number="4.1", heading_line="4. Ending the Agreement", heading="Ending the Agreement")
_b.add("termination", [
    "4.2 Either party will be entitled to end this agreement if the other "
    "party is in breach of this agreement, by giving 30 days' written "
    "notice, after giving the party in breach 21 days to remedy the breach.",
], number="4.2")
_b.add("termination", [
    "4.3 The Buyer may end this agreement by giving 60 days' written "
    "notice. If the Buyer ends the agreement under this clause, the Buyer "
    "must pay for all goods delivered up to the end date.",
], number="4.3")
_b.add("payment", [
    "5.1 The Buyer will pay AUD 150,000 within 30 days of receiving a "
    "correct invoice for goods delivered under this agreement.",
], number="5.1", heading_line="5. Payment", heading="Payment")
_b.add("payment", [
    "5.2 The Buyer will pay a marketing levy of AUD 8,000 per year to "
    "support the Supplier's promotion of the Goods.",
], number="5.2")
_b.add("payment", [
    "5.3 If the Buyer is late in paying an invoice, the Supplier will note "
    "the delay in its records and will continue to supply the Goods.",
], number="5.3")
_b.add("payment", [
    "5.4 The Buyer may set off any amount it claims the Supplier owes it "
    "against any payment due under this agreement.",
], number="5.4")
_b.add("liability_cap", [
    "6.1 Each party's total liability under this agreement will be "
    "confined to a sum that is reasonable having regard to the nature of "
    "the claim.",
], number="6.1", heading_line="6. Liability", heading="Liability")
_b.add("liability_cap", [
    "6.2 The total liability of either party will not exceed AUD 60,000. "
    "This cap does not apply to fees payable for goods already delivered.",
], number="6.2", span_page_break=True)
_b.add("indemnity", [
    "7.1 The Supplier will indemnify the Buyer for all claims arising "
    "from the Supplier's failure to deliver the Goods on time.",
], number="7.1", heading_line="7. Cover for Loss", heading="Cover for Loss")
_b.add("indemnity", [
    "7.2 The Buyer will indemnify the Supplier for all claims arising "
    "from the Buyer's handling of the Goods after delivery.",
], number="7.2")
_b.add("ip", [
    "8.1 All packaging designs created by the Supplier for the Buyer under "
    "this agreement belong to the Buyer.",
], number="8.1", heading_line="8. Intellectual Property", heading="Intellectual Property")
_b.add("ip", [
    "8.2 The Supplier grants a licence to use its ordering system for the "
    "project.",
], number="8.2")
_b.add("ip", [
    "8.3 The Buyer owns the delivery dockets created under this agreement. "
    "The Supplier keeps ownership of its earlier templates and grants the "
    "Buyer a licence to use them for the Buyer's own business.",
], number="8.3")
_b.add("governing_law", [
    "9.1 This agreement is governed by the laws of Queensland. The courts "
    "of Brisbane have exclusive jurisdiction over any dispute arising "
    "under this agreement.",
], number="9.1", heading_line="9. Law and Disputes", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "9.2 Any dispute will be referred to arbitration in London under the "
    "rules of the London Court of International Arbitration.",
], number="9.2")
_b.add("force_majeure", [
    "10.1 If a flood, cyclone or port closure prevents a party from "
    "performing, that party will not be liable for the delay while the "
    "event continues, provided it notifies the other party within "
    "5 business days. If the event lasts more than 60 days, either party "
    "may end this agreement.",
], number="10.1", heading_line="10. Events Beyond Control and Data",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot("10.2", 0, "The Supplier",
    "the Buyer", "72"), number="10.2")
_b.add("notices", [
    "11.1 Any notice under this agreement must be given in writing. A "
    "notice sent by post will be treated as received 90 days after posting.",
], number="11.1", heading_line="11. Notices", heading="Notices")
_b.add("notices", [
    "11.2 A notice sent by email takes effect 20 days after it is sent.",
], number="11.2")
_b.add("notices", [
    "11.3 The Buyer must notify the Supplier within 7 days of discovering "
    "a shortage in a delivery.",
], number="11.3")
_b.add("assignment", [
    "12.1 Either party may assign its rights under this agreement to any "
    "person.",
], number="12.1", heading_line="12. Assignment", heading="Assignment")
_b.add("assignment", [
    "12.2 Neither party may assign this agreement without the other "
    "party's written consent, except that the Buyer may assign to a "
    "purchaser of its business.",
], number="12.2")
_b.add("delivery", [
    "13.1 The Supplier will deliver the Goods listed in schedule 2 to the "
    "Buyer's warehouse in Townsville. The Buyer will pay AUD 30,000 on "
    "delivery of each shipment.",
], number="13.1", heading_line="13. Delivery", heading="Delivery",
    table=[["Shipment", "Delivery date", "Amount"],
           ["First shipment", "15 May 2030", "AUD 30,000"],
           ["Second shipment", "15 August 2030", "AUD 30,000"]])
_b.add("delivery", H_delivery("13.2", 0, "The Supplier", "the Buyer",
    "the spare parts", "30 November 2030",
    "the Buyer's warehouse in Townsville"), number="13.2")
_b.add("survival", H_survival("14.1", 0, "Clause 2.2"),
    number="14.1", heading_line="14. Survival and General",
    heading="Survival and General")
_b.add("entire_agreement", H_entire("14.2", 0), number="14.2")
_b.add("non_solicitation", H_nonsol("15.1", 0, "neither party",
    "the other party", "12"), number="15.1",
    heading_line="15. Staff and Severability", heading="Staff and Severability")
_b.add("other", H_severability("15.2", 0), number="15.2")
_b.add("warranties", H_warranty("16.1", 1, "The Supplier",
    "the Goods will match the description in schedule 2"),
    number="16.1", heading_line="16. Warranties", heading="Warranties")
_b.add("assignment", [
    "The Supplier may transfer this agreement to a company in the same group, provided it tells "
    "the Buyer 30 days before the transfer.",
], number="16.2")
# Annotations D3.
_b.ann("confidentiality_survival", "medium", [1, 31],
       "Confidentiality clause states no survival pattern and the "
       "survival clause lists clause 2.2 only (CS-01).")
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("confidentiality_survival", "low", [2],
       "Confidentiality duty states 6 months after the end, below the "
       "fixed 12-month threshold (CS-02).")
_b.ann("auto_renewal", "high", [4],
       "Automatic renewal with no opt-out pattern at all (AR-01).")
_b.ann("auto_renewal", "low", [5],
       "Automatic renewal with a 45-day opt-out and no written-notice "
       "method (AR-03).")
_b.ann("termination_rights", "high", [6],
       "Exit right named for the Buyer only, with no notice period "
       "(TR-01 + TR-02, merged).")
_b.ann("termination_rights", "high", [8],
       "Exit right and payment consequences named for the Buyer only "
       "(TR-01 + TR-03, merged).")
_b.ann("payment_terms", "medium", [10],
       "Levy stated with no timing pattern (PT-01).")
_b.ann("payment_terms", "medium", [11],
       "Late payment named with no consequence pattern (PT-02).")
_b.ann("payment_terms", "low", [12],
       "Set-off stated with no limit or condition (PT-03).")
_b.ann("liability_cap", "medium", [13],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [13, 15],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "high", [14, 15],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("liability_cap", "critical", [14, 15, 9],
       "Cap of AUD 60,000 below the AUD 150,000 fees figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("indemnity_scope", "high", [15],
       "Broad trigger (all claims) with no limiting pattern (IS-01). "
       "IS-03 does not apply: the Buyer indemnifies the Supplier in "
       "clause 7.2, so the indemnity is reciprocal.")
_b.ann("indemnity_scope", "high", [15, 14],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("indemnity_scope", "high", [16],
       "Broad trigger (all claims) with no limiting pattern (IS-01). "
       "IS-03 does not apply: reciprocal indemnity in clause 7.1.")
_b.ann("indemnity_scope", "high", [16, 14],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("ip_ownership", "medium", [17],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [18],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("governing_law", "high", [20, 21],
       "Governing-law forum (Brisbane) differs from the dispute forum "
       "(London) (GL-03).")
_b.ann("limitation_period", "high", [23, 26],
       "Same notify duty within 72 hours in one span and within 7 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [7, 25],
       "30-day termination notice period against a 20-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [7, 24],
       "Deemed-received period of 90 days is longer than the 30-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "medium", [8, 24],
       "Deemed-received period of 90 days is longer than the 60-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [26],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "high", [27],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
_b.ann("change_of_control", "low", [28],
       "Consent exception for assignment to a purchaser, with no notice "
       "duty (CoC-03).")
# Hard negatives D3.
_b.hn("payment_terms", 9, "Clean payment clause: timing stated.")
_b.hn("payment_terms", 29, "Delivery clause: amounts are delivery conditions "
     "for shipments, not payment terms.")
_b.hn("termination_rights", 7, "Either-party termination for breach with a "
     "cure period and a notice period; no TR rule fires.")
_b.hn("termination_rights", 22, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 22, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("ip_ownership", 19, "Split ownership: the Supplier keeps ownership of "
     "its earlier templates and the licence is scoped to the Buyer's own "
     "business, so no IP rule fires.")
_b.hn("confidentiality_survival", 23, "Data-protection duty (keep personal "
     "information safe, notify within 72 hours), not a confidentiality "
     "duty, so no confidentiality-survival candidate.")
_b.hn("limitation_period", 9, "Payment timing is not a notice deadline.")
_b.hn("liability_cap", 10, "Payment clause states a late-payment reminder only; no cap "
     "amount or exclusion pattern.")
_b.hn("limitation_period", 21, "Dispute clause states an arbitration forum, "
     "not a notice deadline.")
_b.hn("change_of_control", 36, "Group-only transfer with a notice duty; no CoC rule fires.")
# Upstream errors (observed, rule-relevant) m3b-r2-supply-01.
_b.ue(
    4,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    15,
    "delivery",
    "Gold indemnity clause segmented as delivery end-to-end, so the indemnity-scope rules (and the "
    "liability-cap rules that link to it) miss it.",
)
_b.ue(
    23,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
_b.ue(
    26,
    "delivery",
    "Gold notices clause segmented as delivery end-to-end, so the limitation-period rules miss it.",
)
SUPPLY_01 = _b.build([
    "Signed for and on behalf of Red Gum Wholesale Pty Ltd by its director.",
    "Signed for and on behalf of Saltbush Produce Pty Ltd by its director.",
])

# --- D4: SaaS (DOCX, unnumbered headings, DEV) --------------------------------
# Banksia Health Services Pty Ltd (Customer) / Red Gum Software Pty
# Ltd (Provider). NSW law, Sydney forum, Hong Kong arbitration forum
# (GL-03). Carries the DEV deliberately ambiguous good-faith `other`
# region, and a CoC-02 pair whose termination clauses use "has the
# right to terminate" rather than "may end" / "may terminate".

_b = B(
    "m3b-r2-saas-01", "dev", "docx", "saas", "unnumbered-headings",
    "SOFTWARE SUBSCRIPTION AGREEMENT",
    "Between Banksia Health Services Pty Ltd (the Customer) and Red Gum "
    "Software Pty Ltd (the Provider).",
    [
        "This agreement is made on 8 April 2030 between Banksia Health "
        "Services Pty Ltd (the Customer) and Red Gum Software Pty Ltd (the "
        "Provider). The Provider has agreed to provide the Customer with "
        "access to its rostering software, on the terms set out below."
    ],
)
_b.add("definitions", H_defs(None, 0, "Services",
    "the rostering software services described in schedule 1"),
    heading_line="DEFINITIONS", heading="Definitions")
_b.add("confidentiality", [
    "The Customer will keep the Provider's pricing secret for 6 months "
    "after this agreement ends. This duty does not apply to pricing that "
    "is already public.",
], heading_line="CONFIDENTIALITY", heading="Confidentiality")
_b.add("confidentiality", [
    "The Provider will keep the Customer's staff rosters and patient "
    "booking patterns secret, and will not disclose them to any person "
    "outside its own staff who need them to provide the Services.",
])
_b.add("term", [
    "This agreement will start on 1 May 2030 and will continue for 2 "
    "years, ending on 30 April 2032, unless it is brought to an end "
    "earlier under the termination provisions of this agreement.",
], heading_line="TERM AND RENEWAL", heading="Term and Renewal")
_b.add("renewal", [
    "At the end of the initial term, this agreement will renew "
    "automatically for further periods of one year each. The renewal will "
    "take effect without any further action by the parties.",
])
_b.add("renewal", [
    "This agreement will renew automatically for further periods of one "
    "year each unless the Customer gives 20 days notice before the "
    "renewal date that it does not wish to renew.",
])
_b.add("termination", [
    "The Customer has the right to terminate this agreement by giving "
    "30 days' written notice. If the Customer terminates the agreement "
    "under this clause, the Customer must pay for all subscription fees "
    "for the remainder of the then-current subscription period.",
], heading_line="ENDING THE AGREEMENT", heading="Ending the Agreement")
_b.add("termination", [
    "Either party will be entitled to end this agreement if the other "
    "party is in breach of this agreement, by giving 30 days' written "
    "notice, after giving the party in breach 14 days to remedy the breach.",
])
_b.add("termination", [
    "The Customer has the right to terminate this agreement. No notice "
    "period applies to an ending under this clause.",
])
_b.add("payment", [
    "The Customer will pay the Provider AUD 60,000 per year for the "
    "subscription. The fee is payable within 14 days of receiving a "
    "correct invoice.",
], heading_line="PAYMENT", heading="Payment")
_b.add("payment", [
    "The Customer will pay a platform fee of AUD 2,000 per month. The fee "
    "is payable on the first day of each month.",
])
_b.add("payment", [
    "If the Customer is late in paying the subscription fee, the Provider "
    "will contact the Customer to discuss the delay.",
])
_b.add("liability_cap", [
    "The total liability of a party under this agreement will be limited "
    "in a way that is fair in all the circumstances, and no fixed sum "
    "will apply.",
], heading_line="LIABILITY", heading="Liability")
_b.add("liability_cap", [
    "The total liability of either party will not exceed AUD 20,000. "
    "This cap does not apply to claims about the training venue.",
], span_page_break=False)
_b.add("indemnity", [
    "The Provider will indemnify the Customer for any and all losses "
    "howsoever arising from the Provider's provision of the Services.",
], heading_line="COVER FOR LOSS", heading="Cover for Loss")
_b.add("ip", [
    "All custom reports created by the Provider for the Customer belong "
    "to the Customer.",
], heading_line="INTELLECTUAL PROPERTY", heading="Intellectual Property")
_b.add("ip", [
    "The Provider grants a licence to use its platform for the project.",
])
_b.add("ip", [
    "The Provider keeps ownership of its background platform and grants "
    "the Customer a licence to use it for the Customer's own business.",
])
_b.add("governing_law", [
    "This agreement is governed by the laws of New South Wales. The "
    "courts of Sydney have exclusive jurisdiction over any dispute "
    "arising under this agreement.",
], heading_line="LAW AND DISPUTES", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "Any dispute will be referred to arbitration in Hong Kong under the "
    "rules of the Hong Kong International Arbitration Centre.",
])
_b.add("force_majeure", [
    "If a bushfire, flood or government order prevents a party from "
    "performing, that party will not be liable for the delay while the "
    "event continues, provided it notifies the other party within "
    "5 business days. If the event lasts more than 60 days, either party "
    "may end this agreement.",
], heading_line="EVENTS BEYOND CONTROL AND DATA",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot(None, 1, "the Provider",
    "the Customer", "72"))
_b.add("notices", [
    "Any notice under this agreement must be given in writing. A notice "
    "sent by post will be treated as received 45 days after posting.",
], heading_line="NOTICES", heading="Notices")
_b.add("notices", [
    "A notice sent by email takes effect 10 days after it is sent.",
])
_b.add("notices", [
    "The Customer must notify the Provider within 14 days of discovering "
    "a fault in the Services.",
])
_b.add("assignment", [
    "If the ownership of the Customer changes, the Provider will be "
    "entitled to bring this agreement to an end on 30 days' notice.",
], heading_line="ASSIGNMENT", heading="Assignment")
_b.add("assignment", [
    "Either party may assign its rights under this agreement to any person.",
])
_b.add("survival", [
    "The confidentiality provisions will continue in force for two years "
    "after this agreement ends.",
], heading_line="SURVIVAL AND GENERAL", heading="Survival and General")
_b.add("entire_agreement", H_entire(None, 0))
_b.add("non_solicitation", H_nonsol(None, 0, "neither party",
    "the other party", "12"),
    heading_line="STAFF AND SEVERABILITY", heading="Staff and Severability")
_b.add("other", H_goodfaith(None, 0), heading_line="GOOD FAITH",
    heading="Good Faith", ambiguous=True)
_b.add("other", H_severability(None, 0))
_b.add("delivery", [
    "The Provider will provide the Services so that the platform is "
    "available for 99% of each month, measured as described in schedule 2.",
], heading_line="SERVICE LEVELS", heading="Service Levels")
_b.add("warranties", H_warranty(None, 0, "The Provider",
    "the platform will perform as described in schedule 2"),
    heading_line="WARRANTIES", heading="Warranties")
_b.add("assignment", [
    "The Provider may transfer this agreement to a company in the same group, provided it tells "
    "the Customer 30 days before the transfer.",
])
# Annotations D4 (indices are 0-based clause positions above).
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality duty states 6 months after the end, below the "
       "fixed 12-month threshold (CS-02).")
_b.ann("confidentiality_survival", "medium", [2, 27],
       "Confidentiality clause states no survival pattern and no survival "
       "clause lists it (CS-01).")
_b.ann("confidentiality_survival", "low", [2],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("auto_renewal", "high", [4],
       "Automatic renewal with no opt-out pattern at all (AR-01).")
_b.ann("auto_renewal", "high", [5],
       "Automatic renewal with a 20-day opt-out, below the fixed 30-day "
       "threshold, and no written-notice method (AR-02 + AR-03, merged).")
_b.ann("termination_rights", "high", [6],
       "Exit right and payment consequences named for the Customer only "
       "(TR-01 + TR-03, merged).")
_b.ann("termination_rights", "high", [8],
       "Exit right named for the Customer only, with no notice period "
       "(TR-01 + TR-02, merged).")
_b.ann("payment_terms", "medium", [10],
       "Fee stated with no timing pattern (PT-01).")
_b.ann("payment_terms", "medium", [11],
       "Fee stated with no timing pattern, and late payment named with no "
       "consequence pattern (PT-01 + PT-02, merged).")
_b.ann("liability_cap", "medium", [12],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [12, 14],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "low", [13],
       "Cap amount with an exclusion naming a category the rule does not "
       "recognise (training venue) (LC-02).")
_b.ann("liability_cap", "high", [13, 14],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("liability_cap", "critical", [13, 14, 9],
       "Cap of AUD 20,000 below the AUD 60,000 fees figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("indemnity_scope", "high", [14],
       "Broad trigger (any and all losses, howsoever arising) with no "
       "limiting pattern, and one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("indemnity_scope", "high", [14, 13],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("ip_ownership", "medium", [15],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [16],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("governing_law", "high", [18, 19],
       "Governing-law forum (Sydney) differs from the dispute forum "
       "(Hong Kong) (GL-03).")
_b.ann("limitation_period", "high", [21, 24],
       "Same notify duty within 72 hours in one span and within 14 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [6, 23],
       "30-day termination notice period against a 10-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [7, 22],
       "Deemed-received period of 45 days is longer than the 30-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [24],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "medium", [25, 8],
       "Change of control with no exit right in the assignment span or "
       "in a termination clause (CoC-02).")
_b.ann("change_of_control", "high", [26],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
# Hard negatives D4.
_b.hn("payment_terms", 9, "Clean payment clause: timing stated.")
_b.hn("termination_rights", 7, "Either-party termination for breach with a "
     "cure period and a notice period; no TR rule fires.")
_b.hn("termination_rights", 20, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 20, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("ip_ownership", 17, "Split ownership: the Provider keeps ownership of "
     "its background platform and the licence is scoped to the Customer's "
     "own business, so no IP rule fires.")
_b.hn("confidentiality_survival", 21, "Data-protection duty (keep personal "
     "information safe, notify within 72 hours), not a confidentiality "
     "duty, so no confidentiality-survival candidate.")
_b.hn("auto_renewal", 3, "Term clause states duration only; no renewal.")
_b.hn("limitation_period", 9, "Payment timing is not a notice deadline.")
_b.hn("liability_cap", 10, "Payment clause states the fees only; no cap "
     "amount or exclusion pattern.")
_b.hn("limitation_period", 19, "Dispute clause states an arbitration forum, "
     "not a notice deadline.")
_b.hn("change_of_control", 34, "Group-only transfer with a notice duty; no CoC rule fires.")
# Upstream errors (observed, rule-relevant) m3b-r2-saas-01.
_b.ue(
    4,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    5,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    18,
    "dispute_resolution",
    "Gold governing-law clause segmented as dispute_resolution end-to-end, so the governing-law "
    "rules miss it.",
)
_b.ue(
    21,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
SAAS_01 = _b.build([
    "Signed for and on behalf of Banksia Health Services Pty Ltd by its director.",
    "Signed for and on behalf of Red Gum Software Pty Ltd by its director.",
])

# --- D5: franchise (PDF, numbered 1./1.1, DEV) ------------------------------
# Kookaburra Media Pty Ltd (Franchisor) / Paperbark Consulting Pty Ltd
# (Franchisee). South Australian law with no forum stated (GL-02).
# Carries the capped-indemnity IS-03 (same beneficiary as the broad
# uncapped indemnity) and a 10-day opt-out renewal.

_b = B(
    "m3b-r2-franchise-01", "dev", "pdf", "franchise", "numbered-1.1",
    "FRANCHISE AGREEMENT",
    "Between Kookaburra Media Pty Ltd (the Franchisor) and Paperbark "
    "Consulting Pty Ltd (the Franchisee).",
    [
        "This agreement is made on 25 February 2030 between Kookaburra "
        "Media Pty Ltd (the Franchisor) and Paperbark Consulting Pty Ltd "
        "(the Franchisee). The Franchisor has agreed to grant the "
        "Franchisee a franchise to run a media consultancy, on the terms "
        "set out below."
    ],
)
_b.add("definitions", H_defs("1.1", 1, "Franchised Business",
    "the media consultancy business the Franchisee will run under this agreement"),
    number="1.1", heading_line="1. Definitions", heading="Definitions")
_b.add("confidentiality", [
    "2.1 The Franchisor will keep the Franchisee's sales figures and "
    "customer lists secret, and will not disclose them to any person "
    "outside its own staff who need them to run the franchise.",
], number="2.1", heading_line="2. Confidentiality", heading="Confidentiality")
_b.add("confidentiality", [
    "2.2 The Franchisee will keep the Franchisor's operations manual "
    "secret for 9 months after this agreement ends. This duty does not "
    "apply to parts of the manual that are already public.",
], number="2.2")
_b.add("term", H_term("3.1", 1, "1 April 2030", "5", "31 March 2035"),
    number="3.1", heading_line="3. Term and Renewal", heading="Term and Renewal")
_b.add("renewal", [
    "3.2 At the end of the initial term, this agreement will renew "
    "automatically for further periods of five years each. The renewal "
    "will take effect without any further action by the parties.",
], number="3.2")
_b.add("renewal", [
    "3.3 This agreement will renew automatically for further periods of "
    "one year each unless the Franchisee gives 10 days notice before the "
    "renewal date that it does not wish to renew.",
], number="3.3")
_b.add("termination", [
    "4.1 The Franchisor may end this agreement at any time. No notice "
    "period applies to an ending under this clause.",
], number="4.1", heading_line="4. Ending the Agreement", heading="Ending the Agreement")
_b.add("termination", [
    "4.2 Either party will be entitled to end this agreement if the other "
    "party is in breach of this agreement, by giving 30 days' written "
    "notice, after giving the party in breach 28 days to remedy the breach.",
], number="4.2")
_b.add("termination", [
    "4.3 The Franchisor may end this agreement by giving 45 days' written "
    "notice. If the Franchisor ends the agreement under this clause, the "
    "Franchisor must pay for all work completed up to the end date.",
], number="4.3")
_b.add("payment", [
    "5.1 The Franchisee will pay AUD 200,000 within 30 days of receiving "
    "a correct invoice for the initial franchise fee.",
], number="5.1", heading_line="5. Payment", heading="Payment")
_b.add("payment", [
    "5.2 The Franchisee will pay an advertising levy of AUD 12,000 per year.",
], number="5.2")
_b.add("payment", [
    "5.3 If the Franchisee is late in paying the royalty, the Franchisor "
    "will record the delay and will not take any other step until the next "
    "monthly meeting.",
], number="5.3")
_b.add("payment", [
    "5.4 The Franchisee may deduct any amount it claims is owed to it "
    "from a royalty payment.",
], number="5.4")
_b.add("liability_cap", [
    "6.1 The total liability of either party will not exceed AUD 100,000. "
    "This cap does not apply to fees payable for services already provided.",
], number="6.1", heading_line="6. Liability", heading="Liability")
_b.add("liability_cap", [
    "6.2 Each party's liability under this agreement will be limited to a "
    "reasonable amount, and no other limit will apply.",
], number="6.2", span_page_break=True)
_b.add("indemnity", [
    "7.1 The Franchisee will indemnify the Franchisor for all claims "
    "arising from the Franchisee's operation of the franchised business.",
], number="7.1", heading_line="7. Cover for Loss", heading="Cover for Loss")
_b.add("indemnity", [
    "7.2 The Franchisee will indemnify the Franchisor for all claims "
    "arising from the Franchisee's use of the Franchisor's trade marks. "
    "The indemnity in this clause is limited to AUD 50,000.",
], number="7.2")
_b.add("ip", [
    "8.1 All brand designs created by the Franchisor for the Franchisee "
    "belong to the Franchisor.",
], number="8.1", heading_line="8. Intellectual Property", heading="Intellectual Property")
_b.add("ip", [
    "8.2 The Franchisor grants a licence to use its trade marks for the "
    "franchise.",
], number="8.2")
_b.add("ip", [
    "8.3 The Franchisee owns the local advertising materials it creates. "
    "The Franchisor keeps ownership of its brand guidelines and grants "
    "the Franchisee a licence to use them for the Franchisee's own business.",
], number="8.3")
_b.add("governing_law", [
    "9.1 This agreement is governed by the laws of South Australia.",
], number="9.1", heading_line="9. Law and Disputes", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "9.2 Any dispute will be referred to arbitration in Adelaide under "
    "the rules of the Australian Centre for International Commercial "
    "Arbitration.",
], number="9.2")
_b.add("force_majeure", [
    "10.1 If a bushfire, flood or government order prevents a party from "
    "performing, that party will not be liable for the delay while the "
    "event continues, provided it notifies the other party within "
    "5 business days. If the event lasts more than 60 days, either party "
    "may end this agreement.",
], number="10.1", heading_line="10. Events Beyond Control and Data",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot("10.2", 0, "The Franchisor",
    "the Franchisee", "48"), number="10.2")
_b.add("notices", [
    "11.1 Any notice under this agreement must be given in writing. A "
    "notice sent by post will be treated as received 60 days after posting.",
], number="11.1", heading_line="11. Notices", heading="Notices")
_b.add("notices", [
    "11.2 A notice sent by email takes effect 15 days after it is sent.",
], number="11.2")
_b.add("notices", [
    "11.3 The Franchisee must notify the Franchisor within 21 days of "
    "discovering a fault in the operations manual.",
], number="11.3")
_b.add("assignment", [
    "12.1 Either party may assign its rights under this agreement to any "
    "person.",
], number="12.1", heading_line="12. Assignment", heading="Assignment")
_b.add("assignment", [
    "12.2 Neither party may assign this agreement without the other "
    "party's written consent, except that the Franchisor may assign to a "
    "successor that buys its business.",
], number="12.2")
_b.add("delivery", [
    "13.1 The Franchisor will deliver the operations manual and the "
    "opening stock to the Franchisee's premises in Adelaide by 15 May "
    "2030. The Franchisee will pay AUD 15,000 on delivery of the opening "
    "stock.",
], number="13.1", heading_line="13. Delivery", heading="Delivery")
_b.add("survival", H_survival("14.1", 1, "Clause 2.2"),
    number="14.1", heading_line="14. Survival and General",
    heading="Survival and General")
_b.add("entire_agreement", H_entire("14.2", 1), number="14.2")
_b.add("non_solicitation", H_nonsol("15.1", 1, "each party",
    "the other party", "12"), number="15.1",
    heading_line="15. Staff and Severability", heading="Staff and Severability")
_b.add("other", H_severability("15.2", 1), number="15.2")
_b.add("warranties", H_warranty("16.1", 1, "The Franchisor",
    "the brand designs will match the description in schedule 2"),
    number="16.1", heading_line="16. Warranties", heading="Warranties")
_b.add("assignment", [
    "The Franchisor may transfer this agreement to a company in the same group, provided it tells "
    "the Franchisee 30 days before the transfer.",
], number="16.2")
# Annotations D5.
_b.ann("confidentiality_survival", "medium", [1, 30],
       "Confidentiality clause states no survival pattern and the "
       "survival clause lists clause 2.2 only (CS-01).")
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("confidentiality_survival", "low", [2],
       "Confidentiality duty states 9 months after the end, below the "
       "fixed 12-month threshold (CS-02).")
_b.ann("auto_renewal", "high", [4],
       "Automatic renewal with no opt-out pattern at all (AR-01).")
_b.ann("auto_renewal", "high", [5],
       "Automatic renewal with a 10-day opt-out, below the fixed 30-day "
       "threshold, and no written-notice method (AR-02 + AR-03, merged).")
_b.ann("termination_rights", "high", [6],
       "Exit right named for the Franchisor only, with no notice period "
       "(TR-01 + TR-02, merged).")
_b.ann("termination_rights", "high", [8],
       "Exit right and payment consequences named for the Franchisor only "
       "(TR-01 + TR-03, merged).")
_b.ann("payment_terms", "medium", [10],
       "Levy stated with no timing pattern (PT-01).")
_b.ann("payment_terms", "medium", [11],
       "Late payment named with no consequence pattern (PT-02).")
_b.ann("payment_terms", "low", [12],
       "Set-off stated with no limit or condition (PT-03).")
_b.ann("liability_cap", "high", [13, 15],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "critical", [13, 15, 9],
       "Cap of AUD 100,000 below the AUD 200,000 fees figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("liability_cap", "medium", [14],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [14, 15],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("indemnity_scope", "high", [15],
       "Broad trigger (all claims) with no limiting pattern, and "
       "one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("indemnity_scope", "high", [15, 14],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("indemnity_scope", "medium", [16],
       "Capped indemnity with a one-sided beneficiary and no reciprocal "
       "indemnity naming the other party (IS-03; no cap condition).")
_b.ann("ip_ownership", "medium", [17],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [18],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("governing_law", "low", [20],
       "Governing law named with no forum pattern (GL-02).")
_b.ann("limitation_period", "high", [23, 26],
       "Same notify duty within 48 hours in one span and within 21 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [7, 25],
       "30-day termination notice period against a 15-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [7, 24],
       "Deemed-received period of 60 days is longer than the 30-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "medium", [8, 24],
       "Deemed-received period of 60 days is longer than the 45-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [26],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "high", [27],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
_b.ann("change_of_control", "low", [28],
       "Consent exception for assignment to a successor, with no notice "
       "duty (CoC-03).")
# Hard negatives D5.
_b.hn("payment_terms", 9, "Clean payment clause: timing stated.")
_b.hn("payment_terms", 29, "Delivery clause: an amount is payable on "
     "delivery of stock, not a payment term.")
_b.hn("termination_rights", 7, "Either-party termination for breach with a "
     "cure period and a notice period; no TR rule fires.")
_b.hn("termination_rights", 22, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 22, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("ip_ownership", 19, "Split ownership: the Franchisor keeps ownership "
     "of its brand guidelines and the licence is scoped to the "
     "Franchisee's own business, so no IP rule fires.")
_b.hn("governing_law", 21, "Dispute clause names a forum but no governing-law "
     "candidate cites it (the governing-law clause names no forum).")
_b.hn("confidentiality_survival", 23, "Data-protection duty (keep personal "
     "information safe, notify within 48 hours), not a confidentiality "
     "duty, so no confidentiality-survival candidate.")
_b.hn("limitation_period", 9, "Payment timing is not a notice deadline.")
_b.hn("liability_cap", 10, "Payment clause states a levy only; no cap "
     "amount or exclusion pattern.")
_b.hn("limitation_period", 21, "Dispute clause states an arbitration forum, "
     "not a notice deadline.")
_b.hn("auto_renewal", 3, "Term clause states duration only; no renewal.")
_b.hn("change_of_control", 35, "Group-only transfer with a notice duty; no CoC rule fires.")
_b.hn(
    "governing_law",
    21,
    "Dispute clause states an arbitration forum; the governing-law clause states no forum.",
)
# Upstream errors (observed, rule-relevant) m3b-r2-franchise-01.
_b.ue(
    4,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    20,
    "dispute_resolution",
    "Gold governing-law clause segmented as dispute_resolution end-to-end, so the governing-law "
    "rules miss it.",
)
_b.ue(
    23,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
_b.ue(
    26,
    "delivery",
    "Gold notices clause segmented as delivery end-to-end, so the limitation-period rules miss it.",
)
FRANCHISE_01 = _b.build([
    "Signed for and on behalf of Kookaburra Media Pty Ltd by its director.",
    "Signed for and on behalf of Paperbark Consulting Pty Ltd by its director.",
])

# --- D6: distribution (DOCX, numbered 1./1.1, DEV) -------------------------
# Kurrajong Freight Pty Ltd (Supplier) / Quandong Retail Pty Ltd
# (Distributor). Western Australian law, Perth forum, Hong Kong
# arbitration forum (GL-03). Its termination clauses use "has the
# right to terminate" so the CoC-02 pair can fire.

_b = B(
    "m3b-r2-distribution-01", "dev", "docx", "distribution", "numbered-1.1",
    "DISTRIBUTION AGREEMENT",
    "Between Kurrajong Freight Pty Ltd (the Supplier) and Quandong "
    "Retail Pty Ltd (the Distributor).",
    [
        "This agreement is made on 12 March 2030 between Kurrajong Freight "
        "Pty Ltd (the Supplier) and Quandong Retail Pty Ltd (the "
        "Distributor). The Supplier has agreed to appoint the Distributor "
        "to distribute its goods in Western Australia, on the terms set "
        "out below."
    ],
)
_b.add("definitions", H_defs("1.1", 0, "Goods",
    "the goods listed in schedule 2, in the quantities stated in that schedule"),
    number="1.1", heading_line="1. Definitions", heading="Definitions")
_b.add("confidentiality", [
    "2.1 The Supplier will keep the Distributor's sales figures and "
    "customer lists secret, and will not disclose them to any person "
    "outside its own staff who need them to distribute the Goods.",
], number="2.1", heading_line="2. Confidentiality", heading="Confidentiality")
_b.add("confidentiality", [
    "2.2 The Distributor will keep the Supplier's pricing secret for three "
    "years after this agreement ends. This duty does not apply to pricing "
    "that is already public or that is required by law to be disclosed.",
], number="2.2")
_b.add("term", H_term("3.1", 0, "1 April 2030", "3", "31 March 2033"),
    number="3.1", heading_line="3. Term and Renewal", heading="Term and Renewal")
_b.add("renewal", [
    "3.2 At the end of the initial term, this agreement will renew "
    "automatically for further periods of one year each. The renewal will "
    "take effect without any further action by the parties.",
], number="3.2")
_b.add("renewal", [
    "3.3 The distribution period will renew automatically for further "
    "periods of one year each unless either party gives 60 days' written "
    "notice before the renewal date that it does not wish to renew.",
], number="3.3")
_b.add("termination", [
    "4.1 The Distributor has the right to terminate this agreement. No "
    "notice period applies to an ending under this clause.",
], number="4.1", heading_line="4. Ending the Agreement", heading="Ending the Agreement")
_b.add("termination", [
    "4.2 Either party will be entitled to end this agreement if the other "
    "party is in breach of this agreement, by giving 30 days' written "
    "notice, after giving the party in breach 14 days to remedy the breach.",
], number="4.2")
_b.add("termination", [
    "4.3 The Distributor has the right to terminate this agreement by "
    "giving 45 days' written notice. If the Distributor terminates the "
    "agreement under this clause, the Distributor must pay for all goods "
    "delivered up to the end date.",
], number="4.3")
_b.add("payment", [
    "5.1 The Distributor will pay AUD 180,000 within 30 days of receiving "
    "a correct invoice for goods supplied under this agreement.",
], number="5.1", heading_line="5. Payment", heading="Payment")
_b.add("payment", [
    "5.2 The Distributor will pay a quarterly fee of AUD 9,000 for the use "
    "of the Supplier's ordering system. The fee is payable at the start "
    "of each quarter.",
], number="5.2")
_b.add("payment", [
    "5.3 The Distributor may withhold any amount it claims the Supplier "
    "owes it from a payment due under this agreement.",
], number="5.3")
_b.add("liability_cap", [
    "6.1 The total liability of either party will not exceed AUD 75,000. "
    "This cap does not apply to fees payable for goods already supplied.",
], number="6.1", heading_line="6. Liability", heading="Liability")
_b.add("indemnity", [
    "7.1 The Supplier will indemnify the Distributor for any and all "
    "losses howsoever arising from the Supplier's failure to supply the Goods.",
], number="7.1", heading_line="7. Cover for Loss", heading="Cover for Loss")
_b.add("ip", [
    "8.1 All display materials created by the Supplier for the Distributor "
    "belong to the Supplier.",
], number="8.1", heading_line="8. Intellectual Property", heading="Intellectual Property")
_b.add("ip", [
    "8.2 The Supplier grants a licence to use its brand for the distribution.",
], number="8.2")
_b.add("governing_law", [
    "9.1 This agreement is governed by the laws of Western Australia. The "
    "courts of Perth have exclusive jurisdiction over any dispute arising "
    "under this agreement.",
], number="9.1", heading_line="9. Law and Disputes", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "9.2 Any dispute will be referred to arbitration in Hong Kong under "
    "the rules of the Hong Kong International Arbitration Centre.",
], number="9.2")
_b.add("force_majeure", [
    "10.1 If a flood, cyclone or port closure prevents a party from "
    "performing, that party will not be liable for the delay while the "
    "event continues, provided it notifies the other party within "
    "5 business days. If the event lasts more than 60 days, either party "
    "may end this agreement.",
], number="10.1", heading_line="10. Events Beyond Control and Data",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot("10.2", 1, "the Supplier",
    "the Distributor", "72"), number="10.2")
_b.add("notices", [
    "11.1 Any notice under this agreement must be given in writing. A "
    "notice sent by post will be treated as received 60 days after posting.",
], number="11.1", heading_line="11. Notices", heading="Notices")
_b.add("notices", [
    "11.2 A notice sent by email takes effect 12 days after it is sent.",
], number="11.2")
_b.add("notices", [
    "11.3 The Distributor must notify the Supplier within 30 days of "
    "discovering a defect in the Goods.",
], number="11.3")
_b.add("assignment", [
    "12.1 If the ownership of the Distributor changes, the Supplier will "
    "be entitled to bring this agreement to an end on 30 days' notice.",
], number="12.1", heading_line="12. Assignment", heading="Assignment")
_b.add("assignment", [
    "12.2 Either party may assign its rights under this agreement to any "
    "person.",
], number="12.2")
_b.add("delivery", [
    "13.1 The Supplier will deliver the Goods to the Distributor's "
    "warehouse in Perth in the quantities stated in schedule 2.",
], number="13.1", heading_line="13. Delivery", heading="Delivery",
    table=[["Quarter", "Quantity", "Price"],
           ["First quarter", "1,000 units", "AUD 45,000"],
           ["Second quarter", "1,200 units", "AUD 54,000"]])
_b.add("survival", H_survival("14.1", 0, "Clause 2.2"),
    number="14.1", heading_line="14. Survival and General",
    heading="Survival and General")
_b.add("entire_agreement", H_entire("14.2", 0), number="14.2")
_b.add("non_solicitation", H_nonsol("15.1", 0, "neither party",
    "the other party", "12"), number="15.1",
    heading_line="15. Staff and Severability", heading="Staff and Severability")
_b.add("other", H_severability("15.2", 0), number="15.2")
_b.add("warranties", H_warranty("16.1", 0, "The Supplier",
    "the Goods will match the description in schedule 2"),
    number="16.1", heading_line="16. Warranties", heading="Warranties")
_b.add("assignment", [
    "The Supplier may transfer this agreement to a company in the same group, provided it tells "
    "the Distributor 30 days before the transfer.",
], number="16.2")
_b.add("payment", [
    "16.3 The Distributor will pay the Supplier in due course for any extra services the Supplier "
    "provides at the Distributor's request.",
], number="16.3")
# Annotations D6.
_b.ann("confidentiality_survival", "medium", [1, 26],
       "Confidentiality clause states no survival pattern and the "
       "survival clause lists clause 2.2 only (CS-01).")
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("auto_renewal", "high", [4],
       "Automatic renewal with no opt-out pattern at all (AR-01).")
_b.ann("termination_rights", "high", [6],
       "Exit right named for the Distributor only, with no notice period "
       "(TR-01 + TR-02, merged).")
_b.ann("termination_rights", "high", [8],
       "Exit right and payment consequences named for the Distributor only "
       "(TR-01 + TR-03, merged).")
_b.ann("payment_terms", "medium", [10],
       "Fee stated with no timing pattern (PT-01).")
_b.ann("payment_terms", "low", [11],
       "Withholding stated with no limit or condition (PT-03).")
_b.ann("liability_cap", "high", [12, 13],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "critical", [12, 13, 9],
       "Cap of AUD 75,000 below the AUD 180,000 fees figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("indemnity_scope", "high", [13],
       "Broad trigger (any and all losses, howsoever arising) with no "
       "limiting pattern, and one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("indemnity_scope", "high", [13, 12],
       "Indemnity states no cap and no link to the cap clause (IS-02).")
_b.ann("ip_ownership", "medium", [14],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [15],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("governing_law", "high", [16, 17],
       "Governing-law forum (Perth) differs from the dispute forum "
       "(Hong Kong) (GL-03).")
_b.ann("limitation_period", "high", [19, 22],
       "Same notify duty within 72 hours in one span and within 30 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [7, 21],
       "30-day termination notice period against a 12-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [7, 20],
       "Deemed-received period of 60 days is longer than the 30-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "medium", [8, 20],
       "Deemed-received period of 60 days is longer than the 45-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [22],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "medium", [23, 8],
       "Change of control with no exit right in the assignment span or "
       "in a termination clause (CoC-02).")
_b.ann("change_of_control", "high", [24],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
# Hard negatives D6.
_b.hn("payment_terms", 9, "Clean payment clause: timing stated.")
_b.hn("payment_terms", 25, "Delivery clause: quantities and prices are "
     "delivery conditions, not payment terms.")
_b.hn("termination_rights", 7, "Either-party termination for breach with a "
     "cure period and a notice period; no TR rule fires.")
_b.hn("termination_rights", 18, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 18, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("confidentiality_survival", 2, "Confidentiality duty survives three "
     "years with exceptions stated.")
_b.hn("auto_renewal", 5, "Automatic renewal with a 60-day written opt-out; "
     "no AR rule fires.")
_b.hn("limitation_period", 9, "Payment timing is not a notice deadline.")
_b.hn("liability_cap", 10, "Payment clause states a fee only; no cap "
     "amount or exclusion pattern.")
_b.hn("limitation_period", 17, "Dispute clause states an arbitration forum, "
     "not a notice deadline.")
_b.hn("ip_ownership", 30, "Warranty of quality, not an ownership or licence "
     "provision.")
_b.hn("change_of_control", 31, "Group-only transfer with a notice duty; no CoC rule fires.")
_b.hn("payment_terms", 32, "Payment clause with no amount, no fee pattern "
     "and no timing pattern; all four payment_terms rules abstain A-02.")
# Upstream errors (observed, rule-relevant) m3b-r2-distribution-01.
_b.ue(
    4,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    19,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
DISTRIBUTION_01 = _b.build([
    "Signed for and on behalf of Kurrajong Freight Pty Ltd by its director.",
    "Signed for and on behalf of Quandong Retail Pty Ltd by its director.",
])

# ---------------------------------------------------------------------------
# TEST contracts
# ---------------------------------------------------------------------------

# --- T1: NDA (PDF, numbered 1./1.1, TEST) ----------------------------------
# Jarrah Coffee Roasters Pty Ltd (Disclosing Party) / Boab Digital Pty
# Ltd (Receiving Party). NSW law, Sydney forum, Melbourne arbitration
# forum (GL-03). Same shape families as D1 with fresh wording,
# parties, numbers and amounts throughout.

_b = B(
    "m3b-r2-nda-02", "test", "pdf", "nda", "numbered-1.1",
    "NON-DISCLOSURE AGREEMENT",
    "Between Jarrah Coffee Roasters Pty Ltd (the Disclosing Party) and "
    "Boab Digital Pty Ltd (the Receiving Party).",
    [
        "This agreement is made on 6 May 2030 between Jarrah Coffee "
        "Roasters Pty Ltd (the Disclosing Party) and Boab Digital Pty Ltd "
        "(the Receiving Party). The Disclosing Party has agreed to share "
        "business information with the Receiving Party so the Receiving "
        "Party can assess a proposed online ordering project, on the terms "
        "set out below."
    ],
)
_b.add("definitions", H_defs("1.1", 1, "Confidential Material",
    "the blend recipes, supplier lists and pricing described in schedule 1"),
    number="1.1", heading_line="1. Definitions", heading="Definitions")
_b.add("confidentiality", [
    "2.1 The Receiving Party will keep the Disclosing Party's blend "
    "recipes secret for 6 months after this agreement ends. This duty "
    "does not apply to recipes that are already public.",
], number="2.1", heading_line="2. Confidentiality", heading="Confidentiality")
_b.add("confidentiality", [
    "2.2 The Receiving Party will keep the Disclosing Party's supplier "
    "lists and wholesale prices secret, and will not share them with any "
    "person outside its own staff who need them for the assessment.",
], number="2.2")
_b.add("confidentiality", [
    "2.3 The Receiving Party will keep the Disclosing Party's marketing plans secret for three "
    "years after this agreement ends. This duty does not apply to plans that are already public or "
    "that are required by law to be disclosed.",
], number="2.3")
_b.add("term", H_term("3.1", 1, "20 May 2030", "2", "19 May 2032"),
    number="3.1", heading_line="3. Term and Renewal", heading="Term and Renewal")
_b.add("renewal", [
    "3.2 When the initial term comes to an end, this agreement will renew "
    "automatically for further periods of one year each, with no step "
    "needed from either party.",
], number="3.2")
_b.add("renewal", [
    "3.3 This agreement will renew automatically for further periods of "
    "one year each unless the Receiving Party gives 12 days notice before "
    "the renewal date that it does not wish to renew.",
], number="3.3")
_b.add("termination", [
    "4.1 The Receiving Party may terminate this agreement at any time, "
    "and no notice period will apply.",
], number="4.1", heading_line="4. Ending the Agreement", heading="Ending the Agreement")
_b.add("termination", [
    "4.2 If either party is in breach of a material term of this "
    "agreement, the other party will be entitled to bring this agreement "
    "to an end by giving 30 days' written notice, provided it first gave "
    "the party in breach 21 days to remedy the breach.",
], number="4.2")
_b.add("termination", [
    "4.3 The Receiving Party may terminate this agreement by giving "
    "60 days' written notice. If the Receiving Party terminates the "
    "agreement under this clause, the Receiving Party must pay for all "
    "work completed up to the end date.",
], number="4.3")
_b.add("payment", [
    "5.1 The Receiving Party will pay AUD 22,000 within 21 days of "
    "receiving a correct invoice for the assessment work.",
], number="5.1", heading_line="5. Payment", heading="Payment")
_b.add("payment", [
    "5.2 The Receiving Party will pay a fee of AUD 3,000 per month for "
    "access to the Disclosing Party's tasting notes. The fee is payable "
    "at the start of each month.",
], number="5.2")
_b.add("payment", [
    "5.3 If the Receiving Party is late in paying an invoice, the "
    "Disclosing Party will send a reminder and the parties will meet to "
    "agree a new date for payment.",
], number="5.3")
_b.add("liability_cap", [
    "6.1 The liability of a party under this agreement will be capped at "
    "a level that is just and reasonable, with no amount fixed in this "
    "agreement.",
], number="6.1", heading_line="6. Liability", heading="Liability")
_b.add("liability_cap", [
    "6.2 The total liability of either party will not exceed AUD 15,000. "
    "This cap does not apply to claims about the roast profile of the "
    "coffee supplied.",
], number="6.2", span_page_break=True)
_b.add("indemnity", [
    "7.1 The Receiving Party will indemnify the Disclosing Party for any "
    "and all losses howsoever arising from the Receiving Party's use of "
    "the Disclosing Party's blend recipes.",
], number="7.1", heading_line="7. Cover for Loss", heading="Cover for Loss")
_b.add("ip", [
    "8.1 All cupping notes and brew guides created by the Receiving Party "
    "for the Disclosing Party belong to the Disclosing Party.",
], number="8.1", heading_line="8. Intellectual Property", heading="Intellectual Property")
_b.add("ip", [
    "8.2 The Disclosing Party grants a licence to use its roast profiles "
    "for the assessment.",
], number="8.2")
_b.add("governing_law", [
    "9.1 This agreement is governed by the laws of New South Wales. The "
    "courts of Sydney have exclusive jurisdiction over any dispute "
    "arising under this agreement.",
], number="9.1", heading_line="9. Law and Disputes", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "9.2 Any dispute will be referred to arbitration in Melbourne under "
    "the rules of the Australian Centre for International Commercial "
    "Arbitration.",
], number="9.2")
_b.add("force_majeure", [
    "10.1 If a fire, flood or government order prevents a party from "
    "performing, that party will not be liable for the delay while the "
    "event continues, provided it notifies the other party within "
    "5 business days. If the event lasts more than 60 days, either party "
    "may end this agreement.",
], number="10.1", heading_line="10. Events Beyond Control and Data",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot("10.2", 1, "the Receiving Party",
    "the Disclosing Party", "48"), number="10.2")
_b.add("notices", [
    "11.1 Any notice under this agreement must be given in writing. A "
    "notice sent by post will be treated as received 75 days after posting.",
], number="11.1", heading_line="11. Notices", heading="Notices")
_b.add("notices", [
    "11.2 A notice sent by email takes effect 18 days after it is sent.",
], number="11.2")
_b.add("notices", [
    "11.3 The Receiving Party must notify the Disclosing Party within 10 "
    "days of discovering a fault in the blend recipes.",
], number="11.3")
_b.add("assignment", [
    "12.1 Either party may assign this agreement, and its rights and "
    "obligations under it, to any person it chooses.",
], number="12.1", heading_line="12. Assignment", heading="Assignment")
_b.add("assignment", [
    "12.2 Neither party may assign this agreement without the other "
    "party's written consent, except that the Disclosing Party may assign "
    "to a company in the same group.",
], number="12.2")
_b.add("assignment", [
    "12.3 The Receiving Party may transfer this agreement to a company in "
    "the same group, provided it tells the Disclosing Party 30 days "
    "before the transfer.",
], number="12.3")
_b.add("survival", [
    "13.1 Clause 2.1 will continue in force for two years after this "
    "agreement ends. The duties in clause 2.1 will bind the Receiving "
    "Party for that period.",
], number="13.1", heading_line="13. Survival and General", heading="Survival and General")
_b.add("entire_agreement", H_entire("13.2", 1), number="13.2")
_b.add("non_solicitation", H_nonsol("14.1", 1, "each party",
    "the other party", "12"), number="14.1",
    heading_line="14. Staff and Severability", heading="Staff and Severability")
_b.add("other", H_severability("14.2", 1), number="14.2")
_b.add("warranties", H_warranty("15.1", 0, "The Disclosing Party",
    "it has the right to share the blend recipes with the Receiving Party"),
    number="15.1", heading_line="15. Warranties", heading="Warranties")
_b.add("governing_law", [
    "15.2 The laws of New South Wales govern this agreement.",
], number="15.2")
_b.add("dispute_resolution", [
    "15.3 Any dispute will be referred to arbitration in Sydney under the rules of the Australian "
    "Centre for International Commercial Arbitration.",
], number="15.3")
_b.add("governing_law", [
    "15.4 The courts of Sydney will have exclusive jurisdiction to decide any dispute arising "
    "under this agreement.",
], number="15.4")
_b.add("dispute_resolution", [
    "15.5 Any dispute may also be settled by arbitration in Sydney under the rules of the "
    "Australian Centre for International Commercial Arbitration.",
], number="15.5")
# Annotations T1.
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality duty states 6 months after the end, below the "
       "fixed 12-month threshold (CS-02).")
_b.ann("confidentiality_survival", "medium", [2, 28],
       "Confidentiality clause states no survival pattern and the "
       "survival clause lists clause 2.1 only (CS-01).")
_b.ann("confidentiality_survival", "low", [2],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("auto_renewal", "high", [5],
       "Automatic renewal with no opt-out pattern at all (AR-01).")
_b.ann("auto_renewal", "high", [6],
       "Automatic renewal with a 12-day opt-out, below the fixed 30-day "
       "threshold, and no written-notice method (AR-02 + AR-03, merged).")
_b.ann("termination_rights", "high", [7],
       "Exit right named for the Receiving Party only, with no notice "
       "period (TR-01 + TR-02, merged).")
_b.ann("termination_rights", "high", [9],
       "Exit right and payment consequences named for the Receiving Party "
       "only (TR-01 + TR-03, merged).")
_b.ann("payment_terms", "medium", [11],
       "Fee stated with no timing pattern (PT-01).")
_b.ann("payment_terms", "medium", [12],
       "Late payment named with no consequence pattern (PT-02).")
_b.ann("liability_cap", "medium", [13],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [13, 15],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "low", [14],
       "Cap amount with an exclusion naming a category the rule does not "
       "recognise (roast profile) (LC-02).")
_b.ann("liability_cap", "high", [14, 15],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("liability_cap", "critical", [14, 15, 10],
       "Cap of AUD 15,000 below the AUD 22,000 fees figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("indemnity_scope", "high", [15],
       "Broad trigger (any and all losses, howsoever arising) with no "
       "limiting pattern, and one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("indemnity_scope", "high", [15, 14],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("ip_ownership", "medium", [16],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [17],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("governing_law", "high", [18, 19],
       "Governing-law forum (Sydney) differs from the dispute forum "
       "(Melbourne) (GL-03).")
_b.ann("limitation_period", "high", [21, 24],
       "Same notify duty within 48 hours in one span and within 10 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [8, 23],
       "30-day termination notice period against an 18-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [8, 22],
       "Deemed-received period of 75 days is longer than the 30-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "medium", [9, 22],
       "Deemed-received period of 75 days is longer than the 60-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [24],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "high", [25],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
_b.ann("change_of_control", "low", [26],
       "Consent exception for group-company assignment with no notice "
       "duty (CoC-03).")
_b.ann("governing_law", "high", [33],
       "Governing-law clause states no forum pattern at all (GL-02).")
_b.ann("governing_law", "high", [35, 19],
       "Governing-law forum (Sydney) differs from the dispute forum (Melbourne) (GL-03).")
# Hard negatives T1.
_b.hn("liability_cap", 11, "Payment clause states a fee only; no cap "
     "amount or exclusion pattern.")
_b.hn("payment_terms", 10, "Clean payment clause: timing stated.")
_b.hn("limitation_period", 10, "Payment timing is not a notice deadline.")
_b.hn("auto_renewal", 4, "Term clause states duration only; no renewal.")
_b.hn("termination_rights", 8, "Either-party termination for breach with a "
     "cure period and a notice period; no TR rule fires.")
_b.hn("termination_rights", 20, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 20, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("indemnity_scope", 13, "Cap clause states a cap; it is not an indemnity.")
_b.hn("ip_ownership", 32, "Warranty of authority to share, not an ownership "
     "or licence provision.")
_b.hn("change_of_control", 27, "Group-only transfer with a notice duty; "
     "no CoC rule fires.")
_b.hn("confidentiality_survival", 21, "Data-protection duty (keep personal "
     "information safe, notify within 48 hours), not a confidentiality "
     "duty, so no confidentiality-survival candidate.")
_b.hn("limitation_period", 19, "Dispute clause states an arbitration forum, "
     "not a notice deadline.")
_b.hn(
    "confidentiality_survival",
    3,
    "Confidentiality duty survives three years with exceptions stated.",
)
_b.hn(
    "governing_law",
    34,
    "Dispute clause states an arbitration forum; it is not the first dispute clause, so no GL "
    "candidate cites it.",
)
_b.hn(
    "governing_law",
    36,
    "Dispute clause states an arbitration forum; it is not the first dispute clause, so no GL "
    "candidate cites it.",
)
_b.hn(
    "liability_cap",
    12,
    "Payment clause states a late-payment reminder only; no cap amount or exclusion pattern.",
)
# Upstream errors (observed, rule-relevant) m3b-r2-nda-02.
_b.ue(
    5,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    8,
    "term",
    "Gold termination clause segmented as term end-to-end, so the termination-rights and "
    "limitation-period rules that read it miss it.",
)
_b.ue(
    21,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
_b.ue(
    24,
    "delivery",
    "Gold notices clause segmented as delivery end-to-end, so the limitation-period rules miss it.",
)
NDA_02 = _b.build([
    "Signed for and on behalf of Jarrah Coffee Roasters Pty Ltd by its director.",
    "Signed for and on behalf of Boab Digital Pty Ltd by its director.",
])

# --- T2: service (DOCX, numbered 1./1.1, TEST) -----------------------------
# Daintree Resorts Pty Ltd (Customer) / Waratah Maintenance Pty Ltd
# (Provider). Victorian law, Melbourne forum, New York arbitration
# forum (GL-03). Term-first renewal twin of D2 with fresh wording.

_b = B(
    "m3b-r2-service-02", "test", "docx", "service", "numbered-1.1",
    "SERVICES AGREEMENT",
    "Between Daintree Resorts Pty Ltd (the Customer) and Waratah "
    "Maintenance Pty Ltd (the Provider).",
    [
        "This agreement is made on 18 April 2030 between Daintree Resorts "
        "Pty Ltd (the Customer) and Waratah Maintenance Pty Ltd (the "
        "Provider). The Provider has agreed to provide cleaning and "
        "maintenance services to the Customer's resorts, on the terms set "
        "out below."
    ],
)
_b.add("definitions", H_defs("1.1", 0, "Services",
    "the cleaning and maintenance services described in schedule 1"),
    number="1.1", heading_line="1. Definitions", heading="Definitions")
_b.add("confidentiality", [
    "2.1 The Provider will keep the Customer's guest lists and booking "
    "records secret for 9 months after this agreement ends. This duty "
    "does not apply to records that are already public.",
], number="2.1", heading_line="2. Confidentiality", heading="Confidentiality")
_b.add("confidentiality", [
    "2.2 The Provider will keep the Customer's room rates and supplier "
    "terms secret, and will not share them with any person outside its "
    "own staff who need them to provide the Services.",
], number="2.2")
_b.add("term", H_term("3.1", 0, "1 May 2030", "3", "30 April 2033"),
    number="3.1", heading_line="3. Term and Renewal", heading="Term and Renewal")
_b.add("renewal", [
    "3.2 The term of this agreement is three years. At the end of that "
    "term, this agreement will renew automatically for further periods "
    "of one year each unless the Customer gives 18 days notice before "
    "the renewal date that it does not wish to renew.",
], number="3.2")
_b.add("renewal", [
    "3.3 This agreement will renew automatically for further periods of "
    "one year each unless either party gives 45 days' written notice "
    "before the renewal date that it does not wish to renew.",
], number="3.3")
_b.add("renewal", [
    "3.4 This agreement will renew automatically for further periods of one year each unless "
    "either party gives 90 days' written notice before the renewal date that it does not wish to "
    "renew.",
], number="3.4")
_b.add("termination", [
    "4.1 The Customer may terminate this agreement by giving 45 days' "
    "written notice. If the Customer terminates the agreement under this "
    "clause, the Customer must pay for all work completed up to the end date.",
], number="4.1", heading_line="4. Ending the Agreement", heading="Ending the Agreement")
_b.add("termination", [
    "4.2 The Provider may terminate this agreement at any time, and no "
    "notice period will apply.",
], number="4.2")
_b.add("termination", [
    "4.3 Either party will be entitled to end this agreement if the other "
    "party is in breach of this agreement, by giving 25 days' written "
    "notice, after giving the party in breach 10 days to remedy the breach.",
], number="4.3")
_b.add("payment", [
    "5.1 The Customer will pay AUD 120,000 within 30 days of receiving a "
    "correct invoice for services provided under this agreement.",
], number="5.1", heading_line="5. Payment", heading="Payment")
_b.add("payment", [
    "5.2 The Customer will pay AUD 60,000 within 30 days of receiving a "
    "correct invoice for the first year of services.",
], number="5.2")
_b.add("payment", [
    "5.3 The Customer will pay a fee of AUD 8,000 per month for the "
    "Provider's call-out service. The fee is payable at the start of "
    "each month.",
], number="5.3")
_b.add("payment", [
    "5.4 If the Customer fails to pay an amount when it is due, the "
    "Provider will send a reminder and the parties will meet to agree a "
    "new date for payment.",
], number="5.4")
_b.add("liability_cap", [
    "6.1 The total liability of either party will not exceed AUD 50,000. "
    "This cap does not apply to fees payable for services already provided.",
], number="6.1", heading_line="6. Liability", heading="Liability")
_b.add("liability_cap", [
    "6.2 The liability of a party under this agreement will be capped at "
    "a level that is fair and reasonable, with no amount fixed in this "
    "agreement.",
], number="6.2")
_b.add("indemnity", [
    "7.1 The Provider will indemnify the Customer for any and all losses "
    "howsoever arising from the Provider's failure to provide the Services.",
], number="7.1", heading_line="7. Cover for Loss", heading="Cover for Loss")
_b.add("ip", [
    "8.1 All maintenance reports created by the Provider for the Customer "
    "belong to the Provider.",
], number="8.1", heading_line="8. Intellectual Property", heading="Intellectual Property")
_b.add("ip", [
    "8.2 The Provider grants a licence to use its cleaning schedules for "
    "the services.",
], number="8.2")
_b.add("ip", [
    "8.3 All maintenance reports created by the Provider for the Customer "
    "will be owned by the Customer.",
], number="8.3")
_b.add("governing_law", [
    "9.1 This agreement is governed by the laws of Victoria. The courts "
    "of Melbourne have exclusive jurisdiction over any dispute arising "
    "under this agreement.",
], number="9.1", heading_line="9. Law and Disputes", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "9.2 Any dispute will be referred to arbitration in New York under "
    "the rules of the American Arbitration Association.",
], number="9.2")
_b.add("force_majeure", [
    "10.1 If a storm, flood or government order prevents a party from "
    "performing, that party will not be liable for the delay while the "
    "event continues, provided it notifies the other party within "
    "5 business days. If the event lasts more than 60 days, either party "
    "may end this agreement.",
], number="10.1", heading_line="10. Events Beyond Control and Data",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot("10.2", 0, "the Provider",
    "the Customer", "72"), number="10.2")
_b.add("notices", [
    "11.1 Any notice under this agreement must be given in writing. A "
    "notice sent by post will be treated as received 60 days after posting.",
], number="11.1", heading_line="11. Notices", heading="Notices")
_b.add("notices", [
    "11.2 A notice sent by email takes effect 10 days after it is sent.",
], number="11.2")
_b.add("notices", [
    "11.3 The Customer must notify the Provider within 14 days of "
    "discovering a fault in the Services.",
], number="11.3")
_b.add("assignment", [
    "12.1 Either party may assign its rights under this agreement to any "
    "person.",
], number="12.1", heading_line="12. Assignment", heading="Assignment")
_b.add("assignment", [
    "12.2 Neither party may assign this agreement without the other "
    "party's written consent, except that the Customer may assign to a "
    "company in the same group.",
], number="12.2")
_b.add("delivery", [
    "13.1 The Provider will deliver cleaning supplies to the Customer's "
    "resorts in the quantities stated in schedule 2.",
], number="13.1", heading_line="13. Delivery", heading="Delivery",
    table=[["Quarter", "Quantity", "Price"],
           ["First quarter", "600 units", "AUD 18,000"],
           ["Second quarter", "750 units", "AUD 22,500"]])
_b.add("survival", H_survival("14.1", 0, "Clause 2.1"),
    number="14.1", heading_line="14. Survival and General",
    heading="Survival and General")
_b.add("entire_agreement", H_entire("14.2", 0), number="14.2")
_b.add("non_solicitation", H_nonsol("15.1", 0, "neither party",
    "the other party", "12"), number="15.1",
    heading_line="15. Staff and Severability", heading="Staff and Severability")
_b.add("other", H_severability("15.2", 0), number="15.2")
_b.add("warranties", H_warranty("16.1", 0, "The Provider",
    "the services will be provided with reasonable care and skill"),
    number="16.1", heading_line="16. Warranties", heading="Warranties")
_b.add("governing_law", [
    "16.2 The laws of Victoria govern this agreement.",
], number="16.2")
_b.add("dispute_resolution", [
    "16.3 Any dispute will be referred to arbitration in Melbourne under the rules of the "
    "Australian Centre for International Commercial Arbitration.",
], number="16.3")
_b.add("governing_law", [
    "16.4 The courts of Melbourne will have exclusive jurisdiction to decide any dispute arising "
    "under this agreement.",
], number="16.4")
_b.add("dispute_resolution", [
    "16.5 Any dispute may also be settled by arbitration in Melbourne under the rules of the "
    "Australian Centre for International Commercial Arbitration.",
], number="16.5")
_b.add("assignment", [
    "The Provider may transfer this agreement to a company in the same group, provided it tells "
    "the Customer 30 days before the transfer.",
], number="16.6")
_b.add("assignment", [
    "The Customer may transfer this agreement to a company in the same group, provided it tells "
    "the Provider 30 days before the transfer.",
], number="16.7")
# Annotations T2.
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality duty states 9 months after the end, below the "
       "fixed 12-month threshold (CS-02).")
_b.ann("confidentiality_survival", "medium", [2, 30],
       "Confidentiality clause states no survival pattern and the "
       "survival clause lists clause 2.1 only (CS-01).")
_b.ann("confidentiality_survival", "low", [2],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("auto_renewal", "high", [4],
       "Term-first renewal: 18-day opt-out, below the fixed 30-day "
       "threshold, and no written-notice method (AR-02 + AR-03, merged).")
_b.ann("termination_rights", "high", [7],
       "Exit right and payment consequences named for the Customer only "
       "(TR-01 + TR-03, merged).")
_b.ann("termination_rights", "high", [8],
       "Exit right named for the Provider only, with no notice period "
       "(TR-01 + TR-02, merged).")
_b.ann("payment_terms", "medium", [12],
       "Fee stated with no timing pattern (PT-01).")
_b.ann("payment_terms", "medium", [13],
       "Failure to pay named with no consequence pattern (PT-02).")
_b.ann("liability_cap", "high", [14, 16],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "critical", [14, 16, 10],
       "Cap of AUD 50,000 below the AUD 120,000 fees figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("liability_cap", "medium", [15],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [15, 16],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("indemnity_scope", "high", [16],
       "Broad trigger (any and all losses, howsoever arising) with no "
       "limiting pattern, and one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("indemnity_scope", "high", [16, 15],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("ip_ownership", "medium", [17],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [18],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("ip_ownership", "medium", [19],
       "Second created-work ownership statement for the same work (IP-01).")
_b.ann("ip_ownership", "high", [17, 19],
       "Same work (maintenance reports) assigned to two different parties "
       "(IP-03).")
_b.ann("governing_law", "high", [20, 21],
       "Governing-law forum (Melbourne) differs from the dispute forum "
       "(New York) (GL-03).")
_b.ann("limitation_period", "high", [23, 26],
       "Same notify duty within 72 hours in one span and within 14 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [7, 25],
       "45-day termination notice period against a 10-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [7, 24],
       "Deemed-received period of 60 days is longer than the 45-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "medium", [9, 24],
       "Deemed-received period of 60 days is longer than the 25-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [26],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "high", [27],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
_b.ann("change_of_control", "low", [28],
       "Consent exception for group-company assignment with no notice "
       "duty (CoC-03).")
_b.ann("governing_law", "high", [35],
       "Governing-law clause states no forum pattern at all (GL-02).")
_b.ann("governing_law", "high", [37, 21],
       "Governing-law forum (Melbourne) differs from the dispute forum (New York) (GL-03).")
# Hard negatives T2.
_b.hn("payment_terms", 10, "Clean payment clause: timing stated.")
_b.hn("payment_terms", 11, "Clean payment clause: timing stated.")
_b.hn("payment_terms", 29, "Delivery clause: quantities and prices are "
     "delivery conditions, not payment terms.")
_b.hn("liability_cap", 11, "Payment clause states the fees only; no cap "
     "amount or exclusion pattern.")
_b.hn("termination_rights", 9, "Either-party termination for breach with a "
     "cure period and a notice period; no TR rule fires.")
_b.hn("termination_rights", 22, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 22, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("auto_renewal", 5, "Automatic renewal with a 45-day written opt-out; "
     "no AR rule fires.")
_b.hn("limitation_period", 10, "Payment timing is not a notice deadline.")
_b.hn("limitation_period", 11, "Payment timing is not a notice deadline.")
_b.hn("limitation_period", 21, "Dispute clause states an arbitration forum, "
     "not a notice deadline.")
_b.hn("ip_ownership", 33, "Warranty of care and skill, not an ownership or "
     "licence provision.")
_b.hn("confidentiality_survival", 23, "Data-protection duty (keep personal "
     "information safe, notify within 72 hours), not a confidentiality "
     "duty, so no confidentiality-survival candidate.")
_b.hn("auto_renewal", 6, "Automatic renewal with a 90-day written opt-out; no AR rule fires.")
_b.hn("indemnity_scope", 14, "Cap clause states a cap; it is not an indemnity.")
_b.hn(
    "governing_law",
    36,
    "Dispute clause states an arbitration forum; it is not the first dispute clause, so no GL "
    "candidate cites it.",
)
_b.hn(
    "governing_law",
    38,
    "Dispute clause states an arbitration forum; it is not the first dispute clause, so no GL "
    "candidate cites it.",
)
_b.hn("change_of_control", 39, "Group-only transfer with a notice duty; no CoC rule fires.")
_b.hn("change_of_control", 40, "Group-only transfer with a notice duty; no CoC rule fires.")
_b.hn("liability_cap", 12, "Payment clause states a fee only; no cap amount or exclusion pattern.")
# Upstream errors (observed, rule-relevant) m3b-r2-service-02.
_b.ue(
    2,
    "delivery",
    "Gold confidentiality clause segmented as delivery end-to-end, so the confidentiality-survival "
    "rules miss it.",
)
_b.ue(
    4,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    16,
    "delivery",
    "Gold indemnity clause segmented as delivery end-to-end, so the indemnity-scope rules (and the "
    "liability-cap rules that link to it) miss it.",
)
_b.ue(
    23,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
_b.ue(
    26,
    "delivery",
    "Gold notices clause segmented as delivery end-to-end, so the limitation-period rules miss it.",
)
SERVICE_02 = _b.build([
    "Signed for and on behalf of Daintree Resorts Pty Ltd by its director.",
    "Signed for and on behalf of Waratah Maintenance Pty Ltd by its director.",
])

# --- T3: supply (PDF, numbered 1./1.1, TEST) ------------------------------
# Boab Wholesale Pty Ltd (Buyer) / Daintree Organics Pty Ltd
# (Supplier). Queensland law, Brisbane forum, London arbitration
# forum (GL-03). Reciprocal indemnities twin of D3 with fresh wording.

_b = B(
    "m3b-r2-supply-02", "test", "pdf", "supply", "numbered-1.1",
    "SUPPLY AGREEMENT",
    "Between Boab Wholesale Pty Ltd (the Buyer) and Daintree Organics "
    "Pty Ltd (the Supplier).",
    [
        "This agreement is made on 22 May 2030 between Boab Wholesale Pty "
        "Ltd (the Buyer) and Daintree Organics Pty Ltd (the Supplier). The "
        "Supplier has agreed to supply organic produce to the Buyer, on "
        "the terms set out below."
    ],
)
_b.add("definitions", H_defs("1.1", 0, "Goods",
    "the organic produce listed in schedule 2, in the quantities stated in that schedule"),
    number="1.1", heading_line="1. Definitions", heading="Definitions")
_b.add("confidentiality", [
    "2.1 The Supplier will keep the Buyer's customer lists secret for 6 "
    "months after this agreement ends. This duty does not apply to lists "
    "that are already public.",
], number="2.1", heading_line="2. Confidentiality", heading="Confidentiality")
_b.add("confidentiality", [
    "2.2 The Supplier will keep the Buyer's pricing and delivery "
    "schedules secret, and will not share them with any person outside "
    "its own staff who need them to supply the Goods.",
], number="2.2")
_b.add("confidentiality", [
    "2.3 The Supplier will keep the Buyer's delivery routes secret for three years after this "
    "agreement ends. This duty does not apply to routes that are already public or that are "
    "required by law to be disclosed.",
], number="2.3")
_b.add("term", H_term("3.1", 0, "1 June 2030", "2", "31 May 2032"),
    number="3.1", heading_line="3. Term and Renewal", heading="Term and Renewal")
_b.add("renewal", [
    "3.2 At the end of the initial term, this agreement will renew "
    "automatically for further periods of one year each. The renewal will "
    "take effect without any further action by the parties.",
], number="3.2")
_b.add("renewal", [
    "3.3 This agreement will renew automatically for further periods of "
    "one year each unless the Buyer gives 15 days notice before the "
    "renewal date that it does not wish to renew.",
], number="3.3")
_b.add("renewal", [
    "3.4 At the end of each period, this agreement will renew automatically for a further period "
    "of one year, unless either party gives 90 days' written notice before the renewal date that "
    "it does not wish to renew.",
], number="3.4")
_b.add("termination", [
    "4.1 The Buyer may terminate this agreement at any time, and no "
    "notice period will apply.",
], number="4.1", heading_line="4. Ending the Agreement", heading="Ending the Agreement")
_b.add("termination", [
    "4.2 If either party is in breach of a material term of this "
    "agreement, the other party will be entitled to bring this agreement "
    "to an end by giving 28 days' written notice, provided it first gave "
    "the party in breach 14 days to remedy the breach.",
], number="4.2")
_b.add("termination", [
    "4.3 The Buyer may terminate this agreement by giving 45 days' "
    "written notice. If the Buyer terminates the agreement under this "
    "clause, the Buyer must pay for all goods delivered up to the end date.",
], number="4.3")
_b.add("payment", [
    "5.1 The Buyer will pay a levy of AUD 200,000 within 30 days of "
    "receiving a correct invoice for goods supplied under this agreement.",
], number="5.1", heading_line="5. Payment", heading="Payment")
_b.add("payment", [
    "5.2 If the Buyer is overdue in paying an amount under this "
    "agreement, the Supplier will send a reminder and the parties will "
    "meet to agree a new date for payment.",
], number="5.2")
_b.add("payment", [
    "5.3 The Buyer will pay a fee of AUD 5,000 per month for the "
    "Supplier's ordering system. The fee is payable at the start of each "
    "month.",
], number="5.3")
_b.add("payment", [
    "5.4 The Buyer may deduct any amount it claims the Supplier owes it "
    "from a payment due under this agreement.",
], number="5.4")
_b.add("liability_cap", [
    "6.1 The total liability of either party will not exceed AUD 80,000. "
    "This cap does not apply to fees payable for goods already supplied.",
], number="6.1", heading_line="6. Liability", heading="Liability")
_b.add("liability_cap", [
    "6.2 The liability of a party under this agreement will be capped at "
    "a level that is just and reasonable, with no amount fixed in this "
    "agreement.",
], number="6.2", span_page_break=True)
_b.add("indemnity", [
    "7.1 The Supplier will indemnify the Buyer for any and all losses "
    "howsoever arising from the Supplier's failure to supply the Goods.",
], number="7.1", heading_line="7. Cover for Loss", heading="Cover for Loss")
_b.add("indemnity", [
    "7.2 The Buyer will indemnify the Supplier for all claims arising "
    "from the Buyer's handling of the Goods.",
], number="7.2")
_b.add("governing_law", [
    "8.1 This agreement is governed by the laws of Queensland. The "
    "courts of Brisbane have exclusive jurisdiction over any dispute "
    "arising under this agreement.",
], number="8.1", heading_line="8. Law and Disputes", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "8.2 Any dispute will be referred to arbitration in London under the "
    "rules of the London Court of International Arbitration.",
], number="8.2")
_b.add("ip", [
    "9.1 The Supplier keeps ownership of its pre-existing packing "
    "methods. All new labelling designs created by the Supplier for the "
    "Buyer belong to the Supplier.",
], number="9.1", heading_line="9. Intellectual Property", heading="Intellectual Property")
_b.add("ip", [
    "9.2 The Supplier grants a licence to use its brand for the supply.",
], number="9.2")
_b.add("ip", [
    "9.3 Ownership of new packaging designs created under this agreement "
    "will be shared equally between the Buyer and the Supplier.",
], number="9.3")
_b.add("force_majeure", [
    "10.1 If a cyclone, flood or port closure prevents a party from "
    "performing, that party will not be liable for the delay while the "
    "event continues, provided it notifies the other party within "
    "5 business days. If the event lasts more than 60 days, either party "
    "may end this agreement.",
], number="10.1", heading_line="10. Events Beyond Control and Data",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot("10.2", 0, "the Supplier",
    "the Buyer", "48"), number="10.2")
_b.add("notices", [
    "11.1 Any notice under this agreement must be given in writing. A "
    "notice sent by post will be treated as received 90 days after posting.",
], number="11.1", heading_line="11. Notices", heading="Notices")
_b.add("notices", [
    "11.2 A notice sent by email takes effect 20 days after it is sent.",
], number="11.2")
_b.add("notices", [
    "11.3 The Buyer must notify the Supplier within 7 days of discovering "
    "a defect in the Goods.",
], number="11.3")
_b.add("assignment", [
    "12.1 Either party may assign its rights under this agreement to any "
    "person.",
], number="12.1", heading_line="12. Assignment", heading="Assignment")
_b.add("assignment", [
    "12.2 Neither party may assign this agreement without the other "
    "party's written consent, except that the Buyer may assign to a "
    "company in the same group.",
], number="12.2")
_b.add("delivery", [
    "13.1 The Supplier will deliver the Goods to the Buyer's warehouse in "
    "Brisbane in the quantities stated in schedule 2.",
], number="13.1", heading_line="13. Delivery", heading="Delivery",
    table=[["Quarter", "Quantity", "Price"],
           ["First quarter", "2,000 units", "AUD 60,000"],
           ["Second quarter", "2,400 units", "AUD 72,000"]])
_b.add("survival", H_survival("14.1", 0, "Clause 2.1"),
    number="14.1", heading_line="14. Survival and General",
    heading="Survival and General")
_b.add("entire_agreement", H_entire("14.2", 0), number="14.2")
_b.add("non_solicitation", H_nonsol("15.1", 0, "neither party",
    "the other party", "12"), number="15.1",
    heading_line="15. Staff and Severability", heading="Staff and Severability")
_b.add("other", H_severability("15.2", 0), number="15.2")
_b.add("warranties", H_warranty("16.1", 0, "The Supplier",
    "the Goods will match the description in schedule 2"),
    number="16.1", heading_line="16. Warranties", heading="Warranties")
_b.add("governing_law", [
    "16.2 The laws of Queensland govern this agreement.",
], number="16.2")
_b.add("dispute_resolution", [
    "16.3 Any dispute will be referred to arbitration in Brisbane under the rules of the "
    "Australian Centre for International Commercial Arbitration.",
], number="16.3")
_b.add("governing_law", [
    "16.4 The courts of Brisbane will have exclusive jurisdiction to decide any dispute arising "
    "under this agreement.",
], number="16.4")
_b.add("dispute_resolution", [
    "16.5 Any dispute may also be settled by arbitration in Brisbane under the rules of the "
    "Australian Centre for International Commercial Arbitration.",
], number="16.5")
_b.add("assignment", [
    "The Supplier may transfer this agreement to a company in the same group, provided it tells "
    "the Buyer 30 days before the transfer.",
], number="16.6")
_b.add("assignment", [
    "The Buyer may transfer this agreement to a company in the same group, provided it tells the "
    "Supplier 30 days before the transfer.",
], number="16.7")
# Annotations T3.
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality duty states 6 months after the end, below the "
       "fixed 12-month threshold (CS-02).")
_b.ann("confidentiality_survival", "medium", [2, 32],
       "Confidentiality clause states no survival pattern and the "
       "survival clause lists clause 2.1 only (CS-01).")
_b.ann("confidentiality_survival", "low", [2],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("auto_renewal", "high", [5],
       "Automatic renewal with no opt-out pattern at all (AR-01).")
_b.ann("auto_renewal", "high", [6],
       "Automatic renewal with a 15-day opt-out, below the fixed 30-day "
       "threshold, and no written-notice method (AR-02 + AR-03, merged).")
_b.ann("termination_rights", "high", [8],
       "Exit right named for the Buyer only, with no notice period "
       "(TR-01 + TR-02, merged).")
_b.ann("termination_rights", "high", [10],
       "Exit right and payment consequences named for the Buyer only "
       "(TR-01 + TR-03, merged).")
_b.ann("payment_terms", "medium", [12],
       "Overdue payment named with no consequence pattern (PT-02).")
_b.ann("payment_terms", "medium", [13],
       "Fee stated with no timing pattern (PT-01).")
_b.ann("payment_terms", "low", [14],
       "Deduction stated with no limit or condition (PT-03).")
_b.ann("liability_cap", "high", [15, 17],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "critical", [15, 17, 11],
       "Cap of AUD 80,000 below the AUD 200,000 levy figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("liability_cap", "medium", [16],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [16, 17],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("indemnity_scope", "high", [17],
       "Broad trigger (any and all losses, howsoever arising) with no "
       "limiting pattern; reciprocal indemnity defeats the one-sided "
       "rule (IS-01).")
_b.ann("indemnity_scope", "high", [17, 16],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("indemnity_scope", "high", [18],
       "Broad trigger (all claims) with no limiting pattern; reciprocal "
       "indemnity defeats the one-sided rule (IS-01).")
_b.ann("indemnity_scope", "high", [18, 16],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("ip_ownership", "medium", [22],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("governing_law", "high", [19, 20],
       "Governing-law forum (Brisbane) differs from the dispute forum "
       "(London) (GL-03).")
_b.ann("limitation_period", "high", [25, 28],
       "Same notify duty within 48 hours in one span and within 7 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [9, 27],
       "28-day termination notice period against a 20-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [9, 26],
       "Deemed-received period of 90 days is longer than the 28-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "medium", [10, 26],
       "Deemed-received period of 90 days is longer than the 45-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [28],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "high", [29],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
_b.ann("change_of_control", "low", [30],
       "Consent exception for group-company assignment with no notice "
       "duty (CoC-03).")
_b.ann("governing_law", "high", [37],
       "Governing-law clause states no forum pattern at all (GL-02).")
_b.ann("governing_law", "high", [39, 20],
       "Governing-law forum (Brisbane) differs from the dispute forum (London) (GL-03).")
# Hard negatives T3.
_b.hn("payment_terms", 11, "Clean payment clause: levy with timing stated.")
_b.hn("payment_terms", 31, "Delivery clause: quantities and prices are "
     "delivery conditions, not payment terms.")
_b.hn("liability_cap", 12, "Payment clause states a late-payment reminder only; no cap "
     "amount or exclusion pattern.")
_b.hn("termination_rights", 9, "Either-party termination for breach with a "
     "cure period and a notice period; no TR rule fires.")
_b.hn("termination_rights", 24, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 24, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("ip_ownership", 21, "Ownership statement carries a pre-existing "
     "material pattern, so the ownership rule abstains.")
_b.hn("ip_ownership", 23, "Split ownership of new designs is a shared "
     "statement, not two conflicting ownership claims.")
_b.hn("confidentiality_survival", 25, "Data-protection duty (keep personal "
     "information safe, notify within 48 hours), not a confidentiality "
     "duty, so no confidentiality-survival candidate.")
_b.hn("auto_renewal", 4, "Term clause states duration only; no renewal.")
_b.hn("limitation_period", 11, "Payment timing is not a notice deadline.")
_b.hn("limitation_period", 20, "Dispute clause states an arbitration forum, "
     "not a notice deadline.")
_b.hn(
    "confidentiality_survival",
    3,
    "Confidentiality duty survives three years with exceptions stated.",
)
_b.hn("auto_renewal", 7, "Automatic renewal with a 90-day written opt-out; no AR rule fires.")
_b.hn("liability_cap", 13, "Payment clause states a fee only; no cap amount or exclusion pattern.")
_b.hn("ip_ownership", 35, "Warranty of quality, not an ownership or licence provision.")
_b.hn(
    "governing_law",
    38,
    "Dispute clause states an arbitration forum; it is not the first dispute clause, so no GL "
    "candidate cites it.",
)
_b.hn(
    "governing_law",
    40,
    "Dispute clause states an arbitration forum; it is not the first dispute clause, so no GL "
    "candidate cites it.",
)
_b.hn("change_of_control", 41, "Group-only transfer with a notice duty; no CoC rule fires.")
_b.hn("change_of_control", 42, "Group-only transfer with a notice duty; no CoC rule fires.")
_b.hn("indemnity_scope", 15, "Cap clause states a cap; it is not an indemnity.")
# Upstream errors (observed, rule-relevant) m3b-r2-supply-02.
_b.ue(
    2,
    "delivery",
    "Gold confidentiality clause segmented as delivery end-to-end, so the confidentiality-survival "
    "rules miss it.",
)
_b.ue(
    5,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    9,
    "term",
    "Gold termination clause segmented as term end-to-end, so the termination-rights and "
    "limitation-period rules that read it miss it.",
)
_b.ue(
    25,
    "other",
    "Gold data-protection clause segmented as other end-to-end, so the limitation-period rules "
    "miss its notify deadline.",
)
SUPPLY_02 = _b.build([
    "Signed for and on behalf of Boab Wholesale Pty Ltd by its director.",
    "Signed for and on behalf of Daintree Organics Pty Ltd by its director.",
])

# --- T4: SaaS (DOCX, numbered 1./1.1, TEST) -------------------------------
# Flinders Legal Pty Ltd (Customer) / Grevillea Software Pty Ltd
# (Provider). NSW law, Sydney forum, Hong Kong arbitration forum
# (GL-03). Numbered twin of D4 with fresh wording. Its termination
# clauses use "has the right to terminate" so the CoC-02 pair can fire.

_b = B(
    "m3b-r2-saas-02", "test", "docx", "saas", "numbered-1.1",
    "SOFTWARE AS A SERVICE AGREEMENT",
    "Between Flinders Legal Pty Ltd (the Customer) and Grevillea "
    "Software Pty Ltd (the Provider).",
    [
        "This agreement is made on 3 June 2030 between Flinders Legal Pty "
        "Ltd (the Customer) and Grevillea Software Pty Ltd (the Provider). "
        "The Provider has agreed to provide the Customer with access to "
        "its case-management platform, on the terms set out below."
    ],
)
_b.add("definitions", H_defs("1.1", 0, "Platform",
    "the case-management platform described in schedule 1"),
    number="1.1", heading_line="1. Definitions", heading="Definitions")
_b.add("confidentiality", [
    "2.1 The Provider will keep the Customer's client lists and matter "
    "files secret for 9 months after this agreement ends. This duty does "
    "not apply to files that are already public.",
], number="2.1", heading_line="2. Confidentiality", heading="Confidentiality")
_b.add("confidentiality", [
    "2.2 The Provider will keep the Customer's fee schedules and supplier "
    "terms secret, and will not share them with any person outside its "
    "own staff who need them to provide the Platform.",
], number="2.2")
_b.add("confidentiality", [
    "2.3 The Provider will keep the Customer's user lists secret for three years after this "
    "agreement ends. This duty does not apply to lists that are already public or that are "
    "required by law to be disclosed.",
], number="2.3")
_b.add("term", H_term("3.1", 0, "1 July 2030", "2", "30 June 2032"),
    number="3.1", heading_line="3. Term and Renewal", heading="Term and Renewal")
_b.add("renewal", [
    "3.2 At the end of the initial term, this agreement will renew "
    "automatically for further periods of one year each. The renewal will "
    "take effect without any further action by the parties.",
], number="3.2")
_b.add("renewal", [
    "3.3 This agreement will renew automatically for further periods of "
    "one year each unless the Customer gives 25 days notice before the "
    "renewal date that it does not wish to renew.",
], number="3.3")
_b.add("renewal", [
    "3.4 This agreement will renew automatically for further periods of one year each, unless the "
    "Customer gives 90 days' written notice before the renewal date that it does not wish to "
    "renew.",
], number="3.4")
_b.add("termination", [
    "4.1 The Customer has the right to terminate this agreement by giving "
    "30 days' written notice. If the Customer terminates the agreement "
    "under this clause, the Customer must pay for all work completed up "
    "to the end date.",
], number="4.1", heading_line="4. Ending the Agreement", heading="Ending the Agreement")
_b.add("termination", [
    "4.2 Either party will be entitled to end this agreement if the other "
    "party is in breach of this agreement, by giving 30 days' written "
    "notice, after giving the party in breach 14 days to remedy the breach.",
], number="4.2")
_b.add("termination", [
    "4.3 The Provider has the right to terminate this agreement. No "
    "notice period applies to an ending under this clause.",
], number="4.3")
_b.add("payment", [
    "5.1 The Customer will pay the subscription charges set out in "
    "schedule 2 within 30 days of receiving a correct invoice.",
], number="5.1", heading_line="5. Payment", heading="Payment")
_b.add("payment", [
    "5.2 The Customer will pay AUD 30,000 within 30 days of receiving a "
    "correct invoice for the first year of the subscription.",
], number="5.2")
_b.add("payment", [
    "5.3 The Customer will pay USD 4,000 within 30 days of receiving a "
    "correct invoice for the data migration service.",
], number="5.3")
_b.add("payment", [
    "5.4 The Customer will pay a monthly fee for the Provider's support "
    "desk. The fee is payable at the start of each month.",
], number="5.4")
_b.add("liability_cap", [
    "6.1 The total liability of either party will not exceed AUD 20,000. "
    "This cap does not apply to fees payable for services already provided.",
], number="6.1", heading_line="6. Liability", heading="Liability")
_b.add("liability_cap", [
    "6.2 The liability of a party under this agreement will be capped at "
    "a level that is fair and reasonable, with no amount fixed in this "
    "agreement.",
], number="6.2")
_b.add("indemnity", [
    "7.1 The Provider will indemnify the Customer for any and all losses "
    "howsoever arising from the Provider's failure to provide the Platform.",
], number="7.1", heading_line="7. Cover for Loss", heading="Cover for Loss")
_b.add("ip", [
    "8.1 All training guides created by the Provider for the Customer "
    "belong to the Provider.",
], number="8.1", heading_line="8. Intellectual Property", heading="Intellectual Property")
_b.add("ip", [
    "8.2 The Provider grants a licence to use its workflow templates for "
    "the services.",
], number="8.2")
_b.add("ip", [
    "8.3 Ownership of new dashboard designs created under this agreement "
    "will be shared equally between the Customer and the Provider.",
], number="8.3")
_b.add("governing_law", [
    "9.1 This agreement is governed by the laws of New South Wales. The "
    "courts of Sydney have exclusive jurisdiction over any dispute "
    "arising under this agreement.",
], number="9.1", heading_line="9. Law and Disputes", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "9.2 Any dispute will be referred to arbitration in Hong Kong under "
    "the rules of the Hong Kong International Arbitration Centre.",
], number="9.2")
_b.add("force_majeure", [
    "10.1 If a power failure, flood or government order prevents a party "
    "from performing, that party will not be liable for the delay while "
    "the event continues, provided it notifies the other party within "
    "5 business days. If the event lasts more than 60 days, either party "
    "may end this agreement.",
], number="10.1", heading_line="10. Events Beyond Control and Data",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot("10.2", 1, "the Provider",
    "the Customer", "72"), number="10.2")
_b.add("notices", [
    "11.1 Any notice under this agreement must be given in writing. A "
    "notice sent by post will be treated as received 60 days after posting.",
], number="11.1", heading_line="11. Notices", heading="Notices")
_b.add("notices", [
    "11.2 A notice sent by email takes effect 15 days after it is sent.",
], number="11.2")
_b.add("notices", [
    "11.3 The Customer must notify the Provider within 21 days of "
    "discovering a fault in the Platform.",
], number="11.3")
_b.add("assignment", [
    "12.1 If the ownership of the Customer changes, the Provider will be "
    "entitled to bring this agreement to an end on 30 days' notice.",
], number="12.1", heading_line="12. Assignment", heading="Assignment")
_b.add("assignment", [
    "12.2 Either party may assign its rights under this agreement to any "
    "person.",
], number="12.2")
_b.add("delivery", [
    "13.1 The Provider will deliver the onboarding materials to the "
    "Customer's offices in Sydney in the quantities stated in schedule 2.",
], number="13.1", heading_line="13. Delivery", heading="Delivery",
    table=[["Quarter", "Quantity", "Price"],
           ["First quarter", "50 user packs", "AUD 12,500"],
           ["Second quarter", "75 user packs", "AUD 18,750"]])
_b.add("survival", H_survival("14.1", 0, "Clause 2.1"),
    number="14.1", heading_line="14. Survival and General",
    heading="Survival and General")
_b.add("entire_agreement", H_entire("14.2", 0), number="14.2")
_b.add("non_solicitation", H_nonsol("15.1", 0, "neither party",
    "the other party", "12"), number="15.1",
    heading_line="15. Staff and Severability", heading="Staff and Severability")
_b.add("other", H_severability("15.2", 0), number="15.2")
_b.add("warranties", H_warranty("16.1", 0, "The Provider",
    "the Platform will be available for at least 99% of each month"),
    number="16.1", heading_line="16. Warranties", heading="Warranties")
_b.add("governing_law", [
    "16.2 The laws of New South Wales govern this agreement.",
], number="16.2")
_b.add("dispute_resolution", [
    "16.3 Any dispute will be referred to arbitration in Sydney under the rules of the Australian "
    "Centre for International Commercial Arbitration.",
], number="16.3")
_b.add("assignment", [
    "The Provider may transfer this agreement to a company in the same group, provided it tells "
    "the Customer 30 days before the transfer.",
], number="16.4")
_b.add("assignment", [
    "The Customer may transfer this agreement to a company in the same group, provided it tells "
    "the Provider 30 days before the transfer.",
], number="16.5")
# Annotations T4.
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality duty states 9 months after the end, below the "
       "fixed 12-month threshold (CS-02).")
_b.ann("confidentiality_survival", "medium", [2, 31],
       "Confidentiality clause states no survival pattern and the "
       "survival clause lists clause 2.1 only (CS-01).")
_b.ann("confidentiality_survival", "low", [2],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("auto_renewal", "high", [5],
       "Automatic renewal with no opt-out pattern at all (AR-01).")
_b.ann("auto_renewal", "high", [6],
       "Automatic renewal with a 25-day opt-out, below the fixed 30-day "
       "threshold, and no written-notice method (AR-02 + AR-03, merged).")
_b.ann("termination_rights", "high", [8],
       "Exit right and payment consequences named for the Customer only "
       "(TR-01 + TR-03, merged).")
_b.ann("termination_rights", "high", [10],
       "Exit right named for the Provider only, with no notice period "
       "(TR-01 + TR-02, merged).")
_b.ann("payment_terms", "high", [12, 13],
       "Two payment clauses state amounts in different currencies "
       "(AUD then USD) (PT-04).")
_b.ann("payment_terms", "medium", [14],
       "Fee stated with no timing pattern (PT-01).")
_b.ann("liability_cap", "high", [15, 17],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "critical", [15, 17, 12],
       "Cap of AUD 20,000 below the AUD 30,000 fees figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("liability_cap", "medium", [16],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [16, 17],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("indemnity_scope", "high", [17],
       "Broad trigger (any and all losses, howsoever arising) with no "
       "limiting pattern, and one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("indemnity_scope", "high", [17, 16],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("ip_ownership", "medium", [18],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [19],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("governing_law", "high", [21, 22],
       "Governing-law forum (Sydney) differs from the dispute forum "
       "(Hong Kong) (GL-03).")
_b.ann("limitation_period", "high", [24, 27],
       "Same notify duty within 72 hours in one span and within 21 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [8, 26],
       "30-day termination notice period against a 15-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [8, 25],
       "Deemed-received period of 60 days is longer than the 30-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "medium", [9, 25],
       "Deemed-received period of 60 days is longer than the 30-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [27],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "medium", [28, 10],
       "Change of control with no exit right in the assignment span or "
       "in a termination clause (CoC-02).")
_b.ann("change_of_control", "high", [29],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
_b.ann("governing_law", "high", [36],
       "Governing-law clause states no forum pattern at all (GL-02).")
# Hard negatives T4.
_b.hn("payment_terms", 11, "Clean payment clause: timing stated.")
_b.hn("payment_terms", 30, "Delivery clause: quantities and prices are "
     "delivery conditions, not payment terms.")
_b.hn("liability_cap", 11, "Payment clause states the subscription charges only; no cap "
     "amount or exclusion pattern.")
_b.hn("indemnity_scope", 15, "Cap clause states a cap; it is not an indemnity.")
_b.hn("termination_rights", 9, "Either-party termination for breach with a "
     "cure period and a notice period; no TR rule fires.")
_b.hn("termination_rights", 23, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 23, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("ip_ownership", 20, "Split ownership of new designs is a shared "
     "statement, not two conflicting ownership claims.")
_b.hn("confidentiality_survival", 24, "Data-protection duty (keep personal "
     "information safe, notify within 72 hours), not a confidentiality "
     "duty, so no confidentiality-survival candidate.")
_b.hn("auto_renewal", 4, "Term clause states duration only; no renewal.")
_b.hn("limitation_period", 11, "Payment timing is not a notice deadline.")
_b.hn("limitation_period", 22, "Dispute clause states an arbitration forum, "
     "not a notice deadline.")
_b.hn(
    "confidentiality_survival",
    3,
    "Confidentiality duty survives three years with exceptions stated.",
)
_b.hn("auto_renewal", 7, "Automatic renewal with a 90-day written opt-out; no AR rule fires.")
_b.hn(
    "liability_cap",
    13,
    "Payment clause states the fees only; no cap amount or exclusion pattern.",
)
_b.hn("ip_ownership", 35, "Warranty of availability, not an ownership or licence provision.")
_b.hn("change_of_control", 38, "Group-only transfer with a notice duty; no CoC rule fires.")
_b.hn("change_of_control", 39, "Group-only transfer with a notice duty; no CoC rule fires.")
_b.hn(
    "governing_law",
    37,
    "Dispute clause states an arbitration forum; it is not the first dispute clause, so no GL "
    "candidate cites it.",
)
# Upstream errors (observed, rule-relevant) m3b-r2-saas-02.
_b.ue(
    2,
    "delivery",
    "Gold confidentiality clause segmented as delivery end-to-end, so the confidentiality-survival "
    "rules miss it.",
)
_b.ue(
    5,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    17,
    "delivery",
    "Gold indemnity clause segmented as delivery end-to-end, so the indemnity-scope rules (and the "
    "liability-cap rules that link to it) miss it.",
)
_b.ue(
    24,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
_b.ue(
    27,
    "delivery",
    "Gold notices clause segmented as delivery end-to-end, so the limitation-period rules miss it.",
)
SAAS_02 = _b.build([
    "Signed for and on behalf of Flinders Legal Pty Ltd by its director.",
    "Signed for and on behalf of Grevillea Software Pty Ltd by its director.",
])

# --- T5: franchise (PDF, UNNUMBERED ALL-CAPS headings, TEST) --------------
# Coral Sea Retail Group Pty Ltd (Franchisor) / Grevillea Aged Care
# Pty Ltd (Franchisee). South Australian law with NO forum stated
# (GL-02). Unnumbered twin of D5 with fresh wording.

_b = B(
    "m3b-r2-franchise-02", "test", "pdf", "franchise", "numbered-none",
    "FRANCHISE AGREEMENT",
    "Between Coral Sea Retail Group Pty Ltd (the Franchisor) and "
    "Grevillea Aged Care Pty Ltd (the Franchisee).",
    [
        "This agreement is made on 10 June 2030 between Coral Sea Retail "
        "Group Pty Ltd (the Franchisor) and Grevillea Aged Care Pty Ltd "
        "(the Franchisee). The Franchisor has agreed to grant the "
        "Franchisee a franchise to run an aged-care services outlet under "
        "the Franchisor's brand, on the terms set out below."
    ],
)
_b.add("definitions", H_defs(None, 0, "Franchised Business",
    "the aged-care services outlet run by the Franchisee under the Franchisor's brand"),
    heading_line="DEFINITIONS", heading="Definitions")
_b.add("confidentiality", [
    "The Franchisee will keep the Franchisor's customer lists and sales "
    "records secret for 9 months after this agreement ends. This duty "
    "does not apply to records that are already public.",
], heading_line="CONFIDENTIALITY", heading="Confidentiality")
_b.add("confidentiality", [
    "The Franchisee will keep the Franchisor's pricing and supplier terms "
    "secret, and will not share them with any person outside its own "
    "staff who need them to run the franchised business.",
])
_b.add("term", H_term(None, 0, "1 July 2030", "5", "30 June 2035"),
    heading_line="TERM AND RENEWAL", heading="Term and Renewal")
_b.add("renewal", [
    "At the end of the initial term, this agreement will renew "
    "automatically for further periods of one year each. The renewal will "
    "take effect without any further action by the parties.",
])
_b.add("renewal", [
    "This agreement will renew automatically for further periods of one "
    "year each unless the Franchisee gives 10 days notice before the "
    "renewal date that it does not wish to renew.",
])
_b.add("renewal", [
    "At the end of each period, this agreement will renew automatically for a further period of "
    "one year, unless the Franchisor gives 90 days' written notice before the renewal date that it "
    "does not wish to renew.",
])
_b.add("termination", [
    "The Franchisor may terminate this agreement at any time, and no "
    "notice period will apply.",
], heading_line="ENDING THE AGREEMENT", heading="Ending the Agreement")
_b.add("termination", [
    "If either party is in breach of a material term of this agreement, "
    "the other party will be entitled to bring this agreement to an end "
    "by giving 30 days' written notice, provided it first gave the party "
    "in breach 14 days to remedy the breach.",
])
_b.add("termination", [
    "The Franchisor may terminate this agreement by giving 45 days' "
    "written notice. If the Franchisor terminates the agreement under "
    "this clause, the Franchisor must pay for all work completed up to "
    "the end date.",
])
_b.add("payment", [
    "The Franchisee will pay a levy of AUD 250,000 within 30 days of "
    "receiving a correct invoice for the franchise fee.",
], heading_line="PAYMENT", heading="Payment")
_b.add("payment", [
    "The Franchisee will pay a fee of AUD 6,000 per month for the use of "
    "the Franchisor's booking system. The fee is payable at the start of "
    "each month.",
])
_b.add("payment", [
    "If the Franchisee is late in paying an amount under this agreement, "
    "the Franchisor will send a reminder and the parties will meet to "
    "agree a new date for payment.",
])
_b.add("payment", [
    "The Franchisee may withhold any amount it claims the Franchisor owes "
    "it from a payment due under this agreement.",
])
_b.add("liability_cap", [
    "The total liability of either party will not exceed AUD 100,000. "
    "This cap does not apply to fees payable for services already provided.",
], heading_line="LIABILITY", heading="Liability")
_b.add("liability_cap", [
    "Each party's liability under this agreement will be limited to a "
    "reasonable amount, and no other limit will apply.",
], span_page_break=True)
_b.add("indemnity", [
    "The Franchisee will indemnify the Franchisor for all claims arising "
    "from the Franchisee's operation of the franchised business.",
], heading_line="COVER FOR LOSS", heading="Cover for Loss")
_b.add("indemnity", [
    "The Franchisee will indemnify the Franchisor for all claims arising "
    "from the Franchisee's use of the Franchisor's trade marks. The "
    "indemnity in this clause is limited to AUD 50,000.",
])
_b.add("ip", [
    "All brand designs created by the Franchisor for the Franchisee "
    "belong to the Franchisor.",
], heading_line="INTELLECTUAL PROPERTY", heading="Intellectual Property")
_b.add("ip", [
    "The Franchisor grants a licence to use its trade marks for the franchise.",
])
_b.add("ip", [
    "Local advertising materials created by the Franchisee for its own "
    "outlet belong to the Franchisee. The Franchisor retains ownership "
    "of its brand guidelines and allows the Franchisee to use them for "
    "the Franchisee's own business.",
])
_b.add("governing_law", [
    "This agreement is governed by the laws of South Australia.",
], heading_line="LAW AND DISPUTES", heading="Law and Disputes")
_b.add("dispute_resolution", [
    "Any dispute will be referred to arbitration in Adelaide under the "
    "rules of the Australian Centre for International Commercial Arbitration.",
])
_b.add("force_majeure", [
    "If a cyclone, flood or government order prevents a party from "
    "performing, that party will not be liable for the delay while the "
    "event continues, provided it notifies the other party within "
    "5 business days. If the event lasts more than 60 days, either party "
    "may end this agreement.",
], heading_line="EVENTS BEYOND CONTROL AND DATA",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot(None, 0, "The Franchisor",
    "the Franchisee", "48"))
_b.add("notices", [
    "Any notice under this agreement must be given in writing. A notice "
    "sent by post will be treated as received 60 days after posting.",
], heading_line="NOTICES", heading="Notices")
_b.add("notices", [
    "A notice sent by email takes effect 12 days after it is sent.",
])
_b.add("notices", [
    "The Franchisee must notify the Franchisor within 21 days of "
    "discovering a fault in the operations manual.",
])
_b.add("assignment", [
    "Either party may assign its rights under this agreement to any person.",
], heading_line="ASSIGNMENT", heading="Assignment")
_b.add("assignment", [
    "Neither party may assign this agreement without the other party's "
    "written consent, except that the Franchisor may assign to a "
    "successor that buys its business.",
])
_b.add("delivery", [
    "The Franchisor will deliver the operations manual and the opening "
    "stock to the Franchisee's premises in Adelaide by 20 June 2030. The "
    "Franchisee will pay AUD 18,000 when the opening stock is delivered.",
], heading_line="DELIVERY", heading="Delivery")
_b.add("survival", [
    "The confidentiality provisions will continue in force for three "
    "years after this agreement ends.",
], heading_line="SURVIVAL AND GENERAL", heading="Survival and General")
_b.add("entire_agreement", H_entire(None, 1))
_b.add("non_solicitation", H_nonsol(None, 0, "each party",
    "the other party", "12"),
    heading_line="STAFF AND SEVERABILITY", heading="Staff and Severability")
_b.add("other", H_severability(None, 1))
_b.add("warranties", H_warranty(None, 1, "The Franchisor",
    "the brand designs will match the description in schedule 2"),
    heading_line="WARRANTIES", heading="Warranties")
_b.add("governing_law", [
    "The laws of South Australia govern this agreement.",
])
_b.add("dispute_resolution", [
    "Any dispute may also be settled by arbitration in Adelaide under the rules of the Australian "
    "Centre for International Commercial Arbitration.",
])
_b.add("assignment", [
    "The Franchisor may transfer this agreement to a company in the same group, provided it tells "
    "the Franchisee 30 days before the transfer.",
])
_b.add("assignment", [
    "The Franchisee may transfer this agreement to a company in the same group, provided it tells "
    "the Franchisor 30 days before the transfer.",
])
# Annotations T5.
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality duty states 9 months after the end, below the "
       "fixed 12-month threshold (CS-02).")
_b.ann("confidentiality_survival", "medium", [2, 31],
       "Confidentiality clause states no survival pattern and no survival "
       "clause lists it (CS-01).")
_b.ann("confidentiality_survival", "low", [2],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("auto_renewal", "high", [4],
       "Automatic renewal with no opt-out pattern at all (AR-01).")
_b.ann("auto_renewal", "high", [5],
       "Automatic renewal with a 10-day opt-out, below the fixed 30-day "
       "threshold, and no written-notice method (AR-02 + AR-03, merged).")
_b.ann("termination_rights", "high", [7],
       "Exit right named for the Franchisor only, with no notice period "
       "(TR-01 + TR-02, merged).")
_b.ann("termination_rights", "high", [9],
       "Exit right and payment consequences named for the Franchisor only "
       "(TR-01 + TR-03, merged).")
_b.ann("payment_terms", "medium", [11],
       "Fee stated with no timing pattern (PT-01).")
_b.ann("payment_terms", "medium", [12],
       "Late payment named with no consequence pattern (PT-02).")
_b.ann("payment_terms", "low", [13],
       "Withholding stated with no limit or condition (PT-03).")
_b.ann("liability_cap", "high", [14, 16],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "critical", [14, 16, 10],
       "Cap of AUD 100,000 below the AUD 250,000 levy figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("liability_cap", "medium", [15],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [15, 16],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("indemnity_scope", "high", [16],
       "Broad trigger (all claims) with no limiting pattern, and "
       "one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("indemnity_scope", "high", [16, 15],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("indemnity_scope", "high", [17],
       "Broad trigger (all claims) with no limiting pattern, and "
       "one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("ip_ownership", "medium", [18],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [19],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("governing_law", "high", [21],
       "Governing-law clause states no forum pattern at all (GL-02).")
_b.ann("limitation_period", "high", [24, 27],
       "Same notify duty within 48 hours in one span and within 21 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [8, 26],
       "30-day termination notice period against a 12-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [8, 25],
       "Deemed-received period of 60 days is longer than the 30-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "medium", [9, 25],
       "Deemed-received period of 60 days is longer than the 45-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [27],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "high", [28],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
_b.ann("change_of_control", "low", [29],
       "Consent exception for successor assignment with no notice duty "
       "(CoC-03).")
_b.ann("governing_law", "high", [36],
       "Governing-law clause states no forum pattern at all (GL-02).")
# Hard negatives T5.
_b.hn("payment_terms", 10, "Clean payment clause: levy with timing stated.")
_b.hn("payment_terms", 30, "Delivery clause: amount and deadline are "
     "delivery conditions, not payment terms.")
_b.hn("liability_cap", 11, "Payment clause states a fee only; no cap "
     "amount or exclusion pattern.")
_b.hn("termination_rights", 8, "Either-party termination for breach with a "
     "cure period and a notice period; no TR rule fires.")
_b.hn("termination_rights", 23, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 23, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("ip_ownership", 20, "Ownership statement carries a pre-existing "
     "material pattern (retains ownership), so the ownership rule abstains.")
_b.hn("confidentiality_survival", 24, "Data-protection duty (keep personal "
     "information safe, notify within 48 hours), not a confidentiality "
     "duty, so no confidentiality-survival candidate.")
_b.hn("auto_renewal", 3, "Term clause states duration only; no renewal.")
_b.hn("limitation_period", 10, "Payment timing is not a notice deadline.")
_b.hn("limitation_period", 22, "Dispute clause states an arbitration forum, "
     "not a notice deadline.")
_b.hn("governing_law", 22, "Dispute clause states an arbitration forum; "
     "the governing-law clause states no forum.")
_b.hn("auto_renewal", 6, "Automatic renewal with a 90-day written opt-out; no AR rule fires.")
_b.hn("ip_ownership", 35, "Warranty about brand designs, not an ownership or licence provision.")
_b.hn(
    "governing_law",
    37,
    "Dispute clause states an arbitration forum; it is not the first dispute clause, so no GL "
    "candidate cites it.",
)
_b.hn("change_of_control", 38, "Group-only transfer with a notice duty; no CoC rule fires.")
_b.hn("change_of_control", 39, "Group-only transfer with a notice duty; no CoC rule fires.")
# Upstream errors (observed, rule-relevant) m3b-r2-franchise-02.
_b.ue(
    4,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    5,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    7,
    "term",
    "Gold termination clause segmented as term end-to-end, so the termination-rights and "
    "limitation-period rules that read it miss it.",
)
_b.ue(
    8,
    "term",
    "Gold termination clause segmented as term end-to-end, so the termination-rights and "
    "limitation-period rules that read it miss it.",
)
_b.ue(
    9,
    "term",
    "Gold termination clause segmented as term end-to-end, so the termination-rights and "
    "limitation-period rules that read it miss it.",
)
_b.ue(
    21,
    "dispute_resolution",
    "Gold governing-law clause segmented as dispute_resolution end-to-end, so the governing-law "
    "rules miss it.",
)
_b.ue(
    24,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
_b.ue(
    36,
    "warranties",
    "Gold governing-law clause segmented as warranties end-to-end, so the governing-law rules miss "
    "it.",
)
FRANCHISE_02 = _b.build([
    "Signed for and on behalf of Coral Sea Retail Group Pty Ltd by its director.",
    "Signed for and on behalf of Grevillea Aged Care Pty Ltd by its director.",
])

# --- T6: distribution (DOCX, numbered 1./1.1, TEST) ------------------------
# Melaleuca Foods Pty Ltd (Supplier) / Hakea Retail Pty Ltd
# (Distributor). This contract states NO governing-law clause at all:
# the TEST coverage-gap contract (m3b-governing_law-01 absence rule
# dormant, and m3b-missing_provision-01 dormant). It also carries the
# TEST ambiguous good-faith `other` clause.

_b = B(
    "m3b-r2-distribution-02", "test", "docx", "distribution", "numbered-1.1",
    "DISTRIBUTION AGREEMENT",
    "Between Melaleuca Foods Pty Ltd (the Supplier) and Hakea Retail "
    "Pty Ltd (the Distributor).",
    [
        "This agreement is made on 24 June 2030 between Melaleuca Foods "
        "Pty Ltd (the Supplier) and Hakea Retail Pty Ltd (the "
        "Distributor). The Supplier has agreed to appoint the Distributor "
        "to distribute its goods in Western Australia, on the terms set "
        "out below."
    ],
)
_b.add("definitions", H_defs("1.1", 1, "Goods",
    "the goods listed in schedule 2, in the quantities stated in that schedule"),
    number="1.1", heading_line="1. Definitions", heading="Definitions")
_b.add("confidentiality", [
    "2.1 The Supplier will keep the Distributor's sales figures secret "
    "for 6 months after this agreement ends. This duty does not apply to "
    "figures that are already public.",
], number="2.1", heading_line="2. Confidentiality", heading="Confidentiality")
_b.add("confidentiality", [
    "2.2 The Supplier will keep the Distributor's customer lists and "
    "order volumes secret, and will not share them with any person "
    "outside its own staff who need them to distribute the Goods.",
], number="2.2")
_b.add("confidentiality", [
    "2.3 The Supplier will keep the Distributor's warehouse locations secret for three years after "
    "this agreement ends. This duty does not apply to locations that are already public or that "
    "are required by law to be disclosed.",
], number="2.3")
_b.add("term", H_term("3.1", 1, "1 July 2030", "3", "30 June 2033"),
    number="3.1", heading_line="3. Term and Renewal", heading="Term and Renewal")
_b.add("renewal", [
    "3.2 At the end of the initial term, this agreement will renew "
    "automatically for further periods of one year each. The renewal will "
    "take effect without any further action by the parties.",
], number="3.2")
_b.add("renewal", [
    "3.3 This agreement will renew automatically for further periods of "
    "one year each unless the Distributor gives 20 days notice before "
    "the renewal date that it does not wish to renew.",
], number="3.3")
_b.add("termination", [
    "4.1 The Distributor may terminate this agreement at any time, and "
    "no notice period will apply.",
], number="4.1", heading_line="4. Ending the Agreement", heading="Ending the Agreement")
_b.add("termination", [
    "4.2 Either party will be entitled to end this agreement if the other "
    "party is in breach of this agreement, by giving 30 days' written "
    "notice, after giving the party in breach 14 days to remedy the breach.",
], number="4.2")
_b.add("termination", [
    "4.3 The Distributor may terminate this agreement by giving 45 days' "
    "written notice. If the Distributor terminates the agreement under "
    "this clause, the Distributor must pay for all goods delivered up to "
    "the end date.",
], number="4.3")
_b.add("payment", [
    "5.1 The Distributor will pay AUD 90,000 within 30 days of receiving "
    "a correct invoice for goods supplied under this agreement.",
], number="5.1", heading_line="5. Payment", heading="Payment")
_b.add("payment", [
    "5.2 The Distributor will pay a fee of AUD 4,500 per month for the "
    "use of the Supplier's ordering system. The fee is payable at the "
    "start of each month.",
], number="5.2")
_b.add("payment", [
    "5.3 If the Distributor is overdue in paying an amount under this "
    "agreement, the Supplier will send a reminder and the parties will "
    "meet to agree a new date for payment.",
], number="5.3")
_b.add("payment", [
    "5.4 The Distributor may deduct any amount it claims the Supplier "
    "owes it from a payment due under this agreement.",
], number="5.4")
_b.add("liability_cap", [
    "6.1 The total liability of either party will not exceed AUD 40,000. "
    "This cap does not apply to fees payable for goods already supplied.",
], number="6.1", heading_line="6. Liability", heading="Liability")
_b.add("liability_cap", [
    "6.2 The liability of a party under this agreement will be capped at "
    "a level that is just and reasonable, with no amount fixed in this "
    "agreement.",
], number="6.2")
_b.add("indemnity", [
    "7.1 The Supplier will indemnify the Distributor for any and all "
    "losses howsoever arising from the Supplier's failure to supply the Goods.",
], number="7.1", heading_line="7. Cover for Loss", heading="Cover for Loss")
_b.add("ip", [
    "8.1 All display materials created by the Supplier for the "
    "Distributor belong to the Supplier.",
], number="8.1", heading_line="8. Intellectual Property", heading="Intellectual Property")
_b.add("ip", [
    "8.2 The Supplier grants a licence to use its brand for the distribution.",
], number="8.2")
_b.add("ip", [
    "8.3 All display materials created by the Supplier for the "
    "Distributor will be owned by the Distributor.",
], number="8.3")
_b.add("force_majeure", [
    "9.1 If a flood, cyclone or port closure prevents a party from "
    "performing, that party will not be liable for the delay while the "
    "event continues, provided it notifies the other party within "
    "5 business days. If the event lasts more than 60 days, either party "
    "may end this agreement.",
], number="9.1", heading_line="9. Events Beyond Control and Data",
    heading="Events Beyond Control and Data", secondary="termination")
_b.add("data_protection", H_dataprot("9.2", 1, "the Supplier",
    "the Distributor", "72"), number="9.2")
_b.add("notices", [
    "10.1 Any notice under this agreement must be given in writing. A "
    "notice sent by post will be treated as received 60 days after posting.",
], number="10.1", heading_line="10. Notices", heading="Notices")
_b.add("notices", [
    "10.2 A notice sent by email takes effect 18 days after it is sent.",
], number="10.2")
_b.add("notices", [
    "10.3 The Distributor must notify the Supplier within 30 days of "
    "discovering a defect in the Goods.",
], number="10.3")
_b.add("assignment", [
    "11.1 Either party may assign its rights under this agreement to any "
    "person.",
], number="11.1", heading_line="11. Assignment", heading="Assignment")
_b.add("assignment", [
    "11.2 Neither party may assign this agreement without the other "
    "party's written consent, except that the Supplier may assign to a "
    "company in the same group.",
], number="11.2")
_b.add("delivery", [
    "12.1 The Supplier will deliver the Goods to the Distributor's "
    "warehouse in Perth in the quantities stated in schedule 2.",
], number="12.1", heading_line="12. Delivery", heading="Delivery",
    table=[["Quarter", "Quantity", "Price"],
           ["First quarter", "800 units", "AUD 24,000"],
           ["Second quarter", "1,000 units", "AUD 30,000"]])
_b.add("survival", H_survival("13.1", 1, "Clause 2.1"),
    number="13.1", heading_line="13. Survival and General",
    heading="Survival and General")
_b.add("entire_agreement", H_entire("13.2", 1), number="13.2")
_b.add("non_solicitation", H_nonsol("14.1", 1, "neither party",
    "the other party", "12"), number="14.1",
    heading_line="14. Staff and Severability", heading="Staff and Severability")
_b.add("other", H_goodfaith("14.2", 1), number="14.2", ambiguous=True)
_b.add("other", H_severability("14.3", 1), number="14.3")
_b.add("warranties", H_warranty("15.1", 1, "The Supplier",
    "the Goods will match the description in schedule 2"),
    number="15.1", heading_line="15. Warranties", heading="Warranties")
# Coverage gaps T6: no governing-law clause at all.
_b.gap("m3b-governing_law-01",
       "No governing-law clause is present in this contract; the "
       "absence rule is dormant and no governing-law annotation is authored.")
_b.gap("m3b-missing_provision-01",
       "missing_provision stays dormant; no missing-provision annotation "
       "is authored for the absent governing-law clause.")
_b.add("dispute_resolution", [
    "15.2 Any dispute will be referred to arbitration in Perth under the rules of the Australian "
    "Centre for International Commercial Arbitration.",
], number="15.2")
_b.add("assignment", [
    "The Supplier may transfer this agreement to a company in the same group, provided it tells "
    "the Distributor 30 days before the transfer.",
], number="15.3")
_b.add("assignment", [
    "The Distributor may transfer this agreement to a company in the same group, provided it tells "
    "the Supplier 30 days before the transfer.",
], number="15.4")
# Annotations T6.
_b.ann("confidentiality_survival", "low", [1],
       "Confidentiality duty states 6 months after the end, below the "
       "fixed 12-month threshold (CS-02).")
_b.ann("confidentiality_survival", "medium", [2, 28],
       "Confidentiality clause states no survival pattern and the "
       "survival clause lists clause 2.1 only (CS-01).")
_b.ann("confidentiality_survival", "low", [2],
       "Confidentiality clause states no exceptions pattern (CS-03).")
_b.ann("auto_renewal", "high", [5],
       "Automatic renewal with no opt-out pattern at all (AR-01).")
_b.ann("auto_renewal", "high", [6],
       "Automatic renewal with a 20-day opt-out, below the fixed 30-day "
       "threshold, and no written-notice method (AR-02 + AR-03, merged).")
_b.ann("termination_rights", "high", [7],
       "Exit right named for the Distributor only, with no notice period "
       "(TR-01 + TR-02, merged).")
_b.ann("termination_rights", "high", [9],
       "Exit right and payment consequences named for the Distributor only "
       "(TR-01 + TR-03, merged).")
_b.ann("payment_terms", "medium", [11],
       "Fee stated with no timing pattern (PT-01).")
_b.ann("payment_terms", "medium", [12],
       "Overdue payment named with no consequence pattern (PT-02).")
_b.ann("payment_terms", "low", [13],
       "Deduction stated with no limit or condition (PT-03).")
_b.ann("liability_cap", "high", [14, 16],
       "Cap clause with no reference to the indemnity, while the "
       "indemnity states no cap of its own (LC-03).")
_b.ann("liability_cap", "critical", [14, 16, 10],
       "Cap of AUD 40,000 below the AUD 90,000 fees figure, with an "
       "uncapped indemnity (LC-04).")
_b.ann("liability_cap", "medium", [15],
       "Cap clause states no cap amount and no exclusion pattern (LC-01).")
_b.ann("liability_cap", "high", [15, 16],
       "Second cap clause, also with no reference to the indemnity (LC-03).")
_b.ann("indemnity_scope", "high", [16],
       "Broad trigger (any and all losses, howsoever arising) with no "
       "limiting pattern, and one-sided beneficiary (IS-01 + IS-03, merged).")
_b.ann("indemnity_scope", "high", [16, 15],
       "Indemnity states no cap and no link to the last cap clause (IS-02).")
_b.ann("ip_ownership", "medium", [17],
       "Created-work ownership with no pre-existing-material pattern (IP-01).")
_b.ann("ip_ownership", "medium", [18],
       "Licence grant with no scope pattern (IP-02).")
_b.ann("ip_ownership", "medium", [19],
       "Second created-work ownership statement for the same work (IP-01).")
_b.ann("ip_ownership", "high", [17, 19],
       "Same work (display materials) assigned to two different parties "
       "(IP-03).")
_b.ann("limitation_period", "high", [21, 24],
       "Same notify duty within 72 hours in one span and within 30 days "
       "in another (LP-01).")
_b.ann("limitation_period", "high", [8, 23],
       "30-day termination notice period against an 18-day effective "
       "period (LP-01).")
_b.ann("limitation_period", "medium", [8, 22],
       "Deemed-received period of 60 days is longer than the 30-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "medium", [9, 22],
       "Deemed-received period of 60 days is longer than the 45-day "
       "termination notice period (LP-02).")
_b.ann("limitation_period", "low", [24],
       "Notices clause states no address or method (LP-03).")
_b.ann("change_of_control", "high", [25],
       "Assignment with no restriction and no change-of-control pattern "
       "(CoC-01).")
_b.ann("change_of_control", "low", [26],
       "Consent exception for group-company assignment with no notice "
       "duty (CoC-03).")
# Hard negatives T6.
_b.hn("payment_terms", 10, "Clean payment clause: timing stated.")
_b.hn("payment_terms", 27, "Delivery clause: quantities and prices are "
     "delivery conditions, not payment terms.")
_b.hn("liability_cap", 11, "Payment clause states a fee only; no cap "
     "amount or exclusion pattern.")
_b.hn("termination_rights", 8, "Either-party termination for breach with a "
     "cure period and a notice period; no TR rule fires.")
_b.hn("termination_rights", 20, "Ending right sits inside a force-majeure "
     "span; the termination rules do not read force-majeure spans.")
_b.hn("indemnity_scope", 20, "Force-majeure span states no liability for "
     "delay but no party covers the other's loss.")
_b.hn("confidentiality_survival", 21, "Data-protection duty (keep personal "
     "information safe, notify within 72 hours), not a confidentiality "
     "duty, so no confidentiality-survival candidate.")
_b.hn("auto_renewal", 4, "Term clause states duration only; no renewal.")
_b.hn("limitation_period", 10, "Payment timing is not a notice deadline.")
_b.hn("limitation_period", 27, "Delivery clause states quantities and "
     "prices, not a notice deadline.")
_b.hn("ip_ownership", 33, "Warranty of quality, not an ownership or licence "
     "provision.")
_b.hn(
    "confidentiality_survival",
    3,
    "Confidentiality duty survives three years with exceptions stated.",
)
_b.hn(
    "governing_law",
    34,
    "Dispute clause states an arbitration forum; the contract states no governing law.",
)
_b.hn("change_of_control", 35, "Group-only transfer with a notice duty; no CoC rule fires.")
_b.hn("change_of_control", 36, "Group-only transfer with a notice duty; no CoC rule fires.")
# Upstream errors (observed, rule-relevant) m3b-r2-distribution-02.
_b.ue(
    5,
    "term",
    "Gold renewal clause segmented as term end-to-end, so the auto-renewal rules miss it.",
)
_b.ue(
    21,
    "force_majeure",
    "Gold data-protection clause segmented as force_majeure end-to-end, so the limitation-period "
    "rules miss its notify deadline.",
)
DISTRIBUTION_02 = _b.build([
    "Signed for and on behalf of Melaleuca Foods Pty Ltd by its director.",
    "Signed for and on behalf of Hakea Retail Pty Ltd by its director.",
])

# R2-MORE-1


CONTRACTS = [
    NDA_01,
    SERVICE_01,
    SUPPLY_01,
    SAAS_01,
    FRANCHISE_01,
    DISTRIBUTION_01,
    NDA_02,
    SERVICE_02,
    SUPPLY_02,
    SAAS_02,
    FRANCHISE_02,
    DISTRIBUTION_02,
]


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
    """Anti-copy guard: no M3-B voice may leak into this corpus.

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
            "forbidden tokens found (earlier voice leaked into R2):\n" + "\n".join(hits)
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
        # Record the real m2c-rules-1 segmentation per clause
        # (observational only — expected offsets never depend on it).
        segmented = segment_document(result.pages, classifier_version="m2c-rules-1")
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
                    f"{contract_id}: upstream error claimed for clause "
                    f"{entry['id']} ({gold_label}) but the segmenter "
                    f"labelled it {actual!r} — no error observed."
                )
            if actual != ue["segmented_label"]:
                raise SystemExit(
                    f"{contract_id}: upstream error for clause "
                    f"{entry['id']}: segmenter labelled it {actual!r}, "
                    f"author predicted {ue['segmented_label']!r} — update "
                    "the prediction, never invent the error."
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

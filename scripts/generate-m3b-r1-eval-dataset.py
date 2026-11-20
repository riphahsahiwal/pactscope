#!/usr/bin/env python3
"""Generate the M3-B-R1 risk evaluation dataset (``m3b-r1-eval-1``).

Synthetic-only, deterministic, no external data. This is a SIXTH
authoring voice, separate from ``m2a-eval-1``, ``m2b-eval-1``,
``m2c-eval-1``, ``m2d-eval-1`` and ``m3b-eval-1``: fresh invented
New Zealand parties (New Zealand companies and people), amounts in
NZD, dates in 2029, New Zealand governing law, and fresh clause
bodies written in a different drafter's voice — plain business
English: the operative verb is "must", sentences are short, defined
terms are few (parties go by role: the Customer, the Supplier),
cross-references read "clause 4.2" / "schedule 2" in lowercase, and
schedules are few. Numbering is ``1.`` / ``1.1`` with ``1.1(a)``
sub-clauses in most contracts, and unnumbered descriptive headings
in two contracts; section orderings and sub-clause depths differ
per contract. No text is copied from any M2/M3-B generator or
corpus, and no earlier corpus's failing clause is copied verbatim —
the failing SHAPES recur (they are the point of the fix round) but
every clause is written fresh, with different parties, numbers,
amounts and wording.

Contract types: the three taxonomy types (NDA, service agreement,
supply agreement) plus SaaS subscription, franchise and distribution
— two contracts of each type, one in DEV and one in TEST.

Authoring method (same as M2-A/M2-B/M2-C/M2-D/M3-B, non-negotiable):
each expected clause is authored EXPLICITLY as its own record
(number, heading line, label, body, optional table). Gold risk
annotations are authored by the dataset author (a human following
the annotation discipline of ``docs/m2/02`` §3: read the whole
provision, decide by operative effect, record the rival) AND the
written triggers of ``docs/m3/07`` §2 (the risk design) — they are
NEVER produced by running the risk rules. Where a design trigger
is ambiguous, the annotation follows the design's letter and the
case is recorded in ``docs/m3/15``. This generator does not import
or run any risk-rule code; it does not even know the rule module
exists. The generator DOES run the real M1 extraction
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

Output: ``backend/tests/fixtures/m3b-r1-eval/`` — one file per
contract plus ``manifest.json`` (SHA-256, page counts,
document-text SHA-256, expected clauses with offsets, gold risk
annotations, hard negatives, coverage gaps, upstream-error cases).
Generated files are committed, never hand-edited; fix this script
and regenerate.

Splits (contract-level only, AGENTS.md rule 12): DEV contracts
are for rule development (the M3-B-R1 fix round works against DEV
only); TEST contracts are the final untouched evaluation material.
Each split holds 6 contracts.

Usage: ``backend/.venv/bin/python scripts/generate-m3b-r1-eval-dataset.py``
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
OUT = BACKEND / "tests" / "fixtures" / "m3b-r1-eval"

sys.path.insert(0, str(BACKEND))

DATASET_VERSION = "m3b-r1-eval-1"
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
FORBIDDEN_TOKENS = ("SGD", "Singapore", "Pte. Ltd.", "Merlion", "Raffles")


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
                    "m3b-r1-eval-1 dataset generator (human-authored synthetic gold)"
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
# DEV contracts
# ---------------------------------------------------------------------------

# --- D1: NDA (PDF, numbered 1./1.1, DEV) -----------------------------------
# Aoraki Analytics Ltd (Disclosing Party) / Canterbury Consulting Ltd
# (Receiving Party). Carries the DEV PDF heading-strip auto-renewal
# shape (renewal phrase on the clause's first line), a "within"-less
# deadline pair (30 vs 14 days) and an hour-denominated pair
# (72 vs 48 hours).

NDA_01 = {
    "id": "m3b-r1-nda-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "nda",
    "numbering_scheme": "numbered-1.1",
    "title": "NON-DISCLOSURE AGREEMENT",
    "parties": (
        "Between Aoraki Analytics Limited (the Disclosing Party) and "
        "Canterbury Consulting Limited (the Receiving Party)."
    ),
    "preamble": [
        (
            "This agreement is made on 15 January 2029 between the "
            "Disclosing Party and the Receiving Party. The Disclosing "
            "Party has agreed to share some business information with "
            "the Receiving Party so the Receiving Party can assess a "
            "proposed analytics project, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Confidential Information" means all business '
                    "information the Disclosing Party gives the Receiving "
                    "Party under this agreement, including price lists, "
                    "client lists, sales plans, product designs and "
                    "software tools, in any form, but not information "
                    "that is already public."
                ),
            ],
            number="1.1",
            heading_line="1. Definitions",
            heading="Definitions",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.1 The Receiving Party must keep the Confidential "
                    "Information secret, must not share it with anyone "
                    "outside its own staff who need it for the assessment, "
                    "and must return all papers and files holding it when "
                    "this agreement ends."
                ),
            ],
            number="2.1",
            heading_line="2. Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.2 The Receiving Party must keep the Disclosing "
                    "Party's customer names, email addresses and phone "
                    "numbers confidential, must not share that information "
                    "with any third party, and must notify the Disclosing "
                    "Party within 72 hours after finding any unauthorised "
                    "sharing of that information. This duty runs for six "
                    "months after this agreement ends."
                ),
            ],
            number="2.2",
            secondary="data_protection",
            notes=(
                "Primary is confidentiality by operative effect (a secrecy "
                "duty over a customer list); data_protection is the rival "
                "because the list is personal data about people "
                "(design §1.5 G-04, boundary B-02)."
            ),
        ),
        clause(
            "term",
            [
                (
                    "3.1 This agreement starts on 15 January 2029 and runs "
                    "for two years, ending on 14 January 2031."
                ),
            ],
            number="3.1",
            heading_line="3. Term",
            heading="Term",
        ),
        clause(
            "renewal",
            [
                (
                    "3.2 When the first two-year term ends, this agreement "
                    "renews automatically for further terms of one year "
                    "each unless either party gives written notice that it "
                    "does not want to renew."
                ),
            ],
            number="3.2",
            notes=(
                "Automatic renewal with no opt-out period stated at all. "
                "The renewal phrase sits on the clause's first line, so "
                "the segmenter's PDF heading takes it (heading-strip "
                "shape, PDF variant)."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "3.3 The parties may agree in writing to extend this "
                    "agreement for a further period on terms they agree at "
                    "the time. No extension takes effect unless both "
                    "parties have signed a written extension."
                ),
            ],
            number="3.3",
            notes="Renewal by agreement only; not automatic.",
        ),
        clause(
            "termination",
            [
                (
                    "4.1 The Disclosing Party may end this agreement at "
                    "any time by giving 30 days' written notice to the "
                    "Receiving Party. If the Disclosing Party ends this "
                    "agreement under this clause 4.1, the Receiving Party "
                    "must return all Confidential Information within 7 "
                    "days after the end date."
                ),
            ],
            number="4.1",
            heading_line="4. Termination",
            heading="Termination",
        ),
        clause(
            "payment",
            [
                (
                    "5.1 The Disclosing Party must pay the Receiving Party "
                    "a fee of NZD 5,000 for the assessment work described "
                    "in schedule 1. The fee must be paid by bank transfer "
                    "to the Receiving Party's account in New Zealand. The "
                    "total fees payable under this agreement must not "
                    "exceed NZD 10,000."
                ),
            ],
            number="5.1",
            heading_line="5. Fees",
            heading="Fees",
        ),
        clause(
            "liability_cap",
            [
                (
                    "6.1 Neither party is liable for any loss under this "
                    "agreement, and neither party is liable for any loss "
                    "of profits or indirect losses."
                ),
            ],
            number="6.1",
            heading_line="6. Limit on liability",
            heading="Limit on liability",
            notes="States exclusions of loss but no cap amount and no carve-out.",
        ),
        clause(
            "indemnity",
            [
                (
                    "7.1 The Receiving Party must indemnify the Disclosing "
                    "Party against any and all losses, costs and legal "
                    "fees, howsoever arising, whether direct or indirect, "
                    "arising from the Receiving Party's use of the "
                    "Confidential Information."
                ),
            ],
            number="7.1",
            heading_line="7. Indemnity",
            heading="Indemnity",
        ),
        clause(
            "ip",
            [
                (
                    "8.1 All reports, analysis and other material the "
                    "Receiving Party creates for the Disclosing Party "
                    "under this agreement belongs to the Disclosing Party "
                    "as soon as it is created."
                ),
            ],
            number="8.1",
            heading_line="8. Intellectual property",
            heading="Intellectual property",
        ),
        clause(
            "governing_law",
            [
                ("9.1 This agreement is governed by the laws of New Zealand."),
            ],
            number="9.1",
            heading_line="9. Governing law",
            heading="Governing law",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.2 If a dispute arises, the parties must first try "
                    "to settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Auckland under the "
                    "rules of the New Zealand Dispute Resolution Centre."
                ),
            ],
            number="9.2",
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 Either party may assign its rights and duties "
                    "under this agreement to any other person, and may do "
                    "so without the consent of the other party."
                ),
            ],
            number="10.1",
            heading_line="10. Assignment",
            heading="Assignment",
        ),
        clause(
            "force_majeure",
            [
                (
                    "11.1 If a flood, fire, epidemic or government order "
                    "stops a party from performing, that party is not "
                    "liable for the delay while the event goes on, as long "
                    "as it tells the other party within 5 working days. If "
                    "the event lasts more than 60 days, either party may "
                    "end this agreement."
                ),
            ],
            number="11.1",
            heading_line="11. Events outside a party's control",
            heading="Events outside a party's control",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 Any notice to end this agreement must be given "
                    "in writing and takes effect 14 days after it is sent. "
                    "A notice must state the reason for ending the "
                    "agreement."
                ),
            ],
            number="12.1",
            heading_line="12. Notices",
            heading="Notices",
        ),
        clause(
            "notices",
            [
                (
                    "12.2 Any notice about a delivery must be sent to "
                    "the Disclosing Party's Queenstown office by email."
                ),
            ],
            number="12.2",
            notes="Notices clause states an address (Queenstown office) and a method (email).",
        ),
        clause(
            "data_protection",
            [
                (
                    "13.1 The Receiving Party must use the Disclosing "
                    "Party's staff contact details only as the Disclosing "
                    "Party instructs, must keep them secure, and must "
                    "notify the Disclosing Party within 48 hours after "
                    "finding a personal data breach."
                ),
            ],
            number="13.1",
            heading_line="13. Personal data",
            heading="Personal data",
        ),
        clause(
            "other",
            [
                (
                    "14.1 Each party bears its own costs of negotiating "
                    "and signing this agreement."
                ),
            ],
            number="14.1",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
    ],
    "risk_annotations": [
        {
            "category": "confidentiality_survival",
            "clauses": [1],
            "severity": "medium",
            "note": (
                "Confidentiality clause states no survival or duration "
                "pattern and no survival clause lists it (m3b-"
                "confidentiality_survival-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [2],
            "severity": "low",
            "note": (
                "Confidentiality duty runs for six months only, below "
                "the one-year threshold (m3b-confidentiality_survival-02); "
                "the customer list is also personal data, so "
                "data_protection is the rival (G-04 / B-02)."
            ),
            "rival": "data_protection",
        },
        {
            "category": "auto_renewal",
            "clauses": [4],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all (m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [6],
            "severity": "high",
            "note": (
                "Only the Disclosing Party may end the agreement; no exit "
                "right for the Receiving Party is stated (m3b-"
                "termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [7],
            "severity": "medium",
            "note": (
                "Fee of NZD 5,000 stated with no timing pattern (m3b-payment_terms-01)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [8],
            "severity": "medium",
            "note": (
                "Cap clause states no cap amount and no exclusion pattern (m3b-liability_cap-01)."
            ),
            "rival": "indemnity",
        },
        {
            "category": "liability_cap",
            "clauses": [8, 9],
            "severity": "high",
            "note": (
                "Uncapped indemnity with no cap pattern of its own and no "
                "cross-reference to the indemnity in the cap clause (m3b-"
                "liability_cap-03)."
            ),
            "rival": "indemnity_scope",
        },
        {
            "category": "indemnity_scope",
            "clauses": [9],
            "severity": "high",
            "note": (
                "Broad trigger ('any and all losses, howsoever arising') "
                "with no limiting pattern (m3b-indemnity_scope-01). The "
                "indemnity is also one-sided as written: the Disclosing "
                "Party is the only indemnified party and no reciprocal "
                "indemnity clause exists in this version (m3b-"
                "indemnity_scope-03)."
            ),
            "rival": "liability_cap",
        },
        {
            "category": "indemnity_scope",
            "clauses": [9, 8],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to a "
                "liability cap clause (m3b-indemnity_scope-02). Same clause "
                "set as the liability_cap-03 annotation, different category."
            ),
            "rival": "liability_cap",
        },
        {
            "category": "ip_ownership",
            "clauses": [10],
            "severity": "medium",
            "note": (
                "Ownership of created material stated with no pattern for "
                "pre-existing material (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [11],
            "severity": "low",
            "note": (
                "Governing law stated with no forum or jurisdiction pattern (m3b-governing_law-02)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [13],
            "severity": "high",
            "note": (
                "Assignment with no restriction pattern and no "
                "change-of-control pattern (m3b-change_of_control-01)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [6, 15],
            "severity": "high",
            "note": (
                "Ending notice stated as 30 days in clause 4.1 and as "
                "14 days in clause 12.1 for the same duty (m3b-"
                "limitation_period-01; 'within'-less pair)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [2, 17],
            "severity": "high",
            "note": (
                "Breach notification stated as 72 hours in clause 2.2 "
                "and as 48 hours in clause 13.1 for the same duty (m3b-"
                "limitation_period-01; hour-denominated pair)."
            ),
            "rival": "confidentiality_survival",
        },
        {
            "category": "limitation_period",
            "clauses": [15],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 0,
            "category": "ip_ownership",
            "note": (
                "A definition of Confidential Information that mentions "
                "product designs is definitions, not IP ownership (02 "
                "§2.11 exclusion); no IP-ownership candidate arises from "
                "it."
            ),
        },
        {
            "clause": 3,
            "category": "termination_rights",
            "note": (
                "Term clause: the agreement ends on its own after two "
                "years; no early ending by choice, so no termination "
                "candidate."
            ),
        },
        {
            "clause": 3,
            "category": "auto_renewal",
            "note": (
                "Term clause states duration only; no renewal language at "
                "all, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 5,
            "category": "auto_renewal",
            "note": (
                "Renewal by agreement only ('may agree in writing'); not "
                "automatic, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 7,
            "category": "liability_cap",
            "note": (
                "A total-fee cap (NZD 10,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 12,
            "category": "governing_law",
            "note": (
                "Dispute clause names arbitration in Auckland; the "
                "governing-law clause states no forum, so no forum "
                "mismatch can arise from this clause."
            ),
        },
        {
            "clause": 14,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
        {
            "clause": 16,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (Queenstown office) and "
                "a method (email), so no limitation-period candidate."
            ),
        },
        {
            "clause": 17,
            "category": "confidentiality_survival",
            "note": (
                "Personal-data handling (breach notification, use only as "
                "instructed) is data_protection, not confidentiality "
                "survival (G-04); no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 18,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Aoraki Analytics Limited: ____________________  Date: __________",
        "Signed for Canterbury Consulting Limited: ____________________  Date: __________",
    ],
}


# --- D2: service agreement (DOCX, flowing text, 1.1(a) sub-clauses, DEV) ---
# Waikato Freight Ltd (Customer) / Hamilton Workshop Services Ltd
# (Service Provider). Carries the DEV renewal-as-term upstream error
# (clause 2.1(a), term-heavy wording, "notice of non-renewal"), the
# "days'" shape (clean renewal), the CoC-02 positive (clause 8.2,
# evidence pair (8.2, 3.2)), and the NZD + bare-USD two-currency pair.

SERVICE_01 = {
    "id": "m3b-r1-service-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "service",
    "numbering_scheme": "numbered-1.1a",
    "title": "SERVICE AGREEMENT",
    "parties": (
        "Between Waikato Freight Limited (the Customer) and Hamilton "
        "Workshop Services Limited (the Service Provider)."
    ),
    "preamble": [
        (
            "This agreement is made on 8 February 2029 between the "
            "Customer and the Service Provider. The Customer has asked "
            "the Service Provider to look after its fleet of warehouse "
            "vehicles, and the Service Provider has agreed to provide "
            "those maintenance services on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Services" means the planned maintenance, repair '
                    "and checking of the Customer's warehouse vehicles as "
                    'described in schedule 1. "Deliverables" means the '
                    "maintenance reports and checking certificates made "
                    "under this agreement."
                ),
            ],
            number="1.1",
            heading_line="1. Definitions",
            heading="Definitions",
        ),
        clause(
            "term",
            [
                ("2.1 The term of this agreement is three years from 1 March 2029."),
            ],
            number="2.1",
            heading_line="2. Term and renewal",
            heading="Term and renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "2.1(a) The term of this agreement is three years from "
                    "1 March 2029. When the term ends, this agreement "
                    "renews automatically for further periods of one year "
                    "each unless either party gives the other party "
                    "written notice of non-renewal at least 14 days before "
                    "the end of the term."
                ),
            ],
            number="2.1(a)",
            secondary="term",
            notes=(
                "Gold label is renewal by operative effect (the operative "
                "content is the automatic extension); the heading says "
                "'Term and renewal' and the body leads with duration, so "
                "term is the rival (02 §3.4 heading/body mismatch, F-01). "
                "The segmenter is expected to label this span term."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "2.1(b) The cover for each vehicle renews automatically "
                    "for further periods of 12 months each, unless either "
                    "party gives at least 60 days' written notice before "
                    "the renewal date that it does not want to renew."
                ),
            ],
            number="2.1(b)",
            notes="Clean automatic renewal: 60-day written opt-out ('days'' shape).",
        ),
        clause(
            "termination",
            [
                (
                    "3.1 Either party has the right to terminate this "
                    "agreement at any time by giving the other party 30 "
                    "days written notice before the end date. If the "
                    "Customer terminates this agreement under this clause "
                    "3.1, it must pay for all work done up to the end date."
                ),
            ],
            number="3.1",
            heading_line="3. Ending the agreement",
            heading="Ending the agreement",
            notes=(
                "Clean two-sided ending with notice. Worded 'has the right "
                "to terminate' (an exit-right phrase for the termination "
                "rules) rather than 'may end', so it does not block the "
                "change-of-control rule in clause 8.2 (docs/m3/15 §5)."
            ),
        ),
        clause(
            "termination",
            [
                (
                    "3.2 If either party fails to carry out an important "
                    "duty under this agreement, the other party has the "
                    "right to terminate this agreement at once by giving "
                    "written notice, and no time to fix the failure applies."
                ),
            ],
            number="3.2",
            notes="Ending for breach with no cure period.",
        ),
        clause(
            "payment",
            [
                (
                    "4.1 The Customer must pay the Service Provider a "
                    "monthly fee of NZD 18,000 for the services. The fee "
                    "must be paid within 14 days after the invoice date. "
                    "If payment is more than 14 days late, the Service "
                    "Provider may charge interest of 1% per month on the "
                    "unpaid amount. The total amount payable in any month "
                    "must not exceed NZD 20,000."
                ),
            ],
            number="4.1",
            heading_line="4. Payment",
            heading="Payment",
        ),
        clause(
            "payment",
            [
                (
                    "4.2 The Customer must pay the Service Provider back "
                    "for spare parts and materials used in the services. "
                    "Those costs are billed in USD and the Customer must "
                    "pay each such bill in full. The Service Provider may "
                    "set off any amount it owes the Customer against any "
                    "amount the Customer owes it, with no limit."
                ),
            ],
            number="4.2",
            notes=(
                "Costs billed in USD (bare currency, no USD figure) while "
                "fees are in NZD, with no conversion pattern; set-off "
                "with no stated limit."
            ),
        ),
        clause(
            "liability_cap",
            [
                (
                    "5.1 Neither party's total liability under this "
                    "agreement is more than NZD 200,000. This cap does not "
                    "apply to amounts payable for the services or to loss "
                    "caused by wilful misconduct. The cap in this clause "
                    "5.1 applies to the indemnity in clause 5.2."
                ),
            ],
            number="5.1",
            heading_line="5. Limit on liability",
            heading="Limit on liability",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.2 The Service Provider must indemnify the Customer "
                    "against losses from a third-party claim that the "
                    "services infringe that party's rights, as long as the "
                    "Customer tells the Service Provider promptly and lets "
                    "the Service Provider run the defence. The indemnity "
                    "in this clause 5.2 is limited to NZD 200,000 under "
                    "clause 5.1."
                ),
            ],
            number="5.2",
            notes="Capped indemnity with a cross-reference to the cap clause.",
        ),
        clause(
            "ip",
            [
                (
                    "6.1 The Service Provider grants the Customer a licence "
                    "to use the maintenance reports and checking "
                    "certificates made under this agreement."
                ),
            ],
            number="6.1",
            heading_line="6. Intellectual property",
            heading="Intellectual property",
        ),
        clause(
            "governing_law",
            [
                (
                    "7.1 This agreement is governed by the laws of New "
                    "Zealand. The courts of Auckland have exclusive "
                    "jurisdiction over any dispute under this agreement."
                ),
            ],
            number="7.1",
            heading_line="7. Governing law",
            heading="Governing law",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "7.2 If a dispute arises, the parties must first try "
                    "to settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Sydney under the rules "
                    "of the Australian Centre for International Commercial "
                    "Arbitration."
                ),
            ],
            number="7.2",
        ),
        clause(
            "assignment",
            [
                (
                    "8.1 Neither party may assign its rights or duties "
                    "under this agreement to any other person without the "
                    "other party's written consent."
                ),
            ],
            number="8.1",
            heading_line="8. Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "8.2 If the Customer's ownership changes, the Service "
                    "Provider must be told at once, but the Service "
                    "Provider has no right to end this agreement because "
                    "of the change."
                ),
            ],
            number="8.2",
            notes=(
                "Change of control with no exit right for the other party. "
                "Per the design's letter for m3b-change_of_control-02, "
                "no termination clause in this agreement states 'may end' "
                "or 'may terminate' (both are worded 'has the right to "
                "terminate'), so no exit right is found in a termination "
                "clause of the same version. Evidence pair is (8.2, 3.2) "
                "— the last non-excluded termination clause the rule "
                "checks (docs/m3/15 §5)."
            ),
        ),
        clause(
            "confidentiality",
            [
                (
                    "9.1 Each party must keep the other party's price "
                    "lists and customer names confidential, must not share "
                    "them with anyone outside its own staff who need them "
                    "for this agreement, and must keep doing so for three "
                    "years after this agreement ends. This duty does not "
                    "apply to information that is already public or that "
                    "must be shared by law."
                ),
            ],
            number="9.1",
            heading_line="9. Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "notices",
            [
                (
                    "10.1 Any notice under this agreement must be in "
                    "writing and sent to the address in schedule 2, by "
                    "post or email. A notice sent by email counts as "
                    "received on the next working day after sending."
                ),
            ],
            number="10.1",
            heading_line="10. Notices",
            heading="Notices",
        ),
        clause(
            "notices",
            [
                (
                    "10.2 Any notice about a delivery must be sent to "
                    "the Customer's Hamilton office by email."
                ),
            ],
            number="10.2",
            notes="Notices clause states an address (Hamilton office) and a method (email).",
        ),
    ],
    "risk_annotations": [
        {
            "category": "auto_renewal",
            "clauses": [2],
            "severity": "high",
            "note": (
                "Automatic extension with a 14-day opt-out window, below "
                "the 30-day threshold (m3b-auto_renewal-02), worded as a "
                "'notice of non-renewal'. The span is worded term-heavy, "
                "so the segmenter is expected to label it term and the "
                "auto-renewal rules will miss it end-to-end (upstream error)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "termination_rights",
            "clauses": [5],
            "severity": "medium",
            "note": (
                "Ending for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [7],
            "severity": "low",
            "note": (
                "Set-off with no stated limit or condition pattern (m3b-payment_terms-03)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [6, 7],
            "severity": "medium",
            "note": (
                "Fees in NZD and costs billed in USD (bare currency, no "
                "USD figure) with no currency-conversion pattern in "
                "either span (m3b-payment_terms-04)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [10],
            "severity": "medium",
            "note": (
                "Licence grant with no scope pattern: no stated purpose, "
                "duration, or limitation phrase (m3b-ip_ownership-02)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [11, 12],
            "severity": "high",
            "note": (
                "Governing-law clause names the courts of Auckland while "
                "the dispute clause names arbitration in Sydney (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [14, 5],
            "severity": "medium",
            "note": (
                "Change of control with no exit right for the other party: "
                "clause 8.2 states the Service Provider has no right to "
                "end the agreement because of the change, and no "
                "termination clause in this agreement states 'may end' or "
                "'may terminate' (both are worded 'has the right to "
                "terminate'). Evidence pair is (8.2, 3.2) — the last "
                "non-excluded termination clause (m3b-"
                "change_of_control-02)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [9],
            "severity": "medium",
            "note": (
                "One-sided indemnity (the Service Provider covers the "
                "Customer) with no reciprocal indemnity in the opposite "
                "direction (m3b-indemnity_scope-03). The cap and "
                "conditions on the clause do not change the one-sided "
                "beneficiary pattern, which is the design's letter."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 1,
            "category": "auto_renewal",
            "note": (
                "Term clause states duration only; no renewal language at "
                "all, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 3,
            "category": "auto_renewal",
            "note": (
                "Clean automatic renewal: 60 days' written notice "
                "opt-out, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 4,
            "category": "termination_rights",
            "note": (
                "Ending clause naming both parties' exit rights, with "
                "30 days' written notice and payment for work done, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 6,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (NZD 20,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 8,
            "category": "liability_cap",
            "note": (
                "Cap with a stated amount (NZD 200,000), stated carve-outs "
                "and a cross-reference to the indemnity, so no liability-cap "
                "candidate."
            ),
        },
        {
            "clause": 13,
            "category": "change_of_control",
            "note": (
                "Assignment needs the other party's written consent "
                "(restriction stated adjacently), so no change-of-control "
                "candidate."
            ),
        },
        {
            "clause": 15,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty runs for three years with stated "
                "exceptions (already public, required by law), so no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 16,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (schedule 2) and a "
                "method (post or email), so no limitation-period candidate."
            ),
        },
        {
            "clause": 17,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (Hamilton office) and a "
                "method (email), so no limitation-period candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [
        {
            "clause": 2,
            "segmented_label": "term",
            "note": (
                "Gold renewal (clause 2.1(a)) worded term-heavy: the "
                "segmenter is expected to label it term, so the "
                "auto-renewal rules miss it end-to-end."
            ),
        }
    ],
    "trailer": [
        "Signed for Waikato Freight Limited: ____________________  Date: __________",
        "Signed for Hamilton Workshop Services Limited: ____________________  Date: __________",
    ],
}


# --- D3: supply agreement (PDF, numbered 1./1.1, DEV) ----------------------
# Otago Foods Ltd (Customer) / Southland Produce Ltd (Supplier).
# Carries the DEV delivery-as-payment upstream error (clause 2.1),
# the critical cap + indemnity + fees triple (LC-04, NZD), the
# "levy" fee shape, a two-clause IP conflict, and a 30 vs 7 day
# claim-deadline pair.

SUPPLY_01 = {
    "id": "m3b-r1-supply-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "supply",
    "numbering_scheme": "numbered-1.1",
    "title": "SUPPLY AGREEMENT",
    "parties": (
        "Between Otago Foods Limited (the Customer) and Southland "
        "Produce Limited (the Supplier)."
    ),
    "preamble": [
        (
            "This agreement is made on 20 March 2029 between the "
            "Customer and the Supplier. The Customer has asked the "
            "Supplier to supply fresh produce to its Dunedin warehouse, "
            "and the Supplier has agreed to do so on the terms set out "
            "below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Produce" means the fresh fruit and vegetables '
                    'listed in schedule 1. "Delivery Date" means a date '
                    "in schedule 1 on which the Supplier must deliver the "
                    "produce."
                ),
            ],
            number="1.1",
            heading_line="1. Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Supplier must deliver the produce to the "
                    "Customer's warehouse in Dunedin by the dates in "
                    "schedule 1. The price for the produce is NZD 28,000, "
                    "payable in full on delivery."
                ),
            ],
            number="2.1",
            heading_line="2. Delivery and payment",
            heading="Delivery and payment",
            table=[
                ["Milestone", "Date", "Amount"],
                ["First delivery", "15 April 2029", "NZD 14,000"],
                ["Second delivery", "15 July 2029", "NZD 14,000"],
            ],
            secondary="payment",
            notes=(
                "Gold label is delivery by operative effect (the operative "
                "content is the delivery duty); the heading says 'Delivery "
                "and payment' and the body states a price payable on "
                "delivery, so payment is the rival. The segmenter is "
                "expected to label this span payment."
            ),
        ),
        clause(
            "payment",
            [
                (
                    "2.2 The annual fee for the produce is NZD 240,000, "
                    "paid in monthly instalments of NZD 20,000."
                ),
            ],
            number="2.2",
            notes="Annual fee with no timing pattern.",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Customer must pay a marketing levy of NZD "
                    "3,000 each quarter for joint advertising. The levy is "
                    "due when the Supplier sends an invoice for it."
                ),
            ],
            number="3.1",
            heading_line="3. Marketing levy",
            heading="Marketing levy",
            notes="Fee word is 'levy'; no timing pattern.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.1 The Supplier's total liability under this "
                    "agreement must not be more than NZD 50,000."
                ),
            ],
            number="4.1",
            heading_line="4. Limit on liability",
            heading="Limit on liability",
            span_page_break=True,
        ),
        clause(
            "indemnity",
            [
                (
                    "5.1 The Supplier must indemnify the Customer against "
                    "any and all losses, howsoever arising, from any claim "
                    "about the produce."
                ),
            ],
            number="5.1",
            heading_line="5. Indemnity",
            heading="Indemnity",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.2 The Customer must indemnify the Supplier against "
                    "losses from a third-party claim that the Customer's "
                    "use of the produce infringes that party's rights, up "
                    "to NZD 50,000 under clause 4.1, as long as the "
                    "Supplier tells the Customer promptly and lets the "
                    "Customer run the defence."
                ),
            ],
            number="5.2",
            notes=(
                "Capped indemnity for the same beneficiary as clause 5.1 "
                "(the Customer is the indemnified party in both), so no "
                "reciprocal indemnity exists."
            ),
        ),
        clause(
            "ip",
            [
                (
                    "6.1 All packing designs made under this agreement "
                    "belong to the Customer once paid for. The Supplier "
                    "keeps ownership of its earlier templates and gives "
                    "the Customer a licence to use them for the Customer's "
                    "own business."
                ),
            ],
            number="6.1",
            heading_line="6. Intellectual property",
            heading="Intellectual property",
            notes="Ownership split by subject matter: created work to the Customer, earlier templates kept by the Supplier.",
        ),
        clause(
            "ip",
            [
                (
                    "6.2 All delivery dockets made under this agreement "
                    "belong to the Supplier as soon as they are made."
                ),
            ],
            number="6.2",
        ),
        clause(
            "ip",
            [
                (
                    "6.3 All delivery dockets made under this agreement "
                    "belong to the Customer, and the Supplier has no right "
                    "in them."
                ),
            ],
            number="6.3",
            notes="Direct two-clause conflict with clause 6.2 over the same work.",
        ),
        clause(
            "termination",
            [
                (
                    "7.1 The Customer may end this agreement at any time, "
                    "with no notice needed."
                ),
            ],
            number="7.1",
            heading_line="7. Ending the agreement",
            heading="Ending the agreement",
        ),
        clause(
            "termination",
            [
                (
                    "7.2 If the Supplier fails to deliver on time, the "
                    "Customer may end this agreement by giving 7 days' "
                    "written notice."
                ),
            ],
            number="7.2",
        ),
        clause(
            "assignment",
            [
                (
                    "8.1 Neither party may assign its rights under this "
                    "agreement without the other party's written consent, "
                    "except that the Customer may assign its rights to a "
                    "company in the same group, and need not tell the "
                    "Supplier."
                ),
            ],
            number="8.1",
            heading_line="8. Assignment",
            heading="Assignment",
        ),
        clause(
            "governing_law",
            [
                (
                    "9.1 This agreement is governed by the laws of New "
                    "Zealand. The courts of Wellington have exclusive "
                    "jurisdiction over any dispute under this agreement."
                ),
            ],
            number="9.1",
            heading_line="9. Governing law",
            heading="Governing law",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "10.1 If a dispute arises, the parties must first try "
                    "to settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Melbourne."
                ),
            ],
            number="10.1",
            heading_line="10. Disputes",
            heading="Disputes",
        ),
        clause(
            "notices",
            [
                (
                    "11.1 Any notice under this agreement must be in "
                    "writing and sent by post to the address in schedule "
                    "2. A notice sent by post counts as received 30 days "
                    "after posting."
                ),
            ],
            number="11.1",
            heading_line="11. Notices",
            heading="Notices",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 The Customer must raise any claim about the "
                    "produce within 30 days after delivery."
                ),
            ],
            number="12.1",
            heading_line="12. Claims",
            heading="Claims",
        ),
        clause(
            "notices",
            [
                (
                    "12.2 The Customer must raise any claim about the "
                    "produce within 7 days after delivery."
                ),
            ],
            number="12.2",
            notes="Same claim duty as clause 12.1 with a different number.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "13.1 Each party must keep the other party's price "
                    "lists confidential and must keep doing so for two "
                    "years after this agreement ends. This duty does not "
                    "apply to information that is already public."
                ),
            ],
            number="13.1",
            heading_line="13. Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "force_majeure",
            [
                (
                    "14.1 If a flood, fire or government order stops a "
                    "party from performing, that party is not liable for "
                    "the delay while the event goes on. If the event lasts "
                    "more than 60 days, either party may end this "
                    "agreement."
                ),
            ],
            number="14.1",
            heading_line="14. Events outside a party's control",
            heading="Events outside a party's control",
        ),
        clause(
            "payment",
            [
                (
                    "15.1 If the Customer asks for extra work, the Supplier "
                    "must quote a price before starting. The Customer must "
                    "pay for extra work within 14 days after the invoice "
                    "date, and if payment is more than 14 days late the "
                    "Supplier may charge interest of 1% per month."
                ),
            ],
            number="15.1",
            heading_line="15. Extra work",
            heading="Extra work",
        ),
    ],
    "risk_annotations": [
        {
            "category": "payment_terms",
            "clauses": [2],
            "severity": "medium",
            "note": (
                "Annual fee of NZD 240,000 stated with no timing pattern (m3b-payment_terms-01)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [3],
            "severity": "medium",
            "note": (
                "Marketing levy of NZD 3,000 each quarter stated with no "
                "timing pattern (m3b-payment_terms-01; 'levy' fee shape)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [4, 5],
            "severity": "high",
            "note": (
                "Uncapped indemnity with no cap pattern of its own and no "
                "cross-reference to the indemnity in the cap clause (m3b-"
                "liability_cap-03)."
            ),
            "rival": "indemnity_scope",
        },
        {
            "category": "liability_cap",
            "clauses": [4, 5, 2],
            "severity": "critical",
            "note": (
                "Uncapped indemnity plus a cap of NZD 50,000 below the "
                "annual fees of NZD 240,000 in clause 2.2 (m3b-"
                "liability_cap-04; critical triple, NZD amounts)."
            ),
            "rival": "indemnity_scope",
        },
        {
            "category": "indemnity_scope",
            "clauses": [5],
            "severity": "high",
            "note": (
                "Broad trigger ('any and all losses, howsoever arising') "
                "with no limiting pattern (m3b-indemnity_scope-01)."
            ),
            "rival": "liability_cap",
        },
        {
            "category": "indemnity_scope",
            "clauses": [5, 4],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to a "
                "liability cap clause (m3b-indemnity_scope-02)."
            ),
            "rival": "liability_cap",
        },
        {
            "category": "ip_ownership",
            "clauses": [8],
            "severity": "medium",
            "note": (
                "Ownership of created work (delivery dockets) stated with "
                "no pattern for pre-existing material (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [8, 9],
            "severity": "high",
            "note": (
                "Conflicting ownership of the same work: clause 6.2 gives "
                "the delivery dockets to the Supplier, clause 6.3 gives "
                "them to the Customer (m3b-ip_ownership-03)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [10],
            "severity": "high",
            "note": (
                "Only the Customer may end the agreement; no exit right "
                "for the Supplier is stated, and no notice period is "
                "stated (m3b-termination_rights-01 and -02)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [11],
            "severity": "high",
            "note": (
                "Only the Customer may end the agreement for late "
                "delivery; no exit right for the Supplier is stated (m3b-"
                "termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [12],
            "severity": "low",
            "note": (
                "Consent exception for group-company assignment with no "
                "stated notice duty to the other party (m3b-"
                "change_of_control-03)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [13, 14],
            "severity": "high",
            "note": (
                "Governing-law clause names the courts of Wellington "
                "while the dispute clause names arbitration in Melbourne "
                "(m3b-governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [11, 15],
            "severity": "medium",
            "note": (
                "Ending notice of 7 days in clause 7.2 against a "
                "deemed-received period of 30 days in clause 11.1 (m3b-"
                "limitation_period-02)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [16, 17],
            "severity": "high",
            "note": (
                "Same claim duty stated as 30 days in clause 12.1 and as "
                "7 days in clause 12.2 (m3b-limitation_period-01)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [9],
            "severity": "medium",
            "note": (
                "Ownership of created work (delivery dockets) stated with "
                "no pattern for pre-existing material (m3b-ip_ownership-01). "
                "The same work is also the subject of the IP-03 pair "
                "(clauses 6.2 and 6.3); the single-clause and pair "
                "annotations are different clause sets."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [16],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03). "
                "The segmenter is expected to label clause 12.1 delivery, "
                "so this is an upstream-error positive at the end-to-end "
                "level."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [17],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03). "
                "The segmenter is expected to label clause 12.2 delivery, "
                "so this is an upstream-error positive at the end-to-end "
                "level."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 1,
            "category": "payment_terms",
            "note": (
                "Delivery span stating a price payable in full on "
                "delivery; the operative content is delivery, so no "
                "payment candidate arises from it (deliberate "
                "upstream-error span)."
            ),
        },
        {
            "clause": 3,
            "category": "liability_cap",
            "note": (
                "A quarterly levy (NZD 3,000) is a fee, not a liability "
                "cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 6,
            "category": "indemnity_scope",
            "note": (
                "Indemnity capped at NZD 50,000 under clause 4.1, limited "
                "to third-party claims, with notice and defence-control "
                "conditions, so no indemnity candidate."
            ),
        },
        {
            "clause": 7,
            "category": "ip_ownership",
            "note": (
                "Ownership split by subject matter: packing designs made "
                "under the agreement to the Customer, earlier templates "
                "kept by the Supplier with a scoped licence. The "
                "pre-existing pattern is present, so no IP-01 candidate; "
                "the split is by subject, so no IP-03 candidate."
            ),
        },
        {
            "clause": 18,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty runs for two years with a stated "
                "exception (already public), so no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 19,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
        {
            "clause": 20,
            "category": "payment_terms",
            "note": (
                "Clean payment clause for extra work: timing (within 14 "
                "days after the invoice date) and a late-payment "
                "consequence (interest), so no payment candidate."
            ),
        },
        {
            "clause": 19,
            "category": "indemnity_scope",
            "note": (
                "Events-outside-control span: a party is not liable for "
                "delay while the event goes on, but no party covers the "
                "other party's loss, so no indemnity candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [
        {
            "clause": 1,
            "segmented_label": "payment",
            "note": (
                "Gold delivery (clause 2.1) headed 'Delivery and payment' "
                "with a price payable in full on delivery: the segmenter "
                "is expected to label it payment, so the payment rules "
                "fire on a delivery span end-to-end."
            ),
        }
    ],
    "trailer": [
        "Signed for Otago Foods Limited: ____________________  Date: __________",
        "Signed for Southland Produce Limited: ____________________  Date: __________",
    ],
}


# --- D4: SaaS subscription (DOCX, unnumbered descriptive headings, DEV) ---
# Aoraki Cloud Ltd (Provider) / Tauranga Retail Group Ltd (Customer).
# The unnumbered-heading voice: each section is one clause, headed by
# a plain descriptive title. Carries the DEV month-end timing hard
# negative, two governing-law forum pairs, and a 72 vs 48 hour
# breach-notice pair.

SAAS_01 = {
    "id": "m3b-r1-saas-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "saas",
    "numbering_scheme": "unnumbered-headings",
    "title": "SOFTWARE SUBSCRIPTION AGREEMENT",
    "parties": (
        "Between Aoraki Cloud Limited (the Provider) and Tauranga "
        "Retail Group Limited (the Customer)."
    ),
    "preamble": [
        (
            "This agreement is made on 2 April 2029 between the Provider "
            "and the Customer. The Customer wants to use the Provider's "
            "scheduling software, and the Provider has agreed to supply "
            "access to it on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '"Subscription" means access to the scheduling software '
                    'the Provider runs for the Customer. "Subscription '
                    'Period" means one year from the start date, and each '
                    "further period after a renewal."
                ),
            ],
            heading_line="DEFINITIONS",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "The Provider must give the Customer access to the "
                    "scheduling software for the subscription period. The "
                    "Customer must not share its login details with anyone "
                    "outside its own staff."
                ),
            ],
            heading_line="SUBSCRIPTION",
            heading="Subscription",
            secondary="confidentiality",
            notes=(
                "Primary is delivery by operative effect (the access "
                "grant); the login-secrecy sentence is a minor secrecy "
                "duty, so confidentiality is the rival."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "This agreement renews automatically for further "
                    "subscription periods of one year each unless either "
                    "party gives 20 days written notice before the renewal "
                    "date that it does not want to renew."
                ),
            ],
            heading_line="TERM AND RENEWAL",
            heading="Term and renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "This agreement renews automatically for a further year "
                    "unless either party gives notice 45 days before the "
                    "end of the period that it does not want to renew."
                ),
            ],
            heading_line="RENEWAL NOTICE",
            heading="Renewal notice",
            notes="Opt-out with no written-notice method.",
        ),
        clause(
            "renewal",
            [
                (
                    "The parties may agree in writing to renew this "
                    "agreement for a further year on terms they agree at "
                    "the time."
                ),
            ],
            heading_line="RENEWAL BY AGREEMENT",
            heading="Renewal by agreement",
            notes="Renewal by agreement only; not automatic.",
        ),
        clause(
            "payment",
            [
                (
                    "The subscription fee is NZD 1,200 each month. The fee "
                    "must be paid within 14 days after the end of each "
                    "month. If payment is more than 14 days late, the "
                    "Provider may charge interest of 1% per month. The "
                    "total fees in any year must not exceed NZD 15,000."
                ),
            ],
            heading_line="PAYMENT",
            heading="Payment",
            notes="Month-end timing shape; yearly fee cap is a payment cap.",
        ),
        clause(
            "payment",
            [
                (
                    "If the Customer fails to pay a subscription fee, the "
                    "Provider must send a reminder."
                ),
            ],
            heading_line="LATE PAYMENT",
            heading="Late payment",
        ),
        clause(
            "liability_cap",
            [
                (
                    "The Provider's total liability under this agreement "
                    "is no more than NZD 80,000, except for loss of "
                    "business reputation."
                ),
            ],
            heading_line="LIMIT ON LIABILITY",
            heading="Limit on liability",
            notes="Exclusion names an unrecognised category (business reputation).",
        ),
        clause(
            "indemnity",
            [
                (
                    "The Provider must indemnify the Customer against "
                    "losses from a third-party claim that the software "
                    "infringes that party's rights, as long as the Customer "
                    "tells the Provider promptly and lets the Provider run "
                    "the defence. The indemnity is capped at NZD 80,000."
                ),
            ],
            heading_line="INDEMNITY",
            heading="Indemnity",
            notes="Capped indemnity, third-party claims only, with notice and defence-control conditions.",
        ),
        clause(
            "ip",
            [
                (
                    "The Provider grants the Customer a licence to use the "
                    "scheduling reports made under this agreement."
                ),
            ],
            heading_line="INTELLECTUAL PROPERTY",
            heading="Intellectual property",
        ),
        clause(
            "ip",
            [
                (
                    "The Provider grants the Customer a licence to use the "
                    "software only for the Customer's own business and only "
                    "while the subscription lasts."
                ),
            ],
            heading_line="SOFTWARE LICENCE",
            heading="Software licence",
            notes="Licence grant with a stated scope (own business, subscription term).",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Each party must keep the other party's business "
                    "information confidential and must notify the other "
                    "party within 72 hours after finding any unauthorised "
                    "sharing of it."
                ),
            ],
            heading_line="CONFIDENTIALITY",
            heading="Confidentiality",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Each party must keep the other party's business "
                    "information confidential for 11 months after this "
                    "agreement ends. This duty does not apply to "
                    "information that is already public or that must be "
                    "shared by law."
                ),
            ],
            heading_line="CONFIDENTIALITY AFTER ENDING",
            heading="Confidentiality after ending",
        ),
        clause(
            "data_protection",
            [
                (
                    "The Provider must keep the Customer's staff contact "
                    "details secure and must notify the Customer within 48 "
                    "hours after finding a data breach."
                ),
            ],
            heading_line="PERSONAL DATA",
            heading="Personal data",
        ),
        clause(
            "governing_law",
            [
                (
                    "This agreement is governed by the laws of New "
                    "Zealand. The courts of Auckland have exclusive "
                    "jurisdiction over any dispute under this agreement."
                ),
            ],
            heading_line="GOVERNING LAW",
            heading="Governing law",
        ),
        clause(
            "governing_law",
            [
                (
                    "The courts of Auckland have exclusive jurisdiction "
                    "over any dispute under this agreement."
                ),
            ],
            heading_line="COURTS",
            heading="Courts",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "If a dispute arises, the parties must first try to "
                    "settle it by talking it through in good faith for 30 "
                    "days. If they cannot agree, either party may send the "
                    "dispute to arbitration in Sydney."
                ),
            ],
            heading_line="DISPUTES",
            heading="Disputes",
        ),
        clause(
            "assignment",
            [
                (
                    "Neither party may assign its rights under this "
                    "agreement without the other party's written consent, "
                    "except that the Customer may assign its rights to a "
                    "company in the same group if it tells the Provider at "
                    "least 30 days before."
                ),
            ],
            heading_line="ASSIGNMENT",
            heading="Assignment",
            notes="Group-company exception WITH a 30-day notice duty.",
        ),
        clause(
            "notices",
            [
                (
                    "Any notice under this agreement must be in writing "
                    "and sent by post or email to the address in schedule "
                    "2. A notice sent by email counts as received on the "
                    "next working day after sending."
                ),
            ],
            heading_line="NOTICES",
            heading="Notices",
        ),
        clause(
            "termination",
            [
                (
                    "If the Provider fails to fix a fault within a "
                    "reasonable time, the Customer may end this agreement."
                ),
            ],
            heading_line="ENDING THE AGREEMENT",
            heading="Ending the agreement",
        ),
        clause(
            "force_majeure",
            [
                (
                    "If a flood, fire or government order stops a party "
                    "from performing, that party is not liable for the "
                    "delay while the event goes on. If the event lasts "
                    "more than 60 days, either party may end this "
                    "agreement."
                ),
            ],
            heading_line="EVENTS OUTSIDE A PARTY'S CONTROL",
            heading="Events outside a party's control",
        ),
        clause(
            "other",
            [
                (
                    "The parties must act in good faith and work together "
                    "to give effect to this agreement."
                ),
            ],
            heading_line="GENERAL",
            heading="General",
            ambiguous=True,
        ),
    ],
    "risk_annotations": [
        {
            "category": "auto_renewal",
            "clauses": [2],
            "severity": "high",
            "note": (
                "Automatic renewal with a 20-day opt-out window, below "
                "the 30-day threshold (m3b-auto_renewal-02)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [3],
            "severity": "low",
            "note": (
                "Automatic renewal with an opt-out but no written-notice "
                "method (m3b-auto_renewal-03)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [6],
            "severity": "medium",
            "note": (
                "Late-payment phrase ('fails to pay') with no consequence "
                "pattern (m3b-payment_terms-02)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [7],
            "severity": "low",
            "note": (
                "Cap amount with an exclusion naming an unrecognised "
                "category (loss of business reputation) (m3b-"
                "liability_cap-02)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [9],
            "severity": "medium",
            "note": (
                "Licence grant with no scope pattern: no stated purpose, "
                "duration, or limitation phrase (m3b-ip_ownership-02)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [11],
            "severity": "medium",
            "note": (
                "Confidentiality clause states no survival or duration "
                "pattern and no survival clause lists it, and states no "
                "exceptions pattern (m3b-confidentiality_survival-01 "
                "and -03)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [12],
            "severity": "low",
            "note": (
                "Confidentiality duty runs for 11 months only, below the "
                "one-year threshold (m3b-confidentiality_survival-02)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [11, 13],
            "severity": "high",
            "note": (
                "Breach notification stated as 72 hours in the "
                "confidentiality clause and as 48 hours in the personal "
                "data clause for the same duty (m3b-limitation_period-01; "
                "hour-denominated pair)."
            ),
            "rival": "confidentiality_survival",
        },
        {
            "category": "governing_law",
            "clauses": [14, 16],
            "severity": "high",
            "note": (
                "Governing-law clause names the courts of Auckland while "
                "the dispute clause names arbitration in Sydney (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [15, 16],
            "severity": "high",
            "note": (
                "Courts clause names the courts of Auckland while the "
                "dispute clause names arbitration in Sydney (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [19],
            "severity": "high",
            "note": (
                "Only the Customer may end the agreement; no exit right "
                "for the Provider is stated, and no notice period is "
                "stated (m3b-termination_rights-01 and -02)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [8],
            "severity": "medium",
            "note": (
                "One-sided indemnity (the Provider covers the Customer) "
                "with no reciprocal indemnity in the opposite direction "
                "(m3b-indemnity_scope-03). The cap and conditions on the "
                "clause do not change the one-sided beneficiary pattern, "
                "which is the design's letter."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 4,
            "category": "auto_renewal",
            "note": (
                "Renewal by agreement only ('may agree in writing'); not "
                "automatic, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 5,
            "category": "payment_terms",
            "note": (
                "Subscription fee with month-end timing ('within 14 days "
                "after the end of each month') and a late-payment "
                "consequence (interest), so no payment candidate."
            ),
        },
        {
            "clause": 5,
            "category": "liability_cap",
            "note": (
                "A yearly fee cap (NZD 15,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 10,
            "category": "ip_ownership",
            "note": (
                "Licence grant with a stated scope (Customer's own "
                "business, while the subscription lasts), so no IP "
                "candidate."
            ),
        },
        {
            "clause": 13,
            "category": "confidentiality_survival",
            "note": (
                "Personal-data handling (breach notification, keeping "
                "contact details secure) is data_protection, not "
                "confidentiality survival (G-04); no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 17,
            "category": "change_of_control",
            "note": (
                "Group-company assignment exception WITH a 30-day notice "
                "duty to the other party, so no change-of-control "
                "candidate."
            ),
        },
        {
            "clause": 18,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (schedule 2) and a "
                "method (post or email), so no limitation-period candidate."
            ),
        },
        {
            "clause": 20,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
        {
            "clause": 21,
            "category": "termination_rights",
            "note": (
                "Good-faith general clause: no ending right is stated, so "
                "no termination candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Aoraki Cloud Limited: ____________________  Date: __________",
        "Signed for Tauranga Retail Group Limited: ____________________  Date: __________",
    ],
}


# --- D5: franchise agreement (PDF, numbered 1./1.1 with 1.1(a), DEV) -------
# Kiwi Burger Co Ltd (Franchisor) / Dunedin Eats Ltd (Franchisee).
# Carries the DEV "levy" and "days'" shapes, a PDF heading-strip
# renewal, and a consistent-deadline (same number) hard negative.

FRANCHISE_01 = {
    "id": "m3b-r1-franchise-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "franchise",
    "numbering_scheme": "numbered-1.1a",
    "title": "FRANCHISE AGREEMENT",
    "parties": (
        "Between Kiwi Burger Co Limited (the Franchisor) and Dunedin "
        "Eats Limited (the Franchisee)."
    ),
    "preamble": [
        (
            "This agreement is made on 10 May 2029 between the Franchisor "
            "and the Franchisee. The Franchisor runs a chain of burger "
            "restaurants under the Kiwi Burger name, and the Franchisee "
            "wants to run one in Dunedin, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Restaurant" means the burger restaurant the '
                    "Franchisee runs in Dunedin under the Kiwi Burger "
                    'name. "Operations Manual" means the manual the '
                    "Franchisor gives the Franchisee for running the "
                    "restaurant."
                ),
            ],
            number="1.1",
            heading_line="1. Definitions",
            heading="Definitions",
        ),
        clause(
            "ip",
            [
                (
                    "2.1 The Franchisor gives the Franchisee the right to "
                    "run a burger restaurant under the Kiwi Burger name in "
                    "Dunedin."
                ),
            ],
            number="2.1",
            heading_line="2. Grant of franchise",
            heading="Grant of franchise",
            notes="Brand-use grant worded without 'licence' or ownership language.",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Franchisee must pay the Franchisor a royalty "
                    "of NZD 2,000 each month. The royalty must be paid "
                    "within 14 days after the end of each month. If "
                    "payment is more than 14 days late, the Franchisor may "
                    "charge interest of 1% per month."
                ),
            ],
            number="3.1",
            heading_line="3. Fees",
            heading="Fees",
            span_page_break=True,
            notes="Month-end timing shape.",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 The Franchisee must pay an advertising levy of NZD "
                    "3,000 each quarter for joint advertising. The levy is "
                    "due when the Franchisor sends an invoice for it."
                ),
            ],
            number="3.2",
            notes="Fee word is 'levy'; no timing pattern.",
        ),
        clause(
            "term",
            [
                ("4.1 The term of this agreement is five years from 1 May 2029."),
            ],
            number="4.1",
            heading_line="4. Term and renewal",
            heading="Term and renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "4.1(a) When the first five-year term ends, this "
                    "agreement renews automatically for further terms of "
                    "five years each unless the Franchisee gives written "
                    "notice that it does not want to renew."
                ),
            ],
            number="4.1(a)",
            notes=(
                "Automatic renewal with no opt-out period stated at all. "
                "The renewal phrase sits on the clause's first line, so "
                "the segmenter's PDF heading takes it (heading-strip "
                "shape, PDF variant)."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "4.1(b) The parties may agree in writing to renew this "
                    "agreement for a further term on terms they agree at "
                    "the time."
                ),
            ],
            number="4.1(b)",
            notes="Renewal by agreement only; not automatic.",
        ),
        clause(
            "termination",
            [
                (
                    "5.1 The Franchisor may end this agreement at any time "
                    "by giving 90 days' written notice to the Franchisee. "
                    "If the Franchisor ends this agreement under this "
                    "clause 5.1, the Franchisee must stop using the Kiwi "
                    "Burger name at once."
                ),
            ],
            number="5.1",
            heading_line="5. Ending the agreement",
            heading="Ending the agreement",
            notes="One-sided ending with notice ('days'' shape).",
        ),
        clause(
            "termination",
            [
                (
                    "5.2 If the Franchisee is in breach of this agreement "
                    "by failing to follow the Operations Manual, the "
                    "Franchisor may end this agreement at once by giving "
                    "written notice, and no time to fix the failure applies."
                ),
            ],
            number="5.2",
            notes="Ending for breach with no cure period.",
        ),
        clause(
            "termination",
            [
                (
                    "5.3 The Franchisor may end this agreement by giving "
                    "30 days' written notice to the Franchisee."
                ),
            ],
            number="5.3",
            notes="One-sided ending with a 30-day notice period.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "6.1 Neither party is liable for any loss under this "
                    "agreement, and neither party is liable for any loss "
                    "of profits."
                ),
            ],
            number="6.1",
            heading_line="6. Limit on liability",
            heading="Limit on liability",
            notes="States exclusions of loss but no cap amount and no carve-out.",
        ),
        clause(
            "indemnity",
            [
                (
                    "7.1 The Franchisee must indemnify the Franchisor "
                    "against any and all losses, costs and legal fees, "
                    "howsoever arising, from any claim about the restaurant."
                ),
            ],
            number="7.1",
            heading_line="7. Indemnity",
            heading="Indemnity",
        ),
        clause(
            "indemnity",
            [
                (
                    "7.2 The Franchisor must indemnify the Franchisee "
                    "against losses from a third-party claim that the Kiwi "
                    "Burger name infringes that party's rights, up to NZD "
                    "100,000, as long as the Franchisee tells the "
                    "Franchisor promptly and lets the Franchisor run the "
                    "defence."
                ),
            ],
            number="7.2",
            notes="Capped indemnity with a reciprocal indemnity in clause 7.1.",
        ),
        clause(
            "ip",
            [
                (
                    "8.1 All changes the Franchisee makes to the Operations "
                    "Manual belong to the Franchisor as soon as they are made."
                ),
            ],
            number="8.1",
            heading_line="8. Intellectual property",
            heading="Intellectual property",
        ),
        clause(
            "ip",
            [
                (
                    "8.1(b) The Franchisor keeps ownership of the Kiwi "
                    "Burger name and logo. The Franchisee owns the local "
                    "advertising it makes for its own restaurant."
                ),
            ],
            number="8.1(b)",
            notes="Ownership split by subject matter: brand to the Franchisor, local advertising to the Franchisee.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "9.1 Each party must keep the other party's business "
                    "information confidential and must keep doing so for "
                    "two years after this agreement ends."
                ),
            ],
            number="9.1",
            heading_line="9. Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "confidentiality",
            [
                (
                    "9.2 Each party must keep the other party's price lists "
                    "confidential and must keep doing so for three years "
                    "after this agreement ends. This duty does not apply to "
                    "information that is already public or that must be "
                    "shared by law."
                ),
            ],
            number="9.2",
        ),
        clause(
            "governing_law",
            [
                ("10.1 This agreement is governed by the laws of New Zealand."),
            ],
            number="10.1",
            heading_line="10. Governing law",
            heading="Governing law",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "10.2 If a dispute arises, the parties must first try "
                    "to settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Auckland."
                ),
            ],
            number="10.2",
        ),
        clause(
            "governing_law",
            [
                (
                    "10.3 The courts of Auckland have exclusive "
                    "jurisdiction over any dispute under this agreement."
                ),
            ],
            number="10.3",
        ),
        clause(
            "assignment",
            [
                (
                    "11.1 The Franchisee may assign its rights under this "
                    "agreement to any other person."
                ),
            ],
            number="11.1",
            heading_line="11. Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "11.2 Neither party may assign its rights under this "
                    "agreement without the other party's written consent, "
                    "except that the Franchisee may assign its rights to a "
                    "company in the same group if it tells the Franchisor "
                    "at least 30 days before."
                ),
            ],
            number="11.2",
            notes="Group-company exception WITH a 30-day notice duty.",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 Any notice under this agreement must be in "
                    "writing and sent by post or email to the address in "
                    "schedule 2. A notice to end this agreement takes "
                    "effect 30 days after it is sent."
                ),
            ],
            number="12.1",
            heading_line="12. Notices",
            heading="Notices",
            notes="Ending-notice effectiveness (30 days) matches clause 5.3 (30 days): no inconsistency.",
        ),
        clause(
            "data_protection",
            [
                (
                    "13.1 The Franchisee must notify the Franchisor within "
                    "48 hours after finding a data breach."
                ),
            ],
            number="13.1",
            heading_line="13. Reporting",
            heading="Reporting",
        ),
        clause(
            "notices",
            [
                (
                    "13.2 The Franchisee must notify the Franchisor within "
                    "72 hours after finding any food-safety problem in the "
                    "restaurant."
                ),
            ],
            number="13.2",
            notes="Same notification duty as clause 13.1 with a different number.",
        ),
        clause(
            "force_majeure",
            [
                (
                    "14.1 If a flood, fire or government order stops a "
                    "party from performing, that party is not liable for "
                    "the delay while the event goes on. If the event lasts "
                    "more than 60 days, either party may end this "
                    "agreement."
                ),
            ],
            number="14.1",
            heading_line="14. Events outside a party's control",
            heading="Events outside a party's control",
        ),
    ],
    "risk_annotations": [
        {
            "category": "payment_terms",
            "clauses": [3],
            "severity": "medium",
            "note": (
                "Advertising levy of NZD 3,000 each quarter stated with no "
                "timing pattern (m3b-payment_terms-01; 'levy' fee shape)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [5],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all (m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [7],
            "severity": "high",
            "note": (
                "Only the Franchisor may end the agreement; no exit right "
                "for the Franchisee is stated (m3b-termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [8],
            "severity": "medium",
            "note": (
                "Ending for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [9],
            "severity": "high",
            "note": (
                "Only the Franchisor may end the agreement; no exit right "
                "for the Franchisee is stated (m3b-termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [10],
            "severity": "medium",
            "note": (
                "Cap clause states no cap amount and no exclusion pattern (m3b-liability_cap-01)."
            ),
            "rival": "indemnity",
        },
        {
            "category": "liability_cap",
            "clauses": [10, 11],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [11],
            "severity": "high",
            "note": (
                "Broad trigger ('any and all losses, howsoever arising') "
                "with no limiting pattern (m3b-indemnity_scope-01)."
            ),
            "rival": "liability_cap",
        },
        {
            "category": "indemnity_scope",
            "clauses": [11, 10],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to "
                "the liability-cap clause (m3b-indemnity_scope-02)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [13],
            "severity": "medium",
            "note": (
                "Ownership of created work (changes to the Operations "
                "Manual) stated with no pattern for pre-existing material "
                "(m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [15],
            "severity": "low",
            "note": (
                "Confidentiality clause states no exceptions pattern (m3b-"
                "confidentiality_survival-03)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [17],
            "severity": "low",
            "note": (
                "Governing law stated with no forum or jurisdiction pattern (m3b-governing_law-02)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [20],
            "severity": "high",
            "note": (
                "Assignment with no restriction pattern and no "
                "change-of-control pattern (m3b-change_of_control-01)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [24, 23],
            "severity": "high",
            "note": (
                "Notification stated as 72 hours in clause 13.2 and as 48 "
                "hours in clause 13.1 for the same duty (m3b-"
                "limitation_period-01; hour-denominated pair)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [24],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03). "
                "The segmenter is expected to label clause 13.2 other, "
                "so this is an upstream-error positive at the end-to-end "
                "level."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 2,
            "category": "payment_terms",
            "note": (
                "Royalty with month-end timing ('within 14 days after the "
                "end of each month') and a late-payment consequence "
                "(interest), so no payment candidate."
            ),
        },
        {
            "clause": 4,
            "category": "auto_renewal",
            "note": (
                "Term clause states duration only; no renewal language at "
                "all, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 6,
            "category": "auto_renewal",
            "note": (
                "Renewal by agreement only ('may agree in writing'); not "
                "automatic, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 12,
            "category": "indemnity_scope",
            "note": (
                "Indemnity capped at NZD 100,000, limited to third-party "
                "claims, with notice and defence-control conditions, and "
                "a reciprocal indemnity exists in clause 7.1, so no "
                "indemnity candidate."
            ),
        },
        {
            "clause": 14,
            "category": "ip_ownership",
            "note": (
                "Ownership split by subject matter: Kiwi Burger name and "
                "logo kept by the Franchisor, local advertising owned by "
                "the Franchisee. The pre-existing pattern is present, so "
                "no IP-01 candidate; the split is by subject, so no IP-03 "
                "candidate."
            ),
        },
        {
            "clause": 16,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty runs for three years with stated "
                "exceptions (already public, required by law), so no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 18,
            "category": "governing_law",
            "note": (
                "Dispute clause names arbitration in Auckland; the "
                "governing-law clause states no forum, so no forum "
                "mismatch can arise from this clause."
            ),
        },
        {
            "clause": 19,
            "category": "governing_law",
            "note": (
                "Courts clause names the courts of Auckland, the same "
                "forum the dispute clause names, so no governing-law "
                "candidate arises from this clause."
            ),
        },
        {
            "clause": 21,
            "category": "change_of_control",
            "note": (
                "Group-company assignment exception WITH a 30-day notice "
                "duty to the other party, so no change-of-control "
                "candidate."
            ),
        },
        {
            "clause": 22,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (schedule 2) and a "
                "method (post or email), and its 30-day effectiveness "
                "matches the 30-day ending notice in clause 5.3, so no "
                "limitation-period candidate."
            ),
        },
        {
            "clause": 23,
            "category": "confidentiality_survival",
            "note": (
                "Data-breach notification is data_protection, not "
                "confidentiality survival (G-04); no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 25,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Kiwi Burger Co Limited: ____________________  Date: __________",
        "Signed for Dunedin Eats Limited: ____________________  Date: __________",
    ],
}


# --- D6: distribution agreement (DOCX, flowing text, numbered 1./1.1, DEV) --
# Nelson Wholesale Ltd (Supplier) / Christchurch Retail Ltd (Distributor).
# This contract has NO governing-law clause (coverage gap, recorded
# not annotated). Carries the DEV DOCX heading-strip renewal (clause
# 2.2, single sentence) and an A-02 abstention case (clause 3.3, no
# fee or timing pattern).

DISTRIBUTION_01 = {
    "id": "m3b-r1-distribution-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "distribution",
    "numbering_scheme": "numbered-1.1",
    "title": "DISTRIBUTION AGREEMENT",
    "parties": (
        "Between Nelson Wholesale Limited (the Supplier) and "
        "Christchurch Retail Limited (the Distributor)."
    ),
    "preamble": [
        (
            "This agreement is made on 5 June 2029 between the Supplier "
            "and the Distributor. The Distributor wants to sell the "
            "Supplier's products in Christchurch, and the Supplier has "
            "agreed to supply them on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Products" means the goods listed in schedule 1. '
                    '"Territory" means Christchurch and the nearby towns '
                    "listed in schedule 1."
                ),
            ],
            number="1.1",
            heading_line="1. Definitions",
            heading="Definitions",
        ),
        clause(
            "term",
            [
                ("2.1 The term of this agreement is two years from 1 June 2029."),
            ],
            number="2.1",
            heading_line="2. Term and renewal",
            heading="Term and renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "2.2 This agreement renews automatically for further "
                    "terms of one year each unless either party gives "
                    "written notice that it does not want to renew."
                ),
            ],
            number="2.2",
            notes=(
                "Automatic renewal with no opt-out period stated at all. "
                "Single sentence, so the segmenter's DOCX heading takes "
                "the whole clause (heading-strip shape, DOCX variant)."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "2.3 The Supplier's cover for the Territory renews "
                    "automatically for further periods of 12 months each, "
                    "unless either party gives at least 60 days' written "
                    "notice before the renewal date that it does not want "
                    "to renew."
                ),
            ],
            number="2.3",
            notes="Clean automatic renewal: 60-day written opt-out ('days'' shape).",
        ),
        clause(
            "delivery",
            [
                (
                    "3.1 The Supplier must deliver the products to the "
                    "Distributor's Christchurch warehouse by the dates in "
                    "schedule 1."
                ),
            ],
            number="3.1",
            heading_line="3. Supply and payment",
            heading="Supply and payment",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 The Distributor must pay the Supplier for the "
                    "products within 14 days after the invoice date. If "
                    "payment is more than 14 days late, the Supplier may "
                    "charge interest of 1% per month."
                ),
            ],
            number="3.2",
            notes="Clean payment clause: timing and a late-payment consequence.",
        ),
        clause(
            "payment",
            [
                (
                    "3.3 The Distributor must pay the Supplier in due "
                    "course for any extra services the Supplier provides."
                ),
            ],
            number="3.3",
            notes=(
                "Abstention case (A-02 / A-06 / X-08): no fee pattern, no "
                "timing pattern and no number the rules can use — the "
                "rules cannot tell whether this is a payment term or a "
                "mislabelled clause."
            ),
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.1 The Supplier's total liability under this "
                    "agreement is no more than NZD 60,000, except for loss "
                    "caused by a power cut."
                ),
            ],
            number="4.1",
            heading_line="4. Limit on liability",
            heading="Limit on liability",
            notes="Exclusion names an unrecognised category (power cut).",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.2 Neither party's total liability under this "
                    "agreement is more than NZD 60,000. This cap does not "
                    "apply to loss caused by wilful misconduct."
                ),
            ],
            number="4.2",
            notes="Cap with a stated amount and a recognised carve-out.",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.1 The Supplier must indemnify the Distributor "
                    "against losses from a third-party claim that the "
                    "products infringe that party's rights, up to NZD "
                    "60,000 under clause 4.1, as long as the Distributor "
                    "tells the Supplier promptly and lets the Supplier run "
                    "the defence."
                ),
            ],
            number="5.1",
            heading_line="5. Indemnity",
            heading="Indemnity",
            notes="Capped indemnity with a cross-reference to the cap clause.",
        ),
        clause(
            "ip",
            [
                (
                    "6.1 The Supplier grants the Distributor a licence to "
                    "use the product manuals made under this agreement."
                ),
            ],
            number="6.1",
            heading_line="6. Intellectual property",
            heading="Intellectual property",
        ),
        clause(
            "ip",
            [
                (
                    "6.2 The Supplier keeps ownership of its product "
                    "designs made before this agreement. The Distributor "
                    "owns the shop displays it makes for its own stores."
                ),
            ],
            number="6.2",
            notes="Ownership split by subject matter and by time (pre-existing designs kept).",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.1 Each party must keep the other party's price lists "
                    "confidential and must keep doing so for six months "
                    "after this agreement ends. This duty does not apply to "
                    "information that is already public."
                ),
            ],
            number="7.1",
            heading_line="7. Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.2 Each party must keep the other party's customer "
                    "lists confidential and must keep doing so for three "
                    "years after this agreement ends. This duty does not "
                    "apply to information that is already public or that "
                    "must be shared by law."
                ),
            ],
            number="7.2",
        ),
        clause(
            "termination",
            [
                (
                    "8.1 Either party may end this agreement at any time, "
                    "with no notice needed."
                ),
            ],
            number="8.1",
            heading_line="8. Ending the agreement",
            heading="Ending the agreement",
        ),
        clause(
            "assignment",
            [
                (
                    "9.1 Either party may assign its rights and duties "
                    "under this agreement to any other person, and may do "
                    "so without the consent of the other party."
                ),
            ],
            number="9.1",
            heading_line="9. Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "9.2 Neither party may assign its rights under this "
                    "agreement without the other party's written consent, "
                    "except that the Distributor may assign its rights to "
                    "a company in the same group, and need not tell the "
                    "Supplier."
                ),
            ],
            number="9.2",
            notes="Group-company exception with no notice duty.",
        ),
        clause(
            "assignment",
            [
                (
                    "9.3 Neither party may assign its rights or duties "
                    "under this agreement to any other person without the "
                    "other party's written consent."
                ),
            ],
            number="9.3",
            notes="Assignment needs the other party's written consent (restriction stated adjacently).",
        ),
        clause(
            "notices",
            [
                (
                    "10.1 Any notice under this agreement must be in "
                    "writing and sent by post or email to the address in "
                    "schedule 2. A notice sent by post counts as received "
                    "5 days after posting. Any party that learns of a fault "
                    "must notify the other party within 21 days after it "
                    "learns of the fault."
                ),
            ],
            number="10.1",
            heading_line="10. Notices",
            heading="Notices",
            notes=(
                "Notices clause states an address (schedule 2) and a "
                "method (post or email); the fault-notice duty (notify "
                "within 21 days) is the first half of an LP-01 pair."
            ),
        ),
        clause(
            "notices",
            [
                (
                    "10.2 Any notice about a fault must be sent to the "
                    "person named in schedule 2."
                ),
            ],
            number="10.2",
            notes="No address or method pattern.",
        ),
        clause(
            "notices",
            [
                (
                    "10.3 Any party that learns of a problem with the "
                    "products must tell the other party at once. That "
                    "party must notify the other party within 7 days after "
                    "it learns of the problem."
                ),
            ],
            number="10.3",
            notes=(
                "Second half of an LP-01 pair (notify within 7 days, "
                "against 21 days in clause 10.1); no address or method "
                "pattern. Two sentences, so the notify sentence survives "
                "the DOCX heading strip."
            ),
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "11.1 If a dispute arises, the parties must first try "
                    "to settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Christchurch."
                ),
            ],
            number="11.1",
            heading_line="11. Disputes",
            heading="Disputes",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "11.2 Any dispute must be settled by arbitration in "
                    "Christchurch under the rules of the New Zealand "
                    "Dispute Resolution Centre."
                ),
            ],
            number="11.2",
        ),
        clause(
            "force_majeure",
            [
                (
                    "12.1 If a flood, fire or government order stops a "
                    "party from performing, that party is not liable for "
                    "the delay while the event goes on. If the event lasts "
                    "more than 60 days, either party may end this "
                    "agreement."
                ),
            ],
            number="12.1",
            heading_line="12. Events outside a party's control",
            heading="Events outside a party's control",
        ),
        clause(
            "other",
            [
                (
                    "13.1 Each party bears its own costs of negotiating "
                    "and signing this agreement."
                ),
            ],
            number="13.1",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "assignment",
            [
                (
                    "9.4 If the Distributor's ownership changes, the "
                    "Supplier must be told at once, but the Supplier has "
                    "no right to end this agreement because of the change."
                ),
            ],
            number="9.4",
            notes=(
                "Change of control with no exit right in this span, but "
                "the ending clause 8.1 states an exit right ('may end' "
                "with no notice), so per the design's letter no "
                "change-of-control candidate arises (docs/m3/15 §5, "
                "CoC-02 letter case)."
            ),
        ),
    ],
    "risk_annotations": [
        {
            "category": "auto_renewal",
            "clauses": [2],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all (m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [7],
            "severity": "low",
            "note": (
                "Cap amount with an exclusion naming an unrecognised "
                "category (loss caused by a power cut) (m3b-"
                "liability_cap-02)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [10],
            "severity": "medium",
            "note": (
                "Licence grant with no scope pattern: no stated purpose, "
                "duration, or limitation phrase (m3b-ip_ownership-02)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [12],
            "severity": "low",
            "note": (
                "Confidentiality duty runs for six months only, below the "
                "one-year threshold (m3b-confidentiality_survival-02)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [14],
            "severity": "medium",
            "note": (
                "Exit right with no notice-period pattern and no "
                "'immediate' phrase (m3b-termination_rights-02)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [15],
            "severity": "high",
            "note": (
                "Assignment with no restriction pattern and no "
                "change-of-control pattern (m3b-change_of_control-01)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [16],
            "severity": "low",
            "note": (
                "Consent exception for group-company assignment with no "
                "stated notice duty to the other party (m3b-"
                "change_of_control-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [19],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [18, 20],
            "severity": "high",
            "note": (
                "Same fault-notice duty given as 21 days in clause 10.1 "
                "and 7 days in clause 10.3, both worded 'notify ... "
                "within N days' (m3b-limitation_period-01)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [20],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [9],
            "severity": "medium",
            "note": (
                "One-sided indemnity (the Supplier covers the "
                "Distributor) with no reciprocal indemnity in the "
                "opposite direction (m3b-indemnity_scope-03). The cap "
                "and conditions on the clause do not change the one-sided "
                "beneficiary pattern, which is the design's letter."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 3,
            "category": "auto_renewal",
            "note": (
                "Clean automatic renewal: 60 days' written notice "
                "opt-out, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 5,
            "category": "payment_terms",
            "note": (
                "Clean payment clause: timing (within 14 days after the "
                "invoice date) and a late-payment consequence (interest), "
                "so no payment candidate."
            ),
        },
        {
            "clause": 6,
            "category": "payment_terms",
            "note": (
                "Payment in due course with no amount, no fee pattern and "
                "no timing pattern: an A-02 abstention case, so no payment "
                "candidate."
            ),
        },
        {
            "clause": 8,
            "category": "liability_cap",
            "note": (
                "Cap with a stated amount (NZD 60,000) and a recognised "
                "carve-out (wilful misconduct), so no liability-cap "
                "candidate."
            ),
        },
        {
            "clause": 11,
            "category": "ip_ownership",
            "note": (
                "Ownership split by subject matter and time: product "
                "designs made before the agreement kept by the Supplier, "
                "shop displays owned by the Distributor. The pre-existing "
                "pattern is present, so no IP-01 candidate; the split is "
                "by subject, so no IP-03 candidate."
            ),
        },
        {
            "clause": 13,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty runs for three years with stated "
                "exceptions (already public, required by law), so no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 17,
            "category": "change_of_control",
            "note": (
                "Assignment needs the other party's written consent "
                "(restriction stated adjacently), so no change-of-control "
                "candidate."
            ),
        },
        {
            "clause": 21,
            "category": "governing_law",
            "note": (
                "Dispute clause names arbitration in Christchurch; this "
                "agreement has no governing-law clause at all, so no "
                "forum mismatch can arise from this clause."
            ),
        },
        {
            "clause": 22,
            "category": "governing_law",
            "note": (
                "Second dispute clause names the same forum "
                "(Christchurch); with no governing-law clause, no forum "
                "mismatch can arise."
            ),
        },
        {
            "clause": 23,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
        {
            "clause": 24,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 25,
            "category": "change_of_control",
            "note": (
                "Change of control with no exit right in this span, but "
                "the ending clause 8.1 states an exit right ('may end' "
                "with no notice), so per the design's letter no "
                "change-of-control candidate arises (docs/m3/15 §5, "
                "CoC-02 letter case)."
            ),
        },
    ],
    "coverage_gaps": [
        {
            "rule": "m3b-governing_law-01",
            "note": (
                "This agreement has no governing-law clause at all. "
                "Recorded as a coverage gap (governing_law-01 dormant: "
                "absence not evaluated), NOT as a gold annotation."
            ),
        },
        {
            "rule": "m3b-missing_provision-01",
            "note": (
                "missing_provision is dormant (no reviewed playbook); "
                "absence is not evaluated."
            ),
        },
    ],
    "upstream_errors": [],
    "trailer": [
        "Signed for Nelson Wholesale Limited: ____________________  Date: __________",
        "Signed for Christchurch Retail Limited: ____________________  Date: __________",
    ],
}


# --- T1: NDA (PDF, numbered 1./1.1 with 1.1(a) sub-clauses, TEST) --
# Queenstown Ventures Ltd (Disclosing Party) / Invercargill Advisory
# Ltd (Receiving Party). Carries the TEST PDF heading-strip renewal
# (clause 3.1(a)), the within-less deadline pair (clauses 4.1/12.1)
# and the hour-denominated pair (clauses 2.2/13.1), in different
# wording from the DEV equivalents.

NDA_02 = {
    "id": "m3b-r1-nda-02",
    "split": "test",
    "kind": "pdf",
    "contract_type": "nda",
    "numbering_scheme": "numbered-1.1a",
    "title": "NON-DISCLOSURE AGREEMENT",
    "parties": (
        "Between Queenstown Ventures Limited (the Disclosing Party) and "
        "Invercargill Advisory Limited (the Receiving Party)."
    ),
    "preamble": [
        (
            "This agreement is made on 12 July 2029 between the "
            "Disclosing Party and the Receiving Party. The Disclosing "
            "Party will share information about its business with the "
            "Receiving Party, and the Receiving Party has agreed to keep "
            "that information secret on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    "1.1 'Confidential Information' means all information "
                    "the Disclosing Party shares with the Receiving Party "
                    "under this agreement, including its client lists and "
                    "pricing. 'Business Day' means a day other than a "
                    "Saturday or Sunday in Queenstown."
                ),
            ],
            number="1.1",
            heading_line="1. Definitions",
            heading="Definitions",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.1 Each party must keep the other party's "
                    "Confidential Information secret and must not share it "
                    "with anyone outside its own staff who need it for "
                    "this agreement."
                ),
            ],
            number="2.1",
            heading_line="2. Confidentiality",
            heading="Confidentiality",
            notes="Bare confidentiality duty: no survival duration stated.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.2 Each party must keep the other party's "
                    "Confidential Information secret and must keep doing "
                    "so for nine months after this agreement ends. If a "
                    "party learns that the Confidential Information has "
                    "been shared, it must tell the other party within 72 "
                    "hours."
                ),
            ],
            number="2.2",
            notes="Nine-month survival; 72-hour leak-notice duty (LP-01 hour pair).",
        ),
        clause(
            "term",
            [
                ("3.1 The term of this agreement is two years from 1 August 2029."),
            ],
            number="3.1",
            heading_line="3. Term and renewal",
            heading="Term and renewal",
            notes="Term clause states duration only; no renewal language at all.",
        ),
        clause(
            "renewal",
            [
                (
                    "3.1(a) When the first two-year term ends, this "
                    "agreement renews automatically for further terms of "
                    "one year each unless either party gives written "
                    "notice that it does not want to renew."
                ),
            ],
            number="3.1(a)",
            notes=(
                "Automatic renewal with no opt-out period stated at all. "
                "The renewal phrase sits in the first line, so the "
                "segmenter's PDF heading takes it (heading-strip shape, "
                "PDF variant)."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "3.1(b) When the first two-year term ends, this "
                    "agreement renews automatically for further terms of "
                    "one year each unless either party gives 25 days "
                    "written notice before the renewal date that it does "
                    "not want to renew."
                ),
            ],
            number="3.1(b)",
            notes="Automatic renewal with a 25-day opt-out window, below the 30-day threshold.",
        ),
        clause(
            "renewal",
            [
                (
                    "3.2 The term may be extended only if both parties "
                    "agree in writing before the term ends."
                ),
            ],
            number="3.2",
            notes="Extension needs both parties' written agreement; not an automatic renewal.",
        ),
        clause(
            "termination",
            [
                (
                    "4.1 The Disclosing Party may end this agreement at "
                    "any time by giving 30 days written notice to the "
                    "Receiving Party."
                ),
            ],
            number="4.1",
            heading_line="4. Ending the agreement",
            heading="Ending the agreement",
            notes="One-party ending with 30 days written notice (LP-01 within-less pair).",
        ),
        clause(
            "termination",
            [
                (
                    "4.2 The Receiving Party may end this agreement at "
                    "any time if the Disclosing Party shares its "
                    "Confidential Information with a competitor, with no "
                    "notice needed."
                ),
            ],
            number="4.2",
            notes="One-party ending with no notice period stated.",
        ),
        clause(
            "payment",
            [
                (
                    "5.1 The Receiving Party must pay the Disclosing "
                    "Party a fee of NZD 8,000 for the work. The total "
                    "amount payable in any month must not exceed NZD "
                    "12,000."
                ),
            ],
            number="5.1",
            heading_line="5. Payment",
            heading="Payment",
            notes="Fee with no timing pattern; the monthly figure is a payment cap, not a liability cap.",
        ),
        clause(
            "liability_cap",
            [
                ("6.1 Neither party is liable for any loss caused by a third party."),
            ],
            number="6.1",
            heading_line="6. Limit on liability",
            heading="Limit on liability",
            notes="Cap clause with no stated amount and no exclusion pattern.",
        ),
        clause(
            "indemnity",
            [
                (
                    "7.1 The Receiving Party must indemnify the "
                    "Disclosing Party against any and all losses, claims "
                    "and costs howsoever arising from any breach of this "
                    "agreement, whether direct or indirect."
                ),
            ],
            number="7.1",
            heading_line="7. Indemnity",
            heading="Indemnity",
            notes="Broad indemnity trigger with no cap and no cross-reference to the cap clause.",
            span_page_break=True,
        ),
        clause(
            "ip",
            [
                (
                    "8.1 The Disclosing Party owns all rights in the "
                    "reports and documents made under this agreement."
                ),
            ],
            number="8.1",
            heading_line="8. Intellectual property",
            heading="Intellectual property",
            notes="Created-work ownership with no pre-existing-material pattern.",
        ),
        clause(
            "governing_law",
            [
                ("9.1 This agreement is governed by the laws of New Zealand."),
            ],
            number="9.1",
            heading_line="9. Governing law",
            heading="Governing law",
            notes="Governing law named with no forum.",
        ),
        clause(
            "governing_law",
            [
                (
                    "9.2 The courts of Wellington have exclusive "
                    "jurisdiction over any dispute under this agreement."
                ),
            ],
            number="9.2",
            notes="Governing-law forum (Wellington) differs from the dispute forum (Auckland).",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.3 If a dispute arises, the parties must first try "
                    "to settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Auckland under the "
                    "rules of the New Zealand Dispute Resolution Centre."
                ),
            ],
            number="9.3",
        ),
        clause(
            "governing_law",
            [
                (
                    "9.4 The courts of Auckland have jurisdiction over "
                    "any dispute under this agreement."
                ),
            ],
            number="9.4",
            notes="Governing-law forum (Auckland) matches the dispute forum (Auckland).",
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 Either party may assign its rights and duties "
                    "under this agreement to any other person, and may do "
                    "so without the consent of the other party."
                ),
            ],
            number="10.1",
            heading_line="10. Assignment",
            heading="Assignment",
        ),
        clause(
            "force_majeure",
            [
                (
                    "11.1 If a flood, fire or government order stops a "
                    "party from performing, that party is not liable for "
                    "the delay while the event goes on. If the event lasts "
                    "more than 60 days, either party may end this "
                    "agreement."
                ),
            ],
            number="11.1",
            heading_line="11. Events outside a party's control",
            heading="Events outside a party's control",
            notes="Ending right inside an events-outside-control span (B-03 / F-10).",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 Any notice to end this agreement must be given "
                    "in writing and takes effect 14 days after it is sent."
                ),
            ],
            number="12.1",
            heading_line="12. Notices",
            heading="Notices",
            notes="No address or method pattern; 14-day effectiveness (LP-01 within-less pair).",
        ),
        clause(
            "data_protection",
            [
                (
                    "13.1 Each party must keep personal information safe "
                    "and must tell the other party within 48 hours if "
                    "personal information is lost or shared without "
                    "permission."
                ),
            ],
            number="13.1",
            heading_line="13. Personal information",
            heading="Personal information",
            notes="Data-protection duty, not a confidentiality-survival duty; 48-hour notice (LP-01 hour pair).",
        ),
        clause(
            "other",
            [
                (
                    "14.1 Each party bears its own costs of negotiating "
                    "and signing this agreement."
                ),
            ],
            number="14.1",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "termination",
            [
                (
                    "15.1 If the Receiving Party fails to keep the "
                    "Confidential Information secret, the Disclosing Party "
                    "may end this agreement at once by giving written "
                    "notice, and no time to fix the failure applies."
                ),
            ],
            number="15.1",
            heading_line="15. Ending for breach",
            heading="Ending for breach",
            notes=(
                "Ending for breach with no cure-period pattern (m3b-"
                "termination_rights-04); appended pre-freeze to restore "
                "TEST termination_rights support after the TR-01 "
                "second-condition correction."
            ),
        ),
    ],
    "risk_annotations": [
        {
            "category": "confidentiality_survival",
            "clauses": [1],
            "severity": "medium",
            "note": (
                "Confidentiality duty with no survival pattern and no "
                "survival clause listing it (m3b-"
                "confidentiality_survival-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [2],
            "severity": "low",
            "note": (
                "Confidentiality duty runs for nine months only, below the "
                "one-year threshold (m3b-confidentiality_survival-02)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [4],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all "
                "(m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [5],
            "severity": "high",
            "note": (
                "Automatic renewal with a 25-day opt-out window, below the "
                "30-day threshold (m3b-auto_renewal-02)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [8],
            "severity": "medium",
            "note": (
                "Exit right with no notice-period pattern and no "
                "'immediate' phrase (m3b-termination_rights-02). The "
                "Receiving Party's exit is matched by the Disclosing "
                "Party's exit in clause 4.1, so no one-sided-exit "
                "candidate arises (m3b-termination_rights-01 second "
                "condition)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [9],
            "severity": "medium",
            "note": ("Fee stated with no timing pattern (m3b-payment_terms-01)."),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [10],
            "severity": "medium",
            "note": (
                "Cap clause with no stated amount and no exclusion pattern "
                "(m3b-liability_cap-01)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [10, 11],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [11],
            "severity": "high",
            "note": (
                "Broad indemnity trigger ('any and all losses', "
                "'howsoever arising', 'whether direct or indirect') with "
                "no limiting pattern (m3b-indemnity_scope-01). The "
                "indemnity is also one-sided as written: the Disclosing "
                "Party is the only indemnified party and no reciprocal "
                "indemnity clause exists in this version (m3b-"
                "indemnity_scope-03)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [11, 10],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to "
                "the liability-cap clause (m3b-indemnity_scope-02)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [12],
            "severity": "medium",
            "note": (
                "Created-work ownership with no pre-existing-material "
                "pattern (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [13],
            "severity": "low",
            "note": ("Governing law named with no forum (m3b-governing_law-02)."),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [14, 15],
            "severity": "high",
            "note": (
                "Governing-law clause names the courts of Wellington while "
                "the dispute clause names arbitration in Auckland (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [17],
            "severity": "high",
            "note": (
                "Assignment with no restriction pattern and no "
                "change-of-control pattern (m3b-change_of_control-01)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [7, 19],
            "severity": "high",
            "note": (
                "Same ending-notice duty given as 30 days in clause 4.1 "
                "and 14 days in clause 12.1, neither worded 'within' "
                "(m3b-limitation_period-01, within-less shape)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [2, 20],
            "severity": "high",
            "note": (
                "Same leak-notice duty given as 72 hours in clause 2.2 and "
                "48 hours in clause 13.1 (m3b-limitation_period-01, "
                "hour-denominated shape)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [19],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [22],
            "severity": "medium",
            "note": (
                "Ending for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 0,
            "category": "ip_ownership",
            "note": ("Definitions clause; defines terms only, so no IP candidate."),
        },
        {
            "clause": 3,
            "category": "termination_rights",
            "note": (
                "Term clause states duration only; no exit right, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 3,
            "category": "auto_renewal",
            "note": (
                "Term clause states duration only; no renewal language at "
                "all, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 6,
            "category": "auto_renewal",
            "note": (
                "Extension needs both parties' written agreement; not an "
                "automatic renewal, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 9,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (NZD 12,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 16,
            "category": "governing_law",
            "note": (
                "Governing-law clause names the courts of Auckland, the "
                "same forum as the dispute clause (Auckland arbitration), "
                "so no governing-law candidate."
            ),
        },
        {
            "clause": 18,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
        {
            "clause": 20,
            "category": "confidentiality_survival",
            "note": (
                "Data-protection duty (keep personal information safe, "
                "48-hour notice), not a confidentiality-survival duty, so "
                "no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 21,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 7,
            "category": "termination_rights",
            "note": (
                "Ending clause naming the Disclosing Party's exit in "
                "clause 4.1, but clause 4.2 names the Receiving Party's "
                "exit right, so per the design's second condition no "
                "one-sided-exit candidate arises; 30 days written notice "
                "is stated, so no no-notice candidate either."
            ),
        },
        {
            "clause": 18,
            "category": "indemnity_scope",
            "note": (
                "Events-outside-control span: a party is not liable for "
                "delay while the event goes on, but no party covers the "
                "other party's loss, so no indemnity candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Queenstown Ventures Limited: ____________________  Date: __________",
        "Signed for Invercargill Advisory Limited: ____________________  Date: __________",
    ],
}


# --- T2: service agreement (DOCX, flowing text, 1.1(a) sub-clauses, TEST) --
# Palmerston North Transport Ltd (Customer) / New Plymouth Maintenance
# Ltd (Service Provider). Carries the TEST renewal-as-term upstream
# error (clause 2.1(a), "notice of non-renewal" in different wording
# from D2), the critical cap+indemnity+fees triple (clauses 5.1/5.2/
# 4.1), the NZD + bare-AUD two-currency pair, and a CoC-02 positive
# (clause 8.1, evidence pair (8.1, 3.2)).

SERVICE_02 = {
    "id": "m3b-r1-service-02",
    "split": "test",
    "kind": "docx",
    "contract_type": "service",
    "numbering_scheme": "numbered-1.1a",
    "title": "SERVICE AGREEMENT",
    "parties": (
        "Between Palmerston North Transport Limited (the Customer) and "
        "New Plymouth Maintenance Limited (the Service Provider)."
    ),
    "preamble": [
        (
            "This agreement is made on 20 August 2029 between the "
            "Customer and the Service Provider. The Customer has asked "
            "the Service Provider to look after its fleet of delivery "
            "trucks, and the Service Provider has agreed to provide "
            "those maintenance services on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Services" means the planned maintenance, repair '
                    "and checking of the Customer's delivery trucks as "
                    'described in schedule 1. "Deliverables" means the '
                    "maintenance reports and checking certificates made "
                    "under this agreement."
                ),
            ],
            number="1.1",
            heading_line="1. Definitions",
            heading="Definitions",
        ),
        clause(
            "term",
            [
                ("2.1 The term of this agreement is four years from 1 July 2029."),
            ],
            number="2.1",
            heading_line="2. Term and renewal",
            heading="Term and renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "2.1(a) The term of this agreement is four years from "
                    "1 July 2029. When the four-year term runs out, this "
                    "agreement renews automatically for another year at a "
                    "time unless a party gives the other party a written "
                    "notice of non-renewal no later than 10 days before "
                    "the term runs out."
                ),
            ],
            number="2.1(a)",
            secondary="term",
            notes=(
                "Gold label is renewal by operative effect (the operative "
                "content is the automatic extension); the heading says "
                "'Term and renewal' and the body leads with duration, so "
                "term is the rival (02 §3.4 heading/body mismatch, F-01). "
                "The segmenter is expected to label this span term."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "2.1(b) The cover for each truck renews automatically "
                    "for further periods of 12 months each, unless either "
                    "party gives at least 45 days' written notice before "
                    "the renewal date that it does not want to renew."
                ),
            ],
            number="2.1(b)",
            notes="Clean automatic renewal: 45-day written opt-out ('days'' shape).",
        ),
        clause(
            "termination",
            [
                (
                    "3.1 If either party is in breach of this agreement, "
                    "the other party has the right to terminate this "
                    "agreement by giving 30 days written notice. The "
                    "party in breach must pay for all work done up to the "
                    "end date."
                ),
            ],
            number="3.1",
            heading_line="3. Ending the agreement",
            heading="Ending the agreement",
            notes=(
                "Ending for breach with no cure-period pattern. Worded "
                "'has the right to terminate' rather than 'may end', so "
                "it does not block the change-of-control rule in clause "
                "8.1 (docs/m3/15 §5)."
            ),
        ),
        clause(
            "termination",
            [
                (
                    "3.2 Either party has the right to terminate this "
                    "agreement at any time by giving the other party 30 "
                    "days written notice. If the Customer terminates this "
                    "agreement under this clause 3.2, it must pay for all "
                    "work done up to the end date."
                ),
            ],
            number="3.2",
            notes="Clean two-sided ending with notice and payment for work done.",
        ),
        clause(
            "payment",
            [
                (
                    "4.1 The Customer must pay the Service Provider a fee "
                    "of NZD 264,000 a year for the services, payable in "
                    "monthly parts within 14 days after the invoice date. "
                    "If payment is more than 14 days late, the Service "
                    "Provider may charge interest of 1% per month on the "
                    "unpaid amount."
                ),
            ],
            number="4.1",
            heading_line="4. Payment",
            heading="Payment",
            notes="Clean payment clause: annual fee figure with timing and a late-payment consequence.",
        ),
        clause(
            "payment",
            [
                (
                    "4.2 The Customer must pay the Service Provider back "
                    "for spare parts and materials used in the services. "
                    "Those costs are billed in AUD and the Customer must "
                    "pay each such bill in full. The Service Provider may "
                    "set off any amount it owes the Customer against any "
                    "amount the Customer owes it, with no limit."
                ),
            ],
            number="4.2",
            notes=(
                "Costs billed in AUD (bare currency, no AUD figure) while "
                "fees are in NZD, with no conversion pattern; set-off "
                "with no stated limit."
            ),
        ),
        clause(
            "liability_cap",
            [
                (
                    "5.1 Neither party's total liability under this "
                    "agreement is more than NZD 45,000."
                ),
            ],
            number="5.1",
            heading_line="5. Limit on liability",
            heading="Limit on liability",
            notes="Cap (NZD 45,000) below the annual fees figure (NZD 264,000) with an uncapped indemnity.",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.2 The Service Provider must indemnify the Customer "
                    "against any and all losses, claims and costs "
                    "howsoever arising from any breach of this agreement, "
                    "whether direct or indirect."
                ),
            ],
            number="5.2",
            notes="Broad indemnity trigger with no cap and no cross-reference to the cap clause.",
        ),
        clause(
            "ip",
            [
                (
                    "6.1 The Service Provider owns all rights in the "
                    "maintenance reports and checking certificates made "
                    "under this agreement."
                ),
            ],
            number="6.1",
            heading_line="6. Intellectual property",
            heading="Intellectual property",
            notes="Created-work ownership with no pre-existing-material pattern.",
        ),
        clause(
            "ip",
            [
                (
                    "6.2 The Customer grants the Service Provider a "
                    "licence to use its vehicle records made under this "
                    "agreement."
                ),
            ],
            number="6.2",
            notes="Licence grant with no scope pattern.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.1 Each party must keep the other party's price "
                    "lists confidential and must keep doing so for eight "
                    "months after this agreement ends. This duty does not "
                    "apply to information that is already public."
                ),
            ],
            number="7.1",
            heading_line="7. Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.2 Each party must keep the other party's customer "
                    "names confidential and must keep doing so for two "
                    "years after this agreement ends."
                ),
            ],
            number="7.2",
            notes="Two-year survival with no exceptions pattern.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.3 Each party must keep the other party's business "
                    "plans confidential and must keep doing so for three "
                    "years after this agreement ends. This duty does not "
                    "apply to information that is already public or that "
                    "must be shared by law."
                ),
            ],
            number="7.3",
        ),
        clause(
            "assignment",
            [
                (
                    "8.1 If the Customer's ownership changes, the Service "
                    "Provider must be told at once, but the Service "
                    "Provider has no right to end this agreement because "
                    "of the change."
                ),
            ],
            number="8.1",
            heading_line="8. Assignment",
            heading="Assignment",
            notes=(
                "Change of control with no exit right for the other party. "
                "No termination clause in this agreement states 'may end' "
                "or 'may terminate', so no exit right is found in a "
                "termination clause of the same version. Evidence pair is "
                "(8.1, 3.2) — the last non-excluded termination clause "
                "the rule checks (docs/m3/15 §5)."
            ),
        ),
        clause(
            "assignment",
            [
                (
                    "8.2 Neither party may assign its rights or duties "
                    "under this agreement to any other person without the "
                    "other party's written consent."
                ),
            ],
            number="8.2",
            notes="Assignment needs the other party's written consent (restriction stated adjacently).",
        ),
        clause(
            "governing_law",
            [
                (
                    "9.1 This agreement is governed by the laws of New "
                    "Zealand. The courts of Wellington have exclusive "
                    "jurisdiction over any dispute under this agreement."
                ),
            ],
            number="9.1",
            heading_line="9. Governing law",
            heading="Governing law",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.2 If a dispute arises, the parties must first try "
                    "to settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Sydney under the rules "
                    "of the Australian Centre for International Commercial "
                    "Arbitration."
                ),
            ],
            number="9.2",
        ),
        clause(
            "notices",
            [
                (
                    "10.1 Any notice under this agreement must be in "
                    "writing and sent to the address in schedule 2, by "
                    "post or email. A notice sent by post counts as "
                    "received 45 days after posting."
                ),
            ],
            number="10.1",
            heading_line="10. Notices",
            heading="Notices",
            notes="Deemed-received period (45 days) longer than the termination notice period (30 days).",
        ),
        clause(
            "notices",
            [
                (
                    "10.2 Any notice about a fault must be sent to the "
                    "person named in schedule 2."
                ),
            ],
            number="10.2",
            notes="No address or method pattern.",
        ),
        clause(
            "force_majeure",
            [
                (
                    "11.1 If a flood, fire or government order stops a "
                    "party from performing, that party is not liable for "
                    "the delay while the event goes on. If the event lasts "
                    "more than 60 days, either party may end this "
                    "agreement."
                ),
            ],
            number="11.1",
            heading_line="11. Events outside a party's control",
            heading="Events outside a party's control",
            notes="Ending right inside an events-outside-control span (B-03 / F-10).",
        ),
        clause(
            "other",
            [
                (
                    "12.1 Each party bears its own costs of negotiating "
                    "and signing this agreement."
                ),
            ],
            number="12.1",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "payment",
            [
                (
                    "12.2 The Customer must pay the Service Provider a fee "
                    "of NZD 12,000 a year for the hire of the Service "
                    "Provider's tools, within 14 days after the invoice "
                    "date. If the Customer pays late, the Service Provider "
                    "may add interest at 5% a year."
                ),
            ],
            number="12.2",
            notes="Clean fee clause with timing and a late-payment consequence.",
        ),
        clause(
            "governing_law",
            [
                (
                    "12.3 The courts of Sydney have jurisdiction over any "
                    "dispute under this agreement."
                ),
            ],
            number="12.3",
            notes="Courts clause naming the same forum as the dispute clause.",
        ),
    ],
    "risk_annotations": [
        {
            "category": "auto_renewal",
            "clauses": [2],
            "severity": "high",
            "note": (
                "Automatic extension with a 10-day opt-out window, below "
                "the 30-day threshold (m3b-auto_renewal-02), worded as a "
                "'notice of non-renewal'. The span is worded term-heavy, "
                "so the segmenter is expected to label it term and the "
                "auto-renewal rules will miss it end-to-end (upstream error)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "termination_rights",
            "clauses": [4],
            "severity": "medium",
            "note": (
                "Ending for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [7],
            "severity": "low",
            "note": (
                "Set-off with no stated limit or condition pattern (m3b-payment_terms-03)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [6, 7],
            "severity": "medium",
            "note": (
                "Fees in NZD and costs billed in AUD (bare currency, no "
                "AUD figure) with no currency-conversion pattern in "
                "either span (m3b-payment_terms-04)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [8, 9],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [8, 9, 6],
            "severity": "critical",
            "note": (
                "Cap (NZD 45,000) below the payment-clause fees figure "
                "(NZD 264,000 a year), same currency, with an uncapped "
                "indemnity (m3b-liability_cap-04)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [9],
            "severity": "high",
            "note": (
                "Broad indemnity trigger ('any and all losses', "
                "'howsoever arising', 'whether direct or indirect') with "
                "no limiting pattern (m3b-indemnity_scope-01). The "
                "indemnity is also one-sided as written: the Customer is "
                "the only indemnified party and no reciprocal indemnity "
                "clause exists in this version (m3b-indemnity_scope-03)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [9, 8],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to "
                "the liability-cap clause (m3b-indemnity_scope-02)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [10],
            "severity": "medium",
            "note": (
                "Created-work ownership with no pre-existing-material "
                "pattern (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [11],
            "severity": "medium",
            "note": (
                "Licence grant with no scope pattern: no stated purpose, "
                "duration, or limitation phrase (m3b-ip_ownership-02)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [12],
            "severity": "low",
            "note": (
                "Confidentiality duty runs for eight months only, below the "
                "one-year threshold (m3b-confidentiality_survival-02)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [13],
            "severity": "low",
            "note": (
                "Confidentiality duty with a two-year survival and no "
                "exceptions pattern (m3b-confidentiality_survival-03)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [15, 5],
            "severity": "medium",
            "note": (
                "Change of control with no exit right for the other party: "
                "clause 8.1 states the Service Provider has no right to "
                "end the agreement because of the change, and no "
                "termination clause in this agreement states 'may end' or "
                "'may terminate'. Evidence pair is (8.1, 3.2) — the last "
                "non-excluded termination clause (m3b-"
                "change_of_control-02)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [17, 18],
            "severity": "high",
            "note": (
                "Governing-law clause names the courts of Wellington while "
                "the dispute clause names arbitration in Sydney (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [4, 19],
            "severity": "medium",
            "note": (
                "Termination notice period (30 days) shorter than the "
                "notices clause deemed-received period (45 days) (m3b-"
                "limitation_period-02)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [5, 19],
            "severity": "medium",
            "note": (
                "Termination notice period (30 days) shorter than the "
                "notices clause deemed-received period (45 days) (m3b-"
                "limitation_period-02). The rule fires once per "
                "termination clause, so both clause 3.1 and clause 3.2 "
                "are annotated."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [20],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 1,
            "category": "auto_renewal",
            "note": (
                "Term clause states duration only; no renewal language at "
                "all, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 3,
            "category": "auto_renewal",
            "note": (
                "Clean automatic renewal: 45 days' written notice "
                "opt-out, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 5,
            "category": "termination_rights",
            "note": (
                "Ending clause naming both parties' exit rights, with "
                "30 days written notice and payment for work done, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 23,
            "category": "payment_terms",
            "note": (
                "Clean payment clause: fee with timing (within 14 days "
                "after the invoice date) and a late-payment consequence "
                "(interest), so no payment candidate."
            ),
        },
        {
            "clause": 24,
            "category": "governing_law",
            "note": (
                "Courts clause names the courts of Sydney, the same forum "
                "as the dispute clause (Sydney arbitration), so no "
                "governing-law candidate."
            ),
        },
        {
            "clause": 14,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty runs for three years with stated "
                "exceptions (already public, required by law), so no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 16,
            "category": "change_of_control",
            "note": (
                "Assignment needs the other party's written consent "
                "(restriction stated adjacently), so no change-of-control "
                "candidate."
            ),
        },
        {
            "clause": 21,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
        {
            "clause": 22,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [
        {
            "clause": 2,
            "segmented_label": "term",
            "note": (
                "Gold renewal (clause 2.1(a)) worded term-heavy: the "
                "segmenter is expected to label it term, so the "
                "auto-renewal rules miss it end-to-end."
            ),
        }
    ],
    "trailer": [
        "Signed for Palmerston North Transport Limited: ____________________  Date: __________",
        "Signed for New Plymouth Maintenance Limited: ____________________  Date: __________",
    ],
}


# --- T3: supply agreement (DOCX, flowing text, numbered 1./1.1, TEST) --
# Dunedin Foods Ltd (Buyer) / Timaru Produce Ltd (Supplier). Carries
# the TEST delivery-as-payment upstream error (clause 2.1, heading
# "Delivery and payment" with price/payable language), the "levy"
# fee wording (clause 4.1), the month-end timing hard negative
# (clause 14.2), and the IP-03 conflicting-ownership pair (clauses
# 9.1/9.2, delivery dockets).

SUPPLY_02 = {
    "id": "m3b-r1-supply-02",
    "split": "test",
    "kind": "docx",
    "contract_type": "supply",
    "numbering_scheme": "numbered-1.1",
    "title": "SUPPLY AGREEMENT",
    "parties": (
        "Between Dunedin Foods Limited (the Buyer) and Timaru Produce "
        "Limited (the Supplier)."
    ),
    "preamble": [
        (
            "This agreement is made on 3 September 2029 between the "
            "Buyer and the Supplier. The Buyer wants the Supplier to "
            "supply it with fresh produce, and the Supplier has agreed "
            "to supply those goods on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Goods" means the fresh produce listed in '
                    'schedule 1. "Delivery Date" means a date in schedule '
                    "1 on which the Supplier must deliver the goods."
                ),
            ],
            number="1.1",
            heading_line="1. Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 Delivery and payment. The price for each delivery "
                    "is NZD 28,000, payable on delivery. The Supplier must "
                    "deliver the goods to the Buyer's Dunedin warehouse by "
                    "the dates in schedule 1."
                ),
            ],
            number="2.1",
            heading_line="2. Delivery and payment",
            heading="Delivery and payment",
            secondary="payment",
            notes=(
                "Gold label is delivery by operative effect (the operative "
                "content is the delivery duty); the heading says 'Delivery "
                "and payment' and the body leads with price and payment "
                "language, so payment is the rival (02 §3.4 heading/body "
                "mismatch, F-01). The segmenter is expected to label this "
                "span payment."
            ),
        ),
        clause(
            "term",
            [
                ("3.1 The term of this agreement is three years from 1 October 2029."),
            ],
            number="3.1",
            heading_line="3. Term and renewal",
            heading="Term and renewal",
            notes="Term clause states duration only; no renewal language at all.",
        ),
        clause(
            "renewal",
            [
                (
                    "3.2 This agreement renews automatically for further "
                    "terms of one year each unless either party gives "
                    "written notice that it does not want to renew."
                ),
            ],
            number="3.2",
            notes=(
                "Automatic renewal with no opt-out period stated at all. "
                "Single sentence, so the segmenter's DOCX heading takes "
                "the whole clause (heading-strip shape, DOCX variant)."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "3.3 The term renews automatically for further "
                    "periods of one year each unless either party gives 45 "
                    "days notice before the renewal date that it does not "
                    "want to renew."
                ),
            ],
            number="3.3",
            notes="Automatic renewal with a 45-day opt-out and no written-notice method.",
        ),
        clause(
            "renewal",
            [
                (
                    "3.4 The term may be extended only if both parties "
                    "agree in writing before the term ends."
                ),
            ],
            number="3.4",
            notes="Extension needs both parties' written agreement; not an automatic renewal.",
        ),
        clause(
            "payment",
            [
                (
                    "4.1 The Buyer must pay the Supplier a levy of NZD "
                    "2,500 each quarter for the use of the Supplier's "
                    "cold store."
                ),
            ],
            number="4.1",
            heading_line="4. Payment",
            heading="Payment",
            notes="Fee worded as a 'levy' with no timing pattern.",
        ),
        clause(
            "payment",
            [
                (
                    "4.2 If the Buyer pays late, the Supplier may add a "
                    "late fee to the next invoice. The total amount "
                    "payable in any month must not exceed NZD 30,000."
                ),
            ],
            number="4.2",
            notes="Late-payment phrase with no consequence pattern; the monthly figure is a payment cap, not a liability cap.",
        ),
        clause(
            "payment",
            [
                (
                    "4.3 The Buyer must pay the Supplier back for "
                    "packaging used in the deliveries. Those costs are "
                    "billed in USD and the Buyer must pay each such bill "
                    "in full."
                ),
            ],
            number="4.3",
            notes="Costs billed in USD (bare currency, no USD figure) while the levy is in NZD.",
        ),
        clause(
            "payment",
            [
                (
                    "4.4 The Buyer must pay the Supplier for the goods "
                    "within 14 days after the invoice date. If payment is "
                    "more than 14 days late, the Supplier may charge "
                    "interest of 1% per month on the unpaid amount. The "
                    "total amount payable for any delivery must not exceed "
                    "NZD 28,000."
                ),
            ],
            number="4.4",
            notes="Clean payment clause: timing and a late-payment consequence; the per-delivery figure is a payment cap, not a liability cap.",
        ),
        clause(
            "liability_cap",
            [
                ("5.1 Neither party is liable for any loss caused by a third party."),
            ],
            number="5.1",
            heading_line="5. Limit on liability",
            heading="Limit on liability",
            notes="Cap clause with no stated amount and no exclusion pattern.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "5.2 The Supplier's total liability under this "
                    "agreement is no more than NZD 40,000, except for loss "
                    "of business reputation."
                ),
            ],
            number="5.2",
            notes="Exclusion names an unrecognised category (loss of business reputation).",
        ),
        clause(
            "liability_cap",
            [
                (
                    "5.3 Neither party's total liability under this "
                    "agreement is more than NZD 40,000. This cap does not "
                    "apply to loss caused by wilful misconduct."
                ),
            ],
            number="5.3",
            notes="Cap with a stated amount and a recognised carve-out.",
        ),
        clause(
            "indemnity",
            [
                (
                    "6.1 The Supplier must indemnify the Buyer against "
                    "any and all losses, claims and costs howsoever "
                    "arising from any breach of this agreement, whether "
                    "direct or indirect."
                ),
            ],
            number="6.1",
            heading_line="6. Indemnity",
            heading="Indemnity",
            notes="Broad indemnity trigger with no cap and no cross-reference to the cap clause.",
        ),
        clause(
            "indemnity",
            [
                (
                    "6.2 The Supplier must indemnify the Buyer against "
                    "losses from a third-party claim that the goods "
                    "infringe that party's rights, up to NZD 40,000 under "
                    "clause 5.2, as long as the Buyer tells the Supplier "
                    "promptly and lets the Supplier run the defence."
                ),
            ],
            number="6.2",
            notes="Capped indemnity with a cross-reference to the cap clause.",
        ),
        clause(
            "termination",
            [
                (
                    "7.1 The Supplier may end this agreement at any time "
                    "by giving 30 days written notice to the Buyer."
                ),
            ],
            number="7.1",
            heading_line="7. Ending the agreement",
            heading="Ending the agreement",
            notes="One-party ending with 30 days written notice (LP-01 within-less pair).",
        ),
        clause(
            "termination",
            [
                (
                    "7.2 The Buyer may end this agreement at any time if "
                    "the Supplier fails to deliver the goods, with no "
                    "notice needed."
                ),
            ],
            number="7.2",
            notes="One-party ending with no notice period stated.",
        ),
        clause(
            "termination",
            [
                (
                    "7.3 Either party may end this agreement at any time "
                    "by giving the other party 30 days written notice. If "
                    "the Buyer ends this agreement under this clause 7.3, "
                    "it must pay for all goods delivered up to the end date."
                ),
            ],
            number="7.3",
            notes="Clean two-sided ending with notice and payment for goods delivered.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "8.1 Each party must keep the other party's price "
                    "lists secret and must not share them with anyone "
                    "outside its own staff who need them for this "
                    "agreement."
                ),
            ],
            number="8.1",
            heading_line="8. Confidentiality",
            heading="Confidentiality",
            notes="Bare confidentiality duty: no survival duration stated.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "8.2 Each party must keep the other party's customer "
                    "names confidential and must keep doing so for seven "
                    "months after this agreement ends. This duty does not "
                    "apply to information that is already public."
                ),
            ],
            number="8.2",
            notes="Seven-month survival; below the one-year threshold.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "8.3 Each party must keep the other party's business "
                    "plans confidential and must keep doing so for three "
                    "years after this agreement ends. This duty does not "
                    "apply to information that is already public or that "
                    "must be shared by law."
                ),
            ],
            number="8.3",
        ),
        clause(
            "ip",
            [
                (
                    "9.1 The Supplier owns all rights in the delivery "
                    "dockets and product lists made under this agreement."
                ),
            ],
            number="9.1",
            heading_line="9. Intellectual property",
            heading="Intellectual property",
            notes="Created-work ownership with no pre-existing-material pattern.",
        ),
        clause(
            "ip",
            [
                (
                    "9.2 The Buyer owns all rights in the delivery "
                    "dockets made under this agreement."
                ),
            ],
            number="9.2",
            notes="Conflicting ownership claim over the same work (delivery dockets).",
        ),
        clause(
            "ip",
            [
                (
                    "9.3 The Supplier keeps ownership of its product "
                    "designs made before this agreement. The Buyer owns "
                    "the shop displays it makes for its own stores."
                ),
            ],
            number="9.3",
            notes="Ownership split by subject matter and by time (pre-existing designs kept).",
        ),
        clause(
            "governing_law",
            [
                ("10.1 This agreement is governed by the laws of New Zealand."),
            ],
            number="10.1",
            heading_line="10. Governing law",
            heading="Governing law",
            notes="Governing law named with no forum.",
        ),
        clause(
            "governing_law",
            [
                (
                    "10.2 The courts of Christchurch have exclusive "
                    "jurisdiction over any dispute under this agreement."
                ),
            ],
            number="10.2",
            notes="Governing-law forum (Christchurch) differs from the dispute forum (Melbourne).",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "10.3 If a dispute arises, the parties must first try "
                    "to settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Melbourne under the "
                    "rules of the Australian Centre for International "
                    "Commercial Arbitration."
                ),
            ],
            number="10.3",
        ),
        clause(
            "governing_law",
            [
                (
                    "10.4 The courts of Melbourne have jurisdiction over "
                    "any dispute under this agreement."
                ),
            ],
            number="10.4",
            notes="Governing-law forum (Melbourne) matches the dispute forum (Melbourne).",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "10.5 Any dispute must be settled by arbitration in "
                    "Melbourne under the rules of the Australian Centre "
                    "for International Commercial Arbitration."
                ),
            ],
            number="10.5",
            notes="Second dispute clause naming the same forum (Melbourne).",
        ),
        clause(
            "assignment",
            [
                (
                    "11.1 Either party may assign its rights and duties "
                    "under this agreement to any other person, and may do "
                    "so without the consent of the other party."
                ),
            ],
            number="11.1",
            heading_line="11. Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "11.2 Neither party may assign its rights or duties "
                    "under this agreement to any other person without the "
                    "other party's written consent."
                ),
            ],
            number="11.2",
            notes="Assignment needs the other party's written consent (restriction stated adjacently).",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 Any notice to end this agreement must be given "
                    "in writing and takes effect 7 days after it is sent."
                ),
            ],
            number="12.1",
            heading_line="12. Notices",
            heading="Notices",
            notes="No address or method pattern; 7-day effectiveness (LP-01 within-less pair).",
        ),
        clause(
            "notices",
            [
                (
                    "12.2 Any notice under this agreement must be in "
                    "writing and sent to the address in schedule 2, by "
                    "post or email. A notice sent by post counts as "
                    "received 5 days after posting."
                ),
            ],
            number="12.2",
            notes="Notices clause states an address (schedule 2) and a method (post or email).",
        ),
        clause(
            "notices",
            [
                (
                    "12.3 Any notice about a delivery problem must be "
                    "sent to the Supplier's Dunedin office by email."
                ),
            ],
            number="12.3",
            notes="Notices clause states an address (Dunedin office) and a method (email).",
        ),
        clause(
            "force_majeure",
            [
                (
                    "13.1 If a flood, fire or government order stops a "
                    "party from performing, that party is not liable for "
                    "the delay while the event goes on. If the event lasts "
                    "more than 60 days, either party may end this "
                    "agreement."
                ),
            ],
            number="13.1",
            heading_line="13. Events outside a party's control",
            heading="Events outside a party's control",
            notes="Ending right inside an events-outside-control span (B-03 / F-10).",
        ),
        clause(
            "other",
            [
                (
                    "14.1 Each party bears its own costs of negotiating "
                    "and signing this agreement."
                ),
            ],
            number="14.1",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "payment",
            [
                (
                    "14.2 The Buyer must pay the Supplier a fee of NZD "
                    "5,000 within 14 days after the end of each month for "
                    "the cold-store space used in that month."
                ),
            ],
            number="14.2",
            notes=(
                "Month-end timing: a fee with a timing pattern ('within 14 "
                "days after the end of each month'), so no payment "
                "candidate arises — the rule's timing patterns miss this "
                "shape and it is a known PT-01 FP (docs/m3/14 §7)."
            ),
        ),
        clause(
            "termination",
            [
                (
                    "15.1 The Supplier may end this agreement at once if "
                    "the Buyer fails to pay any amount when due. The "
                    "Supplier must give written notice, and no time to fix "
                    "the failure applies. If the Supplier ends this "
                    "agreement under this clause, the Buyer must pay all "
                    "fees for the rest of the term."
                ),
            ],
            number="15.1",
            heading_line="15. Ending for non-payment",
            heading="Ending for non-payment",
            notes=(
                "Ending for non-payment with no cure-period pattern "
                "(m3b-termination_rights-04) and a one-sided payment "
                "consequence (m3b-termination_rights-03); appended "
                "pre-freeze to restore TEST termination_rights support "
                "after the TR-01 second-condition correction."
            ),
        ),
    ],
    "risk_annotations": [
        {
            "category": "auto_renewal",
            "clauses": [3],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all "
                "(m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [4],
            "severity": "low",
            "note": (
                "Automatic renewal with a 45-day opt-out and no "
                "written-notice method (m3b-auto_renewal-03)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [6],
            "severity": "medium",
            "note": (
                "Fee worded as a 'levy' with no timing pattern (m3b-payment_terms-01)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [7],
            "severity": "medium",
            "note": (
                "Late-payment phrase with no consequence pattern (m3b-payment_terms-02)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [6, 8],
            "severity": "medium",
            "note": (
                "Levy in NZD and costs billed in USD (bare currency, no "
                "USD figure) with no currency-conversion pattern in "
                "either span (m3b-payment_terms-04)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [10],
            "severity": "medium",
            "note": (
                "Cap clause with no stated amount and no exclusion pattern "
                "(m3b-liability_cap-01)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [11],
            "severity": "low",
            "note": (
                "Cap amount with an exclusion naming an unrecognised "
                "category (loss of business reputation) (m3b-"
                "liability_cap-02)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [10, 13],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [11, 13],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03). "
                "The rule fires once per cap clause, so clauses 5.1, 5.2 "
                "and 5.3 are each annotated against the first uncapped "
                "indemnity."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [12, 13],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [13],
            "severity": "high",
            "note": (
                "Broad indemnity trigger ('any and all losses', "
                "'howsoever arising', 'whether direct or indirect') with "
                "no limiting pattern (m3b-indemnity_scope-01). The "
                "indemnity is also one-sided as written: the Buyer is the "
                "only indemnified party and no reciprocal indemnity "
                "clause exists in this version (m3b-indemnity_scope-03)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [13, 12],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to "
                "the liability-cap clause (m3b-indemnity_scope-02). "
                "Evidence pair is (6.1, 5.3) — the last cap clause the "
                "rule checks."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [16],
            "severity": "medium",
            "note": (
                "Exit right with no notice-period pattern and no "
                "'immediate' phrase (m3b-termination_rights-02). The "
                "Buyer's exit is matched by the Supplier's exit in clause "
                "7.1, so no one-sided-exit candidate arises (m3b-"
                "termination_rights-01 second condition)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [18],
            "severity": "medium",
            "note": (
                "Confidentiality duty with no survival pattern and no "
                "survival clause listing it (m3b-"
                "confidentiality_survival-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [19],
            "severity": "low",
            "note": (
                "Confidentiality duty runs for seven months only, below the "
                "one-year threshold (m3b-confidentiality_survival-02)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [21],
            "severity": "medium",
            "note": (
                "Created-work ownership with no pre-existing-material "
                "pattern (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [21, 22],
            "severity": "high",
            "note": (
                "Conflicting ownership claims over the same work "
                "(delivery dockets): the Supplier owns them under clause "
                "9.1 and the Buyer owns them under clause 9.2 (m3b-"
                "ip_ownership-03)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [24],
            "severity": "low",
            "note": ("Governing law named with no forum (m3b-governing_law-02)."),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [25, 26],
            "severity": "high",
            "note": (
                "Governing-law clause names the courts of Christchurch "
                "while the dispute clause names arbitration in Melbourne "
                "(m3b-governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [29],
            "severity": "high",
            "note": (
                "Assignment with no restriction pattern and no "
                "change-of-control pattern (m3b-change_of_control-01)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [15, 31],
            "severity": "high",
            "note": (
                "Same ending-notice duty given as 30 days in clause 7.1 "
                "and 7 days in clause 12.1, neither worded 'within' "
                "(m3b-limitation_period-01, within-less shape)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [31],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [22],
            "severity": "medium",
            "note": (
                "Ownership of created work (delivery dockets) stated with "
                "no pattern for pre-existing material (m3b-ip_ownership-01). "
                "The same work is also the subject of the IP-03 pair "
                "(clauses 9.1 and 9.2); the single-clause and pair "
                "annotations are different clause sets."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [14],
            "severity": "medium",
            "note": (
                "One-sided indemnity (the Supplier covers the Buyer) with "
                "no reciprocal indemnity in the opposite direction (m3b-"
                "indemnity_scope-03). The cap and conditions on the "
                "clause do not change the one-sided beneficiary pattern, "
                "which is the design's letter."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [37],
            "severity": "medium",
            "note": (
                "Ending for non-payment with no cure-period pattern "
                "(m3b-termination_rights-04). The ending also carries a "
                "one-sided payment consequence: if the Supplier ends the "
                "agreement under this clause, the Buyer must pay all fees "
                "for the rest of the term (m3b-termination_rights-03)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 0,
            "category": "ip_ownership",
            "note": ("Definitions clause; defines terms only, so no IP candidate."),
        },
        {
            "clause": 2,
            "category": "auto_renewal",
            "note": (
                "Term clause states duration only; no renewal language at "
                "all, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 5,
            "category": "auto_renewal",
            "note": (
                "Extension needs both parties' written agreement; not an "
                "automatic renewal, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 7,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (NZD 30,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 9,
            "category": "payment_terms",
            "note": (
                "Clean payment clause: fee with timing (within 14 days "
                "after the invoice date) and a late-payment consequence "
                "(interest), so no payment candidate."
            ),
        },
        {
            "clause": 9,
            "category": "liability_cap",
            "note": (
                "A per-delivery fee cap (NZD 28,000) is a payment cap, not "
                "a liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 14,
            "category": "liability_cap",
            "note": (
                "A cap on an indemnity (NZD 40,000) limits the indemnity, "
                "not the Supplier's total liability, so no liability-cap "
                "candidate."
            ),
        },
        {
            "clause": 17,
            "category": "termination_rights",
            "note": (
                "Ending clause naming both parties' exit rights, with "
                "30 days written notice and payment for goods delivered, "
                "so no termination candidate."
            ),
        },
        {
            "clause": 20,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty runs for three years with stated "
                "exceptions (already public, required by law), so no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 23,
            "category": "ip_ownership",
            "note": (
                "Ownership split by subject matter and time: product "
                "designs made before the agreement kept by the Supplier, "
                "shop displays owned by the Buyer. The pre-existing "
                "pattern is present, so no IP-01 candidate; the split is "
                "by subject, so no IP-03 candidate."
            ),
        },
        {
            "clause": 27,
            "category": "governing_law",
            "note": (
                "Governing-law clause names the courts of Melbourne, the "
                "same forum as the dispute clause (Melbourne "
                "arbitration), so no governing-law candidate."
            ),
        },
        {
            "clause": 28,
            "category": "governing_law",
            "note": (
                "Second dispute clause names the same forum (Melbourne "
                "arbitration); with no governing-law forum mismatch, no "
                "governing-law candidate arises from this clause."
            ),
        },
        {
            "clause": 30,
            "category": "change_of_control",
            "note": (
                "Assignment needs the other party's written consent "
                "(restriction stated adjacently), so no change-of-control "
                "candidate."
            ),
        },
        {
            "clause": 32,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (schedule 2) and a "
                "method (post or email), so no limitation-period candidate."
            ),
        },
        {
            "clause": 33,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (Dunedin office) and a "
                "method (email), so no limitation-period candidate."
            ),
        },
        {
            "clause": 34,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
        {
            "clause": 35,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 36,
            "category": "payment_terms",
            "note": (
                "Fee with month-end timing ('within 14 days after the end "
                "of each month'), so no payment candidate arises by the "
                "design's letter — the rule's timing patterns miss this "
                "shape and it is a known PT-01 FP (docs/m3/14 §7)."
            ),
        },
        {
            "clause": 15,
            "category": "termination_rights",
            "note": (
                "Ending clause naming the Supplier's exit in clause 7.1, "
                "but clause 7.2 names the Buyer's exit right, so per the "
                "design's second condition no one-sided-exit candidate "
                "arises; 30 days written notice is stated, so no "
                "no-notice candidate either."
            ),
        },
        {
            "clause": 34,
            "category": "indemnity_scope",
            "note": (
                "Events-outside-control span: a party is not liable for "
                "delay while the event goes on, but no party covers the "
                "other party's loss, so no indemnity candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [
        {
            "clause": 1,
            "segmented_label": "payment",
            "note": (
                "Gold delivery (clause 2.1) headed 'Delivery and payment' "
                "with price and payable language up front: the segmenter "
                "is expected to label it payment, so the delivery rules "
                "miss it end-to-end."
            ),
        },
        {
            "clause": 37,
            "segmented_label": "payment",
            "note": (
                "Gold termination (clause 15.1, ending for non-payment "
                "with a payment consequence): the segmenter labels it "
                "payment, so the termination rules miss it end-to-end. "
                "Observed during authoring, not planted — the clause was "
                "added to restore TEST termination_rights support and the "
                "mislabel was found on regeneration."
            ),
        },
    ],
    "trailer": [
        "Signed for Dunedin Foods Limited: ____________________  Date: __________",
        "Signed for Timaru Produce Limited: ____________________  Date: __________",
    ],
}


# --- T4: SaaS agreement (PDF, numbered 1./1.1, TEST) --
# Wellington Software Ltd (Provider) / Napier Shops Ltd (Customer).
# Carries the TEST PDF heading-strip renewal (clause 2.2), the
# critical cap+indemnity+fees triple (clauses 4.2/5.1/3.1), the
# hour-denominated deadline pair (clauses 6.1/7.1), a firing LP-01
# pair (clauses 12.2/12.4, "notify ... within N days"), and a
# CoC-02 positive (clause 10.1, evidence pair (10.1, 9.3)).

SAAS_02 = {
    "id": "m3b-r1-saas-02",
    "split": "test",
    "kind": "pdf",
    "contract_type": "saas",
    "numbering_scheme": "numbered-1.1",
    "title": "SOFTWARE AS A SERVICE AGREEMENT",
    "parties": (
        "Between Wellington Software Limited (the Provider) and Napier "
        "Shops Limited (the Customer)."
    ),
    "preamble": [
        (
            "This agreement is made on 15 October 2029 between the "
            "Provider and the Customer. The Customer wants to use the "
            "Provider's shop software, and the Provider has agreed to "
            "provide that software as a service on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Software" means the shop software described in '
                    'schedule 1. "Customer Data" means the data the '
                    "Customer puts into the software."
                ),
            ],
            number="1.1",
            heading_line="1. Definitions",
            heading="Definitions",
        ),
        clause(
            "term",
            [
                ("2.1 The term of this agreement is three years from 1 November 2029."),
            ],
            number="2.1",
            heading_line="2. Term and renewal",
            heading="Term and renewal",
            notes="Term clause states duration only; no renewal language at all.",
        ),
        clause(
            "renewal",
            [
                (
                    "2.2 When the first three-year term ends, this "
                    "agreement renews automatically for further terms of "
                    "one year each unless either party gives written "
                    "notice that it does not want to renew."
                ),
            ],
            number="2.2",
            notes=(
                "Automatic renewal with no opt-out period stated at all. "
                "The renewal phrase sits in the first line, so the "
                "segmenter's PDF heading takes it (heading-strip shape, "
                "PDF variant)."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "2.3 When the first three-year term ends, this "
                    "agreement renews automatically for further terms of "
                    "one year each unless either party gives 20 days "
                    "written notice before the renewal date that it does "
                    "not want to renew."
                ),
            ],
            number="2.3",
            notes="Automatic renewal with a 20-day opt-out window, below the 30-day threshold.",
        ),
        clause(
            "renewal",
            [
                (
                    "2.4 The cover for each shop renews automatically "
                    "for further periods of 12 months each, unless either "
                    "party gives at least 90 days' written notice before "
                    "the renewal date that it does not want to renew."
                ),
            ],
            number="2.4",
            notes="Clean automatic renewal: 90-day written opt-out ('days'' shape).",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Customer must pay the Provider a fee of NZD "
                    "120,000 a year for the software."
                ),
            ],
            number="3.1",
            heading_line="3. Payment",
            heading="Payment",
            notes="Fee with no timing pattern; the annual figure is the fees figure for the cap triple.",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 The Customer must pay the Provider for extra "
                    "work within 14 days after the invoice date. If "
                    "payment is more than 14 days late, the Provider may "
                    "charge interest of 1% per month on the unpaid "
                    "amount. The total amount payable in any month must "
                    "not exceed NZD 15,000."
                ),
            ],
            number="3.2",
            notes="Clean payment clause: timing and a late-payment consequence; the monthly figure is a payment cap, not a liability cap.",
        ),
        clause(
            "payment",
            [
                (
                    "3.3 The Provider may set off any amount it owes the "
                    "Customer against any amount the Customer owes it, "
                    "with no limit."
                ),
            ],
            number="3.3",
            notes="Set-off with no stated limit or condition pattern.",
        ),
        clause(
            "payment",
            [
                (
                    "3.4 The Customer must pay the Provider a fee of NZD "
                    "6,000 within 14 days after the end of each month for "
                    "the extra storage used in that month."
                ),
            ],
            number="3.4",
            notes=(
                "Month-end timing: a fee with a timing pattern ('within 14 "
                "days after the end of each month'), so no payment "
                "candidate arises — the rule's timing patterns miss this "
                "shape and it is a known PT-01 FP (docs/m3/14 §7)."
            ),
        ),
        clause(
            "liability_cap",
            [
                ("4.1 Neither party is liable for any loss caused by a third party."),
            ],
            number="4.1",
            heading_line="4. Limit on liability",
            heading="Limit on liability",
            notes="Cap clause with no stated amount and no exclusion pattern.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.2 Neither party's total liability under this "
                    "agreement is more than NZD 80,000."
                ),
            ],
            number="4.2",
            notes="Cap (NZD 80,000) below the annual fees figure (NZD 120,000) with an uncapped indemnity.",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.1 The Provider must indemnify the Customer against "
                    "any and all losses, claims and costs howsoever "
                    "arising from any breach of this agreement, whether "
                    "direct or indirect."
                ),
            ],
            number="5.1",
            heading_line="5. Indemnity",
            heading="Indemnity",
            notes="Broad indemnity trigger with no cap and no cross-reference to the cap clause.",
            span_page_break=True,
        ),
        clause(
            "indemnity",
            [
                (
                    "5.2 The Customer must indemnify the Provider against "
                    "losses from a third-party claim that the Customer's "
                    "data infringes that party's rights, up to NZD 80,000 "
                    "under clause 4.2, as long as the Customer tells the "
                    "Provider promptly."
                ),
            ],
            number="5.2",
            notes="Capped indemnity with a cross-reference to the cap clause. A reciprocal indemnity exists (clause 5.1), so no IS-03 candidate arises by the design's letter.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "6.1 Each party must keep the other party's price "
                    "lists confidential and must keep doing so for ten "
                    "months after this agreement ends. This duty does not "
                    "apply to information that is already public. If a "
                    "party learns that the Confidential Information has "
                    "been shared, it must tell the other party within 72 "
                    "hours."
                ),
            ],
            number="6.1",
            heading_line="6. Confidentiality",
            heading="Confidentiality",
            notes="Ten-month survival; 72-hour leak-notice duty (LP-01 hour pair).",
        ),
        clause(
            "confidentiality",
            [
                (
                    "6.2 Each party must keep the other party's customer "
                    "names confidential and must keep doing so for two "
                    "years after this agreement ends."
                ),
            ],
            number="6.2",
            notes="Two-year survival with no exceptions pattern.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "6.3 Each party must keep the other party's business "
                    "plans confidential and must keep doing so for three "
                    "years after this agreement ends. This duty does not "
                    "apply to information that is already public or that "
                    "must be shared by law."
                ),
            ],
            number="6.3",
        ),
        clause(
            "data_protection",
            [
                (
                    "7.1 Each party must keep personal information safe "
                    "and must tell the other party within 48 hours if "
                    "personal information is lost or shared without "
                    "permission."
                ),
            ],
            number="7.1",
            heading_line="7. Personal information",
            heading="Personal information",
            notes="Data-protection duty, not a confidentiality-survival duty; 48-hour notice (LP-01 hour pair).",
        ),
        clause(
            "ip",
            [
                (
                    "8.1 The Provider owns all rights in the software and "
                    "reports made under this agreement."
                ),
            ],
            number="8.1",
            heading_line="8. Intellectual property",
            heading="Intellectual property",
            notes="Created-work ownership with no pre-existing-material pattern.",
        ),
        clause(
            "ip",
            [
                (
                    "8.2 The Customer grants the Provider a licence to "
                    "use its shop records made under this agreement."
                ),
            ],
            number="8.2",
            notes="Licence grant with no scope pattern.",
        ),
        clause(
            "ip",
            [
                (
                    "8.3 The Provider keeps ownership of its software "
                    "made before this agreement. The Customer owns the shop "
                    "displays it makes for its own stores."
                ),
            ],
            number="8.3",
            notes="Ownership split by subject matter and by time (pre-existing software kept).",
        ),
        clause(
            "termination",
            [
                (
                    "9.1 The Provider has the right to terminate this "
                    "agreement at any time by giving 30 days written "
                    "notice to the Customer."
                ),
            ],
            number="9.1",
            heading_line="9. Ending the agreement",
            heading="Ending the agreement",
            notes=(
                "One-party ending. Worded 'has the right to terminate' "
                "rather than 'may end', so it does not block the "
                "change-of-control rule in clause 10.1 (docs/m3/15 §5)."
            ),
        ),
        clause(
            "termination",
            [
                (
                    "9.2 If either party fails to carry out an important "
                    "duty under this agreement, the other party has the "
                    "right to terminate this agreement at once by giving "
                    "written notice, and no time to fix the failure applies."
                ),
            ],
            number="9.2",
            notes="Ending for breach with no cure period.",
        ),
        clause(
            "termination",
            [
                (
                    "9.3 Either party has the right to terminate this "
                    "agreement at any time by giving the other party 30 "
                    "days written notice. If the Customer terminates this "
                    "agreement under this clause 9.3, it must pay for all "
                    "work done up to the end date."
                ),
            ],
            number="9.3",
            notes="Clean two-sided ending with notice and payment for work done.",
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 If the Customer's ownership changes, the "
                    "Provider must be told at once, but the Provider has "
                    "no right to end this agreement because of the change."
                ),
            ],
            number="10.1",
            heading_line="10. Assignment",
            heading="Assignment",
            notes=(
                "Change of control with no exit right for the other party. "
                "No termination clause in this agreement states 'may end' "
                "or 'may terminate', so no exit right is found in a "
                "termination clause of the same version. Evidence pair is "
                "(10.1, 9.3) — the last non-excluded termination clause "
                "the rule checks (docs/m3/15 §5)."
            ),
        ),
        clause(
            "assignment",
            [
                (
                    "10.2 Either party may assign its rights and duties "
                    "under this agreement to any other person, and may do "
                    "so without the consent of the other party."
                ),
            ],
            number="10.2",
        ),
        clause(
            "assignment",
            [
                (
                    "10.3 Neither party may assign its rights under this "
                    "agreement without the other party's written consent, "
                    "except that the Customer may assign its rights to a "
                    "company in the same group, and need not tell the "
                    "Provider."
                ),
            ],
            number="10.3",
            notes="Group-company exception with no notice duty.",
        ),
        clause(
            "assignment",
            [
                (
                    "10.4 Neither party may assign its rights or duties "
                    "under this agreement to any other person without the "
                    "other party's written consent."
                ),
            ],
            number="10.4",
            notes="Assignment needs the other party's written consent (restriction stated adjacently).",
        ),
        clause(
            "assignment",
            [
                (
                    "10.5 The Provider may not assign its rights under "
                    "this agreement to a competitor of the Customer "
                    "without the Customer's written consent."
                ),
            ],
            number="10.5",
            notes="Assignment to a competitor needs the Customer's written consent.",
        ),
        clause(
            "governing_law",
            [
                ("11.1 This agreement is governed by the laws of New Zealand."),
            ],
            number="11.1",
            heading_line="11. Governing law",
            heading="Governing law",
            notes="Governing law named with no forum.",
        ),
        clause(
            "governing_law",
            [
                (
                    "11.2 The courts of Wellington have exclusive "
                    "jurisdiction over any dispute under this agreement."
                ),
            ],
            number="11.2",
            notes="Governing-law forum (Wellington) differs from the dispute forum (Auckland).",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "11.3 If a dispute arises, the parties must first try "
                    "to settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Auckland under the "
                    "rules of the New Zealand Dispute Resolution Centre."
                ),
            ],
            number="11.3",
        ),
        clause(
            "governing_law",
            [
                (
                    "11.4 The courts of Auckland have jurisdiction over "
                    "any dispute under this agreement."
                ),
            ],
            number="11.4",
            notes="Governing-law forum (Auckland) matches the dispute forum (Auckland).",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "11.5 Any dispute must be settled by arbitration in "
                    "Auckland under the rules of the New Zealand Dispute "
                    "Resolution Centre."
                ),
            ],
            number="11.5",
            notes="Second dispute clause naming the same forum (Auckland).",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 Any notice about a fault must be given in "
                    "writing and takes effect 14 days after it is sent."
                ),
            ],
            number="12.1",
            heading_line="12. Notices",
            heading="Notices",
            notes="No address or method pattern; 14-day effectiveness.",
        ),
        clause(
            "notices",
            [
                (
                    "12.2 Any notice under this agreement must be in "
                    "writing and sent to the address in schedule 2, by "
                    "post or email. A notice sent by post counts as "
                    "received 5 days after posting. Any party that learns "
                    "of a fault must notify the other party within 21 days "
                    "after it learns of the fault."
                ),
            ],
            number="12.2",
            notes="Notices clause states an address (schedule 2) and a method (post or email); the fault-notice duty (notify within 21 days) is the first half of an LP-01 pair.",
        ),
        clause(
            "notices",
            [
                (
                    "12.3 Any notice about a delivery problem must be "
                    "sent to the Provider's Wellington office by email."
                ),
            ],
            number="12.3",
            notes="Notices clause states an address (Wellington office) and a method (email).",
        ),
        clause(
            "notices",
            [
                (
                    "12.4 Any party that learns of a problem with the "
                    "software must tell the other party at once. That "
                    "party must notify the other party within 7 days after "
                    "it learns of the problem."
                ),
            ],
            number="12.4",
            notes=(
                "Second half of an LP-01 pair (notify within 7 days, "
                "against 21 days in clause 12.2); no address or method "
                "pattern. Two sentences, so the notify sentence survives "
                "the PDF heading strip."
            ),
        ),
        clause(
            "force_majeure",
            [
                (
                    "13.1 If a flood, fire or government order stops a "
                    "party from performing, that party is not liable for "
                    "the delay while the event goes on. If the event lasts "
                    "more than 60 days, either party may end this "
                    "agreement."
                ),
            ],
            number="13.1",
            heading_line="13. Events outside a party's control",
            heading="Events outside a party's control",
            notes="Ending right inside an events-outside-control span (B-03 / F-10).",
        ),
        clause(
            "other",
            [
                (
                    "14.1 Each party bears its own costs of negotiating "
                    "and signing this agreement."
                ),
            ],
            number="14.1",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
    ],
    "risk_annotations": [
        {
            "category": "auto_renewal",
            "clauses": [2],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all "
                "(m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [3],
            "severity": "high",
            "note": (
                "Automatic renewal with a 20-day opt-out window, below the "
                "30-day threshold (m3b-auto_renewal-02)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [5],
            "severity": "medium",
            "note": ("Fee stated with no timing pattern (m3b-payment_terms-01)."),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [7],
            "severity": "low",
            "note": (
                "Set-off with no stated limit or condition pattern (m3b-payment_terms-03)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [9],
            "severity": "medium",
            "note": (
                "Cap clause with no stated amount and no exclusion pattern "
                "(m3b-liability_cap-01)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [10, 11],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [9, 11],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03). "
                "The rule fires once per cap clause, so clauses 4.1 and "
                "4.2 are each annotated against the first uncapped "
                "indemnity."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [10, 11, 5],
            "severity": "critical",
            "note": (
                "Cap (NZD 80,000) below the payment-clause fees figure "
                "(NZD 120,000 a year), same currency, with an uncapped "
                "indemnity (m3b-liability_cap-04)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [11],
            "severity": "high",
            "note": (
                "Broad indemnity trigger ('any and all losses', "
                "'howsoever arising', 'whether direct or indirect') with "
                "no limiting pattern (m3b-indemnity_scope-01)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [11, 10],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to "
                "the liability-cap clause (m3b-indemnity_scope-02)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [13],
            "severity": "low",
            "note": (
                "Confidentiality duty runs for ten months only, below the "
                "one-year threshold (m3b-confidentiality_survival-02)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [14],
            "severity": "low",
            "note": (
                "Confidentiality duty with a two-year survival and no "
                "exceptions pattern (m3b-confidentiality_survival-03)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [17],
            "severity": "medium",
            "note": (
                "Created-work ownership with no pre-existing-material "
                "pattern (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [18],
            "severity": "medium",
            "note": (
                "Licence grant with no scope pattern: no stated purpose, "
                "duration, or limitation phrase (m3b-ip_ownership-02)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [20],
            "severity": "high",
            "note": (
                "Exit right for one party only (the Provider) (m3b-termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [21],
            "severity": "medium",
            "note": (
                "Ending for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [23, 22],
            "severity": "medium",
            "note": (
                "Change of control with no exit right for the other party: "
                "clause 10.1 states the Provider has no right to end the "
                "agreement because of the change, and no termination "
                "clause in this agreement states 'may end' or 'may "
                "terminate'. Evidence pair is (10.1, 9.3) — the last "
                "non-excluded termination clause (m3b-"
                "change_of_control-02)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [24],
            "severity": "high",
            "note": (
                "Assignment with no restriction pattern and no "
                "change-of-control pattern (m3b-change_of_control-01)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [25],
            "severity": "low",
            "note": (
                "Consent exception for group-company assignment with no "
                "stated notice duty to the other party (m3b-"
                "change_of_control-03)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [28],
            "severity": "low",
            "note": ("Governing law named with no forum (m3b-governing_law-02)."),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [29, 30],
            "severity": "high",
            "note": (
                "Governing-law clause names the courts of Wellington while "
                "the dispute clause names arbitration in Auckland (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [13, 16],
            "severity": "high",
            "note": (
                "Same leak-notice duty given as 72 hours in clause 6.1 and "
                "48 hours in clause 7.1 (m3b-limitation_period-01, "
                "hour-denominated shape)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [34, 36],
            "severity": "high",
            "note": (
                "Same fault-notice duty given as 21 days in clause 12.2 "
                "and 7 days in clause 12.4, both worded 'notify ... "
                "within N days' (m3b-limitation_period-01)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [33],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [36],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 0,
            "category": "ip_ownership",
            "note": ("Definitions clause; defines terms only, so no IP candidate."),
        },
        {
            "clause": 1,
            "category": "auto_renewal",
            "note": (
                "Term clause states duration only; no renewal language at "
                "all, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 1,
            "category": "termination_rights",
            "note": (
                "Term clause states duration only; no exit right, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 4,
            "category": "auto_renewal",
            "note": (
                "Clean automatic renewal: 90 days' written notice "
                "opt-out, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 6,
            "category": "payment_terms",
            "note": (
                "Clean payment clause: fee with timing (within 14 days "
                "after the invoice date) and a late-payment consequence "
                "(interest), so no payment candidate."
            ),
        },
        {
            "clause": 6,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (NZD 15,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 8,
            "category": "payment_terms",
            "note": (
                "Fee with month-end timing ('within 14 days after the end "
                "of each month'), so no payment candidate arises by the "
                "design's letter — the rule's timing patterns miss this "
                "shape and it is a known PT-01 FP (docs/m3/14 §7)."
            ),
        },
        {
            "clause": 12,
            "category": "indemnity_scope",
            "note": (
                "Indemnity capped at NZD 80,000 under clause 4.2, limited "
                "to third-party claims, with a prompt-notice condition, so "
                "no indemnity candidate. A reciprocal indemnity exists "
                "(clause 5.1), so no IS-03 candidate arises by the "
                "design's letter."
            ),
        },
        {
            "clause": 15,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty runs for three years with stated "
                "exceptions (already public, required by law), so no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 16,
            "category": "confidentiality_survival",
            "note": (
                "Data-protection duty (keep personal information safe, "
                "48-hour notice), not a confidentiality-survival duty, so "
                "no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 19,
            "category": "ip_ownership",
            "note": (
                "Ownership split by subject matter and time: software "
                "made before the agreement kept by the Provider, shop "
                "displays owned by the Customer. The pre-existing pattern "
                "is present, so no IP-01 candidate; the split is by "
                "subject, so no IP-03 candidate."
            ),
        },
        {
            "clause": 22,
            "category": "termination_rights",
            "note": (
                "Ending clause naming both parties' exit rights, with "
                "30 days written notice and payment for work done, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 26,
            "category": "change_of_control",
            "note": (
                "Assignment needs the other party's written consent "
                "(restriction stated adjacently), so no change-of-control "
                "candidate."
            ),
        },
        {
            "clause": 27,
            "category": "change_of_control",
            "note": (
                "Assignment to a competitor needs the Customer's written "
                "consent (restriction stated adjacently), so no "
                "change-of-control candidate."
            ),
        },
        {
            "clause": 31,
            "category": "governing_law",
            "note": (
                "Governing-law clause names the courts of Auckland, the "
                "same forum as the dispute clause (Auckland arbitration), "
                "so no governing-law candidate."
            ),
        },
        {
            "clause": 32,
            "category": "governing_law",
            "note": (
                "Second dispute clause names the same forum (Auckland "
                "arbitration); with no governing-law forum mismatch, no "
                "governing-law candidate arises from this clause."
            ),
        },
        {
            "clause": 35,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (Wellington office) and "
                "a method (email), so no limitation-period candidate."
            ),
        },
        {
            "clause": 37,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
        {
            "clause": 38,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 37,
            "category": "indemnity_scope",
            "note": (
                "Events-outside-control span: a party is not liable for "
                "delay while the event goes on, but no party covers the "
                "other party's loss, so no indemnity candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Wellington Software Limited: ____________________  Date: __________",
        "Signed for Napier Shops Limited: ____________________  Date: __________",
    ],
}


# --- T5: franchise agreement (DOCX, unnumbered descriptive headings, TEST) --
# Auckland Burger Co Ltd (Franchisor) / Rotorua Eats Ltd (Franchisee).
# Carries the TEST unnumbered-headings contract, a second LP-02 pair
# (clauses TERMINATION / NOTICES BY POST, fired once per termination
# clause), and the CoC-02 letter case (clause CHANGE OF OWNERSHIP,
# blocked by the "may end" in clause ENDING BY THE FRANCHISOR).

FRANCHISE_02 = {
    "id": "m3b-r1-franchise-02",
    "split": "test",
    "kind": "docx",
    "contract_type": "franchise",
    "numbering_scheme": "unnumbered-headings",
    "title": "FRANCHISE AGREEMENT",
    "parties": (
        "Between Auckland Burger Company Limited (the Franchisor) and "
        "Rotorua Eats Limited (the Franchisee)."
    ),
    "preamble": [
        (
            "This agreement is made on 5 November 2029 between the "
            "Franchisor and the Franchisee. The Franchisee wants to run "
            "a burger shop under the Franchisor's brand, and the "
            "Franchisor has agreed to grant that franchise on the terms "
            "set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '"Brand" means the burger shop name and menus in '
                    'schedule 1. "Shop" means the burger shop at the '
                    "address in schedule 1."
                ),
            ],
            heading_line="DEFINITIONS",
            heading="Definitions",
        ),
        clause(
            "term",
            [
                ("The term of this agreement is five years from 1 December 2029."),
            ],
            heading_line="TERM",
            heading="Term",
            notes="Term clause states duration only; no renewal language at all.",
        ),
        clause(
            "renewal",
            [
                (
                    "This agreement renews automatically for further "
                    "periods of one year each unless either party gives "
                    "20 days written notice before the renewal date that "
                    "it does not want to renew."
                ),
            ],
            heading_line="RENEWAL",
            heading="Renewal",
            notes="Automatic renewal with a 20-day opt-out window, below the 30-day threshold.",
        ),
        clause(
            "renewal",
            [
                (
                    "The parties may agree in writing to renew this "
                    "agreement for a further year on terms they agree at "
                    "the time."
                ),
            ],
            heading_line="RENEWAL BY AGREEMENT",
            heading="Renewal by agreement",
            notes="Renewal by agreement only; not automatic.",
        ),
        clause(
            "renewal",
            [
                (
                    "This agreement renews automatically for further "
                    "periods of one year each unless either party gives "
                    "60 days notice before the renewal date that it does "
                    "not want to renew."
                ),
            ],
            heading_line="RENEWAL NOTICE",
            heading="Renewal notice",
            notes="Automatic renewal with a 60-day opt-out and no written-notice method.",
        ),
        clause(
            "payment",
            [
                (
                    "The Franchisee must pay the Franchisor a royalty "
                    "fee of NZD 4,000 each month."
                ),
            ],
            heading_line="ROYALTY",
            heading="Royalty",
            notes="Royalty fee with no timing pattern.",
        ),
        clause(
            "payment",
            [
                (
                    "If the Franchisee pays late, the Franchisor may add "
                    "a late fee to the next invoice."
                ),
            ],
            heading_line="LATE PAYMENT",
            heading="Late payment",
            notes="Late-payment phrase with no consequence pattern.",
        ),
        clause(
            "payment",
            [
                (
                    "The Franchisee must pay the Franchisor for goods "
                    "within 14 days after the invoice date. If payment is "
                    "more than 14 days late, the Franchisor may charge "
                    "interest of 1% per month on the unpaid amount. The "
                    "total amount payable in any month must not exceed "
                    "NZD 20,000."
                ),
            ],
            heading_line="PAYMENT",
            heading="Payment",
            notes="Clean payment clause: timing and a late-payment consequence; the monthly figure is a payment cap, not a liability cap.",
        ),
        clause(
            "payment",
            [
                (
                    "The Franchisee must pay the Franchisor a fee of NZD "
                    "3,000 within 14 days after the end of each month for "
                    "the marketing fund used in that month. The total "
                    "amount payable in any month must not exceed NZD "
                    "5,000."
                ),
            ],
            heading_line="MONTHLY PAYMENT",
            heading="Monthly payment",
            notes=(
                "Month-end timing: a fee with a timing pattern ('within 14 "
                "days after the end of each month'), so no payment "
                "candidate arises — the rule's timing patterns miss this "
                "shape and it is a known PT-01 FP (docs/m3/14 §7). The "
                "monthly figure is a payment cap, not a liability cap."
            ),
        ),
        clause(
            "liability_cap",
            [
                (
                    "The Franchisor's total liability under this agreement "
                    "is no more than NZD 60,000, except for loss caused "
                    "by a power cut."
                ),
            ],
            heading_line="LIMIT ON LIABILITY",
            heading="Limit on liability",
            notes="Exclusion names an unrecognised category (power cut).",
        ),
        clause(
            "liability_cap",
            [
                (
                    "Neither party's total liability under this agreement "
                    "is more than NZD 60,000. This cap does not apply to "
                    "loss caused by wilful misconduct."
                ),
            ],
            heading_line="CAP ON LIABILITY",
            heading="Cap on liability",
            notes="Cap with a stated amount and a recognised carve-out.",
        ),
        clause(
            "indemnity",
            [
                (
                    "The Franchisee must indemnify the Franchisor against "
                    "losses from a third-party claim that the shop signs "
                    "infringe that party's rights."
                ),
            ],
            heading_line="INDEMNITY",
            heading="Indemnity",
            notes="Indemnity with no cap pattern and no cross-reference to the cap clause.",
        ),
        clause(
            "indemnity",
            [
                (
                    "The Franchisor must indemnify the Franchisee against "
                    "losses from a third-party claim that the brand "
                    "infringes that party's rights, up to NZD 60,000 "
                    "under the limit on liability, as long as the "
                    "Franchisee tells the Franchisor promptly and lets the "
                    "Franchisor run the defence."
                ),
            ],
            heading_line="INDEMNITY FOR THE BRAND",
            heading="Indemnity for the brand",
            notes="Capped indemnity with a cross-reference to the cap clause (the word 'liability').",
        ),
        clause(
            "termination",
            [
                (
                    "The Franchisor may end this agreement at any time by "
                    "giving 30 days written notice to the Franchisee."
                ),
            ],
            heading_line="ENDING BY THE FRANCHISOR",
            heading="Ending by the Franchisor",
            notes="One-party ending with 30 days written notice (LP-01 within-less pair; LP-02 pair).",
        ),
        clause(
            "termination",
            [
                (
                    "The Franchisee may end this agreement at any time if "
                    "the Franchisor fails to supply the goods, with no "
                    "notice needed."
                ),
            ],
            heading_line="ENDING BY THE FRANCHISEE",
            heading="Ending by the Franchisee",
            notes="One-party ending with no notice period stated.",
        ),
        clause(
            "termination",
            [
                (
                    "Either party may end this agreement at any time by "
                    "giving the other party 30 days written notice. If "
                    "the Franchisee ends this agreement under this clause, "
                    "it must pay for all goods delivered up to the end date."
                ),
            ],
            heading_line="ENDING BY EITHER PARTY",
            heading="Ending by either party",
            notes="Clean two-sided ending with notice and payment for goods delivered (LP-02 pair).",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Each party must keep the other party's price lists "
                    "secret and must not share them with anyone outside "
                    "its own staff who need them for this agreement."
                ),
            ],
            heading_line="CONFIDENTIALITY",
            heading="Confidentiality",
            notes="Bare confidentiality duty: no survival duration stated.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Each party must keep the other party's customer "
                    "names confidential and must keep doing so for two "
                    "years after this agreement ends."
                ),
            ],
            heading_line="CUSTOMER INFORMATION",
            heading="Customer information",
            notes="Two-year survival with no exceptions pattern.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Each party must keep the other party's business "
                    "plans confidential and must keep doing so for three "
                    "years after this agreement ends. This duty does not "
                    "apply to information that is already public or that "
                    "must be shared by law."
                ),
            ],
            heading_line="BUSINESS PLANS",
            heading="Business plans",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Each party must keep the other party's supplier "
                    "lists confidential and must keep doing so for four "
                    "years after this agreement ends. This duty does not "
                    "apply to information that is already public."
                ),
            ],
            heading_line="SUPPLIER LISTS",
            heading="Supplier lists",
        ),
        clause(
            "ip",
            [
                (
                    "The Franchisor owns all rights in the brand and "
                    "menus made under this agreement."
                ),
            ],
            heading_line="INTELLECTUAL PROPERTY",
            heading="Intellectual property",
            notes="Created-work ownership with no pre-existing-material pattern.",
        ),
        clause(
            "ip",
            [
                (
                    "The Franchisee owns all rights in the brand made "
                    "under this agreement."
                ),
            ],
            heading_line="BRAND OWNERSHIP",
            heading="Brand ownership",
            notes="Conflicting ownership claim over the same work (the brand).",
        ),
        clause(
            "ip",
            [
                (
                    "The Franchisor keeps ownership of its brand designs "
                    "made before this agreement. The Franchisee owns the "
                    "shop displays it makes for its own stores."
                ),
            ],
            heading_line="OWNERSHIP SPLIT",
            heading="Ownership split",
            notes="Ownership split by subject matter and by time (pre-existing designs kept).",
        ),
        clause(
            "ip",
            [
                (
                    "The Franchisor grants the Franchisee a licence to "
                    "use the brand for the shop in Rotorua for the term of "
                    "this agreement."
                ),
            ],
            heading_line="LICENCE TO USE THE BRAND",
            heading="Licence to use the brand",
            notes="Licence with a stated purpose (the Rotorua shop) and duration (the term).",
        ),
        clause(
            "governing_law",
            [
                ("This agreement is governed by the laws of New Zealand."),
            ],
            heading_line="GOVERNING LAW",
            heading="Governing law",
            notes="Governing law named with no forum.",
        ),
        clause(
            "governing_law",
            [
                (
                    "The courts of Christchurch have exclusive "
                    "jurisdiction over any dispute under this agreement."
                ),
            ],
            heading_line="JURISDICTION",
            heading="Jurisdiction",
            notes="Governing-law forum (Christchurch) differs from the dispute forum (Melbourne).",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "If a dispute arises, the parties must first try to "
                    "settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Melbourne under the "
                    "rules of the Australian Centre for International "
                    "Commercial Arbitration."
                ),
            ],
            heading_line="DISPUTE RESOLUTION",
            heading="Dispute resolution",
        ),
        clause(
            "governing_law",
            [
                (
                    "The courts of Melbourne have jurisdiction over any "
                    "dispute under this agreement."
                ),
            ],
            heading_line="COURTS",
            heading="Courts",
            notes="Governing-law forum (Melbourne) matches the dispute forum (Melbourne).",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "Any dispute must be settled by arbitration in "
                    "Melbourne under the rules of the Australian Centre "
                    "for International Commercial Arbitration."
                ),
            ],
            heading_line="ARBITRATION",
            heading="Arbitration",
            notes="Second dispute clause naming the same forum (Melbourne).",
        ),
        clause(
            "assignment",
            [
                (
                    "Either party may assign its rights and duties under "
                    "this agreement to any other person, and may do so "
                    "without the consent of the other party."
                ),
            ],
            heading_line="ASSIGNMENT",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "Neither party may assign its rights under this "
                    "agreement without the other party's written consent, "
                    "except that the Franchisee may assign its rights to "
                    "a company in the same group, and need not tell the "
                    "Franchisor."
                ),
            ],
            heading_line="ASSIGNMENT TO A GROUP COMPANY",
            heading="Assignment to a group company",
            notes="Group-company exception with no notice duty.",
        ),
        clause(
            "assignment",
            [
                (
                    "Neither party may assign its rights or duties under "
                    "this agreement to any other person without the other "
                    "party's written consent."
                ),
            ],
            heading_line="ASSIGNMENT CONSENT",
            heading="Assignment consent",
            notes="Assignment needs the other party's written consent (restriction stated adjacently).",
        ),
        clause(
            "assignment",
            [
                (
                    "If the Franchisee's ownership changes, the "
                    "Franchisor must be told at once, but the Franchisor "
                    "has no right to end this agreement because of the "
                    "change."
                ),
            ],
            heading_line="CHANGE OF OWNERSHIP",
            heading="Change of ownership",
            notes=(
                "Change of control with no exit right in this span, but "
                "the ending clause ENDING BY THE FRANCHISOR states an "
                "exit right ('may end' with 30 days' notice), so per the "
                "design's letter no change-of-control candidate arises "
                "(docs/m3/15 §5, CoC-02 letter case)."
            ),
        ),
        clause(
            "notices",
            [
                (
                    "Any notice to end this agreement must be given in "
                    "writing and takes effect 7 days after it is sent."
                ),
            ],
            heading_line="NOTICES",
            heading="Notices",
            notes="No address or method pattern; 7-day effectiveness (LP-01 within-less pair).",
        ),
        clause(
            "notices",
            [
                (
                    "Any notice under this agreement must be in writing "
                    "and sent to the address in schedule 2, by post or "
                    "email. A notice sent by post counts as received 45 "
                    "days after posting."
                ),
            ],
            heading_line="NOTICES BY POST",
            heading="Notices by post",
            notes="Deemed-received period (45 days) longer than the termination notice periods (30 days).",
        ),
        clause(
            "notices",
            [
                (
                    "Any notice about a delivery problem must be sent to "
                    "the Franchisor's Auckland office by email."
                ),
            ],
            heading_line="NOTICES ABOUT DELIVERY",
            heading="Notices about delivery",
            notes="Notices clause states an address (Auckland office) and a method (email).",
        ),
        clause(
            "notices",
            [
                (
                    "Any notice under this agreement must be in writing "
                    "and sent by post. A notice sent by post counts as "
                    "received 5 days after posting."
                ),
            ],
            heading_line="NOTICES ABOUT A FAULT",
            heading="Notices about a fault",
            notes="Notices clause states a method (post); a second deemed-received period the rule never reaches.",
        ),
        clause(
            "force_majeure",
            [
                (
                    "If a flood, fire or government order stops a party "
                    "from performing, that party is not liable for the "
                    "delay while the event goes on. If the event lasts "
                    "more than 60 days, either party may end this "
                    "agreement."
                ),
            ],
            heading_line="EVENTS OUTSIDE A PARTY'S CONTROL",
            heading="Events outside a party's control",
            notes="Ending right inside an events-outside-control span (B-03 / F-10).",
        ),
        clause(
            "other",
            [
                (
                    "Each party bears its own costs of negotiating and "
                    "signing this agreement."
                ),
            ],
            heading_line="COSTS",
            heading="Costs",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "data_protection",
            [
                (
                    "Each party must keep personal information safe and "
                    "must tell the other party within 48 hours if personal "
                    "information is lost or shared without permission."
                ),
            ],
            heading_line="PERSONAL INFORMATION",
            heading="Personal information",
            notes="Data-protection duty, not a confidentiality-survival duty.",
        ),
        clause(
            "termination",
            [
                (
                    "If the Franchisee fails to pay any amount when due, "
                    "the Franchisor may end this agreement at once by "
                    "giving written notice, and no time to fix the failure "
                    "applies."
                ),
            ],
            heading_line="ENDING FOR NON-PAYMENT",
            heading="Ending for non-payment",
            notes=(
                "Ending for non-payment with no cure-period pattern "
                "(m3b-termination_rights-04); appended pre-freeze to "
                "restore TEST termination_rights support after the TR-01 "
                "second-condition correction."
            ),
        ),
    ],
    "risk_annotations": [
        {
            "category": "auto_renewal",
            "clauses": [2],
            "severity": "high",
            "note": (
                "Automatic renewal with a 20-day opt-out window, below the "
                "30-day threshold (m3b-auto_renewal-02)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [4],
            "severity": "low",
            "note": (
                "Automatic renewal with a 60-day opt-out and no "
                "written-notice method (m3b-auto_renewal-03)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [5],
            "severity": "medium",
            "note": (
                "Royalty fee stated with no timing pattern (m3b-payment_terms-01)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [6],
            "severity": "medium",
            "note": (
                "Late-payment phrase with no consequence pattern (m3b-payment_terms-02)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [9],
            "severity": "low",
            "note": (
                "Cap amount with an exclusion naming an unrecognised "
                "category (loss caused by a power cut) (m3b-"
                "liability_cap-02)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [10, 11],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [9, 11],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03). "
                "The rule fires once per cap clause, so both cap clauses "
                "are annotated against the first uncapped indemnity."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [11, 10],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to "
                "the liability-cap clause (m3b-indemnity_scope-02). "
                "Evidence pair is (INDEMNITY, CAP ON LIABILITY) — the "
                "last cap clause the rule checks."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [14],
            "severity": "medium",
            "note": (
                "Exit right with no notice-period pattern and no "
                "'immediate' phrase (m3b-termination_rights-02). The "
                "Franchisee's exit is matched by the Franchisor's exit in "
                "ENDING BY THE FRANCHISOR, so no one-sided-exit candidate "
                "arises (m3b-termination_rights-01 second condition)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [16],
            "severity": "medium",
            "note": (
                "Confidentiality duty with no survival pattern and no "
                "survival clause listing it (m3b-"
                "confidentiality_survival-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [17],
            "severity": "low",
            "note": (
                "Confidentiality duty with a two-year survival and no "
                "exceptions pattern (m3b-confidentiality_survival-03)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [20],
            "severity": "medium",
            "note": (
                "Created-work ownership with no pre-existing-material "
                "pattern (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [20, 21],
            "severity": "high",
            "note": (
                "Conflicting ownership claims over the same work (the "
                "brand): the Franchisor owns it under INTELLECTUAL "
                "PROPERTY and the Franchisee owns it under BRAND "
                "OWNERSHIP (m3b-ip_ownership-03)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [24],
            "severity": "low",
            "note": ("Governing law named with no forum (m3b-governing_law-02)."),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [25, 26],
            "severity": "high",
            "note": (
                "Governing-law clause names the courts of Christchurch "
                "while the dispute clause names arbitration in Melbourne "
                "(m3b-governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [29],
            "severity": "high",
            "note": (
                "Assignment with no restriction pattern and no "
                "change-of-control pattern (m3b-change_of_control-01)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [30],
            "severity": "low",
            "note": (
                "Consent exception for group-company assignment with no "
                "stated notice duty to the other party (m3b-"
                "change_of_control-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [13, 33],
            "severity": "high",
            "note": (
                "Same ending-notice duty given as 30 days in ENDING BY "
                "THE FRANCHISOR and 7 days in NOTICES, neither worded "
                "'within' (m3b-limitation_period-01, within-less shape)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [13, 34],
            "severity": "medium",
            "note": (
                "Termination notice period (30 days) shorter than the "
                "notices clause deemed-received period (45 days) (m3b-"
                "limitation_period-02). The rule fires once per "
                "termination clause, so both ending clauses with a "
                "30-day notice are annotated."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [15, 34],
            "severity": "medium",
            "note": (
                "Termination notice period (30 days) shorter than the "
                "notices clause deemed-received period (45 days) (m3b-"
                "limitation_period-02)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [33],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [21],
            "severity": "medium",
            "note": (
                "Ownership of created work (the brand) stated with no "
                "pattern for pre-existing material (m3b-ip_ownership-01). "
                "The same work is also the subject of the IP-03 pair "
                "(INTELLECTUAL PROPERTY and BRAND OWNERSHIP); the "
                "single-clause and pair annotations are different clause "
                "sets."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [40],
            "severity": "medium",
            "note": (
                "Ending for non-payment with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 0,
            "category": "ip_ownership",
            "note": ("Definitions clause; defines terms only, so no IP candidate."),
        },
        {
            "clause": 1,
            "category": "auto_renewal",
            "note": (
                "Term clause states duration only; no renewal language at "
                "all, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 1,
            "category": "termination_rights",
            "note": (
                "Term clause states duration only; no exit right, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 3,
            "category": "auto_renewal",
            "note": (
                "Renewal needs both parties' written agreement; not an "
                "automatic renewal, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 7,
            "category": "payment_terms",
            "note": (
                "Clean payment clause: fee with timing (within 14 days "
                "after the invoice date) and a late-payment consequence "
                "(interest), so no payment candidate."
            ),
        },
        {
            "clause": 7,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (NZD 20,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 8,
            "category": "payment_terms",
            "note": (
                "Fee with month-end timing ('within 14 days after the end "
                "of each month'), so no payment candidate arises by the "
                "design's letter — the rule's timing patterns miss this "
                "shape and it is a known PT-01 FP (docs/m3/14 §7)."
            ),
        },
        {
            "clause": 8,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (NZD 5,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 12,
            "category": "indemnity_scope",
            "note": (
                "Indemnity capped at NZD 60,000 under the limit on "
                "liability, limited to third-party claims, with notice "
                "and defence-control conditions, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 15,
            "category": "termination_rights",
            "note": (
                "Ending clause naming both parties' exit rights, with "
                "30 days written notice and payment for goods delivered, "
                "so no termination candidate."
            ),
        },
        {
            "clause": 18,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty runs for three years with stated "
                "exceptions (already public, required by law), so no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 19,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty runs for four years with stated "
                "exceptions (already public), so no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 22,
            "category": "ip_ownership",
            "note": (
                "Ownership split by subject matter and time: brand "
                "designs made before the agreement kept by the "
                "Franchisor, shop displays owned by the Franchisee. The "
                "pre-existing pattern is present, so no IP-01 candidate; "
                "the split is by subject, so no IP-03 candidate."
            ),
        },
        {
            "clause": 23,
            "category": "ip_ownership",
            "note": (
                "Licence with a stated purpose (the Rotorua shop) and "
                "duration (the term), so no IP-02 candidate."
            ),
        },
        {
            "clause": 27,
            "category": "governing_law",
            "note": (
                "Governing-law clause names the courts of Melbourne, the "
                "same forum as the dispute clause (Melbourne "
                "arbitration), so no governing-law candidate."
            ),
        },
        {
            "clause": 28,
            "category": "governing_law",
            "note": (
                "Second dispute clause names the same forum (Melbourne "
                "arbitration); with no governing-law forum mismatch, no "
                "governing-law candidate arises from this clause."
            ),
        },
        {
            "clause": 31,
            "category": "change_of_control",
            "note": (
                "Assignment needs the other party's written consent "
                "(restriction stated adjacently), so no change-of-control "
                "candidate."
            ),
        },
        {
            "clause": 32,
            "category": "change_of_control",
            "note": (
                "Change of control with no exit right in this span, but "
                "the ending clause ENDING BY THE FRANCHISOR states an "
                "exit right ('may end' with 30 days' notice), so per the "
                "design's letter no change-of-control candidate arises "
                "(docs/m3/15 §5, CoC-02 letter case)."
            ),
        },
        {
            "clause": 35,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (Auckland office) and a "
                "method (email), so no limitation-period candidate."
            ),
        },
        {
            "clause": 36,
            "category": "limitation_period",
            "note": (
                "Notices clause states a method (post), so no "
                "limitation-period candidate."
            ),
        },
        {
            "clause": 37,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
        {
            "clause": 38,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 39,
            "category": "confidentiality_survival",
            "note": (
                "Data-protection duty (keep personal information safe, "
                "48-hour notice), not a confidentiality-survival duty, so "
                "no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 13,
            "category": "termination_rights",
            "note": (
                "Ending clause naming the Franchisor's exit in ENDING BY "
                "THE FRANCHISOR, but ENDING BY THE FRANCHISEE names the "
                "Franchisee's exit right, so per the design's second "
                "condition no one-sided-exit candidate arises; 30 days "
                "written notice is stated, so no no-notice candidate "
                "either."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Auckland Burger Company Limited: ____________________  Date: __________",
        "Signed for Rotorua Eats Limited: ____________________  Date: __________",
    ],
}


# --- T6: distribution agreement (PDF, numbered 1./1.1 with 1.1(a) sub-clauses, TEST) --
# Christchurch Wholesale Ltd (Supplier) / Nelson Retail Ltd
# (Distributor). Carries the TEST one-sided indemnity (clause 5.1,
# IS-03 with no reciprocal indemnity in the opposite direction), a
# CoC-02 positive (clause 10.2, evidence pair (10.2, 9.1)), and the
# TEST ambiguous `other` region (clause 14.2).

DISTRIBUTION_02 = {
    "id": "m3b-r1-distribution-02",
    "split": "test",
    "kind": "pdf",
    "contract_type": "distribution",
    "numbering_scheme": "numbered-1.1a",
    "title": "DISTRIBUTION AGREEMENT",
    "parties": (
        "Between Christchurch Wholesale Limited (the Supplier) and "
        "Nelson Retail Limited (the Distributor)."
    ),
    "preamble": [
        (
            "This agreement is made on 20 November 2029 between the "
            "Supplier and the Distributor. The Distributor wants to sell "
            "the Supplier's products in Nelson, and the Supplier has "
            "agreed to supply them on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Products" means the goods listed in schedule 1. '
                    '"Territory" means Nelson and the nearby towns listed '
                    "in schedule 1."
                ),
            ],
            number="1.1",
            heading_line="1. Definitions",
            heading="Definitions",
        ),
        clause(
            "term",
            [
                ("2.1 The term of this agreement is two years from 1 December 2029."),
            ],
            number="2.1",
            heading_line="2. Term and renewal",
            heading="Term and renewal",
            notes="Term clause states duration only; no renewal language at all.",
        ),
        clause(
            "renewal",
            [
                (
                    "2.1(a) When the first two-year term ends, this "
                    "agreement renews automatically for further terms of "
                    "one year each unless either party gives written "
                    "notice that it does not want to renew."
                ),
            ],
            number="2.1(a)",
            notes=(
                "Automatic renewal with no opt-out period stated at all. "
                "The renewal phrase sits in the first line, so the "
                "segmenter's PDF heading takes it (heading-strip shape, "
                "PDF variant)."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "2.1(b) When the first two-year term ends, this "
                    "agreement renews automatically for further terms of "
                    "one year each unless either party gives 60 days "
                    "notice before the renewal date that it does not want "
                    "to renew."
                ),
            ],
            number="2.1(b)",
            notes="Automatic renewal with a 60-day opt-out and no written-notice method.",
        ),
        clause(
            "renewal",
            [
                (
                    "2.2 The term may be extended only if both parties "
                    "agree in writing before the term ends."
                ),
            ],
            number="2.2",
            notes="Extension needs both parties' written agreement; not an automatic renewal.",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Distributor must pay the Supplier for the "
                    "products within 14 days after the invoice date. If "
                    "payment is more than 14 days late, the Supplier may "
                    "charge interest of 1% per month on the unpaid "
                    "amount. The total amount payable in any month must "
                    "not exceed NZD 18,000."
                ),
            ],
            number="3.1",
            heading_line="3. Supply and payment",
            heading="Supply and payment",
            notes="Clean payment clause: timing and a late-payment consequence; the monthly figure is a payment cap, not a liability cap.",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 The Distributor must pay the Supplier a fee of "
                    "NZD 4,000 within 14 days after the end of each month "
                    "for the warehouse space used in that month. The total "
                    "amount payable in any month must not exceed NZD "
                    "6,000."
                ),
            ],
            number="3.2",
            notes=(
                "Month-end timing: a fee with a timing pattern ('within 14 "
                "days after the end of each month'), so no payment "
                "candidate arises — the rule's timing patterns miss this "
                "shape and it is a known PT-01 FP (docs/m3/14 §7). The "
                "monthly figure is a payment cap, not a liability cap."
            ),
        ),
        clause(
            "payment",
            [
                (
                    "3.3 The Distributor must pay the Supplier for extra "
                    "work within 14 days after the invoice date. If "
                    "payment is more than 14 days late, the Supplier may "
                    "charge interest of 1% per month on the unpaid amount. "
                    "The total amount payable in any month must not exceed "
                    "NZD 10,000."
                ),
            ],
            number="3.3",
            notes="Clean payment clause: timing and a late-payment consequence; the monthly figure is a payment cap, not a liability cap.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.1 Neither party's total liability under this "
                    "agreement is more than NZD 70,000. This cap does not "
                    "apply to loss caused by wilful misconduct."
                ),
            ],
            number="4.1",
            heading_line="4. Limit on liability",
            heading="Limit on liability",
            notes="Cap with a stated amount and a recognised carve-out.",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.1 The Distributor must indemnify the Supplier "
                    "against losses from a third-party claim that the "
                    "Distributor's use of the products infringes that "
                    "party's rights."
                ),
            ],
            number="5.1",
            heading_line="5. Indemnity",
            heading="Indemnity",
            notes=(
                "One-sided indemnity (Distributor covers the Supplier) "
                "with no cap and no cross-reference to the cap clause. "
                "No indemnity in the opposite direction exists in this "
                "agreement, so no reciprocal indemnity arises."
            ),
        ),
        clause(
            "indemnity",
            [
                (
                    "5.2 The Distributor must indemnify the Supplier "
                    "against losses from a third-party claim that the "
                    "Distributor's advertising infringes that party's "
                    "rights, up to NZD 70,000 under clause 4.1, as long as "
                    "the Supplier tells the Distributor promptly."
                ),
            ],
            number="5.2",
            notes="Capped indemnity in the same direction (Distributor covers the Supplier), with a cross-reference to the cap clause.",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.3 The Distributor must indemnify the Supplier "
                    "against losses from a third-party claim that the "
                    "Distributor's packaging infringes that party's "
                    "rights, up to NZD 70,000 under clause 4.1."
                ),
            ],
            number="5.3",
            notes="Capped indemnity in the same direction (Distributor covers the Supplier), with a cross-reference to the cap clause.",
        ),
        clause(
            "ip",
            [
                (
                    "6.1 The Distributor grants the Supplier a licence to "
                    "use its shop records made under this agreement."
                ),
            ],
            number="6.1",
            heading_line="6. Intellectual property",
            heading="Intellectual property",
            notes="Licence grant with no scope pattern.",
        ),
        clause(
            "ip",
            [
                (
                    "6.2 The Supplier keeps ownership of its product "
                    "designs made before this agreement. The Distributor "
                    "owns the shop displays it makes for its own stores."
                ),
            ],
            number="6.2",
            notes="Ownership split by subject matter and by time (pre-existing designs kept).",
        ),
        clause(
            "ip",
            [
                (
                    "6.3 The Supplier grants the Distributor a licence to "
                    "use the product manuals for the shops in Nelson for "
                    "the term of this agreement."
                ),
            ],
            number="6.3",
            notes="Licence with a stated purpose (the Nelson shops) and duration (the term).",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.1 Each party must keep the other party's price "
                    "lists confidential and must keep doing so for three "
                    "years after this agreement ends. This duty does not "
                    "apply to information that is already public or that "
                    "must be shared by law."
                ),
            ],
            number="7.1",
            heading_line="7. Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "data_protection",
            [
                (
                    "8.1 Each party must keep personal information safe "
                    "and must tell the other party within 48 hours if "
                    "personal information is lost or shared without "
                    "permission."
                ),
            ],
            number="8.1",
            heading_line="8. Personal information",
            heading="Personal information",
            notes="Data-protection duty, not a confidentiality-survival duty.",
        ),
        clause(
            "termination",
            [
                (
                    "9.1 Either party has the right to terminate this "
                    "agreement at any time by giving the other party 30 "
                    "days written notice. If the Distributor terminates "
                    "this agreement under this clause 9.1, it must pay for "
                    "all work done up to the end date."
                ),
            ],
            number="9.1",
            heading_line="9. Ending the agreement",
            heading="Ending the agreement",
            notes=(
                "Clean two-sided ending with notice and payment for work "
                "done. Worded 'has the right to terminate' rather than "
                "'may end', so it does not block the change-of-control "
                "rule in clause 10.2 (docs/m3/15 §5)."
            ),
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 Either party may assign its rights and duties "
                    "under this agreement to any other person, and may do "
                    "so without the consent of the other party."
                ),
            ],
            number="10.1",
            heading_line="10. Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "10.2 If the Distributor's ownership changes, the "
                    "Supplier must be told at once, but the Supplier has "
                    "no right to end this agreement because of the change."
                ),
            ],
            number="10.2",
            notes=(
                "Change of control with no exit right for the other party. "
                "No termination clause in this agreement states 'may end' "
                "or 'may terminate', so no exit right is found in a "
                "termination clause of the same version. Evidence pair is "
                "(10.2, 9.1) — the last non-excluded termination clause "
                "the rule checks (docs/m3/15 §5)."
            ),
        ),
        clause(
            "assignment",
            [
                (
                    "10.3 Neither party may assign its rights or duties "
                    "under this agreement to any other person without the "
                    "other party's written consent."
                ),
            ],
            number="10.3",
            notes="Assignment needs the other party's written consent (restriction stated adjacently).",
        ),
        clause(
            "assignment",
            [
                (
                    "10.4 Neither party may assign its rights under this "
                    "agreement without the other party's written consent, "
                    "except that the Distributor may assign its rights to "
                    "a company in the same group, but must tell the "
                    "Supplier at once."
                ),
            ],
            number="10.4",
            notes="Group-company exception with a stated notice duty to the other party.",
        ),
        clause(
            "assignment",
            [
                (
                    "10.5 The Supplier may not assign its rights under "
                    "this agreement to a competitor of the Distributor "
                    "without the Distributor's written consent."
                ),
            ],
            number="10.5",
            notes="Assignment to a competitor needs the Distributor's written consent.",
        ),
        clause(
            "assignment",
            [
                (
                    "10.6 Neither party may assign its rights or duties "
                    "under this agreement to any other person without the "
                    "other party's written consent, except for an "
                    "assignment to a company in the same group, where the "
                    "assigning party must give the other party 30 days "
                    "written notice."
                ),
            ],
            number="10.6",
            notes="Group-company exception with a stated notice duty (30 days written notice).",
        ),
        clause(
            "force_majeure",
            [
                (
                    "11.1 If a flood, fire or government order stops a "
                    "party from performing, that party is not liable for "
                    "the delay while the event goes on. If the event lasts "
                    "more than 60 days, either party may end this "
                    "agreement."
                ),
            ],
            number="11.1",
            heading_line="11. Events outside a party's control",
            heading="Events outside a party's control",
            notes="Ending right inside an events-outside-control span (B-03 / F-10).",
        ),
        clause(
            "governing_law",
            [
                (
                    "12.1 This agreement is governed by the laws of New "
                    "Zealand. The courts of Wellington have exclusive "
                    "jurisdiction over any dispute under this agreement."
                ),
            ],
            number="12.1",
            heading_line="12. Governing law",
            heading="Governing law",
            notes="Governing-law forum (Wellington) differs from the dispute forum (Sydney).",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "12.2 If a dispute arises, the parties must first try "
                    "to settle it by talking it through in good faith for "
                    "30 days. If they cannot agree, either party may send "
                    "the dispute to arbitration in Sydney under the rules "
                    "of the Australian Centre for International Commercial "
                    "Arbitration."
                ),
            ],
            number="12.2",
        ),
        clause(
            "governing_law",
            [
                (
                    "12.3 The courts of Sydney have jurisdiction over "
                    "any dispute under this agreement."
                ),
            ],
            number="12.3",
            notes="Governing-law forum (Sydney) matches the dispute forum (Sydney).",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "12.4 Any dispute must be settled by arbitration in "
                    "Sydney under the rules of the Australian Centre for "
                    "International Commercial Arbitration."
                ),
            ],
            number="12.4",
            notes="Second dispute clause naming the same forum (Sydney).",
        ),
        clause(
            "notices",
            [
                (
                    "13.1 Any notice under this agreement must be in "
                    "writing and sent to the address in schedule 2, by "
                    "post or email. A notice sent by post counts as "
                    "received 5 days after posting."
                ),
            ],
            number="13.1",
            heading_line="13. Notices",
            heading="Notices",
            notes="Notices clause states an address (schedule 2) and a method (post or email).",
        ),
        clause(
            "notices",
            [
                (
                    "13.2 Any notice about a delivery problem must be "
                    "sent to the Supplier's Christchurch office by email."
                ),
            ],
            number="13.2",
            notes="Notices clause states an address (Christchurch office) and a method (email).",
        ),
        clause(
            "notices",
            [
                (
                    "13.3 Any notice about a fault must be given in "
                    "writing and sent by post to the address in schedule 2."
                ),
            ],
            number="13.3",
            notes="Notices clause states an address (schedule 2) and a method (post).",
        ),
        clause(
            "notices",
            [
                (
                    "13.4 Any notice to end this agreement must be given "
                    "in writing and sent by post to the address in "
                    "schedule 2, and takes effect 30 days after it is sent."
                ),
            ],
            number="13.4",
            notes="Notices clause states an address (schedule 2) and a method (post); the 30-day effectiveness matches the termination notice period, so no deadline conflict arises.",
        ),
        clause(
            "notices",
            [
                (
                    "13.5 Any notice about a price change must be sent "
                    "to the Distributor's Nelson office by email."
                ),
            ],
            number="13.5",
            notes="Notices clause states an address (Nelson office) and a method (email).",
        ),
        clause(
            "other",
            [
                (
                    "14.1 Each party bears its own costs of negotiating "
                    "and signing this agreement."
                ),
            ],
            number="14.1",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "other",
            [
                (
                    "14.2 The parties will work together in good faith to "
                    "make this agreement work."
                ),
            ],
            number="14.2",
            ambiguous=True,
            notes="Ambiguous good-faith clause (02 §3.5); no operative duty is stated.",
        ),
        clause(
            "termination",
            [
                (
                    "14.3 The Supplier has the right to terminate this "
                    "agreement at any time by giving the Distributor 60 "
                    "days written notice. The Supplier must state the end "
                    "date in the notice."
                ),
            ],
            number="14.3",
            notes="One-party exit right with a notice period (TR-01).",
        ),
    ],
    "risk_annotations": [
        {
            "category": "auto_renewal",
            "clauses": [2],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all "
                "(m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [3],
            "severity": "low",
            "note": (
                "Automatic renewal with a 60-day opt-out and no "
                "written-notice method (m3b-auto_renewal-03)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [8, 9],
            "severity": "high",
            "note": (
                "Cap with no cross-reference to the indemnity, and the "
                "indemnity has no cap pattern (m3b-liability_cap-03)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [9],
            "severity": "medium",
            "note": (
                "One-sided indemnity (the Distributor covers the "
                "Supplier) with no reciprocal indemnity in the opposite "
                "direction (m3b-indemnity_scope-03)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [9, 8],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to "
                "the liability-cap clause (m3b-indemnity_scope-02)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [12],
            "severity": "medium",
            "note": (
                "Licence grant with no scope pattern: no stated purpose, "
                "duration, or limitation phrase (m3b-ip_ownership-02)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [18],
            "severity": "high",
            "note": (
                "Assignment with no restriction pattern and no "
                "change-of-control pattern (m3b-change_of_control-01)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [19, 36],
            "severity": "medium",
            "note": (
                "Change of control with no exit right for the other party: "
                "clause 10.2 states the Supplier has no right to end the "
                "agreement because of the change, and no termination "
                "clause in this agreement states 'may end' or 'may "
                "terminate'. Evidence pair is (10.2, 14.3) — the last "
                "non-excluded termination clause (m3b-"
                "change_of_control-02)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [25, 26],
            "severity": "high",
            "note": (
                "Governing-law clause names the courts of Wellington while "
                "the dispute clause names arbitration in Sydney (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [36],
            "severity": "high",
            "note": (
                "Only the Supplier may end the agreement under this "
                "clause; no exit right for the Distributor is stated "
                "(m3b-termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [10],
            "severity": "medium",
            "note": (
                "One-sided indemnity (the Distributor covers the "
                "Supplier) with no reciprocal indemnity in the opposite "
                "direction (m3b-indemnity_scope-03). The cap and "
                "conditions on the clause do not change the one-sided "
                "beneficiary pattern, which is the design's letter."
            ),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [11],
            "severity": "medium",
            "note": (
                "One-sided indemnity (the Distributor covers the "
                "Supplier) with no reciprocal indemnity in the opposite "
                "direction (m3b-indemnity_scope-03). The cap and "
                "conditions on the clause do not change the one-sided "
                "beneficiary pattern, which is the design's letter."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 0,
            "category": "ip_ownership",
            "note": ("Definitions clause; defines terms only, so no IP candidate."),
        },
        {
            "clause": 1,
            "category": "auto_renewal",
            "note": (
                "Term clause states duration only; no renewal language at "
                "all, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 1,
            "category": "termination_rights",
            "note": (
                "Term clause states duration only; no exit right, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 4,
            "category": "auto_renewal",
            "note": (
                "Extension needs both parties' written agreement; not an "
                "automatic renewal, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 5,
            "category": "payment_terms",
            "note": (
                "Clean payment clause: fee with timing (within 14 days "
                "after the invoice date) and a late-payment consequence "
                "(interest), so no payment candidate."
            ),
        },
        {
            "clause": 5,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (NZD 18,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 6,
            "category": "payment_terms",
            "note": (
                "Fee with month-end timing ('within 14 days after the end "
                "of each month'), so no payment candidate arises by the "
                "design's letter — the rule's timing patterns miss this "
                "shape and it is a known PT-01 FP (docs/m3/14 §7)."
            ),
        },
        {
            "clause": 6,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (NZD 6,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 7,
            "category": "payment_terms",
            "note": (
                "Clean payment clause: fee with timing (within 14 days "
                "after the invoice date) and a late-payment consequence "
                "(interest), so no payment candidate."
            ),
        },
        {
            "clause": 7,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (NZD 10,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 13,
            "category": "ip_ownership",
            "note": (
                "Ownership split by subject matter and time: product "
                "designs made before the agreement kept by the Supplier, "
                "shop displays owned by the Distributor. The pre-existing "
                "pattern is present, so no IP-01 candidate; the split is "
                "by subject, so no IP-03 candidate."
            ),
        },
        {
            "clause": 14,
            "category": "ip_ownership",
            "note": (
                "Licence with a stated purpose (the Nelson shops) and "
                "duration (the term), so no IP-02 candidate."
            ),
        },
        {
            "clause": 15,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty runs for three years with stated "
                "exceptions (already public, required by law), so no "
                "confidentiality-survival candidate."
            ),
        },
        {
            "clause": 16,
            "category": "confidentiality_survival",
            "note": (
                "Data-protection duty (keep personal information safe, "
                "48-hour notice), not a confidentiality-survival duty, so "
                "no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 17,
            "category": "termination_rights",
            "note": (
                "Ending clause naming both parties' exit rights, with "
                "30 days written notice and payment for work done, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 20,
            "category": "change_of_control",
            "note": (
                "Assignment needs the other party's written consent "
                "(restriction stated adjacently), so no change-of-control "
                "candidate."
            ),
        },
        {
            "clause": 21,
            "category": "change_of_control",
            "note": (
                "Group-company exception with a stated notice duty to the "
                "other party, so no change-of-control candidate."
            ),
        },
        {
            "clause": 22,
            "category": "change_of_control",
            "note": (
                "Assignment to a competitor needs the Distributor's "
                "written consent (restriction stated adjacently), so no "
                "change-of-control candidate."
            ),
        },
        {
            "clause": 23,
            "category": "change_of_control",
            "note": (
                "Group-company exception with a stated notice duty (30 "
                "days written notice), so no change-of-control candidate."
            ),
        },
        {
            "clause": 24,
            "category": "termination_rights",
            "note": (
                "Ending right inside an events-outside-control span (B-03 "
                "/ F-10); the span is force_majeure by operative effect, "
                "so no termination candidate arises from it."
            ),
        },
        {
            "clause": 28,
            "category": "governing_law",
            "note": (
                "Second dispute clause names arbitration in Sydney; a "
                "dispute clause alone cannot produce a forum mismatch "
                "(m3b-governing_law-03 needs a governing-law clause "
                "naming a different forum)."
            ),
        },
        {
            "clause": 27,
            "category": "governing_law",
            "note": (
                "Second dispute clause names the same forum (Sydney "
                "arbitration); with no governing-law forum mismatch, no "
                "governing-law candidate arises from this clause."
            ),
        },
        {
            "clause": 29,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (schedule 2) and a "
                "method (post or email), so no limitation-period candidate."
            ),
        },
        {
            "clause": 30,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (Christchurch office) "
                "and a method (email), so no limitation-period candidate."
            ),
        },
        {
            "clause": 31,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (schedule 2) and a "
                "method (post), so no limitation-period candidate."
            ),
        },
        {
            "clause": 32,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (schedule 2) and a "
                "method (post), so no limitation-period candidate."
            ),
        },
        {
            "clause": 33,
            "category": "limitation_period",
            "note": (
                "Notices clause states an address (Nelson office) and a "
                "method (email), so no limitation-period candidate."
            ),
        },
        {
            "clause": 34,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Christchurch Wholesale Limited: ____________________  Date: __________",
        "Signed for Nelson Retail Limited: ____________________  Date: __________",
    ],
}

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
            "forbidden tokens found (M3-B voice leaked into R1):\n" + "\n".join(hits)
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

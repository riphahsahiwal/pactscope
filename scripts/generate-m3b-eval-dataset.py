#!/usr/bin/env python3
"""Generate the M3-B risk evaluation dataset (``m3b-eval-1``).

Synthetic-only, deterministic, no external data. This is a FIFTH
authoring voice, separate from ``m2a-eval-1``, ``m2b-eval-1``,
``m2c-eval-1`` and ``m2d-eval-1``: fresh invented Singapore parties
(Singapore companies and people), amounts in SGD, dates in 2028,
Singapore governing law, and fresh clause bodies written in a
different drafter's voice — formal and defined-term-heavy: the
operative verb is "shall", defined terms are capitalised
("Confidential Information", "the Services", "the Term"),
cross-references read "Clause 4.2" / "Schedule 3", and schedules are
numbered. No text is copied from any M2 generator or corpus, and no
earlier corpus's failing clause is copied verbatim.

Contract types: the three taxonomy types (NDA, service agreement,
supply agreement) plus SaaS subscription, franchise and distribution
— two contracts of each type, one in DEV and one in TEST.

Authoring method (same as M2-A/M2-B/M2-C/M2-D, non-negotiable):
each expected clause is authored EXPLICITLY as its own record
(number, heading line, label, body, optional table). Gold risk
annotations are authored by the dataset author (a human following
the annotation discipline of ``docs/m2/02`` §3: read the whole
provision, decide by operative effect, record the rival) — they
are NEVER produced by running the risk rules. This generator does
not import or run any risk-rule code; it does not even know the
rule module exists. The generator DOES run the real M1 extraction
(``app.services.extraction``) and the real ``m2c-rules-1``
segmentation (``app.services.segmentation``) over each fixture, but
only to RECORD the segmenter's actual label per clause
(``segmented_label``) — never to compute expected offsets, which
come from exact search in the real extracted text, exactly as in
the M2 generators. Clauses flagged ``upstream_error`` are asserted
to be actually mislabelled by the segmenter; generation fails
loudly if the segmenter labels one correctly, so no upstream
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

Determinism follows the M1/M2 generator pattern: PDF creation
dates and document IDs are pinned by length-preserving
replacement, DOCX zips are rewritten with fixed entry timestamps.
Generate twice and the bytes (and SHA-256s) are identical.

Output: ``backend/tests/fixtures/m3b-eval/`` — one file per
contract plus ``manifest.json`` (SHA-256, page counts,
document-text SHA-256, expected clauses with offsets, gold risk
annotations, hard negatives, coverage gaps, upstream-error cases).
Generated files are committed, never hand-edited; fix this script
and regenerate.

Splits (contract-level only, AGENTS.md rule 12): DEV contracts
are for rule development; TEST contracts are the final untouched
evaluation material. Each split holds 6 contracts.

Usage: ``backend/.venv/bin/python scripts/generate-m3b-eval-dataset.py``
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
OUT = BACKEND / "tests" / "fixtures" / "m3b-eval"

sys.path.insert(0, str(BACKEND))

DATASET_VERSION = "m3b-eval-1"
GENERATOR_VERSION = "1.0"
TAXONOMY_VERSION = "0.2"  # docs/m2/02-taxonomy-annotation.md §5
RUBRIC_VERSION = "0.1"  # docs/m1/06 §3 risk rubric (draft)
RULE_SET_VERSION = "m3b-rules-1"  # version evaluated against, reference only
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
# authoring, as in M2-B/M2-C/M2-D): number is the clause's own number
# as it appears at the start of its first body paragraph; heading_line
# is the exact section-heading line rendered before the body, carried
# only on the first clause of a section (02 §3.3); heading is the
# heading text for the manifest.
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
        "classification_confidence": (0.3 if ambiguous else (0.7 if number is None else 0.9)),
        "notes": notes,
    }


def pdf_lines(c: dict) -> list[str]:
    """Display lines for a clause in a PDF: heading + wrapped body."""
    lines: list[str] = []
    if c["heading_line"]:
        lines.append(c["heading_line"])
    for para in c["body"]:
        lines.extend(
            textwrap.wrap(para, width=WRAP_WIDTH, break_long_words=False, break_on_hyphens=False)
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
    """Render a contract to PDF (M2-D pattern: whole clause blocks per
    page, except a clause flagged ``span_page_break``, split at its
    midpoint across two pages). Returns (pdf_bytes, page_layout)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    preamble_lines: list[str] = [contract["title"], contract["parties"]]
    for para in contract["preamble"]:
        preamble_lines.extend(
            textwrap.wrap(para, width=WRAP_WIDTH, break_long_words=False, break_on_hyphens=False)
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
    """Render a contract to DOCX (M2-D pattern: real python-docx tables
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
    as the M2 offset system (``join_pages``) — written out here in full
    so the dataset builder never imports segmentation code to compute
    expectations.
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
                "annotator": ("m3b-eval-1 dataset generator (human-authored synthetic gold)"),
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

# --- D1: NDA (PDF, "Clause N." headings, DEV) ------------------------------
# Merlion Analytics Pte. Ltd. (Disclosing Party) / Raffles Consulting
# Pte. Ltd. (Receiving Party). Dirty for CS, LC, IS; clean nowhere
# except the term and renewal-by-agreement spans.

NDA_01 = {
    "id": "m3b-nda-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "nda",
    "numbering_scheme": "clause-numbered-period",
    "title": "NON-DISCLOSURE AGREEMENT",
    "parties": (
        "Between Merlion Analytics Pte. Ltd. (the Disclosing Party) and "
        "Raffles Consulting Pte. Ltd. (the Receiving Party)."
    ),
    "preamble": [
        (
            "This Agreement is made on 12 January 2028 between the "
            "Disclosing Party and the Receiving Party. The Disclosing "
            "Party has agreed to share certain business information with "
            "the Receiving Party so that the Receiving Party may assess a "
            "proposed analytics engagement, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Confidential Information" means all business '
                    "information disclosed by the Disclosing Party to the "
                    "Receiving Party under this Agreement, including "
                    "pricing schedules, client lists, sales plans, product "
                    "designs and software tools, in whatever form, but not "
                    "information that is already public."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.1 The Receiving Party shall keep the Confidential "
                    "Information secret, shall not disclose it to any "
                    "person outside its own staff who need it for the "
                    "assessment, and shall return all documents and files "
                    "containing it when this Agreement ends."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.2 The Receiving Party shall keep the Disclosing "
                    "Party's customer names, email addresses and telephone "
                    "numbers confidential, shall not disclose such "
                    "information to any third party, and shall notify the "
                    "Disclosing Party within 72 hours after discovering any "
                    "unauthorised disclosure of such information. This duty "
                    "shall continue for six months after this Agreement ends."
                ),
            ],
            number="2.2",
            secondary="data_protection",
            notes=(
                "Primary is confidentiality by operative effect (a secrecy "
                "duty over a customer list); data_protection is the rival "
                "because the list is personal data about individuals "
                "(design §1.5 G-04, boundary B-02)."
            ),
        ),
        clause(
            "term",
            [
                (
                    "3.1 This Agreement shall commence on 12 January 2028 "
                    "and shall continue in force for a period of two years, "
                    "ending on 11 January 2030."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Term",
            heading="Term",
        ),
        clause(
            "renewal",
            [
                (
                    "3.2 At the end of the two-year period, this Agreement "
                    "shall renew automatically for further periods of one "
                    "year each, unless either Party gives written notice "
                    "that it does not wish to renew."
                ),
            ],
            number="3.2",
            notes="Automatic renewal with no opt-out period stated at all.",
        ),
        clause(
            "renewal",
            [
                (
                    "3.3 The Parties may agree in writing to extend this "
                    "Agreement for a further period on such terms as they "
                    "shall agree at the time. No extension shall take effect "
                    "unless both Parties have signed a written extension."
                ),
            ],
            number="3.3",
            notes="Renewal by agreement only; not automatic.",
        ),
        clause(
            "termination",
            [
                (
                    "4.1 The Disclosing Party may end this Agreement at any "
                    "time by giving 30 days' written notice to the Receiving "
                    "Party. If the Disclosing Party ends this Agreement under "
                    "this Clause 4.1, the Receiving Party shall return all "
                    "Confidential Information within 7 days after the end date."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Termination",
            heading="Termination",
        ),
        clause(
            "payment",
            [
                (
                    "5.1 The Disclosing Party shall pay the Receiving Party "
                    "a fee of SGD 5,000 for the assessment work described in "
                    "Schedule 1. The fee shall be paid by bank transfer to "
                    "the Receiving Party's account in Singapore. The total "
                    "fees payable under this Agreement shall not exceed "
                    "SGD 10,000."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Fees",
            heading="Fees",
        ),
        clause(
            "liability_cap",
            [
                (
                    "6.1 Neither Party shall be liable for any loss arising "
                    "under this Agreement, and neither Party shall be liable "
                    "for any loss of profits or indirect losses."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Limitation of Liability",
            heading="Limitation of Liability",
            notes="States exclusions of loss but no cap amount and no carve-out.",
        ),
        clause(
            "indemnity",
            [
                (
                    "7.1 The Receiving Party shall indemnify the Disclosing "
                    "Party against any and all losses, costs and legal fees, "
                    "howsoever arising, whether direct or indirect, arising "
                    "from the Receiving Party's use of the Confidential "
                    "Information."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Indemnity",
            heading="Indemnity",
        ),
        clause(
            "ip",
            [
                (
                    "8.1 All reports, analyses and other materials created "
                    "by the Receiving Party for the Disclosing Party under "
                    "this Agreement shall belong to the Disclosing Party as "
                    "soon as they are created."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "governing_law",
            [
                ("9.1 This Agreement shall be governed by the laws of Singapore."),
            ],
            number="9.1",
            heading_line="Clause 9: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.2 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Singapore under the rules of "
                    "the Singapore International Arbitration Centre."
                ),
            ],
            number="9.2",
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 Either Party may assign its rights and duties "
                    "under this Agreement to any other person, and may do so "
                    "without the consent of the other Party."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Assignment",
            heading="Assignment",
        ),
        clause(
            "force_majeure",
            [
                (
                    "11.1 If a flood, fire, epidemic or government order "
                    "prevents a Party from performing, that Party shall not "
                    "be liable for the delay while the event continues, "
                    "provided it tells the other Party within 5 working days. "
                    "If the event lasts more than 60 days, either Party may "
                    "end this Agreement."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Force Majeure",
            heading="Force Majeure",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 Any notice of termination under this Agreement "
                    "shall be given in writing and shall be effective 14 days "
                    "after it is sent. A notice shall state the reason for "
                    "termination."
                ),
            ],
            number="12.1",
            heading_line="Clause 12: Notices",
            heading="Notices",
        ),
        clause(
            "data_protection",
            [
                (
                    "13.1 The Receiving Party shall process the Disclosing "
                    "Party's staff contact details only as instructed by the "
                    "Disclosing Party, shall keep them secure, and shall "
                    "notify the Disclosing Party within 48 hours after "
                    "discovering a personal data breach."
                ),
            ],
            number="13.1",
            heading_line="Clause 13: Personal Data",
            heading="Personal Data",
        ),
        clause(
            "other",
            [
                (
                    "14.1 Each Party shall bear its own costs of negotiating "
                    "and signing this Agreement."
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
                "Confidentiality duty survives for six months only, below "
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
                "Only the Disclosing Party may end the Agreement; no exit "
                "right for the Receiving Party is stated (m3b-"
                "termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [7],
            "severity": "medium",
            "note": ("Fee of SGD 5,000 stated with no timing pattern (m3b-payment_terms-01)."),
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
                "with no limiting pattern (m3b-indemnity_scope-01)."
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
                "Ownership of created materials stated with no pattern for "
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
                "Termination notice stated as 30 days in Clause 4.1 and as "
                "14 days in Clause 12.1 for the same duty (m3b-"
                "limitation_period-01)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [2, 16],
            "severity": "high",
            "note": (
                "Unauthorised-disclosure notification stated as 72 hours in "
                "Clause 2.2 and as 48 hours in Clause 13.1 for the same "
                "duty (m3b-limitation_period-01)."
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
            "clause": 3,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after two "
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
            "clause": 14,
            "category": "termination_rights",
            "note": (
                "Ending right inside a force majeure span (B-03 / F-10); "
                "the span is force_majeure by operative effect, so no "
                "termination candidate arises from it."
            ),
        },
        {
            "clause": 16,
            "category": "confidentiality_survival",
            "note": (
                "Personal-data handling (breach notification, processing on "
                "instructions) is data_protection, not confidentiality "
                "survival (G-04); no confidentiality-survival candidate."
            ),
        },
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
            "clause": 7,
            "category": "liability_cap",
            "note": (
                "A total-fee cap (SGD 10,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 12,
            "category": "governing_law",
            "note": (
                "Dispute clause names arbitration in Singapore, the same "
                "forum the governing-law clause names, so no "
                "governing-law candidate arises from this clause."
            ),
        },
        {
            "clause": 17,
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
        "Signed for Merlion Analytics Pte. Ltd.: ____________________  Date: __________",
        "Signed for Raffles Consulting Pte. Ltd.: ____________________  Date: __________",
    ],
}


# --- D2: service agreement (DOCX, flowing text, DEV) -----------------------
# Tuas Logistics Pte. Ltd. (Customer) / Jurong Precision Engineering
# Pte. Ltd. (Service Provider). Carries the DEV renewal-as-term
# upstream error (Clause 4 worded term-heavy, gold renewal).

SERVICE_01 = {
    "id": "m3b-service-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "service",
    "numbering_scheme": "clause-numbered-period",
    "title": "SERVICE AGREEMENT",
    "parties": (
        "Between Tuas Logistics Pte. Ltd. (the Customer) and Jurong "
        "Precision Engineering Pte. Ltd. (the Service Provider)."
    ),
    "preamble": [
        (
            "This Agreement is made on 8 February 2028 between the "
            "Customer and the Service Provider. The Customer has asked "
            "the Service Provider to maintain its fleet of warehouse "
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
                    "and inspection of the Customer's warehouse vehicles as "
                    'described in Schedule 1. "Deliverables" means the '
                    "maintenance reports and inspection certificates "
                    "produced under this Agreement."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "renewal",
            [
                (
                    "4.1 The Term of this Agreement shall be three years "
                    "from 1 March 2028. Upon expiry of the Term, this "
                    "Agreement shall continue for successive periods of one "
                    "year each unless either Party gives the other Party "
                    "written notice of non-renewal at least 14 days before "
                    "the end of the Term."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Term and Duration",
            heading="Term and Duration",
            secondary="term",
            notes=(
                "Gold label is renewal by operative effect (the operative "
                "content is the automatic extension); the heading says "
                "'Term and Duration' and the body leads with duration, so "
                "term is the rival (02 §3.4 heading/body mismatch, F-01). "
                "The segmenter is expected to label this span term."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "4.2 The Service Provider's maintenance cover for each "
                    "vehicle shall renew automatically for further periods "
                    "of 12 months each, unless either Party gives at least "
                    "60 days' written notice before the renewal date that "
                    "it does not wish to renew."
                ),
            ],
            number="4.2",
            notes="Clean automatic renewal: 60-day written opt-out.",
        ),
        clause(
            "termination",
            [
                (
                    "5.1 Either Party may end this Agreement at any time by "
                    "giving the other Party 30 days' written notice. If the "
                    "Customer ends this Agreement under this Clause 5.1, it "
                    "shall pay for all work completed up to the end date."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Termination",
            heading="Termination",
        ),
        clause(
            "termination",
            [
                (
                    "5.2 If either Party fails to carry out a material duty "
                    "under this Agreement, the other Party may end this "
                    "Agreement at once by giving written notice, and no "
                    "period for remedy shall apply."
                ),
            ],
            number="5.2",
            notes="Termination for breach with no cure period.",
        ),
        clause(
            "payment",
            [
                (
                    "6.1 The Customer shall pay the Service Provider a "
                    "monthly fee of SGD 18,000 for the Services. The fee "
                    "shall be paid within 14 days after the invoice date. "
                    "If payment is more than 14 days late, the Service "
                    "Provider may charge interest of 1% per month on the "
                    "unpaid amount. The total amount payable in any month "
                    "shall not exceed SGD 20,000."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Payment",
            heading="Payment",
        ),
        clause(
            "payment",
            [
                (
                    "6.2 The Customer shall reimburse the Service Provider "
                    "for spare parts and consumables used in the Services. "
                    "Such costs shall be invoiced in USD and the Customer "
                    "shall pay each such invoice in full. The Service "
                    "Provider may set off any amount it owes the Customer "
                    "against any amount the Customer owes it, without limit."
                ),
            ],
            number="6.2",
            notes=(
                "Expenses invoiced in USD while fees are in SGD, with no "
                "conversion pattern; set-off with no stated limit."
            ),
        ),
        clause(
            "liability_cap",
            [
                (
                    "7.1 Neither Party's total liability under this "
                    "Agreement shall exceed SGD 200,000. This cap shall not "
                    "apply to amounts payable for the Services or to loss "
                    "caused by wilful misconduct. The cap in this Clause 7.1 "
                    "applies to the indemnity in Clause 8.1."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Limitation of Liability",
            heading="Limitation of Liability",
        ),
        clause(
            "indemnity",
            [
                (
                    "7.2 The Service Provider shall indemnify the Customer "
                    "against losses arising from a third-party claim that "
                    "the Services infringe that party's rights, provided the "
                    "Customer tells the Service Provider promptly and lets "
                    "the Service Provider control the defence. The "
                    "indemnity in this Clause 7.2 is limited to SGD 200,000 "
                    "under Clause 7.1."
                ),
            ],
            number="7.2",
            notes="Capped indemnity with a cross-reference to the cap clause.",
        ),
        clause(
            "ip",
            [
                (
                    "8.1 The Service Provider grants the Customer a licence "
                    "to use the maintenance reports and inspection "
                    "certificates produced under this Agreement."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "governing_law",
            [
                (
                    "9.1 This Agreement shall be governed by the laws of "
                    "Singapore. The courts of Singapore shall have exclusive "
                    "jurisdiction over any dispute arising from this "
                    "Agreement."
                ),
            ],
            number="9.1",
            heading_line="Clause 9: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "governing_law",
            [
                (
                    "9.2 The courts of Singapore shall have exclusive "
                    "jurisdiction over any dispute arising from this "
                    "Agreement."
                ),
            ],
            number="9.2",
            heading="Jurisdiction",
            notes="Separate jurisdiction clause; forum is Singapore.",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.3 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Hong Kong under the rules of "
                    "the Hong Kong International Arbitration Centre."
                ),
            ],
            number="9.3",
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 Neither Party may assign its rights or duties "
                    "under this Agreement to any other person without the "
                    "other Party's written consent."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "10.2 If the Customer's ownership changes, the Service "
                    "Provider shall be told at once, but the Service "
                    "Provider shall have no right to end this Agreement "
                    "because of the change."
                ),
            ],
            number="10.2",
            notes="Change of control with no exit right for the other party.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "11.1 Each Party shall keep the other Party's pricing "
                    "schedules and customer names confidential, shall not "
                    "share them with any person outside its own staff who "
                    "need them for this Agreement, and shall continue to do "
                    "so for three years after this Agreement ends. This duty "
                    "shall not apply to information that is already public "
                    "or that must be disclosed by law."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 Any notice under this Agreement shall be in "
                    "writing and sent to the address stated in Schedule 2, "
                    "by post or email. A notice sent by email shall be "
                    "treated as received on the next working day after "
                    "sending."
                ),
            ],
            number="12.1",
            heading_line="Clause 12: Notices",
            heading="Notices",
        ),
    ],
    "risk_annotations": [
        {
            "category": "auto_renewal",
            "clauses": [1],
            "severity": "high",
            "note": (
                "Automatic extension with a 14-day opt-out window, below "
                "the 30-day threshold (m3b-auto_renewal-02). The span is "
                "worded term-heavy, so the segmenter is expected to label "
                "it term and the auto-renewal rules will miss it "
                "end-to-end (upstream error)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "termination_rights",
            "clauses": [4],
            "severity": "medium",
            "note": (
                "Termination for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [6],
            "severity": "low",
            "note": ("Set-off with no stated limit or condition pattern (m3b-payment_terms-03)."),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [5, 6],
            "severity": "medium",
            "note": (
                "Fees in SGD and expenses in USD with no currency-"
                "conversion pattern in either span (m3b-payment_terms-04)."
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
            "category": "governing_law",
            "clauses": [11, 12],
            "severity": "high",
            "note": (
                "Jurisdiction clause names the courts of Singapore while "
                "the dispute clause names arbitration in Hong Kong (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [14],
            "severity": "medium",
            "note": (
                "Change-of-control pattern with no exit-right pattern for "
                "the other party (m3b-change_of_control-02)."
            ),
            "rival": "termination_rights",
        },
    ],
    "hard_negatives": [
        {
            "clause": 2,
            "category": "auto_renewal",
            "note": (
                "Clean automatic renewal: 60-day written opt-out, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 3,
            "category": "termination_rights",
            "note": (
                "Termination clause naming both parties' exit rights, with "
                "30 days' notice and payment for work completed, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 5,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (SGD 20,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 7,
            "category": "liability_cap",
            "note": (
                "Cap with a stated amount (SGD 200,000), stated carve-outs "
                "and a cross-reference to the indemnity, so no liability-cap "
                "candidate."
            ),
        },
        {
            "clause": 8,
            "category": "ip_ownership",
            "note": (
                "An indemnity over third-party claims that the Services "
                "infringe another party's rights is indemnity, not ip "
                "(02 §2.10 exclusion); no IP-ownership candidate arises "
                "from it."
            ),
        },
        {
            "clause": 8,
            "category": "indemnity_scope",
            "note": (
                "Indemnity with a stated cap and a cross-reference to the "
                "cap clause, limited to third-party claims with notice and "
                "defence-control conditions, so no indemnity candidate."
            ),
        },
        {
            "clause": 10,
            "category": "governing_law",
            "note": (
                "Governing law with a stated forum (courts of Singapore), "
                "so no governing-law candidate on this clause."
            ),
        },
        {
            "clause": 13,
            "category": "change_of_control",
            "note": (
                "Assignment only with the other party's written consent, so "
                "no change-of-control candidate."
            ),
        },
        {
            "clause": 15,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty with a three-year survival period and "
                "stated exceptions, so no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 16,
            "category": "limitation_period",
            "note": (
                "Notices clause with an address, permitted methods and a "
                "deemed-received rule, so no limitation-period candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [
        {
            "clause": 1,
            "segmented_label": "term",
            "note": (
                "Gold label is renewal (operative effect: automatic "
                "extension); the heading says 'Term and Duration' and the "
                "body leads with duration, so m2c-rules-1 is expected to "
                "label it term and the auto-renewal rules will miss the "
                "gold annotation end-to-end. Verified by running the real "
                "segmenter (probe, 2026-11-20); the generator asserts the "
                "label on the full fixture."
            ),
        }
    ],
    "trailer": [
        "Signed for Tuas Logistics Pte. Ltd.: ____________________  Date: __________",
        "Signed for Jurong Precision Engineering Pte. Ltd.: ____________________  Date: __________",
    ],
}


# --- D3: supply agreement (PDF, "Clause N." headings, DEV) -----------------
# Marina Bay Foods Pte. Ltd. (Customer) / Woodlands Manufacturing
# Pte. Ltd. (Supplier). Carries the DEV delivery-as-payment upstream
# error and the critical uncapped-indemnity-plus-low-cap combination.

SUPPLY_01 = {
    "id": "m3b-supply-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "supply",
    "numbering_scheme": "clause-numbered-period",
    "title": "SUPPLY AGREEMENT",
    "parties": (
        "Between Marina Bay Foods Pte. Ltd. (the Customer) and Woodlands "
        "Manufacturing Pte. Ltd. (the Supplier)."
    ),
    "preamble": [
        (
            "This Agreement is made on 21 March 2028 between the Customer "
            "and the Supplier. The Customer has asked the Supplier to "
            "supply packaged food products for its stores, and the "
            "Supplier has agreed to supply those products on the terms "
            "set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Products" means the packaged food products '
                    "listed in Schedule 1. 'Delivery Date' means the date "
                    "stated in Schedule 2 on which the Supplier shall "
                    "deliver the Products."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "5.1 The Supplier shall deliver the Products to the "
                    "Customer's warehouse at 22 Tuas Avenue, Singapore, on "
                    "or before each Delivery Date. The price for the "
                    "Products is SGD 36,000. The Customer shall pay the "
                    "price by bank transfer to the Supplier's account in "
                    "Singapore."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Delivery and Payment",
            heading="Delivery and Payment",
            secondary="payment",
            notes=(
                "Gold label is delivery by operative effect (the operative "
                "content is delivery of the Products); the heading joins "
                "delivery and payment and the body states a price and a "
                "payment method, so payment is the rival. The segmenter is "
                "expected to label this span payment."
            ),
        ),
        clause(
            "delivery",
            [
                (
                    "5.2 The Supplier shall supply the Products in the "
                    "monthly quantities and at the milestone prices set out "
                    "in the table below. The Customer may inspect the "
                    "Products within 5 working days after delivery and may "
                    "reject any Products that are damaged."
                ),
            ],
            number="5.2",
            table=[
                ["Milestone 1: April delivery", "SGD 40,000"],
                ["Milestone 2: May delivery", "SGD 40,000"],
                ["Milestone 3: June delivery", "SGD 40,000"],
            ],
            notes="Milestone pricing inside a delivery-labelled span (B-07).",
        ),
        clause(
            "payment",
            [
                (
                    "6.1 The Customer shall pay the Supplier fees of "
                    "SGD 240,000 per year for the supply of the Products, "
                    "in monthly instalments of SGD 20,000. Each instalment "
                    "shall be paid within 30 days after the invoice date. "
                    "If an instalment is more than 14 days late, the "
                    "Supplier may charge interest of 1% per month on the "
                    "unpaid amount. The total amount payable in any month "
                    "shall not exceed SGD 20,000."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Payment",
            heading="Payment",
        ),
        clause(
            "payment",
            [
                (
                    "6.2 If the Customer fails to pay an instalment, the "
                    "Supplier shall send a reminder. If the Customer still "
                    "does not pay, the Supplier may stop further deliveries "
                    "until payment is made."
                ),
            ],
            number="6.2",
            notes="Late-payment phrase with no interest or charge pattern.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "7.1 The Supplier's total liability under this "
                    "Agreement shall not exceed SGD 50,000, except for "
                    "amounts the Supplier cannot reasonably foresee."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Limitation of Liability",
            heading="Limitation of Liability",
            span_page_break=True,
        ),
        clause(
            "indemnity",
            [
                (
                    "7.2 The Supplier shall indemnify the Customer against "
                    "any and all losses, costs and legal fees, howsoever "
                    "arising, arising from any claim that the Products cause "
                    "injury or damage to any person."
                ),
            ],
            number="7.2",
        ),
        clause(
            "termination",
            [
                (
                    "8.1 The Supplier may end this Agreement at any time "
                    "by giving 30 days' written notice to the Customer. The "
                    "Customer shall have no right to end this Agreement "
                    "under this Clause 8.1."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Termination",
            heading="Termination",
        ),
        clause(
            "termination",
            [
                (
                    "8.2 Either Party may end this Agreement by giving the "
                    "other Party 30 days' written notice if the other Party "
                    "fails to carry out a material duty and does not fix "
                    "that failure within 14 days after receiving notice of "
                    "it."
                ),
            ],
            number="8.2",
        ),
        clause(
            "term",
            [
                (
                    "9.1 This Agreement shall commence on 1 April 2028 and "
                    "shall continue in force for a period of three years, "
                    "ending on 31 March 2031."
                ),
            ],
            number="9.1",
            heading_line="Clause 9: Term",
            heading="Term",
        ),
        clause(
            "renewal",
            [
                (
                    "9.2 At the end of the three-year period, this "
                    "Agreement shall renew automatically for further periods "
                    "of one year each, unless either Party gives 14 days' "
                    "notice before the renewal date that it does not wish to "
                    "renew."
                ),
            ],
            number="9.2",
            notes="Automatic renewal; 14-day opt-out with no written method.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "10.1 Each Party shall keep the other Party's pricing "
                    "schedules, packaging designs and supplier lists "
                    "confidential, shall not share them with any person "
                    "outside its own staff who need them for this Agreement, "
                    "and shall return all documents containing them when "
                    "this Agreement ends."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "ip",
            [
                (
                    "11.1 All packaging designs created under this "
                    "Agreement shall belong to the Customer. The Supplier "
                    "shall retain ownership of all packaging designs created "
                    "under this Agreement, and the Customer shall have no "
                    "right in them."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Intellectual Property",
            heading="Intellectual Property",
            notes="Conflicting ownership patterns for the same deliverable.",
        ),
        clause(
            "governing_law",
            [
                ("12.1 This Agreement shall be governed by the laws of Singapore."),
            ],
            number="12.1",
            heading_line="Clause 12: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "assignment",
            [
                (
                    "12.2 Neither Party may assign its rights or duties "
                    "under this Agreement without the other Party's written "
                    "consent, except that the Supplier may assign to a "
                    "company in the same group."
                ),
            ],
            number="12.2",
            notes="Consent exception to a group company, no notice duty.",
        ),
        clause(
            "notices",
            [
                (
                    "13.1 Any notice of termination under this Agreement "
                    "shall be given in writing and shall be effective 7 days "
                    "after it is sent."
                ),
            ],
            number="13.1",
            heading_line="Clause 13: Notices",
            heading="Notices",
        ),
        clause(
            "force_majeure",
            [
                (
                    "14.1 If a flood, fire or government order prevents a "
                    "Party from performing, that Party shall not be liable "
                    "for the delay while the event continues, provided it "
                    "tells the other Party within 5 working days. If the "
                    "event lasts more than 60 days, either Party may end "
                    "this Agreement."
                ),
            ],
            number="14.1",
            heading_line="Clause 14: Force Majeure",
            heading="Force Majeure",
        ),
        clause(
            "survival",
            [
                (
                    "15.1 Clauses 7.1 (Limitation of Liability) and 7.2 "
                    "(Indemnity) shall continue after this Agreement ends. "
                    "Clause 7.1 shall continue without a time limit."
                ),
            ],
            number="15.1",
            heading_line="Clause 15: Survival",
            heading="Survival",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "16.1 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Singapore under the rules of "
                    "the Singapore International Arbitration Centre."
                ),
            ],
            number="16.1",
            heading_line="Clause 16: Dispute Resolution",
            heading="Dispute Resolution",
        ),
        clause(
            "indemnity",
            [
                (
                    "17.1 The Supplier shall indemnify the Customer against "
                    "losses arising from a third-party claim that the "
                    "Products infringe that party's rights, provided the "
                    "Customer tells the Supplier promptly and lets the "
                    "Supplier control the defence. The indemnity in this "
                    "Clause 17.1 is limited to SGD 50,000 under Clause 7.1."
                ),
            ],
            number="17.1",
        ),
        clause(
            "assignment",
            [
                (
                    "18.1 Neither Party may assign its rights or duties "
                    "under this Agreement without the other Party's written "
                    "consent, except that the Supplier may assign to a "
                    "company in the same group, provided it gives the "
                    "Customer 30 days' written notice before the assignment."
                ),
            ],
            number="18.1",
        ),
    ],
    "risk_annotations": [
        {
            "category": "payment_terms",
            "clauses": [4],
            "severity": "medium",
            "note": (
                "Late-payment phrase ('fails to pay') with no consequence "
                "pattern: no interest, charge, suspension or termination "
                "(m3b-payment_terms-02)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [5],
            "severity": "low",
            "note": (
                "Cap amount stated (SGD 50,000) but the exclusion is free "
                "text with no recognised category word ('amounts the "
                "Supplier cannot reasonably foresee') (m3b-"
                "liability_cap-02)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [5, 6],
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
            "clauses": [5, 6, 3],
            "severity": "critical",
            "note": (
                "Uncapped indemnity combined with a cap of SGD 50,000, "
                "below the annual fees of SGD 240,000 in Clause 6.1 (m3b-"
                "liability_cap-04, the critical combination)."
            ),
            "rival": "indemnity_scope",
        },
        {
            "category": "indemnity_scope",
            "clauses": [6],
            "severity": "high",
            "note": (
                "Broad trigger ('any and all losses, howsoever arising') "
                "with no limiting pattern (m3b-indemnity_scope-01)."
            ),
            "rival": "liability_cap",
        },
        {
            "category": "indemnity_scope",
            "clauses": [6, 5],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to a "
                "liability cap clause (m3b-indemnity_scope-02)."
            ),
            "rival": "liability_cap",
        },
        {
            "category": "termination_rights",
            "clauses": [7],
            "severity": "high",
            "note": (
                "Only the Supplier may end the Agreement under Clause 8.1; "
                "the Customer has no exit right there (m3b-"
                "termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [10],
            "severity": "high",
            "note": (
                "Automatic renewal with a 14-day opt-out window, below the "
                "30-day threshold (m3b-auto_renewal-02)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [11],
            "severity": "medium",
            "note": (
                "Confidentiality clause states no survival or duration "
                "pattern and no survival clause lists it (Clause 15.1 lists "
                "only Clauses 7.1 and 7.2) (m3b-"
                "confidentiality_survival-01)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [12],
            "severity": "high",
            "note": (
                "Conflicting ownership patterns for the same deliverable: "
                "the Customer owns the packaging designs and the Supplier "
                "retains ownership of them (m3b-ip_ownership-03)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [14],
            "severity": "low",
            "note": (
                "Consent exception permitting assignment to a group company, "
                "with no stated notice duty to the other party (m3b-"
                "change_of_control-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [7, 15],
            "severity": "high",
            "note": (
                "Termination notice stated as 30 days in Clause 8.1 and as "
                "7 days in Clause 13.1 for the same duty (m3b-"
                "limitation_period-01)."
            ),
            "rival": "termination_rights",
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
        {
            "category": "governing_law",
            "clauses": [13],
            "severity": "low",
            "note": (
                "Governing law stated with no forum or jurisdiction pattern (m3b-governing_law-02)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 1,
            "category": "payment_terms",
            "note": (
                "Delivery clause mislabelled as payment by the segmenter: "
                "it states a price (SGD 36,000) with no timing pattern, so "
                "the payment rules will fire on it, but gold says no "
                "payment candidate — a deliberate upstream-error false "
                "positive, not a rule error."
            ),
        },
        {
            "clause": 2,
            "category": "payment_terms",
            "note": (
                "Milestone pricing inside a delivery-labelled span (B-07): "
                "the payment rules do not read delivery spans, so no "
                "payment candidate arises from the milestone prices."
            ),
        },
        {
            "clause": 3,
            "category": "payment_terms",
            "note": (
                "Fees with timing (30 days after invoice) and a late-payment "
                "consequence (1% monthly interest), so no payment candidate."
            ),
        },
        {
            "clause": 8,
            "category": "termination_rights",
            "note": (
                "Termination clause naming both parties' exit rights, with "
                "30 days' notice and a 14-day cure period, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 9,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after three "
                "years; no early ending by choice."
            ),
        },
        {
            "clause": 9,
            "category": "auto_renewal",
            "note": ("Term clause states duration only; no renewal language at all."),
        },
        {
            "clause": 8,
            "category": "limitation_period",
            "note": (
                "Termination notice of 30 days, while the notices clause "
                "states that a termination notice is effective 7 days "
                "after it is sent, so the notice takes effect well before "
                "its deadline and no limitation-period candidate arises."
            ),
        },
        {
            "clause": 11,
            "category": "ip_ownership",
            "note": (
                "A secrecy duty over packaging designs is confidentiality, "
                "not IP ownership (02 §2.11 exclusion); no IP-ownership "
                "candidate."
            ),
        },
        {
            "clause": 16,
            "category": "termination_rights",
            "note": (
                "Ending right inside a force majeure span (B-03 / F-10); "
                "the span is force_majeure by operative effect."
            ),
        },
        {
            "clause": 17,
            "category": "confidentiality_survival",
            "note": (
                "Survival listing clause: it lists Clauses 7.1 and 7.2 as "
                "surviving; it states no confidentiality duty of its own, "
                "so no confidentiality-survival candidate arises from it."
            ),
        },
        {
            "clause": 18,
            "category": "governing_law",
            "note": (
                "Dispute clause names arbitration in Singapore; the "
                "governing-law clause states no forum, so no forum "
                "mismatch arises and no governing-law candidate arises "
                "from this clause."
            ),
        },
        {
            "clause": 19,
            "category": "indemnity_scope",
            "note": (
                "Indemnity with a stated cap and a cross-reference to the "
                "cap clause, limited to third-party claims with notice and "
                "defence-control conditions, so no indemnity candidate."
            ),
        },
        {
            "clause": 20,
            "category": "change_of_control",
            "note": (
                "Consent exception permitting assignment to a group company "
                "with a 30-day written notice duty to the other party, so "
                "no change-of-control candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [
        {
            "clause": 1,
            "segmented_label": "payment",
            "note": (
                "Gold label is delivery (operative effect: delivery of the "
                "Products); the heading joins 'Delivery and Payment' and "
                "the body states a price and a payment method, so "
                "m2c-rules-1 is expected to label it payment and the "
                "payment rules will fire on delivery text (false positive "
                "via upstream error). Verified by running the real "
                "segmenter (probe, 2026-11-20); the generator asserts the "
                "label on the full fixture."
            ),
        }
    ],
    "trailer": [
        "Signed for Marina Bay Foods Pte. Ltd.: ____________________  Date: __________",
        "Signed for Woodlands Manufacturing Pte. Ltd.: ____________________  Date: __________",
    ],
}


# --- D4: SaaS subscription (DOCX, flowing text, DEV) -----------------------
# Sentosa Hospitality Pte. Ltd. (Customer) / Changi Aviation Services
# Pte. Ltd. (Provider). Carries the DEV deliberately ambiguous
# ``other`` region.

SAAS_01 = {
    "id": "m3b-saas-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "saas",
    "numbering_scheme": "clause-numbered-period",
    "title": "SOFTWARE SUBSCRIPTION AGREEMENT",
    "parties": (
        "Between Sentosa Hospitality Pte. Ltd. (the Customer) and Changi "
        "Aviation Services Pte. Ltd. (the Provider)."
    ),
    "preamble": [
        (
            "This Agreement is made on 2 April 2028 between the Customer "
            "and the Provider. The Customer has asked the Provider to "
            "supply access to its crew rostering software, and the "
            "Provider has agreed to supply that access on the terms set "
            "out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Software" means the Provider\'s crew rostering '
                    "software as described in Schedule 1. 'Subscription "
                    "Period' means each period of 12 months for which the "
                    "Customer has paid the subscription fee."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Provider shall make the Software available to "
                    "the Customer by remote access from 1 May 2028, and "
                    "shall keep the Software available for at least 99% of "
                    "each calendar month. The Provider shall give the "
                    "Customer access credentials for up to 40 users."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Availability",
            heading="Availability",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Customer shall pay the Provider a subscription "
                    "fee of SGD 9,000 per month. The fee shall be paid "
                    "within 14 days after the invoice date. If payment is "
                    "more than 14 days late, the Provider may charge "
                    "interest of 1% per month on the unpaid amount. The "
                    "total fees payable in any calendar month shall not "
                    "exceed SGD 12,000."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Subscription Fees",
            heading="Subscription Fees",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 The Provider may charge a separate fee for "
                    "training, at SGD 2,000 per day. Training fees shall be "
                    "paid as agreed in writing before the training takes "
                    "place."
                ),
            ],
            number="3.2",
            notes="Training fee with no timing pattern.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.1 Neither Party's total liability under this "
                    "Agreement shall exceed SGD 120,000. This cap shall not "
                    "apply to amounts payable for the Software or to loss "
                    "caused by wilful misconduct. The cap in this Clause 4.1 "
                    "applies to the indemnity in Clause 5.1."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Limitation of Liability",
            heading="Limitation of Liability",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.1 The Provider shall indemnify the Customer against "
                    "all losses arising from a third-party claim that the "
                    "Software infringes that party's rights, provided the "
                    "Customer tells the Provider promptly and lets the "
                    "Provider control the defence."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Indemnity",
            heading="Indemnity",
            notes="One-sided beneficiary: only the Provider indemnifies.",
        ),
        clause(
            "termination",
            [
                (
                    "6.1 Either Party may end this Agreement by giving "
                    "written notice to the other Party. No notice period "
                    "shall apply."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Termination",
            heading="Termination",
        ),
        clause(
            "termination",
            [
                (
                    "6.2 If this Agreement is ended under Clause 6.1, the "
                    "Customer shall pay all subscription fees for the "
                    "remainder of the then-current Subscription Period, and "
                    "the Provider shall have no duty to refund any fees "
                    "already paid. If the Customer's ownership changes, the "
                    "Provider may end this Agreement by giving 30 days' "
                    "notice."
                ),
            ],
            number="6.2",
            notes=(
                "Consequences name only the Customer's payment duty; "
                "change-of-control exit right inside a termination span."
            ),
        ),
        clause(
            "term",
            [
                (
                    "7.1 This Agreement shall commence on 1 May 2028 and "
                    "shall continue in force for a period of one year, "
                    "ending on 30 April 2029."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Term",
            heading="Term",
        ),
        clause(
            "renewal",
            [
                (
                    "7.2 At the end of each Subscription Period, this "
                    "Agreement shall renew automatically for a further "
                    "Subscription Period, unless either Party gives 20 days' "
                    "written notice before the renewal date that it does not "
                    "wish to renew."
                ),
            ],
            number="7.2",
            notes="Automatic renewal; 20-day written opt-out.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "8.1 Each Party shall keep the other Party's pricing "
                    "schedules and roster data confidential, shall not share "
                    "them with any person outside its own staff who need "
                    "them for this Agreement, and shall continue to do so "
                    "for two years after this Agreement ends."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Confidentiality",
            heading="Confidentiality",
            notes="Two-year survival stated; no exceptions pattern.",
        ),
        clause(
            "ip",
            [
                (
                    "9.1 All reports and roster plans created by the "
                    "Provider for the Customer under this Agreement shall "
                    "belong to the Customer as soon as they are created."
                ),
            ],
            number="9.1",
            heading_line="Clause 9: Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "governing_law",
            [
                ("10.1 This Agreement shall be governed by the laws of Singapore."),
            ],
            number="10.1",
            heading_line="Clause 10: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "10.2 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Singapore under the rules of "
                    "the Singapore International Arbitration Centre."
                ),
            ],
            number="10.2",
        ),
        clause(
            "assignment",
            [
                (
                    "11.1 Each Party may assign its rights and duties under "
                    "this Agreement to any person without asking the other "
                    "Party for consent."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Assignment",
            heading="Assignment",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 Any notice under this Agreement shall be in "
                    "writing and sent to the address stated in Schedule 2, "
                    "by post or email. A notice sent by email shall be "
                    "treated as received on the next working day after "
                    "sending."
                ),
            ],
            number="12.1",
            heading_line="Clause 12: Notices",
            heading="Notices",
        ),
        clause(
            "other",
            [
                (
                    "13.1 The Parties shall act in good faith towards each "
                    "other, shall cooperate to give effect to the intent of "
                    "this Agreement, and shall take such further steps as may "
                    "be reasonably required from time to time."
                ),
            ],
            number="13.1",
            heading_line="Clause 13: Good Faith",
            heading="Good Faith",
            ambiguous=True,
        ),
        clause(
            "other",
            [
                (
                    "13.2 Each Party shall bear its own costs of negotiating "
                    "and signing this Agreement."
                ),
            ],
            number="13.2",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "survival",
            [
                (
                    "14.1 Clauses 4.1 (Limitation of Liability) and 5.1 "
                    "(Indemnity) shall continue after this Agreement ends. "
                    "Clause 4.1 shall continue without a time limit."
                ),
            ],
            number="14.1",
            heading_line="Clause 14: Survival",
            heading="Survival",
        ),
    ],
    "risk_annotations": [
        {
            "category": "payment_terms",
            "clauses": [3],
            "severity": "medium",
            "note": ("Training fee stated with no timing pattern (m3b-payment_terms-01)."),
            "rival": None,
        },
        {
            "category": "indemnity_scope",
            "clauses": [5],
            "severity": "medium",
            "note": (
                "One-sided beneficiary: only the Provider indemnifies the "
                "Customer; no reciprocal indemnity clause exists (m3b-"
                "indemnity_scope-03)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [6],
            "severity": "medium",
            "note": (
                "Exit right with no notice-period pattern and no "
                "'immediate' phrase; the clause states that no notice "
                "period shall apply (m3b-termination_rights-02)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [7],
            "severity": "medium",
            "note": (
                "Consequences name only the Customer's payment duty, with "
                "no corresponding duty for the Provider (m3b-"
                "termination_rights-03)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [9],
            "severity": "high",
            "note": (
                "Automatic renewal with a 20-day opt-out window, below the "
                "30-day threshold (m3b-auto_renewal-02)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [10],
            "severity": "low",
            "note": (
                "Confidentiality clause states a two-year survival period "
                "but no exceptions pattern (m3b-"
                "confidentiality_survival-03)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [11],
            "severity": "medium",
            "note": (
                "Ownership of created materials stated with no pattern for "
                "pre-existing material (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [12],
            "severity": "low",
            "note": (
                "Governing law stated with no forum or jurisdiction pattern (m3b-governing_law-02)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [14],
            "severity": "high",
            "note": (
                "Assignment with no restriction pattern and no "
                "change-of-control pattern (m3b-change_of_control-01)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 2,
            "category": "payment_terms",
            "note": (
                "Subscription fee with timing (14 days after invoice) and a "
                "late-payment consequence (1% monthly interest), so no "
                "payment candidate."
            ),
        },
        {
            "clause": 2,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (SGD 12,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 4,
            "category": "liability_cap",
            "note": (
                "Cap with a stated amount (SGD 120,000), stated carve-outs "
                "and a cross-reference to the indemnity, so no "
                "liability-cap candidate."
            ),
        },
        {
            "clause": 7,
            "category": "change_of_control",
            "note": (
                "Change-of-control exit right inside a termination span; "
                "the span is termination by operative effect, so no "
                "change-of-control candidate arises from it."
            ),
        },
        {
            "clause": 8,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after one year; "
                "no early ending by choice."
            ),
        },
        {
            "clause": 8,
            "category": "auto_renewal",
            "note": "Term clause states duration only; no renewal language.",
        },
        {
            "clause": 15,
            "category": "limitation_period",
            "note": (
                "Notices clause with an address, permitted methods and a "
                "deemed-received rule, so no limitation-period candidate."
            ),
        },
        {
            "clause": 17,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 5,
            "category": "ip_ownership",
            "note": (
                "An indemnity over third-party claims that the Software "
                "infringes another party's rights is indemnity, not ip "
                "(02 §2.10 exclusion); no IP-ownership candidate arises "
                "from it."
            ),
        },
        {
            "clause": 13,
            "category": "governing_law",
            "note": (
                "Dispute clause names arbitration in Singapore; the "
                "governing-law clause states no forum, so no forum "
                "mismatch arises and no governing-law candidate arises "
                "from this clause."
            ),
        },
        {
            "clause": 18,
            "category": "confidentiality_survival",
            "note": (
                "Survival listing clause: it lists Clauses 4.1 and 5.1 as "
                "surviving; it states no confidentiality duty of its own, "
                "so no confidentiality-survival candidate arises from it."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Sentosa Hospitality Pte. Ltd.: ____________________  Date: __________",
        "Signed for Changi Aviation Services Pte. Ltd.: ____________________  Date: __________",
    ],
}


# --- D5: franchise agreement (PDF, "Clause N." headings, DEV) -------------
# Orchard Retail Group Pte. Ltd. (Franchisor) / Serangoon Media
# Pte. Ltd. (Franchisee).

FRANCHISE_01 = {
    "id": "m3b-franchise-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "franchise",
    "numbering_scheme": "clause-numbered-period",
    "title": "FRANCHISE AGREEMENT",
    "parties": (
        "Between Orchard Retail Group Pte. Ltd. (the Franchisor) and "
        "Serangoon Media Pte. Ltd. (the Franchisee)."
    ),
    "preamble": [
        (
            "This Agreement is made on 15 April 2028 between the Franchisor "
            "and the Franchisee. The Franchisor has agreed to grant the "
            "Franchisee a franchise to operate a retail outlet under the "
            "Franchisor's brand, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Franchise" means the right to operate a retail '
                    "outlet under the Franchisor's brand at 14 Serangoon "
                    'Road, Singapore. "Brand Materials" means the signs, '
                    "packaging and advertising material supplied by the "
                    "Franchisor for the outlet."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Franchisor shall supply the Brand Materials "
                    "and the operations manual to the Franchisee before the "
                    "outlet opens on 1 June 2028, and shall train the "
                    "Franchisee's staff for two weeks before opening."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Grant and Opening",
            heading="Grant and Opening",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Franchisee shall pay the Franchisor a royalty "
                    "of 5% of gross sales each month. The royalty shall be "
                    "paid within 14 days after the end of each month. If "
                    "payment is more than 14 days late, the Franchisor may "
                    "charge interest of 1% per month on the unpaid amount. "
                    "The royalty payable in any month shall not exceed "
                    "SGD 15,000."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Royalties",
            heading="Royalties",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 The Franchisee shall pay an advertising levy of "
                    "SGD 3,000 per quarter into the Franchisor's advertising "
                    "fund. The levy shall be paid by bank transfer to the "
                    "Franchisor's account in Singapore."
                ),
            ],
            number="3.2",
            notes="Advertising levy with no timing pattern.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.1 The Franchisor's total liability under this "
                    "Agreement shall not exceed two times the fees paid by "
                    "the Franchisee in the 12 months before the claim, "
                    "except for loss the Franchisor cannot foresee."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Limitation of Liability",
            heading="Limitation of Liability",
        ),
        clause(
            "indemnity",
            [
                (
                    "4.2 The Franchisee shall indemnify the Franchisor "
                    "against any and all losses, costs and legal fees, "
                    "howsoever arising, arising from any claim that the "
                    "Franchisee's operation of the outlet causes injury or "
                    "damage to any person."
                ),
            ],
            number="4.2",
        ),
        clause(
            "termination",
            [
                (
                    "5.1 If either Party fails to carry out a material duty "
                    "under this Agreement, the other Party shall notify the "
                    "Party in breach within 14 days after discovering the "
                    "failure. The other Party may end this Agreement at once "
                    "by giving written notice, and no period for remedy "
                    "shall apply."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Termination",
            heading="Termination",
        ),
        clause(
            "termination",
            [
                (
                    "5.2 Either Party may end this Agreement at any time by "
                    "giving the other Party 90 days' written notice. If the "
                    "Franchisor ends this Agreement under this Clause 5.2, "
                    "it shall pay for all Brand Materials already supplied."
                ),
            ],
            number="5.2",
        ),
        clause(
            "term",
            [
                (
                    "6.1 This Agreement shall commence on 1 June 2028 and "
                    "shall continue in force for a period of five years, "
                    "ending on 31 May 2033."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Term and Renewal",
            heading="Term and Renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "6.2 At the end of the five-year period, this Agreement "
                    "shall renew automatically for further periods of five "
                    "years each, unless either Party gives written notice "
                    "that it does not wish to renew."
                ),
            ],
            number="6.2",
            notes="Automatic renewal with no opt-out period stated at all.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.1 Each Party shall keep the other Party's pricing "
                    "schedules, store designs and sales data confidential, "
                    "shall not share them with any person outside its own "
                    "staff who need them for this Agreement, and shall "
                    "continue to do so for six months after this Agreement "
                    "ends. This duty shall not apply to information that is "
                    "already public."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "ip",
            [
                (
                    "8.1 All advertising material created by the Franchisee "
                    "for the outlet shall belong to the Franchisor as soon "
                    "as it is created."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "governing_law",
            [
                ("9.1 This Agreement shall be governed by the laws of Singapore."),
            ],
            number="9.1",
            heading_line="Clause 9: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "governing_law",
            [
                (
                    "9.2 The courts of Kuala Lumpur shall have exclusive "
                    "jurisdiction over any dispute arising from this "
                    "Agreement."
                ),
            ],
            number="9.2",
            heading="Jurisdiction",
            notes="Forum is Kuala Lumpur.",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.3 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Singapore under the rules of "
                    "the Singapore International Arbitration Centre."
                ),
            ],
            number="9.3",
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 If the Franchisee's ownership changes, the "
                    "Franchisor shall be told at once, but the Franchisor "
                    "shall have no right to end this Agreement because of "
                    "the change."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "10.2 The Franchisee may assign its rights under this "
                    "Agreement to a company in the same group, provided it "
                    "tells the Franchisor at least 30 days before the "
                    "assignment takes effect."
                ),
            ],
            number="10.2",
            notes="Consent exception to a group company WITH a notice duty.",
        ),
        clause(
            "notices",
            [
                (
                    "11.1 A notice of breach under this Agreement shall be "
                    "given in writing within 30 days after the breach is "
                    "discovered. A notice shall be treated as received on "
                    "the next working day after it is sent."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Notices",
            heading="Notices",
        ),
        clause(
            "indemnity",
            [
                (
                    "12.1 The Franchisor shall indemnify the Franchisee "
                    "against losses arising from a third-party claim that "
                    "the Brand Materials infringe that party's rights, "
                    "provided the Franchisee tells the Franchisor promptly "
                    "and lets the Franchisor control the defence. The "
                    "indemnity in this Clause 12.1 is limited to "
                    "SGD 100,000 under Clause 4.1."
                ),
            ],
            number="12.1",
            heading_line="Clause 12: Brand Indemnity",
            heading="Brand Indemnity",
            notes="Capped indemnity with a cross-reference to the cap clause.",
        ),
    ],
    "risk_annotations": [
        {
            "category": "payment_terms",
            "clauses": [3],
            "severity": "medium",
            "note": (
                "Advertising levy of SGD 3,000 per quarter stated with no "
                "timing pattern (m3b-payment_terms-01)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [4],
            "severity": "low",
            "note": (
                "Cap amount stated (two times fees) but the exclusion is "
                "free text with no recognised category word ('loss the "
                "Franchisor cannot foresee') (m3b-liability_cap-02)."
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
            "category": "termination_rights",
            "clauses": [6],
            "severity": "medium",
            "note": (
                "Termination for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [9],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all (m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [10],
            "severity": "low",
            "note": (
                "Confidentiality duty survives for six months only, below "
                "the one-year threshold (m3b-confidentiality_survival-02)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [11],
            "severity": "medium",
            "note": (
                "Ownership of created materials stated with no pattern for "
                "pre-existing material (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [12],
            "severity": "low",
            "note": (
                "Governing law stated with no forum or jurisdiction pattern (m3b-governing_law-02)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [13, 14],
            "severity": "high",
            "note": (
                "Jurisdiction clause names the courts of Kuala Lumpur while "
                "the dispute clause names arbitration in Singapore (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [15],
            "severity": "medium",
            "note": (
                "Change-of-control pattern with no exit-right pattern for "
                "the other party (m3b-change_of_control-02)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [6, 17],
            "severity": "high",
            "note": (
                "Breach notice stated as 14 days in Clause 5.1 and as 30 "
                "days in Clause 11.1 for the same duty (m3b-"
                "limitation_period-01)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [17],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 2,
            "category": "payment_terms",
            "note": (
                "Royalty with timing (14 days after month end) and a "
                "late-payment consequence (1% monthly interest), so no "
                "payment candidate."
            ),
        },
        {
            "clause": 2,
            "category": "liability_cap",
            "note": (
                "A monthly royalty cap (SGD 15,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 7,
            "category": "termination_rights",
            "note": (
                "Termination clause naming both parties' exit rights, with "
                "90 days' notice and payment for materials supplied, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 8,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after five "
                "years; no early ending by choice."
            ),
        },
        {
            "clause": 8,
            "category": "auto_renewal",
            "note": "Term clause states duration only; no renewal language.",
        },
        {
            "clause": 16,
            "category": "change_of_control",
            "note": (
                "Consent exception to a group company WITH a 30-day notice "
                "duty to the other party, so no change-of-control candidate."
            ),
        },
        {
            "clause": 18,
            "category": "indemnity_scope",
            "note": (
                "Indemnity with a stated cap and a cross-reference to the "
                "cap clause, limited to third-party claims with notice and "
                "defence-control conditions, so no indemnity candidate."
            ),
        },
        {
            "clause": 7,
            "category": "limitation_period",
            "note": (
                "Termination notice of 90 days, while the notices clause "
                "states that a notice is treated as received on the next "
                "working day after it is sent, so the notice takes effect "
                "well before its deadline and no limitation-period "
                "candidate arises."
            ),
        },
        {
            "clause": 10,
            "category": "ip_ownership",
            "note": (
                "A secrecy duty over store designs is confidentiality, not "
                "IP ownership (02 §2.11 exclusion); no IP-ownership "
                "candidate."
            ),
        },
        {
            "clause": 18,
            "category": "ip_ownership",
            "note": (
                "An indemnity over third-party claims that the Brand "
                "Materials infringe another party's rights is indemnity, "
                "not ip (02 §2.10 exclusion); no IP-ownership candidate "
                "arises from it."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Orchard Retail Group Pte. Ltd.: ____________________  Date: __________",
        "Signed for Serangoon Media Pte. Ltd.: ____________________  Date: __________",
    ],
}


# --- D6: distribution agreement (DOCX, flowing text, DEV) -----------------
# Bukit Timah Properties Pte. Ltd. (Supplier) / Kallang Sports
# Pte. Ltd. (Distributor). This contract has NO governing-law clause:
# the absence is recorded as a coverage gap (governing_law-01
# dormant), never as a gold annotation.

DISTRIBUTION_01 = {
    "id": "m3b-distribution-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "distribution",
    "numbering_scheme": "clause-numbered-period",
    "title": "DISTRIBUTION AGREEMENT",
    "parties": (
        "Between Bukit Timah Properties Pte. Ltd. (the Supplier) and "
        "Kallang Sports Pte. Ltd. (the Distributor)."
    ),
    "preamble": [
        (
            "This Agreement is made on 28 April 2028 between the Supplier "
            "and the Distributor. The Supplier has agreed to appoint the "
            "Distributor as its distributor for sports equipment in "
            "Singapore, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Products" means the sports equipment listed in '
                    "Schedule 1. 'Territory' means Singapore."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Supplier shall deliver the Products to the "
                    "Distributor's warehouse at 8 Kallang Avenue, Singapore, "
                    "in the quantities stated in Schedule 2. The "
                    "Distributor may inspect the Products within 5 working "
                    "days after delivery and may reject any Products that "
                    "are damaged."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Delivery",
            heading="Delivery",
            table=[
                ["Quarter 1", "400 units"],
                ["Quarter 2", "500 units"],
                ["Quarter 3", "500 units"],
                ["Quarter 4", "600 units"],
            ],
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Distributor shall pay the Supplier SGD 60,000 "
                    "per quarter for the Products. Each payment shall be "
                    "made within 30 days after the invoice date. If payment "
                    "is more than 14 days late, the Supplier may charge "
                    "interest of 1% per month on the unpaid amount. The "
                    "total amount payable in any quarter shall not exceed "
                    "SGD 75,000."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Payment",
            heading="Payment",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 The Supplier may set off any amount it owes the "
                    "Distributor against any amount the Distributor owes it, "
                    "without limit and without giving notice."
                ),
            ],
            number="3.2",
            notes="Set-off with no stated limit or condition pattern.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.1 Neither Party shall be liable to the other Party "
                    "for any loss under this Agreement. Neither Party shall "
                    "be liable for loss of profits, loss of business or any "
                    "indirect loss."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Limitation of Liability",
            heading="Limitation of Liability",
            notes="States exclusions of loss but no cap amount and no carve-out.",
        ),
        clause(
            "indemnity",
            [
                (
                    "4.2 The Distributor shall indemnify the Supplier "
                    "against all losses arising from a third-party claim "
                    "that the Distributor's marketing of the Products "
                    "infringes that party's rights, provided the Supplier "
                    "tells the Distributor promptly and lets the Distributor "
                    "control the defence."
                ),
            ],
            number="4.2",
            notes="One-sided beneficiary: only the Distributor indemnifies.",
        ),
        clause(
            "termination",
            [
                (
                    "5.1 The Supplier may end this Agreement at any time by "
                    "giving 30 days' written notice to the Distributor. The "
                    "Distributor shall have no right to end this Agreement "
                    "under this Clause 5.1."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Termination",
            heading="Termination",
        ),
        clause(
            "termination",
            [
                (
                    "5.2 Either Party may end this Agreement by giving the "
                    "other Party 30 days' written notice if the other Party "
                    "fails to carry out a material duty and does not fix "
                    "that failure within 30 days after receiving notice of "
                    "it."
                ),
            ],
            number="5.2",
        ),
        clause(
            "term",
            [
                (
                    "6.1 This Agreement shall commence on 1 May 2028 and "
                    "shall continue in force for a period of two years, "
                    "ending on 30 April 2030."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Term",
            heading="Term",
        ),
        clause(
            "renewal",
            [
                (
                    "6.2 At the end of the two-year period, this Agreement "
                    "shall renew automatically for further periods of one "
                    "year each, unless either Party gives 20 days' written "
                    "notice before the renewal date that it does not wish to "
                    "renew."
                ),
            ],
            number="6.2",
            notes="Automatic renewal; 20-day written opt-out.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.1 Each Party shall keep the other Party's pricing "
                    "schedules and customer names confidential, shall not "
                    "share them with any person outside its own staff who "
                    "need them for this Agreement, and shall continue to do "
                    "so for two years after this Agreement ends."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Confidentiality",
            heading="Confidentiality",
            notes="Two-year survival stated; no exceptions pattern.",
        ),
        clause(
            "ip",
            [
                (
                    "8.1 The Supplier grants the Distributor a licence to "
                    "use the Supplier's trade marks on the Products and in "
                    "advertising for the Products."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.1 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Singapore under the rules of "
                    "the Singapore International Arbitration Centre."
                ),
            ],
            number="9.1",
            heading_line="Clause 9: Disputes",
            heading="Disputes",
            notes=(
                "Dispute clause only; this contract has no governing-law "
                "clause at all (see coverage_gaps)."
            ),
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 Neither Party may assign its rights or duties "
                    "under this Agreement to any other person without the "
                    "other Party's written consent."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Assignment",
            heading="Assignment",
        ),
        clause(
            "notices",
            [
                (
                    "11.1 Any notice under this Agreement shall be in "
                    "writing and sent to the address stated in Schedule 3, "
                    "by post or email. A notice sent by email shall be "
                    "treated as received on the next working day after "
                    "sending."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Notices",
            heading="Notices",
        ),
        clause(
            "data_protection",
            [
                (
                    "12.1 The Distributor shall process the Supplier's staff "
                    "contact details only as instructed by the Supplier, "
                    "shall keep them secure, and shall delete them within 30 "
                    "days after this Agreement ends."
                ),
            ],
            number="12.1",
            heading_line="Clause 12: Personal Data",
            heading="Personal Data",
        ),
        clause(
            "non_solicitation",
            [
                (
                    "13.1 For 12 months after this Agreement ends, neither "
                    "Party shall directly solicit the other Party's customers "
                    "for competing sports equipment."
                ),
            ],
            number="13.1",
            heading_line="Clause 13: Non-Solicitation",
            heading="Non-Solicitation",
        ),
        clause(
            "other",
            [
                (
                    "13.2 Each Party shall bear its own costs of negotiating "
                    "and signing this Agreement."
                ),
            ],
            number="13.2",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
    ],
    "risk_annotations": [
        {
            "category": "payment_terms",
            "clauses": [3],
            "severity": "low",
            "note": ("Set-off with no stated limit or condition pattern (m3b-payment_terms-03)."),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [4],
            "severity": "medium",
            "note": (
                "Cap clause states no cap amount and no exclusion pattern (m3b-liability_cap-01)."
            ),
            "rival": "indemnity",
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
            "category": "indemnity_scope",
            "clauses": [5],
            "severity": "medium",
            "note": (
                "One-sided beneficiary: only the Distributor indemnifies "
                "the Supplier; no reciprocal indemnity clause exists (m3b-"
                "indemnity_scope-03)."
            ),
            "rival": None,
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
            "category": "termination_rights",
            "clauses": [6],
            "severity": "high",
            "note": (
                "Only the Supplier may end the Agreement under Clause 5.1; "
                "the Distributor has no exit right there (m3b-"
                "termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [9],
            "severity": "high",
            "note": (
                "Automatic renewal with a 20-day opt-out window, below the "
                "30-day threshold (m3b-auto_renewal-02)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [10],
            "severity": "low",
            "note": (
                "Confidentiality clause states a two-year survival period "
                "but no exceptions pattern (m3b-"
                "confidentiality_survival-03)."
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
    ],
    "hard_negatives": [
        {
            "clause": 2,
            "category": "payment_terms",
            "note": (
                "Quarterly fee with timing (30 days after invoice) and a "
                "late-payment consequence (1% monthly interest), so no "
                "payment candidate."
            ),
        },
        {
            "clause": 2,
            "category": "liability_cap",
            "note": (
                "A quarterly fee cap (SGD 75,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 7,
            "category": "termination_rights",
            "note": (
                "Termination clause naming both parties' exit rights, with "
                "30 days' notice and a 30-day cure period, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 8,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after two "
                "years; no early ending by choice."
            ),
        },
        {
            "clause": 8,
            "category": "auto_renewal",
            "note": "Term clause states duration only; no renewal language.",
        },
        {
            "clause": 13,
            "category": "change_of_control",
            "note": (
                "Assignment only with the other party's written consent, so "
                "no change-of-control candidate."
            ),
        },
        {
            "clause": 14,
            "category": "limitation_period",
            "note": (
                "Notices clause with an address, permitted methods and a "
                "deemed-received rule, so no limitation-period candidate."
            ),
        },
        {
            "clause": 15,
            "category": "confidentiality_survival",
            "note": (
                "Personal-data handling (processing on instructions, "
                "deletion) is data_protection, not confidentiality survival "
                "(G-04); no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 17,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 5,
            "category": "ip_ownership",
            "note": (
                "An indemnity over third-party claims that the "
                "Distributor's marketing infringes another party's rights "
                "is indemnity, not ip (02 §2.10 exclusion); no "
                "IP-ownership candidate arises from it."
            ),
        },
        {
            "clause": 12,
            "category": "governing_law",
            "note": (
                "Dispute clause names arbitration in Singapore; this "
                "contract has no governing-law clause at all, so no forum "
                "mismatch arises and no governing-law candidate arises "
                "from this clause."
            ),
        },
    ],
    "coverage_gaps": [
        {
            "rule": "m3b-governing_law-01",
            "note": (
                "This contract has no governing-law clause at all. "
                "governing_law-01 is dormant in M3-B by the design default "
                "(the M3-A evidence verifier has no absence support), so "
                "the absence is recorded here as a coverage gap, NOT as a "
                "gold annotation."
            ),
        },
        {
            "rule": "m3b-missing_provision-01",
            "note": (
                "missing_provision is dormant: no reviewed playbook exists, "
                "so no absence is evaluated for any contract in this "
                "dataset."
            ),
        },
    ],
    "upstream_errors": [],
    "trailer": [
        "Signed for Bukit Timah Properties Pte. Ltd.: ____________________  Date: __________",
        "Signed for Kallang Sports Pte. Ltd.: ____________________  Date: __________",
    ],
}


# ---------------------------------------------------------------------------
# TEST contracts
# ---------------------------------------------------------------------------

# --- T1: NDA (PDF, "Clause N." headings, TEST) -----------------------------
# Straits Trading Pte. Ltd. (Disclosing Party) / Harbourfront Advisory
# Pte. Ltd. (Receiving Party).

NDA_02 = {
    "id": "m3b-nda-02",
    "split": "test",
    "kind": "pdf",
    "contract_type": "nda",
    "numbering_scheme": "clause-numbered-period",
    "title": "NON-DISCLOSURE AGREEMENT",
    "parties": (
        "Between Straits Trading Pte. Ltd. (the Disclosing Party) and "
        "Harbourfront Advisory Pte. Ltd. (the Receiving Party)."
    ),
    "preamble": [
        (
            "This Agreement is made on 9 January 2028 between the "
            "Disclosing Party and the Receiving Party. The Disclosing "
            "Party has agreed to share certain business information with "
            "the Receiving Party so that the Receiving Party may assess a "
            "proposed trading venture, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Confidential Information" means all business '
                    "information disclosed by the Disclosing Party to the "
                    "Receiving Party under this Agreement, including "
                    "supplier prices, shipping schedules, client lists, "
                    "product designs and market analyses, in whatever form, "
                    "but not information that is already public."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.1 The Receiving Party shall keep the Confidential "
                    "Information secret, shall not disclose it to any "
                    "person outside its own staff who need it for the "
                    "assessment, and shall return all documents and files "
                    "containing it when this Agreement ends."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.2 The Receiving Party shall keep the Disclosing "
                    "Party's customer names, email addresses and telephone "
                    "numbers confidential, shall not disclose such "
                    "information to any third party, and shall notify the "
                    "Disclosing Party within 72 hours after discovering any "
                    "unauthorised disclosure of such information. This duty "
                    "shall continue for six months after this Agreement ends."
                ),
            ],
            number="2.2",
            secondary="data_protection",
            notes=(
                "Primary is confidentiality by operative effect (a secrecy "
                "duty over a customer list); data_protection is the rival "
                "because the list is personal data about individuals "
                "(design §1.5 G-04, boundary B-02)."
            ),
        ),
        clause(
            "term",
            [
                (
                    "3.1 This Agreement shall commence on 9 January 2028 "
                    "and shall continue in force for a period of two years, "
                    "ending on 8 January 2030."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Term",
            heading="Term",
        ),
        clause(
            "renewal",
            [
                (
                    "3.2 At the end of the two-year period, this Agreement "
                    "shall renew automatically for further periods of one "
                    "year each, unless either Party gives written notice "
                    "that it does not wish to renew."
                ),
            ],
            number="3.2",
            notes="Automatic renewal with no opt-out period stated at all.",
        ),
        clause(
            "renewal",
            [
                (
                    "3.3 The Parties may agree in writing to extend this "
                    "Agreement for a further period on such terms as they "
                    "shall agree at the time. No extension shall take effect "
                    "unless both Parties have signed a written extension."
                ),
            ],
            number="3.3",
            notes="Renewal by agreement only; not automatic.",
        ),
        clause(
            "termination",
            [
                (
                    "4.1 The Disclosing Party may end this Agreement at any "
                    "time by giving 30 days' written notice to the Receiving "
                    "Party. If the Receiving Party's ownership changes, the "
                    "Disclosing Party may end this Agreement by giving 30 "
                    "days' notice. If the Disclosing Party ends this "
                    "Agreement under this Clause 4.1, the Receiving Party "
                    "shall return all Confidential Information within 7 days "
                    "after the end date."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Termination",
            heading="Termination",
            notes=(
                "One-sided convenience exit; also carries a "
                "change-of-control exit right inside a termination span."
            ),
        ),
        clause(
            "payment",
            [
                (
                    "5.1 The Disclosing Party shall pay the Receiving Party "
                    "a fee of SGD 8,000 for the assessment work described in "
                    "Schedule 1. The fee shall be paid by bank transfer to "
                    "the Receiving Party's account in Singapore. The total "
                    "fees payable in any month shall not exceed SGD 10,000."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Fees",
            heading="Fees",
        ),
        clause(
            "liability_cap",
            [
                (
                    "6.1 Neither Party shall be liable for any loss arising "
                    "under this Agreement, and neither Party shall be liable "
                    "for any loss of profits or indirect losses."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Limitation of Liability",
            heading="Limitation of Liability",
            notes="States exclusions of loss but no cap amount and no carve-out.",
        ),
        clause(
            "indemnity",
            [
                (
                    "7.1 The Receiving Party shall indemnify the Disclosing "
                    "Party against any and all losses, costs and legal fees, "
                    "howsoever arising, whether direct or indirect, arising "
                    "from the Receiving Party's use of the Confidential "
                    "Information."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Indemnity",
            heading="Indemnity",
        ),
        clause(
            "ip",
            [
                (
                    "8.1 The Receiving Party grants the Disclosing Party a "
                    "licence to use the assessment reports produced under "
                    "this Agreement."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "governing_law",
            [
                ("9.1 This Agreement shall be governed by the laws of Singapore."),
            ],
            number="9.1",
            heading_line="Clause 9: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.2 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Hong Kong under the rules of "
                    "the Hong Kong International Arbitration Centre."
                ),
            ],
            number="9.2",
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 If the Receiving Party's ownership changes, the "
                    "Disclosing Party shall be told at once, but the "
                    "Disclosing Party shall have no right to end this "
                    "Agreement because of the change."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Assignment",
            heading="Assignment",
            notes="Change of control with no exit right for the other party.",
        ),
        clause(
            "force_majeure",
            [
                (
                    "11.1 If a flood, fire, epidemic or government order "
                    "prevents a Party from performing, that Party shall not "
                    "be liable for the delay while the event continues, "
                    "provided it tells the other Party within 5 working days. "
                    "If the event lasts more than 60 days, either Party may "
                    "end this Agreement."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Force Majeure",
            heading="Force Majeure",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 Any notice of termination under this Agreement "
                    "shall be given in writing and shall be effective 14 days "
                    "after it is sent. A notice shall state the reason for "
                    "termination."
                ),
            ],
            number="12.1",
            heading_line="Clause 12: Notices",
            heading="Notices",
        ),
        clause(
            "data_protection",
            [
                (
                    "13.1 The Receiving Party shall process the Disclosing "
                    "Party's staff contact details only as instructed by the "
                    "Disclosing Party, shall keep them secure, and shall "
                    "notify the Disclosing Party within 48 hours after "
                    "discovering a personal data breach."
                ),
            ],
            number="13.1",
            heading_line="Clause 13: Personal Data",
            heading="Personal Data",
        ),
        clause(
            "other",
            [
                (
                    "13.2 Each Party shall bear its own costs of negotiating "
                    "and signing this Agreement."
                ),
            ],
            number="13.2",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "governing_law",
            [
                (
                    "14.1 The courts of Kuala Lumpur shall have exclusive "
                    "jurisdiction over any dispute arising from this "
                    "Agreement."
                ),
            ],
            number="14.1",
            heading_line="Clause 14: Jurisdiction",
            heading="Jurisdiction",
            notes="Separate jurisdiction clause; forum is Kuala Lumpur.",
        ),
        clause(
            "payment",
            [
                (
                    "15.1 The Disclosing Party shall reimburse the Receiving "
                    "Party for reasonable travel expenses incurred for the "
                    "assessment. Each expense claim shall be paid within 14 "
                    "days after the invoice date. If payment is more than 14 "
                    "days late, the Disclosing Party may charge interest of "
                    "1% per month on the unpaid amount. The total expenses "
                    "payable under this Agreement shall not exceed "
                    "SGD 3,000."
                ),
            ],
            number="15.1",
            heading_line="Clause 15: Expenses",
            heading="Expenses",
        ),
        clause(
            "payment",
            [
                (
                    "16.1 The Disclosing Party shall pay the Receiving Party "
                    "a training fee of SGD 2,000 for training the Disclosing "
                    "Party's staff in the use of the assessment tools. The "
                    "fee shall be paid within 14 days after the invoice "
                    "date. If payment is more than 14 days late, the "
                    "Receiving Party may charge interest of 1% per month on "
                    "the unpaid amount."
                ),
            ],
            number="16.1",
            heading_line="Clause 16: Training Fee",
            heading="Training Fee",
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
                "Confidentiality duty survives for six months only, below "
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
                "Only the Disclosing Party may end the Agreement; no exit "
                "right for the Receiving Party is stated (m3b-"
                "termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [7],
            "severity": "medium",
            "note": ("Fee of SGD 8,000 stated with no timing pattern (m3b-payment_terms-01)."),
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
                "with no limiting pattern (m3b-indemnity_scope-01)."
            ),
            "rival": "liability_cap",
        },
        {
            "category": "indemnity_scope",
            "clauses": [9, 8],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to a "
                "liability cap clause (m3b-indemnity_scope-02)."
            ),
            "rival": "liability_cap",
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
            "clauses": [11],
            "severity": "low",
            "note": (
                "Governing law stated with no forum or jurisdiction pattern (m3b-governing_law-02)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [18, 12],
            "severity": "high",
            "note": (
                "Governing-law forum (courts of Kuala Lumpur, Clause 14.1) "
                "differs from the dispute-resolution forum (arbitration in "
                "Hong Kong, Clause 9.2) (m3b-governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [13],
            "severity": "medium",
            "note": (
                "Change-of-control pattern with no exit-right pattern for "
                "the other party (m3b-change_of_control-02)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [6, 15],
            "severity": "high",
            "note": (
                "Termination notice stated as 30 days in Clause 4.1 and as "
                "14 days in Clause 12.1 for the same duty (m3b-"
                "limitation_period-01)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [2, 16],
            "severity": "high",
            "note": (
                "Unauthorised-disclosure notification stated as 72 hours in "
                "Clause 2.2 and as 48 hours in Clause 13.1 for the same "
                "duty (m3b-limitation_period-01)."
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
            "clause": 3,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after two "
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
            "clause": 6,
            "category": "change_of_control",
            "note": (
                "Change-of-control exit right inside a termination span; "
                "the span is termination by operative effect, so no "
                "change-of-control candidate arises from it."
            ),
        },
        {
            "clause": 7,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (SGD 10,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 14,
            "category": "termination_rights",
            "note": (
                "Ending right inside a force majeure span (B-03 / F-10); "
                "the span is force_majeure by operative effect, so no "
                "termination candidate arises from it."
            ),
        },
        {
            "clause": 16,
            "category": "confidentiality_survival",
            "note": (
                "Personal-data handling (breach notification, processing on "
                "instructions) is data_protection, not confidentiality "
                "survival (G-04); no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 17,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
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
            "clause": 19,
            "category": "payment_terms",
            "note": (
                "Expense reimbursement with timing (14 days after invoice) "
                "and a late-payment consequence (1% monthly interest), so "
                "no payment candidate."
            ),
        },
        {
            "clause": 19,
            "category": "liability_cap",
            "note": (
                "A total-expenses cap (SGD 3,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 20,
            "category": "payment_terms",
            "note": (
                "Training fee with timing (14 days after invoice) and a "
                "late-payment consequence (1% monthly interest), so no "
                "payment candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Straits Trading Pte. Ltd.: ____________________  Date: __________",
        "Signed for Harbourfront Advisory Pte. Ltd.: ____________________  Date: __________",
    ],
}


# --- T2: service agreement (PDF, "Clause N." headings, TEST) --------------
# Woodlands Engineering Pte. Ltd. (Service Provider) / Tampines
# Facilities Pte. Ltd. (Customer). Carries the TEST renewal-as-term
# upstream error (different wording from the DEV one) and the
# critical uncapped-indemnity-plus-low-cap combination.

SERVICE_02 = {
    "id": "m3b-service-02",
    "split": "test",
    "kind": "pdf",
    "contract_type": "service",
    "numbering_scheme": "clause-numbered-period",
    "title": "SERVICE AGREEMENT",
    "parties": (
        "Between Woodlands Engineering Pte. Ltd. (the Service Provider) "
        "and Tampines Facilities Pte. Ltd. (the Customer)."
    ),
    "preamble": [
        (
            "This Agreement is made on 18 February 2028 between the "
            "Service Provider and the Customer. The Customer has asked "
            "the Service Provider to maintain its air-conditioning "
            "systems, and the Service Provider has agreed to provide "
            "those maintenance services on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Services" means the planned maintenance, repair '
                    "and inspection of the Customer's air-conditioning "
                    'systems as described in Schedule 1. "Deliverables" '
                    "means the maintenance reports and inspection "
                    "certificates produced under this Agreement."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "renewal",
            [
                (
                    "4.1 The Term of this Agreement shall be two years "
                    "from 1 June 2028. The Term shall be extended "
                    "automatically for further periods of one year each "
                    "unless either Party gives written notice of "
                    "non-renewal at least 10 days before the end of the "
                    "Term."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Term",
            heading="Term",
            secondary="term",
            notes=(
                "Gold label is renewal by operative effect (the operative "
                "content is the automatic extension); the heading says "
                "'Term' and the body leads with duration, so term is the "
                "rival (02 §3.4 heading/body mismatch, F-01). The "
                "segmenter is expected to label this span term."
            ),
        ),
        clause(
            "renewal",
            [
                (
                    "4.2 The Parties may agree in writing to extend this "
                    "Agreement for a further period on such terms as they "
                    "shall agree at the time. No extension shall take effect "
                    "unless both Parties have signed a written extension."
                ),
            ],
            number="4.2",
            notes="Renewal by agreement only; not automatic.",
        ),
        clause(
            "termination",
            [
                (
                    "5.1 Either Party may end this Agreement by giving "
                    "written notice to the other Party. No notice period "
                    "shall apply."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Termination",
            heading="Termination",
        ),
        clause(
            "termination",
            [
                (
                    "5.2 If this Agreement is ended under Clause 5.1, the "
                    "Customer shall pay all fees for the remainder of the "
                    "then-current year, and the Service Provider shall have "
                    "no duty to refund any fees already paid. The Party "
                    "ending this Agreement shall notify the other Party "
                    "within 14 days after the event giving rise to the "
                    "ending. If the Customer's ownership changes, the "
                    "Service Provider may end this Agreement by giving 30 "
                    "days' notice."
                ),
            ],
            number="5.2",
            notes=(
                "Consequences name only the Customer's payment duty; "
                "change-of-control exit right inside a termination span."
            ),
        ),
        clause(
            "payment",
            [
                (
                    "6.1 The Customer shall pay the Service Provider fees "
                    "of SGD 300,000 per year for the Services, in monthly "
                    "instalments of SGD 25,000. Each instalment shall be "
                    "paid within 30 days after the invoice date. If an "
                    "instalment is more than 14 days late, the Service "
                    "Provider may charge interest of 1% per month on the "
                    "unpaid amount. The total fees payable in any calendar "
                    "month shall not exceed SGD 30,000."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Payment",
            heading="Payment",
        ),
        clause(
            "payment",
            [
                (
                    "6.2 If the Customer fails to pay an instalment, the "
                    "Service Provider shall send a reminder. If the Customer "
                    "still does not pay, the Service Provider may stop "
                    "further work until payment is made."
                ),
            ],
            number="6.2",
            notes="Late-payment phrase with no interest or charge pattern.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "7.1 The Service Provider's total liability under this "
                    "Agreement shall not exceed SGD 40,000, except for "
                    "amounts the Service Provider cannot reasonably foresee."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Limitation of Liability",
            heading="Limitation of Liability",
            span_page_break=True,
        ),
        clause(
            "indemnity",
            [
                (
                    "7.2 The Service Provider shall indemnify the Customer "
                    "against any and all losses, costs and legal fees, "
                    "howsoever arising, arising from any claim that the "
                    "Services cause injury or damage to any person."
                ),
            ],
            number="7.2",
        ),
        clause(
            "ip",
            [
                (
                    "8.1 All maintenance reports and inspection certificates "
                    "created by the Service Provider for the Customer under "
                    "this Agreement shall belong to the Customer as soon as "
                    "they are created."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "ip",
            [
                (
                    "8.2 The Service Provider shall retain ownership of all "
                    "maintenance reports and inspection certificates created "
                    "under this Agreement, and the Customer shall have no "
                    "right in them."
                ),
            ],
            number="8.2",
            notes="Conflicting ownership pattern for the same deliverable.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "9.1 Each Party shall keep the other Party's pricing "
                    "schedules, equipment designs and site lists "
                    "confidential, shall not share them with any person "
                    "outside its own staff who need them for this Agreement, "
                    "and shall notify the other Party within 48 hours after "
                    "discovering any unauthorised disclosure of such "
                    "information. Each Party shall continue to do so for "
                    "three years after this Agreement ends. This duty shall "
                    "not apply to information that is already public or "
                    "that must be disclosed by law."
                ),
            ],
            number="9.1",
            heading_line="Clause 9: Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "governing_law",
            [
                ("10.1 This Agreement shall be governed by the laws of Singapore."),
            ],
            number="10.1",
            heading_line="Clause 10: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "governing_law",
            [
                (
                    "10.2 The courts of Singapore shall have exclusive "
                    "jurisdiction over any dispute arising from this "
                    "Agreement."
                ),
            ],
            number="10.2",
            heading="Jurisdiction",
            notes="Separate jurisdiction clause; forum is Singapore.",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "10.3 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Hong Kong under the rules of "
                    "the Hong Kong International Arbitration Centre."
                ),
            ],
            number="10.3",
        ),
        clause(
            "assignment",
            [
                (
                    "11.1 Each Party may assign its rights and duties under "
                    "this Agreement to any person without asking the other "
                    "Party for consent."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "11.2 The Service Provider may assign its rights under "
                    "this Agreement to a company in the same group."
                ),
            ],
            number="11.2",
            notes="Consent exception to a group company, no notice duty.",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 A notice of ending under this Agreement shall be "
                    "given in writing within 30 days after the event giving "
                    "rise to the ending."
                ),
            ],
            number="12.1",
            heading_line="Clause 12: Notices",
            heading="Notices",
        ),
        clause(
            "survival",
            [
                (
                    "13.1 Clauses 7.1 (Limitation of Liability) and 7.2 "
                    "(Indemnity) shall continue after this Agreement ends. "
                    "Clause 7.1 shall continue without a time limit."
                ),
            ],
            number="13.1",
            heading_line="Clause 13: Survival",
            heading="Survival",
        ),
        clause(
            "other",
            [
                (
                    "13.2 Each Party shall bear its own costs of negotiating "
                    "and signing this Agreement."
                ),
            ],
            number="13.2",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "delivery",
            [
                (
                    "14.1 The Service Provider shall deliver the replacement "
                    "parts to the Customer's site at 8 Tampines Industrial "
                    "Drive, Singapore, for a price of SGD 22,000. Each "
                    "delivery shall be made within 14 days after the order "
                    "date. If delivery is delayed, the Service Provider "
                    "shall notify the Customer within 14 days after the "
                    "delay begins. The Service Provider's liability for late "
                    "delivery shall not exceed SGD 5,000."
                ),
            ],
            number="14.1",
            heading_line="Clause 14: Delivery of Parts",
            heading="Delivery of Parts",
        ),
        clause(
            "term",
            [
                (
                    "14.2 This Agreement shall commence on 1 June 2028 and "
                    "shall continue in force for a period of two years, "
                    "ending on 31 May 2030. If a delay in delivery occurs, "
                    "the Service Provider shall notify the Customer within "
                    "14 days after the delay begins."
                ),
            ],
            number="14.2",
        ),
        clause(
            "data_protection",
            [
                (
                    "15.1 The Service Provider shall process the Customer's "
                    "staff contact details only as instructed by the "
                    "Customer, shall keep them secure, and shall notify the "
                    "Customer within 48 hours after discovering a personal "
                    "data breach."
                ),
            ],
            number="15.1",
            heading_line="Clause 15: Personal Data",
            heading="Personal Data",
        ),
        clause(
            "force_majeure",
            [
                (
                    "16.1 If a flood, fire or government order prevents a "
                    "Party from performing, that Party shall not be liable "
                    "for the delay while the event continues, provided it "
                    "tells the other Party within 5 working days after the "
                    "event begins. If the event lasts more than 60 days, "
                    "either Party may end this Agreement."
                ),
            ],
            number="16.1",
            heading_line="Clause 16: Force Majeure",
            heading="Force Majeure",
        ),
    ],
    "risk_annotations": [
        {
            "category": "auto_renewal",
            "clauses": [1],
            "severity": "high",
            "note": (
                "Automatic extension with a 10-day opt-out window, below "
                "the 30-day threshold (m3b-auto_renewal-02). The span is "
                "worded term-heavy, so the segmenter is expected to label "
                "it term and the auto-renewal rules will miss it "
                "end-to-end (upstream error)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "termination_rights",
            "clauses": [3],
            "severity": "medium",
            "note": (
                "Exit right with no notice-period pattern and no "
                "'immediate' phrase; the clause states that no notice "
                "period shall apply (m3b-termination_rights-02)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [4],
            "severity": "medium",
            "note": (
                "Consequences name only the Customer's payment duty, with "
                "no corresponding duty for the Provider (m3b-"
                "termination_rights-03)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [6],
            "severity": "medium",
            "note": (
                "Late-payment phrase ('fails to pay') with no consequence "
                "pattern: no interest, charge, suspension or termination "
                "(m3b-payment_terms-02)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [7],
            "severity": "low",
            "note": (
                "Cap amount stated (SGD 40,000) but the exclusion is free "
                "text with no recognised category word ('amounts the "
                "Service Provider cannot reasonably foresee') (m3b-"
                "liability_cap-02)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [7, 8],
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
            "clauses": [7, 8, 5],
            "severity": "critical",
            "note": (
                "Uncapped indemnity combined with a cap of SGD 40,000, "
                "below the annual fees of SGD 300,000 in Clause 6.1 (m3b-"
                "liability_cap-04, the critical combination)."
            ),
            "rival": "indemnity_scope",
        },
        {
            "category": "indemnity_scope",
            "clauses": [8],
            "severity": "high",
            "note": (
                "Broad trigger ('any and all losses, howsoever arising') "
                "with no limiting pattern (m3b-indemnity_scope-01)."
            ),
            "rival": "liability_cap",
        },
        {
            "category": "indemnity_scope",
            "clauses": [8, 7],
            "severity": "high",
            "note": (
                "Indemnity with no cap pattern and no cross-reference to a "
                "liability cap clause (m3b-indemnity_scope-02)."
            ),
            "rival": "liability_cap",
        },
        {
            "category": "ip_ownership",
            "clauses": [9],
            "severity": "medium",
            "note": (
                "Ownership of created materials stated with no pattern for "
                "pre-existing material (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [9, 10],
            "severity": "high",
            "note": (
                "Conflicting ownership patterns for the same deliverable: "
                "the Customer owns the reports and the Service Provider "
                "retains ownership of them (m3b-ip_ownership-03)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [13, 14],
            "severity": "high",
            "note": (
                "Jurisdiction clause names the courts of Singapore while "
                "the dispute clause names arbitration in Hong Kong (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [12],
            "severity": "low",
            "note": (
                "Governing law stated with no forum or jurisdiction pattern (m3b-governing_law-02)."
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
                "Consent exception permitting assignment to a group company, "
                "with no stated notice duty to the other party (m3b-"
                "change_of_control-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [4, 17],
            "severity": "high",
            "note": (
                "Ending notice stated as 14 days in Clause 5.2 and as 30 "
                "days in Clause 12.1 for the same duty (m3b-"
                "limitation_period-01)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [17],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 2,
            "category": "auto_renewal",
            "note": (
                "Renewal by agreement only ('may agree in writing'); not "
                "automatic, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 4,
            "category": "change_of_control",
            "note": (
                "Change-of-control exit right inside a termination span; "
                "the span is termination by operative effect, so no "
                "change-of-control candidate arises from it."
            ),
        },
        {
            "clause": 5,
            "category": "payment_terms",
            "note": (
                "Fees with timing (30 days after invoice) and a late-payment "
                "consequence (1% monthly interest), so no payment candidate."
            ),
        },
        {
            "clause": 11,
            "category": "confidentiality_survival",
            "note": (
                "Confidentiality duty with a three-year survival period and "
                "stated exceptions, so no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 18,
            "category": "confidentiality_survival",
            "note": (
                "Survival listing clause: it lists Clauses 7.1 and 7.2 as "
                "surviving; it states no confidentiality duty of its own, "
                "so no confidentiality-survival candidate arises from it."
            ),
        },
        {
            "clause": 19,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 11,
            "category": "ip_ownership",
            "note": (
                "A secrecy duty over equipment designs is confidentiality, "
                "not IP ownership (02 §2.11 exclusion); no IP-ownership "
                "candidate."
            ),
        },
        {
            "clause": 20,
            "category": "payment_terms",
            "note": (
                "Delivery of parts for a price of SGD 22,000 with timing "
                "(14 days after the order date), so no payment candidate."
            ),
        },
        {
            "clause": 20,
            "category": "limitation_period",
            "note": (
                "Delay notice within 14 days, the same period as the delay "
                "notice in Clause 14.2, so the deadlines agree and no "
                "limitation-period candidate arises."
            ),
        },
        {
            "clause": 20,
            "category": "liability_cap",
            "note": (
                "A cap on liability for late delivery (SGD 5,000) sits "
                "inside a delivery-labelled span, so no liability-cap "
                "candidate arises from it (label-first blind spot)."
            ),
        },
        {
            "clause": 21,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after two "
                "years; no early ending by choice."
            ),
        },
        {
            "clause": 21,
            "category": "auto_renewal",
            "note": "Term clause states duration only; no renewal language.",
        },
        {
            "clause": 22,
            "category": "limitation_period",
            "note": (
                "Personal-data breach notification stated as 48 hours, the "
                "same period as the unauthorised-disclosure notification in "
                "Clause 9.1, so the deadlines agree and no "
                "limitation-period candidate arises."
            ),
        },
        {
            "clause": 22,
            "category": "confidentiality_survival",
            "note": (
                "Personal-data handling (breach notification, processing on "
                "instructions) is data_protection, not confidentiality "
                "survival (G-04); no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 8,
            "category": "ip_ownership",
            "note": (
                "An indemnity over third-party claims that the Services "
                "infringe another party's rights is indemnity, not ip "
                "(02 §2.10 exclusion); no IP-ownership candidate arises "
                "from it."
            ),
        },
        {
            "clause": 23,
            "category": "termination_rights",
            "note": (
                "Ending right inside a force majeure span (B-03 / F-10); "
                "the span is force_majeure by operative effect, so no "
                "termination candidate arises from it."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [
        {
            "clause": 1,
            "segmented_label": "term",
            "note": (
                "Gold label is renewal (operative effect: automatic "
                "extension); the heading says 'Term' and the body leads "
                "with duration, so m2c-rules-1 is expected to label it "
                "term and the auto-renewal rules will miss the gold "
                "annotation end-to-end. Verified by running the real "
                "segmenter (probe, 2026-11-20); the generator asserts the "
                "label on the full fixture."
            ),
        }
    ],
    "trailer": [
        "Signed for Woodlands Engineering Pte. Ltd.: ____________________  Date: __________",
        "Signed for Tampines Facilities Pte. Ltd.: ____________________  Date: __________",
    ],
}


# --- T3: supply agreement (DOCX, flowing text, TEST) -----------------------
# Jurong Food Industries Pte. Ltd. (Supplier) / Pasir Ris Retail
# Pte. Ltd. (Customer). Carries the TEST delivery-as-payment
# upstream error (different wording from the DEV one).

SUPPLY_02 = {
    "id": "m3b-supply-02",
    "split": "test",
    "kind": "docx",
    "contract_type": "supply",
    "numbering_scheme": "clause-numbered-period",
    "title": "SUPPLY AGREEMENT",
    "parties": (
        "Between Jurong Food Industries Pte. Ltd. (the Supplier) and "
        "Pasir Ris Retail Pte. Ltd. (the Customer)."
    ),
    "preamble": [
        (
            "This Agreement is made on 3 March 2028 between the Supplier "
            "and the Customer. The Customer has asked the Supplier to "
            "supply fresh produce for its supermarkets, and the Supplier "
            "has agreed to supply that produce on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Produce" means the fresh fruit and vegetables '
                    "listed in Schedule 1. 'Delivery Date' means the date "
                    "stated in Schedule 2 on which the Supplier shall "
                    "deliver the Produce."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "5.1 The Supplier shall deliver the Produce to the "
                    "Customer's distribution centre at 40 Pasir Ris Drive, "
                    "Singapore, on or before each Delivery Date. The price "
                    "for the Produce is SGD 28,000, payable in full on "
                    "delivery by telegraphic transfer to the Supplier's "
                    "account in Singapore."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Delivery and Payment",
            heading="Delivery and Payment",
            secondary="payment",
            notes=(
                "Gold label is delivery by operative effect (the operative "
                "content is delivery of the Produce); the heading joins "
                "delivery and payment and the body states a price and a "
                "payment method, so payment is the rival. The segmenter is "
                "expected to label this span payment."
            ),
        ),
        clause(
            "payment",
            [
                (
                    "6.1 The Customer shall pay the Supplier fees of "
                    "SGD 180,000 per year for the supply of the Produce, in "
                    "monthly instalments of SGD 15,000. Each instalment "
                    "shall be paid within 14 days after the invoice date. "
                    "If an instalment is more than 14 days late, the "
                    "Supplier may charge interest of 1% per month on the "
                    "unpaid amount. The total fees payable in any calendar "
                    "month shall not exceed SGD 20,000."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Payment",
            heading="Payment",
        ),
        clause(
            "payment",
            [
                (
                    "6.2 The Customer shall reimburse the Supplier for "
                    "packaging and transport costs. Such costs shall be "
                    "invoiced in USD and the Customer shall pay each such "
                    "invoice in full. The Supplier may set off any amount it "
                    "owes the Customer against any amount the Customer owes "
                    "it, without limit. The total amount payable for "
                    "packaging and transport in any month shall not exceed "
                    "SGD 5,000."
                ),
            ],
            number="6.2",
            notes=(
                "Costs invoiced in USD while fees are in SGD, with no "
                "conversion pattern; set-off with no stated limit."
            ),
        ),
        clause(
            "liability_cap",
            [
                (
                    "7.1 Neither Party's total liability under this "
                    "Agreement shall exceed SGD 150,000. This cap shall not "
                    "apply to amounts payable for the Produce or to loss "
                    "caused by wilful misconduct. The cap in this Clause 7.1 "
                    "applies to the indemnity in Clause 7.2."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Limitation of Liability",
            heading="Limitation of Liability",
        ),
        clause(
            "indemnity",
            [
                (
                    "7.2 The Supplier shall indemnify the Customer against "
                    "losses arising from a third-party claim that the "
                    "Produce infringes that party's rights, provided the "
                    "Customer tells the Supplier promptly and lets the "
                    "Supplier control the defence. The indemnity in this "
                    "Clause 7.2 is limited to SGD 150,000 under Clause 7.1."
                ),
            ],
            number="7.2",
            notes="Capped indemnity with a cross-reference to the cap clause.",
        ),
        clause(
            "termination",
            [
                (
                    "8.1 The Supplier may end this Agreement at any time by "
                    "giving 30 days' written notice to the Customer. The "
                    "Customer shall have no right to end this Agreement "
                    "under this Clause 8.1."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Termination",
            heading="Termination",
        ),
        clause(
            "termination",
            [
                (
                    "8.2 If either Party fails to carry out a material duty "
                    "under this Agreement, the other Party shall notify the "
                    "Party in breach within 14 days after discovering the "
                    "failure. The other Party may end this Agreement at once "
                    "by giving written notice, and no period for remedy "
                    "shall apply. If the Customer's ownership changes, the "
                    "Supplier may end this Agreement by giving 30 days' "
                    "notice."
                ),
            ],
            number="8.2",
            notes=(
                "Termination for breach with no cure period; "
                "change-of-control exit right inside a termination span."
            ),
        ),
        clause(
            "term",
            [
                (
                    "9.1 This Agreement shall commence on 1 April 2028 and "
                    "shall continue in force for a period of three years, "
                    "ending on 31 March 2031."
                ),
            ],
            number="9.1",
            heading_line="Clause 9: Term",
            heading="Term",
        ),
        clause(
            "renewal",
            [
                (
                    "9.2 At the end of the three-year period, this "
                    "Agreement shall renew automatically for further periods "
                    "of one year each, unless either Party gives 45 days' "
                    "notice before the renewal date that it does not wish to "
                    "renew."
                ),
            ],
            number="9.2",
            notes="Automatic renewal; 45-day opt-out with no written method.",
        ),
        clause(
            "renewal",
            [
                (
                    "9.3 At the end of the three-year period, this "
                    "Agreement shall renew automatically for further periods "
                    "of one year each, unless either Party gives written "
                    "notice that it does not wish to renew."
                ),
            ],
            number="9.3",
            notes="Automatic renewal with no opt-out period stated at all.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "10.1 Each Party shall keep the other Party's pricing "
                    "schedules, packaging designs and supplier lists "
                    "confidential, shall not share them with any person "
                    "outside its own staff who need them for this Agreement, "
                    "and shall return all documents containing them when "
                    "this Agreement ends."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "confidentiality",
            [
                (
                    "10.2 The Supplier shall keep the Customer's customer "
                    "names, email addresses and telephone numbers "
                    "confidential, shall not disclose such information to "
                    "any third party, and shall notify the Customer within "
                    "72 hours after discovering any unauthorised disclosure "
                    "of such information. This duty shall continue for three "
                    "months after this Agreement ends."
                ),
            ],
            number="10.2",
            secondary="data_protection",
            notes=(
                "Primary is confidentiality by operative effect (a secrecy "
                "duty over a customer list); data_protection is the rival "
                "because the list is personal data about individuals "
                "(design §1.5 G-04, boundary B-02)."
            ),
        ),
        clause(
            "ip",
            [
                (
                    "11.1 All packaging designs created under this "
                    "Agreement shall belong to the Customer once paid for. "
                    "The Supplier keeps ownership of its pre-existing "
                    "templates and grants the Customer a licence to use them "
                    "for the Customer's own business. The Supplier may "
                    "assign its pre-existing templates to a company in the "
                    "same group."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "governing_law",
            [
                ("12.1 This Agreement shall be governed by the laws of Singapore."),
            ],
            number="12.1",
            heading_line="Clause 12: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "governing_law",
            [
                (
                    "12.2 The courts of Singapore shall have exclusive "
                    "jurisdiction over any dispute arising from this "
                    "Agreement."
                ),
            ],
            number="12.2",
            heading="Jurisdiction",
            notes="Separate jurisdiction clause; forum is Singapore.",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "12.3 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Hong Kong under the rules of "
                    "the Hong Kong International Arbitration Centre."
                ),
            ],
            number="12.3",
        ),
        clause(
            "assignment",
            [
                (
                    "13.1 If the Customer's ownership changes, the Supplier "
                    "shall be told at once, but the Supplier shall have no "
                    "right to end this Agreement because of the change."
                ),
            ],
            number="13.1",
            heading_line="Clause 13: Assignment",
            heading="Assignment",
            notes="Change of control with no exit right for the other party.",
        ),
        clause(
            "notices",
            [
                (
                    "14.1 Any notice of termination under this Agreement "
                    "shall be given in writing and shall be effective 7 days "
                    "after it is sent."
                ),
            ],
            number="14.1",
            heading_line="Clause 14: Notices",
            heading="Notices",
        ),
        clause(
            "data_protection",
            [
                (
                    "15.1 The Supplier shall process the Customer's staff "
                    "contact details only as instructed by the Customer, "
                    "shall keep them secure, and shall notify the Customer "
                    "within 72 hours after discovering a personal data "
                    "breach."
                ),
            ],
            number="15.1",
            heading_line="Clause 15: Personal Data",
            heading="Personal Data",
        ),
        clause(
            "other",
            [
                (
                    "15.2 Each Party shall bear its own costs of negotiating "
                    "and signing this Agreement."
                ),
            ],
            number="15.2",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "payment",
            [
                (
                    "16.1 The Customer shall reimburse the Supplier for "
                    "reasonable travel expenses incurred for delivery of the "
                    "Produce. Each expense claim shall be paid within 14 "
                    "days after the invoice date. If payment is more than 14 "
                    "days late, the Supplier may charge interest of 1% per "
                    "month on the unpaid amount."
                ),
            ],
            number="16.1",
            heading_line="Clause 16: Expenses",
            heading="Expenses",
        ),
    ],
    "risk_annotations": [
        {
            "category": "payment_terms",
            "clauses": [3],
            "severity": "low",
            "note": ("Set-off with no stated limit or condition pattern (m3b-payment_terms-03)."),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [2, 3],
            "severity": "medium",
            "note": (
                "Fees in SGD and costs in USD with no currency-conversion "
                "pattern in either span (m3b-payment_terms-04)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [6],
            "severity": "high",
            "note": (
                "Only the Supplier may end the Agreement under Clause 8.1; "
                "the Customer has no exit right there (m3b-"
                "termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [7],
            "severity": "medium",
            "note": (
                "Termination for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [9],
            "severity": "low",
            "note": (
                "Automatic renewal with a 45-day opt-out window but no "
                "written-notice method pattern (m3b-auto_renewal-03)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [10],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all (m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [11],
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
            "clauses": [12],
            "severity": "low",
            "note": (
                "Confidentiality duty survives for three months only, below "
                "the one-year threshold (m3b-confidentiality_survival-02); "
                "the customer list is also personal data, so "
                "data_protection is the rival (G-04 / B-02)."
            ),
            "rival": "data_protection",
        },
        {
            "category": "governing_law",
            "clauses": [14],
            "severity": "low",
            "note": (
                "Governing law stated with no forum or jurisdiction pattern (m3b-governing_law-02)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [17],
            "severity": "medium",
            "note": (
                "Change-of-control pattern with no exit-right pattern for "
                "the other party (m3b-change_of_control-02)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [6, 18],
            "severity": "high",
            "note": (
                "Termination notice stated as 30 days in Clause 8.1 and as "
                "7 days in Clause 14.1 for the same duty (m3b-"
                "limitation_period-01)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [18],
            "severity": "low",
            "note": (
                "Notices clause states no address or method pattern (m3b-limitation_period-03)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [15, 16],
            "severity": "high",
            "note": (
                "Governing-law forum (courts of Singapore, Clause 12.2) "
                "differs from the dispute-resolution forum (arbitration in "
                "Hong Kong, Clause 12.3) (m3b-governing_law-03)."
            ),
            "rival": None,
        },
    ],
    "hard_negatives": [
        {
            "clause": 1,
            "category": "payment_terms",
            "note": (
                "Delivery clause mislabelled as payment by the segmenter: "
                "it states a price (SGD 28,000) with no timing pattern, so "
                "the payment rules will fire on it, but gold says no "
                "payment candidate — a deliberate upstream-error false "
                "positive, not a rule error."
            ),
        },
        {
            "clause": 2,
            "category": "liability_cap",
            "note": (
                "A monthly fee cap (SGD 20,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 4,
            "category": "liability_cap",
            "note": (
                "Cap with a stated amount (SGD 150,000), stated carve-outs "
                "and a cross-reference to the indemnity, so no "
                "liability-cap candidate."
            ),
        },
        {
            "clause": 5,
            "category": "indemnity_scope",
            "note": (
                "Indemnity with a stated cap and a cross-reference to the "
                "cap clause, limited to third-party claims with notice and "
                "defence-control conditions, so no indemnity candidate."
            ),
        },
        {
            "clause": 7,
            "category": "change_of_control",
            "note": (
                "Change-of-control exit right inside a termination span; "
                "the span is termination by operative effect, so no "
                "change-of-control candidate arises from it."
            ),
        },
        {
            "clause": 8,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after three "
                "years; no early ending by choice."
            ),
        },
        {
            "clause": 8,
            "category": "auto_renewal",
            "note": "Term clause states duration only; no renewal language.",
        },
        {
            "clause": 13,
            "category": "ip_ownership",
            "note": (
                "Ownership of created work stated together with retained "
                "pre-existing rights and a scoped licence (for the "
                "Customer's own business), so no IP-ownership candidate."
            ),
        },
        {
            "clause": 11,
            "category": "ip_ownership",
            "note": (
                "A secrecy duty over packaging designs is confidentiality, "
                "not IP ownership (02 §2.11 exclusion); no IP-ownership "
                "candidate."
            ),
        },
        {
            "clause": 13,
            "category": "change_of_control",
            "note": (
                "An assignment of pre-existing templates inside an ip span "
                "is ip by operative effect (02 §2.14 exclusion: transfer "
                "of ownership of work product is ip); no change-of-control "
                "candidate arises from it."
            ),
        },
        {
            "clause": 19,
            "category": "limitation_period",
            "note": (
                "Personal-data breach notification stated as 72 hours, the "
                "same period as the unauthorised-disclosure notification in "
                "Clause 10.2, so the deadlines agree and no "
                "limitation-period candidate arises."
            ),
        },
        {
            "clause": 19,
            "category": "confidentiality_survival",
            "note": (
                "Personal-data handling (breach notification, processing on "
                "instructions) is data_protection, not confidentiality "
                "survival (G-04); no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 20,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 3,
            "category": "liability_cap",
            "note": (
                "A monthly expenses cap (SGD 5,000) is a payment cap, not "
                "a liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 21,
            "category": "payment_terms",
            "note": (
                "Expense reimbursement with timing (14 days after invoice) "
                "and a late-payment consequence (1% monthly interest), so "
                "no payment candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [
        {
            "clause": 1,
            "segmented_label": "payment",
            "note": (
                "Gold label is delivery (operative effect: delivery of the "
                "Produce); the heading joins 'Delivery and Charges' and "
                "the body states a price and a payment method, so "
                "m2c-rules-1 is expected to label it payment and the "
                "payment rules will fire on delivery text (false positive "
                "via upstream error). Verified by running the real "
                "segmenter (probe, 2026-11-20); the generator asserts the "
                "label on the full fixture."
            ),
        }
    ],
    "trailer": [
        "Signed for Jurong Food Industries Pte. Ltd.: ____________________  Date: __________",
        "Signed for Pasir Ris Retail Pte. Ltd.: ____________________  Date: __________",
    ],
}


# --- T4: SaaS subscription (PDF, "Clause N." headings, TEST) --------------
# Serangoon Systems Pte. Ltd. (Provider) / Bishan Health Pte. Ltd.
# (Customer).

SAAS_02 = {
    "id": "m3b-saas-02",
    "split": "test",
    "kind": "pdf",
    "contract_type": "saas",
    "numbering_scheme": "clause-numbered-period",
    "title": "SOFTWARE SUBSCRIPTION AGREEMENT",
    "parties": (
        "Between Serangoon Systems Pte. Ltd. (the Provider) and Bishan "
        "Health Pte. Ltd. (the Customer)."
    ),
    "preamble": [
        (
            "This Agreement is made on 12 April 2028 between the Provider "
            "and the Customer. The Customer has asked the Provider to "
            "supply access to its patient scheduling software, and the "
            "Provider has agreed to supply that access on the terms set "
            "out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Software" means the Provider\'s patient '
                    "scheduling software as described in Schedule 1. "
                    "'Subscription Period' means each period of 12 months "
                    "for which the Customer has paid the subscription fee."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Provider shall make the Software available to "
                    "the Customer by remote access from 1 May 2028, and "
                    "shall keep the Software available for at least 99.5% of "
                    "each calendar month. The Provider shall give the "
                    "Customer access credentials for up to 60 users."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Availability",
            heading="Availability",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Customer shall pay the Provider a subscription "
                    "fee of SGD 12,000 per month. The fee shall be paid "
                    "within 14 days after the invoice date. If payment is "
                    "more than 14 days late, the Provider may charge "
                    "interest of 1% per month on the unpaid amount. The "
                    "total fees payable in any calendar month shall not "
                    "exceed SGD 15,000."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Subscription Fees",
            heading="Subscription Fees",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 The Customer shall pay an implementation fee of "
                    "USD 18,000 for set-up and data migration. The fee shall "
                    "be paid by bank transfer to the Provider's account in "
                    "Singapore. The total implementation fees payable under "
                    "this Agreement shall not exceed USD 25,000."
                ),
            ],
            number="3.2",
            notes="Implementation fee in USD, no timing pattern.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.1 The Provider's total liability under this "
                    "Agreement shall not exceed SGD 60,000, except for "
                    "amounts the Provider cannot reasonably foresee."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Limitation of Liability",
            heading="Limitation of Liability",
            span_page_break=True,
        ),
        clause(
            "indemnity",
            [
                (
                    "5.1 The Provider shall indemnify the Customer against "
                    "any and all losses, costs and legal fees, howsoever "
                    "arising, arising from any claim that the Software "
                    "infringes any person's intellectual property rights."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Indemnity",
            heading="Indemnity",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.2 The Customer shall indemnify the Provider against "
                    "losses arising from a third-party claim that the "
                    "Customer's use of the Software infringes that party's "
                    "rights, provided the Provider tells the Customer "
                    "promptly and lets the Customer control the defence. The "
                    "indemnity in this Clause 5.2 is limited to SGD 60,000 "
                    "under Clause 4.1."
                ),
            ],
            number="5.2",
            notes="Capped indemnity with a cross-reference to the cap clause.",
        ),
        clause(
            "termination",
            [
                (
                    "6.1 If either Party fails to carry out a material duty "
                    "under this Agreement, the other Party shall notify the "
                    "Party in breach within 14 days after discovering the "
                    "failure. The other Party may end this Agreement at once "
                    "by giving written notice, and no period for remedy "
                    "shall apply."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Termination",
            heading="Termination",
        ),
        clause(
            "termination",
            [
                (
                    "6.2 The Provider may end this Agreement at any time by "
                    "giving 30 days' written notice to the Customer. The "
                    "Customer shall have no right to end this Agreement "
                    "under this Clause 6.2. If the Customer's ownership "
                    "changes, the Provider may end this Agreement by giving "
                    "30 days' notice."
                ),
            ],
            number="6.2",
            notes=(
                "One-sided convenience exit; also carries a "
                "change-of-control exit right inside a termination span."
            ),
        ),
        clause(
            "term",
            [
                (
                    "7.1 This Agreement shall commence on 1 May 2028 and "
                    "shall continue in force for a period of two years, "
                    "ending on 30 April 2030."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Term",
            heading="Term",
        ),
        clause(
            "renewal",
            [
                (
                    "7.2 At the end of each Subscription Period, this "
                    "Agreement shall renew automatically for a further "
                    "Subscription Period, unless either Party gives 45 days' "
                    "notice before the renewal date that it does not wish to "
                    "renew."
                ),
            ],
            number="7.2",
            notes="Automatic renewal; 45-day opt-out with no written method.",
        ),
        clause(
            "renewal",
            [
                (
                    "7.3 At the end of each Subscription Period, this "
                    "Agreement shall renew automatically for a further "
                    "Subscription Period, unless either Party gives written "
                    "notice that it does not wish to renew."
                ),
            ],
            number="7.3",
            notes="Automatic renewal with no opt-out period stated at all.",
        ),
        clause(
            "renewal",
            [
                (
                    "7.4 The Parties may agree in writing to extend this "
                    "Agreement for a further Subscription Period on such "
                    "terms as they shall agree at the time. No extension "
                    "shall take effect unless both Parties have signed a "
                    "written extension."
                ),
            ],
            number="7.4",
            notes="Renewal by agreement only; not automatic.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "8.1 Each Party shall keep the other Party's pricing "
                    "schedules and system designs confidential, shall not "
                    "share them with any person outside its own staff who "
                    "need them for this Agreement, and shall notify the "
                    "other Party within 48 hours after discovering any "
                    "unauthorised disclosure of such information. This duty "
                    "shall continue for two years after this Agreement ends."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Confidentiality",
            heading="Confidentiality",
            notes="Two-year survival stated; no exceptions pattern.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "8.2 The Provider shall keep the Customer's patient "
                    "names, email addresses and telephone numbers "
                    "confidential, shall not disclose such information to "
                    "any third party, and shall continue to do so for nine "
                    "months after this Agreement ends."
                ),
            ],
            number="8.2",
            secondary="data_protection",
            notes=(
                "Primary is confidentiality by operative effect (a secrecy "
                "duty over a patient list); data_protection is the rival "
                "because the list is personal data about individuals "
                "(design §1.5 G-04, boundary B-02)."
            ),
        ),
        clause(
            "ip",
            [
                (
                    "9.1 All reports and scheduling plans created by the "
                    "Provider for the Customer under this Agreement shall "
                    "belong to the Customer as soon as they are created."
                ),
            ],
            number="9.1",
            heading_line="Clause 9: Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "ip",
            [
                (
                    "9.2 The Provider grants the Customer a licence to use "
                    "the scheduling reports produced under this Agreement."
                ),
            ],
            number="9.2",
            notes="Licence grant with no scope pattern.",
        ),
        clause(
            "governing_law",
            [
                ("10.1 This Agreement shall be governed by the laws of Singapore."),
            ],
            number="10.1",
            heading_line="Clause 10: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "governing_law",
            [
                (
                    "10.2 The courts of Singapore shall have exclusive "
                    "jurisdiction over any dispute arising from this "
                    "Agreement."
                ),
            ],
            number="10.2",
            heading="Jurisdiction",
            notes="Separate jurisdiction clause; forum is Singapore.",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "10.3 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Hong Kong under the rules of "
                    "the Hong Kong International Arbitration Centre."
                ),
            ],
            number="10.3",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "10.4 Any dispute about subscription fees shall be "
                    "decided by the courts of Singapore."
                ),
            ],
            number="10.4",
            notes="Fee disputes go to the courts of Singapore (matching forum).",
        ),
        clause(
            "assignment",
            [
                (
                    "11.1 Each Party may assign its rights and duties under "
                    "this Agreement to any person without asking the other "
                    "Party for consent."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "11.2 The Provider may assign its rights under this "
                    "Agreement to a company in the same group, provided it "
                    "tells the Customer at least 30 days before the "
                    "assignment takes effect."
                ),
            ],
            number="11.2",
            notes="Consent exception to a group company WITH a notice duty.",
        ),
        clause(
            "notices",
            [
                (
                    "12.1 Any notice of breach under this Agreement shall "
                    "be given in writing within 30 days after the breach is "
                    "discovered. Notices shall be sent to the address stated "
                    "in Schedule 2, by post or email. A notice sent by email "
                    "shall be treated as received on the next working day "
                    "after sending."
                ),
            ],
            number="12.1",
            heading_line="Clause 12: Notices",
            heading="Notices",
        ),
        clause(
            "data_protection",
            [
                (
                    "13.1 The Provider shall process the Customer's staff "
                    "contact details only as instructed by the Customer, "
                    "shall keep them secure, and shall notify the Customer "
                    "within 48 hours after discovering a personal data "
                    "breach."
                ),
            ],
            number="13.1",
            heading_line="Clause 13: Personal Data",
            heading="Personal Data",
        ),
        clause(
            "survival",
            [
                (
                    "14.1 Clauses 4.1 (Limitation of Liability), 5.1 "
                    "(Indemnity) and 10.1 (Governing Law) shall continue "
                    "after this Agreement ends. Clause 4.1 shall continue "
                    "without a time limit."
                ),
            ],
            number="14.1",
            heading_line="Clause 14: Survival",
            heading="Survival",
        ),
        clause(
            "other",
            [
                (
                    "14.2 Each Party shall bear its own costs of negotiating "
                    "and signing this Agreement."
                ),
            ],
            number="14.2",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "payment",
            [
                (
                    "15.1 The Provider shall reimburse the Customer for "
                    "reasonable travel expenses incurred for on-site support. "
                    "Each expense claim shall be paid within 14 days after "
                    "the invoice date. If payment is more than 14 days late, "
                    "the Customer may charge interest of 1% per month on the "
                    "unpaid amount."
                ),
            ],
            number="15.1",
            heading_line="Clause 15: Expenses",
            heading="Expenses",
        ),
        clause(
            "other",
            [
                (
                    "16.1 Each Party shall act in good faith towards the "
                    "other, shall cooperate to give effect to the purpose of "
                    "this Agreement, and shall take such further steps as "
                    "are reasonably needed from time to time."
                ),
            ],
            number="16.1",
            heading_line="Clause 16: Good Faith",
            heading="Good Faith",
            ambiguous=True,
        ),
    ],
    "risk_annotations": [
        {
            "category": "payment_terms",
            "clauses": [3],
            "severity": "medium",
            "note": (
                "Implementation fee of USD 18,000 stated with no timing "
                "pattern (m3b-payment_terms-01)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [2, 3],
            "severity": "medium",
            "note": (
                "Subscription fees in SGD and the implementation fee in USD "
                "with no currency-conversion pattern in either span (m3b-"
                "payment_terms-04)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [4],
            "severity": "low",
            "note": (
                "Cap amount stated (SGD 60,000) but the exclusion is free "
                "text with no recognised category word ('amounts the "
                "Provider cannot reasonably foresee') (m3b-"
                "liability_cap-02)."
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
                "Uncapped indemnity combined with a cap of SGD 60,000, "
                "below the annual subscription fees of SGD 144,000 in "
                "Clause 3.1 (m3b-liability_cap-04, the critical "
                "combination)."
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
            "category": "termination_rights",
            "clauses": [7],
            "severity": "medium",
            "note": (
                "Termination for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [8],
            "severity": "high",
            "note": (
                "Only the Provider may end the Agreement under Clause 6.2; "
                "the Customer has no exit right there (m3b-"
                "termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [10],
            "severity": "low",
            "note": (
                "Automatic renewal with a 45-day opt-out window but no "
                "written-notice method pattern (m3b-auto_renewal-03)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [11],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all (m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [13],
            "severity": "low",
            "note": (
                "Confidentiality clause states a two-year survival period "
                "but no exceptions pattern (m3b-"
                "confidentiality_survival-03)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [14],
            "severity": "low",
            "note": (
                "Confidentiality duty survives for nine months only, below "
                "the one-year threshold (m3b-confidentiality_survival-02); "
                "the patient list is also personal data, so "
                "data_protection is the rival (G-04 / B-02)."
            ),
            "rival": "data_protection",
        },
        {
            "category": "ip_ownership",
            "clauses": [15],
            "severity": "medium",
            "note": (
                "Ownership of created materials stated with no pattern for "
                "pre-existing material (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [16],
            "severity": "medium",
            "note": (
                "Licence grant with no scope pattern: no stated purpose, "
                "duration, or limitation phrase (m3b-ip_ownership-02)."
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
            "category": "governing_law",
            "clauses": [18, 19],
            "severity": "high",
            "note": (
                "Jurisdiction clause names the courts of Singapore while "
                "the dispute clause names arbitration in Hong Kong (m3b-"
                "governing_law-03)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [21],
            "severity": "high",
            "note": (
                "Assignment with no restriction pattern and no "
                "change-of-control pattern (m3b-change_of_control-01)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [7, 23],
            "severity": "high",
            "note": (
                "Breach notice stated as 14 days in Clause 6.1 and as 30 "
                "days in Clause 12.1 for the same duty (m3b-"
                "limitation_period-01)."
            ),
            "rival": "termination_rights",
        },
    ],
    "hard_negatives": [
        {
            "clause": 6,
            "category": "indemnity_scope",
            "note": (
                "Indemnity with a stated cap and a cross-reference to the "
                "cap clause, limited to third-party claims with notice and "
                "defence-control conditions, so no indemnity candidate."
            ),
        },
        {
            "clause": 8,
            "category": "change_of_control",
            "note": (
                "Change-of-control exit right inside a termination span; "
                "the span is termination by operative effect, so no "
                "change-of-control candidate arises from it."
            ),
        },
        {
            "clause": 9,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after two "
                "years; no early ending by choice."
            ),
        },
        {
            "clause": 9,
            "category": "auto_renewal",
            "note": "Term clause states duration only; no renewal language.",
        },
        {
            "clause": 12,
            "category": "auto_renewal",
            "note": (
                "Renewal by agreement only ('may agree in writing'); not "
                "automatic, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 13,
            "category": "ip_ownership",
            "note": (
                "A secrecy duty over system designs is confidentiality, not "
                "IP ownership (02 §2.11 exclusion); no IP-ownership "
                "candidate."
            ),
        },
        {
            "clause": 20,
            "category": "governing_law",
            "note": (
                "Fee disputes go to the courts of Singapore, the same forum "
                "the jurisdiction clause names, so no governing-law "
                "candidate arises from this clause."
            ),
        },
        {
            "clause": 22,
            "category": "change_of_control",
            "note": (
                "Consent exception to a group company WITH a 30-day notice "
                "duty to the other party, so no change-of-control candidate."
            ),
        },
        {
            "clause": 24,
            "category": "limitation_period",
            "note": (
                "Personal-data breach notification stated as 48 hours, the "
                "same period as the unauthorised-disclosure notification in "
                "Clause 8.1, so the deadlines agree and no "
                "limitation-period candidate arises."
            ),
        },
        {
            "clause": 24,
            "category": "confidentiality_survival",
            "note": (
                "Personal-data handling (breach notification, processing on "
                "instructions) is data_protection, not confidentiality "
                "survival (G-04); no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 25,
            "category": "confidentiality_survival",
            "note": (
                "Survival listing clause: it lists Clauses 4.1, 5.1 and "
                "10.1 as surviving; it states no confidentiality duty of "
                "its own, so no confidentiality-survival candidate arises "
                "from it."
            ),
        },
        {
            "clause": 25,
            "category": "governing_law",
            "note": (
                "A survival listing that names the governing-law clause is "
                "a listing, not a governing-law provision; no "
                "governing-law candidate arises from it."
            ),
        },
        {
            "clause": 26,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 3,
            "category": "liability_cap",
            "note": (
                "A total implementation-fee cap (USD 25,000) is a payment "
                "cap, not a liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 27,
            "category": "payment_terms",
            "note": (
                "Expense reimbursement with timing (14 days after invoice) "
                "and a late-payment consequence (1% monthly interest), so "
                "no payment candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Serangoon Systems Pte. Ltd.: ____________________  Date: __________",
        "Signed for Bishan Health Pte. Ltd.: ____________________  Date: __________",
    ],
}


# --- T5: franchise agreement (DOCX, flowing text, TEST) --------------------
# Tiong Bahru Retail Pte. Ltd. (Franchisor) / Yishun Foods Pte. Ltd.
# (Franchisee).

FRANCHISE_02 = {
    "id": "m3b-franchise-02",
    "split": "test",
    "kind": "docx",
    "contract_type": "franchise",
    "numbering_scheme": "clause-numbered-period",
    "title": "FRANCHISE AGREEMENT",
    "parties": (
        "Between Tiong Bahru Retail Pte. Ltd. (the Franchisor) and Yishun "
        "Foods Pte. Ltd. (the Franchisee)."
    ),
    "preamble": [
        (
            "This Agreement is made on 22 April 2028 between the Franchisor "
            "and the Franchisee. The Franchisor has agreed to grant the "
            "Franchisee a franchise to operate a food outlet under the "
            "Franchisor's brand, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Franchise" means the right to operate a food '
                    "outlet under the Franchisor's brand at 8 Yishun Avenue, "
                    'Singapore. "Brand Materials" means the signs, packaging '
                    "and advertising material supplied by the Franchisor for "
                    "the outlet."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Franchisor shall supply the Brand Materials "
                    "and the operations manual to the Franchisee before the "
                    "outlet opens on 1 July 2028, and shall train the "
                    "Franchisee's staff for two weeks before opening. The "
                    "price for additional Brand Materials is SGD 500 per "
                    "carton, payable within 14 days after the invoice date."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Grant and Opening",
            heading="Grant and Opening",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Franchisee shall pay the Franchisor a royalty "
                    "of 6% of gross sales each month. The royalty shall be "
                    "paid within 14 days after the end of each month. If "
                    "payment is more than 14 days late, the Franchisor may "
                    "charge interest of 1% per month on the unpaid amount. "
                    "The royalty payable in any month shall not exceed "
                    "SGD 18,000."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Royalties",
            heading="Royalties",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 The Franchisee shall pay an advertising levy of "
                    "USD 3,000 per quarter into the Franchisor's advertising "
                    "fund. The levy shall be paid by bank transfer to the "
                    "Franchisor's account in Singapore."
                ),
            ],
            number="3.2",
            notes="Advertising levy in USD, no timing pattern.",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.1 The Franchisor's total liability under this "
                    "Agreement shall not exceed two times the fees paid by "
                    "the Franchisee in the 12 months before the claim, "
                    "except for loss the Franchisor cannot foresee."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Limitation of Liability",
            heading="Limitation of Liability",
        ),
        clause(
            "indemnity",
            [
                (
                    "4.2 The Franchisee shall indemnify the Franchisor "
                    "against any and all losses, costs and legal fees, "
                    "howsoever arising, arising from any claim that the "
                    "Franchisee's operation of the outlet causes injury or "
                    "damage to any person."
                ),
            ],
            number="4.2",
        ),
        clause(
            "termination",
            [
                (
                    "5.1 If either Party fails to carry out a material duty "
                    "under this Agreement, the other Party shall notify the "
                    "Party in breach within 14 days after discovering the "
                    "failure. The other Party may end this Agreement at once "
                    "by giving written notice, and no period for remedy "
                    "shall apply. If the Franchisee's ownership changes, the "
                    "Franchisor may end this Agreement by giving 30 days' "
                    "notice."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Termination",
            heading="Termination",
            notes=(
                "Termination for breach with no cure period; "
                "change-of-control exit right inside a termination span."
            ),
        ),
        clause(
            "termination",
            [
                (
                    "5.2 Either Party may end this Agreement at any time by "
                    "giving the other Party 90 days' written notice. If the "
                    "Franchisor ends this Agreement under this Clause 5.2, "
                    "it shall pay for all Brand Materials already supplied."
                ),
            ],
            number="5.2",
        ),
        clause(
            "term",
            [
                (
                    "6.1 This Agreement shall commence on 1 July 2028 and "
                    "shall continue in force for a period of five years, "
                    "ending on 30 June 2033."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Term and Renewal",
            heading="Term and Renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "6.2 At the end of the five-year period, this Agreement "
                    "shall renew automatically for further periods of five "
                    "years each, unless either Party gives 45 days' notice "
                    "before the renewal date that it does not wish to renew."
                ),
            ],
            number="6.2",
            notes="Automatic renewal; 45-day opt-out with no written method.",
        ),
        clause(
            "renewal",
            [
                (
                    "6.3 At the end of the five-year period, this Agreement "
                    "shall renew automatically for further periods of five "
                    "years each, unless either Party gives written notice "
                    "that it does not wish to renew."
                ),
            ],
            number="6.3",
            notes="Automatic renewal with no opt-out period stated at all.",
        ),
        clause(
            "renewal",
            [
                (
                    "6.4 The Parties may agree in writing to extend this "
                    "Agreement for a further period on such terms as they "
                    "shall agree at the time. No extension shall take effect "
                    "unless both Parties have signed a written extension."
                ),
            ],
            number="6.4",
            notes="Renewal by agreement only; not automatic.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.1 Each Party shall keep the other Party's pricing "
                    "schedules and store designs confidential, shall not "
                    "share them with any person outside its own staff who "
                    "need them for this Agreement, and shall return all "
                    "documents containing them when this Agreement ends."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.2 The Franchisor shall keep the Franchisee's customer "
                    "names, email addresses and telephone numbers "
                    "confidential, shall not disclose such information to "
                    "any third party, and shall notify the Franchisee within "
                    "72 hours after discovering any unauthorised disclosure "
                    "of such information. This duty shall continue for six "
                    "months after this Agreement ends."
                ),
            ],
            number="7.2",
            secondary="data_protection",
            notes=(
                "Primary is confidentiality by operative effect (a secrecy "
                "duty over a customer list); data_protection is the rival "
                "because the list is personal data about individuals "
                "(design §1.5 G-04, boundary B-02)."
            ),
        ),
        clause(
            "ip",
            [
                (
                    "8.1 All advertising material created by the Franchisee "
                    "for the outlet shall belong to the Franchisor as soon "
                    "as it is created."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "ip",
            [
                (
                    "8.2 The Franchisor grants the Franchisee a licence to "
                    "use the Brand Materials for the outlet."
                ),
            ],
            number="8.2",
            notes="Licence grant with no scope pattern.",
        ),
        clause(
            "governing_law",
            [
                ("9.1 This Agreement shall be governed by the laws of Singapore."),
            ],
            number="9.1",
            heading_line="Clause 9: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "governing_law",
            [
                (
                    "9.2 The courts of Singapore shall have exclusive "
                    "jurisdiction over any dispute arising from this "
                    "Agreement."
                ),
            ],
            number="9.2",
            heading="Jurisdiction",
            notes="Separate jurisdiction clause; forum is Singapore.",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.3 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Singapore under the rules of "
                    "the Singapore International Arbitration Centre."
                ),
            ],
            number="9.3",
        ),
        clause(
            "dispute_resolution",
            [
                ("9.4 Any dispute about royalties shall be decided by the courts of Singapore."),
            ],
            number="9.4",
            notes="Royalty disputes go to the courts of Singapore (matching forum).",
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 If the Franchisee's ownership changes, the "
                    "Franchisor shall be told at once, but the Franchisor "
                    "shall have no right to end this Agreement because of "
                    "the change."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "10.2 The Franchisee may assign its rights under this "
                    "Agreement to a company in the same group."
                ),
            ],
            number="10.2",
            notes="Consent exception to a group company, no notice duty.",
        ),
        clause(
            "notices",
            [
                (
                    "11.1 A notice of breach under this Agreement shall be "
                    "given in writing within 14 days after the breach is "
                    "discovered. Notices shall be sent to the address stated "
                    "in Schedule 2, by post or email. A notice sent by email "
                    "shall be treated as received on the next working day "
                    "after sending."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Notices",
            heading="Notices",
        ),
        clause(
            "data_protection",
            [
                (
                    "12.1 The Franchisor shall process the Franchisee's staff "
                    "contact details only as instructed by the Franchisee, "
                    "shall keep them secure, and shall notify the Franchisee "
                    "within 48 hours after discovering a personal data "
                    "breach."
                ),
            ],
            number="12.1",
            heading_line="Clause 12: Personal Data",
            heading="Personal Data",
        ),
        clause(
            "warranties",
            [
                (
                    "13.1 The Franchisor warrants that the Brand Materials "
                    "do not infringe any person's rights. If the Brand "
                    "Materials fail, the Franchisor's liability shall not "
                    "exceed SGD 10,000."
                ),
            ],
            number="13.1",
            heading_line="Clause 13: Warranties",
            heading="Warranties",
            secondary="liability_cap",
            notes=(
                "Blended span (B-01): a warranty promise plus a cap "
                "sentence. Primary is warranties by operative effect (the "
                "span's job is the promise); liability_cap is the rival."
            ),
        ),
        clause(
            "survival",
            [
                (
                    "14.1 Clauses 4.1 (Limitation of Liability), 4.2 "
                    "(Indemnity) and 9.1 (Governing Law) shall continue "
                    "after this Agreement ends. Clause 4.1 shall continue "
                    "without a time limit."
                ),
            ],
            number="14.1",
            heading_line="Clause 14: Survival",
            heading="Survival",
        ),
        clause(
            "other",
            [
                (
                    "14.2 Each Party shall bear its own costs of negotiating "
                    "and signing this Agreement."
                ),
            ],
            number="14.2",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
        clause(
            "payment",
            [
                (
                    "15.1 The Franchisee shall reimburse the Franchisor for "
                    "reasonable travel expenses incurred for store visits. "
                    "Each expense claim shall be paid within 14 days after "
                    "the invoice date. If payment is more than 14 days late, "
                    "the Franchisor may charge interest of 1% per month on "
                    "the unpaid amount."
                ),
            ],
            number="15.1",
            heading_line="Clause 15: Expenses",
            heading="Expenses",
        ),
    ],
    "risk_annotations": [
        {
            "category": "payment_terms",
            "clauses": [3],
            "severity": "medium",
            "note": (
                "Advertising levy of USD 3,000 per quarter stated with no "
                "timing pattern (m3b-payment_terms-01)."
            ),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [2, 3],
            "severity": "medium",
            "note": (
                "Royalties in SGD and the advertising levy in USD with no "
                "currency-conversion pattern in either span (m3b-"
                "payment_terms-04)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [4],
            "severity": "low",
            "note": (
                "Cap amount stated (two times fees) but the exclusion is "
                "free text with no recognised category word ('loss the "
                "Franchisor cannot foresee') (m3b-liability_cap-02)."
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
            "category": "termination_rights",
            "clauses": [6],
            "severity": "medium",
            "note": (
                "Termination for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [9],
            "severity": "low",
            "note": (
                "Automatic renewal with a 45-day opt-out window but no "
                "written-notice method pattern (m3b-auto_renewal-03)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [10],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all (m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [12],
            "severity": "medium",
            "note": (
                "Confidentiality clause states no survival or duration "
                "pattern and no survival clause lists it (Clause 14.1 lists "
                "only Clauses 4.1, 4.2 and 9.1) (m3b-"
                "confidentiality_survival-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [13],
            "severity": "low",
            "note": (
                "Confidentiality duty survives for six months only, below "
                "the one-year threshold (m3b-confidentiality_survival-02); "
                "the customer list is also personal data, so "
                "data_protection is the rival (G-04 / B-02)."
            ),
            "rival": "data_protection",
        },
        {
            "category": "ip_ownership",
            "clauses": [14],
            "severity": "medium",
            "note": (
                "Ownership of created materials stated with no pattern for "
                "pre-existing material (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [15],
            "severity": "medium",
            "note": (
                "Licence grant with no scope pattern: no stated purpose, "
                "duration, or limitation phrase (m3b-ip_ownership-02)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [16],
            "severity": "low",
            "note": (
                "Governing law stated with no forum or jurisdiction pattern (m3b-governing_law-02)."
            ),
            "rival": None,
        },
        {
            "category": "change_of_control",
            "clauses": [20],
            "severity": "medium",
            "note": (
                "Change-of-control pattern with no exit-right pattern for "
                "the other party (m3b-change_of_control-02)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "change_of_control",
            "clauses": [21],
            "severity": "low",
            "note": (
                "Consent exception permitting assignment to a group company, "
                "with no stated notice duty to the other party (m3b-"
                "change_of_control-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [13, 23],
            "severity": "high",
            "note": (
                "Unauthorised-disclosure notification stated as 72 hours in "
                "Clause 7.2 and as 48 hours in Clause 12.1 for the same "
                "duty (m3b-limitation_period-01)."
            ),
            "rival": "confidentiality_survival",
        },
    ],
    "hard_negatives": [
        {
            "clause": 1,
            "category": "payment_terms",
            "note": (
                "Delivery clause stating a price with timing (14 days after "
                "invoice), so no payment candidate arises from the price."
            ),
        },
        {
            "clause": 2,
            "category": "liability_cap",
            "note": (
                "A monthly royalty cap (SGD 18,000) is a payment cap, not a "
                "liability cap, so no liability-cap candidate."
            ),
        },
        {
            "clause": 6,
            "category": "change_of_control",
            "note": (
                "Change-of-control exit right inside a termination span; "
                "the span is termination by operative effect, so no "
                "change-of-control candidate arises from it."
            ),
        },
        {
            "clause": 6,
            "category": "limitation_period",
            "note": (
                "Breach notice stated as 14 days, the same period as the "
                "breach-notice rule in Clause 11.1, so the deadlines agree "
                "and no limitation-period candidate arises."
            ),
        },
        {
            "clause": 7,
            "category": "termination_rights",
            "note": (
                "Termination clause naming both parties' exit rights, with "
                "90 days' notice and payment for materials supplied, so no "
                "termination candidate."
            ),
        },
        {
            "clause": 7,
            "category": "limitation_period",
            "note": (
                "Termination notice of 90 days with a deemed-received rule "
                "of the next working day, so the notice takes effect well "
                "before its deadline and no limitation-period candidate "
                "arises."
            ),
        },
        {
            "clause": 8,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after five "
                "years; no early ending by choice."
            ),
        },
        {
            "clause": 8,
            "category": "auto_renewal",
            "note": "Term clause states duration only; no renewal language.",
        },
        {
            "clause": 11,
            "category": "auto_renewal",
            "note": (
                "Renewal by agreement only ('may agree in writing'); not "
                "automatic, so no auto-renewal candidate."
            ),
        },
        {
            "clause": 12,
            "category": "ip_ownership",
            "note": (
                "A secrecy duty over store designs is confidentiality, not "
                "IP ownership (02 §2.11 exclusion); no IP-ownership "
                "candidate."
            ),
        },
        {
            "clause": 17,
            "category": "governing_law",
            "note": (
                "Jurisdiction clause names the courts of Singapore and the "
                "dispute clause names arbitration in Singapore, so the "
                "forums agree and no governing-law candidate arises."
            ),
        },
        {
            "clause": 18,
            "category": "governing_law",
            "note": (
                "Dispute clause names arbitration in Singapore, the same "
                "forum the jurisdiction clause names, so no governing-law "
                "candidate arises from this clause."
            ),
        },
        {
            "clause": 19,
            "category": "governing_law",
            "note": (
                "Royalty disputes go to the courts of Singapore, the same "
                "forum the jurisdiction clause names, so no governing-law "
                "candidate arises from this clause."
            ),
        },
        {
            "clause": 22,
            "category": "limitation_period",
            "note": (
                "Notices clause with an address, permitted methods and a "
                "deemed-received rule, so no limitation-period candidate."
            ),
        },
        {
            "clause": 23,
            "category": "confidentiality_survival",
            "note": (
                "Personal-data handling (breach notification, processing on "
                "instructions) is data_protection, not confidentiality "
                "survival (G-04); no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 24,
            "category": "indemnity_scope",
            "note": (
                "A promise that work does not infringe is warranties, not "
                "indemnity (02 §2.11 exclusion); no indemnity candidate "
                "arises from the promise."
            ),
        },
        {
            "clause": 24,
            "category": "ip_ownership",
            "note": (
                "A promise that work does not infringe is warranties, not "
                "ip (02 §2.11 exclusion); no IP-ownership candidate arises "
                "from the promise."
            ),
        },
        {
            "clause": 24,
            "category": "liability_cap",
            "note": (
                "Blended span (B-01): the cap sentence sits inside a "
                "warranties-labelled span, so no liability-cap candidate "
                "arises from it (label-first blind spot)."
            ),
        },
        {
            "clause": 25,
            "category": "confidentiality_survival",
            "note": (
                "Survival listing clause: it lists Clauses 4.1, 4.2 and 9.1 "
                "as surviving; it states no confidentiality duty of its "
                "own, so no confidentiality-survival candidate arises from "
                "it."
            ),
        },
        {
            "clause": 25,
            "category": "governing_law",
            "note": (
                "A survival listing that names the governing-law clause is "
                "a listing, not a governing-law provision; no "
                "governing-law candidate arises from it."
            ),
        },
        {
            "clause": 26,
            "category": "indemnity_scope",
            "note": (
                "Each party bears its own costs (02 §2.10 counterexample); "
                "no party covers the other's loss, so no indemnity "
                "candidate."
            ),
        },
        {
            "clause": 27,
            "category": "payment_terms",
            "note": (
                "Expense reimbursement with timing (14 days after invoice) "
                "and a late-payment consequence (1% monthly interest), so "
                "no payment candidate."
            ),
        },
    ],
    "coverage_gaps": [],
    "upstream_errors": [],
    "trailer": [
        "Signed for Tiong Bahru Retail Pte. Ltd.: ____________________  Date: __________",
        "Signed for Yishun Foods Pte. Ltd.: ____________________  Date: __________",
    ],
}


# --- T6: distribution agreement (PDF, "Clause N." headings, TEST) ---------
# Changi Marine Pte. Ltd. (Supplier) / Tuas Offshore Pte. Ltd.
# (Distributor).

DISTRIBUTION_02 = {
    "id": "m3b-distribution-02",
    "split": "test",
    "kind": "pdf",
    "contract_type": "distribution",
    "numbering_scheme": "clause-numbered-period",
    "title": "DISTRIBUTION AGREEMENT",
    "parties": (
        "Between Changi Marine Pte. Ltd. (the Supplier) and Tuas Offshore "
        "Pte. Ltd. (the Distributor)."
    ),
    "preamble": [
        (
            "This Agreement is made on 30 April 2028 between the Supplier "
            "and the Distributor. The Supplier has agreed to appoint the "
            "Distributor as its distributor for marine equipment in "
            "Singapore, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Products" means the marine equipment listed in '
                    "Schedule 1. 'Territory' means Singapore."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Supplier shall deliver the Products to the "
                    "Distributor's warehouse at 12 Tuas South Boulevard, "
                    "Singapore, in the quantities and at the prices stated in "
                    "the table below. If delivery of any Products is delayed, "
                    "the Supplier shall notify the Distributor within 5 "
                    "working days after the delay begins. The Distributor "
                    "may inspect the Products within 5 working days after "
                    "delivery and may reject any Products that are damaged."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Delivery",
            heading="Delivery",
            table=[
                ["Quarter 1: 300 units", "SGD 90,000"],
                ["Quarter 2: 350 units", "SGD 105,000"],
                ["Quarter 3: 350 units", "SGD 105,000"],
                ["Quarter 4: 400 units", "SGD 120,000"],
            ],
            notes="Milestone pricing inside a delivery-labelled span (B-07).",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Distributor shall pay the Supplier SGD 80,000 "
                    "per quarter for the Products. Each payment shall be "
                    "made within 14 days after the invoice date. If payment "
                    "is more than 14 days late, the Supplier may charge "
                    "interest of 1% per month on the unpaid amount. The "
                    "total amount payable in any quarter shall not exceed "
                    "SGD 90,000."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Payment",
            heading="Payment",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 The Distributor shall reimburse the Supplier for "
                    "freight and insurance costs. Such costs shall be "
                    "invoiced in USD and the Distributor shall pay each such "
                    "invoice in full within 14 days after the invoice date. "
                    "The Supplier may set off any amount it owes the "
                    "Distributor against any amount the Distributor owes it, "
                    "without limit."
                ),
            ],
            number="3.2",
            notes=(
                "Costs invoiced in USD while fees are in SGD, with no "
                "conversion pattern; set-off with no stated limit; same "
                "14-day timing as Clause 3.1."
            ),
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.1 The Supplier's total liability under this "
                    "Agreement shall not exceed SGD 45,000, except for "
                    "amounts the Supplier cannot reasonably foresee."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Limitation of Liability",
            heading="Limitation of Liability",
            span_page_break=True,
        ),
        clause(
            "indemnity",
            [
                (
                    "4.2 The Distributor shall indemnify the Supplier "
                    "against any and all losses, costs and legal fees, "
                    "howsoever arising, arising from any claim that the "
                    "Distributor's marketing of the Products infringes any "
                    "person's intellectual property rights."
                ),
            ],
            number="4.2",
        ),
        clause(
            "termination",
            [
                (
                    "5.1 The Supplier may end this Agreement at any time by "
                    "giving 30 days' written notice to the Distributor. The "
                    "Distributor shall have no right to end this Agreement "
                    "under this Clause 5.1. The Supplier shall notify the "
                    "Distributor within 14 days after the event giving rise "
                    "to the ending. If the Distributor's ownership changes, "
                    "the Supplier may end this Agreement by giving 30 days' "
                    "notice."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Termination",
            heading="Termination",
            notes=(
                "One-sided convenience exit; also carries a "
                "change-of-control exit right inside a termination span."
            ),
        ),
        clause(
            "termination",
            [
                (
                    "5.2 Either Party may end this Agreement by giving the "
                    "other Party 30 days' written notice if the other Party "
                    "fails to carry out a material duty. If the Supplier's "
                    "ownership changes, the Distributor may end this "
                    "Agreement by giving 30 days' notice."
                ),
            ],
            number="5.2",
            notes=(
                "Clean termination; also carries a change-of-control exit "
                "right inside a termination span."
            ),
        ),
        clause(
            "term",
            [
                (
                    "6.1 This Agreement shall commence on 1 May 2028 and "
                    "shall continue in force for a period of two years, "
                    "ending on 30 April 2030."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Term",
            heading="Term",
        ),
        clause(
            "renewal",
            [
                (
                    "6.2 At the end of the two-year period, this Agreement "
                    "shall renew automatically for further periods of one "
                    "year each, unless either Party gives 45 days' notice "
                    "before the renewal date that it does not wish to renew."
                ),
            ],
            number="6.2",
            notes="Automatic renewal; 45-day opt-out with no written method.",
        ),
        clause(
            "renewal",
            [
                (
                    "6.3 At the end of the two-year period, this Agreement "
                    "shall renew automatically for further periods of one "
                    "year each, unless either Party gives written notice "
                    "that it does not wish to renew."
                ),
            ],
            number="6.3",
            notes="Automatic renewal with no opt-out period stated at all.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.1 Each Party shall keep the other Party's pricing "
                    "schedules and product designs confidential, shall not "
                    "share them with any person outside its own staff who "
                    "need them for this Agreement, and shall notify the "
                    "other Party within 48 hours after discovering any "
                    "unauthorised disclosure of such information. This duty "
                    "shall continue for two years after this Agreement ends."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Confidentiality",
            heading="Confidentiality",
            notes="Two-year survival stated; no exceptions pattern.",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.2 The Supplier shall keep the Distributor's customer "
                    "names, email addresses and telephone numbers "
                    "confidential, shall not disclose such information to "
                    "any third party, and shall notify the Distributor "
                    "within 72 hours after discovering any unauthorised "
                    "disclosure of such information. This duty shall continue "
                    "for six months after this Agreement ends."
                ),
            ],
            number="7.2",
            secondary="data_protection",
            notes=(
                "Primary is confidentiality by operative effect (a secrecy "
                "duty over a customer list); data_protection is the rival "
                "because the list is personal data about individuals "
                "(design §1.5 G-04, boundary B-02)."
            ),
        ),
        clause(
            "ip",
            [
                (
                    "8.1 All packaging designs created under this Agreement "
                    "shall belong to the Customer. The Supplier shall retain "
                    "ownership of all packaging designs created under this "
                    "Agreement, and the Distributor shall have no right in "
                    "them. The Supplier may assign its trade marks to a "
                    "company in the same group."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Intellectual Property",
            heading="Intellectual Property",
            notes=(
                "Conflicting ownership patterns for the same deliverable in "
                "one span; also carries an assignment of trade marks inside "
                "an ip span."
            ),
        ),
        clause(
            "ip",
            [
                (
                    "8.3 All user manuals created under this Agreement shall "
                    "belong to the Supplier as soon as they are created."
                ),
            ],
            number="8.3",
            notes="Ownership of created materials, no pre-existing pattern.",
        ),
        clause(
            "ip",
            [
                (
                    "8.2 The Supplier grants the Distributor a licence to "
                    "use the Supplier's trade marks on the Products and in "
                    "advertising for the Products."
                ),
            ],
            number="8.2",
            notes="Licence grant with no scope pattern.",
        ),
        clause(
            "governing_law",
            [
                ("9.1 This Agreement shall be governed by the laws of Singapore."),
            ],
            number="9.1",
            heading_line="Clause 9: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "governing_law",
            [
                (
                    "9.2 The courts of Singapore shall have exclusive "
                    "jurisdiction over any dispute arising from this "
                    "Agreement."
                ),
            ],
            number="9.2",
            heading="Jurisdiction",
            notes="Separate jurisdiction clause; forum is Singapore.",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.3 If a dispute arises, the Parties shall first try "
                    "to resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either Party may refer the "
                    "dispute to arbitration in Singapore under the rules of "
                    "the Singapore International Arbitration Centre."
                ),
            ],
            number="9.3",
        ),
        clause(
            "dispute_resolution",
            [
                ("9.4 Any dispute about payment shall be decided by the courts of Singapore."),
            ],
            number="9.4",
            notes="Payment disputes go to the courts of Singapore (matching forum).",
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 Each Party may assign its rights and duties under "
                    "this Agreement to any person without asking the other "
                    "Party for consent."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Assignment",
            heading="Assignment",
        ),
        clause(
            "assignment",
            [
                (
                    "10.2 If the Distributor's ownership changes, the "
                    "Supplier shall be told at once, but the Supplier shall "
                    "have no right to end this Agreement because of the "
                    "change."
                ),
            ],
            number="10.2",
            notes="Change of control with no exit right for the other party.",
        ),
        clause(
            "assignment",
            [
                (
                    "10.3 The Distributor may assign its rights under this "
                    "Agreement to a company in the same group."
                ),
            ],
            number="10.3",
            notes="Consent exception to a group company, no notice duty.",
        ),
        clause(
            "notices",
            [
                (
                    "11.1 A notice of termination under this Agreement shall "
                    "be given in writing within 7 days after the event giving "
                    "rise to the ending, and shall be effective on the date "
                    "it is sent."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Notices",
            heading="Notices",
        ),
        clause(
            "data_protection",
            [
                (
                    "12.1 The Distributor shall process the Supplier's staff "
                    "contact details only as instructed by the Supplier, "
                    "shall keep them secure, and shall notify the Supplier "
                    "within 48 hours after discovering a personal data "
                    "breach."
                ),
            ],
            number="12.1",
            heading_line="Clause 12: Personal Data",
            heading="Personal Data",
        ),
        clause(
            "force_majeure",
            [
                (
                    "13.1 If a flood, fire or government order prevents a "
                    "Party from performing, that Party shall not be liable "
                    "for the delay while the event continues, provided it "
                    "tells the other Party within 5 working days after the "
                    "event begins. If the event lasts more than 60 days, "
                    "either Party may end this Agreement."
                ),
            ],
            number="13.1",
            heading_line="Clause 13: Force Majeure",
            heading="Force Majeure",
        ),
        clause(
            "survival",
            [
                (
                    "14.1 Clauses 4.1 (Limitation of Liability), 4.2 "
                    "(Indemnity) and 9.1 (Governing Law) shall continue "
                    "after this Agreement ends. Clause 4.1 shall continue "
                    "without a time limit."
                ),
            ],
            number="14.1",
            heading_line="Clause 14: Survival",
            heading="Survival",
        ),
        clause(
            "warranties",
            [
                (
                    "15.1 The Supplier warrants that the Products do not "
                    "infringe any person's rights. If the Products fail, the "
                    "Supplier's liability shall not exceed SGD 10,000."
                ),
            ],
            number="15.1",
            heading_line="Clause 15: Warranties",
            heading="Warranties",
            secondary="liability_cap",
            notes=(
                "Blended span (B-01): a warranty promise plus a cap "
                "sentence. Primary is warranties by operative effect (the "
                "span's job is the promise); liability_cap is the rival."
            ),
        ),
        clause(
            "other",
            [
                (
                    "15.2 Each Party shall bear its own costs of negotiating "
                    "and signing this Agreement."
                ),
            ],
            number="15.2",
            notes="Costs clause; not an indemnity (02 §2.10 counterexample).",
        ),
    ],
    "risk_annotations": [
        {
            "category": "payment_terms",
            "clauses": [3],
            "severity": "low",
            "note": ("Set-off with no stated limit or condition pattern (m3b-payment_terms-03)."),
            "rival": None,
        },
        {
            "category": "payment_terms",
            "clauses": [2, 3],
            "severity": "medium",
            "note": (
                "Quarterly fees in SGD and freight costs in USD with no "
                "currency-conversion pattern in either span (m3b-"
                "payment_terms-04)."
            ),
            "rival": None,
        },
        {
            "category": "liability_cap",
            "clauses": [4],
            "severity": "low",
            "note": (
                "Cap amount stated (SGD 45,000) but the exclusion is free "
                "text with no recognised category word ('amounts the "
                "Supplier cannot reasonably foresee') (m3b-"
                "liability_cap-02)."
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
                "Uncapped indemnity combined with a cap of SGD 45,000, "
                "below the annual fees of SGD 320,000 in Clause 3.1 (m3b-"
                "liability_cap-04, the critical combination)."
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
            "category": "termination_rights",
            "clauses": [6],
            "severity": "high",
            "note": (
                "Only the Supplier may end the Agreement under Clause 5.1; "
                "the Distributor has no exit right there (m3b-"
                "termination_rights-01)."
            ),
            "rival": None,
        },
        {
            "category": "termination_rights",
            "clauses": [7],
            "severity": "medium",
            "note": (
                "Termination for breach with no cure-period pattern (m3b-termination_rights-04)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [9],
            "severity": "low",
            "note": (
                "Automatic renewal with a 45-day opt-out window but no "
                "written-notice method pattern (m3b-auto_renewal-03)."
            ),
            "rival": None,
        },
        {
            "category": "auto_renewal",
            "clauses": [10],
            "severity": "high",
            "note": (
                "Automatic renewal with no opt-out period stated at all (m3b-auto_renewal-01)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [11],
            "severity": "low",
            "note": (
                "Confidentiality clause states a two-year survival period "
                "but no exceptions pattern (m3b-"
                "confidentiality_survival-03)."
            ),
            "rival": None,
        },
        {
            "category": "confidentiality_survival",
            "clauses": [12],
            "severity": "low",
            "note": (
                "Confidentiality duty survives for six months only, below "
                "the one-year threshold (m3b-confidentiality_survival-02); "
                "the customer list is also personal data, so "
                "data_protection is the rival (G-04 / B-02)."
            ),
            "rival": "data_protection",
        },
        {
            "category": "ip_ownership",
            "clauses": [14],
            "severity": "medium",
            "note": (
                "Licence grant with no scope pattern: no stated purpose, "
                "duration, or limitation phrase (m3b-ip_ownership-02)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [13],
            "severity": "high",
            "note": (
                "Conflicting ownership patterns for the same deliverable in "
                "one span: the packaging designs belong to the Customer and "
                "the Supplier retains ownership of them (m3b-"
                "ip_ownership-03)."
            ),
            "rival": None,
        },
        {
            "category": "ip_ownership",
            "clauses": [15],
            "severity": "medium",
            "note": (
                "Ownership of created materials stated with no pattern for "
                "pre-existing material (m3b-ip_ownership-01)."
            ),
            "rival": None,
        },
        {
            "category": "governing_law",
            "clauses": [16],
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
            "category": "change_of_control",
            "clauses": [21],
            "severity": "medium",
            "note": (
                "Change-of-control pattern with no exit-right pattern for "
                "the other party (m3b-change_of_control-02)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "change_of_control",
            "clauses": [22],
            "severity": "low",
            "note": (
                "Consent exception permitting assignment to a group company, "
                "with no stated notice duty to the other party (m3b-"
                "change_of_control-03)."
            ),
            "rival": None,
        },
        {
            "category": "limitation_period",
            "clauses": [6, 23],
            "severity": "high",
            "note": (
                "Ending notice stated as 14 days in Clause 5.1 and as 7 "
                "days in Clause 11.1 for the same duty (m3b-"
                "limitation_period-01)."
            ),
            "rival": "termination_rights",
        },
        {
            "category": "limitation_period",
            "clauses": [12, 24],
            "severity": "high",
            "note": (
                "Unauthorised-disclosure notification stated as 72 hours in "
                "Clause 7.2 and as 48 hours in Clause 12.1 for the same "
                "duty (m3b-limitation_period-01)."
            ),
            "rival": "confidentiality_survival",
        },
        {
            "category": "limitation_period",
            "clauses": [23],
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
            "category": "payment_terms",
            "note": (
                "Milestone pricing inside a delivery-labelled span (B-07): "
                "the payment rules do not read delivery spans, so no "
                "payment candidate arises from the milestone prices."
            ),
        },
        {
            "clause": 3,
            "category": "limitation_period",
            "note": (
                "Freight costs payable within 14 days after invoice, the "
                "same timing as the quarterly fees in Clause 3.1, so the "
                "payment deadlines agree and no limitation-period candidate "
                "arises."
            ),
        },
        {
            "clause": 6,
            "category": "change_of_control",
            "note": (
                "Change-of-control exit right inside a termination span; "
                "the span is termination by operative effect, so no "
                "change-of-control candidate arises from it."
            ),
        },
        {
            "clause": 7,
            "category": "change_of_control",
            "note": (
                "Change-of-control exit right inside a termination span; "
                "the span is termination by operative effect, so no "
                "change-of-control candidate arises from it."
            ),
        },
        {
            "clause": 7,
            "category": "limitation_period",
            "note": (
                "Termination notice of 30 days, while the notices clause "
                "states that a termination notice is effective on the date "
                "it is sent, so the notice takes effect well before its "
                "deadline and no limitation-period candidate arises."
            ),
        },
        {
            "clause": 8,
            "category": "termination_rights",
            "note": (
                "Term clause: the Agreement ends on its own after two "
                "years; no early ending by choice."
            ),
        },
        {
            "clause": 8,
            "category": "auto_renewal",
            "note": "Term clause states duration only; no renewal language.",
        },
        {
            "clause": 11,
            "category": "ip_ownership",
            "note": (
                "A secrecy duty over product designs is confidentiality, not "
                "IP ownership (02 §2.11 exclusion); no IP-ownership "
                "candidate."
            ),
        },
        {
            "clause": 13,
            "category": "change_of_control",
            "note": (
                "An assignment of trade marks inside an ip span is ip by "
                "operative effect (02 §2.14 exclusion: transfer of "
                "ownership of work product is ip); no change-of-control "
                "candidate arises from it."
            ),
        },
        {
            "clause": 17,
            "category": "governing_law",
            "note": (
                "Jurisdiction clause names the courts of Singapore and the "
                "dispute clause names arbitration in Singapore, so the "
                "forums agree and no governing-law candidate arises."
            ),
        },
        {
            "clause": 18,
            "category": "governing_law",
            "note": (
                "Dispute clause names arbitration in Singapore, the same "
                "forum the jurisdiction clause names, so no governing-law "
                "candidate arises from this clause."
            ),
        },
        {
            "clause": 19,
            "category": "governing_law",
            "note": (
                "Payment disputes go to the courts of Singapore, the same "
                "forum the jurisdiction clause names, so no governing-law "
                "candidate arises from this clause."
            ),
        },
        {
            "clause": 24,
            "category": "confidentiality_survival",
            "note": (
                "Personal-data handling (breach notification, processing on "
                "instructions) is data_protection, not confidentiality "
                "survival (G-04); no confidentiality-survival candidate."
            ),
        },
        {
            "clause": 25,
            "category": "limitation_period",
            "note": (
                "Force majeure notice within 5 working days, the same "
                "period as the delay notice in Clause 2.1, so the deadlines "
                "agree and no limitation-period candidate arises."
            ),
        },
        {
            "clause": 25,
            "category": "termination_rights",
            "note": (
                "Ending right inside a force majeure span (B-03 / F-10); "
                "the span is force_majeure by operative effect, so no "
                "termination candidate arises from it."
            ),
        },
        {
            "clause": 26,
            "category": "confidentiality_survival",
            "note": (
                "Survival listing clause: it lists Clauses 4.1, 4.2 and 9.1 "
                "as surviving; it states no confidentiality duty of its "
                "own, so no confidentiality-survival candidate arises from "
                "it."
            ),
        },
        {
            "clause": 26,
            "category": "governing_law",
            "note": (
                "A survival listing that names the governing-law clause is "
                "a listing, not a governing-law provision; no "
                "governing-law candidate arises from it."
            ),
        },
        {
            "clause": 27,
            "category": "indemnity_scope",
            "note": (
                "A promise that work does not infringe is warranties, not "
                "indemnity (02 §2.11 exclusion); no indemnity candidate "
                "arises from the promise."
            ),
        },
        {
            "clause": 27,
            "category": "ip_ownership",
            "note": (
                "A promise that work does not infringe is warranties, not "
                "ip (02 §2.11 exclusion); no IP-ownership candidate arises "
                "from the promise."
            ),
        },
        {
            "clause": 27,
            "category": "liability_cap",
            "note": (
                "Blended span (B-01): the cap sentence sits inside a "
                "warranties-labelled span, so no liability-cap candidate "
                "arises from it (label-first blind spot)."
            ),
        },
        {
            "clause": 28,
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
        "Signed for Changi Marine Pte. Ltd.: ____________________  Date: __________",
        "Signed for Tuas Offshore Pte. Ltd.: ____________________  Date: __________",
    ],
}


# ---------------------------------------------------------------------------
# Contract list, segmentation recording, validation, generation
# ---------------------------------------------------------------------------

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
            raise SystemExit(f"{contract_id}: annotation {number} rival must be a string or null.")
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
            "support targets not met — fix the contracts, never the targets:\n" + "\n".join(lines)
        )


def main() -> None:
    from app.services.extraction import parse_document
    from app.services.segmentation import segment_document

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
        entries, doc_text = compute_expected(contract, clauses, result.pages, page_layout)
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
            print(f"  {split:4} {cat:24} {pos:2} / {neg:2}  (target {target[0]} / {target[1]})")
    _check_support(table)

    manifest = {
        "dataset_version": DATASET_VERSION,
        "generator_version": GENERATOR_VERSION,
        "taxonomy_version": TAXONOMY_VERSION,
        "rubric_version": RUBRIC_VERSION,
        "rule_set_version": RULE_SET_VERSION,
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


if __name__ == "__main__":
    main()

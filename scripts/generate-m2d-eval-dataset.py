#!/usr/bin/env python3
"""Generate the M3-A evaluation dataset (``m2d-eval-1``).

Synthetic-only, deterministic, no external data. This is a FOURTH
authoring voice, separate from ``m2a-eval-1``
(scripts/generate-m2-eval-dataset.py), ``m2b-eval-1``
(scripts/generate-m2b-eval-dataset.py) and ``m2c-eval-1``
(scripts/generate-m2c-eval-dataset.py): fresh invented parties,
terms, amounts, dates and governing law (Canadian companies and
people, amounts in CAD, dates in 2028, Ontario governing law --
M2-A used England and Wales, M2-B used Pakistan, PKR, 2027 dates,
M2-C used Australia, AUD, 2028 dates, New South Wales); fresh
clause bodies written for this dataset in a different drafter's
voice (plain language throughout: the operative verb is "will",
short sentences, amounts in figures only, cross-references read
"section 4.2" / "clause 2.1" / "article 3.1" in lowercase, never
"clause 4.2" as in M2-C, "Article 4.2" as in M2-B, or "clause N"
as in M2-A); new contract types (employment, construction,
publishing, escrow, transportation, loan, settlement, agency --
none of these appeared in the earlier corpora); and different
numbering schemes, heading styles and section orderings.

Numbering schemes used here (one per contract, recorded as
``numbering_scheme`` in the manifest so the baseline report can
break results down per style):

- ``lettered-upper`` -- ``A.`` / ``B.`` sections with ``A.1`` and
  ``A.1(a)`` sub-clauses (employment; a known-weak structure --
  the frozen ``m2a-rules-2`` detected no boundary at all in the
  M2-B lettered contract, and ``m2c-rules-1`` was built to handle
  it).
- ``title-case-unnumbered`` -- title-case section headings with no
  number at all, and NO numbered closing section (construction,
  DOCX flowing text; a stricter shape than the M2-C SaaS contract,
  which had a numbered anchor to fall back on).
- ``section-numbered`` -- ``Section 1. Definitions`` headings with
  ``1.1`` / ``2.1(a)`` sub-clauses (publishing).
- ``bare-numbered`` -- ``1 Definitions`` headings with no trailing
  period (escrow, DOCX flowing text).
- ``clause-numbered-period`` -- ``Clause 1. Definitions`` headings
  with ``1.1`` sub-clauses (transportation).
- ``article-numbered`` -- ``Article 1`` headings with
  ``Article 1.1`` / ``Article 3.1(a)`` sub-clauses (loan).
- ``lettered-lower`` -- ``a.`` / ``b.`` sections with ``a.1``
  sub-clauses (settlement; the lowercase variant of the
  known-weak lettered scheme).
- ``mixed`` -- ``Clause N:`` headings plus title-case unnumbered
  sections in the same document (agency, DOCX flowing text).

Known-weak structures are included deliberately, because the
corpus must measure them: lettered sections (upper- and
lowercase), title-case unnumbered headings, section headings that
carry their own operative text (a section-body clause followed by
sub-clauses: employment section B, publishing section 2, loan
Article 2), nested clauses with parent-child relationships
(``B.1(a)``, ``2.1(a)``, ``3.1(a)``), preambles, definitions,
signature blocks, tables inside clauses, clauses spanning a PDF
page break, and flowing DOCX contracts. Every such clause is
authored independently here -- no earlier corpus's failing clause
is copied verbatim.

Authoring method (same as M2-A/M2-B/M2-C, non-negotiable): each
expected clause is authored EXPLICITLY as its own record (number,
heading line, label, body, optional table). The section heading
line is carried on the first clause of the section (02 SS3.3 --
"start at the clause's heading"); a section with body text of its
own plus sub-clauses is authored as a clause for the section body
followed by the sub-clause records.

How expected offsets are computed (independence rule, docs/m2/03
SS2): the generator renders each contract to PDF (reportlab) or
DOCX (python-docx), runs the REAL M1 extraction
(``app.services.extraction``) over the rendered bytes, and locates
each clause's expected text in that extracted text by exact search.
Offsets are therefore in the exact coordinate system a segmenter
sees (the extracted document text), and no segmentation
implementation is involved anywhere in the process. The dataset
builder NEVER imports segmentation code. If any expected text is
not found exactly once, generation fails loudly.

Determinism follows the M1/M2-A/M2-B/M2-C generator pattern: PDF
creation dates and document IDs are pinned by length-preserving
replacement, DOCX zips are rewritten with fixed entry timestamps.
Generate twice and the bytes (and SHA-256s) are identical.

Output: ``backend/tests/fixtures/m2d-eval/`` -- one file per
contract plus ``manifest.json`` (SHA-256, page counts,
document-text SHA-256, expected clauses with offsets, split
assignment). Generated files are committed, never hand-edited;
fix this script and regenerate.

Splits (contract-level only, AGENTS.md rule 12): DEV contracts
are for rule development; TEST contracts are the final untouched
evaluation material. Each split holds 4 contracts and covers all
21 taxonomy labels.

Annotation rules follow docs/m2/02-taxonomy-annotation.md
(taxonomy v0.2, schema v0.2): sub-clauses are separate expected
clauses with a parent link (SS3.3, SS3.5); titles, recitals, and
signature blocks are NOT clauses (SS3.2) and are rendered as
non-clause text; ambiguous regions are one clause labelled
``other`` with low confidence (SS4.4). Parent sections are NOT
separate expected spans in this dataset version: the M2
evaluation relies on a one-label-per-span assumption (02 SS4.1),
so hierarchy is recorded via ``parent_number`` on each
sub-clause and parent-span accuracy is out of scope for
``m2d-eval-1``. See docs/m3/01-fourth-corpus-evaluation.md SS1
for the freeze snapshot, corpus provenance, baseline results and
thresholds.

Usage: ``backend/.venv/bin/python scripts/generate-m2d-eval-dataset.py``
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
OUT = BACKEND / "tests" / "fixtures" / "m2d-eval"

sys.path.insert(0, str(BACKEND))

DATASET_VERSION = "m2d-eval-1"
TAXONOMY_VERSION = "0.2"  # docs/m2/02-taxonomy-annotation.md §5 (labels: v0.1 §2.2)
SCHEMA_VERSION = "0.2"  # docs/m2/02 §5.2 annotation schema
FIXED_DATE = b"D:20260101000000+00'00'"
FIXED_ID = b"0" * 32
WRAP_WIDTH = 78
LINES_PER_PAGE = 40

MANIFEST: dict = {
    "dataset_version": DATASET_VERSION,
    "taxonomy_version": TAXONOMY_VERSION,
    "schema_version": SCHEMA_VERSION,
    "annotator": "m2d-eval-1 dataset generator (machine-authored synthetic gold)",
    "review_status": (
        "unreviewed — D-10 expert review still open; annotations are "
        "provisional, not legally validated (02 §5)."
    ),
    "provenance": (
        "Entirely synthetic invented text, authored in "
        "scripts/generate-m2d-eval-dataset.py as a fourth authoring "
        "voice, separate from m2a-eval-1, m2b-eval-1 and m2c-eval-1 "
        "(docs/m3/01 §1.2): fresh invented parties (Canadian "
        "companies and people), CAD amounts, 2028 dates, Ontario "
        "governing law; fresh clause bodies in a plain-language "
        "'will' drafter's voice, amounts in figures only, "
        "cross-references in lowercase ('section 4.2', 'clause 2.1', "
        "'article 3.1'); new contract types (employment, "
        "construction, publishing, escrow, transportation, loan, "
        "settlement, agency); numbering schemes lettered-upper, "
        "title-case-unnumbered (with no numbered closing section), "
        "section-numbered, bare-numbered, clause-numbered-period, "
        "article-numbered, lettered-lower, and mixed. No external "
        "dataset, no real contracts, no real names."
    ),
    "splits": {"dev": [], "test": []},
    "contracts": {},
}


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
# authoring, as in M2-B/M2-C): number is the clause's own number as it
# appears at the start of its first body paragraph ("A.1", "1.1",
# "a.1", "Article 1.1", "Section 1.1", or None for an unnumbered
# clause); heading_line is the exact section-heading line rendered
# before the body, carried only on the first clause of a section
# (02 §3.3); heading is the heading text for the manifest. A section
# with body text of its own plus sub-clauses is a clause for the
# section body (number "B" / "2" / "Article 2") followed by the
# sub-clause records ("B.1", "2.1", "Article 2.1").
# ---------------------------------------------------------------------------


def _parent_number(number: str | None) -> str | None:
    """Parent section number for a clause number (v0.2 §3.5).

    "Article 3.1(a)" -> "3.1"; "2.1(a)" -> "2.1"; "A.1" -> "A";
    "a.1" -> "a"; "B.1(a)" -> "B.1"; "3.1" -> "3";
    "Article 2" / "B" / "2" / None -> None.
    """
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
                "Ambiguous region: no taxonomy label fits; one clause, "
                "low confidence (02 §4.4)."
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


# --- Contract 1: employment (PDF, lettered sections A./B., DEV) -------------

EMPLOYMENT_01 = {
    "id": "m2d-employment-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "employment",
    "numbering_scheme": "lettered-upper",
    "title": "EMPLOYMENT AGREEMENT",
    "parties": (
        "Between North Shore Analytics Inc. (the Employer) and "
        "Priya Nair (the Employee)."
    ),
    "preamble": [
        (
            "This Agreement is made on 10 April 2028 between the Employer "
            "and the Employee. The Employer runs a data analytics business "
            "in Toronto and has agreed to employ the Employee as a data "
            "analyst, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    'A.1 "Confidential Information" means all business '
                    "information the Employee learns while working for the "
                    "Employer, including client lists, pricing, sales plans "
                    "and software tools, but not information that is already "
                    "public."
                ),
            ],
            number="A.1",
            heading_line="A. Definitions",
            heading="Definitions",
        ),
        clause(
            "definitions",
            [
                (
                    'A.2 "Work Product" means all reports, models, code and '
                    "other material the Employee creates while working for "
                    "the Employer, whether on the Employer's premises or "
                    "elsewhere, and whether during working hours or not."
                ),
            ],
            number="A.2",
        ),
        clause(
            "delivery",
            [
                (
                    "B. The Employee will carry out the duties of a data "
                    "analyst for the Employer, will follow the reasonable "
                    "instructions of the Employer's managers, and will work "
                    "with care and skill on the projects assigned to her."
                ),
            ],
            number="B",
            heading_line="B. Duties of the Employee",
            heading="Duties of the Employee",
            notes="Section clause with its own body, followed by sub-clauses.",
        ),
        clause(
            "delivery",
            [
                (
                    "B.1 The Employee will work 37.5 hours each week, from "
                    "Monday to Friday, at the Employer's Toronto office. "
                    "The Employer may ask the Employee to work from home "
                    "on up to two days each week, and the Employee will do "
                    "so when asked."
                ),
            ],
            number="B.1",
        ),
        clause(
            "non_solicitation",
            [
                (
                    "B.1(a) While this Agreement is in force, the Employee "
                    "will not work for any other business that competes "
                    "with the Employer, and will not carry on any competing "
                    "business of her own, without the Employer's written "
                    "consent."
                ),
            ],
            number="B.1(a)",
            notes="Sub-clause (a); labelled on its own content (02 §4.2).",
        ),
        clause(
            "payment",
            [
                (
                    "C.1 The Employer will pay the Employee a salary as set "
                    "out in the table below. The salary will be paid in "
                    "equal instalments twice each month, by direct deposit "
                    "to the Employee's bank account, and the first payment "
                    "will be made on 15 May 2028."
                ),
            ],
            number="C.1",
            heading_line="C. Compensation",
            heading="Compensation",
            table=[
                ["Base salary", "CAD 95,000 per year"],
                ["Vacation pay", "4% of salary, paid with each instalment"],
                ["Start date", "2 May 2028"],
            ],
            span_page_break=True,
        ),
        clause(
            "payment",
            [
                (
                    "C.2 The Employee may receive an annual bonus of up to "
                    "CAD 8,000 if the Employer meets its yearly targets and "
                    "the Employee's work is rated satisfactory or better. "
                    "The bonus, if any, will be paid by 31 March of the "
                    "following year, and the Employee must still be employed "
                    "on that date to receive it."
                ),
            ],
            number="C.2",
        ),
        clause(
            "term",
            [
                (
                    "D.1 This Agreement starts on 2 May 2028 and will run "
                    "for two years, ending on 1 May 2030, unless it ends "
                    "earlier under section E below."
                ),
            ],
            number="D.1",
            heading_line="D. Term and Renewal",
            heading="Term and Renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "D.2 At the end of the two-year period, this Agreement "
                    "will renew automatically for further periods of one "
                    "year each, unless either party gives the other at "
                    "least 60 days' written notice before the renewal date "
                    "that it does not wish to renew."
                ),
            ],
            number="D.2",
        ),
        clause(
            "termination",
            [
                (
                    "E.1 Either party may end this Agreement at any time by "
                    "giving the other party 30 days' written notice. If the "
                    "Employer ends this Agreement under this clause, it "
                    "will pay the Employee her salary for the notice period, "
                    "whether or not it asks her to work during that period."
                ),
            ],
            number="E.1",
            heading_line="E. Ending the Agreement",
            heading="Ending the Agreement",
        ),
        clause(
            "confidentiality",
            [
                (
                    "F.1 The Employee will keep the Employer's Confidential "
                    "Information secret, will not share it with anyone "
                    "outside the Employer except as her work requires, and "
                    "will return all documents and files containing it when "
                    "this Agreement ends. This duty will continue for two "
                    "years after the Agreement ends."
                ),
            ],
            number="F.1",
            heading_line="F. Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "ip",
            [
                (
                    "G.1 All Work Product will belong to the Employer as "
                    "soon as it is created. The Employee will sign any "
                    "document the Employer reasonably asks for to record "
                    "that ownership, and will not claim any right in the "
                    "Work Product herself."
                ),
            ],
            number="G.1",
            heading_line="G. Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "non_solicitation",
            [
                (
                    "H.1 For 12 months after this Agreement ends, the "
                    "Employee will not recruit or try to recruit any person "
                    "who was an employee of the Employer at the time the "
                    "Agreement ended, and will not ask any client of the "
                    "Employer to move its business to a competitor."
                ),
            ],
            number="H.1",
            heading_line="H. Non-Solicitation",
            heading="Non-Solicitation",
        ),
        clause(
            "data_protection",
            [
                (
                    "I.1 The Employer will keep the Employee's personal "
                    "information, including her address, bank details and "
                    "performance records, secure, will use it only for "
                    "employment purposes, and will delete it within 90 days "
                    "after this Agreement ends, except where the law "
                    "requires it to be kept longer."
                ),
            ],
            number="I.1",
            heading_line="I. Personal Information",
            heading="Personal Information",
        ),
        clause(
            "governing_law",
            [
                (
                    "J.1 This Agreement is governed by the laws of Ontario. "
                    "The courts of Toronto will have exclusive jurisdiction "
                    "over any dispute arising from this Agreement."
                ),
            ],
            number="J.1",
            heading_line="J. Closing Terms",
            heading="Closing Terms",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "J.2 This Agreement is the entire agreement between the "
                    "parties about the Employee's employment. It replaces "
                    "all earlier discussions and agreements on that subject. "
                    "It can only be changed by a written document signed by "
                    "both parties."
                ),
            ],
            number="J.2",
        ),
    ],
    "trailer": [
        "Signed for North Shore Analytics Inc.: ____________________  Date: __________",
        "Signed by Priya Nair: ____________________  Date: __________",
    ],
}


# --- Contract 2: construction (DOCX, title-case unnumbered, DEV) ------------

CONSTRUCTION_01 = {
    "id": "m2d-construction-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "construction",
    "numbering_scheme": "title-case-unnumbered",
    "title": "CONSTRUCTION CONTRACT",
    "parties": (
        "Between Lakeview Builders Ltd (the Contractor) and "
        "Maple Grove Developments Inc. (the Owner)."
    ),
    "preamble": [
        (
            "This Contract is made on 22 April 2028 between the Contractor "
            "and the Owner. The Owner has asked the Contractor to build a "
            "block of twelve townhouses at 48 Spruce Lane, Ottawa, and the "
            "Contractor has agreed to carry out that work on the terms set "
            "out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '"The Works" means the twelve townhouses, the shared '
                    "driveway, the landscaping and all other work described "
                    "in the drawings and specifications attached to this "
                    'Contract. "Completion" means the date the Works are '
                    "ready for the Owner to use, as certified under the "
                    "Time for Completion section below."
                ),
            ],
            heading_line="Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "The Contractor will carry out the Works with care and "
                    "skill, in line with the drawings and specifications, "
                    "and will finish them by the date set out in the Time "
                    "for Completion section. The Contractor will keep the "
                    "site tidy and safe, and will clear away all waste "
                    "before Completion."
                ),
            ],
            heading_line="Scope of Work",
            heading="Scope of Work",
        ),
        clause(
            "delivery",
            [
                (
                    "The Contractor will supply all materials, labour and "
                    "equipment needed for the Works. All materials will be "
                    "new and of good quality, and the Contractor will give "
                    "the Owner copies of all supplier warranties when the "
                    "materials are delivered to the site."
                ),
            ],
            heading_line="Materials and Labour",
            heading="Materials and Labour",
        ),
        clause(
            "payment",
            [
                (
                    "The Owner will pay the Contractor a contract price of "
                    "CAD 4,200,000 for the Works, plus applicable taxes. "
                    "The price covers all materials, labour and equipment, "
                    "and will not change unless the Owner asks for a change "
                    "to the Works in writing."
                ),
            ],
            heading_line="Contract Price",
            heading="Contract Price",
        ),
        clause(
            "payment",
            [
                (
                    "The Owner will pay the contract price in the "
                    "instalments set out in the table below. Each instalment "
                    "will be paid within 14 days after the Contractor sends "
                    "a correct invoice and the Owner confirms the stage is "
                    "complete. If an instalment is more than 14 days late, "
                    "the Contractor may charge interest of 1% per month on "
                    "the unpaid amount."
                ),
            ],
            heading_line="Payment Schedule",
            heading="Payment Schedule",
            table=[
                ["On signing", "CAD 420,000"],
                ["Foundations complete", "CAD 840,000"],
                ["Framing complete", "CAD 1,260,000"],
                ["Roofing complete", "CAD 840,000"],
                ["On Completion", "CAD 840,000"],
            ],
        ),
        clause(
            "term",
            [
                (
                    "The Works will start on 16 May 2028 and will be "
                    "complete by 30 April 2029. Time is of the essence. If "
                    "the Contractor thinks the Works will be late, it will "
                    "tell the Owner at once and will give a revised date."
                ),
            ],
            heading_line="Time for Completion",
            heading="Time for Completion",
        ),
        clause(
            "force_majeure",
            [
                (
                    "If a flood, severe storm, wildfire, or government order "
                    "stops the Contractor from working, the Contractor will "
                    "not be liable for the delay while that event continues, "
                    "provided it tells the Owner within 5 working days. If "
                    "the event lasts more than 60 days, either party may end "
                    "this Contract under the Ending the Contract section."
                ),
            ],
            heading_line="Delays",
            heading="Delays",
        ),
        clause(
            "warranties",
            [
                (
                    "The Contractor warrants that the Works will be free "
                    "from defects in materials and workmanship for one year "
                    "after Completion, and that the townhouses will comply "
                    "with the Ontario Building Code. The Contractor will fix "
                    "any defect reported in writing during that year within "
                    "a reasonable time and at no cost to the Owner."
                ),
            ],
            heading_line="Defects and Warranties",
            heading="Defects and Warranties",
        ),
        clause(
            "liability_cap",
            [
                (
                    "The Contractor's total liability under this Contract "
                    "will not exceed the contract price of CAD 4,200,000. "
                    "Neither party will be liable for loss of profits or "
                    "other indirect losses. This cap will not apply to "
                    "amounts payable for the Works."
                ),
            ],
            heading_line="Limitation of Liability",
            heading="Limitation of Liability",
        ),
        clause(
            "indemnity",
            [
                (
                    "The Contractor will cover the Owner against any losses, "
                    "costs and legal fees arising from a third-party claim "
                    "that the Works caused injury or damage to property, "
                    "provided the Owner tells the Contractor promptly and "
                    "lets the Contractor control the defence."
                ),
            ],
            heading_line="Indemnity",
            heading="Indemnity",
        ),
        clause(
            "termination",
            [
                (
                    "Either party may end this Contract by giving the other "
                    "party 30 days' written notice if the other party fails "
                    "to carry out a material duty and does not fix that "
                    "failure within the notice period. If the Owner ends "
                    "this Contract under this clause, it will pay for all "
                    "work completed up to the end date."
                ),
            ],
            heading_line="Ending the Contract",
            heading="Ending the Contract",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "If a dispute arises, the parties will first try to "
                    "resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either party may refer the "
                    "dispute to mediation in Ottawa. If mediation fails, "
                    "the dispute will be decided by arbitration in Ottawa "
                    "under the rules agreed in the schedule to this Contract."
                ),
            ],
            heading_line="Dispute Resolution",
            heading="Dispute Resolution",
        ),
        clause(
            "assignment",
            [
                (
                    "Neither party may assign its rights or duties under "
                    "this Contract to any other person without the other "
                    "party's written consent, except that the Contractor "
                    "may assign to a company in the same group. If the "
                    "Owner's ownership changes, the Contractor may end "
                    "this Contract by giving 30 days' notice."
                ),
            ],
            heading_line="Assignment",
            heading="Assignment",
        ),
        clause(
            "other",
            [
                (
                    "The site office will be open from 7 am to 5 pm on "
                    "working days, and the Owner's representative may visit "
                    "the site at any reasonable time. The Contractor will "
                    "keep a daily log of work done, deliveries received and "
                    "workers on site, and will show the log to the Owner "
                    "when asked."
                ),
            ],
            heading_line="Working Notes",
            heading="Working Notes",
            ambiguous=True,
        ),
        clause(
            "governing_law",
            [
                (
                    "This Contract is governed by the laws of Ontario. The "
                    "courts of Ottawa will have exclusive jurisdiction over "
                    "any dispute arising from this Contract."
                ),
            ],
            heading_line="Governing Law",
            heading="Governing Law",
        ),
    ],
    "trailer": [
        "Signed for Lakeview Builders Ltd: ____________________  Date: __________",
        "Signed for Maple Grove Developments Inc.: ____________________  Date: __________",
    ],
}

# --- Contract 3: publishing (PDF, "Section N." headings, DEV) --------------

PUBLISHING_01 = {
    "id": "m2d-publishing-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "publishing",
    "numbering_scheme": "section-numbered",
    "title": "PUBLISHING AGREEMENT",
    "parties": (
        "Between True North Press Inc. (the Publisher) and Daniel Okafor (the Author)."
    ),
    "preamble": [
        (
            "This Agreement is made on 5 May 2028 between the Publisher "
            "and the Author. The Author has written a novel called "
            '"Winter Roads" and the Publisher has agreed to publish it, '
            "on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Work" means the novel "Winter Roads" written by '
                    "the Author, including any revisions the Author makes "
                    "under section 3.2 below."
                ),
            ],
            number="1.1",
            heading_line="Section 1. Definitions",
            heading="Definitions",
        ),
        clause(
            "definitions",
            [
                (
                    '1.2 "Territory" means Canada and the United States. '
                    '"Publication Date" means the date the Work is first '
                    "made available for sale in the Territory."
                ),
            ],
            number="1.2",
        ),
        clause(
            "ip",
            [
                (
                    "2. The Author grants the Publisher the sole right to "
                    "publish the Work in the Territory, in print and as an "
                    "ebook, for the term of this Agreement and on the terms "
                    "set out below."
                ),
            ],
            number="2",
            heading_line="Section 2. Grant of Rights",
            heading="Grant of Rights",
            notes="Section clause with its own body, followed by sub-clauses.",
        ),
        clause(
            "ip",
            [
                (
                    "2.1 The Publisher may also publish the Work as an "
                    "audiobook and may license extracts from the Work for "
                    "use in anthologies, provided the Author approves the "
                    "extract in writing first."
                ),
            ],
            number="2.1",
        ),
        clause(
            "ip",
            [
                (
                    "2.1(a) The Publisher will not license film or "
                    "television rights in the Work without the Author's "
                    "written consent, and any income from such a licence "
                    "will be shared equally between the parties."
                ),
            ],
            number="2.1(a)",
            notes="Sub-clause (a); labelled on its own content (02 §4.2).",
        ),
        clause(
            "delivery",
            [
                (
                    "3.1 The Author will deliver the finished manuscript of "
                    "the Work to the Publisher by 30 June 2028, in the "
                    "format the Publisher reasonably asks for. The "
                    "manuscript will be complete and ready for editing."
                ),
            ],
            number="3.1",
            heading_line="Section 3. Delivery of the Manuscript",
            heading="Delivery of the Manuscript",
        ),
        clause(
            "delivery",
            [
                (
                    "3.2 The Author will revise the manuscript as the "
                    "Publisher reasonably asks, and will return each set of "
                    "revisions within 30 days after receiving the "
                    "Publisher's comments. The Publisher will carry out "
                    "copy-editing and proofreading at its own cost."
                ),
            ],
            number="3.2",
        ),
        clause(
            "payment",
            [
                (
                    "4.1 The Publisher will pay the Author royalties on net "
                    "sales of the Work at the rates set out in the table "
                    "below. Royalties will be paid twice each year, within "
                    "90 days after 30 June and 31 December, with a "
                    "statement showing sales and returns."
                ),
            ],
            number="4.1",
            heading_line="Section 4. Payment",
            heading="Payment",
            table=[
                ["Hardcover sales", "10% of net sales"],
                ["Paperback sales", "8% of net sales"],
                ["Ebook sales", "25% of net sales"],
            ],
            span_page_break=True,
        ),
        clause(
            "payment",
            [
                (
                    "4.2 The Publisher will pay the Author an advance of "
                    "CAD 12,000 against royalties, in two instalments: "
                    "CAD 6,000 on signing this Agreement and CAD 6,000 on "
                    "delivery of the finished manuscript under section 3.1. "
                    "The advance will not be repayable except as set out in "
                    "section 7.1 below."
                ),
            ],
            number="4.2",
        ),
        clause(
            "warranties",
            [
                (
                    "5.1 The Author warrants that the Work is his own "
                    "original work, that it does not infringe any other "
                    "person's rights, and that he has the right to grant "
                    "the rights in section 2. The Author will cover the "
                    "Publisher's losses if any of these warranties proves "
                    "to be untrue."
                ),
            ],
            number="5.1",
            heading_line="Section 5. Warranties",
            heading="Warranties",
            secondary="indemnity",
            notes=(
                "Primary is warranties by operative effect (the Author "
                "warrants the Work is original); the final sentence "
                "promises to cover losses, so indemnity is the rival "
                "(02 §4.1)."
            ),
        ),
        clause(
            "term",
            [
                (
                    "6.1 This Agreement starts on the date it is signed and "
                    "will run for five years from the Publication Date, "
                    "unless it ends earlier under section 7.1 below."
                ),
            ],
            number="6.1",
            heading_line="Section 6. Term and Renewal",
            heading="Term and Renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "6.2 At the end of the five-year period, this Agreement "
                    "will renew automatically for further periods of two "
                    "years each, unless either party gives at least 90 "
                    "days' written notice before the renewal date that it "
                    "does not wish to renew."
                ),
            ],
            number="6.2",
        ),
        clause(
            "termination",
            [
                (
                    "7.1 Either party may end this Agreement by giving 60 "
                    "days' written notice if the other party fails to carry "
                    "out a material duty and does not fix that failure "
                    "within the notice period. If the Publisher ends this "
                    "Agreement because the Work is out of print, all rights "
                    "will revert to the Author and the advance will not be "
                    "repayable."
                ),
            ],
            number="7.1",
            heading_line="Section 7. Ending the Agreement",
            heading="Ending the Agreement",
        ),
        clause(
            "confidentiality",
            [
                (
                    "8.1 Each party will keep the other party's sales "
                    "figures, royalty statements and contract terms "
                    "confidential, will not share them with anyone outside "
                    "its own staff who need them for this Agreement, and "
                    "will continue to do so for two years after this "
                    "Agreement ends."
                ),
            ],
            number="8.1",
            heading_line="Section 8. General Terms",
            heading="General Terms",
        ),
        clause(
            "governing_law",
            [
                (
                    "8.2 This Agreement is governed by the laws of Ontario. "
                    "The courts of Toronto will have exclusive jurisdiction "
                    "over any dispute arising from this Agreement."
                ),
            ],
            number="8.2",
        ),
    ],
    "trailer": [
        "Signed for True North Press Inc.: ____________________  Date: __________",
        "Signed by Daniel Okafor: ____________________  Date: __________",
    ],
}


# --- Contract 4: escrow (DOCX, bare-numbered headings, DEV) ----------------

ESCROW_01 = {
    "id": "m2d-escrow-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "escrow",
    "numbering_scheme": "bare-numbered",
    "title": "SOFTWARE ESCROW AGREEMENT",
    "parties": (
        "Between Meridian Software Inc. (the Depositor), "
        "First Ontario Trust Company (the Escrow Agent), and "
        "Cascade Retail Group Inc. (the Beneficiary)."
    ),
    "preamble": [
        (
            "This Agreement is made on 18 May 2028 between the Depositor, "
            "the Escrow Agent and the Beneficiary. The Beneficiary uses "
            "software supplied by the Depositor in its stores, and the "
            "parties have agreed that a copy of that software will be held "
            "in escrow, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Materials" means the source code of the '
                    "Depositor's retail point-of-sale software, version 4, "
                    "together with the build instructions and user guides "
                    'needed to run it. "Release Event" means any of the '
                    "events listed in section 5.1 below."
                ),
            ],
            number="1.1",
            heading_line="1 Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Depositor will deposit the Materials with the "
                    "Escrow Agent within 14 days after this Agreement is "
                    "signed, on an encrypted drive and in the format set out "
                    "in the schedule. The Escrow Agent will confirm receipt "
                    "in writing within 5 working days."
                ),
            ],
            number="2.1",
            heading_line="2 Deposit of Materials",
            heading="Deposit of Materials",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Depositor will pay the Escrow Agent an annual "
                    "fee of CAD 6,500 for holding the Materials, payable in "
                    "advance on each anniversary of this Agreement. If the "
                    "fee is more than 30 days late, the Escrow Agent may "
                    "charge interest of 1% per month on the unpaid amount."
                ),
            ],
            number="3.1",
            heading_line="3 Fees",
            heading="Fees",
        ),
        clause(
            "term",
            [
                (
                    "4.1 This Agreement starts on the date it is signed and "
                    "will run for three years, ending on 17 May 2031, "
                    "unless it ends earlier under section 4.2 below."
                ),
            ],
            number="4.1",
            heading_line="4 Term and Ending",
            heading="Term and Ending",
        ),
        clause(
            "termination",
            [
                (
                    "4.2 Any party may end this Agreement by giving 90 "
                    "days' written notice to the other parties. If this "
                    "Agreement ends, the Escrow Agent will return the "
                    "Materials to the Depositor within 30 days, unless a "
                    "Release Event has occurred."
                ),
            ],
            number="4.2",
        ),
        clause(
            "delivery",
            [
                (
                    "5.1 On a Release Event, the Escrow Agent will release "
                    "the Materials to the Beneficiary within 10 working days "
                    "after receiving written notice of the event. The "
                    "Beneficiary will use the Materials only to keep its "
                    "stores running, and will not share them with any other "
                    "person."
                ),
            ],
            number="5.1",
            heading_line="5 Release of Materials",
            heading="Release of Materials",
        ),
        clause(
            "confidentiality",
            [
                (
                    "5.2 The Beneficiary will keep the Materials "
                    "confidential after release, will not disclose them to "
                    "any person outside its own staff who need them to keep "
                    "the stores running, and will return or destroy all "
                    "copies when it no longer needs them for that purpose."
                ),
            ],
            number="5.2",
        ),
        clause(
            "liability_cap",
            [
                (
                    "6.1 The Escrow Agent's total liability under this "
                    "Agreement will not exceed the fees paid by the "
                    "Depositor in the 12 months before the claim. The "
                    "Escrow Agent will not be liable for loss of profits or "
                    "other indirect losses."
                ),
            ],
            number="6.1",
            heading_line="6 Liability",
            heading="Liability",
        ),
        clause(
            "indemnity",
            [
                (
                    "6.2 The Depositor will cover the Escrow Agent against "
                    "any losses, costs and legal fees arising from a "
                    "third-party claim that the Materials infringe that "
                    "party's rights, provided the Escrow Agent tells the "
                    "Depositor promptly and lets the Depositor control the "
                    "defence."
                ),
            ],
            number="6.2",
        ),
        clause(
            "governing_law",
            [
                (
                    "7.1 This Agreement is governed by the laws of Ontario. "
                    "The courts of Toronto will have exclusive jurisdiction "
                    "over any dispute arising from this Agreement."
                ),
            ],
            number="7.1",
            heading_line="7 General Terms",
            heading="General Terms",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "7.2 If a dispute arises, the parties will first try to "
                    "resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either party may refer the "
                    "dispute to mediation in Toronto. If mediation fails, "
                    "the dispute will be decided by arbitration in Toronto."
                ),
            ],
            number="7.2",
        ),
        clause(
            "notices",
            [
                (
                    "7.3 Any notice under this Agreement must be in writing "
                    "and sent to the address stated in the schedule, by post "
                    "or email. A notice sent by email will be treated as "
                    "received on the next working day after sending."
                ),
            ],
            number="7.3",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "7.4 This Agreement is the entire agreement between the "
                    "parties about the escrow of the Materials. It replaces "
                    "all earlier discussions and agreements on that subject. "
                    "It can only be changed by a written document signed by "
                    "all three parties."
                ),
            ],
            number="7.4",
        ),
        clause(
            "survival",
            [
                (
                    "7.5 Sections 5.2 (Confidentiality), 6.1 (Limitation of "
                    "Liability) and 6.2 (Indemnity) will continue after this "
                    "Agreement ends. Section 5.2 will continue for two "
                    "years; sections 6.1 and 6.2 will continue without a "
                    "time limit."
                ),
            ],
            number="7.5",
        ),
    ],
    "trailer": [
        "Signed for Meridian Software Inc.: ____________________  Date: __________",
        "Signed for First Ontario Trust Company: ____________________  Date: __________",
        "Signed for Cascade Retail Group Inc.: ____________________  Date: __________",
    ],
}

# --- Contract 5: transportation (PDF, "Clause N." headings, TEST) ----------

TRANSPORTATION_01 = {
    "id": "m2d-transportation-01",
    "split": "test",
    "kind": "pdf",
    "contract_type": "transportation",
    "numbering_scheme": "clause-numbered-period",
    "title": "TRANSPORTATION AGREEMENT",
    "parties": (
        "Between Great Lakes Freight Ltd (the Carrier) and "
        "Prairie Grain Co-op Ltd (the Shipper)."
    ),
    "preamble": [
        (
            "This Agreement is made on 12 May 2028 between the Carrier and "
            "the Shipper. The Shipper grows and sells grain in Manitoba and "
            "has asked the Carrier to carry grain from its elevators to "
            "ports on Lake Superior, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Goods" means grain in bulk, including wheat, '
                    "canola and barley, loaded by the Shipper at its "
                    'elevators. "Load" means one truckload of Goods, up '
                    "to 40 tonnes."
                ),
            ],
            number="1.1",
            heading_line="Clause 1. Definitions",
            heading="Definitions",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Carrier will carry each Load from the Shipper's "
                    "elevator to the port named in the Shipper's booking, "
                    "will keep the Goods dry and secure during carriage, and "
                    "will deliver them within 3 working days after loading, "
                    "unless bad weather closes the road."
                ),
            ],
            number="2.1",
            heading_line="Clause 2. Carriage of Goods",
            heading="Carriage of Goods",
            span_page_break=True,
        ),
        clause(
            "delivery",
            [
                (
                    "2.2 The Shipper will load each truck within 4 hours "
                    "after it arrives at the elevator, and will give the "
                    "Carrier a weighbridge ticket for each Load. The Carrier "
                    "will check the ticket before leaving and will tell the "
                    "Shipper at once if the weight or the Goods look wrong."
                ),
            ],
            number="2.2",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Shipper will pay the Carrier CAD 1,850 for each "
                    "Load carried under this Agreement. The Carrier will send "
                    "one invoice each month listing the Loads carried, and "
                    "the Shipper will pay each invoice within 30 days after "
                    "receiving it."
                ),
            ],
            number="3.1",
            heading_line="Clause 3. Charges",
            heading="Charges",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 If the Shipper pays an invoice more than 30 days "
                    "late, the Carrier may charge interest of 1.5% per month "
                    "on the unpaid amount. The Shipper will also pay the "
                    "Carrier's reasonable costs of collecting any amount "
                    "that remains unpaid for more than 60 days."
                ),
            ],
            number="3.2",
        ),
        clause(
            "warranties",
            [
                (
                    "4.1 The Carrier warrants that its trucks will be "
                    "roadworthy, properly maintained and fit to carry grain, "
                    "and that its drivers will hold the licences the law "
                    "requires. The Carrier will show the Shipper its "
                    "maintenance records when asked."
                ),
            ],
            number="4.1",
            heading_line="Clause 4. Liability",
            heading="Liability",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.2 The Carrier's total liability under this Agreement "
                    "will not exceed CAD 500,000. The Carrier will not be "
                    "liable for loss of profits or other indirect losses. "
                    "This cap will not apply to amounts payable for carriage."
                ),
            ],
            number="4.2",
        ),
        clause(
            "indemnity",
            [
                (
                    "4.3 The Carrier will cover the Shipper against any "
                    "losses, costs and legal fees arising from a third-party "
                    "claim that the Carrier's driving caused injury or "
                    "damage to property, provided the Shipper tells the "
                    "Carrier promptly and lets the Carrier control the "
                    "defence."
                ),
            ],
            number="4.3",
        ),
        clause(
            "force_majeure",
            [
                (
                    "5.1 If a flood, blizzard, wildfire, or government road "
                    "closure stops the Carrier from carrying a Load, the "
                    "Carrier will not be liable for the delay while that "
                    "event continues, provided it tells the Shipper within "
                    "24 hours. If the event lasts more than 14 days, either "
                    "party may end this Agreement under clause 6.2 below."
                ),
            ],
            number="5.1",
            heading_line="Clause 5. Delays Beyond Control",
            heading="Delays Beyond Control",
        ),
        clause(
            "term",
            [
                (
                    "6.1 This Agreement starts on 1 June 2028 and will run "
                    "for one year, ending on 31 May 2029, unless it ends "
                    "earlier under clause 6.2 below."
                ),
            ],
            number="6.1",
            heading_line="Clause 6. Term and Ending",
            heading="Term and Ending",
        ),
        clause(
            "termination",
            [
                (
                    "6.2 Either party may end this Agreement by giving 30 "
                    "days' written notice if the other party fails to carry "
                    "out a material duty and does not fix that failure "
                    "within the notice period. If the Shipper ends this "
                    "Agreement under this clause, it will pay for all Loads "
                    "carried up to the end date."
                ),
            ],
            number="6.2",
        ),
        clause(
            "governing_law",
            [
                (
                    "7.1 This Agreement is governed by the laws of Ontario. "
                    "The courts of Thunder Bay will have exclusive "
                    "jurisdiction over any dispute arising from this "
                    "Agreement."
                ),
            ],
            number="7.1",
            heading_line="Clause 7. General Terms",
            heading="General Terms",
        ),
        clause(
            "notices",
            [
                (
                    "7.2 Any notice under this Agreement must be in writing "
                    "and sent to the address stated in the schedule, by post "
                    "or email. A notice sent by email will be treated as "
                    "received on the next working day after sending."
                ),
            ],
            number="7.2",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "7.3 If a dispute arises, the parties will first try to "
                    "resolve it by negotiation in good faith for 30 days. "
                    "If they cannot agree, either party may refer the "
                    "dispute to mediation in Thunder Bay. If mediation "
                    "fails, the dispute will be decided by arbitration in "
                    "Thunder Bay."
                ),
            ],
            number="7.3",
        ),
        clause(
            "survival",
            [
                (
                    "7.4 Clauses 4.2 (Limitation of Liability), 4.3 "
                    "(Indemnity) and 5.1 (Delays Beyond Control) will "
                    "continue after this Agreement ends. Clauses 4.2 and 4.3 "
                    "will continue without a time limit."
                ),
            ],
            number="7.4",
        ),
    ],
    "trailer": [
        "Signed for Great Lakes Freight Ltd: ____________________  Date: __________",
        "Signed for Prairie Grain Co-op Ltd: ____________________  Date: __________",
    ],
}


# --- Contract 6: loan (PDF, Article numbering, TEST) ------------------------

LOAN_01 = {
    "id": "m2d-loan-01",
    "split": "test",
    "kind": "pdf",
    "contract_type": "loan",
    "numbering_scheme": "article-numbered",
    "title": "LOAN AGREEMENT",
    "parties": (
        "Between Ontario Community Credit Union (the Lender) and "
        "Birchwood Cabinets Ltd (the Borrower)."
    ),
    "preamble": [
        (
            "This Agreement is made on 20 May 2028 between the Lender and "
            "the Borrower. The Borrower makes kitchen cabinets in London, "
            "Ontario, and has asked the Lender for a term loan to buy new "
            "workshop equipment, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    'Article 1.1 "Loan" means the term loan of CAD 250,000 '
                    'made under this Agreement. "Equipment" means the '
                    "woodworking machines listed in the schedule to this "
                    "Agreement."
                ),
            ],
            number="Article 1.1",
            heading_line="Article 1 Definitions",
            heading="Definitions",
        ),
        clause(
            "definitions",
            [
                (
                    'Article 1.2 "Business Day" means a day on which banks '
                    'are open in Toronto. "Default" means any of the '
                    "events listed in article 5.1 below."
                ),
            ],
            number="Article 1.2",
        ),
        clause(
            "payment",
            [
                (
                    "Article 2 The Lender will advance CAD 250,000 to the "
                    "Borrower on 15 June 2028, by transfer to the "
                    "Borrower's account with the Lender, once the Borrower "
                    "has signed this Agreement and given the security "
                    "documents listed in the schedule."
                ),
            ],
            number="Article 2",
            heading_line="Article 2: The Loan",
            heading="The Loan",
            notes="Section clause with its own body, followed by sub-clauses.",
        ),
        clause(
            "payment",
            [
                (
                    "Article 2.1 Interest will accrue on the Loan at 7.5% "
                    "per year, calculated daily on the amount still owed. "
                    "Interest will be payable with each monthly instalment "
                    "under article 3.1 below."
                ),
            ],
            number="Article 2.1",
        ),
        clause(
            "payment",
            [
                (
                    "Article 3.1 The Borrower will repay the Loan in the "
                    "monthly instalments set out in the table below. Each "
                    "instalment is due on the first day of each month, "
                    "starting on 1 July 2028, and will be paid by direct "
                    "debit from the Borrower's account with the Lender."
                ),
            ],
            number="Article 3.1",
            heading_line="Article 3 Repayment",
            heading="Repayment",
            table=[
                ["Monthly instalment", "CAD 5,050"],
                ["Number of instalments", "60"],
                ["Final instalment due", "1 June 2033"],
            ],
        ),
        clause(
            "payment",
            [
                (
                    "Article 3.1(a) If an instalment is more than 14 days "
                    "late, the Borrower will pay interest on the late "
                    "amount at 10% per year from the due date until it is "
                    "paid. The Lender will tell the Borrower in writing "
                    "before charging that higher rate."
                ),
            ],
            number="Article 3.1(a)",
            notes="Sub-clause (a); labelled on its own content (02 §4.2).",
        ),
        clause(
            "payment",
            [
                (
                    "Article 3.2 The Borrower may repay the Loan early, in "
                    "whole or in part, by giving the Lender 30 days' written "
                    "notice. No fee will be charged for early repayment, "
                    "but interest will still be payable up to the date of "
                    "repayment."
                ),
            ],
            number="Article 3.2",
        ),
        clause(
            "warranties",
            [
                (
                    "Article 4.1 The Borrower warrants that the Equipment "
                    "will be kept in good repair, will be insured for its "
                    "full value, and will be used only in the Borrower's "
                    "own business. The Borrower will show the Lender proof "
                    "of insurance when asked."
                ),
            ],
            number="Article 4.1",
            heading_line="Article 4 Equipment",
            heading="Equipment",
        ),
        clause(
            "termination",
            [
                (
                    "Article 5.1 If the Borrower fails to pay an instalment "
                    "within 30 days after its due date, or becomes "
                    "insolvent, the Lender may demand immediate repayment "
                    "of the whole Loan and end this Agreement by written "
                    "notice. The Borrower will then repay the Loan at once, "
                    "together with all interest then due."
                ),
            ],
            number="Article 5.1",
            heading_line="Article 5 Default",
            heading="Default",
        ),
        clause(
            "liability_cap",
            [
                (
                    "Article 5.2 The Lender's total liability under this "
                    "Agreement will not exceed the fees and interest paid "
                    "by the Borrower in the 12 months before the claim. "
                    "The Lender will not be liable for loss of profits or "
                    "other indirect losses."
                ),
            ],
            number="Article 5.2",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Article 6.1 Each party will keep the other party's "
                    "financial information confidential, will not share it "
                    "with anyone outside its own staff who need it for this "
                    "Agreement, and will continue to do so for two years "
                    "after this Agreement ends."
                ),
            ],
            number="Article 6.1",
            heading_line="Article 6 General Terms",
            heading="General Terms",
        ),
        clause(
            "assignment",
            [
                (
                    "Article 6.2 Neither party may assign its rights or "
                    "duties under this Agreement to any other person without "
                    "the other party's written consent, except that the "
                    "Lender may assign to another credit union in Ontario. "
                    "If the Borrower's ownership changes, the Lender may "
                    "demand repayment under article 5.1 above."
                ),
            ],
            number="Article 6.2",
        ),
        clause(
            "governing_law",
            [
                (
                    "Article 6.3 This Agreement is governed by the laws of "
                    "Ontario. The courts of London, Ontario, will have "
                    "exclusive jurisdiction over any dispute arising from "
                    "this Agreement."
                ),
            ],
            number="Article 6.3",
        ),
        clause(
            "notices",
            [
                (
                    "Article 6.4 Any notice under this Agreement must be in "
                    "writing and sent to the address stated in the schedule, "
                    "by post or email. A notice sent by email will be "
                    "treated as received on the next working day after "
                    "sending."
                ),
            ],
            number="Article 6.4",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "Article 6.5 If a dispute arises, the parties will first "
                    "try to resolve it by negotiation in good faith for 30 "
                    "days. If they cannot agree, either party may refer the "
                    "dispute to mediation in London, Ontario. If mediation "
                    "fails, the dispute will be decided by arbitration in "
                    "London, Ontario."
                ),
            ],
            number="Article 6.5",
        ),
    ],
    "trailer": [
        "Signed for Ontario Community Credit Union: ____________________  Date: __________",
        "Signed for Birchwood Cabinets Ltd: ____________________  Date: __________",
    ],
}

# --- Contract 7: settlement (PDF, lowercase lettered sections, TEST) -------

SETTLEMENT_01 = {
    "id": "m2d-settlement-01",
    "split": "test",
    "kind": "pdf",
    "contract_type": "settlement",
    "numbering_scheme": "lettered-lower",
    "title": "SETTLEMENT AGREEMENT",
    "parties": (
        "Between Harbourview Condominium Corporation No. 42 "
        "(the Condo Corp) and Elena Marchetti (the Owner)."
    ),
    "preamble": [
        (
            "This Agreement is made on 25 May 2028 between the Condo Corp "
            "and the Owner. The Owner claimed that water leaking from a "
            "shared pipe damaged her unit, and the Condo Corp denied "
            "responsibility. The parties have agreed to settle that "
            "dispute, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    'a.1 "Claim" means the Owner\'s claim for damage to her '
                    "unit, including the cost of repairs, temporary "
                    "accommodation and lost rent, as described in her letter "
                    "of 3 March 2028."
                ),
            ],
            number="a.1",
            heading_line="a. Definitions",
            heading="Definitions",
        ),
        clause(
            "definitions",
            [
                (
                    'a.2 "Release" means the release given in section c.1 '
                    'below. "Settlement Sum" means the sum of CAD 38,000 '
                    "payable under section b.1 below."
                ),
            ],
            number="a.2",
        ),
        clause(
            "payment",
            [
                (
                    "b.1 The Condo Corp will pay the Owner the Settlement "
                    "Sum of CAD 38,000 in two instalments: CAD 19,000 within "
                    "14 days after this Agreement is signed, and CAD 19,000 "
                    "within 60 days after that date, by transfer to the "
                    "Owner's bank account."
                ),
            ],
            number="b.1",
            heading_line="b. Payment",
            heading="Payment",
        ),
        clause(
            "payment",
            [
                (
                    "b.2 If an instalment is more than 14 days late, the "
                    "Condo Corp will pay interest of 1% per month on the "
                    "unpaid amount from the due date until it is paid. The "
                    "Owner will tell the Condo Corp in writing before "
                    "charging that interest."
                ),
            ],
            number="b.2",
        ),
        clause(
            "other",
            [
                (
                    "c.1 On receipt of the first instalment under section "
                    "b.1, the Owner will release the Condo Corp from the "
                    "Claim, and from any other claim arising from the same "
                    "leak. This release will cover the Condo Corp, its "
                    "directors, its property manager and its insurers."
                ),
            ],
            number="c.1",
            heading_line="c. Release",
            heading="Release",
            ambiguous=True,
            notes=(
                "A release of claims fits no taxonomy label; one clause, "
                "low confidence (02 §4.4)."
            ),
        ),
        clause(
            "confidentiality",
            [
                (
                    "d.1 Each party will keep the terms of this Agreement "
                    "confidential, will not share them with anyone except "
                    "its lawyers, insurers and accountants, and will not "
                    "discuss the Claim with any other unit owner. This duty "
                    "will continue for three years after this Agreement is "
                    "signed."
                ),
            ],
            number="d.1",
            heading_line="d. Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "data_protection",
            [
                (
                    "e.1 Each party will keep the other party's personal "
                    "information shared during the dispute, including "
                    "addresses, phone numbers and bank details, secure, "
                    "will use it only for this settlement, and will delete "
                    "it within 90 days after the Settlement Sum is paid in "
                    "full."
                ),
            ],
            number="e.1",
            heading_line="e. Personal Information",
            heading="Personal Information",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "f.1 This Agreement is the entire agreement between the "
                    "parties about the Claim. It replaces all earlier "
                    "discussions and agreements on that subject. It can only "
                    "be changed by a written document signed by both parties."
                ),
            ],
            number="f.1",
            heading_line="f. Final Terms",
            heading="Final Terms",
        ),
        clause(
            "governing_law",
            [
                (
                    "f.2 This Agreement is governed by the laws of Ontario. "
                    "The courts of Toronto will have exclusive jurisdiction "
                    "over any dispute arising from this Agreement."
                ),
            ],
            number="f.2",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "f.3 If a dispute arises under this Agreement, the "
                    "parties will first try to resolve it by negotiation in "
                    "good faith for 30 days. If they cannot agree, either "
                    "party may refer the dispute to mediation in Toronto. "
                    "If mediation fails, the dispute will be decided by "
                    "arbitration in Toronto."
                ),
            ],
            number="f.3",
        ),
        clause(
            "term",
            [
                (
                    "f.4 This Agreement takes effect on the date it is "
                    "signed and will end when the Settlement Sum is paid in "
                    "full and the Release in section c.1 has been given, "
                    "unless it ends earlier under section f.5 below."
                ),
            ],
            number="f.4",
        ),
        clause(
            "termination",
            [
                (
                    "f.5 If the Condo Corp fails to pay an instalment within "
                    "30 days after its due date, the Owner may end this "
                    "Agreement by written notice, the Release in section c.1 "
                    "will have no effect, and the Owner may pursue the "
                    "Claim as if this Agreement had never been made."
                ),
            ],
            number="f.5",
        ),
        clause(
            "notices",
            [
                (
                    "f.6 Any notice under this Agreement must be in writing "
                    "and sent to the address stated in the schedule, by post "
                    "or email. A notice sent by email will be treated as "
                    "received on the next working day after sending."
                ),
            ],
            number="f.6",
        ),
        clause(
            "survival",
            [
                (
                    "g.1 The payment duties in section b, the Release in "
                    "section c.1, the confidentiality duty in section d.1 "
                    "and the personal information duty in section e.1 will "
                    "continue after this Agreement ends. The confidentiality "
                    "duty will continue for three years; the other duties "
                    "will continue without a time limit."
                ),
            ],
            number="g.1",
            heading_line="g. Closing Notes",
            heading="Closing Notes",
            notes=(
                "Heading is 'Closing Notes'; the body only lists duties "
                "that continue, so the label is survival on the body "
                "(02 §3.4 — the heading is a hint, the body decides)."
            ),
        ),
    ],
    "trailer": [
        "Signed for Harbourview Condominium Corporation No. 42: ____________________  Date: __________",
        "Signed by Elena Marchetti: ____________________  Date: __________",
    ],
}


# --- Contract 8: agency (DOCX, mixed "Clause N:" + unnumbered, TEST) -------

AGENCY_01 = {
    "id": "m2d-agency-01",
    "split": "test",
    "kind": "docx",
    "contract_type": "agency",
    "numbering_scheme": "mixed",
    "title": "MARKETING AGENCY AGREEMENT",
    "parties": (
        "Between Northern Lights Tourism Board (the Principal) and "
        "Voyage Marketing Group Inc. (the Agent)."
    ),
    "preamble": [
        (
            "This Agreement is made on 28 May 2028 between the Principal "
            "and the Agent. The Principal promotes tourism in northern "
            "Ontario and has asked the Agent to market its destinations in "
            "the United Kingdom, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "delivery",
            [
                (
                    "1.1 The Principal appoints the Agent as its sole "
                    "marketing agent in the United Kingdom. The Agent will "
                    "promote the Principal's destinations through travel "
                    "trade shows, online campaigns and press trips, and will "
                    "give the Principal a written report each quarter on "
                    "the work done and the results achieved."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Appointment",
            heading="Appointment",
        ),
        clause(
            "non_solicitation",
            [
                (
                    "1.2 While this Agreement is in force, the Agent will "
                    "not promote any other Canadian province or territory "
                    "as a tourist destination in the United Kingdom, and "
                    "will not employ any person who worked for the "
                    "Principal on this marketing work without the "
                    "Principal's written consent."
                ),
            ],
            number="1.2",
        ),
        clause(
            "payment",
            [
                (
                    "2.1 The Principal will pay the Agent commission of 12% "
                    "on all bookings made through the Agent's campaigns, as "
                    "set out in the table below. Commission will be paid "
                    "within 30 days after the end of each quarter, with a "
                    "statement showing the bookings and the commission due."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Commission",
            heading="Commission",
            table=[
                ["Commission rate", "12% of booking value"],
                ["Payment", "Within 30 days after each quarter"],
                ["Reporting", "Quarterly statement with each payment"],
            ],
        ),
        clause(
            "payment",
            [
                (
                    "2.2 The Principal will reimburse the Agent's reasonable "
                    "travel and trade-show expenses, up to CAD 25,000 in "
                    "each year of this Agreement. The Agent will send "
                    "receipts with each claim, and the Principal will pay "
                    "each claim within 30 days after receiving it."
                ),
            ],
            number="2.2",
        ),
        clause(
            "term",
            [
                (
                    "3.1 This Agreement starts on 1 July 2028 and will run "
                    "for two years, ending on 30 June 2030, unless it ends "
                    "earlier under clause 4.1 below."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Term and Renewal",
            heading="Term and Renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "3.2 At the end of the two-year period, this Agreement "
                    "will renew automatically for further periods of one "
                    "year each, unless either party gives at least 60 "
                    "days' written notice before the renewal date that it "
                    "does not wish to renew."
                ),
            ],
            number="3.2",
        ),
        clause(
            "termination",
            [
                (
                    "4.1 Either party may end this Agreement by giving 60 "
                    "days' written notice if the other party fails to carry "
                    "out a material duty and does not fix that failure "
                    "within the notice period. If the Principal ends this "
                    "Agreement under this clause, it will pay all commission "
                    "earned up to the end date."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Ending the Agreement",
            heading="Ending the Agreement",
        ),
        clause(
            "ip",
            [
                (
                    "All marketing material created by the Agent for the "
                    "Principal, including brochures, photographs and videos, "
                    "will belong to the Principal as soon as it is created. "
                    "The Agent will give the Principal the original files "
                    "and will not use the material for any other client."
                ),
            ],
            heading_line="Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Each party will keep the other party's visitor numbers, "
                    "marketing plans and contract terms confidential, will "
                    "not share them with anyone outside its own staff who "
                    "need them for this Agreement, and will continue to do "
                    "so for two years after this Agreement ends."
                ),
            ],
            heading_line="Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "assignment",
            [
                (
                    "Neither party may assign its rights or duties under "
                    "this Agreement to any other person without the other "
                    "party's written consent, except that the Agent may "
                    "assign to a company in the same group. If the "
                    "Principal's ownership changes, the Agent may end this "
                    "Agreement by giving 30 days' notice."
                ),
            ],
            heading_line="Assignment",
            heading="Assignment",
        ),
        clause(
            "governing_law",
            [
                (
                    "This Agreement is governed by the laws of Ontario. The "
                    "courts of Toronto will have exclusive jurisdiction over "
                    "any dispute arising from this Agreement."
                ),
            ],
            heading_line="Governing Law",
            heading="Governing Law",
        ),
        clause(
            "other",
            [
                (
                    "The Agent's team will meet the Principal's marketing "
                    "manager by video call once each month, and in person "
                    "in Toronto twice each year. The Agent will keep notes "
                    "of each meeting and will send a copy to the Principal "
                    "within 5 working days."
                ),
            ],
            heading_line="General Notes",
            heading="General Notes",
            ambiguous=True,
        ),
        clause(
            "notices",
            [
                (
                    "Any notice under this Agreement must be in writing and "
                    "sent to the address stated in the schedule, by post or "
                    "email. A notice sent by email will be treated as "
                    "received on the next working day after sending."
                ),
            ],
            heading_line="Notices",
            heading="Notices",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "This Agreement is the entire agreement between the "
                    "parties about the marketing of the Principal's "
                    "destinations in the United Kingdom. It replaces all "
                    "earlier discussions and agreements on that subject. It "
                    "can only be changed by a written document signed by "
                    "both parties."
                ),
            ],
            heading_line="Entire Agreement",
            heading="Entire Agreement",
        ),
    ],
    "trailer": [
        "Signed for Northern Lights Tourism Board: ____________________  Date: __________",
        "Signed for Voyage Marketing Group Inc.: ____________________  Date: __________",
    ],
}


CONTRACTS = [
    EMPLOYMENT_01,
    CONSTRUCTION_01,
    PUBLISHING_01,
    ESCROW_01,
    TRANSPORTATION_01,
    LOAN_01,
    SETTLEMENT_01,
    AGENCY_01,
]


def build_pdf(
    contract: dict, clauses: list[dict]
) -> tuple[bytes, list[list[tuple[int | None, str]]]]:
    """Render a contract to PDF: one reportlab page per laid-out page.

    Pagination fills each page with whole clause blocks (a section
    heading stays with its clause) except a clause flagged
    ``span_page_break``, which is split at its midpoint across two
    pages. Trailer lines (signatures — not clauses, v0.2 §3.2) render
    last as their own block.

    Returns (pdf_bytes, page_layout) where page_layout is a list of
    pages and each page is a list of (clause_index or None for
    preamble/trailer, line) pairs, so expected text can reproduce the
    page-break position.
    """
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
    """Render a contract to DOCX: title, parties, preamble, then clauses.

    A clause with a table gets a real python-docx table in body order,
    so the M1 extractor flattens it as ``cell | cell`` rows. Trailer
    paragraphs (signatures — not clauses, v0.2 §3.2) render last.
    """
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
            for row, values in zip(table.rows, c["table"]):
                for cell, value in zip(row.cells, values):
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
    page break inside a clause appears as ``"\\n\\n"``). This is the same
    convention as the M2 offset system (``join_pages`` in the segmentation
    module) — written out here in full so the dataset builder never
    imports segmentation code to compute expectations.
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
    where a page break falls inside the clause (page text's trailing
    newline plus the page separator), and a trailing ``"\\n"`` after the
    last line. DOCX: body parts joined by ``"\\n\\n"``.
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

    Document text is the joined page texts (see ``join_page_texts``).
    Each expected clause text must occur exactly once; spans must be in
    document order and non-overlapping. Any violation fails generation.

    Spans are trimmed to non-whitespace content: the stored span is
    ``text[start:end]`` with no leading/trailing whitespace, so an exact
    match tests boundary detection rather than a whitespace convention.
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
        # Trim trailing whitespace (the PDF line terminator) from the span.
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
                # No parent-span annotation exists in this dataset
                # version (see module docstring); hierarchy is carried
                # by parent_number.
                "parent_clause_id": None,
                "classification_confidence": c["classification_confidence"],
                "taxonomy_version": TAXONOMY_VERSION,
                "schema_version": SCHEMA_VERSION,
                "annotator": (
                    "m2d-eval-1 dataset generator (machine-authored synthetic gold)"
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


def main() -> None:
    from app.services.extraction import parse_document

    OUT.mkdir(parents=True, exist_ok=True)
    total_clauses = 0
    for contract in CONTRACTS:
        filename = f"{contract['id']}.{'pdf' if contract['kind'] == 'pdf' else 'docx'}"
        page_layout = None
        clauses = contract["clauses"]
        if contract["kind"] == "pdf":
            data, page_layout = build_pdf(contract, clauses)
            mime = "application/pdf"
        else:
            data = build_docx(contract, clauses)
            mime = (
                "application/vnd.openxmlformats-officedocument.wordprocessingml"
                ".document"
            )
        result = parse_document(data, mime)
        entries, doc_text = compute_expected(
            contract, clauses, result.pages, page_layout
        )
        path = OUT / filename
        path.write_bytes(data)
        MANIFEST["contracts"][contract["id"]] = {
            "filename": filename,
            "split": contract["split"],
            "contract_type": contract["contract_type"],
            "kind": contract["kind"],
            "numbering_scheme": contract["numbering_scheme"],
            "sha256": sha256(data),
            "size_bytes": len(data),
            "page_count": result.page_count,
            "document_text_sha256": sha256(doc_text.encode("utf-8")),
            "clauses": entries,
        }
        MANIFEST["splits"][contract["split"]].append(contract["id"])
        total_clauses += len(entries)
        spanning = [e["id"] for e in entries if e["start_page"] != e["end_page"]]
        print(
            f"{filename}: {len(data)} bytes, {result.page_count} pages, "
            f"{len(entries)} clauses"
            + (f", spanning page break: {spanning}" if spanning else "")
        )
        for idx, c in enumerate(clauses):
            if c.get("span_page_break"):
                entry = entries[idx]
                if entry["start_page"] == entry["end_page"]:
                    raise SystemExit(
                        f"{contract['id']}: clause {c['number']} was flagged "
                        "span_page_break but does not span a page break."
                    )

    manifest_path = OUT / "manifest.json"
    manifest_path.write_text(
        json.dumps(MANIFEST, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        f"wrote {manifest_path}: {len(CONTRACTS)} contracts, "
        f"{total_clauses} clauses, "
        f"{len(MANIFEST['splits']['dev'])} dev + "
        f"{len(MANIFEST['splits']['test'])} test"
    )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Generate the M2-C evaluation dataset (``m2c-eval-1``).

Synthetic-only, deterministic, no external data. This is a THIRD
authoring voice, separate from both ``m2a-eval-1``
(scripts/generate-m2-eval-dataset.py) and ``m2b-eval-1``
(scripts/generate-m2b-eval-dataset.py): fresh invented parties,
terms, amounts, dates and governing law (Australian companies,
amounts in AUD, dates in 2028, New South Wales governing law --
M2-A used England and Wales, M2-B used Pakistan, PKR, 2027 dates);
fresh clause bodies written for this dataset in a different
drafter's voice (the operative verb is "must" throughout, amounts
are stated in words and figures, cross-references read "clause
4.2" rather than "Article 4.2" or "paragraph 4.2"); new contract
types (franchise, joint venture, SaaS subscription, lease,
manufacturing, research collaboration, sponsorship, warehousing --
none of these appeared in the earlier corpora); and different
numbering schemes, heading styles and section orderings.

Numbering schemes used here (one per contract, recorded as
``numbering_scheme`` in the manifest so the baseline report can
break results down per style):

- ``lettered-upper`` -- ``A.`` / ``B.`` sections with ``A.1`` and
  ``A.1(a)`` sub-clauses (franchise; a known-weak structure --
  the frozen rules detected no boundary at all in the M2-B
  lettered contract).
- ``section-numbered`` -- ``Section 1. Definitions`` headings with
  ``1.1`` / ``1.1(a)`` sub-clauses (joint venture).
- ``title-case-unnumbered`` -- title-case section headings with no
  number at all, mixed with a numbered closing section (SaaS
  subscription, DOCX flowing text; the unnumbered headings are a
  known-weak structure -- the frozen rules absorb them).
- ``clause-numbered-period`` -- ``Clause 1. Premises`` headings
  with ``1.1`` sub-clauses (lease).
- ``bare-numbered`` -- ``1 Definitions`` headings with no trailing
  period (manufacturing, DOCX flowing text).
- ``article-numbered`` -- ``Article 1`` headings with ``Article
  1.1`` sub-clauses (research collaboration).
- ``lettered-lower`` -- ``a.`` / ``b.`` sections with ``a.1``
  sub-clauses (sponsorship; the lowercase variant of the
  known-weak lettered scheme).
- ``mixed`` -- ``Clause N:`` headings plus title-case unnumbered
  sections in the same document (warehousing, DOCX flowing text).

Known-weak structures are included deliberately, because the
corpus must measure them: lettered sections (upper- and
lowercase), title-case unnumbered headings, section headings that
carry their own operative text (a section-body clause followed by
sub-clauses), nested clauses with parent-child relationships,
preambles, definitions, signature blocks, tables inside clauses,
clauses spanning a PDF page break, and flowing DOCX contracts.
Every such clause is authored independently here -- no M2-B
failing clause is copied verbatim.

Authoring method (same as M2-A/M2-B, non-negotiable): each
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

Determinism follows the M1/M2-A/M2-B generator pattern: PDF
creation dates and document IDs are pinned by length-preserving
replacement, DOCX zips are rewritten with fixed entry timestamps.
Generate twice and the bytes (and SHA-256s) are identical.

Output: ``backend/tests/fixtures/m2c-eval/`` -- one file per
contract plus ``manifest.json`` (SHA-256, page counts,
document-text SHA-256, expected clauses with offsets, split
assignment). Generated files are committed, never hand-edited;
fix this script and regenerate.

Splits (contract-level only, AGENTS.md rule 12): DEV contracts
are for rule development by workstream B; TEST contracts are the
final untouched evaluation material. Each split holds 4 contracts
and covers all 21 taxonomy labels.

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
``m2c-eval-1``. See docs/m2/08-evaluation-m2c.md SS1 for the
freeze snapshot, corpus provenance, baseline results and
thresholds.

Usage: ``backend/.venv/bin/python scripts/generate-m2c-eval-dataset.py``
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
OUT = BACKEND / "tests" / "fixtures" / "m2c-eval"

sys.path.insert(0, str(BACKEND))

DATASET_VERSION = "m2c-eval-1"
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
    "annotator": "m2c-eval-1 dataset generator (machine-authored synthetic gold)",
    "review_status": (
        "unreviewed — D-10 expert review still open; annotations are "
        "provisional, not legally validated (02 §5)."
    ),
    "provenance": (
        "Entirely synthetic invented text, authored in "
        "scripts/generate-m2c-eval-dataset.py as a third authoring "
        "voice, separate from m2a-eval-1 and m2b-eval-1 (docs/m2/08 "
        "§1.2): fresh invented parties (Australian companies), AUD "
        "amounts, 2028 dates, New South Wales governing law; fresh "
        "clause bodies in a 'must' drafter's voice; new contract "
        "types (franchise, joint venture, SaaS subscription, lease, "
        "manufacturing, research collaboration, sponsorship, "
        "warehousing); numbering schemes lettered-upper, "
        "section-numbered, title-case-unnumbered (mixed with a "
        "numbered closing section), clause-numbered-period, "
        "bare-numbered, article-numbered, lettered-lower, and mixed. "
        "No external dataset, no real contracts, no real names."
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
# authoring, as in M2-B): number is the clause's own number as it
# appears at the start of its first body paragraph ("A.1", "1.1",
# "a.1", "Article 1.1", "Section 1.1", or None for an unnumbered
# clause); heading_line is the exact section-heading line rendered
# before the body, carried only on the first clause of a section
# (02 §3.3); heading is the heading text for the manifest. A section
# with body text of its own plus sub-clauses is a clause for the
# section body (number "B" / "Article 4") followed by the
# sub-clause records ("B.1", "Article 4.1").
# ---------------------------------------------------------------------------


def _parent_number(number: str | None) -> str | None:
    """Parent section number for a clause number (v0.2 §3.5).

    "Article 2.2(a)" -> "2.2"; "Section 1.1(a)" -> "1.1"; "A.1" ->
    "A"; "a.1" -> "a"; "B.1(a)" -> "B.1"; "3.1" -> "3";
    "Article 4" / "B" / None -> None.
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


# --- Contract 1: franchise (PDF, lettered sections A./B., DEV) -------------

FRANCHISE_01 = {
    "id": "m2c-franchise-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "franchise",
    "numbering_scheme": "lettered-upper",
    "title": "FRANCHISE AGREEMENT",
    "parties": (
        "Between Harbour City Coffee Co Pty Ltd (the Franchisor) and "
        "Blue Mountains Cafe Holdings Pty Ltd (the Franchisee)."
    ),
    "preamble": [
        (
            "This Agreement is made on 14 March 2028 between the Franchisor "
            "and the Franchisee. The Franchisor operates a chain of coffee "
            "houses under the Harbour City name and has agreed to grant the "
            "Franchisee a franchise to operate one coffee house at Katoomba, "
            "on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    'A.1 "Franchise System" means the system developed by the '
                    "Franchisor for operating a coffee house, including the "
                    "recipes, the store layout, the staff training program and "
                    "the operations manual supplied under clause B.2."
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
                    'A.2 "Territory" means the suburb of Katoomba and the '
                    "surrounding area within a radius of five kilometres from "
                    "the Katoomba store, as shown on the map in Schedule 1."
                ),
            ],
            number="A.2",
        ),
        clause(
            "ip",
            [
                (
                    "B. The Franchisor grants the Franchisee the right to "
                    "operate a coffee house in the Territory under the Harbour "
                    "City name and trade marks, and to use the Franchise System, "
                    "for the term of this Agreement and on the terms set out below."
                ),
            ],
            number="B",
            heading_line="B. Grant of Franchise",
            heading="Grant of Franchise",
            notes="Section clause with its own body, followed by sub-clauses.",
        ),
        clause(
            "ip",
            [
                (
                    "B.1 The Franchisee must use the Harbour City trade marks "
                    "only in connection with the Katoomba store, only in the "
                    "form shown in the operations manual, and must not use them "
                    "for any other business or in any way that harms their reputation."
                ),
            ],
            number="B.1",
        ),
        clause(
            "ip",
            [
                (
                    "B.1(a) The Franchisee must display the trade marks on the "
                    "storefront and on all menus, and must remove them within "
                    "fourteen days after this Agreement ends."
                ),
            ],
            number="B.1(a)",
            notes="Sub-clause (a); labelled on its own content (02 §4.2).",
        ),
        clause(
            "delivery",
            [
                (
                    "B.2 The Franchisor must deliver the operations manual to "
                    "the Franchisee before the store opens, must train the "
                    "Franchisee and up to four staff members for two weeks, and "
                    "must supply the opening stock of branded cups and packaging."
                ),
            ],
            number="B.2",
        ),
        clause(
            "payment",
            [
                (
                    "C.1 The Franchisee must pay the Franchisor an initial "
                    "franchise fee of eighty-five thousand Australian dollars "
                    "(AUD 85,000) in the instalments set out in the table below. "
                    "Each instalment is due on the date stated, and the store "
                    "must not open until the first instalment has been paid in full."
                ),
            ],
            number="C.1",
            heading_line="C. Fees",
            heading="Fees",
            table=[
                ["Instalment", "Amount (AUD)", "Due date"],
                ["First instalment", "45,000", "1 April 2028"],
                ["Second instalment", "40,000", "1 May 2028"],
            ],
            span_page_break=True,
        ),
        clause(
            "payment",
            [
                (
                    "C.2 The Franchisee must also pay a royalty of six per cent "
                    "of gross sales each month, and a marketing levy of two per "
                    "cent of gross sales each month, within fourteen days after "
                    "the end of each month, together with a statement of sales."
                ),
            ],
            number="C.2",
        ),
        clause(
            "term",
            [
                (
                    "D.1 This Agreement starts on the date it is signed by both "
                    "parties and continues for ten years from the date the Katoomba "
                    "store first opens to the public, unless it ends earlier under "
                    "clause G.1."
                ),
            ],
            number="D.1",
            heading_line="D. Term and Renewal",
            heading="Term and Renewal",
            secondary="renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "D.2 The Franchisee may renew this Agreement for a further "
                    "five years by giving written notice at least six months "
                    "before the end of the ten-year term, provided the Franchisee "
                    "has complied with this Agreement and has paid all fees due."
                ),
            ],
            number="D.2",
            secondary="term",
        ),
        clause(
            "warranties",
            [
                (
                    "E.1 The Franchisor warrants that it owns the Harbour City "
                    "trade marks or has the right to license them, and that the "
                    "Franchise System as described in the operations manual is "
                    "fit for operating a coffee house in the Territory."
                ),
            ],
            number="E.1",
            heading_line="E. Warranties",
            heading="Warranties",
        ),
        clause(
            "confidentiality",
            [
                (
                    "F.1 Each party must keep the other party's confidential "
                    "information secret, must use it only for the purposes of "
                    "this Agreement, and must not disclose it to any person "
                    "other than its own staff and advisers who need to know it. "
                    "The duty in this clause continues for three years after "
                    "this Agreement ends."
                ),
            ],
            number="F.1",
            heading_line="F. Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "termination",
            [
                (
                    "G.1 Either party may end this Agreement at once by written "
                    "notice if the other party breaks a material term of this "
                    "Agreement and does not put it right within thirty days "
                    "after being told to do so, or discloses the operations "
                    "manual to a competitor."
                ),
            ],
            number="G.1",
            heading_line="G. Termination",
            heading="Termination",
            secondary="term",
        ),
    ],
    "trailer": [
        "Signed for Harbour City Coffee Co Pty Ltd: ________________________ Date: __________",
        "Signed for Blue Mountains Cafe Holdings Pty Ltd: ________________________ Date: __________",
    ],
}

# --- Contract 2: SaaS subscription (DOCX, title-case unnumbered + numbered close, DEV) ---

SAAS_01 = {
    "id": "m2c-saas-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "saas",
    "numbering_scheme": "title-case-unnumbered",
    "title": "SOFTWARE AS A SERVICE SUBSCRIPTION AGREEMENT",
    "parties": (
        "Between Sydney Harbour Software Pty Ltd (the Provider) and "
        "Melbourne Retail Group Pty Ltd (the Customer)."
    ),
    "preamble": [
        (
            "This Agreement is made on 3 April 2028 between the Provider "
            "and the Customer. The Provider operates the HarbourStock "
            "inventory platform and has agreed to supply it to the Customer "
            "as a hosted service, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "delivery",
            [
                (
                    "The Provider must make the HarbourStock platform available "
                    "to the Customer over the internet from the start date, "
                    "must give the Customer administrator accounts for up to "
                    "twenty-five users, and must provide online help and "
                    "training videos for those users."
                ),
            ],
            heading_line="Service Description",
            heading="Service Description",
        ),
        clause(
            "payment",
            [
                (
                    "The Customer must pay a subscription fee of four thousand "
                    "two hundred Australian dollars (AUD 4,200) per month, in "
                    "advance on the first day of each month, by direct debit "
                    "from the account the Customer has nominated."
                ),
            ],
            heading_line="Subscription Fees",
            heading="Subscription Fees",
        ),
        clause(
            "data_protection",
            [
                (
                    "The Provider must process the Customer's personal data "
                    "only as the Customer instructs, must keep that data secure "
                    "against unauthorised access, must tell the Customer within "
                    "seventy-two hours after discovering a data breach, and must "
                    "delete the data within thirty days after this Agreement ends."
                ),
            ],
            heading_line="Customer Data",
            heading="Customer Data",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Each party must keep the other party's confidential "
                    "information secret, must use it only for the purposes of "
                    "this Agreement, and must not disclose it to any person "
                    "other than its own staff and advisers who need to know it."
                ),
            ],
            heading_line="Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "ip",
            [
                (
                    "The Provider owns the HarbourStock platform and all "
                    "intellectual property in it. Nothing in this Agreement "
                    "transfers any ownership to the Customer, and the Customer "
                    "must not copy, reverse-engineer or resell the platform."
                ),
            ],
            heading_line="Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "delivery",
            [
                (
                    "The Provider must keep the platform available for at least "
                    "ninety-nine and a half per cent of each month, measured "
                    "excluding planned maintenance notified at least seven days "
                    "in advance. If availability falls below that level in any "
                    "month, the Customer receives a service credit of ten per "
                    "cent of that month's fee."
                ),
            ],
            heading_line="Service Availability",
            heading="Service Availability",
        ),
        clause(
            "term",
            [
                (
                    "This Agreement starts on the date it is signed by both "
                    "parties and continues for twelve months, unless it ends "
                    "earlier under the Termination section below."
                ),
            ],
            heading_line="Term",
            heading="Term",
        ),
        clause(
            "renewal",
            [
                (
                    "At the end of the twelve-month period, this Agreement "
                    "renews automatically for further periods of twelve months "
                    "each, unless either party gives at least thirty days' "
                    "written notice before the renewal date that it does not "
                    "wish to renew."
                ),
            ],
            heading_line="Renewal",
            heading="Renewal",
            secondary="term",
        ),
        clause(
            "termination",
            [
                (
                    "Either party may end this Agreement at once by written "
                    "notice if the other party breaks a material term and does "
                    "not put it right within fourteen days after being told to "
                    "do so, or becomes insolvent."
                ),
            ],
            heading_line="Termination",
            heading="Termination",
        ),
        clause(
            "liability_cap",
            [
                (
                    "Each party's total liability under this Agreement is "
                    "limited to the subscription fees paid by the Customer in "
                    "the twelve months before the claim, and neither party is "
                    "liable for loss of profits or indirect losses."
                ),
            ],
            heading_line="Limitation of Liability",
            heading="Limitation of Liability",
        ),
        clause(
            "other",
            [
                (
                    "General notes: the parties will speak each month while "
                    "this Agreement runs, will share usage figures by email, "
                    "and will keep a shared list of feature requests. Either "
                    "party may raise a point for discussion at any monthly call."
                ),
            ],
            heading_line="General Notes",
            heading="General Notes",
            ambiguous=True,
        ),
        clause(
            "governing_law",
            [
                (
                    "This Agreement is governed by the laws of New South Wales, "
                    "and the courts of Sydney have exclusive jurisdiction over "
                    "any dispute arising from it."
                ),
            ],
            heading_line="Governing Law",
            heading="Governing Law",
        ),
        clause(
            "assignment",
            [
                (
                    "1.1 Neither party may assign its rights or duties under "
                    "this Agreement to any other person without the other "
                    "party's written consent, except to a company in the same "
                    "group on written notice."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: General Provisions",
            heading="General Provisions",
        ),
        clause(
            "notices",
            [
                (
                    "1.2 Any notice under this Agreement must be in writing and "
                    "sent by email to the address the other party has notified. "
                    "A notice sent by email is treated as received on the next "
                    "working day after sending."
                ),
            ],
            number="1.2",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "1.3 This Agreement is the entire agreement between the "
                    "parties about the HarbourStock platform. It replaces all "
                    "earlier discussions on that subject, and it can only be "
                    "changed by a written document signed by both parties."
                ),
            ],
            number="1.3",
        ),
    ],
    "trailer": [
        "Signed for Sydney Harbour Software Pty Ltd: ________________________ Date: __________",
        "Signed for Melbourne Retail Group Pty Ltd: ________________________ Date: __________",
    ],
}

# --- Contract 3: manufacturing (DOCX, bare-numbered headings, DEV) ---------

MANUFACTURING_01 = {
    "id": "m2c-manufacturing-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "manufacturing",
    "numbering_scheme": "bare-numbered",
    "title": "MANUFACTURING AND SUPPLY AGREEMENT",
    "parties": (
        "Between Geelong Precision Parts Pty Ltd (the Manufacturer) and "
        "Brisbane Agricultural Machinery Pty Ltd (the Customer)."
    ),
    "preamble": [
        (
            "This Agreement is made on 21 May 2028 between the Manufacturer "
            "and the Customer. The Manufacturer will make precision steel "
            "components for the Customer's harvesting machines, on the terms "
            "set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Components" means the precision steel components '
                    "described in Schedule 1, in the sizes and tolerances "
                    "stated there."
                ),
            ],
            number="1.1",
            heading_line="1 Definitions",
            heading="Definitions",
        ),
        clause(
            "definitions",
            [
                (
                    '1.2 "Specifications" means the drawings and technical '
                    "requirements supplied by the Customer and accepted by the "
                    "Manufacturer in writing before production begins."
                ),
            ],
            number="1.2",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Manufacturer must make the Components to the "
                    "Specifications, using materials of the grade stated in "
                    "Schedule 1, and must keep records of each production batch "
                    "for at least three years after delivery."
                ),
            ],
            number="2.1",
            heading_line="2 Manufacture and Supply",
            heading="Manufacture and Supply",
        ),
        clause(
            "delivery",
            [
                (
                    "2.2 The Manufacturer must deliver the Components to the "
                    "Customer's factory in the quantities and on the dates in "
                    "the schedule below, packed so that they arrive undamaged."
                ),
            ],
            number="2.2",
            table=[
                ["Delivery", "Quantity"],
                ["July delivery", "8,000 units"],
                ["August delivery", "10,000 units"],
            ],
        ),
        clause(
            "delivery",
            [
                (
                    "2.2(a) If a delivery will be late, the Manufacturer must "
                    "tell the Customer as soon as it knows, must give a revised "
                    "delivery date, and must use reasonable efforts to reduce "
                    "the delay."
                ),
            ],
            number="2.2(a)",
            notes="Sub-clause (a); labelled on its own content (02 §4.2).",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Customer must pay the prices in Schedule 2 within "
                    "thirty days after receiving a correct invoice, by bank "
                    "transfer to the account the Manufacturer has notified."
                ),
            ],
            number="3.1",
            heading_line="3 Price and Payment",
            heading="Price and Payment",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 Amounts overdue by more than fourteen days bear interest "
                    "at one and a half per cent per month, and the Manufacturer "
                    "may suspend further deliveries until the overdue amount is paid."
                ),
            ],
            number="3.2",
        ),
        clause(
            "warranties",
            [
                (
                    "4.1 The Manufacturer warrants that the Components will "
                    "conform to the Specifications, will be of satisfactory "
                    "quality, and will be free from defects in materials and "
                    "workmanship for twelve months from delivery."
                ),
            ],
            number="4.1",
            heading_line="4 Quality and Inspection",
            heading="Quality and Inspection",
        ),
        clause(
            "warranties",
            [
                (
                    "4.2 If any Component does not conform to the Specifications, "
                    "the Manufacturer must repair or replace it at no charge "
                    "within twenty working days after the Customer notifies the "
                    "defect, or refund the price paid for that Component."
                ),
            ],
            number="4.2",
        ),
        clause(
            "liability_cap",
            [
                (
                    "5.1 Each party's total liability under this Agreement is "
                    "limited to the price paid for the Components in the twelve "
                    "months before the claim, and neither party is liable for "
                    "loss of profits or indirect losses."
                ),
            ],
            number="5.1",
            heading_line="5 Liability",
            heading="Liability",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.2 The Manufacturer must indemnify the Customer against "
                    "any claim that a Component infringes a third party's rights, "
                    "provided the Customer tells the Manufacturer promptly, does "
                    "not admit the claim, and lets the Manufacturer control the defence."
                ),
            ],
            number="5.2",
        ),
        clause(
            "term",
            [
                (
                    "6.1 This Agreement starts on the date it is signed and "
                    "continues for three years, then renews for further periods "
                    "of twelve months each unless either party gives ninety days' "
                    "written notice."
                ),
            ],
            number="6.1",
            heading_line="6 Term",
            heading="Term",
            secondary="renewal",
        ),
        clause(
            "termination",
            [
                (
                    "6.2 Either party may end this Agreement at once if the "
                    "other party commits a material breach that is not put right "
                    "within thirty days after written notice, or becomes insolvent."
                ),
            ],
            number="6.2",
        ),
        clause(
            "force_majeure",
            [
                (
                    "7.1 Neither party is liable for a failure to perform caused "
                    "by an event outside its reasonable control, including flood, "
                    "bushfire, strike or a government order, provided it notifies "
                    "the other party promptly and takes reasonable steps to resume "
                    "performance as soon as it can."
                ),
            ],
            number="7.1",
            heading_line="7 General",
            heading="General",
        ),
        clause(
            "assignment",
            [
                (
                    "7.2 Neither party may assign this Agreement or any right "
                    "under it without the other party's written consent, except "
                    "to a company in the same group on written notice."
                ),
            ],
            number="7.2",
        ),
        clause(
            "survival",
            [
                (
                    "7.3 The duties in clauses 4.1, 4.2 and 5.2 continue after "
                    "this Agreement ends, for twelve months in the case of "
                    "clauses 4.1 and 4.2 and without a time limit in the case "
                    "of clause 5.2."
                ),
            ],
            number="7.3",
        ),
    ],
    "trailer": [
        "Signed for Geelong Precision Parts Pty Ltd: ________________________ Date: __________",
        "Signed for Brisbane Agricultural Machinery Pty Ltd: ________________________ Date: __________",
    ],
}

# --- Contract 4: research collaboration (PDF, Article numbering, DEV) -----

RESEARCH_01 = {
    "id": "m2c-research-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "research",
    "numbering_scheme": "article-numbered",
    "title": "RESEARCH COLLABORATION AGREEMENT",
    "parties": (
        "Between Coral Sea Research Pty Ltd (the Institute) and "
        "Darwin Tropical Health Pty Ltd (the Partner)."
    ),
    "preamble": [
        (
            "This Agreement is made on 9 June 2028 between the Institute "
            "and the Partner. The parties wish to collaborate on research "
            "into heat-related illness in northern Australia, on the terms "
            "set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    'Article 1.1 "Background IP" means the intellectual '
                    "property each party owned before this Agreement, or "
                    "developed outside that research program."
                ),
            ],
            number="Article 1.1",
            heading_line="Article 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "definitions",
            [
                (
                    'Article 1.2 "Project Results" means all data, findings '
                    "and inventions produced in the course of the research "
                    "program, whether or not they are patentable."
                ),
            ],
            number="Article 1.2",
        ),
        clause(
            "delivery",
            [
                (
                    "Article 2.1 The Institute must carry out the research "
                    "program described in Schedule 1, must staff it with "
                    "suitably qualified researchers, and must give the Partner "
                    "a written progress report every three months."
                ),
            ],
            number="Article 2.1",
            heading_line="Article 2: Research Program",
            heading="Research Program",
        ),
        clause(
            "ip",
            [
                (
                    "Article 2.2 The Project Results belong jointly to the "
                    "parties in equal shares. Neither party may exploit the "
                    "Project Results commercially without the other party's "
                    "written consent, which must not be unreasonably withheld."
                ),
            ],
            number="Article 2.2",
        ),
        clause(
            "payment",
            [
                (
                    "Article 3.1 The Partner must pay the Institute a total "
                    "of four hundred and twenty thousand Australian dollars "
                    "(AUD 420,000) towards the cost of the research program, in "
                    "the instalments set out in the table below."
                ),
            ],
            number="Article 3.1",
            heading_line="Article 3: Funding",
            heading="Funding",
            table=[
                ["Instalment", "Amount (AUD)", "Due date"],
                ["First instalment", "210,000", "1 July 2028"],
                ["Second instalment", "210,000", "1 January 2029"],
            ],
        ),
        clause(
            "payment",
            [
                (
                    "Article 3.2 The Institute must spend the funding only on "
                    "the research program, must keep proper records of that "
                    "spending, and must give the Partner a statement of "
                    "spending with each progress report."
                ),
            ],
            number="Article 3.2",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Article 4 The parties must keep each other's unpublished "
                    "research data confidential, must share results with each "
                    "other promptly, and must not publish any joint result "
                    "without first giving the other party thirty days to review it."
                ),
            ],
            number="Article 4",
            heading_line="Article 4: Sharing and Confidentiality",
            heading="Sharing and Confidentiality",
            notes="Section clause with its own body, followed by sub-clauses.",
        ),
        clause(
            "data_protection",
            [
                (
                    "Article 4.1 Where the research involves personal data "
                    "about study participants, each party must handle that data "
                    "only as the ethics approval requires, must keep it secure, "
                    "and must delete identifying details when the study ends."
                ),
            ],
            number="Article 4.1",
        ),
        clause(
            "non_solicitation",
            [
                (
                    "Article 4.2 For twelve months after this Agreement ends, "
                    "neither party may employ any researcher who worked on the "
                    "research program for the other party, unless the other "
                    "party agrees in writing first."
                ),
            ],
            number="Article 4.2",
        ),
        clause(
            "ip",
            [
                (
                    "Article 5.1 Each party may publish the Project Results "
                    "in academic journals, provided it acknowledges the other "
                    "party and the funding, and provided no Background IP of "
                    "the other party is disclosed without consent."
                ),
            ],
            number="Article 5.1",
            heading_line="Article 5: Publication",
            heading="Publication",
        ),
        clause(
            "term",
            [
                (
                    "Article 6.1 This Agreement starts on the date it is signed "
                    "by both parties and continues until the research program is "
                    "complete and the final report has been delivered, or until "
                    "it ends earlier under Article 6.2."
                ),
            ],
            number="Article 6.1",
            heading_line="Article 6: Term and Ending",
            heading="Term and Ending",
        ),
        clause(
            "termination",
            [
                (
                    "Article 6.2 Either party may end this Agreement by giving "
                    "the other party ninety days' written notice, and must then "
                    "pay for all work completed up to the end date. If the "
                    "ethics approval is withdrawn, either party may end this "
                    "Agreement at once."
                ),
            ],
            number="Article 6.2",
            secondary="term",
        ),
        clause(
            "governing_law",
            [
                (
                    "Article 7.1 This Agreement is governed by the laws of "
                    "New South Wales, and the courts of Sydney have exclusive "
                    "jurisdiction over any dispute arising from it."
                ),
            ],
            number="Article 7.1",
            heading_line="Article 7: General",
            heading="General",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "Article 7.2 If a dispute arises, the parties must first "
                    "try to settle it by discussion between their senior "
                    "managers for thirty days. If they cannot agree, either "
                    "party may refer the dispute to mediation in Sydney."
                ),
            ],
            number="Article 7.2",
        ),
        clause(
            "notices",
            [
                (
                    "Article 7.3 Any notice under this Agreement must be in "
                    "writing and sent by email to the address the other party "
                    "has notified. A notice sent by email is treated as received "
                    "on the next working day after sending."
                ),
            ],
            number="Article 7.3",
        ),
        clause(
            "survival",
            [
                (
                    "Article 7.4 Articles 4, 4.1 and 5.1 continue after this "
                    "Agreement ends, for three years in the case of the "
                    "confidentiality article and without a time limit in the "
                    "case of the publication article."
                ),
            ],
            number="Article 7.4",
        ),
    ],
    "trailer": [
        "Signed for Coral Sea Research Pty Ltd: ________________________ Date: __________",
        "Signed for Darwin Tropical Health Pty Ltd: ________________________ Date: __________",
    ],
}

# --- Contract 5: joint venture (PDF, "Section N." headings, TEST) ----------

JV_01 = {
    "id": "m2c-jv-01",
    "split": "test",
    "kind": "pdf",
    "contract_type": "joint-venture",
    "numbering_scheme": "section-numbered",
    "title": "JOINT VENTURE AGREEMENT",
    "parties": (
        "Between Outback Solar Ventures Pty Ltd and "
        "Coastal Wind Energy Pty Ltd (together, the Parties)."
    ),
    "preamble": [
        (
            "This Agreement is made on 17 July 2028 between the Parties. "
            "The Parties wish to develop renewable energy projects in "
            "regional New South Wales together, through a new company they "
            "will own jointly, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Joint Venture" means the business of developing, '
                    "building and operating renewable energy projects in "
                    "regional New South Wales, as described in the business "
                    "plan agreed by the Parties."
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
                    '1.1(a) "Business Plan" means the plan for the first three '
                    "years of the Joint Venture, agreed by the Parties before "
                    "the new company is formed and updated each year."
                ),
            ],
            number="1.1(a)",
            notes="Sub-clause (a); labelled on its own content (02 §4.2).",
        ),
        clause(
            "definitions",
            [
                (
                    '1.2 "Contributions" means the cash, equipment and staff '
                    "time each Party must provide to the Joint Venture under "
                    "clause 2.1, valued as stated in Schedule 1."
                ),
            ],
            number="1.2",
        ),
        clause(
            "payment",
            [
                (
                    "2.1 Each Party must contribute one million five hundred "
                    "thousand Australian dollars (AUD 1,500,000) in cash to "
                    "the new company within thirty days after it is formed, "
                    "and must provide the equipment listed in Schedule 1 "
                    "within sixty days after that date. Each Party must also "
                    "make its senior engineers available to the Joint Venture "
                    "for at least ten days each month during the first year, "
                    "at no additional charge, and must bear its own costs of "
                    "doing so."
                ),
            ],
            number="2.1",
            heading_line="Section 2. Contributions",
            heading="Contributions",
            span_page_break=True,
        ),
        clause(
            "payment",
            [
                (
                    "2.2 If the Joint Venture needs further funding, each Party "
                    "must contribute in proportion to its shareholding, within "
                    "thirty days after the board of the new company calls for "
                    "the funding in writing."
                ),
            ],
            number="2.2",
        ),
        clause(
            "ip",
            [
                (
                    "3.1 Each Party grants the new company a non-exclusive "
                    "licence to use its background intellectual property for "
                    "the purposes of the Joint Venture only, for as long as "
                    "that Party remains a shareholder."
                ),
            ],
            number="3.1",
            heading_line="Section 3. Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "ip",
            [
                (
                    "3.2 Intellectual property created by the Joint Venture "
                    "belongs to the new company. Neither Party may use it "
                    "outside the Joint Venture without the other Party's "
                    "written consent."
                ),
            ],
            number="3.2",
        ),
        clause(
            "confidentiality",
            [
                (
                    "4.1 Each Party must keep the other Party's confidential "
                    "information secret, must use it only for the purposes of "
                    "the Joint Venture, and must not disclose it to any person "
                    "other than its own staff and advisers who need to know it."
                ),
            ],
            number="4.1",
            heading_line="Section 4. Confidentiality and Non-Solicitation",
            heading="Confidentiality and Non-Solicitation",
        ),
        clause(
            "non_solicitation",
            [
                (
                    "4.2 For two years after a Party leaves the Joint Venture, "
                    "that Party must not employ any person who was a senior "
                    "employee of the new company, or directly solicit the Joint "
                    "Venture's customers for competing services."
                ),
            ],
            number="4.2",
        ),
        clause(
            "term",
            [
                (
                    "5.1 This Agreement starts on the date it is signed by both "
                    "Parties and continues until the Joint Venture is wound up "
                    "under clause 5.2, or until it ends earlier under clause 8.1."
                ),
            ],
            number="5.1",
            heading_line="Section 5. Term and Exit",
            heading="Term and Exit",
        ),
        clause(
            "termination",
            [
                (
                    "5.2 Either Party may end this Agreement at once by written "
                    "notice if the other Party fails to make a contribution "
                    "called for under clause 2.2 within sixty days, or becomes "
                    "insolvent."
                ),
            ],
            number="5.2",
            secondary="term",
        ),
        clause(
            "warranties",
            [
                (
                    "6.1 Each Party warrants that it has the power to enter "
                    "into this Agreement, that its Contributions are free of "
                    "any third-party claim, and that the information it has "
                    "given the other Party about its business is accurate."
                ),
            ],
            number="6.1",
            heading_line="Section 6. Warranties and Liability",
            heading="Warranties and Liability",
        ),
        clause(
            "liability_cap",
            [
                (
                    "6.2 Each Party's total liability under this Agreement is "
                    "limited to the value of its Contributions, and neither "
                    "Party is liable for loss of profits or indirect losses."
                ),
            ],
            number="6.2",
        ),
        clause(
            "force_majeure",
            [
                (
                    "7.1 Neither Party is liable for a failure to perform "
                    "caused by an event outside its reasonable control, "
                    "including flood, bushfire, strike or a government order, "
                    "provided it notifies the other Party promptly."
                ),
            ],
            number="7.1",
            heading_line="Section 7. Force Majeure",
            heading="Force Majeure",
        ),
        clause(
            "governing_law",
            [
                (
                    "8.1 This Agreement is governed by the laws of New South "
                    "Wales, and the courts of Sydney have exclusive jurisdiction "
                    "over any dispute arising from it."
                ),
            ],
            number="8.1",
            heading_line="Section 8. General",
            heading="General",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "8.2 The Parties must first try to settle any dispute by "
                    "negotiation for thirty days. If they cannot agree, either "
                    "Party may refer the dispute to arbitration in Sydney."
                ),
            ],
            number="8.2",
        ),
        clause(
            "survival",
            [
                (
                    "8.3 Clauses 3.2, 4.1 and 6.2 continue after this Agreement "
                    "ends, for two years in the case of clause 4.1 and without "
                    "a time limit in the case of clause 3.2."
                ),
            ],
            number="8.3",
        ),
    ],
    "trailer": [
        "Signed for Outback Solar Ventures Pty Ltd: ________________________ Date: __________",
        "Signed for Coastal Wind Energy Pty Ltd: ________________________ Date: __________",
    ],
}

# --- Contract 6: commercial lease (PDF, "Clause N." headings, TEST) --------

LEASE_01 = {
    "id": "m2c-lease-01",
    "split": "test",
    "kind": "pdf",
    "contract_type": "lease",
    "numbering_scheme": "clause-numbered-period",
    "title": "COMMERCIAL LEASE",
    "parties": (
        "Between Parramatta Commercial Properties Pty Ltd (the Lessor) and "
        "Newcastle Fitness Centres Pty Ltd (the Lessee)."
    ),
    "preamble": [
        (
            "This Lease is made on 2 August 2028 between the Lessor and the "
            "Lessee. The Lessor has agreed to lease the premises described "
            "below to the Lessee for use as a fitness centre, on the terms "
            "set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Premises" means the ground-floor retail space at 44 '
                    "Hunter Street, Newcastle, shown edged red on the plan in "
                    "Schedule 1, including the store room at the rear."
                ),
            ],
            number="1.1",
            heading_line="Clause 1. Premises",
            heading="Premises",
        ),
        clause(
            "definitions",
            [
                (
                    '1.2 "Permitted Use" means use as a fitness centre and gym, '
                    "including the sale of health food and drinks to members, "
                    "and no other use without the Lessor's written consent."
                ),
            ],
            number="1.2",
        ),
        clause(
            "payment",
            [
                (
                    "2.1 The Lessee must pay rent of eighteen thousand Australian "
                    "dollars (AUD 18,000) per month, in advance on the first day "
                    "of each month, as set out in the schedule below. The first "
                    "month's rent is due on the date this Lease is signed."
                ),
            ],
            number="2.1",
            heading_line="Clause 2. Rent",
            heading="Rent",
            table=[
                ["Period", "Monthly rent (AUD)"],
                ["Year 1", "18,000"],
                ["Year 2", "18,900"],
            ],
        ),
        clause(
            "payment",
            [
                (
                    "2.2 The Lessee must also pay its share of the building "
                    "outgoings, including rates, insurance and cleaning of "
                    "common areas, within fourteen days after receiving the "
                    "Lessor's statement of those costs."
                ),
            ],
            number="2.2",
        ),
        clause(
            "term",
            [
                (
                    "3.1 This Lease starts on 1 September 2028 and continues "
                    "for five years, ending on 31 August 2033, unless it ends "
                    "earlier under clause 3.3."
                ),
            ],
            number="3.1",
            heading_line="Clause 3. Term, Renewal and Ending",
            heading="Term, Renewal and Ending",
        ),
        clause(
            "renewal",
            [
                (
                    "3.2 The Lessee may renew this Lease for a further five "
                    "years by giving written notice at least three months "
                    "before the end of the five-year term, on the same terms "
                    "except that the rent will be reviewed under clause 2.1."
                ),
            ],
            number="3.2",
            secondary="term",
        ),
        clause(
            "termination",
            [
                (
                    "3.3 The Lessor may end this Lease at once by written "
                    "notice if the Lessee fails to pay rent within fourteen "
                    "days after it is due, or uses the Premises for a use "
                    "other than the Permitted Use."
                ),
            ],
            number="3.3",
            secondary="term",
        ),
        clause(
            "warranties",
            [
                (
                    "4.1 The Lessor warrants that the Lessee may occupy the "
                    "Premises without interruption by the Lessor or any person "
                    "claiming through the Lessor, for as long as the Lessee "
                    "complies with this Lease."
                ),
            ],
            number="4.1",
            heading_line="Clause 4. Use and Repair",
            heading="Use and Repair",
        ),
        clause(
            "delivery",
            [
                (
                    "4.2 The Lessor must deliver the Premises to the Lessee on "
                    "1 September 2028 with the fit-out listed in Schedule 2 "
                    "complete, including the air-conditioning, lighting and "
                    "flooring in working order."
                ),
            ],
            number="4.2",
        ),
        clause(
            "data_protection",
            [
                (
                    "4.3 The Lessee must handle its members' personal data only "
                    "as privacy law requires, must keep that data secure, and "
                    "must not share it with any person other than its own staff "
                    "who need it to run the fitness centre."
                ),
            ],
            number="4.3",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.1 The Lessee must indemnify the Lessor against any claim "
                    "arising from the Lessee's use of the Premises, including "
                    "any injury to a member or visitor caused by the Lessee's "
                    "equipment, provided the Lessor tells the Lessee promptly."
                ),
            ],
            number="5.1",
            heading_line="Clause 5. Insurance and Liability",
            heading="Insurance and Liability",
        ),
        clause(
            "liability_cap",
            [
                (
                    "5.2 Each party's total liability under this Lease is "
                    "limited to the rent paid in the twelve months before the "
                    "claim, except for liability for death or personal injury "
                    "caused by negligence."
                ),
            ],
            number="5.2",
        ),
        clause(
            "assignment",
            [
                (
                    "6.1 The Lessee must not assign this Lease, sublet the "
                    "Premises, or part with possession of any part of the "
                    "Premises, without the Lessor's written consent, which must "
                    "not be unreasonably withheld for a suitable assignee."
                ),
            ],
            number="6.1",
            heading_line="Clause 6. General",
            heading="General",
        ),
        clause(
            "notices",
            [
                (
                    "6.2 Any notice under this Lease must be in writing and "
                    "sent by email to the address the other party has notified, "
                    "or delivered by hand to the Premises or the Lessor's office."
                ),
            ],
            number="6.2",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "6.3 This Lease is the entire agreement between the parties "
                    "about the Premises. It replaces all earlier discussions on "
                    "that subject, and it can only be changed by a written "
                    "document signed by both parties."
                ),
            ],
            number="6.3",
        ),
        clause(
            "survival",
            [
                (
                    "6.4 Clauses 5.1 and 5.2 continue after this Lease ends, "
                    "for two years in the case of clause 5.1 and without a "
                    "time limit in the case of clause 5.2."
                ),
            ],
            number="6.4",
        ),
    ],
    "trailer": [
        "Signed for Parramatta Commercial Properties Pty Ltd: ________________________ Date: __________",
        "Signed for Newcastle Fitness Centres Pty Ltd: ________________________ Date: __________",
    ],
}

# --- Contract 7: sponsorship (PDF, lowercase lettered sections, TEST) ------

SPONSORSHIP_01 = {
    "id": "m2c-sponsorship-01",
    "split": "test",
    "kind": "pdf",
    "contract_type": "sponsorship",
    "numbering_scheme": "lettered-lower",
    "title": "SPONSORSHIP AGREEMENT",
    "parties": (
        "Between Gold Coast Events Pty Ltd (the Organiser) and "
        "Perth Outdoor Gear Pty Ltd (the Sponsor)."
    ),
    "preamble": [
        (
            "This Agreement is made on 12 September 2028 between the "
            "Organiser and the Sponsor. The Organiser will hold the "
            "Coastline Trail Festival in November 2028, and the Sponsor "
            "has agreed to sponsor the festival, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    'a.1 "Event" means the Coastline Trail Festival at '
                    "Burleigh Heads, held in November 2028 and including "
                    "the trail runs, the trade stalls and the evening concert."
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
                    'a.2 "Sponsorship Rights" means the rights set out in '
                    "clause b.2, including naming rights for the main stage, "
                    "logo placement on festival materials, and a trade stall "
                    "at the Event."
                ),
            ],
            number="a.2",
        ),
        clause(
            "payment",
            [
                (
                    "b.1 The Sponsor must pay the Organiser a sponsorship fee "
                    "of one hundred and twenty thousand Australian dollars "
                    "(AUD 120,000), half on signing this Agreement and half "
                    "by 1 October 2028. If the second half is more than "
                    "fourteen days late, the Organiser may reduce the "
                    "Sponsorship Rights until it is paid."
                ),
            ],
            number="b.1",
            heading_line="b. Sponsorship Fee and Rights",
            heading="Sponsorship Fee and Rights",
            span_page_break=True,
        ),
        clause(
            "delivery",
            [
                (
                    "b.2 The Organiser must provide the Sponsorship Rights to "
                    "the Sponsor, must display the Sponsor's logo on all "
                    "festival posters, tickets and the festival website, must "
                    "give the Sponsor twenty complimentary tickets to the "
                    "Event, and must set up the Sponsor's trade stall before "
                    "the Event opens."
                ),
            ],
            number="b.2",
        ),
        clause(
            "ip",
            [
                (
                    "c.1 The Sponsor grants the Organiser a licence to use the "
                    "Sponsor's trade marks on festival materials for the "
                    "purposes of the Event only. The Organiser must not use "
                    "them after the Event ends, or for any other purpose."
                ),
            ],
            number="c.1",
            heading_line="c. Intellectual Property and Warranties",
            heading="Intellectual Property and Warranties",
        ),
        clause(
            "warranties",
            [
                (
                    "c.2 The Organiser warrants that it has the right to hold "
                    "the Event, that it holds all permits needed for the "
                    "Event, and that the Event will proceed on the dates stated "
                    "in clause a.1 unless prevented by an event outside its control."
                ),
            ],
            number="c.2",
        ),
        clause(
            "term",
            [
                (
                    "d.1 This Agreement starts on the date it is signed by both "
                    "parties and continues until thirty days after the Event "
                    "ends, unless it ends earlier under clause d.2."
                ),
            ],
            number="d.1",
            heading_line="d. Term and Termination",
            heading="Term and Termination",
        ),
        clause(
            "termination",
            [
                (
                    "d.2 Either party may end this Agreement at once by written "
                    "notice if the other party breaks a material term and does "
                    "not put it right within fourteen days after being told to "
                    "do so."
                ),
            ],
            number="d.2",
            secondary="term",
        ),
        clause(
            "confidentiality",
            [
                (
                    "e.1 Each party must keep the other party's confidential "
                    "information secret, must use it only for the purposes of "
                    "this Agreement, and must not disclose it to any person "
                    "other than its own staff and advisers who need to know it."
                ),
            ],
            number="e.1",
            heading_line="e. General",
            heading="General",
        ),
        clause(
            "governing_law",
            [
                (
                    "e.2 This Agreement is governed by the laws of New South "
                    "Wales, and the courts of Sydney have exclusive jurisdiction "
                    "over any dispute arising from it."
                ),
            ],
            number="e.2",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "e.3 The parties must first try to settle any dispute by "
                    "negotiation for fourteen days. If they cannot agree, "
                    "either party may refer the dispute to mediation on the "
                    "Gold Coast."
                ),
            ],
            number="e.3",
        ),
        clause(
            "other",
            [
                (
                    "Closing notes: the parties will meet each month while "
                    "the Event is being planned, will share ticket sales "
                    "figures by email, and will keep a shared list of open "
                    "items. Either party may raise an item for discussion at "
                    "any monthly meeting."
                ),
            ],
            heading_line="Closing Notes",
            heading="Closing Notes",
            ambiguous=True,
        ),
    ],
    "trailer": [
        "Signed for Gold Coast Events Pty Ltd: ________________________ Date: __________",
        "Signed for Perth Outdoor Gear Pty Ltd: ________________________ Date: __________",
    ],
}

# --- Contract 8: warehousing (DOCX, mixed "Clause N:" + unnumbered, TEST) ---

WAREHOUSING_01 = {
    "id": "m2c-warehousing-01",
    "split": "test",
    "kind": "docx",
    "contract_type": "warehousing",
    "numbering_scheme": "mixed",
    "title": "WAREHOUSING AND LOGISTICS AGREEMENT",
    "parties": (
        "Between Adelaide Logistics Hub Pty Ltd (the Operator) and "
        "Hobart Fine Foods Pty Ltd (the Customer)."
    ),
    "preamble": [
        (
            "This Agreement is made on 5 October 2028 between the Operator "
            "and the Customer. The Operator will store the Customer's "
            "packaged food products and dispatch them to retailers, on the "
            "terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Goods" means the packaged food products listed in '
                    "Schedule 1, as that list is updated by agreement between "
                    "the parties."
                ),
            ],
            number="1.1",
            heading_line="Clause 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "definitions",
            [
                (
                    '1.2 "Storage Fees" means the monthly fees for storing the '
                    "Goods, calculated at the rates in Schedule 2 by pallet "
                    "space used."
                ),
            ],
            number="1.2",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Operator must receive the Goods at its Adelaide "
                    "warehouse, must check them against the delivery note, must "
                    "store them at the temperature stated in Schedule 1, and "
                    "must keep them secure against theft and damage."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Storage and Dispatch",
            heading="Storage and Dispatch",
        ),
        clause(
            "delivery",
            [
                (
                    "2.2 The Operator must dispatch the Goods to the retailers "
                    "named in the Customer's orders, in the quantities and on "
                    "the dates in the schedule below, and must give the "
                    "Customer a dispatch note for each delivery."
                ),
            ],
            number="2.2",
            table=[
                ["Dispatch", "Quantity"],
                ["Weekly dispatch", "2,000 cartons"],
                ["Monthly dispatch", "9,000 cartons"],
            ],
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Customer must pay the Storage Fees within thirty "
                    "days after receiving a correct invoice, by bank transfer "
                    "to the account the Operator has notified."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Fees and Payment",
            heading="Fees and Payment",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 Amounts overdue by more than fourteen days bear interest "
                    "at two per cent per month, and the Operator may suspend "
                    "dispatch of the Goods until the overdue amount is paid."
                ),
            ],
            number="3.2",
        ),
        clause(
            "delivery",
            [
                (
                    "The Operator must accept deliveries of Goods from six in "
                    "the morning until six in the evening, Monday to Friday, "
                    "except public holidays. Outside those hours the Customer "
                    "must give at least twenty-four hours' notice of a delivery."
                ),
            ],
            heading_line="Receiving Hours",
            heading="Receiving Hours",
        ),
        clause(
            "liability_cap",
            [
                (
                    "Each party's total liability under this Agreement is "
                    "limited to the Storage Fees paid in the twelve months "
                    "before the claim, and neither party is liable for loss of "
                    "profits or indirect losses."
                ),
            ],
            heading_line="Liability",
            heading="Liability",
        ),
        clause(
            "term",
            [
                (
                    "This Agreement starts on the date it is signed and "
                    "continues for two years, then renews for further periods "
                    "of twelve months each unless either party gives sixty days' "
                    "written notice."
                ),
            ],
            heading_line="Term and Renewal",
            heading="Term and Renewal",
            secondary="renewal",
        ),
        clause(
            "indemnity",
            [
                (
                    "The Operator must indemnify the Customer against any loss "
                    "of Goods caused by the Operator's negligence, including "
                    "loss caused by a failure to keep the Goods at the "
                    "temperature stated in Schedule 1."
                ),
            ],
            heading_line="Indemnity",
            heading="Indemnity",
        ),
        clause(
            "other",
            [
                (
                    "Working notes: the parties will speak each week while "
                    "this Agreement runs, will share stock figures by email, "
                    "and will keep a shared list of open points. Either party "
                    "may raise a point for discussion at any weekly call."
                ),
            ],
            heading_line="Working Notes",
            heading="Working Notes",
            ambiguous=True,
        ),
        clause(
            "force_majeure",
            [
                (
                    "4.1 Neither party is liable for a failure to perform caused "
                    "by an event outside its reasonable control, including flood, "
                    "bushfire, strike or a government order, provided it notifies "
                    "the other party promptly."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Force Majeure",
            heading="Force Majeure",
        ),
        clause(
            "governing_law",
            [
                (
                    "This Agreement is governed by the laws of New South Wales, "
                    "and the courts of Sydney have exclusive jurisdiction over "
                    "any dispute arising from it."
                ),
            ],
            heading_line="Governing Law",
            heading="Governing Law",
        ),
    ],
    "trailer": [
        "Signed for Adelaide Logistics Hub Pty Ltd: ________________________ Date: __________",
        "Signed for Hobart Fine Foods Pty Ltd: ________________________ Date: __________",
    ],
}

CONTRACTS = [
    FRANCHISE_01,
    SAAS_01,
    MANUFACTURING_01,
    RESEARCH_01,
    JV_01,
    LEASE_01,
    SPONSORSHIP_01,
    WAREHOUSING_01,
]

# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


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
                    "m2c-eval-1 dataset generator (machine-authored synthetic gold)"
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

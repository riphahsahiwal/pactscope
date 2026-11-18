#!/usr/bin/env python3
"""Generate the M2-B independent evaluation dataset (``m2b-eval-1``).

Synthetic-only, deterministic, no external data. This is a SEPARATELY
AUTHORED corpus from ``m2a-eval-1`` (scripts/generate-m2-eval-dataset.py):
fresh invented parties, terms, amounts, dates and governing law
(Pakistan, PKR, 2027); fresh clause bodies written for this dataset;
and different numbering and structure — Article-based numbering
(``Article 1``, ``Article 2.1``), lettered sections (``A.``, ``B.``)
with ``A.1`` sub-clauses, ``Clause N:`` title-case headings with
colons, numbered headings without trailing periods, and title-case
unnumbered section headings. Two of those schemes (lettered sections
and title-case unnumbered headings) are ones the frozen
``m2a-rules-2`` segmenter was not developed against; that is the
point of the independent check (docs/m2/03 §12).

Authoring method (differs from M2-A): each expected clause is
authored EXPLICITLY as its own record (number, heading line, label,
body, optional table) instead of being derived from section records.
The section heading line is carried on the first clause of the
section (02 §3.3 — "start at the clause's heading"); a section with
body text of its own plus sub-clauses is authored as a clause for
the section body followed by the sub-clause records.

How expected offsets are computed (independence rule, docs/m2/03 §2):
the generator renders each contract to PDF (reportlab) or DOCX
(python-docx), runs the REAL M1 extraction
(``app.services.extraction``) over the rendered bytes, and locates
each clause's expected text in that extracted text by exact search.
Offsets are therefore in the exact coordinate system a segmenter
sees (the extracted document text), and no segmentation
implementation is involved anywhere in the process. The dataset
builder NEVER imports segmentation code. If any expected text is
not found exactly once, generation fails loudly.

Determinism follows the M1/M2-A generator pattern: PDF creation
dates and document IDs are pinned by length-preserving replacement,
DOCX zips are rewritten with fixed entry timestamps. Generate twice
and the bytes (and SHA-256s) are identical.

Output: ``backend/tests/fixtures/m2b-eval/`` — one file per contract
plus ``manifest.json`` (SHA-256, page counts, expected clauses with
offsets, split assignment). Generated files are committed, never
hand-edited; fix this script and regenerate.

Split: a single ``eval`` split — this corpus is EVALUATION-ONLY and
is never training or validation data for any classifier.

Annotation rules follow docs/m2/02-taxonomy-annotation.md (taxonomy
v0.2, schema v0.2): sub-clauses are separate expected clauses with
a parent link (§3.3, §3.5); titles, recitals, and signature blocks
are NOT clauses (§3.2) and are rendered as non-clause text;
ambiguous regions are one clause labelled ``other`` with low
confidence (§4.4). Parent sections are NOT separate expected spans
in this dataset version: the M2 evaluation relies on a
one-label-per-span assumption (02 §4.1), so hierarchy is recorded
via ``parent_number`` on each sub-clause and parent-span accuracy
is out of scope for m2b-eval-1. See docs/m2/03-evaluation.md §12
for the full account of these decisions.

Usage: ``backend/.venv/bin/python scripts/generate-m2b-eval-dataset.py``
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
OUT = BACKEND / "tests" / "fixtures" / "m2b-eval"

sys.path.insert(0, str(BACKEND))

DATASET_VERSION = "m2b-eval-1"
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
    "annotator": "m2b-eval-1 dataset generator (machine-authored synthetic gold)",
    "review_status": (
        "unreviewed — D-10 expert review still open; annotations are "
        "provisional, not legally validated (02 §5)."
    ),
    "provenance": (
        "Entirely synthetic invented text, authored in "
        "scripts/generate-m2b-eval-dataset.py as a separately authored "
        "corpus from m2a-eval-1 (docs/m2/03 §12.3): fresh invented "
        "parties (Pakistani private limited companies), PKR amounts, "
        "2027 dates, Pakistan governing law; fresh clause bodies; "
        "Article-based, lettered (A./B.), Clause N: title-case, and "
        "bare-numbered heading schemes; title-case unnumbered section "
        "headings. No external dataset, no real contracts, no real names."
    ),
    "splits": {"eval": []},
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
# authoring, unlike the M2-A generator's section derivation): number
# is the clause's own number as it appears at the start of its first
# body paragraph ("Article 1.1", "A.1", "3.1", or None for an
# unnumbered clause); heading_line is the exact section-heading line
# rendered before the body, carried only on the first clause of a
# section (02 §3.3); heading is the heading text for the manifest.
# A section with body text of its own plus sub-clauses is a clause
# for the section body (number "Article 4") followed by the
# sub-clause records ("Article 4.1", "Article 4.2").
# ---------------------------------------------------------------------------


def _parent_number(number: str | None) -> str | None:
    """Parent section number for a clause number (v0.2 §3.5).

    "Article 2.2(a)" -> "2.2"; "Article 1.1" -> "1"; "A.1" -> "A";
    "3.1" -> "3"; "Article 4" / None -> None.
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


# --- Contract 1: software licence (PDF, Article numbering) -----------------

LICENCE_01 = {
    "id": "m2b-licence-01",
    "split": "eval",
    "kind": "pdf",
    "contract_type": "licence",
    "title": "SOFTWARE LICENCE AGREEMENT",
    "parties": (
        "Between Vantage Point Software (Private) Limited (the Licensor) and "
        "Silverline Textiles (Private) Limited (the Licensee)."
    ),
    "preamble": [
        (
            "This Agreement is made on 11 January 2027 between the Licensor and "
            "the Licensee. The Licensor has developed the StockLens inventory "
            "tracking program and agrees to licence it to the Licensee on the "
            "terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    'Article 1.1 "Licensed Software" means the StockLens inventory '
                    "tracking program, version 4.2, together with the user guides "
                    "supplied with it, in object-code form only."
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
                    'Article 1.2 "Authorised Users" means the Licensee\'s employees, '
                    "numbering no more than forty at any time, who are named on "
                    "the user list the Licensee keeps and shares with the Licensor "
                    "each quarter."
                ),
            ],
            number="Article 1.2",
        ),
        clause(
            "definitions",
            [
                (
                    'Article 1.3 "Licence Fee" means the annual fee of one million '
                    "eight hundred and fifty thousand rupees (PKR 1,850,000), "
                    "payable as set out in Article 3."
                ),
            ],
            number="Article 1.3",
        ),
        clause(
            "ip",
            [
                (
                    "Article 2.1 The Licensor grants the Licensee a non-exclusive, "
                    "non-transferable licence to use the Licensed Software at the "
                    "Licensee's Faisalabad mill and Lahore head office, for the "
                    "Licensee's own business only, for the term of this Agreement."
                ),
            ],
            number="Article 2.1",
            heading_line="Article 2: Licence Grant",
            heading="Licence Grant",
        ),
        clause(
            "ip",
            [
                (
                    "Article 2.2 The Licensee must not copy the Licensed Software "
                    "except for one backup copy, must not reverse-engineer it, and "
                    "must not allow any other person to use it."
                ),
            ],
            number="Article 2.2",
        ),
        clause(
            "ip",
            [
                (
                    "Article 2.2(a) For the avoidance of doubt, the backup copy "
                    "permitted above must be kept at the Licensee's head "
                    "office and must be destroyed when this Agreement ends."
                ),
            ],
            number="Article 2.2(a)",
            notes="Sub-clause (a); labelled on its own content (02 §4.2).",
        ),
        clause(
            "payment",
            [
                (
                    "Article 3.1 The Licensee shall pay the Licence Fee in the "
                    "instalments set out in the table below. Each instalment is "
                    "due within fourteen days of the date stated, and no invoice "
                    "need be sent before payment falls due."
                ),
            ],
            number="Article 3.1",
            heading_line="Article 3: Licence Fees and Payment",
            heading="Licence Fees and Payment",
            table=[
                ["Instalment", "Amount (PKR)", "Due date"],
                ["First instalment", "925,000", "1 February 2027"],
                ["Second instalment", "925,000", "1 August 2027"],
            ],
        ),
        clause(
            "payment",
            [
                (
                    "Article 3.2 If any instalment is more than fourteen days late, "
                    "the Licensor may charge interest of one and a half per cent "
                    "per month on the unpaid amount, and may suspend the licence "
                    "until the amount is paid."
                ),
            ],
            number="Article 3.2",
        ),
        clause(
            "delivery",
            [
                (
                    "Article 4 The Licensor shall deliver the Licensed Software to "
                    "the Licensee by secure download within ten working days of "
                    "this Agreement being signed, and shall give the Licensee the "
                    "access codes needed to install it."
                ),
            ],
            number="Article 4",
            heading_line="Article 4: Delivery and Installation",
            heading="Delivery and Installation",
            notes="Section clause with its own body, followed by sub-clauses.",
        ),
        clause(
            "delivery",
            [
                (
                    "Article 4.1 The Licensee may test the Licensed Software for "
                    "fourteen days after delivery. If it does not perform as the "
                    "user guides describe, the Licensee must tell the Licensor in "
                    "writing within that period, giving details of each failure."
                ),
            ],
            number="Article 4.1",
        ),
        clause(
            "delivery",
            [
                (
                    "Article 4.2 The Licensor shall install the Licensed Software "
                    "on the Licensee's servers by remote connection, at a time "
                    "agreed with the Licensee, and shall confirm in writing when "
                    "the installation is complete."
                ),
            ],
            number="Article 4.2",
        ),
        clause(
            "warranties",
            [
                (
                    "Article 5.1 The Licensor warrants that it owns the Licensed "
                    "Software or has the right to licence it, and that the Licensed "
                    "Software will perform in line with the user guides when used "
                    "as those guides direct."
                ),
            ],
            number="Article 5.1",
            heading_line="Article 5: Warranties",
            heading="Warranties",
        ),
        clause(
            "warranties",
            [
                (
                    "Article 5.2 Except as stated in Article 5.1, the Licensor "
                    "gives no warranty about the Licensed Software, and in "
                    "particular does not warrant that it will run without "
                    "interruption or that it will meet every need of the Licensee."
                ),
            ],
            number="Article 5.2",
            secondary="liability_cap",
        ),
        clause(
            "liability_cap",
            [
                (
                    "Article 6.1 Neither party limits its liability for death or "
                    "personal injury caused by negligence, for fraud, or for any "
                    "liability that cannot be limited under the laws of Pakistan."
                ),
            ],
            number="Article 6.1",
            heading_line="Article 6: Limitation of Liability",
            heading="Limitation of Liability",
        ),
        clause(
            "indemnity",
            [
                (
                    "Article 7.1 The Licensor shall indemnify the Licensee against "
                    "any claim that the Licensed Software infringes a third party's "
                    "rights, provided the Licensee tells the Licensor promptly, "
                    "does not admit the claim, and lets the Licensor control the "
                    "defence."
                ),
            ],
            number="Article 7.1",
            heading_line="Article 7: Indemnity",
            heading="Indemnity",
        ),
        clause(
            "confidentiality",
            [
                (
                    "Article 8.1 Each party must keep the other party's business "
                    "information confidential, must not share it outside its own "
                    "staff who need it for this Agreement, and must keep it "
                    "confidential for three years after this Agreement ends."
                ),
            ],
            number="Article 8.1",
            heading_line="Article 8: Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "term",
            [
                (
                    "Article 9.1 This Agreement starts on the date it is signed by "
                    "both parties and continues for three years, ending on the "
                    "third anniversary of that date unless ended earlier under "
                    "Article 9.3."
                ),
            ],
            number="Article 9.1",
            heading_line="Article 9: Term, Renewal and Termination",
            heading="Term, Renewal and Termination",
            secondary="renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "Article 9.2 At the end of the three-year period, this Agreement "
                    "renews automatically for further periods of one year each, "
                    "unless either party gives at least sixty days' written notice "
                    "before the renewal date that it does not wish to renew."
                ),
            ],
            number="Article 9.2",
            secondary="term",
        ),
        clause(
            "termination",
            [
                (
                    "Article 9.3 Either party may end this Agreement at once by "
                    "written notice if the other party breaks a material term and "
                    "does not put it right within thirty days of being told to do so."
                ),
            ],
            number="Article 9.3",
            secondary="term",
        ),
        clause(
            "governing_law",
            [
                (
                    "Article 10.1 This Agreement is governed by the laws of "
                    "Pakistan. The courts of Lahore have exclusive jurisdiction "
                    "over any dispute arising from this Agreement."
                ),
            ],
            number="Article 10.1",
            heading_line="Article 10: Governing Law and Disputes",
            heading="Governing Law and Disputes",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "Article 10.2 If a dispute arises, the parties must first try "
                    "to settle it by discussion between their senior managers for "
                    "thirty days. If they cannot agree, either party may refer the "
                    "dispute to arbitration in Lahore."
                ),
            ],
            number="Article 10.2",
        ),
        clause(
            "assignment",
            [
                (
                    "Article 11.1 Neither party may assign its rights or duties "
                    "under this Agreement to any other person without the other "
                    "party's written consent, except that the Licensor may assign "
                    "to a company in the same group."
                ),
            ],
            number="Article 11.1",
            heading_line="Article 11: General Provisions",
            heading="General Provisions",
        ),
        clause(
            "notices",
            [
                (
                    "Article 11.2 Any notice under this Agreement must be in "
                    "writing and sent by email to the address the other party has "
                    "notified, or delivered by hand to its registered office. A "
                    "notice sent by email is treated as received on the next "
                    "working day after sending."
                ),
            ],
            number="Article 11.2",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "Article 11.3 This Agreement is the entire agreement between "
                    "the parties about the Licensed Software. It replaces all "
                    "earlier discussions and agreements on that subject, and it "
                    "can only be changed by a written document signed by both parties."
                ),
            ],
            number="Article 11.3",
        ),
        clause(
            "survival",
            [
                (
                    "Article 11.4 Articles 6, 7 and 8 continue after this Agreement "
                    "ends. Article 8 continues for three years; Articles 6 and 7 "
                    "continue without a time limit."
                ),
            ],
            number="Article 11.4",
        ),
    ],
    "trailer": [
        "Signed for Vantage Point Software (Private) Limited: ________________________ Date: __________",
        "Signed for Silverline Textiles (Private) Limited: ________________________ Date: __________",
    ],
}

# --- Contract 2: consultancy (PDF, lettered sections A./B.) ----------------

CONSULT_01 = {
    "id": "m2b-consult-01",
    "split": "eval",
    "kind": "pdf",
    "contract_type": "consultancy",
    "title": "CONSULTANCY AGREEMENT",
    "parties": (
        "Between Crescent Advisory (Private) Limited (the Consultant) and "
        "Indus Dairy (Private) Limited (the Client)."
    ),
    "preamble": [
        (
            "This Agreement is made on 2 February 2027 between the Consultant "
            "and the Client. The Client wishes to improve its cold-chain "
            "operations and has asked the Consultant to advise it, on the "
            "terms set out below."
        )
    ],
    "clauses": [
        clause(
            "delivery",
            [
                (
                    "A.1 The Consultant shall carry out the review of the Client's "
                    "cold-chain operations described in Schedule 1, and shall "
                    "deliver a written report of its findings and recommendations "
                    "within eight weeks of the start date."
                ),
            ],
            number="A.1",
            heading_line="A. Scope of Services",
            heading="Scope of Services",
        ),
        clause(
            "delivery",
            [
                (
                    "A.2 The Consultant shall perform the services with the skill "
                    "and care expected of a competent adviser in its field, and "
                    "shall keep the Client informed of progress at a fortnightly "
                    "meeting or call."
                ),
            ],
            number="A.2",
        ),
        clause(
            "payment",
            [
                (
                    "B.1 The Client shall pay the Consultant a fee of nine hundred "
                    "thousand rupees (PKR 900,000) for the review, in three equal "
                    "monthly instalments, each due on the first working day of the "
                    "month."
                ),
            ],
            number="B.1",
            heading_line="B. Fees and Expenses",
            heading="Fees and Expenses",
        ),
        clause(
            "payment",
            [
                (
                    "B.2 The Client shall also pay the Consultant's reasonable "
                    "travel expenses, supported by receipts, within thirty days of "
                    "receiving a claim for them. No other expense is payable "
                    "unless the Client has agreed it in writing in advance."
                ),
            ],
            number="B.2",
        ),
        clause(
            "confidentiality",
            [
                (
                    "C.1 Each party shall keep the other party's confidential "
                    "information secret, shall use it only for the purposes of "
                    "this Agreement, and shall not disclose it to any person "
                    "other than its own staff and advisers who need to know it."
                ),
            ],
            number="C.1",
            heading_line="C. Confidentiality and Data",
            heading="Confidentiality and Data",
        ),
        clause(
            "data_protection",
            [
                (
                    "C.2 Where the Consultant handles personal data about the "
                    "Client's staff in the course of the review, it shall do so "
                    "only as the Client instructs, shall keep that data secure, "
                    "and shall delete it when the review is complete or when the "
                    "Client asks it to do so."
                ),
            ],
            number="C.2",
        ),
        clause(
            "ip",
            [
                (
                    "D.1 All reports, models and other materials the Consultant "
                    "creates for the Client under this Agreement belong to the "
                    "Client once the fee for them has been paid. The Consultant "
                    "keeps ownership of its own methods and tools."
                ),
            ],
            number="D.1",
            heading_line="D. Intellectual Property",
            heading="Intellectual Property",
        ),
        clause(
            "term",
            [
                (
                    "E.1 This Agreement starts on 15 February 2027 and continues "
                    "until the report is delivered and the final instalment is "
                    "paid, or until it is ended earlier under paragraph E.2."
                ),
            ],
            number="E.1",
            heading_line="E. Term and Termination",
            heading="Term and Termination",
        ),
        clause(
            "termination",
            [
                (
                    "E.2 Either party may end this Agreement by giving the other "
                    "party fourteen days' written notice, and must then pay for "
                    "all work completed up to the end date."
                ),
            ],
            number="E.2",
            secondary="term",
        ),
        clause(
            "liability_cap",
            [
                (
                    "F.1 Subject to paragraph F.2, each party's total liability "
                    "under this Agreement is limited to the fees paid by the "
                    "Client in the twelve months before the claim, and neither "
                    "party is liable for loss of profits or indirect losses."
                ),
            ],
            number="F.1",
            heading_line="F. Liability and Indemnity",
            heading="Liability and Indemnity",
        ),
        clause(
            "indemnity",
            [
                (
                    "F.2 The Consultant shall indemnify the Client against any "
                    "loss arising from a third-party claim that the report "
                    "infringes that party's rights, provided the Client tells "
                    "the Consultant promptly and lets the Consultant control "
                    "the defence."
                ),
            ],
            number="F.2",
        ),
        clause(
            "non_solicitation",
            [
                (
                    "G.1 For twelve months after this Agreement ends, neither "
                    "party may employ any person who was a senior employee of "
                    "the other party and worked on the review, or directly "
                    "solicit the other party's customers for competing services."
                ),
            ],
            number="G.1",
            heading_line="G. General",
            heading="General",
        ),
        clause(
            "force_majeure",
            [
                (
                    "G.2 If a flood, earthquake, strike or government order "
                    "prevents a party from performing, that party is not liable "
                    "for the delay while the event continues, provided it tells "
                    "the other party within five working days."
                ),
            ],
            number="G.2",
        ),
        clause(
            "governing_law",
            [
                (
                    "G.3 This Agreement is governed by the laws of Pakistan, and "
                    "the courts of Karachi have exclusive jurisdiction over any "
                    "dispute arising from it."
                ),
            ],
            number="G.3",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "G.4 The parties shall first try to settle any dispute by "
                    "negotiation for thirty days. If they cannot agree, either "
                    "party may refer the dispute to mediation, and then to "
                    "arbitration if mediation fails."
                ),
            ],
            number="G.4",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "G.5 This Agreement is the entire agreement between the "
                    "parties about the review. It can only be changed by a "
                    "written document signed by both parties."
                ),
            ],
            number="G.5",
        ),
        clause(
            "survival",
            [
                (
                    "G.6 Paragraphs C.1, C.2 and F.1 continue after this "
                    "Agreement ends, for two years in the case of paragraph "
                    "C.1 and without a time limit in the case of paragraph F.1."
                ),
            ],
            number="G.6",
        ),
        clause(
            "notices",
            [
                (
                    "G.7 Any notice under this Agreement must be in writing and "
                    "sent by post or email to the address stated in Schedule 2. "
                    "A notice sent by email is treated as received on the next "
                    "working day after sending."
                ),
            ],
            number="G.7",
        ),
    ],
    "trailer": [
        "Signed for Crescent Advisory (Private) Limited: ________________________ Date: __________",
        "Signed for Indus Dairy (Private) Limited: ________________________ Date: __________",
    ],
}

# --- Contract 3: distribution (DOCX, "Clause N:" title-case headings) ------

DIST_01 = {
    "id": "m2b-dist-01",
    "split": "eval",
    "kind": "docx",
    "contract_type": "distribution",
    "title": "DISTRIBUTION AGREEMENT",
    "parties": (
        "Between Atlas Distributors (Private) Limited (the Distributor) and "
        "Nova Consumer Goods (Private) Limited (the Supplier)."
    ),
    "preamble": [
        (
            "This Agreement is made on 19 February 2027 between the Distributor "
            "and the Supplier. The Supplier makes household cleaning products "
            "and wishes the Distributor to sell them in Punjab, on the terms "
            "set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Products" means the household cleaning products listed '
                    "in Schedule 1, as that list is updated by agreement between "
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
                    '1.2 "Territory" means the province of Punjab, Pakistan, '
                    "excluding any area the Supplier already serves directly."
                ),
            ],
            number="1.2",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Supplier shall deliver the Products to the "
                    "Distributor's warehouse in the quantities and on the dates "
                    "in the schedule below, packed so that they arrive undamaged."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Orders and Delivery",
            heading="Orders and Delivery",
            table=[
                ["Shipment", "Quantity"],
                ["March shipment", "20,000 units"],
                ["April shipment", "25,000 units"],
            ],
        ),
        clause(
            "delivery",
            [
                (
                    "2.2 The Distributor shall inspect the Products within five "
                    "working days of delivery and tell the Supplier of any defect "
                    "in that period. Products not rejected in that period are "
                    "treated as accepted."
                ),
            ],
            number="2.2",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Distributor shall pay the prices in Schedule 2 within "
                    "thirty days of receiving a correct invoice. Prices are "
                    "exclusive of sales tax, which is payable in addition."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Prices and Payment",
            heading="Prices and Payment",
        ),
        clause(
            "payment",
            [
                (
                    "3.2 If the Distributor disputes an invoice, it must pay the "
                    "part it does not dispute on time and give written reasons "
                    "for the dispute within ten working days."
                ),
            ],
            number="3.2",
        ),
        clause(
            "warranties",
            [
                (
                    "4.1 The Supplier warrants that the Products will conform to "
                    "Schedule 1, will be of satisfactory quality, and will be "
                    "free from defects in materials and workmanship for twelve "
                    "months from delivery."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Product Warranties",
            heading="Product Warranties",
        ),
        clause(
            "liability_cap",
            [
                (
                    "5.1 Each party's total liability under this Agreement "
                    "is limited to the price paid for the Products "
                    "in the twelve months before the claim."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Liability",
            heading="Liability",
        ),
        clause(
            "term",
            [
                (
                    "6.1 This Agreement starts on the date it is signed and "
                    "continues for eighteen months, then renews for further "
                    "twelve-month periods unless either party gives ninety days' "
                    "written notice."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Term",
            heading="Term",
            secondary="renewal",
        ),
        clause(
            "termination",
            [
                (
                    "7.1 Either party may end this Agreement at once if the other "
                    "party commits a material breach that is not put right within "
                    "thirty days of written notice, or becomes insolvent."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Termination",
            heading="Termination",
        ),
        clause(
            "renewal",
            [
                (
                    "8.1 After the first eighteen months, this Agreement renews "
                    "automatically for further periods of twelve months each, "
                    "unless either party gives at least ninety days' written "
                    "notice before the renewal date."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Renewal",
            heading="Renewal",
            secondary="term",
        ),
        clause(
            "governing_law",
            [
                (
                    "9.1 This Agreement is governed by the laws of Pakistan, and "
                    "the courts of Lahore have exclusive jurisdiction over any "
                    "dispute arising from it."
                ),
            ],
            number="9.1",
            heading_line="Clause 9: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "notices",
            [
                (
                    "10.1 Any notice under this Agreement must be in writing and "
                    "sent by email to the address the other party has notified, "
                    "or delivered by hand to its registered office."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Notices",
            heading="Notices",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "11.1 This Agreement is the entire agreement between the "
                    "parties about the distribution of the Products. It replaces "
                    "all earlier discussions on that subject, and it can only be "
                    "changed by a written document signed by both parties."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: Entire Agreement",
            heading="Entire Agreement",
        ),
        clause(
            "other",
            [
                (
                    "Working arrangements: the parties will speak each month "
                    "while this Agreement runs, will share sales figures by "
                    "email, and will keep a shared list of open points. Either "
                    "party may raise a point for discussion at any monthly call."
                ),
            ],
            heading_line="Working Arrangements",
            heading="Working Arrangements",
            ambiguous=True,
        ),
    ],
    "trailer": [
        "Signed for Atlas Distributors (Private) Limited: ________________________ Date: __________",
        "Signed for Nova Consumer Goods (Private) Limited: ________________________ Date: __________",
    ],
}

# --- Contract 4: supply (PDF, numbered headings, no trailing period) ------

SUPPLY_01 = {
    "id": "m2b-supply-01",
    "split": "eval",
    "kind": "pdf",
    "contract_type": "supply",
    "title": "SUPPLY AGREEMENT",
    "parties": (
        "Between Punjab Packaging Industries (Private) Limited (the Buyer) and "
        "Sutlej Chemicals (Private) Limited (the Seller)."
    ),
    "preamble": [
        (
            "This Agreement is made on 8 March 2027 between the Buyer and the "
            "Seller. The Seller will supply industrial adhesives to the Buyer "
            "on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Goods" means the industrial adhesives described in '
                    "Schedule 1, in the grades and pack sizes stated there."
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
                    '1.2 "Delivery Date" means the date stated in the relevant '
                    "purchase order, or, if no date is stated, fourteen working "
                    "days after the order is placed."
                ),
            ],
            number="1.2",
        ),
        clause(
            "delivery",
            [
                (
                    "2.1 The Seller shall deliver the Goods to the Buyer's factory "
                    "by the Delivery Date, in the quantities and on the dates in "
                    "the schedule below, unless the parties agree a change in writing."
                ),
            ],
            number="2.1",
            heading_line="2 Delivery",
            heading="Delivery",
            table=[
                ["Delivery", "Quantity"],
                ["April delivery", "5,000 litres"],
                ["May delivery", "6,500 litres"],
            ],
        ),
        clause(
            "delivery",
            [
                (
                    "2.2 The Buyer shall inspect the Goods within seven working "
                    "days of delivery and notify the Seller of any defect in that "
                    "period. Goods not rejected in that period are treated as accepted."
                ),
            ],
            number="2.2",
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Buyer shall pay the prices in Schedule 2 within "
                    "thirty days of receipt of a correct invoice, by bank "
                    "transfer to the account the Seller has notified."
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
                    "at two per cent per month, and the Seller may suspend further "
                    "deliveries until the overdue amount is paid."
                ),
            ],
            number="3.2",
        ),
        clause(
            "warranties",
            [
                (
                    "4.1 The Seller warrants that the Goods will conform to "
                    "Schedule 1, will be of satisfactory quality, and will be "
                    "free from defects in materials and workmanship for six "
                    "months from delivery."
                ),
            ],
            number="4.1",
            heading_line="4 Warranties",
            heading="Warranties",
        ),
        clause(
            "force_majeure",
            [
                (
                    "5.1 Neither party is liable for a failure to perform caused "
                    "by an event outside its reasonable control, including flood, "
                    "fire, strike, or a government order, provided it notifies "
                    "the other party promptly and takes reasonable steps to "
                    "resume performance as soon as it can. The affected party "
                    "must keep the other party informed of the progress of the "
                    "event and of the steps it is taking, and must resume "
                    "performance as soon as the event ends."
                ),
            ],
            number="5.1",
            heading_line="5 Force Majeure",
            heading="Force Majeure",
            span_page_break=True,
        ),
        clause(
            "force_majeure",
            [
                (
                    "5.2 If the event continues for more than sixty days, either "
                    "party may end the affected orders by written notice, and "
                    "neither party is liable to the other for that ending."
                ),
            ],
            number="5.2",
            secondary="termination",
        ),
        clause(
            "term",
            [
                (
                    "6.1 This Agreement starts on the date it is signed and "
                    "continues for twelve months, then renews for further "
                    "twelve-month periods unless either party gives sixty days' "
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
                    "7.1 Either party may end this Agreement at once if the other "
                    "party commits a material breach that is not put right within "
                    "thirty days of written notice."
                ),
            ],
            number="7.1",
            heading_line="7 Termination",
            heading="Termination",
        ),
        clause(
            "survival",
            [
                (
                    "8.1 The duties in paragraphs 4.1 and 9.1 continue after this "
                    "Agreement ends, for six months in the case of paragraph 4.1 "
                    "and for two years in the case of paragraph 9.1."
                ),
            ],
            number="8.1",
            heading_line="8 Survival",
            heading="Survival",
        ),
        clause(
            "data_protection",
            [
                (
                    "9.1 Where the Seller handles personal data about the Buyer's "
                    "staff in the course of supplying the Goods, it shall do so "
                    "only as the Buyer instructs, shall keep that data secure, "
                    "and shall delete it within thirty days of this Agreement ending."
                ),
            ],
            number="9.1",
            heading_line="9 Data Protection",
            heading="Data Protection",
        ),
        clause(
            "assignment",
            [
                (
                    "10.1 Neither party may assign this Agreement or any right "
                    "under it without the other party's written consent, except "
                    "to a company in the same group on written notice."
                ),
            ],
            number="10.1",
            heading_line="10 Assignment",
            heading="Assignment",
        ),
        clause(
            "confidentiality",
            [
                (
                    "11.1 Each party shall keep the other party's pricing and "
                    "customer information confidential, shall not disclose it to "
                    "any person other than its own staff who need it, and shall "
                    "keep it confidential for two years after this Agreement ends."
                ),
            ],
            number="11.1",
            heading_line="11 Confidentiality",
            heading="Confidentiality",
        ),
    ],
    "trailer": [
        "Signed for Punjab Packaging Industries (Private) Limited: ________________________ Date: __________",
        "Signed for Sutlej Chemicals (Private) Limited: ________________________ Date: __________",
    ],
}

# --- Contract 5: IT support (PDF, Article + title-case unnumbered) ---------

SUPPORT_01 = {
    "id": "m2b-support-01",
    "split": "eval",
    "kind": "pdf",
    "contract_type": "support",
    "title": "IT SUPPORT SERVICES AGREEMENT",
    "parties": (
        "Between TechBridge Solutions (Private) Limited (the Provider) and "
        "Meadowbank Hotels (Private) Limited (the Customer)."
    ),
    "preamble": [
        (
            "This Agreement is made on 22 March 2027 between the Provider and "
            "the Customer. The Provider will look after the Customer's hotel "
            "booking systems and office network, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "delivery",
            [
                (
                    "The Provider shall answer support calls within fifteen "
                    "minutes during business hours, shall fix critical faults "
                    "that stop bookings being taken within four hours, and shall "
                    "fix other faults within two working days. The Provider shall "
                    "send the Customer a monthly report of every fault raised, "
                    "how long each took to fix, and what was done. If the Provider "
                    "misses a response time in any month, it shall give the "
                    "Customer a service credit of five per cent of that month's "
                    "fee for each miss, up to a maximum of twenty per cent."
                ),
            ],
            heading_line="Service Levels",
            heading="Service Levels",
            span_page_break=True,
        ),
        clause(
            "delivery",
            [
                (
                    "Support is available from nine in the morning until six in "
                    "the evening, Monday to Saturday, except public holidays. "
                    "Outside those hours the Customer may leave a message, and "
                    "the Provider shall call back within one hour for critical "
                    "faults and by ten in the morning on the next working day "
                    "for other faults."
                ),
            ],
            heading_line="Support Hours",
            heading="Support Hours",
        ),
        clause(
            "definitions",
            [
                (
                    'Article 1.1 "Critical Fault" means a fault that stops the '
                    "Customer taking bookings or stops the office network working "
                    "for more than ten users at the same time."
                ),
            ],
            number="Article 1.1",
            heading_line="Article 1: Definitions",
            heading="Definitions",
        ),
        clause(
            "payment",
            [
                (
                    "Article 2.1 The Customer shall pay a monthly fee of four "
                    "hundred and twenty thousand rupees (PKR 420,000), in advance "
                    "on the first working day of each month, by bank transfer."
                ),
            ],
            number="Article 2.1",
            heading_line="Article 2: Service Fees",
            heading="Service Fees",
        ),
        clause(
            "payment",
            [
                (
                    "Article 2.2 Work outside the services described in this "
                    "Agreement is charged at twelve thousand rupees (PKR 12,000) "
                    "per hour, and is payable within fourteen days of invoice."
                ),
            ],
            number="Article 2.2",
        ),
        clause(
            "data_protection",
            [
                (
                    "Article 3.1 The Provider shall process the Customer's guest "
                    "and staff personal data only as the Customer instructs, shall "
                    "keep it secure, shall tell the Customer within forty-eight "
                    "hours of discovering a data breach, and shall delete it "
                    "within thirty days of this Agreement ending."
                ),
            ],
            number="Article 3.1",
            heading_line="Article 3: Data Protection",
            heading="Data Protection",
        ),
        clause(
            "non_solicitation",
            [
                (
                    "Article 4.1 For twelve months after this Agreement ends, "
                    "neither party may employ any person who was a senior "
                    "employee of the other party and worked on the services, "
                    "unless the other party agrees in writing first."
                ),
            ],
            number="Article 4.1",
            heading_line="Article 4: Non-Solicitation",
            heading="Non-Solicitation",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "Article 5.1 If a dispute arises, the parties must first "
                    "negotiate in good faith for thirty days. If they cannot "
                    "agree, either party may refer the dispute to mediation, and "
                    "if mediation fails, to arbitration in Lahore."
                ),
            ],
            number="Article 5.1",
            heading_line="Article 5: Dispute Resolution",
            heading="Dispute Resolution",
        ),
        clause(
            "assignment",
            [
                (
                    "Article 6.1 Neither party may assign its rights or duties "
                    "under this Agreement to any other person without the other "
                    "party's written consent, except to a company in the same group."
                ),
            ],
            number="Article 6.1",
            heading_line="Article 6: General",
            heading="General",
        ),
        clause(
            "notices",
            [
                (
                    "Article 6.2 Any notice under this Agreement must be in "
                    "writing and sent by email to the address the other party "
                    "has notified. A notice sent by email is treated as received "
                    "on the next working day after sending."
                ),
            ],
            number="Article 6.2",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "Article 6.3 This Agreement is the entire agreement between "
                    "the parties about the services. It can only be changed by "
                    "a written document signed by both parties."
                ),
            ],
            number="Article 6.3",
        ),
        clause(
            "survival",
            [
                (
                    "Article 6.4 Articles 3 and 4 continue after this Agreement "
                    "ends, for two years in the case of Article 3 and for twelve "
                    "months in the case of Article 4."
                ),
            ],
            number="Article 6.4",
        ),
        clause(
            "other",
            [
                (
                    "Housekeeping notes: the parties will meet each quarter to "
                    "review the service report, will share feedback by email, "
                    "and will keep a shared list of open items. Either party may "
                    "raise an item for discussion at any quarterly meeting."
                ),
            ],
            heading_line="Housekeeping Notes",
            heading="Housekeeping Notes",
            ambiguous=True,
        ),
    ],
    "trailer": [
        "Signed for TechBridge Solutions (Private) Limited: ________________________ Date: __________",
        "Signed for Meadowbank Hotels (Private) Limited: ________________________ Date: __________",
    ],
}

# --- Contract 6: reseller (DOCX, "Clause N:" title-case headings) -----------

RESELLER_01 = {
    "id": "m2b-reseller-01",
    "split": "eval",
    "kind": "docx",
    "contract_type": "reseller",
    "title": "RESELLER AGREEMENT",
    "parties": (
        "Between Orbit Trading (Private) Limited (the Reseller) and "
        "Vertex Electronics (Private) Limited (the Vendor)."
    ),
    "preamble": [
        (
            "This Agreement is made on 5 April 2027 between the Reseller and "
            "the Vendor. The Vendor makes point-of-sale terminals and wishes "
            "the Reseller to sell them to retailers, on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Terminals" means the point-of-sale terminals listed in '
                    "Schedule 1, together with the cables and stands supplied "
                    "with them."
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
                    '1.2 "Resale Price" means the price the Reseller charges a '
                    "retailer for a Terminal, before sales tax."
                ),
            ],
            number="1.2",
        ),
        clause(
            "ip",
            [
                (
                    "2.1 The Vendor grants the Reseller a non-exclusive licence "
                    "to sell the Terminals and to use the Vendor's trade marks "
                    "for that purpose, in Pakistan only, for the term of this "
                    "Agreement."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Resale Rights",
            heading="Resale Rights",
        ),
        clause(
            "delivery",
            [
                (
                    "3.1 The Vendor shall deliver the Terminals the Reseller "
                    "orders within ten working days of the order, packed so that "
                    "they arrive undamaged, to the address the Reseller gives "
                    "in the order."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Ordering and Delivery",
            heading="Ordering and Delivery",
        ),
        clause(
            "delivery",
            [
                (
                    "3.2 The Reseller shall check each delivery within five "
                    "working days and tell the Vendor of any shortage or damage "
                    "in that period. Terminals not rejected in that period are "
                    "treated as accepted."
                ),
            ],
            number="3.2",
        ),
        clause(
            "payment",
            [
                (
                    "4.1 The Reseller shall pay the Vendor's prices in Schedule 2 "
                    "within thirty days of receiving a correct invoice, less the "
                    "reseller discount of twelve per cent stated there."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Payment",
            heading="Payment",
        ),
        clause(
            "warranties",
            [
                (
                    "5.1 The Vendor warrants that the Terminals will conform to "
                    "Schedule 1, will be of satisfactory quality, and will be "
                    "free from defects in materials and workmanship for twelve "
                    "months from delivery."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Warranties",
            heading="Warranties",
        ),
        clause(
            "liability_cap",
            [
                (
                    "6.1 Subject to clause 6.2, each party's total liability under "
                    "this Agreement is limited to the amounts paid by the "
                    "Reseller in the twelve months before the claim."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Liability and Indemnity",
            heading="Liability and Indemnity",
        ),
        clause(
            "indemnity",
            [
                (
                    "6.2 The Vendor shall indemnify the Reseller against any claim "
                    "that the Terminals infringe a third party's rights, provided "
                    "the Reseller tells the Vendor promptly and lets the Vendor "
                    "control the defence."
                ),
            ],
            number="6.2",
        ),
        clause(
            "confidentiality",
            [
                (
                    "7.1 Each party shall keep the other party's pricing and "
                    "customer information confidential, shall not disclose it to "
                    "any person other than its own staff who need it, and shall "
                    "keep it confidential for two years after this Agreement ends."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "term",
            [
                (
                    "8.1 This Agreement starts on the date it is signed and "
                    "continues for two years, then renews for further one-year "
                    "periods unless either party gives ninety days' written notice."
                ),
            ],
            number="8.1",
            heading_line="Clause 8: Term and Renewal",
            heading="Term and Renewal",
            secondary="renewal",
        ),
        clause(
            "renewal",
            [
                (
                    "8.2 After the first two years, this Agreement renews "
                    "automatically for further periods of one year each, unless "
                    "either party gives at least ninety days' written notice "
                    "before the renewal date."
                ),
            ],
            number="8.2",
            secondary="term",
        ),
        clause(
            "termination",
            [
                (
                    "9.1 Either party may end this Agreement at once if the other "
                    "party commits a material breach that is not put right within "
                    "thirty days of written notice, or becomes insolvent."
                ),
            ],
            number="9.1",
            heading_line="Clause 9: Termination",
            heading="Termination",
        ),
        clause(
            "force_majeure",
            [
                (
                    "10.1 Neither party is liable for a failure to perform caused "
                    "by an event outside its reasonable control, including flood, "
                    "fire, strike, or a government order, provided it notifies "
                    "the other party promptly."
                ),
            ],
            number="10.1",
            heading_line="Clause 10: Force Majeure",
            heading="Force Majeure",
        ),
        clause(
            "assignment",
            [
                (
                    "11.1 Neither party may assign this Agreement or any right "
                    "under it without the other party's written consent, except "
                    "to a company in the same group on written notice."
                ),
            ],
            number="11.1",
            heading_line="Clause 11: General",
            heading="General",
        ),
        clause(
            "governing_law",
            [
                (
                    "11.2 This Agreement is governed by the laws of Pakistan, and "
                    "the courts of Lahore have exclusive jurisdiction over any "
                    "dispute arising from it."
                ),
            ],
            number="11.2",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "11.3 The parties shall first try to settle any dispute by "
                    "negotiation for thirty days. If they cannot agree, either "
                    "party may refer the dispute to arbitration in Lahore."
                ),
            ],
            number="11.3",
        ),
        clause(
            "notices",
            [
                (
                    "11.4 Any notice under this Agreement must be in writing and "
                    "sent by email to the address the other party has notified, "
                    "or delivered by hand to its registered office."
                ),
            ],
            number="11.4",
        ),
    ],
    "trailer": [
        "Signed for Orbit Trading (Private) Limited: ________________________ Date: __________",
        "Signed for Vertex Electronics (Private) Limited: ________________________ Date: __________",
    ],
}

# --- Contract 7: NDA (PDF, mixed unnumbered + "Clause N:") -----------------

NDA_01 = {
    "id": "m2b-nda-01",
    "split": "eval",
    "kind": "pdf",
    "contract_type": "nda",
    "title": "NON-DISCLOSURE AGREEMENT",
    "parties": (
        "Between Falcon Ventures (Private) Limited and "
        "Jasmine Cosmetics (Private) Limited."
    ),
    "preamble": [
        (
            "This Agreement is made on 12 April 2027 between Falcon Ventures "
            "(Private) Limited and Jasmine Cosmetics (Private) Limited. The "
            "parties are discussing a possible distribution arrangement and "
            "will share confidential information for that purpose."
        )
    ],
    "clauses": [
        clause(
            "confidentiality",
            [
                (
                    "The Recipient shall keep all information shared under this "
                    "Agreement strictly confidential, shall not disclose it to "
                    "any person other than its directors, employees, and "
                    "professional advisers who need to know it, and shall use it "
                    "only to evaluate the proposed arrangement."
                ),
            ],
            heading_line="Confidentiality",
            heading="Confidentiality",
        ),
        clause(
            "definitions",
            [
                (
                    '1.1 "Confidential Information" means all information disclosed '
                    "by one party to the other for the purpose of evaluating the "
                    "proposed arrangement, in any form, that is marked "
                    "confidential or that a reasonable person would treat as "
                    "confidential."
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
                    '1.2 "Purpose" means evaluating whether the parties should '
                    "enter into a distribution arrangement for cosmetics "
                    "products."
                ),
            ],
            number="1.2",
        ),
        clause(
            "term",
            [
                (
                    "This Agreement begins on the date both parties have signed "
                    "it and continues for eighteen months. The confidentiality "
                    "duties continue for two years after it ends."
                ),
            ],
            heading_line="Term",
            heading="Term",
        ),
        clause(
            "survival",
            [
                (
                    "2.1 The duties in the confidentiality section continue after "
                    "this Agreement ends, for two years."
                ),
            ],
            number="2.1",
            heading_line="Clause 2: Survival",
            heading="Survival",
            secondary="confidentiality",
        ),
        clause(
            "non_solicitation",
            [
                (
                    "3.1 Neither party shall, during the term of this Agreement "
                    "and for six months after it ends, seek to employ any "
                    "employee of the other party who was involved in the "
                    "discussions, unless the other party agrees in writing first."
                ),
            ],
            number="3.1",
            heading_line="Clause 3: Non-Solicitation",
            heading="Non-Solicitation",
        ),
        clause(
            "notices",
            [
                (
                    "4.1 Notices must be in writing and sent by email to the "
                    "address each party notified to the other."
                ),
            ],
            number="4.1",
            heading_line="Clause 4: Notices",
            heading="Notices",
        ),
        clause(
            "governing_law",
            [
                (
                    "5.1 This Agreement is governed by the laws of Pakistan, and "
                    "the courts of Lahore have exclusive jurisdiction."
                ),
            ],
            number="5.1",
            heading_line="Clause 5: Governing Law",
            heading="Governing Law",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "6.1 This Agreement is the entire agreement between the "
                    "parties about its subject matter and replaces all earlier "
                    "discussions and understandings."
                ),
            ],
            number="6.1",
            heading_line="Clause 6: Entire Agreement",
            heading="Entire Agreement",
        ),
        clause(
            "liability_cap",
            [
                (
                    "7.1 Each party's total liability under this Agreement "
                    "is limited to five hundred thousand rupees (PKR 500,000) "
                    "in any twelve-month period."
                ),
            ],
            number="7.1",
            heading_line="Clause 7: Limitation of Liability",
            heading="Limitation of Liability",
        ),
        clause(
            "other",
            [
                (
                    "Closing notes: the parties will meet monthly while the "
                    "discussions continue, will share drafts by email, and will "
                    "keep a shared list of open questions. Either party may stop "
                    "the discussions at any time without giving a reason."
                ),
            ],
            heading_line="Closing Notes",
            heading="Closing Notes",
            ambiguous=True,
        ),
    ],
    "trailer": [
        "Signed for Falcon Ventures (Private) Limited: ________________________ Date: __________",
        "Signed for Jasmine Cosmetics (Private) Limited: ________________________ Date: __________",
    ],
}

CONTRACTS = [
    LICENCE_01,
    CONSULT_01,
    DIST_01,
    SUPPLY_01,
    SUPPORT_01,
    RESELLER_01,
    NDA_01,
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
                    "m2b-eval-1 dataset generator (machine-authored synthetic gold)"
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
        f"{len(MANIFEST['splits']['eval'])} eval"
    )


if __name__ == "__main__":
    main()

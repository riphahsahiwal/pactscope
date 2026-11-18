#!/usr/bin/env python3
"""Generate the M2-A clause-evaluation dataset (dataset version ``m2a-eval-1``).

Synthetic-only, deterministic, no external data. Every contract is built
from EXPLICIT clause markup in this file: each clause is a data record
(number, heading, taxonomy label, body paragraphs, optional table) and
the source documents are rendered from those records. Expected clause
boundaries are therefore authored in the dataset definition, never
derived from the segmentation code under test (there is no segmentation
code in this script at all).

How expected offsets are computed (independence rule, docs/m2/03):
the generator renders each contract to PDF (reportlab) or DOCX
(python-docx), runs the REAL M1 extraction (``app.services.extraction``)
over the rendered bytes, and locates each clause's expected text in
that extracted text by exact search. Offsets are therefore in the exact
coordinate system a segmenter sees (the extracted document text), and
no segmentation implementation is involved anywhere in the process.
If any expected text is not found exactly once, generation fails loudly.

Determinism follows the M1 generator pattern: PDF creation dates and
document IDs are pinned by length-preserving replacement, DOCX zips are
rewritten with fixed entry timestamps. Generate twice and the bytes
(and SHA-256s) are identical.

Output: ``backend/tests/fixtures/m2-eval/`` — one file per contract plus
``manifest.json`` (SHA-256, page counts, expected clauses with offsets,
split assignment). Generated files are committed, never hand-edited;
fix this script and regenerate.

Annotation rules follow docs/m2/02-taxonomy-annotation.md (taxonomy
v0.2, schema v0.2): sub-clauses (1.1, 1.1(a)) are separate expected
clauses with a parent link (§3.3, §3.5); a section heading belongs to
the first sub-clause under it (§3.3 — "start at the clause's heading");
titles, recitals, and signature blocks are NOT clauses (§3.2) and are
rendered as non-clause text; ambiguous regions are one clause labelled
``other`` with low confidence (§4.4). Parent sections are NOT separate
expected spans in this dataset version: the M2 evaluation relies on a
one-label-per-span assumption (02 §4.1), so hierarchy is recorded via
``parent_number`` on each sub-clause and parent-span accuracy is out
of scope for m2a-eval-1. See docs/m2/03-evaluation.md §3 for the full
account of these decisions.

Usage: ``backend/.venv/bin/python scripts/generate-m2-eval-dataset.py``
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
OUT = BACKEND / "tests" / "fixtures" / "m2-eval"

sys.path.insert(0, str(BACKEND))

DATASET_VERSION = "m2a-eval-1"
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
    "annotator": "m2a-eval-1 dataset generator (machine-authored synthetic gold)",
    "review_status": (
        "unreviewed — D-10 expert review still open; annotations are "
        "provisional, not legally validated (02 §5)."
    ),
    "provenance": (
        "Entirely synthetic invented text, authored in "
        "scripts/generate-m2-eval-dataset.py. No external dataset, no real "
        "contracts, no real names. Fresh text written for this dataset; "
        "it mirrors the L3 corpus contract types (NDA / service / supply) "
        "but copies no corpus text."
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
# Clause / contract definitions. Each clause is explicit markup: number,
# heading, taxonomy label, body paragraphs, optional table rows, and
# whether the region is deliberately ambiguous (expected label `other`,
# low-confidence). A clause with number=None and heading=None is an
# unnumbered, unheaded block of text.
# ---------------------------------------------------------------------------


def clause(
    label: str,
    body: list[str],
    number: str | None = None,
    heading: str | None = None,
    table: list[list[str]] | None = None,
    ambiguous: bool = False,
    span_page_break: bool = False,
    span_clause_number: str | None = None,
    sub_labels: dict[str, dict[str, str | None]] | None = None,
) -> dict:
    """One SECTION of a contract (not necessarily one expected clause).

    A numbered section's body paragraphs each start with a sub-clause
    number ("1.1", "2.1(a)"); ``derive_clauses`` expands the section
    into one expected clause per sub-clause (v0.2 §3.3/§3.5). An
    unnumbered section (number None) is a single expected clause.
    ``sub_labels`` maps a sub-clause number to {"label", "secondary"}
    overrides; ``span_clause_number`` names the sub-clause that spans
    a PDF page break (replaces the old whole-section flag).
    """
    return {
        "number": number,
        "heading": heading,
        "label": label,
        "body": body,
        "table": table or [],
        "ambiguous": ambiguous,
        "span_page_break": span_page_break,
        "span_clause_number": span_clause_number,
        "sub_labels": sub_labels or {},
    }


def heading_line(c: dict) -> str | None:
    """The full heading line as rendered, e.g. ``"1. DEFINITIONS"``.

    Derived clauses carry the exact line (section number + heading);
    the fallback recomputes it for section records.
    """
    if c.get("heading_line"):
        return c["heading_line"]
    if c["number"] and c["heading"]:
        return f"{c['number']}. {c['heading']}"
    if c["heading"]:
        return c["heading"]
    return None


def pdf_lines(c: dict) -> list[str]:
    """Display lines for a clause in a PDF: heading + wrapped body."""
    lines: list[str] = []
    head = heading_line(c)
    if head:
        lines.append(head)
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
    head = heading_line(c)
    if head:
        parts.append(head)
    parts.extend(c["body"])
    for row in c["table"]:
        parts.append(" | ".join(row))
    return parts


_SUBCLAUSE_RE = re.compile(r"^(\d+\.\d+(?:\([a-z]\))?)\s+(.*)$", re.DOTALL)


def _parent_number(number: str | None) -> str | None:
    """Parent section number for a sub-clause number (v0.2 §3.5)."""
    if number is None:
        return None
    if "(" in number:
        return number.split("(")[0]
    if "." in number:
        return number.split(".")[0]
    return None


def derive_clauses(contract: dict) -> list[dict]:
    """Expand a contract's sections into expected clauses (v0.2 §3.3/§3.5).

    - A numbered section becomes one expected clause per numbered
      sub-clause (1.1, 2.1(a), ...), each labelled on its own content
      (default: the section label; ``sub_labels`` overrides).
    - The section heading attaches to the FIRST sub-clause's span.
    - An unnumbered section is a single expected clause.
    - Body paragraphs with no leading number append to the current
      sub-clause (or, before any number, form a section-level clause).
    - A table attaches to the section's first derived clause.
    Each derived clause carries ``parent_number`` (None for top-level),
    ``secondary_candidate``, ``classification_confidence`` (expected:
    0.9 numbered, 0.7 unnumbered, 0.3 ambiguous/other) and ``notes``.
    """
    derived: list[dict] = []
    for section in contract["clauses"]:
        number, heading = section["number"], section["heading"]
        if number is None:
            derived.append(
                {
                    "number": None,
                    "heading": heading,
                    "heading_line": heading,
                    "label": section["label"],
                    "secondary_candidate": None,
                    "body": list(section["body"]),
                    "table": list(section["table"]),
                    "ambiguous": section["ambiguous"],
                    "parent_number": None,
                    "span_page_break": False,
                    "classification_confidence": (0.3 if section["ambiguous"] else 0.7),
                    "notes": (
                        "Ambiguous region: no taxonomy label fits; one "
                        "clause, low confidence (02 §4.4)."
                        if section["ambiguous"]
                        else "Unnumbered section; labelled on its body alone."
                    ),
                }
            )
            continue
        current: dict | None = None
        first = True
        for para in section["body"]:
            match = _SUBCLAUSE_RE.match(para)
            if match:
                sub_number, _rest = match.group(1), match.group(2)
                override = section["sub_labels"].get(sub_number, {})
                label = override.get("label") or section["label"]
                current = {
                    "number": sub_number,
                    "heading": heading if first else None,
                    "heading_line": (
                        f"{number}. {heading}" if first and heading else None
                    ),
                    "label": label,
                    "secondary_candidate": override.get("secondary"),
                    "body": [para],
                    "table": list(section["table"]) if first else [],
                    "ambiguous": section["ambiguous"],
                    "parent_number": _parent_number(sub_number),
                    "span_page_break": (
                        section.get("span_clause_number") == sub_number
                    ),
                    "classification_confidence": 0.9,
                    "notes": (
                        "Section heading attached to first sub-clause (02 §3.3)."
                        if first
                        else "Sub-clause; labelled on its own content (02 §4.2)."
                    ),
                }
                derived.append(current)
                first = False
            elif current is not None:
                current["body"].append(para)
            else:
                # Intro body before any numbered sub-clause: the section
                # heading itself is a clause with its own body.
                current = {
                    "number": number,
                    "heading": heading,
                    "heading_line": f"{number}. {heading}" if heading else None,
                    "label": section["label"],
                    "secondary_candidate": None,
                    "body": [para],
                    "table": list(section["table"]),
                    "ambiguous": section["ambiguous"],
                    "parent_number": None,
                    "span_page_break": False,
                    "classification_confidence": 0.9,
                    "notes": "Section clause with its own intro body.",
                }
                derived.append(current)
                first = False
    return derived


# --- DEV contracts ---------------------------------------------------------

DEV_NDA_01 = {
    "id": "dev-nda-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "nda",
    "title": "MUTUAL NON-DISCLOSURE AGREEMENT",
    "parties": "Between Harbourline Foods Ltd and Kestrel Components Ltd.",
    "preamble": [
        (
            "This Agreement is made on 12 January 2026 between Harbourline Foods Ltd "
            "and Kestrel Components Ltd, who wish to discuss a possible supply "
            "arrangement and need to share confidential information to do so."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Confidential Information" means all information disclosed by '
                    "one party to the other in connection with the proposed supply "
                    "arrangement, whether in writing, orally, or by inspection, and "
                    "marked or identified as confidential when it is disclosed."
                ),
                (
                    '1.2 "Representatives" means the directors, employees, and '
                    "professional advisers of a party who need to know the "
                    "Confidential Information for the Purpose."
                ),
                (
                    '1.3 "Purpose" means evaluating whether the parties should enter '
                    "into a supply arrangement for precision food-packaging components."
                ),
            ],
            number="1",
            heading="DEFINITIONS",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.1 The Recipient shall keep the Confidential Information strictly "
                    "confidential and shall not disclose it to any person other than "
                    "its Representatives."
                ),
                (
                    "2.1(a) Each Representative who receives Confidential Information "
                    "must be told that it is confidential before it is shared."
                ),
                (
                    "2.1(b) The Recipient must keep a written record of which "
                    "Representatives received which documents, and produce that "
                    "record on request."
                ),
                (
                    "2.2 The Recipient shall use the Confidential Information only for "
                    "the Purpose and shall protect it with at least the same care as "
                    "it uses for its own confidential information."
                ),
            ],
            number="2",
            heading="CONFIDENTIALITY OBLIGATIONS",
        ),
        clause(
            "term",
            [
                (
                    "3.1 This Agreement starts on the date it is signed by both parties "
                    "and continues for two years from that date, unless it is ended "
                    "earlier under clause 3.2."
                ),
                (
                    "3.2 Either party may end this Agreement at any time by giving the "
                    "other party 30 days' written notice."
                ),
            ],
            number="3",
            heading="TERM",
            sub_labels={"3.2": {"label": "termination", "secondary": "term"}},
        ),
        clause(
            "non_solicitation",
            [
                (
                    "4.1 Neither party shall, during the term of this Agreement and for "
                    "six months after it ends, seek to employ any employee of the "
                    "other party who was involved in the discussions under this "
                    "Agreement, unless the other party agrees in writing first."
                ),
            ],
            number="4",
            heading="NON-SOLICITATION",
        ),
        clause(
            "survival",
            [
                (
                    "5.1 The duties in clauses 2 and 4 continue after this Agreement "
                    "ends, for three years in the case of clause 2 and for six months "
                    "in the case of clause 4."
                ),
            ],
            number="5",
            heading="SURVIVAL",
        ),
        clause(
            "liability_cap",
            [
                (
                    "6.1 Neither party limits its liability for death or personal injury "
                    "caused by negligence, for fraud, or for any liability that cannot "
                    "be limited by law."
                ),
                (
                    "6.2 Subject to clause 6.1, each party's total liability under this "
                    "Agreement is limited to 50,000 pounds in any 12-month period."
                ),
            ],
            number="6",
            heading="LIMITATION OF LIABILITY",
        ),
        clause(
            "governing_law",
            [
                (
                    "7.1 This Agreement is governed by the laws of England and Wales, "
                    "and the courts of England and Wales have exclusive jurisdiction "
                    "over any dispute arising from it."
                ),
            ],
            number="7",
            heading="GOVERNING LAW",
        ),
        clause(
            "notices",
            [
                (
                    "8.1 Any notice under this Agreement must be in writing and sent by "
                    "email to the address notified by the other party, or delivered "
                    "by hand to its registered office."
                ),
                (
                    "8.2 A notice sent by email is treated as received when the sender "
                    "receives no delivery-failure message within 24 hours."
                ),
            ],
            number="8",
            heading="NOTICES",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "9.1 This Agreement is the entire agreement between the parties "
                    "about its subject matter and replaces all earlier discussions "
                    "and understandings."
                ),
                (
                    "9.2 This Agreement may only be changed by a written document "
                    "signed by both parties."
                ),
            ],
            number="9",
            heading="ENTIRE AGREEMENT",
        ),
    ],
    "trailer": [
        "Signed for Harbourline Foods Ltd: ________________________ Date: __________",
        "Signed for Kestrel Components Ltd: ________________________ Date: __________",
    ],
}

DEV_SERVICE_01 = {
    "id": "dev-service-01",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "service",
    "title": "SERVICES AGREEMENT",
    "parties": "Between Aldergate Logistics Ltd and Beacon Retail Group Ltd.",
    "preamble": [
        (
            "This Agreement is made on 3 February 2026 between Aldergate Logistics "
            "Ltd (the Supplier) and Beacon Retail Group Ltd (the Customer). The "
            "Supplier will provide warehousing and delivery services to the Customer "
            "on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "delivery",
            [
                (
                    "1.1 The Supplier shall provide the warehousing and delivery "
                    "services described in Schedule 1 (the Services) with reasonable "
                    "skill and care, in line with good industry practice."
                ),
                (
                    "1.2 The Supplier shall provide a named account manager and shall "
                    "give the Customer 30 days' notice of any change to that person."
                ),
                (
                    "1.3 Any change to the Services must be agreed in writing and "
                    "recorded in a change note signed by both parties."
                ),
            ],
            number="1",
            heading="SERVICES",
            sub_labels={"1.2": {"label": "delivery", "secondary": "notices"}},
        ),
        clause(
            "payment",
            [
                (
                    "2.1 The Customer shall pay the fees set out in the table below. "
                    "Fees are exclusive of value added tax, which is payable in "
                    "addition at the applicable rate."
                ),
                (
                    "2.2 Invoices are payable within 30 days of receipt. Amounts "
                    "overdue by more than 14 days bear interest at 4% per year above "
                    "the Bank of England base rate, accruing daily."
                ),
            ],
            number="2",
            heading="FEES AND PAYMENT",
            table=[
                ["Service", "Monthly fee"],
                ["Warehousing", "4,800 pounds"],
                ["Local delivery", "2,150 pounds"],
            ],
        ),
        clause(
            "warranties",
            [
                (
                    "3.1 Each party warrants that it has the authority to enter into "
                    "this Agreement and that it will comply with all applicable laws."
                ),
                (
                    "3.2 The Supplier warrants that the Services will be performed by "
                    "suitably qualified staff and will conform in all material "
                    "respects to Schedule 1."
                ),
                (
                    "3.3 Except as expressly stated in this Agreement, all other "
                    "warranties are excluded to the fullest extent permitted by law."
                ),
            ],
            number="3",
            heading="WARRANTIES",
        ),
        clause(
            "liability_cap",
            [
                (
                    "4.1 Neither party limits its liability for death or personal injury "
                    "caused by negligence, for fraud, or for any liability that cannot "
                    "be limited by law."
                ),
                (
                    "4.2 Subject to clause 4.1, each party's total aggregate liability "
                    "in any 12-month period is limited to 250,000 pounds, and neither "
                    "party is liable for loss of profits, loss of revenue, or indirect "
                    "or consequential loss, even if it was advised that such loss was "
                    "possible. This limit applies to every claim arising under or in "
                    "connection with this Agreement, however it arises, and the "
                    "parties agree that the limit is reasonable given the fees payable "
                    "under clause 2 and the insurance each party is expected to hold."
                ),
            ],
            number="4",
            heading="LIABILITY",
            span_clause_number="4.2",
        ),
        clause(
            "indemnity",
            [
                (
                    "5.1 The Supplier shall indemnify the Customer against any claim "
                    "that the Services infringe a third party's intellectual property "
                    "rights, provided the Customer gives prompt notice and sole "
                    "control of the defence to the Supplier."
                ),
            ],
            number="5",
            heading="INDEMNITY",
        ),
        clause(
            "ip",
            [
                (
                    "6.1 All intellectual property in materials created by the Supplier "
                    "specifically for the Customer belongs to the Customer on payment "
                    "of the relevant fees."
                ),
                (
                    "6.2 The Supplier retains ownership of its pre-existing materials "
                    "and grants the Customer a licence to use them for the Services."
                ),
            ],
            number="6",
            heading="INTELLECTUAL PROPERTY",
        ),
        clause(
            "term",
            [
                (
                    "7.1 This Agreement starts on the Effective Date and continues for "
                    "an initial term of 24 months, then renews automatically for "
                    "successive 12-month periods unless either party gives 90 days' "
                    "written notice."
                ),
            ],
            number="7",
            heading="TERM AND RENEWAL",
            sub_labels={"7.1": {"label": "term", "secondary": "renewal"}},
        ),
        clause(
            "termination",
            [
                (
                    "8.1 Either party may terminate immediately if the other commits a "
                    "material breach that is not remedied within 30 days of written "
                    "notice, or becomes insolvent."
                ),
                (
                    "8.2 On termination, the Customer shall pay for all Services "
                    "performed up to the termination date, and the Supplier shall "
                    "return all Customer materials within 14 days."
                ),
            ],
            number="8",
            heading="TERMINATION",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "9.1 The parties shall first attempt to resolve any dispute by "
                    "negotiation between senior managers for 30 days."
                ),
                (
                    "9.2 If the dispute is not resolved, it shall be finally settled "
                    "by arbitration in London under the rules of the London Court of "
                    "International Arbitration."
                ),
            ],
            number="9",
            heading="DISPUTES",
        ),
        clause(
            "governing_law",
            [
                "10.1 This Agreement is governed by the laws of England and Wales.",
            ],
            number="10",
            heading="GOVERNING LAW",
        ),
    ],
}

DEV_SUPPLY_01 = {
    "id": "dev-supply-01",
    "split": "dev",
    "kind": "docx",
    "contract_type": "supply",
    "title": "SUPPLY AGREEMENT",
    "parties": "Between Copperfield Manufacturing Ltd and Dunmore Supplies Ltd.",
    "preamble": [
        (
            "This Agreement is made on 20 February 2026 between Copperfield "
            "Manufacturing Ltd (the Buyer) and Dunmore Supplies Ltd (the Seller). "
            "The Seller will supply packaging materials to the Buyer on the terms "
            "set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                '1.1 "Goods" means the packaging materials described in Schedule 1.',
                (
                    '1.2 "Delivery Date" means the date stated in the relevant purchase '
                    "order, or, if no date is stated, 10 business days after the order."
                ),
            ],
            number="1",
            heading="DEFINITIONS",
        ),
        clause(
            "delivery",
            [
                (
                    "The Seller shall deliver the Goods to the Buyer's warehouse by "
                    "the Delivery Date, packed so that they arrive undamaged."
                ),
                (
                    "The Buyer shall inspect the Goods within 5 business days of "
                    "delivery and notify the Seller of any defect in that period. "
                    "Goods not rejected in that period are treated as accepted."
                ),
                (
                    "Delivery is made in the quantities and on the dates in the "
                    "schedule below, unless the parties agree a change in writing."
                ),
            ],
            heading="DELIVERY AND ACCEPTANCE",
            table=[
                ["Shipment", "Quantity"],
                ["March delivery", "12,000 units"],
                ["April delivery", "15,000 units"],
            ],
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Buyer shall pay the prices in Schedule 2 within 30 days "
                    "of receipt of a correct invoice."
                ),
                (
                    "3.2 If the Buyer disputes an invoice, it must pay the undisputed "
                    "part on time and give written reasons for the dispute within 10 "
                    "business days."
                ),
            ],
            number="3",
            heading="PRICE AND PAYMENT",
        ),
        clause(
            "warranties",
            [
                (
                    "The Seller warrants that the Goods will conform to Schedule 1, "
                    "will be of satisfactory quality, and will be free from defects "
                    "in materials and workmanship for 12 months from delivery."
                ),
                (
                    "If the Goods do not conform, the Seller shall, at the Buyer's "
                    "choice, replace them or refund the price paid for them."
                ),
            ],
            heading="WARRANTIES",
        ),
        clause(
            "liability_cap",
            [
                (
                    "5.1 Neither party limits its liability for death or personal "
                    "injury caused by negligence, for fraud, or for any liability "
                    "that cannot be limited by law."
                ),
                (
                    "5.2 Subject to clause 5.1, each party's total liability is limited "
                    "to the price paid for the Goods in the 12 months before the claim."
                ),
            ],
            number="5",
            heading="LIMITATION OF LIABILITY",
        ),
        clause(
            "force_majeure",
            [
                (
                    "6.1 Neither party is liable for a failure to perform caused by an "
                    "event outside its reasonable control, including flood, fire, "
                    "strike, or a government order, provided it notifies the other "
                    "party promptly and takes reasonable steps to resume performance."
                ),
                (
                    "6.2 If the event continues for more than 60 days, either party "
                    "may terminate the affected orders by written notice."
                ),
            ],
            number="6",
            heading="FORCE MAJEURE",
            sub_labels={"6.2": {"label": "force_majeure", "secondary": "termination"}},
        ),
        clause(
            "term",
            [
                (
                    "7.1 This Agreement starts on the date it is signed and continues "
                    "for 12 months, then renews for further 12-month periods unless "
                    "either party gives 60 days' written notice."
                ),
            ],
            number="7",
            heading="TERM",
        ),
        clause(
            "termination",
            [
                (
                    "8.1 Either party may terminate immediately if the other commits a "
                    "material breach that is not remedied within 30 days of written "
                    "notice."
                ),
            ],
            number="8",
            heading="TERMINATION",
        ),
        clause(
            "governing_law",
            [
                "9.1 This Agreement is governed by the laws of England and Wales.",
            ],
            number="9",
            heading="GOVERNING LAW",
        ),
    ],
}

DEV_NDA_02 = {
    "id": "dev-nda-02",
    "split": "dev",
    "kind": "pdf",
    "contract_type": "nda",
    "title": "CONFIDENTIALITY AGREEMENT",
    "parties": "Between Ember & Vine Ltd and Foxglove Trading Ltd.",
    "preamble": [
        (
            "This Agreement is made on 5 March 2026 between Ember & Vine Ltd and "
            "Foxglove Trading Ltd. The parties are discussing a possible joint "
            "marketing campaign and will share confidential information for that purpose."
        )
    ],
    "clauses": [
        clause(
            "confidentiality",
            [
                (
                    "The Recipient shall keep all information shared under this "
                    "Agreement strictly confidential, shall not disclose it to any "
                    "person other than its directors, employees, and professional "
                    "advisers who need to know it, and shall use it only to evaluate "
                    "the proposed campaign."
                ),
            ],
            heading="CONFIDENTIALITY",
        ),
        clause(
            "definitions",
            [
                (
                    '1.1 "Confidential Information" means all information disclosed by '
                    "one party to the other for the purpose of evaluating the proposed "
                    "campaign, in any form, that is marked confidential or that a "
                    "reasonable person would treat as confidential."
                ),
            ],
            number="1",
            heading="DEFINITIONS",
        ),
        clause(
            "term",
            [
                (
                    "This Agreement begins on the date both parties have signed it and "
                    "continues for 18 months. The confidentiality duties continue for "
                    "two years after it ends."
                ),
            ],
            heading="TERM",
        ),
        clause(
            "data_protection",
            [
                (
                    "2.1 Where a party shares personal data under this Agreement, it "
                    "shall do so lawfully, shall share only the data needed for the "
                    "Purpose, and shall delete it when the Purpose is complete or "
                    "when the other party asks it to do so."
                ),
            ],
            number="2",
            heading="DATA PROTECTION",
        ),
        clause(
            "other",
            [
                (
                    "General notes: the parties will meet monthly while the "
                    "discussions continue, will share drafts by email, and will "
                    "keep a shared list of open questions. Either party may stop "
                    "the discussions at any time without giving a reason."
                ),
            ],
            heading="GENERAL NOTES",
            ambiguous=True,
        ),
        clause(
            "survival",
            [
                (
                    "3.1 The duties in the confidentiality section and in clause 2 "
                    "continue after this Agreement ends, for two years."
                ),
            ],
            number="3",
            heading="SURVIVAL",
            sub_labels={"3.1": {"label": "survival", "secondary": "confidentiality"}},
        ),
        clause(
            "notices",
            [
                (
                    "4.1 Notices must be in writing and sent by email to the address "
                    "each party notified to the other."
                ),
            ],
            number="4",
            heading="NOTICES",
        ),
    ],
    "trailer": [
        "Signed for Ember & Vine Ltd: ________________________ Date: __________",
        "Signed for Foxglove Trading Ltd: ________________________ Date: __________",
    ],
}

# --- TEST contracts (held out; never used for rule development) ------------

TEST_NDA_01 = {
    "id": "test-nda-01",
    "split": "test",
    "kind": "pdf",
    "contract_type": "nda",
    "title": "MUTUAL NON-DISCLOSURE AGREEMENT",
    "parties": "Between Greystone Packaging Ltd and Halcyon Office Supplies Ltd.",
    "preamble": [
        (
            "This Agreement is made on 14 April 2026 between Greystone Packaging Ltd "
            "and Halcyon Office Supplies Ltd, who wish to discuss a possible "
            "distribution arrangement and need to share confidential information "
            "to do so."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                (
                    '1.1 "Confidential Information" means all information disclosed by '
                    "one party to the other in connection with the proposed "
                    "distribution arrangement, whether in writing, orally, or by "
                    "inspection, and marked or identified as confidential."
                ),
                (
                    '1.2 "Purpose" means evaluating whether the parties should enter '
                    "into a distribution arrangement for office supplies."
                ),
            ],
            number="1",
            heading="DEFINITIONS",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.1 The Recipient shall keep the Confidential Information strictly "
                    "confidential and shall not disclose it to any person other than "
                    "its Representatives."
                ),
                (
                    "2.1(a) The Recipient must tell each Representative that the "
                    "information is confidential before sharing it."
                ),
                (
                    "2.1(b) The Recipient must not copy the Confidential Information "
                    "except as needed for the Purpose."
                ),
                (
                    "2.2 The Recipient shall use the Confidential Information only for "
                    "the Purpose and shall protect it with reasonable care."
                ),
            ],
            number="2",
            heading="CONFIDENTIALITY OBLIGATIONS",
        ),
        clause(
            "term",
            [
                (
                    "3.1 This Agreement starts on the date it is signed by both parties "
                    "and continues for two years, unless ended earlier under clause 3.2."
                ),
                (
                    "3.2 Either party may end this Agreement by giving 30 days' "
                    "written notice."
                ),
            ],
            number="3",
            heading="TERM",
            sub_labels={"3.2": {"label": "termination", "secondary": "term"}},
        ),
        clause(
            "non_solicitation",
            [
                (
                    "4.1 Neither party shall, during the term and for six months after "
                    "it ends, seek to employ any employee of the other party who was "
                    "involved in the discussions, unless the other party agrees in "
                    "writing first."
                ),
            ],
            number="4",
            heading="NON-SOLICITATION",
        ),
        clause(
            "survival",
            [
                (
                    "5.1 The duties in clauses 2 and 4 continue after this Agreement "
                    "ends, for three years in the case of clause 2."
                ),
            ],
            number="5",
            heading="SURVIVAL",
        ),
        clause(
            "liability_cap",
            [
                (
                    "6.1 Neither party limits its liability for death or personal injury "
                    "caused by negligence, for fraud, or for any liability that cannot "
                    "be limited by law."
                ),
                (
                    "6.2 Subject to clause 6.1, each party's total liability under this "
                    "Agreement is limited to 75,000 pounds in any 12-month period."
                ),
            ],
            number="6",
            heading="LIMITATION OF LIABILITY",
        ),
        clause(
            "assignment",
            [
                (
                    "7.1 Neither party may assign this Agreement or any right under it "
                    "without the other party's written consent, except to a group "
                    "company on written notice."
                ),
            ],
            number="7",
            heading="ASSIGNMENT",
        ),
        clause(
            "governing_law",
            [
                (
                    "8.1 This Agreement is governed by the laws of England and Wales, "
                    "and the courts of England and Wales have exclusive jurisdiction."
                ),
            ],
            number="8",
            heading="GOVERNING LAW",
        ),
        clause(
            "notices",
            [
                (
                    "9.1 Any notice must be in writing and sent by email to the address "
                    "notified by the other party, or delivered by hand to its "
                    "registered office."
                ),
            ],
            number="9",
            heading="NOTICES",
        ),
        clause(
            "entire_agreement",
            [
                (
                    "10.1 This Agreement is the entire agreement between the parties "
                    "about its subject matter."
                ),
                (
                    "10.2 This Agreement may only be changed by a written document "
                    "signed by both parties."
                ),
            ],
            number="10",
            heading="ENTIRE AGREEMENT",
        ),
    ],
}

TEST_SERVICE_01 = {
    "id": "test-service-01",
    "split": "test",
    "kind": "pdf",
    "contract_type": "service",
    "title": "SERVICES AGREEMENT",
    "parties": "Between Ironwood Distribution Ltd and Juniper Catering Ltd.",
    "preamble": [
        (
            "This Agreement is made on 28 April 2026 between Ironwood Distribution "
            "Ltd (the Supplier) and Juniper Catering Ltd (the Customer). The "
            "Supplier will provide cold-storage and delivery services to the "
            "Customer on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "delivery",
            [
                (
                    "1.1 The Supplier shall provide the cold-storage and delivery "
                    "services described in Schedule 1 (the Services) with reasonable "
                    "skill and care, in line with good industry practice."
                ),
                (
                    "1.2 The Supplier shall keep the storage temperature within the "
                    "range stated in Schedule 1 and shall record it daily."
                ),
            ],
            number="1",
            heading="SERVICES",
        ),
        clause(
            "payment",
            [
                (
                    "2.1 The Customer shall pay the fees set out in the table below. "
                    "Fees are exclusive of value added tax, which is payable in "
                    "addition at the applicable rate."
                ),
                (
                    "2.2 Invoices are payable within 30 days of receipt. Amounts "
                    "overdue by more than 14 days bear interest at 4% per year above "
                    "the Bank of England base rate."
                ),
            ],
            number="2",
            heading="FEES AND PAYMENT",
            table=[
                ["Service", "Monthly fee"],
                ["Cold storage", "3,900 pounds"],
                ["Daily delivery", "1,850 pounds"],
            ],
        ),
        clause(
            "data_protection",
            [
                (
                    "3.1 Where the Supplier processes personal data on behalf of the "
                    "Customer, it shall do so only on the Customer's written "
                    "instructions, shall keep the data secure, and shall delete it "
                    "when the Services end or when the Customer asks it to do so."
                ),
                (
                    "3.2 The Supplier shall notify the Customer promptly if it becomes "
                    "aware of a personal data breach affecting the Customer's data."
                ),
            ],
            number="3",
            heading="DATA PROTECTION",
        ),
        clause(
            "warranties",
            [
                (
                    "4.1 Each party warrants that it has the authority to enter into "
                    "this Agreement and that it will comply with all applicable laws."
                ),
                (
                    "4.2 The Supplier warrants that the Services will be performed by "
                    "suitably qualified staff and will conform to Schedule 1."
                ),
            ],
            number="4",
            heading="WARRANTIES",
        ),
        clause(
            "liability_cap",
            [
                (
                    "5.1 Neither party limits its liability for death or personal injury "
                    "caused by negligence, for fraud, or for any liability that cannot "
                    "be limited by law."
                ),
                (
                    "5.2 Subject to clause 5.1, each party's total aggregate liability "
                    "in any 12-month period is limited to 180,000 pounds, and neither "
                    "party is liable for loss of profits, loss of revenue, or indirect "
                    "or consequential loss, even if advised that such loss was "
                    "possible. This limit applies to every claim arising under or in "
                    "connection with this Agreement, however it arises, and the "
                    "parties agree that the limit is reasonable given the fees payable "
                    "under clause 2 and the insurance each party is expected to hold."
                ),
            ],
            number="5",
            heading="LIABILITY",
            span_clause_number="5.2",
        ),
        clause(
            "indemnity",
            [
                (
                    "6.1 The Supplier shall indemnify the Customer against any claim "
                    "that the Services infringe a third party's intellectual property "
                    "rights, provided the Customer gives prompt notice and sole "
                    "control of the defence to the Supplier."
                ),
            ],
            number="6",
            heading="INDEMNITY",
        ),
        clause(
            "ip",
            [
                (
                    "7.1 All intellectual property in materials created by the Supplier "
                    "specifically for the Customer belongs to the Customer on payment "
                    "of the relevant fees."
                ),
                (
                    "7.2 The Supplier retains ownership of its pre-existing materials "
                    "and grants the Customer a licence to use them for the Services."
                ),
            ],
            number="7",
            heading="INTELLECTUAL PROPERTY",
        ),
        clause(
            "termination",
            [
                (
                    "8.1 Either party may terminate immediately if the other commits a "
                    "material breach that is not remedied within 30 days of written "
                    "notice, or becomes insolvent."
                ),
            ],
            number="8",
            heading="TERMINATION",
        ),
        clause(
            "renewal",
            [
                (
                    "9.1 After the initial term of 24 months, this Agreement renews "
                    "automatically for successive 12-month periods unless either party "
                    "gives 90 days' written notice before the end of the current period."
                ),
            ],
            number="9",
            heading="RENEWAL",
        ),
        clause(
            "dispute_resolution",
            [
                (
                    "10.1 The parties shall first attempt to resolve any dispute by "
                    "negotiation between senior managers for 30 days."
                ),
                (
                    "10.2 If the dispute is not resolved, it shall be finally settled "
                    "by arbitration in London under the rules of the London Court of "
                    "International Arbitration."
                ),
            ],
            number="10",
            heading="DISPUTES",
        ),
    ],
}

TEST_SUPPLY_01 = {
    "id": "test-supply-01",
    "split": "test",
    "kind": "docx",
    "contract_type": "supply",
    "title": "SUPPLY AGREEMENT",
    "parties": "Between Aldergate Logistics Ltd and Copperfield Manufacturing Ltd.",
    "preamble": [
        (
            "This Agreement is made on 9 May 2026 between Aldergate Logistics Ltd "
            "(the Buyer) and Copperfield Manufacturing Ltd (the Seller). The Seller "
            "will supply timber packaging to the Buyer on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "definitions",
            [
                '1.1 "Goods" means the timber packaging described in Schedule 1.',
                (
                    '1.2 "Delivery Date" means the date stated in the relevant purchase '
                    "order, or, if no date is stated, 10 business days after the order."
                ),
            ],
            number="1",
            heading="DEFINITIONS",
        ),
        clause(
            "delivery",
            [
                (
                    "The Seller shall deliver the Goods to the Buyer's depot by the "
                    "Delivery Date, packed so that they arrive undamaged."
                ),
                (
                    "The Buyer shall inspect the Goods within 5 business days of "
                    "delivery and notify the Seller of any defect in that period."
                ),
                (
                    "Delivery is made in the quantities and on the dates in the "
                    "schedule below, unless the parties agree a change in writing."
                ),
            ],
            heading="DELIVERY AND ACCEPTANCE",
            table=[
                ["Shipment", "Quantity"],
                ["June delivery", "8,000 units"],
                ["July delivery", "9,500 units"],
            ],
        ),
        clause(
            "payment",
            [
                (
                    "3.1 The Buyer shall pay the prices in Schedule 2 within 30 days "
                    "of receipt of a correct invoice."
                ),
                (
                    "3.2 If the Buyer disputes an invoice, it must pay the undisputed "
                    "part on time and give written reasons for the dispute within 10 "
                    "business days."
                ),
            ],
            number="3",
            heading="PRICE AND PAYMENT",
        ),
        clause(
            "warranties",
            [
                (
                    "The Seller warrants that the Goods will conform to Schedule 1, "
                    "will be of satisfactory quality, and will be free from defects "
                    "in materials and workmanship for 12 months from delivery."
                ),
            ],
            heading="WARRANTIES",
        ),
        clause(
            "force_majeure",
            [
                (
                    "5.1 Neither party is liable for a failure to perform caused by an "
                    "event outside its reasonable control, including flood, fire, "
                    "strike, or a government order, provided it notifies the other "
                    "party promptly."
                ),
                (
                    "5.2 If the event continues for more than 60 days, either party "
                    "may terminate the affected orders by written notice."
                ),
            ],
            number="5",
            heading="FORCE MAJEURE",
            sub_labels={"5.2": {"label": "force_majeure", "secondary": "termination"}},
        ),
        clause(
            "liability_cap",
            [
                (
                    "6.1 Neither party limits its liability for death or personal "
                    "injury caused by negligence, for fraud, or for any liability "
                    "that cannot be limited by law."
                ),
                (
                    "6.2 Subject to clause 6.1, each party's total liability is limited "
                    "to the price paid for the Goods in the 12 months before the claim."
                ),
            ],
            number="6",
            heading="LIMITATION OF LIABILITY",
        ),
        clause(
            "term",
            [
                (
                    "7.1 This Agreement starts on the date it is signed and continues "
                    "for 12 months, then renews for further 12-month periods unless "
                    "either party gives 60 days' written notice."
                ),
            ],
            number="7",
            heading="TERM",
        ),
        clause(
            "termination",
            [
                (
                    "8.1 Either party may terminate immediately if the other commits a "
                    "material breach that is not remedied within 30 days of written "
                    "notice."
                ),
            ],
            number="8",
            heading="TERMINATION",
        ),
        clause(
            "governing_law",
            [
                "9.1 This Agreement is governed by the laws of England and Wales.",
            ],
            number="9",
            heading="GOVERNING LAW",
        ),
    ],
}

TEST_SERVICE_02 = {
    "id": "test-service-02",
    "split": "test",
    "kind": "pdf",
    "contract_type": "service",
    "title": "SERVICES AGREEMENT",
    "parties": "Between Dunmore Supplies Ltd and Beacon Retail Group Ltd.",
    "preamble": [
        (
            "This Agreement is made on 21 May 2026 between Dunmore Supplies Ltd "
            "(the Supplier) and Beacon Retail Group Ltd (the Customer). The "
            "Supplier will provide cleaning and facilities services to the Customer "
            "on the terms set out below."
        )
    ],
    "clauses": [
        clause(
            "delivery",
            [
                (
                    "The Supplier shall provide the cleaning and facilities services "
                    "described in Schedule 1 (the Services) with reasonable skill and "
                    "care, in line with good industry practice."
                ),
                (
                    "The Supplier shall provide a named site supervisor and shall give "
                    "the Customer 14 days' notice of any change to that person."
                ),
            ],
            heading="SERVICES",
        ),
        clause(
            "payment",
            [
                (
                    "1.1 The Customer shall pay the fees in Schedule 2. Fees are "
                    "exclusive of value added tax, which is payable in addition at "
                    "the applicable rate."
                ),
                "1.2 Invoices are payable within 30 days of receipt.",
            ],
            number="1",
            heading="FEES AND PAYMENT",
        ),
        clause(
            "confidentiality",
            [
                (
                    "2.1 Each party shall keep the other party's confidential "
                    "information strictly confidential and shall not disclose it to "
                    "any person other than its employees and advisers who need to "
                    "know it for this Agreement."
                ),
                (
                    "2.2 The duty in clause 2.1 continues for two years after this "
                    "Agreement ends."
                ),
            ],
            number="2",
            heading="CONFIDENTIALITY",
        ),
        clause(
            "other",
            [
                (
                    "Miscellaneous notes: the parties will review the service "
                    "levels together each quarter, will share feedback by email, "
                    "and will keep a shared list of open items. Either party may "
                    "raise an item for discussion at any review meeting."
                ),
            ],
            heading="MISCELLANEOUS NOTES",
            ambiguous=True,
        ),
        clause(
            "term",
            [
                (
                    "3.1 This Agreement starts on the Effective Date and continues for "
                    "an initial term of 12 months."
                ),
            ],
            number="3",
            heading="TERM",
        ),
        clause(
            "termination",
            [
                (
                    "4.1 Either party may terminate immediately if the other commits a "
                    "material breach that is not remedied within 30 days of written "
                    "notice."
                ),
            ],
            number="4",
            heading="TERMINATION",
        ),
        clause(
            "liability_cap",
            [
                (
                    "5.1 Neither party limits its liability for death or personal injury "
                    "caused by negligence, for fraud, or for any liability that cannot "
                    "be limited by law."
                ),
                (
                    "5.2 Subject to clause 5.1, each party's total liability in any "
                    "12-month period is limited to 120,000 pounds."
                ),
            ],
            number="5",
            heading="LIMITATION OF LIABILITY",
        ),
        clause(
            "notices",
            [
                (
                    "6.1 Any notice must be in writing and sent by email to the address "
                    "notified by the other party."
                ),
            ],
            number="6",
            heading="NOTICES",
        ),
    ],
    "trailer": [
        "Signed for Dunmore Supplies Ltd: ________________________ Date: __________",
        "Signed for Beacon Retail Group Ltd: ________________________ Date: __________",
    ],
}

CONTRACTS = [
    DEV_NDA_01,
    DEV_SERVICE_01,
    DEV_SUPPLY_01,
    DEV_NDA_02,
    TEST_NDA_01,
    TEST_SERVICE_01,
    TEST_SUPPLY_01,
    TEST_SERVICE_02,
]


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def build_pdf(
    contract: dict, derived: list[dict]
) -> tuple[bytes, list[list[tuple[int | None, str]]]]:
    """Render a contract to PDF: one reportlab page per laid-out page.

    Pagination fills each page with whole clause blocks (a section heading
    stays with its clause) except a clause flagged ``span_page_break``,
    which is split at its midpoint across two pages. Trailer lines
    (signatures — not clauses, v0.2 §3.2) render last as their own block.

    Returns (pdf_bytes, page_layout) where page_layout is a list of pages
    and each page is a list of (clause_index or None for preamble/trailer,
    line) pairs, so expected text can reproduce the page-break position.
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
    for idx, c in enumerate(derived):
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


def build_docx(contract: dict, derived: list[dict]) -> bytes:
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
    for c in derived:
        head = heading_line(c)
        if head:
            doc.add_paragraph(head)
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
    derived: list[dict],
    pages: list,
    page_layout: list | None,
) -> tuple[list[dict], str]:
    """Locate every derived clause in the extracted text; return entries + text.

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
    for index, c in enumerate(derived):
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
                    "m2a-eval-1 dataset generator (machine-authored synthetic gold)"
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
        derived = derive_clauses(contract)
        if contract["kind"] == "pdf":
            data, page_layout = build_pdf(contract, derived)
            mime = "application/pdf"
        else:
            data = build_docx(contract, derived)
            mime = (
                "application/vnd.openxmlformats-officedocument.wordprocessingml"
                ".document"
            )
        result = parse_document(data, mime)
        entries, doc_text = compute_expected(
            contract, derived, result.pages, page_layout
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
        for d in derived:
            if d.get("span_page_break"):
                entry = next(e for e in entries if e["clause_number"] == d["number"])
                if entry["start_page"] == entry["end_page"]:
                    raise SystemExit(
                        f"{contract['id']}: clause {d['number']} was flagged "
                        "span_page_break but does not span a page break."
                    )

    manifest_path = OUT / "manifest.json"
    manifest_path.write_text(
        json.dumps(MANIFEST, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        f"wrote {manifest_path}: {len(CONTRACTS)} contracts, "
        f"{total_clauses} clauses, "
        f"{len(MANIFEST['splits']['dev'])} dev / "
        f"{len(MANIFEST['splits']['test'])} test"
    )


if __name__ == "__main__":
    main()

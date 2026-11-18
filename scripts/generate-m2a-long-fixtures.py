#!/usr/bin/env python3
"""Generate the M2-A long-document fixtures (AC-37: 21-100 pages).

Deterministic, text-extractable PDFs of 25, 50, and 100 pages, all
within the approved limits (<=10 MiB, <=100 pages). The content is
entirely invented synthetic contract text — a long-form master
services agreement — so the same fixtures double as segmentation
long-document fixtures: numbered headings ("1. Confidentiality",
"2.1 Term"), subclauses, unnumbered schedule sections, a summary
table, multiline clauses, and clauses that span a page break.

Determinism follows the M1 generator's pattern: the PDF builder and
the length-preserving date/ID pinning are reused from
``scripts/generate-m1-fixtures.py`` (imported, not copied), no
timestamps or randomness enter the content, and the script self-checks
that building the same pages twice yields identical bytes. It also
self-checks every fixture against the real extraction code and writes
``backend/tests/fixtures/m2a-long/manifest.json`` with SHA-256, page
counts, expected page text, and the recorded structural features
(table page, schedule page, page-break-spanning clause).

Usage: ``backend/.venv/bin/python scripts/generate-m2a-long-fixtures.py``
from the repository root. Run again to regenerate; fixtures are
committed, never hand-edited (fix the script, not the file).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
import textwrap
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND = REPO_ROOT / "backend"
OUT = BACKEND / "tests" / "fixtures" / "m2a-long"

sys.path.insert(0, str(BACKEND))

# Reuse the M1 PDF builder + length-preserving pinning verbatim, so
# the long fixtures inherit the exact determinism mechanism the M1
# fixtures were verified with.
_M1_SPEC = importlib.util.spec_from_file_location(
    "generate_m1_fixtures", REPO_ROOT / "scripts" / "generate-m1-fixtures.py"
)
assert _M1_SPEC is not None and _M1_SPEC.loader is not None
_M1 = importlib.util.module_from_spec(_M1_SPEC)
_M1_SPEC.loader.exec_module(_M1)
build_pdf = _M1.build_pdf

# One reportlab page holds 50 drawn lines before the M1 builder
# spills onto a new page (y starts at 750, steps of 14, spills below
# 60). We cap at 48 lines per page: 4 header lines + 44 content lines.
LINES_PER_PAGE = 48
HEADER_LINES = 4
CONTENT_LINES_PER_PAGE = LINES_PER_PAGE - HEADER_LINES
WRAP_WIDTH = 88

MANIFEST: dict[str, dict] = {}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


TOPICS = [
    "Confidentiality",
    "Term",
    "Fees and Payment",
    "Service Levels",
    "Support",
    "Warranties",
    "Liability",
    "Indemnity",
    "Intellectual Property",
    "Data Protection",
    "Subcontracting",
    "Change Control",
    "Delivery",
    "Inspection and Acceptance",
    "Insurance",
    "Force Majeure",
    "Suspension",
    "Termination",
    "Governing Law",
    "Dispute Resolution",
    "Notices",
    "Assignment",
    "Entire Agreement",
    "Audit Rights",
]

# Four deterministic body variants, cycled by section number, so
# repeated topics do not produce identical paragraphs.
_BODIES = [
    (
        "The Supplier shall provide the {topic} described in Schedule 1 with "
        "reasonable skill and care, in accordance with good industry practice.",
        "The Customer shall give the Supplier {days} days' written notice of any "
        "change that affects the {topic}, and the parties shall record the change "
        "in a change note signed by both parties.",
        "If either party fails to comply with this clause, the other party may "
        "seek the remedies set out in clause 7, up to the limit of £{amount:,}.",
    ),
    (
        "Each party shall comply with all applicable laws in performing its "
        "obligations relating to the {topic}, and shall keep accurate records "
        "for at least 24 months after the relevant period ends.",
        "The Supplier shall report on the {topic} to the Customer each month, "
        "within 10 business days of the month end, and shall flag any shortfall "
        "within 2 business days of discovering it.",
        "A failure to meet the standard in this clause is a material breach if "
        "it is not remedied within {days} days of written notice.",
    ),
    (
        "The Customer shall pay the amounts due for the {topic} within 30 days "
        "of receipt of a valid invoice, and amounts overdue by more than 14 days "
        "bear interest at 4% per year above the base rate, accruing daily.",
        "The Supplier may adjust the charges for the {topic} once per year, by "
        "no more than 5%, on {days} days' written notice to the Customer.",
        "No deduction or set-off may be made from any payment due under this "
        "clause except where the parties have agreed it in writing.",
    ),
    (
        "Neither party shall disclose the other party's confidential information "
        "relating to the {topic} to any person other than its representatives "
        "who need to know it for the purpose of this Agreement.",
        "On written request, the receiving party shall return or destroy all "
        "copies of the confidential information within {days} business days, "
        "except for one copy retained solely for legal compliance.",
        "The obligations in this clause survive termination of this Agreement "
        "for a period of 3 years, up to a total liability of £{amount:,}.",
    ),
]

_TABLE_ROWS = [
    "Clause | Summary | Notice period",
    "Confidentiality | Two-year duty after disclosure | 30 days",
    "Fees | Payable within 30 days of invoice | 14 days",
    "Term | Initial term of 24 months | 90 days",
    "Liability | Limited to 250,000 pounds per 12 months | 30 days",
    "Termination | Material breach, 30 days to remedy | 30 days",
    "Governing law | Laws of England and Wales | Not applicable",
]

_SCHEDULE_LINES = [
    "SCHEDULE A - SERVICE LEVELS",
    "",
    "This Schedule is an unnumbered section. It sets out the service levels",
    "that apply to the Services, and it is not part of the numbered clauses.",
    "Level 1: the Supplier acknowledges a support request within 4 business",
    "hours and keeps the Customer informed until the request is resolved.",
    "Level 2: the Supplier restores a critical service within 8 business",
    "hours of a confirmed outage, and reports the cause within 5 days.",
    "Level 3: the Supplier delivers monthly performance reports within 10",
    "business days of the month end, covering every level in this Schedule.",
    "If a level is missed in a calendar month, the Customer receives a",
    "service credit of 5% of that month's fees for each missed level, up to",
    "a maximum of 15% of that month's fees for that month.",
]


def _wrap(text: str) -> list[str]:
    """Word-wrap one logical line to the printable width."""
    return textwrap.wrap(text, width=WRAP_WIDTH) or [""]


def _section_lines(number: int) -> tuple[list[str], str]:
    """Lines for one numbered clause section; returns (lines, heading)."""
    topic = TOPICS[(number - 1) % len(TOPICS)]
    topic_lower = topic.lower()
    heading = f"{number}. {topic.upper()}"
    days = 30 * ((number % 3) + 1)
    amount = 25000 * ((number % 8) + 1)
    body = _BODIES[(number - 1) % len(_BODIES)]
    lines: list[str] = [heading, ""]
    for sub in range(1, 4):
        sentence = body[sub - 1].format(n=number, topic=topic_lower, days=days, amount=amount)
        lines.extend(_wrap(f"{number}.{sub} {sentence}"))
    lines.append(f"Note: clause {number} applies from the Effective Date.")
    lines.append("")
    return lines, heading


def _table_section_lines(number: int) -> list[str]:
    """The summary-table section (section 6 of every long fixture)."""
    lines = [f"{number}. KEY TERMS - SUMMARY TABLE", ""]
    lines.extend(_TABLE_ROWS)
    lines.append("")
    lines.append("Note: this table summarises the key terms only.")
    lines.append("")
    return lines


def _schedule_lines() -> list[str]:
    """The unnumbered schedule section (section 12 of every fixture)."""
    return [*_SCHEDULE_LINES, ""]


def build_pages(total_pages: int) -> tuple[list[list[str]], dict]:
    """Flow sections into exactly ``total_pages`` pages.

    The first ``total_pages - 1`` pages are full (44 content lines
    each); the last page is the closing page (governing law, entire
    agreement, signatures). Sections flow across page boundaries, so
    clauses spanning a page break occur naturally; the first such
    clause is recorded. Returns (pages, features).
    """
    body_pages_needed = total_pages - 1
    pages: list[list[str]] = []
    current: list[str] = []
    # section number -> page number -> lines of that section on that page.
    section_line_pages: dict[int, dict[int, list[str]]] = {}
    section_headings: dict[int, str] = {}
    features: dict = {"table_page": None, "schedule_page": None}
    section = 0

    def header(page_no: int) -> list[str]:
        return [
            "SYNTHETIC FIXTURE - invented content for testing only; not a real contract.",
            "",
            f"LONG-FORM MASTER SERVICES AGREEMENT - PAGE {page_no} OF {total_pages}",
            "",
        ]

    def close_page() -> None:
        pages.append(header(len(pages) + 1) + current)
        current.clear()

    while len(pages) < body_pages_needed:
        section += 1
        if section == 6:
            lines = _table_section_lines(section)
            heading = f"{section}. KEY TERMS - SUMMARY TABLE"
        elif section == 12:
            lines = _schedule_lines()
            heading = "SCHEDULE A - SERVICE LEVELS"
        else:
            lines, heading = _section_lines(section)
        section_headings[section] = heading
        for line in lines:
            if len(current) >= CONTENT_LINES_PER_PAGE:
                close_page()
                if len(pages) >= body_pages_needed:
                    break
            current.append(line)
            page_no = len(pages) + 1
            section_line_pages.setdefault(section, {}).setdefault(page_no, []).append(line)
            if section == 6 and features["table_page"] is None:
                features["table_page"] = page_no
            if section == 12 and features["schedule_page"] is None:
                features["schedule_page"] = page_no
        if len(pages) >= body_pages_needed:
            break
    # Any partially filled body page is closed as-is only if we have
    # not yet reached the count; in practice the loop above closes a
    # page only when it is full, so the count is exact.
    assert len(pages) == body_pages_needed, (
        f"expected {body_pages_needed} body pages, got {len(pages)}"
    )

    spanning = None
    for number, per_page in sorted(section_line_pages.items()):
        if len(per_page) >= 2 and number not in (6, 12):
            first, second = sorted(per_page)[:2]
            continuation = next(line for line in per_page[second] if line.strip())
            spanning = {
                "section": section_headings[number],
                "pages": [first, second],
                # First non-blank line of the section that lands on
                # the second page — the concrete evidence the clause
                # spans the break.
                "continuation_line": continuation,
            }
            break
    assert spanning is not None, "no numbered clause spans a page break"
    features["spanning_clause"] = spanning

    closing = [
        "GOVERNING LAW AND ENTIRE AGREEMENT",
        "",
        "This Agreement is governed by the laws of England and Wales.",
        "It is the entire agreement between the parties on its subject",
        "matter, and it may be signed in counterparts. No variation is",
        "effective unless in writing and signed by both parties.",
        "",
        "Signed for Northwind Trading Co: ________________________ Date: ______",
        "",
        "Signed for Meridian Fabricators Ltd: _____________________ Date: ______",
        "",
        "End of agreement.",
    ]
    pages.append(header(total_pages) + closing)
    assert len(pages) == total_pages, (len(pages), total_pages)
    return pages, features


def _record(name: str, data: bytes, pages: list[list[str]], features: dict) -> None:
    path = OUT / name
    path.write_bytes(data)
    MANIFEST[name] = {
        "sha256": sha256(data),
        "size_bytes": len(data),
        "kind": "pdf",
        "page_count": len(pages),
        "expected": "ready",
        "expected_pages": ["\n".join(page) for page in pages],
        "deterministic": True,
        "features": features,
    }
    print(f"{name}: {len(data)} bytes sha256={MANIFEST[name]['sha256'][:12]}...")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    from app.services.extraction import parse_document, probe_document
    from app.services.validators import validate_upload

    PDF = "application/pdf"

    for total_pages in (25, 50, 100):
        pages, features = build_pages(total_pages)
        # Byte-determinism: build the same pages twice, compare.
        # (The M1 builder takes one string per page.)
        page_texts = ["\n".join(page) for page in pages]
        first = build_pdf(page_texts)
        second = build_pdf(page_texts)
        assert first == second, f"{total_pages}-page build is not deterministic"
        name = f"long-msa-{total_pages}.pdf"
        _record(name, first, pages, features)

        # Self-check against the real extraction code.
        data = (OUT / name).read_bytes()
        assert len(data) <= 10 * 1024 * 1024, f"{name} exceeds 10 MiB"
        probe = probe_document(data, PDF)
        assert probe.page_count == total_pages, probe
        validate_upload(data, name, PDF, max_bytes=10 * 1024 * 1024)
        result = parse_document(data, PDF)
        assert result.page_count == total_pages, result.page_count
        assert [p.page_number for p in result.pages] == list(range(1, total_pages + 1))
        assert all(p.quality == "good" for p in result.pages), [
            (p.page_number, p.quality) for p in result.pages if p.quality != "good"
        ]
        for page, want in zip(result.pages, MANIFEST[name]["expected_pages"], strict=True):
            assert _normalize(page.text) == _normalize(want), (
                f"{name} page {page.page_number} text differs from manifest"
            )
        # Structural features survive extraction on the recorded pages.
        table_page = features["table_page"]
        assert "Clause | Summary | Notice period" in _normalize(
            result.pages[table_page - 1].text
        ), f"{name}: table not found on page {table_page}"
        span = features["spanning_clause"]
        first_page, second_page = span["pages"]
        assert span["section"] in _normalize(result.pages[first_page - 1].text), (
            f"{name}: spanning clause {span['section']!r} heading not on page {first_page}"
        )
        assert _normalize(span["continuation_line"]) in _normalize(
            result.pages[second_page - 1].text
        ), f"{name}: spanning clause does not continue on page {second_page}"
        print(
            f"  self-check ok: {total_pages} pages, table p{features['table_page']}, "
            f"schedule p{features['schedule_page']}, spanning "
            f"{features['spanning_clause']['section']!r} pp{features['spanning_clause']['pages']}"
        )

    manifest_path = OUT / "manifest.json"
    manifest_path.write_text(
        json.dumps(MANIFEST, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"wrote {manifest_path} ({len(MANIFEST)} fixtures)")


if __name__ == "__main__":
    main()

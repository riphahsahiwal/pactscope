"""Gold-fixture extraction accuracy (M1, doc 07 §4; AC-07, AC-08, AC-11).

Compares every extracted page against the fixture manifest's
expected text, whitespace-normalized on both sides (pypdf and
reportlab disagree on line-break placement, not on content).
Page numbers must match the manifest exactly — a split or merge is
a failure, not a rounding error. The unicode fixture must round-trip
exactly (AC-11).
"""

import json
import re
from pathlib import Path

import pytest

from app.services.extraction import parse_document

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "m1"
MANIFEST = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _normalize(text: str) -> str:
    """Collapse all whitespace runs to one space, strip ends."""
    return re.sub(r"\s+", " ", text).strip()


def _mime(name: str) -> str:
    return DOCX if name.endswith(".docx") else PDF


@pytest.mark.parametrize(
    "name",
    ["gold-nda.pdf", "gold-supply.pdf", "unicode.pdf"],
)
def test_gold_pdf_pages_match_manifest(name):
    """AC-07/AC-08: every page exact-matches (normalized) and the
    page-number sequence equals the manifest."""
    entry = MANIFEST[name]
    data = (FIXTURES / name).read_bytes()
    result = parse_document(data, _mime(name))
    expected = entry["expected_pages"]
    assert result.page_count == entry["page_count"] == len(expected)
    assert [p.page_number for p in result.pages] == list(range(1, len(expected) + 1))
    mismatches = []
    for page, want in zip(result.pages, expected, strict=True):
        if _normalize(page.text) != _normalize(want):
            mismatches.append(page.page_number)
    assert mismatches == [], f"{name}: pages {mismatches} differ from the manifest"


def test_gold_docx_single_page_full_text():
    """AC-02/AC-08: the MSA DOCX is one flowing page whose text is
    the full corpus text in order."""
    entry = MANIFEST["gold-msa.docx"]
    data = (FIXTURES / "gold-msa.docx").read_bytes()
    result = parse_document(data, DOCX)
    assert result.page_count == 1
    assert len(result.pages) == 1
    assert result.pages[0].page_number == 1
    assert _normalize(result.pages[0].text) == _normalize(entry["expected_pages"][0])


def test_unicode_round_trip_exact():
    """AC-11: accents, £/€ amounts, § references, and an em dash
    survive extraction exactly (no normalization beyond whitespace)."""
    entry = MANIFEST["unicode.pdf"]
    data = (FIXTURES / "unicode.pdf").read_bytes()
    result = parse_document(data, PDF)
    assert len(result.pages) == 1
    got = _normalize(result.pages[0].text)
    want = _normalize(entry["expected_pages"][0])
    assert got == want, f"got {got!r}, want {want!r}"
    for token in ["Café", "naïve", "£1,250.00", "€980.50", "§ 4.2", "—"]:
        assert token in result.pages[0].text, token


def test_blank_pages_mixed_quality():
    """AC-19-adjacent: text/blank/text gives good/empty/good and a
    partial document (the version-level partial follows from it)."""
    data = (FIXTURES / "blank-pages.pdf").read_bytes()
    result = parse_document(data, PDF)
    assert [p.page_number for p in result.pages] == [1, 2, 3]
    assert [p.quality for p in result.pages] == ["good", "empty", "good"]


def test_scanned_pages_all_need_ocr():
    """AC-19: image-only pages are needs_ocr, never good or empty."""
    data = (FIXTURES / "scanned.pdf").read_bytes()
    result = parse_document(data, PDF)
    assert result.page_count == 2
    assert [p.quality for p in result.pages] == ["needs_ocr", "needs_ocr"]
    assert all(p.text == "" for p in result.pages)

"""Deterministic document extraction (M1, docs/m1/03 §4).

``parse_document`` is a PURE function: bytes in, pages out — no I/O,
no database, no network, no model. It is the only place a parser
library is called, so swapping the parser touches one module.

PDF: text per real source page, page numbers preserved. DOCX: one
flowing page (a DOCX has no pages — inventing page breaks would
produce fake page references, violating the evidence rule). Unicode
is normalized to NFC (never NFKC — it alters legal text). Every gap
(blank page, skipped footnote, scanned page) is recorded as data.

Same bytes + same pipeline version → byte-identical page rows.
"""

import io
import unicodedata
import zipfile
from dataclasses import dataclass, field

PIPELINE_VERSION = "m1-extraction-1"

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# Warning codes (doc 03 §5.3–§5.4). Any warning on a page makes it
# `partial` (unless the page is empty/needs_ocr/failed).
SHORT_PAGE = "SHORT_PAGE"
SUSPICIOUS_CHARS = "SUSPICIOUS_CHARS"
PAGE_FAILED = "PAGE_FAILED"
FOOTNOTES_NOT_EXTRACTED = "FOOTNOTES_NOT_EXTRACTED"
DELETIONS_SKIPPED = "DELETIONS_SKIPPED"
UNEXTRACTED_CONTENT = "UNEXTRACTED_CONTENT"

SHORT_PAGE_MAX_CHARS = 19
SUSPICIOUS_CHARS_RATIO = 0.05


class EncryptedDocument(ValueError):
    """The PDF is password-protected. M1 never attempts decryption."""


class ParserError(ValueError):
    """The parser could not read the document (corrupt/truncated)."""


class EmptyExtraction(ValueError):
    """The document yielded no text on any page and no images."""


@dataclass(frozen=True)
class ExtractedPage:
    """One page of extracted text."""

    page_number: int
    text: str
    quality: str  # good | partial | empty | needs_ocr | failed
    char_count: int
    warnings: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedDocument:
    """The full extraction result for one document."""

    pages: list[ExtractedPage]
    page_count: int
    warnings: list[str] = field(default_factory=list)
    pipeline_version: str = PIPELINE_VERSION


@dataclass(frozen=True)
class ProbeResult:
    """Parser probe: the file opens and its page count is known."""

    page_count: int
    mime: str


def _normalize(text: str) -> str:
    """NFC normalization (doc 03 §4.4). Never NFKC, never drop chars."""
    return unicodedata.normalize("NFC", text)


def _non_printable_ratio(text: str) -> float:
    """Share of characters that are not printable (ignoring whitespace)."""
    if not text:
        return 0.0
    bad = sum(1 for ch in text if not ch.isprintable() and ch not in ("\n", "\t", "\r"))
    return bad / len(text)


def _page_quality(text: str, has_images: bool, warnings: list[str]) -> str:
    """Per-page quality (doc 03 §5.1)."""
    if warnings and PAGE_FAILED in warnings:
        return "failed"
    if not text:
        return "needs_ocr" if has_images else "empty"
    if warnings:
        return "partial"
    return "good"


def _pdf_page_images(page) -> bool:  # type: ignore[no-untyped-def]
    """True when the page contains images (best effort; never raises)."""
    try:
        return len(page.images) > 0
    except Exception:
        return False


def _extract_pdf(data: bytes, max_pages: int) -> ParsedDocument:
    """Extract text page by page with pypdf (doc 03 §4.2)."""
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise ParserError("The file could not be read.") from exc
    if reader.is_encrypted:
        raise EncryptedDocument("This PDF is password-protected.")
    try:
        page_count = len(reader.pages)
    except Exception as exc:
        raise ParserError("The file could not be read.") from exc
    if page_count > max_pages:
        raise ParserError("The file could not be read.")
    pages: list[ExtractedPage] = []
    doc_warnings: list[str] = []
    for index, page in enumerate(reader.pages, start=1):
        warnings: list[str] = []
        try:
            raw = page.extract_text() or ""
        except Exception:
            warnings.append(PAGE_FAILED)
            pages.append(
                ExtractedPage(
                    page_number=index,
                    text="",
                    quality="failed",
                    char_count=0,
                    warnings=warnings,
                    metadata={"normalization": "NFC"},
                )
            )
            continue
        text = _normalize(raw)
        has_images = _pdf_page_images(page)
        if 0 < len(text) <= SHORT_PAGE_MAX_CHARS:
            warnings.append(SHORT_PAGE)
        if _non_printable_ratio(text) > SUSPICIOUS_CHARS_RATIO:
            warnings.append(SUSPICIOUS_CHARS)
        quality = _page_quality(text, has_images, warnings)
        pages.append(
            ExtractedPage(
                page_number=index,
                text=text,
                quality=quality,
                char_count=len(text),
                warnings=warnings,
                metadata={"normalization": "NFC"},
            )
        )
    return _finish(pages, doc_warnings)


def _docx_body_text(doc) -> tuple[str, dict]:  # type: ignore[no-untyped-def]
    """Flatten the DOCX body in document order (doc 03 §4.3).

    Paragraphs and tables are interleaved in the body; python-docx's
    ``doc.paragraphs`` and ``doc.tables`` are separate lists and would
    lose that order. Returns (text, counters).
    """
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    parts: list[str] = []
    headings = 0
    for child in doc.element.body:
        tag = child.tag.split("}")[-1]
        if tag == "p":
            para = Paragraph(child, doc)
            if para.style is not None and para.style.name.startswith("Heading"):
                headings += 1
            if para.text:
                parts.append(para.text)
        elif tag == "tbl":
            table = Table(child, doc)
            for row in table.rows:
                cells = [" ".join(p.text for p in cell.paragraphs) for cell in row.cells]
                parts.append(" | ".join(cells))
    return "\n\n".join(parts), {"headings": headings}


def _docx_gap_warnings(data: bytes) -> list[str]:
    """Detect DOCX content python-docx cannot extract (doc 03 §5.4)."""
    warnings: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            if "word/footnotes.xml" in names or "word/endnotes.xml" in names:
                warnings.append(FOOTNOTES_NOT_EXTRACTED)
            if "word/comments.xml" in names:
                warnings.append(UNEXTRACTED_CONTENT)
            # Tracked deletions and text boxes live in the main part.
            document_xml = zf.read("word/document.xml")
            if b"<w:del" in document_xml or b"w:del " in document_xml:
                warnings.append(DELETIONS_SKIPPED)
            if b"<w:txbxContent" in document_xml:
                warnings.append(UNEXTRACTED_CONTENT)
    except (zipfile.BadZipFile, KeyError):
        # A DOCX that fails here fails the probe too; extraction
        # reports the parser error, not a gap warning.
        return []
    return warnings


def _extract_docx(data: bytes) -> ParsedDocument:
    """Extract a DOCX as one flowing page (doc 03 §4.3)."""
    from docx import Document

    try:
        doc = Document(io.BytesIO(data))
        raw, counters = _docx_body_text(doc)
    except Exception as exc:
        raise ParserError("The file could not be read.") from exc
    text = _normalize(raw)
    warnings = _docx_gap_warnings(data)
    if 0 < len(text) <= SHORT_PAGE_MAX_CHARS:
        warnings.append(SHORT_PAGE)
    if _non_printable_ratio(text) > SUSPICIOUS_CHARS_RATIO:
        warnings.append(SUSPICIOUS_CHARS)
    metadata = {
        "pagination": "flowed — DOCX has no pages; stored as a single page",
        "normalization": "NFC",
        "headings": counters["headings"],
    }
    quality = _page_quality(text, False, warnings)
    page = ExtractedPage(
        page_number=1,
        text=text,
        quality=quality,
        char_count=len(text),
        warnings=warnings,
        metadata=metadata,
    )
    return _finish([page], [])


def _finish(pages: list[ExtractedPage], doc_warnings: list[str]) -> ParsedDocument:
    """Apply the document-level outcome rules (doc 03 §5.2)."""
    has_text = any(p.char_count > 0 for p in pages)
    has_images = any(p.quality == "needs_ocr" for p in pages)
    if not has_text and not has_images:
        raise EmptyExtraction("No text could be extracted from this document.")
    warnings = sorted({w for p in pages for w in p.warnings} | set(doc_warnings))
    return ParsedDocument(
        pages=pages,
        page_count=len(pages),
        warnings=warnings,
        pipeline_version=PIPELINE_VERSION,
    )


def parse_document(data: bytes, mime: str, *, max_pages: int = 100) -> ParsedDocument:
    """Extract a PDF or DOCX. Raises EncryptedDocument / ParserError /
    EmptyExtraction on the failure states of doc 03 §5.2."""
    if mime == PDF_MIME:
        return _extract_pdf(data, max_pages)
    if mime == DOCX_MIME:
        return _extract_docx(data)
    raise ParserError("Unsupported document type.")


def probe_document(data: bytes, mime: str, *, max_pages: int = 100) -> ProbeResult:
    """Open the file and read its structure without extracting text.

    Returns the page count (1 for a DOCX — it has no pages). Raises
    EncryptedDocument for a password-protected PDF and ParserError
    for a corrupt/truncated file. Used by the upload validation chain
    (doc 02 §2, step 7) and the page-count limit (step 8).
    """
    if mime == PDF_MIME:
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
        except Exception as exc:
            raise ParserError("The file could not be read.") from exc
        if reader.is_encrypted:
            raise EncryptedDocument(
                "This PDF is password-protected. Remove the password and upload again."
            )
        try:
            page_count = len(reader.pages)
        except Exception as exc:
            raise ParserError("The file could not be read.") from exc
        # The page-count limit is enforced by the caller (doc 02 §2,
        # step 8: 413 naming the limit) — the probe only reports it.
        return ProbeResult(page_count=page_count, mime=mime)
    if mime == DOCX_MIME:
        from docx import Document

        try:
            Document(io.BytesIO(data))
        except Exception as exc:
            raise ParserError("The file could not be read.") from exc
        return ProbeResult(page_count=1, mime=mime)
    raise ParserError("Unsupported document type.")

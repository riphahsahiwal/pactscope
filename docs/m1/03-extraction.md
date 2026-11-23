# Document Extraction Design

**Status:** Planning only (Phase L4). Nothing here is implemented.
Library versions, licenses, and maintenance status were verified
against primary sources (PyPI, npm, official docs, advisories) on
18 November 2026. Where a claim could not be verified in that pass,
this document says so.

## Summary

M1 extracts text from PDFs page by page and from DOCX files as one
flowing document — because a DOCX has no pages, and pretending it
does would produce fake page references. The pipeline is a pure
function: bytes in, pages out, no database, no network, no model.
Every extracted page can be traced to the exact library versions
that produced it, and every gap (a blank page, a skipped footnote,
a scanned page) is recorded as data, not hidden. The library choice
is conservative on purpose: permissively licensed, actively
maintained, pure Python where possible — and PyMuPDF, the fastest
option, is excluded because its AGPL licence would force PactScope
itself open-source or a paid licence.

## 1. Requirements (Selected)

From PRD §6/§8 (FR-05), ARCHITECTURE.md §6 step 5, TESTING.md §5–§6:

- Extract text-based PDF page by page, preserving page numbers.
- Extract DOCX paragraphs, headings, and tables where supported.
- Preserve page numbers, section identifiers, and character offsets
  (AGENTS.md rule 10). Never segment by arbitrary fixed windows.
- Record extraction-quality indicators per page.
- Normalize Unicode without altering meaningful legal text.
- Keep source-page references so future analysis can cite them.
- Detect empty or suspicious extraction results; never present an
  empty extraction as a successful parse.
- Be deterministic and reproducible: same bytes + same pipeline
  version → same page rows.
- No OCR, no paid API, no local LLM, no embeddings in M1.

## 2. Library comparison (verified 18 Nov 2026)

### 2.1 PDF extraction

| Library | License | Latest release | Maintenance | Python 3.12 | Page-aware? |
|---|---|---|---|---|---|
| **pypdf** | BSD-3-Clause | **7.1.0 — 13 Nov 2026** | Very active | Yes (3.10+) | Yes — `reader.pages[i].extract_text()` per page; page count via `len(reader.pages)` |
| pdfplumber | MIT | 0.11.10 — 15 Jun 2026 | Active | Yes | Yes — per-page text, word x/y coordinates, table extraction |
| pdfminer.six | MIT | 20260107 — 7 Jan 2026 | Community-maintained, limited maintainer availability (project README) | Yes (3.10–3.14) | Yes, but low-level (chars → lines → boxes, assembled by hand) |
| PyMuPDF | **AGPL-3.0-only** (dual-licensed with Artifex commercial licence) | 2.1 — early Nov 2026 | Very active | Yes | Yes — `page.get_text()`; fastest of the four |

**Verified by this phase:** pypdf 7.1.0, released 13 Nov 2026,
BSD-3-Clause (PyPI listing and changelog, checked 18 Nov 2026).
PyMuPDF AGPL dual-licence and Artifex's server-use position
(§3.3) verified against Artifex's licensing page as quoted by
independent licence summaries the same day.

### 2.2 DOCX extraction

| Library | License | Latest release | Maintenance | Python 3.12 | What it extracts |
|---|---|---|---|---|---|
| **python-docx** | MIT | **1.2.0 — 16 Jun 2025** | **Inactive** — no release in 12+ months, single maintainer authors ~93% of commits | Yes (3.9–3.13) | Paragraphs, runs, styles, tables (incl. nested/merged cells with effort), headers/footers (limited), images, hyperlinks (visible text). Pure Python over `lxml`. |
| mammoth (Python) | BSD-2-Clause | 1.13.0 — 26 Sep 2026 | Active (Sep 2026 security release) | Yes | DOCX → clean HTML/Markdown: paragraphs, headings, lists, tables, images, footnotes (HTML output). No page concept. |

### 2.3 File-type validation

| Library | License | Latest release | Maintenance | Notes |
|---|---|---|---|---|
| **python-magic** | MIT | 0.4.27 — 7 Jun 2022 | Stale as a PyPI package, but a thin wrapper — the real database is system **libmagic**, which gets OS security updates | Needs system libmagic (`apt install libmagic1`); DOCX reported as the WordprocessingML MIME on current libmagic, as `application/zip` on older databases — verify on the target system |
| filetype | MIT | 1.2.0 — 2 Nov 2022 | Stale | PDF via `%PDF`, ZIP via `PK\x03\x04` (first 261 bytes only); **cannot distinguish a DOCX from any other ZIP** |
| puremagic | MIT | 2.3.0 — 16 Nov 2026 | Actively maintained | Pure-Python magic matching; same ZIP-ambiguity caveat for DOCX; newer 2.x line, less battle-tested |

### 2.4 Frontend viewer

| Library | License | Latest release | Maintenance | Next.js 15 / React 19 |
|---|---|---|---|---|
| **react-pdf** (wojtekmaj) | MIT | **11.1.0 — 11 Sep 2026** | Active | Yes — tested June 2026 on React 19 (v10.4.1); v11 (Aug–Sep 2026) moves PDF loading into React Suspense; ESM-only since v10 |
| pdfjs-dist (PDF.js) | Apache-2.0 (Mozilla) | 6.5.438 — 1 Nov 2026 | Very active (PDF.js 6.0 shipped May 2026) | Framework-agnostic; requires Node ≥22.13 or ≥24 |
| docx-preview | Apache-2.0 | 0.4.1 — ~Sep 2026 | Single author; 0.x versioning; README states only `renderAsync` is stable | Browser library; flowing HTML output, **no pagination** |
| mammoth.js | BSD-2-Clause | 1.13.0 — Sep 2026 | Active | Browser library; DOCX → HTML, flowing, no pages |

## 3. Recommended stack (Recommended — founder gate D-04/D-09)

| Layer | Recommendation | Why |
|---|---|---|
| PDF extraction | **pypdf, pinned `==7.1.0`** | Pure Python, BSD-3-Clause, very actively maintained, per-page text, encrypted detection, no native dependencies. Pin ==7.1.0 to include all October 2026 DoS fixes (§7). |
| PDF extraction (secondary) | **Not in M1.** pdfplumber 0.11.10 only if M2 needs word coordinates or table structure. | Heavier (pulls pdfminer.six, Pillow, pypdfium2) and ~30× slower per page than pypdf in the cited benchmark. M1 does not need word positions. |
| DOCX extraction | **python-docx, pinned `==1.2.0`** | MIT, structure-aware (paragraphs, tables, styles). Accept its inactive maintenance and the gaps in §5.4 as documented risks (risk R-09). |
| DOCX → HTML | **Not in M1.** mammoth ≥1.13.0 only if an HTML preview is later required. | Not needed for plain-text extraction. |
| File-type validation | **python-magic 0.4.27 (libmagic) + hand-rolled magic-byte checks** | Defence in depth: libmagic is the reference database; the hand-rolled check (`%PDF` header; `PK\x03\x04` + `word/document.xml` member for DOCX) is ~10 lines and removes dependence on any single library's database. Requires `libmagic1` via apt on the VM and in CI (M1 step A3). |
| Malware scanning | **Defer** (decision D-05; ClamAV via `clamd` later) | See §7.4. |
| PDF viewer | **react-pdf 11.1.0, pinned, with 10.5.0 as the fallback** | MIT, React 19 / Next.js 15 compatible, page-by-page `<Page>` rendering, smallest integration surface. v11 is ~2 months old; M1 must test it against the project's exact Next.js setup, with 10.5.0 as the pinned fallback. |
| DOCX viewer | **Text-only** (server-extracted text) | No suitable paginated DOCX preview exists; docx-preview 0.4.1 is a post-M1 option. |

### 3.1 Usage sketches (illustrative, not implementation)

```python
reader = PdfReader(path)                       # pypdf; check reader.is_encrypted first
texts = [p.extract_text() or "" for p in reader.pages]
```

```python
doc = Document(path)                           # python-docx
# Iterate the document body's elements in order — doc.paragraphs and
# doc.tables are separate lists and would lose interleaving (§4.3).
texts = [element_text(el) for el in doc.element.body]
```

```tsx
<Document file={url}><Page pageNumber={n} /></Document>   // react-pdf; client component, ssr: false
```

### 3.2 Libraries to avoid (Recommended)

| Library | Reason |
|---|---|
| **PyMuPDF / pymupdf4llm** | AGPL-3.0 (§3.3) — excluded for M1 |
| PyPDF2 | Deprecated Dec 2022, merged back into pypdf; unmaintained |
| pdfminer.six used directly | Low-level API; CVE-2025-64512 history (§7); use only transitively via pdfplumber, if ever |
| react-pdf-viewer (phuocng) | Archived 25 Mar 2026, frozen at v3.12.0 (Mar 2023) |
| @react-pdf-kit/viewer | Proprietary commercial licence — breaks $0 |
| @react-pdf/renderer | A PDF *generator*, not a viewer — do not confuse with wojtekmaj/react-pdf |
| `fitz` PyPI package | Unrelated 0.0.0 project, not PyMuPDF — never install by name |
| python-magic-standalone, ps-python-docx, python-docx-oss | Unofficial forks; no vetting, no adoption basis |
| clamd / pyclamd | Stale wrappers (2014/2017); use `clamdscan` or INSTREAM if ClamAV is ever adopted |
| filetype as sole validator | Stale (2022) and cannot distinguish DOCX from any ZIP |

### 3.3 Why PyMuPDF is excluded (licence summary, not legal advice)

PyMuPDF is dual-licensed: GNU AGPL-3.0 or a commercial licence
from Artifex (no published price; contact sales). Artifex's
licensing page states: "You cannot deploy our open-source as part
of a server-based application or service, without disclosing your
own application's full source code under AGPL to any users
interacting with it." The AGPL's §13 network-use clause is the
mechanism; Artifex describes the obligation more broadly than the
bare licence text, and the PyMuPDF FAQ states AGPL obligations
apply when PyMuPDF is used as part of a commercial product's data
pipeline. PactScope is a closed, private commercial product served
over a network to users — including the two pilot users. "Private,
non-distributed, internal demo" does not escape this: the users
interact with the app over the network, which is exactly the
trigger. The only AGPL-compliant routes are (a) open-source the
whole PactScope application under AGPL, or (b) buy the commercial
licence. Neither is acceptable for this product, so **PyMuPDF is
excluded for M1**. This is a licence summary, not legal advice;
confirm with counsel if the position ever changes. The same terms
cover `pymupdf4llm`, which ships inside the `pymupdf` 2.x wheel.

This exclusion is also required by RULES.md §3 ("Avoid AGPL
dependencies in distributed builds unless explicitly approved
after license review"). Any future proposal to use PyMuPDF needs a
fresh founder decision with counsel's input — it cannot be
reintroduced by an implementer.

## 4. Pipeline design (Recommended)

### 4.1 Shape

`parse_document(data: bytes, mime: str) -> ParsedDocument` is a
**pure function**: no I/O, no database, no network, no global
state. It is the only place a parser library is called, so swapping
the parser touches one module. The ingestion service (§4.3 of
document 01) owns everything around it: reading bytes from storage,
calling the function under the timeout, writing page rows.

```python
@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str                    # normalized text (§4.4)
    quality: str                 # good | partial | empty | needs_ocr
    char_count: int
    warnings: list[str]          # warning codes, e.g. SHORT_PAGE

@dataclass(frozen=True)
class ParsedDocument:
    pages: list[ExtractedPage]
    page_count: int
    warnings: list[str]
    pipeline_version: str        # "m3c-extraction-1" (M3-C; was "m1-extraction-1" for M1)
```

### 4.2 PDF path

1. Open with `PdfReader` on the stored bytes. Check
   `reader.is_encrypted` **first**: encrypted → raise
   `EncryptedDocument` (the upload probe already rejects these;
   this is the second check, inside extraction).
2. Page count = `len(reader.pages)`; reject above
   `max_document_pages` (already checked at the probe; re-checked
   here).
3. Extract per page, in order, each page inside its own
   `try/except`: `page.extract_text() or ""`. A page that raises
   does not kill the document — it becomes a page with quality
   `failed` and a warning code, and the document continues
   (partial output is a design choice, recorded per page).
4. Detect image-only pages: a page with 0 extracted characters
   that contains images (`page.images` non-empty) is quality
   `needs_ocr`, not `empty`.
5. Return pages 1..N with the quality rules of §5.

### 4.3 DOCX path — the page-model decision

**DOCX is a flowed format. It has no pages.** Neither python-docx
nor mammoth can give page numbers — pagination only exists when
Word renders the file. M1 therefore decides explicitly
(Recommended):

- A DOCX version is stored as **one** `document_pages` row:
  `page_number = 1`, containing the full normalized text of the
  document, with page metadata
  `{"pagination": "flowed — DOCX has no pages; stored as a single page"}`.
- The viewer shows it as flowing text (document 05 §7), labelled
  as such. No synthetic page breaks are invented: chunking flowing
  text into fake pages would produce page references that do not
  exist in the source, violating the evidence rule (AGENTS.md
  rule 10).
- **Consequence for the test fixtures:** the L3 corpus MSA "5
  pages" are logical text pages, not rendered pages. The DOCX gold
  fixture is built from their concatenated text and its manifest
  records **one** page. Documents 05 and 07 were corrected to this
  model during L4 (see the change note in document 07 §3).

Extraction order for DOCX (python-docx): M1 iterates the document
body's elements in order (python-docx's `doc.paragraphs` and
`doc.tables` are separate lists and would lose interleaving), so a
table between two paragraphs stays between them in the text. Tables
are flattened: each row's cells joined with `" | "`, rows joined
with `"\n"`. Headings keep
their text; the heading style name is recorded in the page metadata
as a count (`headings: <n>`), not as markup. Paragraphs are joined
with `"\n\n"`.

### 4.4 Unicode normalization (Recommended)

- Normalize extracted text to **NFC** (canonical composition).
  NFC preserves the characters; it does not fold them.
- Do **not** use NFKC: NFKC alters meaningful text (compatibility
  folding changes ligatures, fractions, and enclosed characters),
  which is unacceptable for legal text that later milestones must
  quote exactly.
- Never silently drop a character. Characters the pipeline cannot
  represent are kept as-is and counted; a page whose non-printable
  ratio exceeds 5% is flagged `partial` with warning code
  `SUSPICIOUS_CHARS` (§5).
- Ligature expansion (ﬁ → fi) and hyphenation at line breaks are
  known acceptable differences between the extractor output and a
  human reading of the page. The gold comparison (document 07 §4)
  normalizes both sides the same way, and the normalization is
  recorded in the page metadata (`normalization: "NFC"`).
- The normalization policy is part of the pipeline version: any
  change to it bumps `pipeline_version`.

### 4.5 Character offsets (Recommended)

- Offsets are defined **within each page's normalized text**:
  `start_char`/`end_char` are indices into that page's stored
  `text_content`. Cross-page offsets are computed by concatenation
  in page order; no separate offset table exists in M1.
- For DOCX, offsets are indices into the single page's text.
- A span is valid only if `0 ≤ start_char ≤ end_char ≤
  len(page_text)`. The M1 tests assert this for every span computed
  from a page's text (document 07, AC-10); M1 stores no spans
  (document 04 §1).

### 4.6 Determinism and reproducibility (Recommended)

- `pipeline_version` is `"m1-extraction-1"` for M1. It bumps when
  any of these change: parser library or its version, the
  normalization policy, the quality thresholds (§5), or the DOCX
  flattening rules (§4.3). M3-C (2026-11-21) bumped it to
  `"m3c-extraction-1"`: the PDF extractor now inserts blank
  lines at layout-detected paragraph breaks (docs/m3/28 §2), a
  change to the PDF extraction behaviour, so the same bump rule
  applies — see docs/m3/30 §2 for the full site list.
- Every finished version records in `extraction_metadata`
  (proposed, document 04): `pipeline_version`, parser library name
  + version, duration in milliseconds, warning counts by code.
  Any page text can therefore be traced to the exact code that
  produced it.
- Same bytes + same pipeline version → byte-identical page rows
  (tested, document 07 AC-09). Extraction has no randomness, no
  timestamps in its output, and no dependence on wall-clock time.

## 5. Extraction-quality indicators (Recommended)

### 5.1 Per-page quality values

| Quality | Meaning | When it is set |
|---|---|---|
| `good` | Text extracted; no warning on this page. | Default for a page with text and no warning code. |
| `partial` | Text extracted, but something is off. | Any warning code on the page (SHORT_PAGE, SUSPICIOUS_CHARS, PAGE_FAILED, FOOTNOTES_NOT_EXTRACTED, DELETIONS_SKIPPED — see §5.4). |
| `empty` | No text and no image content. | 0 characters and no images (a genuinely blank page). |
| `needs_ocr` | No text, but the page contains images. | 0 characters with images present (PDF only). The document is likely scanned. |
| `failed` | This page could not be extracted at all. | The parser raised for this page. Other pages may still be `good`. |

### 5.2 Document-level outcomes

| Outcome | Rule |
|---|---|
| `ready` | All pages `good`. |
| `partial` | At least one page is `partial`, `empty`, `needs_ocr`, or `failed`, AND at least one page has usable text or at least one page has images. |
| `failed` | No page has usable text AND no page has images (every page `empty`) → `EMPTY_EXTRACTION`; or the parser raised before any page was read (`PARSER_ERROR`); or the timeout fired (`EXTRACTION_TIMEOUT`). |

### 5.3 Detection thresholds (Recommended)

- `SHORT_PAGE`: a page with 1–19 characters is `partial`. Real
  contract pages are rarely that short; a short page usually means a
  header/footer fragment or a broken extraction.
- `SUSPICIOUS_CHARS`: non-printable characters above 5% of the
  page's characters → `partial`.
- `EMPTY_EXTRACTION`: the whole document yields 0 characters and no
  page contains images → version `failed`, never `ready`.
- `NEEDS_OCR` (document level): every page is `needs_ocr` → the
  version is `partial` and the viewer shows the OCR banner.
  `NEEDS_OCR` is a page-quality value, not an HTTP error — no M1
  endpoint returns it as an error code (document 01 §8).

### 5.4 Known extraction gaps (documented, not hidden)

| Gap | Cause | M1 behaviour |
|---|---|---|
| Footnotes / endnotes in DOCX | python-docx has no footnotes API (request open since 2014); only raw `lxml` access to `word/footnotes.xml` | If the DOCX contains a footnotes part, the page gets warning `FOOTNOTES_NOT_EXTRACTED` and quality `partial`. Reading the part directly is an M2 improvement, not silently done in M1. |
| Tracked deletions in DOCX | python-docx silently skips `w:del` runs | If `w:del` elements exist, warning `DELETIONS_SKIPPED`, quality `partial`. Deleted text is not shown as current text — that would misrepresent the document. |
| Text boxes / comments in DOCX | Not visible to python-docx without XML-level work | Warning `UNEXTRACTED_CONTENT` when detected in the package parts; quality `partial`. |
| Tables in PDF | pypdf returns table text in reading order, not as a table | Accepted for M1: the text is present and citable by page. Structured table extraction (pdfplumber) is an M2 decision. |
| Scanned PDFs | No text layer | `needs_ocr` per page; no OCR in M1. |
| Complex PDF layouts (multi-column, rotated text) | pypdf extracts in content-stream order, which may differ from reading order | No automatic fix in M1. The gold fixtures use normal single-column contracts; a fixture that exposes ordering problems is reported in the M1 evaluation, not silently reordered. |

## 6. Viewer rendering (Recommended)

- **PDF:** react-pdf 11.1.0 (fallback 10.5.0) over pdfjs-dist.
  The web app fetches the PDF bytes from the authorized download
  endpoint with the Bearer token, creates an object URL, and passes
  it to `<Document file={url}>` with `<Page pageNumber={n} />`
  per page. The component is a client component loaded with
  `next/dynamic(..., { ssr: false })`. The PDF.js worker
  (`pdf.worker.mjs`) is **bundled locally** (never hotlinked from a
  CDN — a CDN worker URL can change or disappear). No public file
  URL exists; the viewer never needs one.
- **DOCX:** text-only. The viewer renders the server-extracted
  text from `GET /documents/{id}/pages` (one page, flowing). No
  DOCX renderer is adopted in M1; docx-preview 0.4.1 is a post-M1
  option, to be evaluated on its own (single author, 0.x).
- **Fallback:** if the PDF rendering library fails to load, the
  extracted-text view is always available (document 05 §7). A
  rendering failure never blocks reading the text.

## 7. Security considerations

### 7.1 Parser vulnerabilities

- **pypdf — October 2026 DoS cluster, all fixed in ≥6.21.4:**
  crafted arrays/dictionaries, xref streams, and incomplete-PDF
  trailer searches could cause memory exhaustion or infinite loops
  (advisories tracked by the Debian security tracker, e.g.
  CVE-2026-119209). Older: CVE-2025-55197 (FlateDecode RAM
  exhaustion, fixed 6.0.0) and CVE-2025-62707 (DCTDecode inline-image
  infinite loop, fixed 6.1.3). **Consequence for M1: pin pypdf
  ==7.1.0, and still run extraction under the file-size, page-count,
  and time limits — a parser fix is not a substitute for resource
  caps.**
- **pdfminer.six — CVE-2025-64512 (CVSS 8.6):** the CMap cache
  loader deserialised cache files with `pickle.loads()`, allowing
  code execution from a crafted document; fixed in release
  20251107. M1 does not use pdfminer.six directly; if pdfplumber is
  ever adopted, its pinned pdfminer.six must be ≥20260107.
- **mammoth — CVE-2026-105219 (DoS, CVSS 7.5):** a crafted embedded
  style map stalls the style-map parser; fixed in Python mammoth
  1.12.2. M1 does not use mammoth; if it is ever adopted, pin
  ≥1.13.0 and/or pass `include_embedded_style_map=False`.
- **python-docx:** no known CVEs. Its risk is maintenance
  inactivity (§2.2), not a vulnerability.

### 7.2 General parser hygiene (Recommended)

- Parse only files that passed the validation chain (document 02
  §2). The parser never sees an unvalidated file.
- Parse in the isolated worker process (document 01 §5), from the
  stored bytes on disk, under the parent-enforced 60-second
  budget, with at most 2 worker processes at once. A2 proved the
  budget cannot be forcibly enforced in-process; the worker is the
  enforcement mechanism.
- Never execute anything embedded in a document: no PDF
  JavaScript, no DOCX macros (`.docm` rejected at upload), no
  external references fetched from a document.
- Never log extracted text, parser internals, or file paths.
- Keep the libraries pinned and current: a new parser CVE after M1
  is handled by a version bump (patch release), not by a redesign.

### 7.3 DOCX decompression bounds (Recommended)

Before extracting a DOCX, decompress the ZIP under enforced
limits: total uncompressed size ≤ 100× the file size and ≤ 100 MiB,
entry count ≤ 1,000, no single entry larger than 50 MiB. The limits
are enforced on the actual decompressed bytes (streaming read with
a running total), not only on ZIP metadata, which can lie.
Exceeding any bound rejects the file at the probe (document 02 §6).
The 100× ratio is founder-approved (2026-11-18): legitimate DOCX
files measure ~24× (A2 evidence) and the test bomb measured
1,015×.

### 7.4 Malware scanning (deferred — decision D-05)

ClamAV (GPL-2.0, Cisco Talos; signatures updated several times
daily via `freshclam`) is the free option, invoked as the `clamd`
daemon plus `clamdscan` (or the raw INSTREAM socket protocol). The
stale Python wrappers `clamd` 1.0.2 (2014) and `pyclamd` 0.4.0
(2017) must not be used. ClamAV is **deferred for M1**: the daemon
holds hundreds of MB of signatures in memory and ~1 GB on disk,
needs outbound internet for updates, and adds an always-on service
for a threat that is low in a local-only, two-user, synthetic-data
pilot. It is revisited before any external-user onboarding or
real-document ingestion. (GPL-2.0 of the daemon does not infect the
app when invoked as a separate process — standard interpretation,
not legal advice.)

## 8. What M1 does not do

- No OCR. A scanned document is reported, not processed.
- No table-structure extraction from PDF (text in reading order
  only).
- No footnote/endnote/comment extraction from DOCX beyond the
  warnings in §5.4.
- No clause segmentation, classification, retrieval, risk, graph,
  or report. The extracted pages are the input those milestones
  will consume.
- No embedding, no vector, no model call of any kind.
- No second parser as a fallback. If pypdf fails on a valid file,
  the version is `failed` and the failure is reported — silently
  re-parsing with a different library would break reproducibility
  (two runs could disagree about which library produced the text).

## 9. Open verification items (from the research pass)

1. pdfplumber's exact `requires-python` floor — not surfaced in the
   sources opened; read it from PyPI at pin time if pdfplumber is
   ever adopted.
2. mammoth (Python) exact `requires-python` floor — secondary
   sources cite 3.7+ from an old setup.py; re-check at pin time if
   ever adopted.
3. pdfplumber / pdfminer.six encrypted-PDF behaviour — not verified
   in this pass. M1 routes all encrypted PDFs through the pypdf
   detection path (`is_encrypted`), so this does not block M1.
4. filetype's DOCX handling — stated from the library's design
   (magic bytes only); the M1 acceptance test asserts the real
   behaviour with a DOCX fixture (document 07, AC-12).
5. react-pdf 11.x against the project's exact Next.js 15 setup —
   React 19 compatibility is verified for v10.4.1; v11's
   Suspense-based loading has no published Next.js 15 App Router
   verification found in this pass. M1 tests it, with 10.5.0 as the
   pinned fallback.
6. ClamAV's memory footprint on the actual PactScope VM was not
   measured — "hundreds of MB" is the documented order of
   magnitude. Measure before any future adoption.

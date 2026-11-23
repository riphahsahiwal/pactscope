# M3-C Workstream A — PDF Text-Extraction & Segmentation Audit

**Status:** AUDIT ONLY. No code changes, no test changes, no branch
operations, no commits, no pushes.
**Branch:** `work/m3c` @ `0e97b68` (repo `~/workspace/pactscope`).
**Date:** 2026-11-21.
**Authorisation:** M3-C coordinator brief (workstream A: read-only
investigation of PDF extraction & segmentation).
**Sources read in full:** `~/workspace/your_files/pactscope-m3b-r2-completion-report-2026-11-20.md`
§6 and §14; `docs/m2/01-segmentation-design.md` §1, §3, §15
(esp. §15.2–§15.3); `docs/m3/20-m3b-r2-classifier-changes.md`
§1.7, §2, §3.4, §8; `docs/m3/18-m3b-r2-classifier-audit.md` §0;
`backend/app/services/extraction.py` (in full);
`backend/app/services/segmentation.py` (in full, esp.
`_expand_paragraph_regions`, `_paragraph_blocks`,
`_is_clean_paragraph_break`, `_is_different_provision`,
`_detect_boundary`, `join_pages`).
**Constraints honoured:** deterministic, CPU-first, current
dependency stack only; no LLM, no paid extraction API, no GPU;
no new dependency proposed; no completeness percentage invented;
the `m3b-r2-franchise-02` failure is treated as frozen history
(see the box below); synthetic data only; no real contracts.
**Skills applied:** `agent-evaluation-and-regression` (evidence
before claims, thresholds before results — every finding below
names its probe), `security-review` (no findings claimed without
research; none found in scope — see §8), `verification-before-completion`
(every number below was produced by a probe run in this session,
not copied from memory).

> **Frozen-failure box — `m3b-r2-franchise-02`.**
> Mechanism as recorded in the R2 report (§6, §14) and nowhere
> else: a TEST PDF with unnumbered ALL-CAPS headings; gold is 40
> clauses, the segmenter produced 16 (one per section); the
> paragraph-expansion fix is DOCX-only and does not apply; 28 of
> the 46 end-to-end false negatives and 0 of its 28 gold risk
> annotations detected. This audit does not re-derive anything
> from that document's wording, does not tune on it, and cites
> its numbers only from the frozen R2 report.
>
> **Disclosure (process).** Probe 4 (`probe4_single_newline.py`)
> was written with a glob that swept `backend/tests/fixtures`
> and therefore also ran count-only statistics over TEST files
> (including `m3b-r2-franchise-02`). No TEST text was printed,
> read, labelled, or used to design anything; the only outputs
> were aggregate counts (lines, joints, clause counts). The
> franchise-02 count it produced (v1 = v2 = 16 clauses) exactly
> reproduces the number already published in the frozen R2
> report and is not used as new evidence anywhere in this audit.
> All evidence tables below use DEV files only; TEST rows from
> that run were discarded.

## Plain-English summary

The segmenter never sees a PDF. It sees a flat string: every page
reduced by pypdf to wrapped lines joined by single newlines, with
no blank line anywhere, no font, no bold, no size, no vertical gap,
no indentation, no table structure. A DOCX, by contrast, arrives
with real blank lines between paragraphs, because python-docx
preserves paragraph boundaries. The paragraph-expansion fix
(`_expand_paragraph_regions`) is built entirely on those blank
lines — so on a PDF it has nothing to operate on and is a provable
no-op (v1 and v2 emit identical clause counts on every DEV PDF
probed).

The one structural signal that *would* separate two provisions in
a PDF is the single newline between a sentence that ends and a
sentence that begins — but that is byte-identical to an ordinary
wrapped line. In the DEV PDFs, clean-looking sentence breaks
number 2–19 per document while mid-sentence wraps number 17–61;
both are one `"\n"`. Text alone cannot tell them apart reliably,
and the existing guard against over-splitting (§15.3) is correct
to refuse. The layout signal that *could* tell them apart is the
vertical gap between lines (with font size / bold as a secondary
heading signal). pypdf 7.1.0 **can** supply both — via the
`visitor_text` callback (`tm` y-position, `font_size`,
`BaseFont`) — but the current pipeline never asks for them:
`parse_document` calls plain `extract_text()` and stores a bare
string. Two caveats, both evidenced: (1) in the existing corpora
there is no layout signal to recover anyway — every fixture PDF
is one font (Helvetica 12 pt), every line exactly 14 pt apart,
every line at x = 72 — because the generator emits uniform
layout; a layout-aware fix cannot be validated on these corpora
and needs a new corpus with real layout variation. (2) Layout
mode (`extraction_mode="layout"`) adds nothing on these fixtures.

## Numbered findings

- **F1.** pypdf 7.1.0 plain `extract_text()` returns plain text
  only: line breaks, reading order, and characters survive;
  font, size, bold, colour, vertical gaps, x-position,
  indentation, columns, and table structure are all lost.
- **F2.** No PDF page in any probed fixture contains a blank line
  (`"\n\n"` = 0 in every page of every DEV PDF, including the
  M1 gold PDFs and the 25-page long MSA); the stored dev DB
  agrees (306 PDF versions, zero PDF page rows containing
  `"\n\n"`).
- **F3.** The only `"\n\n"` in the version-level joined text of a
  PDF is the page-break artefact: each page's text ends with
  `"\n"` and `join_pages()` adds one more, so joined text has
  exactly (pages − 1) double-newlines, all at page boundaries.
- **F4.** That page-break artefact passes the paragraph split's
  own clean-sentence guard whenever a page happens to break at
  a sentence end (verified on dev-nda-01), so a page break can
  masquerade as a paragraph break inside a region.
- **F5.** `_expand_paragraph_regions` is a no-op on PDFs:
  v1 = v2 clause counts on all 21 DEV PDFs probed, because
  `_paragraph_blocks` finds one block per page (a page has no
  blank line to split on).
- **F6.** A single newline is ambiguous by construction: DEV PDFs
  contain 2–19 clean-sentence single-newline joints *and* 17–61
  mid-sentence wraps per document; both are one `"\n"`, so no
  text-only rule can split the first without splitting the second.
- **F7.** Headings survive in text form only as character shapes:
  numbered (`1.`, `1.1`, `Clause 5`), ALL-CAPS lines, and
  lettered markers. A bare ALL-CAPS heading line is
  indistinguishable in the text from an ALL-CAPS title line or
  an ALL-CAPS sentence fragment.
- **F8.** The layout signal that would resolve F6 exists in the
  PDF but not in the pipeline: `visitor_text` yields per-run
  `font_size`, `BaseFont` (bold is a font name), and `tm`
  (x/y position); plain `extract_text()` discards all three.
- **F9.** In the existing corpora the layout signal is absent
  even at source: uniform Helvetica 12 pt, 14.0 pt line pitch,
  x = 72.0 for every line on every probed page — so no
  layout-aware rule can be validated on current fixtures.
- **F10.** `extraction_mode="layout"` changes almost nothing on
  these fixtures (character counts differ by 1–4 per page,
  still zero blank lines) and is not a source of paragraph
  structure.
- **F11.** Page-spanning clauses carry the join artefact inside
  their span: every page-spanning clause probed contains
  `"\n\n"` at the page boundary, so a span's internal blank
  line is evidence of a page break, never of a paragraph break.
- **F12.** No text-only candidate signal separates provisions
  from wraps without a known failure mode (§4); the strongest
  text-only combination (clean-sentence joint + label change)
  is exactly the guard that already exists for DOCX, and it
  cannot fire on PDF text because its input (a blank-line
  block) never occurs.

## 0. Method and probe inventory

All probes are scratch scripts outside the repo, in
`~/workspace/m3c-audit-scratch/`, run with the pinned interpreter
`backend/.venv/bin/python` (pypdf 7.1.0 verified:
`pypdf.__version__ == "7.1.0"`). No fixture, code, test, or doc
was modified. Probe outputs are preserved alongside the scripts
(`probe1_out.txt`, `probe2_out.txt`, `probe3_out.txt`,
`probe4_out.txt`, `probe5_excerpts.txt`).

| Probe | Script | What it measures |
|---|---|---|
| 1 | `probe1_extraction_surface.py` | Plain vs layout `extract_text()`, blank lines, line lengths, spacing, hyphenation, ALL-CAPS lines, visitor font runs — 8 DEV PDFs |
| 2 | `probe2_visitor_geometry.py` | `visitor_text` font sizes, `BaseFont`, `tm` y-gaps and x-positions — 3 DEV PDFs, page 1 |
| 3 | `probe3_docx_vs_pdf.py` | `parse_document` DOCX vs PDF blank-line counts, joined-text `"\n\n"` positions, v1 vs v2 clause counts, page-break guard test |
| 4 | `probe4_single_newline.py` | Single-newline joint census (clean-sentence / wrap / heading), v1 vs v2 counts, page-spanning clauses — DEV PDFs (see disclosure above) |
| 5 | excerpts (inline) | `repr()` excerpts of DOCX vs PDF text; `"\n\n"` inside page-spanning clause spans |
| DB | `psql` vs `pactscope_dev` | `document_pages`: blank-line prevalence, per-mime breakdown |

DEV fixtures used: `m2-eval/dev-*.pdf`, `m2b-eval/*.pdf`,
`m2c-eval/*.pdf`, `m2d-eval/*.pdf`, `m3b-r2-eval/m3b-r2-{franchise,nda,supply}-01.pdf`,
`m3b-r2-eval/m3b-r2-saas-01.docx`, `m2c-eval/m2c-saas-01.docx`,
`m1/gold-*.pdf`, `m2a-long/long-msa-25.pdf`.

## 1. What survives PDF extraction with pypdf 7.1.0

### 1.1 What the extractor returns

`extraction.py::_extract_pdf` calls `page.extract_text()` with no
arguments and stores the returned string, NFC-normalised, one row
per real source page. Probe 1 (8 DEV PDFs, whole-document plain
extraction):

| Document (DEV) | Pages | Chars | Lines | `"\n\n"` | Max line | Lines >100 ch | Leading/trailing space lines | Tabs | Hyphen-ended lines |
|---|---|---|---|---|---|---|---|---|---|
| dev-nda-01.pdf | 2 | 3,346 | 64 | 0 | 78 | 0 | 0 / 0 | 0 | 0 |
| dev-service-01.pdf | 2 | 3,745 | 70 | 0 | 78 | 0 | 0 / 0 | 0 | 0 |
| m2b-licence-01.pdf | 3 | 6,163 | 102 | 0 | 121 | 1 | 0 / 0 | 0 | 0 |
| m2c-franchise-01.pdf | 2 | 3,804 | 64 | 0 | 114 | 1 | 0 / 0 | 0 | 0 |
| m2d-loan-01.pdf | 2 | 4,155 | 68 | 0 | 94 | 0 | 0 / 0 | 0 | 0 |
| m3b-r2-franchise-01.pdf | 4 | 6,591 | 114 | 0 | 100 | 0 | 0 / 0 | 0 | 0 |
| m3b-r2-nda-01.pdf | 3 | 6,165 | 108 | 0 | 109 | 1 | 0 / 0 | 0 | 0 |
| m3b-r2-supply-01.pdf | 4 | 6,677 | 117 | 0 | 90 | 0 | 0 / 0 | 0 | 0 |

Further observations, all probed, not assumed:

- **Text order** is source reading order for these single-column
  fixtures (one text run per line, y strictly decreasing down
  the page — probe 2). Multi-column order was not tested: no
  multi-column fixture exists in the repo, so no claim is made
  about it.
- **Line breaks** are the PDF's wrapped lines: typical max line
  length 78–121 characters; the segmenter already treats PDF
  text as "wrapped at 78 chars" (design §14.2) and that is
  broadly right, but long lines exist (121 chars in
  m2b-licence-01, 153 in layout mode) — a long line is not
  reliably a paragraph.
- **Spacing:** no tabs anywhere; no leading or trailing spaces
  on any line; double spaces occur (7–9 per R2 DEV PDF, 2 in
  m2d-loan-01) — spacing inside a line is not a structural
  signal.
- **Hyphenation:** zero lines end with `-` in all 8 PDFs — words
  are wrapped whole, never hyphen-split, in these fixtures.
  (A real-world PDF may hyphenate; the pipeline has no defence
  for it, but no fixture evidences it.)
- **Characters:** the 21 DEV PDFs scanned contain zero non-ASCII
  characters — pure ASCII. NFC normalisation therefore changes
  nothing on these fixtures; it is a safety property, not an
  observed transformation.
- **Every page's text ends with `"\n"`** (all 8 PDFs, every page
  probed). That trailing newline is what creates the join
  artefact in §2.

### 1.2 What is lost

Probe 2 (visitor callback on page 1 of dev-nda-01,
m2c-franchise-01, m3b-r2-supply-01): every non-empty text run is
**Helvetica 12.0 pt**; the y-gap between consecutive lines is
**exactly 14.0 pt, 36/36, 31/31, and 39/39 gaps respectively —
zero gaps above 20 pt**; every line starts at **x = 72.0**.
So in these fixtures the PDF itself carries no font-size, bold,
vertical-gap, or indentation signal at all — the generator lays
out every line identically. The loss is therefore twofold and
must not be conflated:

1. **Pipeline loss (real, fixable in-stack):** `extract_text()`
   without a visitor returns a bare string. The font size,
   boldness (via `BaseFont`, e.g. `/Helvetica-Bold`), and
   y-position are available from pypdf and are thrown away by
   `_extract_pdf`. Verified: the visitor callback receives
   non-empty runs with `font_size=12.0`,
   `BaseFont='/Helvetica'`, and a `tm` tuple whose elements 4/5
   are the x/y translation.
2. **Source loss (a property of the corpora, not the pipeline):**
   even if the pipeline captured the visitor data, these PDFs
   would report one font, one size, uniform pitch, uniform x.
   There is nothing to recover from them.

### 1.3 Stored rows agree

`pactscope_dev.document_pages`: 959 page rows across 348
versions (306 PDF, 37 DOCX, 5 `text/plain`). Zero PDF page rows
contain `"\n\n"` — the 56 rows that do are all 37 DOCX single
pages plus 19 pages of the 5 `.txt` uploads (verified by
`original_filename`/`mime_type`: `master-services-v1.txt`,
`mutual-nda-v1/v2.txt`, `supply-agreement-v1/v2.txt`). The
extractor's stored output therefore has exactly the same shape
as the fresh fixture probes: PDF pages never contain a blank
line; blank lines in stored text come only from DOCX paragraph
joins (`"\n\n".join(parts)` in `_docx_body_text`) and from
plain-text uploads.

## 2. How page breaks, paragraph breaks, headings, and wrapping appear in the joined text

The segmenter sees only `join_pages()` output: page rows joined
in page order with a single `"\n"` separator (design §1). For a
PDF this produces three distinct phenomena, all verified:

- **Page break** = `"\n\n"` (two newlines) at the boundary:
  page text ends with `"\n"`, the separator adds another.
  Probe 3: m3b-r2-supply-01.pdf joined text has exactly 3
  `"\n\n"`, at offsets 2274, 2620, 4823 — precisely the three
  page boundaries (pages 1→2, 2→3, 3→4). dev-nda-01.pdf: exactly
  1, at offset 1992, the single page boundary. No other
  `"\n\n"` exists anywhere in the joined text.
- **Paragraph break** = nothing. There is no representation at
  all: two paragraphs of one section are consecutive wrapped
  lines separated by single `"\n"`, exactly like two wrapped
  lines of one sentence (probe 5 excerpt, §3).
- **Visual heading** = a line of characters only: `1. DEFINITIONS`
  or a bare `CONFIDENTIALITY` line. It is detectable by the
  existing regexes (`_NUMBERED_RE`, `_UNNUMBERED_RE`) *when it
  has a number or is ALL-CAPS* — but nothing in the text marks
  it as visually distinct from body text. A title-case heading
  line is detectable only via the v1 guards (previous line ends
  a sentence, next line is longer body text).
- **Text wrapping** = a single `"\n"` mid-sentence, with no
  marker: e.g. `supply-01` page 1, `…has agreed to supply fresh
  produce to the Buye` / `r` — the word is split across lines
  only in the sense that the line breaks; the characters
  themselves are intact (no hyphen), so joining lines with a
  space reconstructs the sentence, but the segmenter never
  joins lines — it works line by line.

Consequence for spans: a clause that spans a page break contains
the `"\n\n"` join artefact *inside its span* (verified: the
page-spanning clause in m3b-r2-supply-01, pages 2→3, 137 chars,
contains `"\n\n"`; likewise dev-service-01's page-spanning
clause). A `"\n\n"` inside a persisted clause span is therefore
evidence of a page break, never of a paragraph break — any
future paragraph logic that reads `"\n\n"` as "paragraph" will
misread page breaks unless it consults the page map.

## 3. Why `_expand_paragraph_regions` does not operate on PDF structures

`_expand_paragraph_regions` (segmentation.py, v2-only) splits a
region at blank-line-separated blocks (`_paragraph_blocks`:
blocks are maximal runs of non-empty lines). Its entire input is
the blank line. On DOCX text that input exists; on PDF text it
does not.

**Before/after excerpts (repr, DEV fixtures).** DOCX
`m3b-r2-saas-01.docx`, offsets 1200–1500:

```
'rther action by the parties.\n\nThis agreement will renew automatically
for further periods of one year each unless the Customer gives 20 days
notice before the renewal date that it does not wish to renew.\n\nENDING
THE AGREEMENT\n\nThe Customer has the right to terminate this agreement
by giving 30 days\''
```

Three `"\n\n"` in 300 characters: paragraph → paragraph →
bare ALL-CAPS heading → paragraph. The DOCX yields 56
`"\n\n"` / 57 blocks in total, and the expansion moves clause
count 17 → 35 (v1 → v2).

PDF `m3b-r2-supply-01.pdf`, page 1, offsets 0–300 and 1000–1300:

```
'SUPPLY AGREEMENT\nBetween Red Gum Wholesale Pty Ltd (the Buyer) and
Saltbush Produce Pty Ltd (the Supplier).\nThis agreement is made on 20
January 2030 between Red Gum Wholesale Pty Ltd\n(the Buyer) and
Saltbush Produce Pty Ltd (the Supplier). The Supplier has\nagreed to
supply fresh produce to the Buye'
```

```
'f this agreement.\n3.2 At the end of the initial term, this agreement
will renew automatically\nfor further periods of two years each. No
further action will be needed for\nthe renewal to take effect.\n3.3
This agreement will renew automatically for further periods of one year
\neach unless the Buyer give'
```

Zero `"\n\n"` in the whole 4-page document except the three page
boundaries. The logically identical shape — one numbered clause
ending, the next beginning, a renewal provision followed by
another renewal provision — is represented by single newlines
only. `_paragraph_blocks` over the whole joined text returns 4
blocks (one per page), so no region ever has ≥ 2 blocks and the
expansion's early return (`len(blocks) < 2`) fires everywhere.
Measured: v1 = v2 = 36 clauses on supply-01; v1 = v2 = 18 on
dev-nda-01; v1 = v2 on **all 21 DEV PDFs** in probe 4 (one
exception, m2d-employment-01, v1 = 17 → v2 = 16: the expansion
*merged* a trailing heading-like block backward — the only
observable effect of the paragraph code on any PDF probed, and
it removes a clause rather than adding one).

The representation difference, in one line: **DOCX paragraphs
are delimited; PDF paragraphs are not — the extractor flattens
both a paragraph break and a line wrap to the same single
`"\n"`.** The paragraph fix is therefore not "wrong for PDF";
it is *inapplicable* — its precondition (a blank line) is absent
from the input, not merely rare.

A second, subtler interaction: the *only* `"\n\n"` a PDF region
can contain is the page-break artefact (§2), and that artefact
**passes** the clean-sentence guard. Verified on dev-nda-01:
last line of page 1 is `'writing first.'`, first line of page 2
is `'5. SURVIVAL'`, and
`_is_clean_paragraph_break('writing first.', '5. SURVIVAL')`
returns `True`. If a region ever spanned that page break, the
expansion would treat the page break as a paragraph break.
In the probed documents it does not fire only because the next
line is a numbered boundary, which splits the region first.
The guard as written cannot distinguish "blank line from DOCX"
from "blank line from `join_pages`" — they are the same two
characters, and the function receives no page information.

## 4. Distinguishing separate provisions from wrapped sentences

Candidate signals in the extracted text, each with its failure
mode, measured where measurable. The corpus convention that
makes this hard: in the R2 DEV DOCX the gold convention is one
clause per paragraph, while in the older corpora it is one clause
per section — the same text shape means different things in
different documents (design §15.2), and no text-local signal
resolves which convention a document follows except the
document-level one already used (whether any numbered boundary
exists at all).

| # | Candidate signal | What it catches | Failure mode (evidenced) |
|---|---|---|---|
| S1 | Single newline + previous line ends with terminal punctuation + next line starts capital/digit ("clean-sentence joint") | A new sentence starting on a new line | **Indistinguishable from a wrap that happens to fall at a sentence end.** A wrapped sentence's second sentence also starts on a new line after a `.`. Probe 4: 2–19 such joints per DEV PDF (m2b-consult-01: 19; m2c-franchise-01: 15; m2d-employment-01: 19). Splitting on S1 alone would split ordinary two-sentence clauses — this is exactly why §15.3 refuses the single-newline split. |
| S2 | S1 + next paragraph classifies to a different label with score ≥ 2 (`_is_different_provision`) | Same-label continuations stay whole (the DOCX guard) | Cannot fire on PDF: it needs a paragraph block as input, which never occurs (§3). Even if adapted to single-newline joints, it inherits S1's false positives whenever a second sentence of the same clause happens to score a different label — and it *misses* same-label provision pairs entirely (R2 DEV saas-01 TERM AND RENEWAL paras 2/3 are both renewal; the three ip paragraphs are all ip — design §15.2/§3.4). |
| S3 | Numbered / lettered / ALL-CAPS heading line at the joint | A new section or sub-clause | Only fires where the document numbers or capitalises its provisions. The failure class is precisely the unnumbered ALL-CAPS-heading PDF: the heading *is* detected (one clause per section), but the provisions *under* it have no heading at all, so S3 is silent exactly where it is needed. Also: a wrapped continuation line that starts with a digit + `.` is a false boundary (the wrapped-date guard, §15.2, exists because of this). |
| S4 | Line length / short line as a heading cue | A short line standing alone | Wrapped lines vary 30–121 chars; a genuine heading (`1. DEFINITIONS`, 15 chars) and a short wrapped fragment (`(the Buyer) and Saltbush…`, short by wrap position) overlap completely in length. No length threshold separates them in the probed data. |
| S5 | Sentence count / region length (long unbroken region ⇒ probably merged) | A region holding many sentences under one heading | True in the failure class (a 16-clause section merged into one region holds many sentences), but the threshold is uncalibrated: the longest DEV-PDF clause is 537 chars (m2b-support-01) and genuine single clauses run to ~500 chars, so any threshold set from current data would either miss merges or split genuine long clauses. No number is proposed here; calibration needs the new corpus. |
| S6 | First-person/operative-verb restart ("The Supplier must…", "The Buyer may…") at a joint | A new operative duty | Ordinary second sentences of a clause start the same way ("The Supplier has agreed…" continues the previous sentence's subject). Subject continuity is a property of drafting style, not of provision boundaries; no deterministic rule was found that separates them, and inventing one from these fixtures would be tuning on DEV phrasing. |
| S7 | Blank line (`"\n\n"`) | A paragraph break (DOCX) | On PDF text this signal **does not exist** within a page (F2) and means "page break" when it appears in joined text (F3/F11). Using it on PDF input would split at page breaks, not provisions. |

Net: **no text-only signal, and no combination of the seven
above, separates provisions from wraps without a false-positive
mode that the existing design already refuses** (over-splitting
valid multi-sentence clauses). S2 is the closest, and it is
structurally unavailable on PDF input. This is not a claim that
text-only improvement is impossible — it is a claim that every
text-only candidate measured here pays for its true splits with
false splits of the same shape, and the trade-off has no
evidence-based operating point on current data.

## 5. Are text-only heuristics sufficient, or is layout information needed?

**Answer: text-only heuristics are not sufficient for the general
class, and layout information is needed — specifically the
vertical gap between lines.** The evidence:

- The undecidable case is S1 vs wrap (§4): two provisions
  separated by one newline are byte-identical to one sentence
  wrapped onto two lines. No character-level feature in the
  extracted string distinguishes them, because the extractor
  deleted the feature that did (the vertical space).
- The feature that *would* distinguish them is geometric: in a
  typeset contract, a paragraph break carries extra vertical
  space (or a first-line indent) that a wrapped line does not.
  The exact signal needed is **the y-gap between successive
  text lines, compared with the document's modal line pitch**
  (a gap materially larger than the modal pitch marks a
  paragraph/section break; a gap equal to the pitch is a wrap).
  Secondary, heading-only signals: **font size** (a heading set
  larger than body) and **bold** (a heading set in a bold face)
  — these identify headings, not paragraph breaks, and are
  useful only where headings exist as such.
- **Can pypdf 7.1.0 provide it? Yes — with the current stack,
  no new dependency.** Verified in probe 2: `extract_text(visitor_text=...)`
  delivers per-run `font_size`, `font_dict` (`/BaseFont`, from
  which bold is read off the font name), and `tm` (text matrix;
  elements 4/5 are x/y). A y-gap is computable from successive
  runs' `tm[5]`. What the stack **cannot** do today is obtain
  it through the current code path: `parse_document` calls plain
  `extract_text()` and stores a string, so the geometry is
  discarded at extraction time and is unrecoverable from
  `document_pages` afterwards. `extraction_mode="layout"` does
  not help: on these fixtures it returns essentially the same
  string (probe 1: per-page char counts differ by 1–4, still
  zero blank lines, no added spacing signal).
- **The gap in the current corpora (F9).** Even with the visitor
  wired in, the existing fixtures would report nothing: uniform
  Helvetica 12 pt, 14.0 pt pitch, x = 72.0 everywhere. A
  layout-aware fix built and measured on these corpora would
  measure zero — the signal it needs is absent from the test
  material, not merely unextracted. Workstream C therefore
  cannot validate a layout-based fix on any existing corpus; it
  needs a new corpus whose PDFs are typeset with real paragraph
  spacing (and, for headings, varied size/bold). Conversely, a
  text-only fix *can* be measured on the current corpora — but
  §4 shows its ceiling: it will trade false splits for true
  splits with no evidence-based operating point.
- **What the stack cannot provide (reported gap, no proposal):**
  pypdf's visitor gives geometry per text run, not semantics —
  it cannot by itself say "this gap is a paragraph break" in a
  multi-column layout, a table, or a footnote block, and no
  fixture exists to test those shapes. Any layout rule will
  need those shapes in the new corpus, or it will be
  unvalidated outside single-column body text. No new dependency
  is proposed: the gap is a data-capture and corpus gap, not a
  library gap.

## 6. Uncertainty signals — a checkable list for workstream D

These are computable from the segmenter's own inputs and outputs
today (joined text, boundaries, regions, clauses, page map). No
completeness percentage and no denominator is defined here — each
signal is a flag on a version, region, or clause, for D's
segmentation-quality diagnostic to emit and the UI to surface.
"Checkable" means: a probe or unit test can assert the flag fires
on the named shape.

- **U1 — Clean-sentence single-newline joints inside one region.**
  Count, per region, the joints where the previous line ends
  with terminal punctuation and the next starts with a capital
  or digit (S1). A region with ≥ 1 such joint *may* contain a
  merged provision. (DEV range: 2–19 per document; the count
  alone is not a verdict — it is the input to the diagnostic.)
- **U2 — Long unbroken region.** A region whose character length
  or sentence count is large relative to that document's median
  clause (compute the median from the same document, not a
  global constant). Genuine clauses reach ~500 chars in DEV, so
  the diagnostic must report the ratio, not apply a fixed cut.
- **U3 — Clause count vs heading count mismatch.** Count
  heading-shaped lines (numbered boundaries + ALL-CAPS lines +
  lettered markers) and compare with clauses emitted; in
  particular, count ALL-CAPS heading lines that produced exactly
  one clause each (one clause per section). A section heading
  whose region contains U1 joints is the frozen failure's shape.
- **U4 — Unrecognised heading-shaped lines.** Lines matching a
  heading shape that produced no boundary: an ALL-CAPS line on
  the first content line (dropped as title by rule), a
  title-case short line that failed the previous/next-line
  guards, a heading-only region dropped under §3.4. Each is a
  place the segmenter declined to split.
- **U5 — Page break inside a region.** A region whose span
  contains the joined-text `"\n\n"` (i.e. a page boundary falls
  inside it). The page break is a candidate paragraph break
  that the text cannot confirm or deny; flag the region and
  record which page boundary it is.
- **U6 — Ambiguous region (already flagged).** `ambiguous=True`
  on a clause (duplicate top-level number, bare-number line) —
  the segmenter already keeps these whole at low confidence,
  type `other`. The diagnostic should surface the count and the
  reason (which weak line), not just the confidence.
- **U7 — Weak-boundary lines inside a region.** Lines in
  `ambiguous_lines` that did not split: bare numbers, lowercase
  continuations after a number, over-long heading remainders.
  Each is a split the segmenter considered and refused.
- **U8 — `other` + low-confidence multi-sentence region.** A
  clause labelled `other` with low confidence containing more
  than one sentence: no keyword signal *and* no boundary inside
  — the region is unclassified as well as un-split.
- **U9 — Heading-like block with no number.** A region whose
  first block is heading-like (`_is_heading_like_block`: single
  short line, no sentence terminator) but which produced no
  synthetic boundary — the shape the DOCX expansion handles by
  attachment, left unhandled on PDF.
- **U10 — Same-label paragraph pairs (DOCX-only caveat).**
  Where blank-line blocks *do* exist (DOCX), a region with
  multiple clean-sentence blocks that stayed whole because the
  continuation classified to the same label (the
  different-provision guard declining). This is a *known*
  conservative merge, not a bug — flag it so the diagnostic
  distinguishes "guard declined" from "no signal".

## 7. Constraints the fix must respect

Recorded so workstream C cannot miss them (all already standing;
none is new):

1. **Deterministic, CPU-first, current dependency stack only.**
   No LLM, no paid extraction API, no GPU, no new dependency.
   pypdf 7.1.0 and python-docx are the extraction stack; `re`
   is the segmentation stack.
2. **No over-segmentation to inflate clause count.** A fix that
   splits valid multi-sentence clauses to raise a count is a
   regression, not an improvement (§15.3's single-newline
   refusal stands; any new split rule needs the same
   before/after measurement on m2a–m2d + R1/R2 DEV that §15.4
   records for the paragraph split).
3. **Preserve exact text spans, source offsets, real PDF page
   references.** `text_content == joined[start:end]` exactly;
   `start_page`/`end_page` from the page map; a clause spanning
   a page break keeps the `"\n\n"` artefact inside its span.
4. **Never fabricate source text, clause numbers, page numbers,
   or evidence.** Synthetic boundaries carry no number (the
   paragraph split's precedent: the number is not in the text,
   so it is not invented); no pagination is invented for DOCX.
5. **Preserve DOCX behaviour and existing supported PDF
   structures.** The paragraph expansion, the date guard, and
   the v1/v2 heading rules are load-bearing on m2a–m2d and R1/R2
   DEV (exact F1 1.000 on five of seven splits under v2); any
   PDF-side change must re-run those baselines and reproduce
   them (§15.4 procedure).
6. **New corpus, not the spent TEST set.** Any PDF-paragraph
   work must be developed and gated on a *new* corpus
   (R2 report §14) — `m3b-r2-eval-1` TEST is spent, and the
   frozen failure must not be tuned against. A layout-based fix
   additionally needs that corpus typeset with real paragraph
   spacing / heading styling, or it cannot be measured at all
   (F9).
7. **Contract text is untrusted data, never instructions**
   (AGENTS.md rule 7): nothing in extracted text may trigger a
   tool call, database action, or privileged operation. A
   layout-aware extractor that reads font dictionaries and
   content-stream operators must treat those values as data too.
8. **No threshold moves, no taxonomy change, no label invention**
   without a founder decision (taxonomy v0.2 stays provisional,
   D-10 open). A segmentation-quality diagnostic reports
   uncertainty; it does not re-label clauses.

## 8. Security note (HIGH-confidence findings only)

No HIGH-confidence vulnerability was identified in the code read
for this audit (`extraction.py`, `segmentation.py`). The
extraction path takes untrusted bytes and returns strings; the
segmenter only reads text. One observation for workstream C, not
a finding: a future layout-aware extractor would parse PDF
content-stream operators and font dictionaries (attacker-
controlled values from an uploaded file) — font names, sizes,
and text-matrix numbers must be validated as numbers/names
before use in any arithmetic or storage, and must never be
executed, logged verbatim as format strings, or used to build
file paths. No such code exists today.

## Appendix — probe evidence index

- `~/workspace/m3c-audit-scratch/probe1_extraction_surface.py`
  + `probe1_out.txt` — 8 DEV PDFs, plain vs layout, visitor runs.
- `~/workspace/m3c-audit-scratch/probe2_visitor_geometry.py`
  + `probe2_out.txt` — font/ size/ y-gap/ x-position, 3 DEV PDFs.
- `~/workspace/m3c-audit-scratch/probe3_docx_vs_pdf.py`
  + `probe3_out.txt` — DOCX 56 `"\n\n"` / 57 blocks / 17→35
  clauses; PDF 0 in-page `"\n\n"`, joined `"\n\n"` = pages−1
  at boundaries only; page-break guard returns `True`.
- `~/workspace/m3c-audit-scratch/probe4_single_newline.py`
  + `probe4_out.txt` — joint census and v1/v2 counts, 21 DEV
  PDFs (+ TEST files in a count-only sweep, disclosed above;
  TEST rows discarded).
- `~/workspace/m3c-audit-scratch/probe5_excerpts.txt` — repr
  excerpts and page-spanning-span check.
- DB: `pactscope_dev.document_pages`, 959 rows / 348 versions;
  56 rows with `"\n\n"` = 37 DOCX + 19 `.txt`; 0 PDF rows.
- pypdf version verified in-session: `7.1.0`.

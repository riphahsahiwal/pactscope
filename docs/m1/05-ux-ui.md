# UX/UI Specifications

**Status:** Planning only (Phase L4). No component is implemented.
These are specifications for M1 implementation, written against the
existing design system (`docs/DESIGN.md`) and the existing web app
(Next.js 15, React 19, Tailwind 4, shadcn/ui `button` only so far).

## Summary

M1 adds five screens to the web app: a contract library, contract
detail with its versions, an upload flow, a processing view, and a
document viewer. The viewer is the heart of the product: the document
on one side, its pages and extraction warnings visible without
hunting. Everything in this document is a specification — layout,
states, copy, keyboard behaviour, and accessibility requirements —
not code. A component is done when it matches its specification and
passes the tests in document 07 §5.

## 1. Design constraints (Selected)

- Stack: Next.js App Router, TypeScript strict, Tailwind CSS,
  shadcn/ui, Lucide icons. No new UI framework in M1.
- Tokens: `DESIGN.md` §3 (light/dark). All text pairs already
  verified ≥ 4.5:1 in M0. No new colour is introduced in M1;
  extraction-quality and processing states reuse the existing
  `--priority-*` and feedback tokens, always paired with text, never
  colour alone.
- Typography and spacing: `DESIGN.md` §4 (4 px scale, 1280 px max
  content width, breakpoints 360 / 640 / 768 / 1024 / 1280 / 1536).
- Accessibility target: WCAG 2.2 AA (`DESIGN.md` §9). Every
  interactive element is keyboard-operable with a visible focus
  ring; every status change is announced in a live region; the app
  works at 200% zoom and honours `prefers-reduced-motion`.
- Tone: neutral, plain English. "Potential issue", "review
  priority", "appears to". Never "illegal", "unenforceable",
  "compliant", or "safe" (DESIGN.md §2, RULES.md §9).
- No decorative animation implying intelligence or confidence.

## 2. Screens and routes (Recommended)

| Route (Recommended) | Screen | M1 state |
|---|---|---|
| `/contracts` | Contract library | New |
| `/contracts/[id]` | Contract detail (metadata + versions + upload) | New |
| `/contracts/[id]/documents/[versionId]` | Document viewer | New |
| `/contracts/[id]/upload` | Upload | **Not a separate route in M1** — upload is a dialog on contract detail; the route string is not implemented. |
| `/dashboard`, `/sign-in` | Existing shells | Unchanged |

Primary navigation gains a **Contracts** item (Dashboard, Contracts,
Reports, Settings per DESIGN.md §5; Reports and Settings stay as
placeholders until their features exist and must not look
implemented).

## 3. Contract upload (Recommended)

### Dropzone (`upload-dropzone.tsx`)

States (DESIGN.md §6): idle, drag-over, uploading, accepted,
validation error, processing. Behaviour:

- Accepts one file at a time (multi-file upload is out of M1).
  Drag-and-drop **and** a keyboard-operable "Choose file" button;
  the dropzone is a real `<button>`/labelled input, not a
  `div onClick`, so it works with keyboard and screen readers.
- Client-side pre-checks before any network call: extension
  (`.pdf`, `.docx`), MIME, and size (≤ 10 MiB) using the File API.
  A file failing a pre-check shows an inline error immediately and
  is never uploaded. These checks are a courtesy only — the server
  re-validates everything (document 02 §2).
- Shows the selected file's sanitized display name, size in human
  units, and detected type before upload starts. The user confirms
  with an explicit **Upload** button; dropping a file does not
  start the upload by itself (prevents accidental uploads).
- While uploading: a progress bar with percent and bytes sent,
  a **Cancel** button that aborts the request (the server discards
  the partial upload; no version row is created), and the dropzone
  is disabled.
- On acceptance: the dropzone shows the 202 response (version id,
  SHA-256 short form) and hands over to the progress component (§4).
- On rejection: the error code and message from the API are shown
  verbatim in plain language (e.g. "This file is larger than the
  10 MB limit."), with the next action ("Choose a smaller file" /
  "Remove the password and upload again"). No stack trace, no
  technical detail.

### Upload copy (Recommended, plain English)

- Idle: "Upload a contract — PDF or DOCX, up to 10 MB and 100
  pages."
- Drag-over: "Drop the file to upload it."
- Size error: "This file is larger than the 10 MB limit."
- Type error: "Only PDF and DOCX files are accepted."
- Encrypted: "This PDF is password-protected. Remove the password
  and upload again."

## 4. Upload progress and processing states (Recommended)

Component: `upload-progress.tsx`. After the 202 response, the UI
polls `GET /documents/{id}` every 2 seconds (backing off to 5
seconds after 30 seconds) until the status is terminal. Polling
stops when the user navigates away, and after 5 minutes without a
terminal status — then it shows "Still processing — this is taking
longer than expected. You can leave this page; extraction
continues." with a manual Refresh button.

| Extraction status | What the user sees |
|---|---|
| `queued` | "Waiting to start extraction." Stepper: Uploaded ✓ → Queued (current). |
| `processing` | "Extracting text… page X of N" when the page count is known, otherwise "Extracting text…". Stepper: Uploaded ✓ → Extracting (current). A note: "You can leave this page; extraction continues." |
| `ready` | "Extraction complete — N pages ready." Button: **Open document**. Stepper complete. |
| `partial` | "Extraction finished with warnings — N of M pages have limited or no text." Button: **Open document** and a link to the warnings list. The warning is visible here, not hidden in the viewer. |
| `failed` | "Extraction failed: <plain-language reason>." Buttons: **Retry extraction** (same stored file, no re-upload) and **Upload a different file**. The failed version stays listed as history. |

The stepper reuses the DESIGN.md §6 progress-stepper states
(queued, parsing, ready, failed). Status changes are announced via
`aria-live="polite"`. Polling failures (network error) show "Could
not check status — retrying…" and keep polling; they never present
a stale status as current.

## 5. Contract library (Recommended)

Route `/contracts`. A table (not cards) on desktop: Title, Type,
Counterparty, Status, Updated, Versions. On mobile it collapses to
a stacked list with the same fields.

- Status badges use text + the existing priority tokens:
  `Draft`, `Uploaded`, `Processing`, `Ready`, `Failed`, `Archived`.
- Filters: status and contract type (allowlisted values only);
  search by title (server-side `q`, API.md §12). Pagination:
  `limit` 20, cursor preferred.
- Empty state (DESIGN.md §10): "No contracts yet. Upload your
  first contract to begin a review." + **Upload a contract**
  button + the disclaimer line (see §8). The empty state must not
  look like an error.
- Each row links to contract detail. Rows show the latest version's
  extraction state as a secondary line ("Version 2 — extraction
  failed") so a failed upload is visible from the library.

## 6. Contract detail (Recommended)

Route `/contracts/[id]`. Sections, in order:

1. **Header:** title, contract type, counterparty, governing law,
   status badge, created/updated dates.
2. **Upload:** the dropzone (§3) and a note of the limits.
3. **Versions:** a table of document versions — version number,
   filename, size, SHA-256 (short form, full value on click/copy),
   page count, extraction status, uploaded date, and actions (Open,
   Download, Retry extraction when failed). The latest version is
   marked "Current". Older versions are readable history; they are
   never silently replaced.
4. **Activity:** audit events for this contract (upload, extraction
   completed/failed, download), newest first, with actor and time.
   Metadata only — no document excerpts.

A cross-tenant or nonexistent contract shows the generic
"not found" state (DESIGN.md §10, permission-denied row): it never
reveals whether the contract exists.

## 7. Page-aware document viewer (Recommended)

Route `/contracts/[id]/documents/[versionId]`. This is the screen
M1 is judged on.

### Layout

- Desktop (≥1024 px): two panes, about 55% document / 45% page
  panel (DESIGN.md §4). The document pane shows the rendered page;
  the side panel shows the page list with extraction quality per
  page and the extracted text of the selected page. Under 1024 px
  the panes become tabs: **Document** / **Pages & text**.
- The viewer must work without the PDF rendering library if that
  library fails to load: the extracted-text view is always
  available (see "Text view" below). A rendering failure never
  blocks reading the extracted text.

### Document pane

- Renders the stored PDF page by page (viewer library per document
  03 §6; recommended: PDF.js via `react-pdf`). Page navigation:
  previous/next buttons, a page-number input ("Page 3 of 19"), and
  keyboard arrows. Zoom controls (fit-width, 100%, +/-) and a
  "download original" button (authorized endpoint, document 01
  §4.3).
- For DOCX versions there is no native page rendering in M1: the
  document pane shows the extracted text as one flowing view (a
  DOCX is stored as a single page — document 03 §4.3), clearly
  labelled "Text view — DOCX files have no pages, so the text is
  shown as one flowing document. The original DOCX layout is not
  rendered in M1." This limitation is stated in the UI, not hidden.
- Text selection in the rendered page is supported where the
  library allows it; selection is for reading/copying only in M1
  (no annotation, no evidence capture — M2).

### Pages & text panel

- A list of all pages: page number, extraction-quality label
  (`Good`, `Partial`, `Empty`, `Needs OCR`, `Failed`), character count.
  Clicking a page moves the document pane to it.
- The selected page's extracted text is shown verbatim, in a
  monospace block for excerpts, with its page number and quality
  label. Empty pages show "No text was extracted from this page."
  rather than a blank box.
- Extraction warnings are listed at the top of the panel with their
  page numbers ("Page 4: only 12 characters extracted — the page
  may be a scanned image.").

### Extraction-quality banner

- `ready`, all pages good: no banner.
- `partial`: an amber banner — "Extraction finished with warnings.
  Some pages have limited or no text. The document is viewable,
  but a full review needs the missing pages." + a link that filters
  the page list to warned pages.
- `failed`: the viewer does not open; contract detail shows the
  failure state with Retry (§4).
- A version whose pages are all `needs_ocr` shows: "This document
  appears to be scanned. Text extraction found no readable text,
  and OCR is not part of this release."

### Viewer states

Loading (skeleton for the page area + "Loading document…"),
page error ("Could not render page N — the extracted text is still
available below."), empty document (0 pages — cannot happen after a
successful extraction; guarded anyway), and permission denied
(generic not-found). All per DESIGN.md §10.

## 8. Disclaimer and honest-AI copy (Selected)

- The viewer and contract detail carry the line: "PactScope extracts
  and organises contract text. It does not provide legal advice."
- The empty-findings state (for later milestones) is specified now
  so M1 does not bake in a wrong pattern: "No potential issues were
  surfaced for this review profile. This does not prove the contract
  is risk-free." M1 shows no findings at all; the line is included
  here as a standing rule for M2+.
- Extraction quality is described as what it is ("12 characters
  extracted") not as a judgement ("bad scan").

## 9. Responsive and accessibility checklist (M1 exit criteria)

- [ ] 360 px, 768 px, 1024 px, 1280 px viewports render without
  horizontal overflow; the viewer collapses to tabs under 1024 px.
- [ ] 200% zoom keeps upload, library, detail, and viewer usable.
- [ ] Every action is reachable and operable by keyboard; focus is
  visible; tab order follows the visual order.
- [ ] Dropzone, progress, and viewer status changes are announced
  in a live region.
- [ ] All status is text + icon, never colour alone.
- [ ] Reduced-motion preference disables non-essential transitions.
- [ ] Touch targets ≥ 24×24 px (44×44 preferred on touch layouts).
- [ ] The extracted text of every page is available to a screen
  reader as structured text, not only as a rendered image/canvas.

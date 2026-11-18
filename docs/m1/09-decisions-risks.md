# Outstanding Decisions and Risk Register

**Status:** Planning only (Phase L4). Every decision below is
**OPEN** unless marked otherwise. Nothing here is approved by
writing it down. The founder decides; this document gives him the
options, the cost of each, and a recommendation, once — per his
standing rule — so he is never asked the same question twice.

## Summary

Twelve decisions block M1 (D-10 blocks M2 planning, not M1), and
eleven risks need watching while M1 runs. The decisions are small
on purpose: most of them are limits and library choices that are
cheap to change later, recorded here so the change is deliberate
instead of accidental. Two decisions are not small — who reviews
the taxonomy/rubric, and whether malware scanning can wait — and
those are flagged as such. The risk register is honest about what
M1 does not protect against yet (notably malware scanning and
per-task memory limits), because a risk written down is a risk that
can be decided on.

## 1. Outstanding decisions

Format: **ID — question. Options (with cost). Recommendation.
Decide before. Mapped PRD question.**

### D-01 — Keep the 10 MiB file-size limit?

- **Options:** (a) Keep 10 MiB — no change, covers real contracts
  (a 100-page text PDF is typically 1–3 MiB). (b) Raise to 25 MiB —
  covers unusually large agreements, but raises parser CPU/RAM and
  disk exposure proportionally. (c) Lower to 5 MiB — tighter safety,
  but risks rejecting legitimate agreements.
- **Recommendation:** (a) Keep 10 MiB for M1. Revisit with measured
  data after M1 (how many uploads hit the limit, if any).
- **Decide before:** M1 step B3 (settings). **PRD:** OQ-03.

### D-02 — Keep the 100-page limit?

- **Options:** (a) Keep 100 pages. (b) Raise to 200 — covers very
  large agreements, doubles the worst-case extraction time and page
  rows. (c) Lower to 50 — tighter, but forces reviewers to split
  ordinary agreements.
- **Recommendation:** (a) Keep 100 pages for M1. The viewer and
  pagination are designed around it; raising it later is a
  one-line change plus a re-measurement.
- **Decide before:** M1 step B3. **PRD:** OQ-03.

### D-03 — Concurrent upload / extraction / rate limits?

- **Options:** (a) 2 concurrent extraction worker processes, 2 in-flight uploads per user, 10 uploads/hour per user (document 01 §5, 02 §1). (b)
  Higher limits — faster bulk testing, more CPU/RAM risk on one
  machine. (c) No rate limit — simplest, but no abuse bound.
- **Recommendation:** (a). These are settings, not architecture;
  they can be tuned after measurement.
- **Approved (founder, 2026-11-18):** (a). **ZIP ratio bound:**
  founder-approved **100×** (A2 Decision 1, 2026-11-18) — the L4
  10× bound rejected every legitimate DOCX (measured ~22×); the
  other ZIP limits are unchanged (100 MiB total, 50 MiB/entry,
  1,000 entries) and are enforced on actual decompressed bytes,
  not only metadata.
- **Decide before:** M1 step B3. **PRD:** OQ-03.

### D-04 — Extraction library stack (PDF + DOCX + signature detection)?

- **Recommendation (verified 18 Nov 2026, document 03):**
  **pypdf, pinned `==7.1.0`** (BSD-3-Clause, released 13 Nov 2026,
  very active) for PDF extraction; **python-docx `==1.2.0`** (MIT)
  for DOCX, accepting its inactive maintenance and documented gaps
  (no footnotes API, tracked deletions skipped) as risks; **pdfplumber
  deferred** to M2 (only if word coordinates or table structure are
  needed); **python-magic 0.4.27 (libmagic) + hand-rolled magic-byte
  checks** for file-type validation. **PyMuPDF is excluded** — AGPL-3.0;
  Artifex's licensing position requires disclosing PactScope's full
  source under AGPL for server-based use, or buying an unpublished-price
  commercial licence. Neither is acceptable for a closed private
  product. Any future proposal to use PyMuPDF needs a fresh founder
  decision with counsel's input.
- **Constraint (Selected, RULES.md §3):** avoid AGPL dependencies
  in distributed builds unless explicitly approved after license
  review.
- **Decide before:** M1 step A2 (founder gate). **PRD:** §11
  (parser evaluation is an M1 prerequisite).

### D-05 — Malware scanning for uploads: defer or include in M1?

- **Options:** (a) Defer — M1 is local-only with synthetic data;
  no real user uploads a file from outside the machine. Specify
  ClamAV (or equivalent) as a required step before any hosted or
  real-user milestone. (b) Include ClamAV in M1 — a daemon plus
  signature updates on the VM, more moving parts, and a new failure
  mode (scanner unavailable → uploads blocked or unscanned).
- **Recommendation:** (a) Defer, explicitly and temporarily. The
  residual risk is accepted for M1 only and is recorded in the risk
  register (R-02). It must be revisited before any real-user upload
  — that revisit is a founder gate, not a silent carry-over.
- **Decide before:** M1 step A2. This is a **not-small** decision.

### D-06 — Storage backend: local filesystem only in M1?

- **Options:** (a) Local filesystem behind the `StorageBackend`
  protocol (document 02 §5); Supabase Storage at Gate 2. (b) Build
  the Supabase backend now — impossible without Gate 2 (no free
  project slot; P0-E deferred). There is no real option (b) in M1.
- **Recommendation:** (a). The protocol keeps the migration path
  open without building it.
- **Decide before:** M1 step B1. **PRD:** OQ-02 (final provider
  decision stays open for Gate 2).

### D-07 — Extraction execution: BackgroundTasks orchestration + subprocess workers, or a durable queue?

- **Options:** (a) FastAPI `BackgroundTasks` for orchestration +
  isolated subprocess workers for parsing (document 01 §5). (b)
  Durable queue (arq/RQ/Celery + broker). Restart-proof, but a
  new system with its own hosting and failure modes.
- **Approved (founder, 2026-11-18):** (a) for M1 — parsing runs in
  an isolated child process; the parent enforces the 60-second
  deadline (SIGTERM to the process group, SIGKILL after a 5-second
  grace), bounds concurrency to 2 workers, and cleans up temp files
  and abandoned processes. A2 proved the budget cannot be forcibly
  enforced in-process. (b) becomes required when deployment goes
  multi-process, OCR arrives, or the founder requires restart-proof
  jobs.
- **Decide before:** M1 step C3.

### D-08 — Duplicate-upload behaviour (idempotent 200)?

- **Options:** (a) Idempotent return of the existing version
  (document 01 §4.1), with a new version allowed when the latest
  same-hash version failed. (b) Always create a new version —
  simpler, but accidental double-clicks pollute version history.
  (c) Reject duplicates with 409 — forces the user to notice, but
  punishes an innocent retry.
- **Recommendation:** (a). It matches the idempotency requirement
  (PRD §9, reliability) and keeps version history meaningful.
- **Decide before:** M1 step C2.

### D-09 — Document viewer library (PDF rendering)?

- **Recommendation (verified 18 Nov 2026, document 03):**
  **react-pdf 11.1.0, pinned, with 10.5.0 as the fallback** (MIT;
  React 19 / Next.js 15 compatible; v11 is ~2 months old, so M1
  tests it against the project's exact Next.js setup). PDF.js worker
  bundled locally, never hotlinked from a CDN. **DOCX is text-only
  in M1** — no paginated DOCX preview exists; docx-preview 0.4.1 is
  a post-M1 option.
- **Decide before:** M1 step A2 (same founder gate as D-04).

### D-10 — Who reviews the taxonomy and rubric (qualified legal reviewer)?

- **Question:** PRD OQ-05 and OQ-12 — who approves the clause
  taxonomy, risk categories, and severity rubric, and who is the
  named security/privacy reviewer and incident contact?
- **Options:** the founder names a qualified reviewer (a practising
  lawyer, a legal academic, or a qualified supervisor) before M2;
  or the founder reviews the drafts himself and records that the
  review was his own, with its limits stated.
- **Recommendation:** name an external qualified reviewer before
  M2 planning starts. The drafts in document 06 must not be used
  on real contracts on the strength of an agent-written document
  alone.
- **Decide before:** M2 planning (not an M1 blocker, but it must
  not be left until M2 implementation starts). This is a
  **not-small** decision.

### D-11 — Retention and deletion for uploaded test documents?

- **Options:** (a) No delete endpoint in M1; test-upload cleanup
  is manual or via the retention script (document 04 §5). (b) Build
  a delete-version endpoint in M1 — needs the soft-vs-hard delete
  decision, the `document.deleted` audit event, and storage-object
  removal, all of which are real design work.
- **Recommendation:** (a). Deletion semantics deserve their own
  decision once M1 shows how versions are actually used.
- **Decide before:** M1 step C2 (so the "no delete" scope is
  explicit). **PRD:** OQ-03 (retention period stays TBD for real
  data).

### D-12 — Extraction timeout (60 s) and stale-job reset (15 min)?

- **Options:** (a) 60 s timeout enforced by the parent on the
  subprocess worker, 15 min stale threshold (documents
  01 §5, 02 §1/§8). (b) Longer/shorter values — tunable after the
  M1 benchmark (document 07 §6) measures real extraction times.
- **Approved (founder, 2026-11-18):** (a) as starting values; treat
  the benchmark as the evidence that confirms or changes them. The
  timeout is parent-enforced on the worker process (SIGTERM, then
  SIGKILL after 5 s); a timeout marks the version `failed`
  (`EXTRACTION_TIMEOUT`) and never marks an incomplete extraction
  successful.
- **Decide before:** M1 step B3.

### D-13 — DOCX rendering: text view only in M1?

- **Options:** (a) Text view only, clearly labelled (document 05
  §7). (b) Render DOCX layout in the browser (needs a DOCX
  renderer; adds a dependency and fidelity questions).
- **Recommendation:** (a). Page-accurate DOCX rendering is a
  product feature of its own; M1's promise is accurate text and
  page references, which the text view delivers.
- **Decide before:** M1 step G1.

### Decision log (status at A3 — founder approvals 2026-11-18)

| ID | Decision | Status |
|---|---|---|
| D-01 | 10 MiB file-size limit | **Approved** — keep (founder, 2026-11-18) |
| D-02 | 100-page limit | **Approved** — keep (founder, 2026-11-18) |
| D-03 | Concurrency / rate limits | **Approved** — (a); ZIP ratio 100× (founder, 2026-11-18) |
| D-04 | Extraction library stack | **Approved** — pypdf 7.1.0 + python-docx 1.2.0; PyMuPDF excluded (AGPL); provisionally accepted, subject to A2 (passed) |
| D-05 | Malware scanning deferred | **Approved** — defer (founder, 2026-11-18) |
| D-06 | Local storage only in M1 | **Approved** — (a) (founder, 2026-11-18) |
| D-07 | Extraction execution | **Approved** — BackgroundTasks orchestration + subprocess workers (founder, 2026-11-18) |
| D-08 | Duplicate handling | **Approved** — (a) (founder, 2026-11-18) |
| D-09 | Viewer library | **Approved** — react-pdf 11.1.0 (fallback 10.5.0); DOCX text-only; conditional on the `npm audit` (A3) |
| D-10 | Taxonomy/rubric reviewer | Open — recommend external reviewer (deferred until M2 planning) |
| D-11 | No delete endpoint in M1 | **Approved** — (a) (founder, 2026-11-18) |
| D-12 | Timeout / stale-job values | **Approved** — (a); parent-enforced subprocess deadline (founder, 2026-11-18) |
| D-13 | DOCX text view only | **Approved** — (a) (founder, 2026-11-18) |

## 2. Risk register

Likelihood and impact are qualitative (Low / Medium / High) and
relative to M1's local-only, synthetic-data scope. "Owner" is the
party who must act; in M1 that is the implementing agent unless the
row says Founder.

| ID | Risk | L | I | Mitigation in this package | Residual / owner |
|---|---|---|---|---|---|
| R-01 | Parser vulnerability in the chosen PDF/DOCX library (malicious file → code execution or crash) | M | H | Pin the library; check known CVEs at selection (document 03); run the parser only on validated files, in an isolated worker process with no database access and no credentials, inside the parent-enforced timeout and concurrency caps; keep the library current. | A parser 0-day is not fully mitigable, but the worker process bounds the blast radius: no database access, no credentials, killable by the parent. Owner: agent (selection), Founder (AGPL call). |
| R-02 | Malware in an uploaded file is not scanned in M1 | L* | H | Deferred explicitly (D-05); M1 is local-only, synthetic data only. | *Likelihood is low only because no outside user uploads in M1. Must be closed before any real-user upload. Owner: Founder. |
| R-03 | Extraction fidelity loss (ligatures, hyphenation, tables, footnotes) makes page text subtly wrong | M | M | Gold-fixture exact-match measurement (document 07 §4); known acceptable differences documented, not hidden; per-page quality flags surface the gaps. | Some fidelity loss is inherent to text extraction; M2 segmentation must be evaluated against the same gold set. Owner: agent. |
| R-04 | Per-task memory exhaustion (a crafted file balloons RAM) | M | M | Size/page/ZIP bounds + parent-enforced timeout + concurrency caps (document 02 §6); per-worker RSS ceiling via RLIMIT_AS in the child's preexec (Recommended 512 MB). | RLIMIT_AS is an approximate ceiling on Linux, not a hard guarantee; if the worker exceeds it, allocation fails and the worker dies, which the parent treats as a crash. Owner: agent (M1). |
| R-05 | Cross-tenant file access (a user reads another org's document) | L | H | Auth + membership on every endpoint; RLS on every row; no direct storage URLs; negative tests AC-20–AC-23. | None known if the tests pass. Owner: agent. |
| R-06 | Disk exhaustion from repeated uploads | L | M | 10 MiB cap + rate limit; local disk is monitored by the developer in M1. | No per-org quota in M1 (D-11 covers deletion; a quota is post-M1). Owner: agent. |
| R-07 | Stale `processing` versions confuse users after a crash | M | L | Startup reset to `failed` (`STALE_JOB`) + retry (document 02 §8). | A crash during the reset itself is vanishingly unlikely and self-heals on the next boot. Owner: agent. |
| R-08 | Scope creep: M1 quietly grows clause analysis, OCR, or a queue | M | M | Explicit out-of-scope list (document 01 §1); do-not list in the checklist (document 08); every new capability needs its own approval. | Owner: Founder (approval gate), agent (discipline). |
| R-09 | Library abandonment or license change after selection | L | M | Choose maintained libraries with recent releases (document 03 verifies this); pin versions; the extraction interface is a pure function, so swapping the parser touches one module. | Owner: agent. |
| R-10 | Gold fixtures drift from the corpus (fixture text ≠ corpus text) | L | M | Fixtures are generated from the corpus text by a script, with a manifest (document 07 §3); a fixture problem is fixed in the script, never by hand-editing a fixture. | Owner: agent. |
| R-11 | Hosted assumptions leak into M1 (code written as if Supabase Storage/Auth already exist) | M | M | Local vs. hosted is distinguished in every document; the Supabase verifier stays unwired; storage goes through the backend protocol. | Owner: agent; Founder (Gate 2 stays deferred). |

## 3. What this package does not decide

- Production region, data residency, hosting provider, queue
  technology, backup/RPO/RTO for real data (PRD OQ-01, OQ-10).
- Storage provider for production (PRD OQ-02 — decided at Gate 2).
- Report format and disclaimer wording (PRD OQ-09 — M5).
- Dataset licences and embedding model (PRD OQ-06, OQ-07 — M2/M3).
- Pakistan-focused legal analysis (PRD OQ-08 — needs validated
  primary sources + qualified review; not drafted here).

These stay TBD in the baseline docs. Listing them here is not
deciding them; it is making sure nobody mistakes this package for
having decided them.

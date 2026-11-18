# PactScope — M1 Planning Package (Phase L4)

**Status:** Implemented (M1, 2026-11-18, founder-authorized 2026-11-18
20:24 PKT). The planning package below is now the record of what was
built: upload → validate → store → subprocess extract → viewer, with
migrations 005 + 006, 45/45 acceptance criteria evidenced, backend
219/219, frontend 21/21, Playwright 13/13. See the M1 completion
report. Stop at the I4 gate: do not begin M2, hosted Gate 2, or
deployment without explicit founder approval.

**What M1 is:** the first vertical slice — contract upload, secure
storage, deterministic page-aware extraction, and a page-aware document
viewer. In one sentence: a reviewer can upload a PDF or DOCX, the
system stores it privately, extracts its text page by page, and shows
the document with its pages and extraction warnings.

**What M1 is not:** clause segmentation, classification, risk
findings, the dependency graph, reports, OCR, LLM inference, or
embeddings. Those belong to M2–M5 and are planned only as far as
document 06 sketches them. Nothing in M1 produces a legal conclusion.

## How to read this package

Each document opens with a plain-English summary, then the detail.
Read them in order the first time; afterwards each document stands
alone and cross-references the others by number.

| # | Document | What it decides or specifies |
|---|---|---|
| 0 | This file (`README.md`) | Scope, reading guide, decision conventions |
| 1 | `01-architecture.md` | M1 system architecture: components, flows, state machines, interfaces |
| 2 | `02-upload-storage.md` | Secure upload workflow, validation chain, limits, storage design |
| 3 | `03-extraction.md` | Deterministic extraction pipeline, library choice, quality rules |
| 4 | `04-database-migrations.md` | How the existing tables support M1; proposed migration 005 |
| 5 | `05-ux-ui.md` | UX specifications: upload, progress, library, viewer, errors |
| 6 | `06-taxonomy-risk-rubric.md` | Preliminary clause taxonomy and risk rubric (drafts, M2–M5 only) |
| 7 | `07-test-strategy.md` | Test strategy and measurable M1 acceptance criteria |
| 8 | `08-execution-checklist.md` | Detailed, ordered M1 execution checklist |
| 9 | `09-decisions-risks.md` | Outstanding decisions (with recommendations) and risk register |

The L4 completion report is **not** in this directory. Per the
founder's reporting habit it is a separate resultant document in
`~/workspace/your_files/pactscope-l4-completion-report-2026-11-18.md`.

## Decision conventions

Every statement in this package is one of four kinds (per
`docs/RULES.md` §11). The label is written next to the statement:

- **Selected** — the founder chose it, or it is already true in the
  repository. M1 must follow it.
- **Recommended** — this package's proposal. It is *not* approved
  until the founder approves it. Every recommendation that changes a
  limit, a dependency, or a behaviour is also listed in document 09
  as an open decision.
- **Proposed** — an intended design carried over from the baseline
  docs (`ARCHITECTURE.md`, `API.md`, `DATABASE.md`, `DESIGN.md`,
  `PRD.md`) that this package confirms, refines, or corrects. It is
  not an implementation claim.
- **TBD** — unresolved. No default is silently assumed; document 09
  records who must decide it and before what.

## Grounding: what is already true

The plan is written against the repository as it stands at commit
`649f88e` (Phase L3 complete, 2026-11-18). Facts the plan relies on:

- Backend: FastAPI 0.163.1, Python 3.12.3, SQLAlchemy 2.1.9, Alembic
  1.20.1, PyJWT 2.15.1, `cryptography` 50.0.2. Ports: API 8001, web
  3001, PostgreSQL 5433. No PDF/DOCX library is installed yet.
- Database: local PostgreSQL 16 cluster, migrations 001–004 applied.
  Six tables exist: `organizations`, `organization_members`,
  `contracts`, `document_versions`, `document_pages`, `audit_events`.
  Ten RLS policies call `private.is_member()`; no policy calls
  `auth.uid()` directly. The app connects only as `pactscope_app`
  (no superuser, no `BYPASSRLS`).
- Settings already present in `backend/app/core/config.py`:
  `storage_bucket = "pactscope-documents"`,
  `max_upload_bytes = 10_485_760` (10 MiB),
  `max_document_pages = 100`. These are proposed M0 defaults; the
  pilot limits are TBD (PRD OQ-03). **Founder-approved 2026-11-18
  (D-01/D-02): keep both for M1.**
- API: `GET /contracts` and `GET /contracts/{id}` are implemented and
  tenant-scoped. The upload endpoints exist only as proposals in
  `docs/API.md` §5. `POST /contracts` (create) is not implemented
  yet; M1 needs it first.
- Frontend: Next.js 15.5.29, React 19.1.0, Tailwind 4, shadcn/ui
  (`button` only so far), sign-in and dashboard shells. No upload UI
  and no document viewer exist. No PDF viewer library is installed.
- Synthetic corpus (Phase L3): 3 organisations, 4 users, 3 contracts,
  5 versions, 19 pages of invented text, SHA-256 manifest. It is text
  only; M1 test documents must be real PDF/DOCX files built from the
  same source text (document 07).

## Standing constraints (all Selected)

- Planning only. No M1 code, migration, schema change, or new runtime
  dependency in L4.
- $0 budget. No paid service, paid API, or paid dependency.
- CPU-first. No GPU, no OCR, no local LLM inference, no embeddings
  in M1.
- Synthetic data only. No real client contracts in tests, fixtures,
  logs, or screenshots.
- Complete separation from PayableFix and CaseThread: separate repo,
  database, storage, auth config, secrets, deployment.
- Gate 2 (hosted Supabase) remains deferred under decision P0-E. The
  plan distinguishes local filesystem storage (M1) from the future
  Supabase Storage path (Gate 2) wherever the two differ.
- Alembic is the sole migration authority. One new migration
  (005) is proposed in document 04; it is a proposal, not an applied
  migration.
- Contract text is untrusted data and possible prompt injection. It
  is evidence, never instructions. M1 extracts and displays it; M1
  never feeds it to a model, a tool, or a privileged operation.
- Cautious language throughout: "potential issue", "review priority",
  "appears to". Never "illegal", "unenforceable", "compliant", or
  "safe".

## Stop condition

L4 ends when this package and the L4 completion report are delivered
and committed. **M1 implementation does not begin without the
founder's explicit approval.** If the founder approves M1, document
08 is the execution order.

# Project Memory and Decision Log

**Baseline date:** 17 November 2026  
**Purpose:** durable project decisions, lessons, assumptions, unresolved questions, and technical debt. This file must be updated as implementation evidence changes.

## 1. Decision status and conventions

Use these labels consistently:

- **Selected:** owner/team direction is explicit, but implementation may still be pending.
- **Proposed:** candidate design requiring validation or implementation.
- **TBD:** unresolved decision.
- **Verified:** supported by repository state, test output, or authoritative evidence.

Do not promote a proposed idea to a confirmed/verified fact merely because it appears in documentation.

## 2. Current baseline decisions

| Topic | Current direction | Status / notes |
|---|---|---|
| Product | Commercial Contract Analysis & Risk Intelligence System | Planning baseline |
| Product form | Web-first review workspace, not chatbot-first | Selected direction |
| Research focus | Evidence-grounded findings plus explainable clause dependency graph | Core research objective |
| Initial language | English | Selected initial scope |
| Initial contract types | NDA, commercial service, vendor/supply agreements | Proposed initial scope; validate with supervisor/reviewer |
| Backend | Python + FastAPI | Selected direction |
| Frontend | Next.js + React + TypeScript | Selected direction |
| Database | Dedicated Supabase PostgreSQL | Selected direction; project/region/plan TBD |
| Identity | Supabase Auth | Selected direction; configuration TBD |
| Vector retrieval | pgvector | Proposed; confirm extension and performance |
| File storage | Private Supabase Storage or equivalent | TBD; must be separate from PayableFix |
| Inference | CPU-first; optional local LLM | Model and resource benchmark required |
| External AI APIs | Disabled unless owner approves data flow | Guardrail |
| License | Private/proprietary | Do not publish under an open-source license without owner approval |
| PayableFix reuse | Selected UI/convention references only, after inspection | Reference was not independently inspected during preparation of source docs |
| Frontend directory | `web/` (not `frontend/` as the plan said) | Verified M0; follows the PayableFix convention |
| Local ports | API :8001, web :3001, PostgreSQL :5433 | Verified M0; :8000/:3000/:5432 are PayableFix's on this machine |
| Local auth (M0) | HS256 JWT stub, local-only, email-based dev tokens | Verified M0; issuance refused outside APP_ENV=local; hosted auth is Gate 2 |
| RLS membership check | SECURITY DEFINER `auth.is_member()` helper | Verified M0; direct policy self-reference caused infinite recursion (see §7) |
| Design tokens | DESIGN.md §3 values as specified | Verified M0; all text pairs ≥ 4.5:1 by computed WCAG check, incl. --priority-medium 5.02:1 |
| CI | GitHub Actions, advisory only | Verified M0; branch protection unavailable on GitHub Free private repos |
| Docker | Excluded entirely from M0 | Verified M0; Docker cannot run on the dev VM; local PostgreSQL cluster instead |

## 3. Reference-project boundary

PayableFix (`riphahsahiwal/payablefix`) is a reference for selected conventions only, based on owner-provided direction in the source documentation. Potentially reusable items include the calm finance palette, document-viewer layout, status-badge patterns, and FastAPI folder-structure approach.

The actual repository/design assets must be inspected before exact tokens or APIs are copied. Never reuse PayableFix database, invoice data, storage buckets, authentication configuration, secrets, deployment, or customer records. The contract-analysis project must have its own repository and infrastructure.

## 4. Research and benchmark memory

Candidate public datasets mentioned in the source documents include CUAD, ContractNLI, and ACORD. Their licensing, access requirements, permitted use, redistribution rights, jurisdictional coverage, and annotation schema compatibility have not been verified here. Keep a provenance record for every dataset before use.

Suggested evaluation ladder:

- E1: deterministic rule / keyword baseline.
- E2: TF-IDF with Logistic Regression or Linear SVM where applicable.
- E3: semantic embedding retrieval.
- E4: hybrid lexical + semantic retrieval with risk reasoning.
- E5: hybrid analysis with clause dependency graph and evidence verification.

The graph contribution must be measured with ablations. Do not assume more components automatically improve recall, precision, trust, or usefulness.

## 5. Lessons and guardrails

- Reliable page-level extraction and source mapping must precede ambitious risk reasoning.
- Contract text is untrusted data and may contain prompt injection. Keep it out of system instructions and do not give the model tools or authority to execute actions.
- Keep model outputs immutable per analysis run; store reviewer decisions separately.
- A quote existing in the source is not enough: evaluate whether it actually supports the generated claim.
- Model confidence is not automatically a calibrated probability.
- No findings without evidence should appear as verified findings in the final report.
- The hosted Supabase architecture means “local inference” does not guarantee that uploaded documents remain on the user's machine.
- Avoid premature multi-agent orchestration; use ordinary services/workers until the pipeline is stable and measured.
- Keep training/validation/test splits at contract level to prevent leakage between clauses from the same contract.

## 6. Known assumptions and unresolved questions

- Supabase project region, plan, and production data location: TBD.
- Final private object storage provider: TBD.
- Whether MVP requires organization collaboration or may start as a single-user workspace: TBD.
- Retention, deletion, legal hold, and backup policies: TBD.
- Maximum upload bytes, page count, job concurrency, and timeout: TBD.
- Initial legal taxonomy, risk categories, severity scale, and reviewer validation process: TBD.
- Dataset access and licenses: TBD.
- Embedding model and vector dimension: TBD.
- Optional local LLM model, quantization, and CPU performance: TBD.
- Background worker/queue and hosting topology: TBD.
- Figma link and exact PayableFix token/component references: TBD.
- Approved privacy/security reviewer and incident contact: TBD.

## 7. Failed approaches

### 2026-11-17 — RLS policy infinite recursion (M0)

- **Attempted:** migration 001 RLS policies that checked membership with
  an `EXISTS (SELECT 1 FROM organization_members ...)` subquery,
  including a policy ON `organization_members` itself.
- **Observed failure:** every RLS-protected query failed with
  `psycopg.errors.InvalidObjectDefinition: infinite recursion detected
  in policy for relation "organization_members"`; 11 of 22 backend
  tests failed.
- **Evidence:** pytest run 2026-11-17 (11 failed, 11 passed); the
  failure is PostgreSQL rejecting a policy that queries its own table.
- **Replacement:** migration 002 — a `SECURITY DEFINER`
  `auth.is_member(org_id)` helper (schema-qualified, empty
  `search_path`) that reads `organization_members` bypassing RLS, with
  all policies calling it. Migration 001 was NOT edited. After 002:
  22/22 backend tests pass; downgrade 002→001 and upgrade 001→002
  verified on the test DB.

### 2026-11-17 — VM replacement removed PostgreSQL binaries (M0)

- **Attempted:** use the PostgreSQL 16 install that existed before M0.
- **Observed failure:** after a VM replacement, the PostgreSQL 16
  binaries and the `postgres` OS user were gone; no postgres process
  was running. The PayableFix data directory survived (home persists)
  and was found cleanly shut down; it was not started (outside M0).
- **Evidence:** `pg_controldata` on the PayableFix data directory
  (state "shut down", system identifier 7708091244274815861);
  `apt-get install postgresql-16 postgresql-16-pgvector` exit 0.
- **Replacement:** reinstalled PostgreSQL 16.15 + pgvector 0.6.0 via
  apt, created the separate PactScope cluster on port 5433. Recovery
  path documented in SETUP.md §0.5.

### 2026-11-17 — seed script scheme + missing slug (M0)

- **Attempted:** `scripts/seed.py` connecting with the SQLAlchemy
  `postgresql+psycopg://` URL and inserting an organisation without a
  slug.
- **Observed failure:** psycopg rejected the `+psycopg` scheme, then
  `NOT NULL violation` on `organizations.slug`.
- **Replacement:** strip `+psycopg` for psycopg connections; insert
  the slug (`synthetic-review-org`). Seed verified idempotent over
  three runs (counts stay 1 org / 1 member / 1 contract).

## 8. Technical debt register

| Item | Impact | Owner | Status |
|---|---|---|---|
| No verified repository scaffold or package lockfiles | Commands and versions are provisional | TBD | **Closed 2026-11-17 (M0)** — repo, lockfiles, pinned versions verified |
| No end-to-end prototype or benchmark evidence | Feasibility and performance unverified | TBD | **Partial 2026-11-17 (M0)** — sign-in → dashboard slice verified live; no analysis benchmark yet |
| No agreed storage provider/region/retention policy | Blocks real confidential contract uploads | TBD | Open |
| No approved gold dataset/taxonomy | Blocks credible model evaluation | TBD | Open |
| No selected worker/queue | Long-running analysis reliability unresolved | TBD | Open |
| No verified UI reference tokens/Figma file | UI implementation should not claim exact reference fidelity | TBD | Open |
| No end-to-end prototype or benchmark evidence | Feasibility and performance unverified | TBD | Open |

## 9. Change log

| Date | Change | Evidence / source |
|---|---|---|
| 2026-11-17 | Consolidated two documentation packages; selected Set B's cautious status/security framing and merged Set A's additional technical detail | `docs/MERGE_NOTES.md` |
| 2026-11-17 | M0 Gate 1 complete: repo, backend + frontend scaffold, local PG 16 cluster, Alembic 001+002, local JWT stub, RLS tested, CI green, synthetic seed, docs, Playwright 4/4 | `~/workspace/your_files/pactscope-m0-completion-report-2026-11-17.md`; HEAD `fb1e446`; CI run 44015828234 success |

Add new dated entries for architecture decisions, failed experiments, dependency changes, model selections, security exceptions, and lessons learned.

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
| RLS membership check | SECURITY DEFINER `private.is_member()` helper (migration 004; was `auth.is_member` in M0) | Verified M0 and L1; direct policy self-reference caused infinite recursion (see §7); ten policies re-pointed in 004, verified via `pg_policy` |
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
- Maximum upload bytes, page count, job concurrency, and timeout: DECIDED in M1 (2026-11-18, founder-approved via D-01–D-03): 10 MiB file size, 100 PDF pages, 60 s extraction budget, max 2 concurrent uploads/extractions, 10 uploads/hour/user — see `docs/API.md` §13. Retention period remains TBD.
- Initial legal taxonomy, risk categories, severity scale, and reviewer validation process: taxonomy v0.2 + 11 risk categories + severity rubric v0.1 exist as PROVISIONAL artefacts (M2-A / M3-A); qualified reviewer validation is still TBD — D-10 OPEN, no reviewer appointed, nothing described as legally validated.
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

### 2026-11-17 — local credential rotation + security review (post-M0, founder-ordered)

- **Cause:** during M0 seed debugging, the local superuser DB password
  appeared once in subagent tool output (never in any file or commit;
  secret scan found 0 occurrences in git history or working tree).
- **Action:** rotated both local credentials — cluster superuser
  (`postgres`) and application role (`pactscope_app`) — with
  `scripts/rotate-credentials.py` (no-print by design; roles updated
  first, new logins verified, old logins verified rejected, `.env`
  replaced atomically, rollback on failure). `.env` remains the only
  credential store (mode 0600, gitignored).
- **Hardening in the same pass:** `scripts/db-start.sh` now applies
  passwords from a 0600 temp SQL file in the cluster socket directory,
  never on a `psql -c` command line (previously visible in process
  listings). Migration 003 restricts `EXECUTE` on the SECURITY DEFINER
  `auth.is_member(uuid)` to `pactscope_app` (was PUBLIC by default);
  `auth.uid()` deliberately left unrestricted (invoker-rights, returns
  only the caller's own setting). New regression tests in
  `backend/tests/integration/test_security_hardening.py` (3 tests).
- **Verification after rotation:** backend 25/25, frontend 5/5,
  Playwright 4/4, migration 001→003 upgrade/downgrade/upgrade on a
  clean scratch DB, live API `/health` ok and unauthenticated
  `/contracts` 401. PayableFix and CaseThread untouched (git status
  and running processes verified unchanged).
- **Findings documented in `docs/SECURITY.md`:** least-privilege role
  table; `is_member` review (owner postgres, STABLE, empty search_path,
  no dynamic SQL, boolean-only oracle); `app.current_user_id` trust
  boundary (server-side only, transaction-local, fail-closed NULL;
  hosted Gate 2 must use Supabase `auth.uid()` instead); known M0
  limitation — `CurrentUser.organization_ids` is always empty because
  the membership load runs before the tenant context is set (no
  security impact in M0; RLS + repository join enforce authorisation).
  **Closed in Phase L2 (2026-11-18):** context is now set before the
  membership query; five regression tests, principal test shown failing
  before the fix and passing after it.
- **Failures during the rotation (both recovered, nothing bypassed):**
  the first rotation attempt failed because PostgreSQL rejects bound
  parameters in `ALTER ROLE ... PASSWORD` (fixed with
  `psycopg.sql.Literal`); the fixed `db-start.sh` first failed because
  the temp SQL file sat in root-owned `tmp/` where the `postgres` OS
  user could not read it (moved to the postgres-owned socket
  directory). In both cases `.env` and the working credentials were
  left untouched by the script's fail-safes.

## 8. Technical debt register

| Item | Impact | Owner | Status |
|---|---|---|---|
| No verified repository scaffold or package lockfiles | Commands and versions are provisional | TBD | **Closed 2026-11-17 (M0)** — repo, lockfiles, pinned versions verified |
| No end-to-end prototype or benchmark evidence | Feasibility and performance unverified | TBD | **Partial 2026-11-17 (M0)** — sign-in → dashboard slice verified live; no analysis benchmark yet |
| No agreed storage provider/region/retention policy | Blocks real confidential contract uploads | TBD | Open |
| No approved gold dataset/taxonomy | Blocks credible model evaluation | TBD | Open |
| No selected worker/queue | Long-running analysis reliability unresolved | TBD | Open |
| No verified UI reference tokens/Figma file | UI implementation should not claim exact reference fidelity | TBD | Open |
| `CurrentUser.organization_ids` always empty in M0 (membership load runs before tenant context is set) | Per-organisation endpoint guard unused; authorisation rests on RLS + repository join | TBD | **Closed in Phase L2 (2026-11-18):** context set before the membership query; 5 regression tests, principal test shown failing before and passing after the fix |

## 9. Change log

| Date | Change | Evidence / source |
|---|---|---|
| 2026-11-17 | Consolidated two documentation packages; selected Set B's cautious status/security framing and merged Set A's additional technical detail | `docs/MERGE_NOTES.md` |
| 2026-11-17 | M0 Gate 1 complete: repo, backend + frontend scaffold, local PG 16 cluster, Alembic 001+002, local JWT stub, RLS tested, CI green, synthetic seed, docs, Playwright 4/4 | `~/workspace/your_files/pactscope-m0-completion-report-2026-11-17.md`; HEAD `fb1e446`; CI run 44015828234 success |
| 2026-11-17 | Post-M0 security cleanup (founder-ordered, M0 accepted): local DB credentials rotated (`postgres` + `pactscope_app`), `db-start.sh` password handling hardened, migration 003 restricts `auth.is_member` EXECUTE to the app role, `docs/SECURITY.md` added with the `app.current_user_id` trust boundary | `~/workspace/your_files/pactscope-security-cleanup-report-2026-11-17.md`; backend 25/25, frontend 5/5, Playwright 4/4 after rotation; Gate 2 and M1 still not authorised |
| 2026-11-17 | Phase L1 complete (founder-authorised; roadmap L1–L5 approved, L1 only): migration 004 moves the RLS membership helper to `private` (`private.is_member`, `private.current_user_id`; safe order create → re-point ten policies → verify via `pg_policy` → only then drop `auth.is_member`); migrations 001–003 carry fail-closed Supabase-managed guards (001 stub-block amendment is a founder-approved exception to "never edit an applied migration"; 002 whole upgrade and 003 statements skipped on managed DBs; all downgrades refuse there); RLS execution context corrected (policies run as the querying user; SECURITY DEFINER is the mechanism); compatibility tests C1/C2/C3 + 3 guard fail-closed cases + ten-policy comparison (8 new tests); hardening test re-pointed to `private.is_member` | `~/workspace/your_files/pactscope-l1-completion-report-2026-11-17.md`; backend 33/33, frontend 5/5, Playwright 4/4; CI migration check (upgrade/downgrade/upgrade) verified locally on a clean DB; Gate 2 deferred (P0-E), M1 and L2–L4 not authorised |
| 2026-11-18 | Phase L2 complete (founder-authorised, L2 only): `organization_ids` fix (context set before the membership query via shared `_load_current_user`; 5 regression tests, principal test shown failing before the fix and passing after); Supabase-compatible ES256 JWT verifier (`app/auth/supabase.py`, fixed issuer/JWKS URL from settings, 10-min JWKS cache + one rotation refetch, no HS256 fallback, no secrets in logs) tested against a real local mock JWKS endpoint (26-test matrix) — NOT wired into any route; negative identity battery (17 tests: forged/tampered/expired, cross-tenant 404s, context-leakage prevention); test-harness fix — the migration fixture had left `DATABASE_URL` on the superuser URL so the API suite ran the app as `postgres` (RLS bypassed); fixture now restores the app-role URL; new dependency `cryptography==50.0.2` (ES256 support; free, BSD/Apache) pinned in `requirements.lock` + `pyproject.toml` | `~/workspace/your_files/pactscope-l2-completion-report-2026-11-18.md`; backend 81/81, frontend 5/5, Playwright 4/4; Gate 2 deferred (P0-E), M1 and L3–L4 not authorised |
| 2026-11-18 | Phase L4 complete (founder-authorised, planning only): M1 planning package in `docs/m1/` (README + 9 docs: architecture, upload/storage, extraction with verified library comparison, DB + migration 005 proposal, UX/UI specs, taxonomy/risk-rubric drafts for M2–M5, test strategy with 43 acceptance criteria, M1 execution checklist, 13 open decisions + 11 risks); pypdf 7.1.0 (BSD) + python-docx 1.2.0 (MIT) recommended, PyMuPDF excluded (AGPL), react-pdf 11.1.0 (fallback 10.5.0) recommended, ClamAV deferred; DOCX page-model correction (flowed format, single page row, no invented page breaks); migration 005 proposed only, not applied; no code, migration, schema change, or new dependency | `~/workspace/your_files/pactscope-l4-completion-report-2026-11-18.md`; docs-only commit; Gate 2 deferred (P0-E), M1 not authorised |
| 2026-11-18 | A2 validation submitted (founder-authorised M1 initial preparation, up to A2 only): pypdf 7.1.0 + python-docx 1.2.0 + python-magic 0.4.27 validated on 15 synthetic fixtures in a scratch venv (pip-audit clean, all licences permissive); react-pdf 11.1.0 validated in a scratch Next.js 15.5.29/React 19.1.0 app (build exit 0, Playwright 2/2, worker local); backend suite fresh 95/95; migration 005 design preserves RLS (005 NOT applied). Two founder decisions needed: ZIP ratio bound 10x → 100x (every legitimate DOCX measures ~22x); 60 s budget not forcibly enforceable in-process (cooperative between pages only, single page measured 9.8 s) — subprocess or accept the limitation. Unresolved: `npm audit` could not run on this VM (registry proxy denies the audit endpoint) — no JS vulnerability data. No code, migration, schema change, or new dependency; repo clean at 506c586 | `~/workspace/your_files/pactscope-a2-validation-report-2026-11-18.md`; A2 awaiting founder approval; stop at A2 — do not continue M1 past A2 |
| 2026-11-18 | A2 formally accepted; M1 Step A3 authorized only (founder, 2026-11-18): D-01–D-09 and D-11–D-13 approved, D-10 deferred; ZIP ratio bound corrected to 100× (other ZIP limits unchanged, enforced on actual decompressed bytes); extraction in a separate subprocess (parent-enforced 60 s deadline, SIGTERM then SIGKILL, concurrency 2 workers, no DB credentials in workers); react-pdf 11.1.0 preferred conditionally on a successful `npm audit`. A3 validation submitted: JS audit ran in GitHub Actions (VM proxy denies the audit endpoint) against the exact minimal-diff lockfile — 19 vulnerabilities (2 moderate, 15 high, 2 critical), all in pre-existing packages (vitest/tinypool/picomatch dev tooling; next's nested postcss 8.4.31), zero from react-pdf/pdfjs-dist; fixes are breaking majors only (vitest 5.1.0, next 16.4.6) — findings submitted for founder review, dependency pins HELD pending his ruling. Design docs updated for the approved decisions (100× ratio, subprocess design, AC-44/AC-45 worker crash/cleanup, 45 acceptance criteria). Python pins validated in scratch (fresh venv from proposed lockfile, backend 95/95, ruff/mypy clean) but NOT committed. No code, migration, schema change, or new dependency in the repo; migration 005 NOT applied. Stop at A3. | `~/workspace/your_files/pactscope-a3-verification-report-2026-11-18.md`; audit runs 44253542317 (first tree) and 44253924241 (exact lockfile); audit branch deleted after capture; artifact upload unavailable (account Actions artifact storage quota hit — audit record is the workflow log) | **A3 COMPLETED 2026-11-18 ~17:15 PKT (founder conditional acceptance, same day):** production-only audit (CI run 44298459881) — 2 findings only (postcss high + next moderate); narrow PostCSS override `{ next: { postcss: "8.5.33" } }` ADOPTED (lockfile diff: exactly one entry removed; CI audit of override tree run 44300199071 — full 17 findings, production-only 0; no `npm audit fix --force`, no re-resolution); dependencies PINNED in the repo (Python pypdf 7.1.0, python-docx 1.2.0, python-magic 0.4.27, reportlab 5.1.0 dev-only; JS react-pdf 11.1.0 + pdfjs-dist 6.5.438 + override); 17 dev-only findings documented as conditionally accepted in `docs/SECURITY.md` §8 with a mitigation register (tree NOT described as vulnerability-free); CI least-privilege (`permissions: contents: read`); final validation against pinned files — backend 95/95, ruff/mypy clean, pip-audit clean, frontend typecheck/lint/vitest 5/5/build 0, Playwright 4/4, A2 React-PDF browser tests re-run 2/2 (first attempt failed on a port-3000 conflict with PayableFix's server — left running, tests re-run on 3002 with a temporary config; test file reverted afterwards). No code, migration, or M1 implementation; migration 005 NOT applied. **Stop at A3; awaiting founder authorization for remaining M1 steps.** |

| 2026-11-18 | M1 implementation complete (founder-authorized 2026-11-18 20:24 PKT; stop at I4): Authenticate → Upload PDF/DOCX → Validate → Store Privately → Extract Text → Display Document → Navigate Source Pages, local-only, synthetic-only. Migrations 005 (extraction_metadata + CHECKs, seed remap) and 006 (four RLS write policies) verified on seeded scratch DBs first, then applied to dev/test. New dependency python-multipart 0.0.34 (Apache-2.0, pip-audit clean; 0.0.20 carries PYSEC-2026-3036/3039/3040) — required by FastAPI for multipart uploads; RULES.md §3 review recorded. Three latent bugs found by the M1 tests and fixed in the same change: (1) ORM flushes failed with NoReferencedTableError because no `auth.users` table exists in the SQLAlchemy metadata — added a metadata-only mirror in `app/models/tables.py` (never created by the ORM); (2) the M0 RLS set had SELECT-only on versions/pages, so every M1 write matched zero rows — migration 006 adds the four write policies; (3) the transaction-local tenant setting does not survive a commit, so `run_extraction` (and `create_contract`'s refresh) lost RLS context mid-flow — re-set after each commit. Also fixed: `_run_worker` now fails a version cleanly with STORAGE_READ_FAILED instead of leaving it `processing` when the stored bytes are gone. ContractOut now returns counterparty_name/governing_law; new read-only `GET /contracts/{id}/audit-events` endpoint for the detail Activity section. Fixtures: `scripts/generate-m1-fixtures.py` (18 fixtures, 17 byte-deterministic; encrypted.pdf is the documented exception — pypdf encryption uses OS randomness) + `scripts/bench-extraction.py`. Viewer: react-pdf 11.1.0 in a client wrapper (`suspense={false}`, local worker), DOCX flowing-text view, window-level arrow-key navigation (a div handler never fires when focus is on body), responsive fixes found by the viewport tests (header wrap, PDF canvas overflow-x, grid fr columns). Vitest config now sets `globals: true` (testing-library auto-cleanup needs a global afterEach). E2E rate-limit lesson: the suite rotates through 3 corpus users (10 uploads/hour/user); repeated runs burned the reviewer's quota mid-run. 45/45 acceptance criteria evidenced; backend 219/219, ruff/mypy clean, frontend typecheck/lint/vitest 21/21, production build passes, Playwright 13/13. | `~/workspace/your_files/pactscope-m1-completion-report-2026-11-18.md`; M1 commit `07fbedb`, CI-lint fixup `20e6115`, CI run 44364994049 success (the M1 commit's own run 44364400983 failed on lint only: bare eslint linted the vendored PDF worker + ruff format --check covers migrations/) |

| 2026-11-18 | M2-A complete (founder-authorized 2026-11-18 23:37 PKT; M1 formally accepted the same message, subject to its outstanding items; stop at the M2-A gate): §1 M1 gaps closed first — 25/50/100-page deterministic clause-rich fixtures + repeated benchmarks (AC-37 Pass: 21–100 pp p95 16.437 s, ≤20 pp p95 4.589 s, peak RSS ≤38.2 MB, 50 runs 0 failures; benchmark ran on a heavily contended VM, so walls are conservative); server-observed mid-upload disconnect test (AC-29 Pass: truncated body vs live server, FastAPI 400, no version/file/audit residue); AC-43 docs corrected (CI does NOT disable the network). §2 deterministic clause baseline: `backend/app/services/segmentation.py` (`m2a-rules-2`, stdlib only, no new dependency), version-level `"\n"`-joined offset system with exact span reconstruction, migration 007 (`clauses` table; 17 RLS policies; `classification_confidence` is a TEXT label high/medium/low, NOT the REAL column the DATABASE.md §4 proposal sketched), clause API (`POST /documents/{id}/segment`, `GET /documents/{id}/clauses`, `GET /clauses/{id}`), audit event `clauses.segmented`. §3 provisional taxonomy v0.2 + annotation framework (`docs/m2/02`); `other` kept as the only catch-all, uncertainty via low confidence; D-10 qualified reviewer still OPEN — taxonomy never described as legally validated. §4 evaluation dataset `m2a-eval-1` (8 contracts, 115 clauses, contract-level DEV 57 / TEST 58; builder never imports segmentation code; thresholds set before the final run); held-out TEST: segmentation exact F1 1.000 (58/58), classification accuracy 0.983 (57/58), macro-F1 0.946, abstention 1.7%; one error (renewal→term). DEV gate failed honestly on v1 (exact F1 0.355) and passed on v2 — rules were fixed, thresholds/dataset untouched. Caveat: DEV and TEST share one synthetic generator, so the headline measures same-generator generalization, not real-world drafting. No frontend changes; no TF-IDF (proposal only), M3, embeddings, LLM, deployment, or hosted resources. | `~/workspace/your_files/pactscope-m2a-completion-report-2026-11-19.md`; M2-A commit `e84a360`, CI run 44392723742 success; docs package `docs/m2/` (README + 01–04) |

| 2026-11-19 | M2-B complete (founder-authorized 2026-11-19 02:35 PKT; stop at the M2-B gate): §1 independent evaluation — separately authored corpus `m2b-eval-1` (7 contracts, 115 clauses, all 21 labels; `scripts/generate-m2b-eval-dataset.py`), frozen `m2a-rules-2` run once: segmentation exact F1 0.835 (P 0.945 / R 0.748), classification accuracy 0.907 (78/86), macro-F1 0.929, abstention 1.1% (1/91); all four M2-A reference bars pass; drop concentrated in lettered sections (consult 0/18) and title-case unnumbered headings (8 clauses); 71/71 exact on the four handled schemes. §2–§3 TF-IDF baseline `m2a-tfidf-1` (scikit-learn 1.9.1, BSD-3-Clause, RULES.md §3 review in `docs/m2/07`, pip-audit clean; TF-IDF word n-grams (1,2) + multinomial LogisticRegression C=2.0, class_weight balanced, seed 42; trained on the 57 DEV clauses only; `assignment`/`renewal` zero training support, cannot be predicted; persisted `model.joblib` is inspection-only, the gate retrains every run): TEST accuracy 0.914 / macro-F1 0.837, `m2b-eval-1` 0.895 / 0.841 vs rules 0.983 / 0.946 and 0.907 / 0.929; TF-IDF fixes all 8 rules errors on `m2b-eval-1` but makes 9 of its own; abstains 100% under the §5.4 rule (max confidence 0.477 / 0.444), 10.3% / 48.4% under its own 0.15 threshold. Verdict **INCONCLUSIVE** (pre-written rule, `docs/m2/06` §2.2) — rules classifier retained, activation not proposed, production API stays `m2a-rules-2`. §4 parent-clause invariant enforced at the service layer (`clause_service.validate_parent_links`; NO migration 008 — single write path, trigger deferred until a second write path exists; `docs/m2/01` §13 + `docs/DATABASE.md`); page text byte-identical through segmentation; M2-A abstention denominator corrected 1/57 → 1/58 (`docs/m2/03` §12.6; rate 1.7% unchanged). §5 expert-review package `docs/m2/05` (findings F-01–F-11 as open questions, blank review record + sign-off); D-10 still OPEN, taxonomy stays v0.2 provisional. Regression evidence: backend 305/305 (0 skipped with both gate variables set), ruff + mypy clean, pip-audit clean, frontend typecheck/lint clean, Vitest 21/21, production build passes, Playwright **13/13** (final run, warm servers, quota window open; cold-start failures + upload-quota 429 in the first gate runs were diagnosed as environment, not regressions — see the M2-B report). No M3, embeddings, LLM, graphs, legal conclusions, report generation, deployment, or hosted resources. | `~/workspace/your_files/pactscope-m2b-completion-report-2026-11-19.md`; M2-B commit `2ae591c`, CI run 44423069954 success |
| 2026-11-19 | M2-C complete (founder-authorized 2026-11-19 13:55 PKT; stop at the M2-C gate): §1 evaluation controls — `m2a-rules-2` freeze re-verified unchanged (SHA-256 `8175e735…26d24`) before any rule change; third corpus `m2c-eval-1` (8 contracts, 118 clauses, all 21 labels; Australian parties, AUD, 2028 dates, NSW law; DEV 60 / TEST 58 at contract level; `scripts/generate-m2c-eval-dataset.py`); frozen baseline run once (`m2a-rules-2` TEST exact F1 0.706, completeness 0.517; DEV F1 0.660 — DEV diagnostic, thresholds apply to the held-out TEST split per `docs/m2/03` §6); `m2b-eval-1` relabelled previously examined once used for development. §2 hardening — `m2c-rules-1` (stdlib only; lettered headings, title-case unnumbered headings, section-body clauses, nested parents; frozen path kept runnable via version parameter, service passes active explicitly; new hash `c8d9b4eb…3717`): untouched TEST exact F1 1.000 (58/58), accuracy 0.931, macro-F1 0.936, completeness 0.931 (54/58), all bars pass with margin; zero missed/extra segments on every dataset/split; `m2b-eval-1` 0.835 → 1.000; `m2a-eval-1` TEST unchanged (same renewal→term error); one newly visible wrong label (sponsorship c12 other→force_majeure) and one worsened per-class metric (force_majeure precision 1.00 → 0.67) documented; three TEST wrong labels persist. §4 viewer — read-only clause panel (`web/src/components/clause-panel.tsx`, exact-span `<mark>` in extracted text, clause→source-page navigation, DOCX without invented pages, keyboard + responsive, both warning lines; existing clause APIs only; no PDF text-layer highlight claimed). §5 integrity — parent-invariant tests 7 → 17 (nested chains, cycles, cross-version/contract/tenant, re-segmentation, page-text immutability); service-layer validation re-examined, held sufficient, NO migration 008; residual direct-write limitation documented with empirically verified audit queries (`docs/m2/01` §13, `docs/DATABASE.md`, `docs/SECURITY.md`). Integration fix: `POST /segment` now returns the active version — the route had returned the frozen constant while rows carried the active one; two stale test assertions updated. §6 TF-IDF not activated/retrained; D-10 still OPEN, no taxonomy finding, taxonomy v0.2 provisional. Regression: backend 337/337 (0 skipped, all three gate vars), ruff + mypy clean, pip-audit clean, frontend typecheck/lint clean, Vitest 36/36, build passes, Playwright 18/18 (13 + 5 new panel tests, first run). No M3, embeddings, LLM, graphs, legal conclusions, report generation, deployment, or hosted resources. | `~/workspace/your_files/pactscope-m2c-completion-report-2026-11-19.md`; M2-C commit `de0fd4a`, CI run 44498581721 success; docs follow-up commit (this row) records the hash + CI run |

| 2026-11-19 | M3-A complete (founder-authorized 2026-11-19 19:48 PKT; stop after M3-A): §1 fourth independent corpus `m2d-eval-1` (8 contracts, 118 clauses, Canadian parties/CAD/2028/Ontario, plain-language "will" voice; `scripts/generate-m2d-eval-dataset.py`); frozen `m2c-rules-1` run once (segmentation.py SHA-256 `c8d9b4eb…3717` unchanged start/end; HEAD `4131c57`): untouched TEST exact F1 0.966 (56/58), accuracy 0.839, macro-F1 0.739, abstention 8.6%, completeness 0.810; all four carryover bars pass on DEV and TEST; new finding — all 5 segmentation misses share one date-at-line-start mechanism, recorded not fixed (no rule changes in M3-A); classification weakest on `data_protection`/`force_majeure`/`indemnity` (recall 0.00, n=1) and `payment` (0.82); `m2c-eval-1` TEST now Previously examined, `m2d-eval-1` TEST Untouched. §2 migration 008 (composite same-version FK + self-parent CHECK + deferred acyclic trigger `trg_clauses_parent_acyclic`, invoker-rights not SECURITY DEFINER; prototype battery 16/16, pre-check 7/7, policies 17→17 byte-identical, upgrade/downgrade/upgrade; M2-C residual pins inverted; superuser still unbound). §3 deterministic evidence verifier (`app/services/evidence.py`, `evidence-verifier-1`, 8 statuses, fail-closed, SHA-256 computed not stored, label independence structural; 44 tests). §4 re-segmentation lifecycle (delete-and-reinsert kept; STALE semantics; `clauses.segmented` enriched with `previous_clause_count`/`previous_classifier_version`/`resegmentation` — coordinator-accepted proposal; stable IDs/snapshots are founder proposals). §5 deterministic retrieval (`GET /documents/{id}/clauses/search`, exact-phrase > all-terms > any-term, ordinal tie-break; 41 queries `m3-retrieval-1`: Recall@5 1.0000, Recall@10 1.0000, MRR 0.9878, nDCG@10 0.9897; 26 tests). §6 viewer Segment clauses action (confirm-before-replace, double-submit guard, plain-language errors; Vitest 11/11, Playwright 6/6; panel stays read-only). §7 M3-B design (`docs/m3/07`, planning only; 11 categories, `m3b-rules-1` proposed, verify-before-persist gate, FP methodology with acceptance bar PROPOSED for the founder; F/C reconciliation in §4.6.1). Regression: backend 415/415 (0 skipped, all four gate vars), ruff/mypy clean, pip-audit clean, frontend typecheck/lint clean, Vitest 47/47, build passes, Playwright 24/24. No new dependency; no TF-IDF activation/retraining; D-10 still OPEN; Gate 2 deferred (P0-E). | `~/workspace/your_files/pactscope-m3a-completion-report-2026-11-19.md`; M3-A commit `4e5d7e4`, CI run 44568944259 success; docs package `docs/m3/` (README + 01–08) |
| 2026-11-20 | **M3-B IMPLEMENTED but NOT COMPLETE (founder-authorized 2026-11-20 03:31 PKT; TEST gate evaluated once 2026-11-20, verified by coordinator re-run with identical numbers):** `m3b-rules-1` (`backend/app/services/risk_rules.py`, 32 active + 2 dormant rules — `governing_law-01` + `missing_provision` dormant; 66 unit tests); dataset `m3b-eval-1` (12 contracts, 265 clauses, 173 gold annotations, 165 hard negatives, Singapore voice, manifest SHA-256 `980e622e…f95d8f5d`); migration 009 (5 risk tables, 17 → 34 RLS policies, narrow UPDATE policies, upgrade/downgrade/upgrade scratch-verified, dev + test at 009); verify-before-persist gate (`app/services/analysis.py`, per-candidate own transaction, critical ≥2 distinct spans, rejection outcome + audit in own transaction, idempotency incl. clause-set hash); analysis APIs (synchronous 200 — recorded 202→200 deviation; 5 endpoints, no decisions endpoint); re-segmentation invalidation in the same transaction (founder override of the design's byte-identical exception — every re-segmentation stales all `proposed` findings); version-row lock protocol changed during implementation (`FOR UPDATE` self-deadlocked deterministically against FK checks — analysis now takes `FOR SHARE` + `pg_advisory_xact_lock`, segmentation `FOR UPDATE`); minimal viewer candidates surface (provisional wording, draft disclaimer, forbidden-phrase Vitest sweep, diagnostics; no approve/reject/export/graph); evaluation `docs/m3/09`–`14`. **Gate verdict BARS NOT MET:** TEST end-to-end precision 0.899 PASS, recall **0.590 FAIL** (bar ≥0.60, one annotation short of 63/105), overall FDP 0.101 PASS, `payment_terms` FDP **0.333 FAIL** (bar ≤0.30, one FP over), rejection 0.000 PASS, all three safety invariants 0 PASS. Gold-level recall 0.781 clears the bar — the gap is end-to-end: 17 of 20 lost gold TPs are the heading-strip interaction (segmenter stores up to 200 chars of body as the clause heading; the engine strips it, deleting trigger phrases; hits PDF too), plus SGD invisible to the amount parser, "days'" possessive breaking notice regexes, LP-01 deadline narrowness, CoC-02 design-vs-gold scope question (D-10). Failure mode is silence, not hallucination. Regression at the gate: backend 554/554 (0 failed, 6 pre-existing skips), Vitest 63/63, lint/typecheck/build/mypy/pip-audit clean, Playwright full suite 28 passed / 3 failed (all proven upload-quota 429s; clean re-run scheduled after the rolling-hour quota reset). Work preserved on local branch `work/m3b-incomplete`, NOT pushed to `main`; HEAD `main` remains `0f23572`. **Founder decision owed:** authorize a fix round (rule/segmenter version bump + re-gate on a FRESH evaluation — TEST must not be re-used to tune against) or rule otherwise; thresholds must not be moved by the agent. D-10 still OPEN; Gate 2 deferred (P0-E). | `~/workspace/your_files/pactscope-m3b-completion-report-2026-11-20.md` (verdict NOT COMPLETE); evaluation `docs/m3/14-m3b-evaluation.md`; branch `work/m3b-incomplete` (local only, unpushed) |
| 2026-11-20 | **M3-B-R1 fix round AUTHORIZED 2026-11-20 13:48 PKT (supersedes the original M3-B authorization; do NOT repeat the original evaluation or restart from scratch) and built 2026-11-20 — verdict NOT COMPLETE:** branch `work/m3b-r1` from `work/m3b-incomplete` at `62b34fb` (original branch preserved untouched at `6b38658`), HEAD `1514ab5`, pushed; draft PR #1 (DO NOT MERGE), CI run 44739033067 success (backend + frontend jobs pass). Fresh corpus `m3b-r1-eval-1` (12 contracts, 335 clauses, 198 gold annotations, 172 hard negatives; NZ voice/NZD/2029; manifest SHA-256 `74b44113…e17e17c`; DEV/TEST split by contract; `docs/m3/15`). Heading-strip interface fix (`backend/app/services/risk_text.py`, title-only strip; `m3b-rules-1` → `m3b-rules-2`; `docs/m3/16`) + pattern-gap fixes (currency incl. SGD, "days'", LP-01 hours/within-less, month-end timing, levy/non-renewal vocab, LC-04 triple, TR/CoC/IS/IP; `docs/m3/17`); CoC-02 provisional interpretation preserved, disputed cases in `docs/m3/11` §14; no gold labels changed; D-10 stays deferred. **Fresh TEST gate evaluated once + verification re-run with zero code changes (identical numbers):** gold precision 0.965 / recall 0.908 / FDP 0.035 (all bars pass); end-to-end precision 0.870 / recall 0.783 / FDP 0.130 / rejection 0.000 (overall bars pass) BUT per-category FDP **termination_rights 0.467 FAIL** and **payment_terms 0.375 FAIL** (bar ≤0.30); all three safety invariants 0. Attribution: 10/14 end-to-end FPs upstream (6× force-majeure→termination mislabels feeding TR-02; delivery/termination→payment feeding PT-01/PT-04) + 3× PT-04 rule-error pairs + 1× LP-01; 19/26 FNs upstream (8× renewal→term killing auto_renewal, R 0.273 e2e vs 1.000 gold). Held-out IP gap: gold IP recall 0.250 (3/12) vs DEV perfect. E2E gold-NDA count 12 → 11 (removed candidate was a CS-03 false positive created by the heading defect; proven by running both rule versions over the same segmented rows). Regression on final commit: backend full suite + frontend typecheck/lint/Vitest 63/63/build + ruff/mypy/pip-audit clean (see report §4); Playwright full suite re-run after a VM replacement + quota wait (see report §4). No migration (DBs at 009); no new dependencies. Spent `m3b-eval-1` TEST was executed once accidentally during workstream C (no tuning, numbers deleted, tests now gated behind `PACTSCOPE_RUN_M3B_TEST=1`). **Founder decision owed:** classifier-scoped fix round on a second fresh corpus, a bar revision, or otherwise — none started; `m3b-r1-eval-1` TEST is now spent. STOP after M3-B-R1. | `~/workspace/your_files/pactscope-m3b-r1-completion-report-2026-11-20.md` (verdict NOT COMPLETE); branch `work/m3b-r1` @ `1514ab5`, draft PR #1, CI run 44739033067 success |
| 2026-11-20 | **M3-B-R2 fix round AUTHORIZED 2026-11-20 20:39 PKT and built 2026-11-20 — verdict PASS:** branch `work/m3b-r2` from `work/m3b-r1` @ `f335f59`, HEAD `afe1658` (commits `6241191` implementation + `afe1658` CI harness-default fix), pushed; draft PR #2 (DO NOT MERGE — FOUNDER APPROVAL REQUIRED), CI run 44790099313 success (first run 44787407528 failed on stale harness defaults `m2c-rules-1`/`m3b-rules-2` vs installed `m2c-rules-2`/`m3b-rules-3`; fixed test-only, gate unaffected). Audit first (`docs/m3/18`): the R1 claim "no `force_majeure` label" was literally wrong — the label exists in taxonomy v0.2 with keywords; the failure is scoring (bare "event" 2 vs termination 4); heading text counted twice; ties resolve by taxonomy order; X-03 dead in production (`secondary_candidate` never stored). New classifier `m2c-rules-2` (FM subject tests, delivery/payment, renewal/term, notices, IP disambiguation, heading-once, rival + confidence capping, date guard, DOCX paragraph expansion) + new rules `m3b-rules-3` (PT-04 positive-evidence requirement; IP-01/IP-03 ownership patterns). `m2c-rules-1`/`m2a-rules-2` frozen and reproducible (all seven `m2a`–`m2d` baselines reproduce exactly; `m2d` improves under v2). Fresh corpus `m3b-r2-eval-1` (12 contracts, 442 clauses, 316 gold, 181 hard negatives; Australian voice/AUD/2030; manifest SHA-256 `16d29d9f…ee0b6`; 3× regeneration byte-identical; TEST ≥10 positives + ≥10 hard negatives per category). **Fresh TEST gate evaluated once + verification re-run (zero code changes) + re-verification on the final head — identical numbers all three times:** gold P 0.965 / R 0.994 / FDP 0.035; end-to-end P 0.889 / R 0.723 / FDP 0.111, worst per-category FDP 0.250 (`liability_cap`), rejection 0.000, three zero invariants 0 — **every bar passes**. Headline movements vs R1: `termination_rights` FDP 0.467 → 0.000, `payment_terms` FDP 0.375 → 0.077, `auto_renewal` e2e recall 0.273 → 0.727, IP-ownership gold recall 0.250 → 1.000 (e2e 0.867). Attribution: 10/15 FPs upstream, 43/46 FNs upstream; 28/46 FNs + 7/15 FPs from one TEST contract (`m3b-r2-franchise-02`, 16 vs 40 clauses — unnumbered ALL-CAPS PDF headings; DOCX paragraph fix does not apply); excluding it, e2e recall would be 0.870 — reported, not fixed (TEST spent). Lowest e2e recall `indemnity_scope` 0.533, all 7 FNs upstream. Severity systematically understated (gold high → emitted low/medium, 12 gold / 9 e2e disagreements) — not scored, disclosed. Regression: backend 707 passed / 0 failed / 6 skipped (CI config 713/0/12), ruff/mypy/pip-audit/typecheck/lint/Vitest 63/63/build clean; **one clean full Playwright run 31/31**. No migration (DBs at 009); 17 RLS policies unchanged; no new dependencies; D-10 still OPEN; CoC-02 provisional interpretation preserved. Commit-graph reconciliation: `62b34fb` is the M3-B implementation commit, `6b38658` the docs follow-up on top of it on `work/m3b-incomplete` (verified, never rewritten). **STOP after the R2 report — no merge into `main`, no M4/M5, no hosted Gate 2, no deployment without separate founder authorization.** | `~/workspace/your_files/pactscope-m3b-r2-completion-report-2026-11-20.md` (verdict PASS); branch `work/m3b-r2` @ `afe1658`, draft PR #2, CI run 44790099313 success |

| 2026-11-21 | **M3-B MERGED + M3-C built — verdict NOT COMPLETE** (founder-authorized 2026-11-21 01:38 PKT; stop after the M3-C report): PR #2 merged into `main` @ `0e97b68` (parents `0f23572` + `3079246`; CI run 44813484946 success); PR #1 superseded via ancestry (never merged separately). M3-C: audit `docs/m3/25` (text-only heuristics insufficient for PDF paragraph structure; resolving signal is the vertical gap between text lines vs modal line pitch, via pypdf `visitor_text`) + merge record `docs/m3/26`; `m2c-rules-3` (layout-aware extraction inserts blank lines at paragraph breaks, page-boundary guard, per-clause uncertainty flags; `PIPELINE_VERSION m3c-extraction-1`; `docs/m3/28`); deterministic segmentation-quality diagnostic + viewer limitation warning (`docs/m3/29`, endpoint `GET /documents/{id}/segmentation-quality`, bands ok/uncertain/incomplete-signals, no completeness percentage); fresh Ireland-voice corpus `m3c-eval-1` (12 contracts, 531 clauses, 387 gold, 236 hard negatives; manifest SHA-256 `6abaf6c4…ecc50`; `docs/m3/27`); regression/pins (`docs/m3/30`); X-03 design proposal only (`docs/m3/31` — persist `secondary_candidate` vs conservative analysis-time checks; no migration). **Fresh TEST gate evaluated once + identical verification re-run (zero code changes):** gold P=R=F1 1.000; end-to-end P 0.902 / R 0.808 / FDP 0.098, rejection 0.000; segmentation exact F1 0.979; targeted unnumbered-PDF family F1 0.936; structural gate passes (no zero-recall TEST contract; per-contract e2e recall 0.656–0.853) — **but per-category FDP FAILS: `confidentiality_survival` 0.400 vs ≤0.30 (12/12 FPs upstream — indemnity clauses labelled confidentiality); liability_cap 0.294 passes barely; indemnity_scope e2e recall 0.250, liability_cap 0.414; all 37 FNs upstream, 0 rule errors.** The harness's `test_m3c_e2e_test` asserts only the structural gate; the M3-B bars are judged by the coordinator from the frozen thresholds — the harness passing does not override the bar failure. Regression: backend 805 tests, 790 passed / 0 failed / 0 errors / 15 skipped (CI config; gated TEST evaluations only), ruff/mypy/pip-audit clean, Vitest 73/73, typecheck/lint/build clean; **one clean full Playwright run 36/36**. No migration (DBs at 009); no new dependencies; D-10 still OPEN; `missing_provision` dormant; severity NOT recalibrated (TEST e2e severity agreements 156/156 among TPs; the R2 §14 understatement finding stands unaddressed by design). `m3c-eval-1` TEST is spent. **Founder decision owed:** fix round on a fresh corpus, a bar revision, or otherwise. | `~/workspace/your_files/pactscope-m3c-completion-report-2026-11-21.md` (verdict NOT COMPLETE); branch `work/m3c` @ `ae8b62e` (final head; CI run 44835988806 success on `ae8b62e`; run 44834936198 success on intermediate head `262ef28`), draft PR #3 (DO NOT MERGE) |
| 2026-11-22 | **M3-C-R1 test-only remediation + M3-C-R2 — verdict FAIL** (master directive 2026-11-22 10:02 PKT; R2 coordinator workstreams A–F): R1 frozen TEST gate passed all 10 bars on `47371c6` (e2e P 1.000 / R 0.930 / F1 0.964 / FDP 0.000; indemnity 1.000; CS FDP 0.000) but the round failed on regression — workstream C left version pins at `m2c-rules-3`; Playwright 30/36 (6 in `risk-candidates.spec.ts`, spec 11 vs live 5/7). Test-only remediation (audit of 7 authorized files: 30 updates to `m2c-rules-4`, 15 retains of `m2c-rules-3`): new commit `17fab58`, production diff ZERO; backend 917/899/0/18; CI run 44945341618 success; **regression verification FAIL; R1 milestone NOT YET ACCEPTED.** R2 (branch `work/m3c-r2` from `17fab58`; root-cause doc `docs/m3/33`; new classifier `m2c-rules-5`; fresh corpus `m3c-r2-eval-1`, SPENT): frozen TEST gate **11/12** — CS recall **0.778 (14/18)** vs 0.80 bar (0.90 target not met; 4 misses, one bare-prohibition shape, no "confidential"/"confidence" token; catching fix built, measured, REJECTED pre-gate for losing 5 genuine findings); indemnity 1.000, confusion 0/0; gold P=R=F1 1.000; e2e P 1.000 / R 0.965 / FDP 0.000; segmentation exact F1 0.995, targeted 0.984; backend 1006/985/0/21; Vitest 73/73; **Playwright 28/36** (6 × 3.1 count gap + 2 × upload quota); upload-viewer targeted re-run DID NOT COMPLETE (detached script killed by VM restart ~08:09 UTC before its 08:31 wake; log frozen at sleeping line; no result; journeys unproven at R2 head); draft PR #5 @ `8352bec`, CI run 44998639619 success; **R2 milestone NOT YET ACCEPTED; founder decisions owed F-15 (bar-11 ruling) + F-16 (3.1 spec expectation) + merge.** | R1 remediation report + R2 completion report (549 lines) + tracker (1,254 lines); branch `work/m3c-r2` @ `8352bec`, PR #5, CI 44998639619 success |
| 2026-11-23 | **M3-C-R3 — verdict PASS; F-18 merge of PR #6 into `main`** (F-15 RESOLVED 2026-11-22 ~20:39 PKT: R3 authorized, 0.778 NOT accepted; F-16 RESOLVED: 10/13 gold-NDA baseline accepted, Playwright correction authorized; interim STOP before the gate 2026-11-22 ~22:19 PKT — v7 fixed the classifier (conf-gold 24/24, 0 new FPs) but DEV e2e CS recall stayed 0.778 via the traced CS-01 pairing defect, corpus preserved UNSPENT; F-17 Option A RESOLVED 2026-11-23 ~02:59 PKT: targeted pairing correction inside R3, `m3b-rules-4`): A3 design `docs/m3/43` (approach (C) positive survival-evidence qualification); C3 `m3b-rules-4` (CS-01 partner selection only; `m3b-rules-3` preserved; new abstain reason A-08); branch `work/m3c-r3` @ `295e14f` (9 F-17 commits, +1,770/−54 vs `ac7e005`); **frozen TEST gate 12/12 PASS** on candidate `ae1131e` (14 passed, 136.38 s; determinism repeat identical JSON): CS **1.000 (18/18)** (bar 0.80 PASS, 0.90 target MET), indemnity **1.000 (24/24)**, gold 201/0/0, e2e 199/0/2 P 1.000/R 0.990/F1 0.995 FDP 0.000, segmentation exact F1 0.998, targeted 0.995, invariants 0; only 2 TEST misses (both `payment_terms` r11 upstream-error); 0 rule-side errors, 0 FPs; DEV v7+v4 194/0/8, CS 18/18 — A3 prediction met exactly; corpus `m3c-r3-eval-1` SPENT. **F-18 RESOLVED 2026-11-23 14:28 PKT (Option A: accept R3, merge PR #6 alone). MERGED 2026-11-23 15:31:41 PKT:** PR #6 merged into `main` @ `f5371ac` (merge commit, parents `0e97b68` + `295e14f`); PR #3/#4/#5 superseded via ancestry (GitHub displays MERGED; never separately merged); pre-merge gate all PASS (ten-item §5.4 checklist; backend 1286/1262/0/0/24, frontend 73/73, Playwright 36/36, CI 45100225375 success on `295e14f`); post-merge verification on the merged tree (tree identical to `295e14f`): backend 1286/1262/0/0/24, frontend typecheck/lint/Vitest 73/73/build 0, Playwright 36/36, CI run 45156916297 success on `f5371ac`; migration 010, 34 RLS policies. **Active on `main`: classifier `m2c-rules-7`, rules `m3b-rules-4`, extraction `m3c-extraction-1`, Alembic 010, 34 RLS.** Residuals: D-11 (`m3b-rules-3` not runnable — no version dispatch; accepted non-blocking tech debt, proposal prepared); score-0 inheritance still labels `entire_agreement`→`survival` at segmentation level (zero e2e effect); npm audit proxy-blocked; 17 dev-only JS findings open; D-10 OPEN; taxonomy provisional; severity NOT recalibrated. M4–M8 PLANNED, not implemented. **STOP after the merge; next founder gate owed (M3 closure-hardening / D-11 / M4 entry).** | R3 interim report + R3 completion report (547 lines) + integration decision sheet (167 lines) + tracker (1,408 lines, 93 tasks); PR #6 merged @ `f5371ac`, CI 45156916297 success; F-18 merge execution report (see `~/workspace/your_files/`) |
| 2026-11-23 | **F-19 Workstream C — documentation accuracy sweep (C-01–C-15)** (founder decision F-19, branch `work/m3-closure-hardening-c`, docs-only, no code/tests/migrations): README status + test counts; DATABASE.md status line + §2/§7; ARCHITECTURE.md §6 (step 9 implemented, steps 10/12/13 not) + header + §13 + §5 layout; API.md header + §8/§9/§12a versions (active `m2c-rules-7` / `m3b-rules-4` verified from source); TESTING.md header + §4 M3-B/R1/R2/R3 layout; SECURITY.md §8.4 (M1 implemented); SETUP.md §0.5 postgres uid — hardcoded-uid-103 instruction removed, flagged under investigation by Workstream E (uid observed as both 103 and 999 across VM replacements; no canonical value asserted); docs/AGENTS.md scaffold note + `frontend/` → `web/`; PRD.md status + implementation-status note (D-10 still open); PLAN.md line 15 + M3-C head `262ef28` → final `ae8b62e` (CI 44835988806) at lines 10/34/115; MEMORY.md 2026-11-21 row head correction, §6 TBDs, duplicate debt row removed. Reconciliation register added as §10 below. C-12 UNRESOLVED at C's delivery (M3-C FP attribution 12 vs 13 upstream, both accounts preserved) — **resolved by the coordinator at integration: both accounts are correct for different runs (12/5 = judged M3-C run under `m2c-rules-3`; 13/5 = R1 re-run under `m2c-rules-4`); register §10 C-12 and `docs/m3/35` §7.1 updated**; C-13 fixed by direct count of the gate file (14 test functions); C-14 explained (different X-03 states); C-15 resolved/recorded. Frozen R3 corpus doc `docs/m3/39` §12: judged gate version corrected to v4 without rewriting the as-authored v3 command or the manifest pin. No test numbers, legal classifications, or acceptance thresholds changed. | F-19 Workstream C report (see parent coordinator); branch `work/m3-closure-hardening-c` (unpushed, unmerged) |

## 10. Documentation accuracy register — F-19 Workstream C (C-01–C-15), 2026-11-23

Founder decision F-19 (2026-11-23) authorised the M3 closure-hardening
package, including the documentation accuracy sweep (tracker M3C-04 /
M3C-05). This register records every contradiction C-01–C-15 from the
master tracker §2 with its disposition. No test number, legal
classification, or acceptance threshold was changed to make the docs
consistent. Where two archived records disagree and no primary source
decides between them, both accounts are preserved here and the item is
marked UNRESOLVED — a future reader must not silently "fix" it.

### C-01 — M3-C-R1 absent from the repo's status docs; M3-C recorded at the intermediate head — FIXED (residual head correction done here)

- **(1) Original conflicting statement:** `docs/PLAN.md` lines 10, 34, 115
  recorded M3-C at branch head `262ef28` (CI run 44834936198); `grep -c
  "M3-C-R1\|m3c-r1"` was 0 in PLAN.md, MEMORY.md, README.md,
  ARCHITECTURE.md, TESTING.md (verified 2026-11-22).
- **(2) Conflicting evidence:** M3-C completion report: branch `work/m3c` @
  `ae8b62e` (final head); CI run 44834936198 success on head `262ef28`,
  run 44835988806 success on final head `ae8b62e`.
- **(3) Authoritative source:** git (`262ef28` is an ancestor of `ae8b62e`;
  `ae8b62e` commit "M3-C: MEMORY + PLAN — final head, draft PR #3") +
  the M3-C completion report §1/§6 (both CI runs with their heads).
- **(4) Replacement wording:** "branch `work/m3c` @ `ae8b62e` (final head;
  CI run 44835988806 success on `ae8b62e`; run 44834936198 success on
  intermediate head `262ef28`)". R1/R2/R3 records were already added by
  coordinator commit `14a7b24` (2026-11-23).
- **(5) File + location:** `docs/PLAN.md` lines 10, 34, 115;
  `docs/MEMORY.md` §9, 2026-11-21 row.
- **(6) Verification:** `grep -c "262ef28" docs/PLAN.md` = 3 lines after
  the fix, all reading "intermediate head `262ef28`"; `grep -c "ae8b62e"
  docs/PLAN.md` = 3 lines (6 occurrences, 2 per line); `grep -c
  "M3-C-R1\|m3c-r1" docs/PLAN.md docs/MEMORY.md` = 2 lines and 7 lines
  (MEMORY.md was 1 line after commit `14a7b24`; the §10 register and the
  §9 change-log row in this sweep contribute the rest).
- **(7) Remaining uncertainty:** none on the head. Note: the `ae8b62e`
  commit message itself cites CI run 44834936198 (the older run) —
  commit messages are history and were not rewritten.

### C-02 — README.md status is M0-era — FIXED

- **(1)** "Milestone M0 Gate 1 — complete 2026-11-17… STOP: Gate 2 and M1
  need separate founder approval." Test counts: "pytest (backend, 22
  tests)… (frontend, 5 tests)".
- **(2)** At `17fab58`: backend 917 collected, Vitest 73, Playwright 36;
  M1/M2/M3-A accepted, M3-B merged. On `main` now (post-merge
  verification): backend 1286/1262/0/24, Vitest 73/73, Playwright 36/36.
- **(3)** F-18 merge execution report (post-merge verification on
  `f5371ac`) + `docs/PLAN.md` line 10.
- **(4)** Status section rewritten: M3-C-R3 merged 2026-11-23 (F-18, PR #6
  @ `f5371ac`); active versions classifier `m2c-rules-7`, rules
  `m3b-rules-4`, extraction `m3c-extraction-1`, Alembic 010, 34 RLS;
  current test counts; M1 accepted (Gate 2 still deferred); M4–M8 planned.
- **(5)** `README.md`, Status section + Stack test-counts line.
- **(6)** Verified against the F-18 report §8 numbers (1286/1262/0/0/24,
  Vitest 73/73, Playwright 36/36, CI 45156916297 success on `f5371ac`).
- **(7)** None. The M0-era stack versions in the same section are M0
  pins, retained as such.

### C-03 — DATABASE.md status line contradicts its own §7 — FIXED

- **(1)** Header: "Status: logical schema proposal only; no migration has
  been verified as implemented." §7 lists migrations 001–010 implemented
  and applied to dev/test.
- **(2)** §4/§6/§7 record migrations 001–010 applied (scratch-verified
  first), 34 RLS policies.
- **(3)** `docs/DATABASE.md` §7 itself + Alembic head 010 on dev/test
  (F-18 report §6).
- **(4)** Header now: "implemented on the local development/test
  databases — Alembic is the sole migration authority; migrations
  001–010 implemented and applied; 34 RLS policies. Hosted Supabase NOT
  configured (Gate 2 deferred)." §2 table corrected in the same pass:
  pgvector extension available locally (0.6.0) with no model/index
  implemented; local private storage implemented in M1; Alembic selected.
- **(5)** `docs/DATABASE.md`, header + §2 table + §7 intro.
- **(6)** Cross-checked against `backend/migrations/versions/010_*` (file
  exists) and the F-18 report §6 (head 010, 34 policies).
- **(7)** None.

### C-04 — ARCHITECTURE.md §6 contradicts M3-B — FIXED

- **(1)** "Steps 9–10 and 12–13 are M3-B+ and are not implemented; risk
  detection is design-only (`docs/m3/07`)."
- **(2)** M3-B implemented risk detection (migration 009, `risk_rules.py`,
  analysis APIs, viewer surface) and is merged on `main` @ `0e97b68`;
  R3 merged 2026-11-23.
- **(3)** `docs/PLAN.md` line 10 + F-18 report (active rules
  `m3b-rules-4` on `main`).
- **(4)** §6 now records step 9 implemented (M3-B through R3, rules v4);
  step 8 keyword-only; steps 10/12/13 NOT implemented (M4/M5);
  `review_decisions` table does not exist. Header status and §13
  Playwright row ("Proposed" → implemented 36/36) and §5 layout
  `frontend/` → `web/` corrected in the same pass.
- **(5)** `docs/ARCHITECTURE.md`, header + §6 final paragraph + §5 layout
  + §13 table.
- **(6)** Verified against `backend/app/services/risk_rules.py`
  (`RULE_SET_VERSION = "m3b-rules-4"`) and the merged-tree file list
  (no `review_decisions` migration; migration head 010).
- **(7)** None.

### C-05 — API.md contradicts itself on versions — FIXED

- **(1)** Header: "Status: Proposed interface; no endpoint is verified as
  implemented" — but §5 marks ~20 endpoints implemented. §8 example
  shows `classifier_version: "m2c-rules-2"`; §12a says the active
  version is "`m2c-rules-3` as of M3-C". Actual active version at
  `17fab58` was `m2c-rules-4`.
- **(2)** Active versions on `main` now: classifier `m2c-rules-7`, rules
  `m3b-rules-4` (verified from source, see below).
- **(3)** `backend/app/services/segmentation.py`
  (`ACTIVE_CLASSIFIER_VERSION = "m2c-rules-7"`) and
  `backend/app/services/risk_rules.py` (`RULE_SET_VERSION =
  "m3b-rules-4"`).
- **(4)** Header now states the implemented contract with the
  not-implemented endpoints named; §8/§9 examples now show
  `m3b-rules-4` / `m2c-rules-7`; §12a now "`m2c-rules-7` as of M3-C-R3"
  with the earlier-version list for older rows.
- **(5)** `docs/API.md`, header + §8 example + §9 example + §12a.
- **(6)** Grep-verified: no `m2c-rules-2` / `m3b-rules-3` version token
  remains in the §8/§9 examples or §12a; source constants read
  directly from the files at the worktree head.
- **(7)** None. The §8/§9 examples are illustrative payloads; only their
  version tokens were updated.

### C-06 — TESTING.md status line + §4 layout are stale — FIXED

- **(1)** Header: "Status: Planned testing strategy. Tool versions, CI
  provider, and numeric coverage thresholds are TBD until the scaffold
  exists." §4 test layout stops at M3-A (no M3-B / R1 / R2 / M3-C / R1
  test files listed), though §7 records the `m3c-eval-1` corpus.
- **(2)** Scaffold exists; CI is GitHub Actions; thresholds are set per
  corpus in §7 and `docs/m3/`; evaluation files
  `test_m3b_*`, `test_m3c_*`, `test_m3c_r1/r2/r3_eval.py` and e2e specs
  `risk-candidates.spec.ts`, `segmentation-quality.spec.ts` exist.
- **(3)** Repo file listing (`backend/tests/evaluation/`,
  `web/e2e/`) + F-18 report §8.
- **(4)** Header rewritten to the implemented strategy; new §4 subsection
  lists the M3-B / M3-C / R1 / R2 / R3 evaluation files, the two e2e
  specs, and the migration 009/010 integration tests, with each
  corpus's gate verdict and SPENT status.
- **(5)** `docs/TESTING.md`, header + §4 (new M3-B/R1/R2/R3 subsection).
- **(6)** File existence verified by listing; gate-file test counts
  verified by `grep -c "def test_"` (14 each for `test_m3c_eval.py`,
  `test_m3c_r1_eval.py`, `test_m3c_r2_eval.py`, `test_m3c_r3_eval.py`).
- **(7)** None.

### C-07 — SECURITY.md §8.4 describes M1 as not implemented — FIXED

- **(1)** "M1 extraction (not yet implemented) parses documents in an
  isolated subprocess…"
- **(2)** M1 complete and formally accepted 2026-11-18; subprocess
  extraction implemented (60 s parent-enforced timeout, max 2 workers,
  no DB credentials in workers).
- **(3)** `docs/MEMORY.md` §9 M1 row + `docs/ARCHITECTURE.md` §6.
- **(4)** §8.4 now: "M1 extraction (implemented 2026-11-18) parses
  documents in an isolated subprocess with no database credentials
  (60 s parent-enforced timeout, max 2 workers)".
- **(5)** `docs/SECURITY.md` §8.4, fourth bullet.
- **(6)** Cross-checked against the M1 completion record (45/45 acceptance
  criteria; extraction subprocess design A3).
- **(7)** None.

### C-08 — SETUP.md §0.5 postgres uid is outdated — RESOLVED by Workstream E investigation (integration, 2026-11-23)

- **(1)** "Recreate the `postgres` user if it is missing (`id postgres`
  first; it was uid 103 / gid 105)".
- **(2)** Tracker/decision-sheet claim: current canonical uid is 999 (VM
  replacement #11, 2026-11-22): converge `.pgdata` to the current uid;
  do NOT recreate the user with uid 103. Live check on this VM
  (2026-11-23): `id postgres` = uid 103 / gid 105, and `.pgdata` is
  owned 103:105 — i.e. the uid has been observed as BOTH 103 and 999
  on different VM replacements. Neither value is stable or canonical.
- **(3)** Authoritative source: F-19 Workstream E six-check
  investigation (branch `work/m3-closure-hardening-e`, commit
  `0a2c37a`): current `postgres` uid 103/gid 105; PactScope, PayableFix,
  and p0-test-db clusters all run as uid 103 on 2026-11-23; the "uid
  999 is canonical" note is STALE (a later replacement recreated the
  user as 103 and the data dirs were converged to 103). Durable rule:
  the uid is VM-dependent — never pin or recreate with a fixed uid;
  always converge `.pgdata` to the CURRENT user.
- **(4)** The hardcoded-uid-103 recreate instruction is REMOVED. §0.5 now
  states the uid rule (M3C-17, 2026-11-23) as the single uid authority
  and `scripts/db-start.sh` resolves its binaries (PATH →
  `/usr/lib/postgresql/16/bin` → pgserver fallback) with an ownership
  guard. NO uid value is asserted as canonical in the doc.
- **(5)** `docs/SETUP.md` §0.5, postgres-user bullet.
- **(6)** `id postgres` run live in this session (uid 103 / gid 105);
  `stat` on `~/workspace/pactscope/.pgdata` (103:105); VM #11 999
  observation from `~/AGENTS.md` (2026-11-22 lesson).
- **(7)** OPEN — the uid discrepancy itself is unresolved and owned by
  Workstream E. If E establishes a stable rule, §0.5 must be updated
  from E's finding, not from either single observation here.

### C-09 — docs/AGENTS.md scaffold note is stale — FIXED

- **(1)** "The repository scaffold, package manifests, and lockfiles are
  not verified as present. These are intended commands only…"
- **(2)** Scaffold, manifests, and lockfiles were verified in M0 and every
  milestone since (`backend/requirements.lock`,
  `web/package-lock.json` committed).
- **(3)** M0 completion record + repo file listing.
- **(4)** Note now states the scaffold/manifests/lockfiles are verified as
  present (M0 and since) and names the lockfiles. The `frontend/`
  paths in the commands and directory table were also wrong — the
  directory is `web/` (no `frontend/` exists) — corrected to `web/`.
- **(5)** `docs/AGENTS.md`, "Repository status and commands" paragraph +
  PowerShell commands + directory-responsibilities table.
- **(6)** `ls -d frontend web backend` confirms `frontend/` does not
  exist; lockfiles confirmed present.
- **(7)** None.

### C-10 — PRD.md status is stale — FIXED

- **(1)** "Version 0.2 — consolidated planning baseline… Status: Proposed;
  validate with legal-domain users before implementation."
- **(2)** Implementation has run through M3-C-R3; no legal-domain
  validation has occurred (D-10 open).
- **(3)** `docs/PLAN.md` line 10 + tracker D-10 (no reviewer appointed).
- **(4)** Status now: "planning baseline for implemented work through
  M3-C-R3… legal-domain validation has NOT occurred (D-10 open)… never
  describe [taxonomy/rubric] as legally validated", plus an
  implementation-status note naming which MVP items are implemented
  (upload, extraction, segmentation, taxonomy v0.2 + classifier,
  risk findings with evidence verification, keyword retrieval) and
  which are not (Supabase Auth — local stub; Supabase Storage —
  local storage; semantic/vector retrieval; graph M4; decisions M5;
  report export M5).
- **(5)** `docs/PRD.md`, header status block.
- **(6)** Cross-checked item by item against `docs/PLAN.md` §2 and the
  F-18 report (no graph table, no `review_decisions` table, no report
  endpoint on `main`).
- **(7)** None. The PRD requirements text itself was not rewritten.

### C-11 — PLAN.md "No Phase 1+ feature is marked complete" — FIXED

- **(1)** `docs/PLAN.md` line 15: "No Phase 1+ feature is marked complete."
- **(2)** Same file records M1, M2-A/B/C, M3-A complete and M3-B merged.
- **(3)** `docs/PLAN.md` §2 table (the file's own record).
- **(4)** Replaced with the current phase summary: Phase 1 (M1) COMPLETE
  and accepted; Phase 2 (M2-A/B/C) COMPLETE and accepted; Phase 3
  PARTIAL (M3-A complete/accepted, M3-B merged, M3-C-R3 merged
  2026-11-23); Phases 4–8 PLANNED.
- **(5)** `docs/PLAN.md` line 15 (Implementation status paragraph).
- **(6)** Verified against §2 rows (Phase 1 Done, Phase 2 Done, Phase 3
  Partial, Phases 4–8 Planned).
- **(7)** None.

### C-12 — M3-C FP attribution differs between sources — RESOLVED by coordinator (both accounts correct, different runs)

- **(1) Original conflicting statement (M3-C completion report §5):**
  "Attribution (recorded per FP/FN in the results JSON): **FP 12
  upstream-error / 5 rule-error**; FN 37 upstream-error / 0 rule-error."
  The 12 are the confidentiality FPs (indemnity clauses labelled
  confidentiality); the 5 are liability_cap rule-error FPs.
- **(2) Conflicting evidence (`docs/m3/35` §7.1):** "Attribution: FP
  upstream 13 / rule 5 → upstream 1 / rule 0" — i.e. under v3, 13
  upstream / 5 rule (18 FPs total, matching its v3 e2e 153/18/41);
  the M3-C report's 12 + 5 = 17, while its own per-category table
  sums to 17 FPs (liability_cap 5 + confidentiality 12).
- **(3) Authoritative source:** the two records describe different
  runs. The M3-C report's 12/5 is the judged M3-C DEV run
  (classifier `m2c-rules-3`, rules `m3b-rules-3`; M3-C report §5
  table sums to 156/17/37). The 13/5 in `docs/m3/35` §7.1 is the R1
  workstream's re-run of the same harness under classifier
  **`m2c-rules-4`** (stated in that section's env header); its
  per-category numbers sum to 153/18/41. The FN side agrees the same
  way (41 vs 37 = ip_ownership 5 vs 4 plus governing_law 5 vs 2),
  and every difference between the two tables is confined to
  ip_ownership and governing_law. Coordinator arithmetic verified
  from the quoted tables in session, 2026-11-23.
- **(4) Replacement wording:** NONE — neither number was changed. A
  resolution note was added to `docs/m3/35` §7.1 below the
  unresolved note, explaining that both attributions are correct for
  their own runs and that the apparent contradiction was a
  mislabelled comparison.
- **(5) File + location:** `docs/m3/35-m3c-r1-classifier-changes.md`
  §7.1 (resolution note added, numbers untouched); this register entry.
- **(6)** Both quotes re-read from the sources in this session
  (M3-C report §5 line ~309; `docs/m3/35` §7.1 line ~249); table
  sums recomputed by the coordinator from the quoted per-category
  numbers (report 156/17/37; §7.1 v3 153/18/41).
- **(7)** RESOLVED — no open uncertainty. A future reader must cite
  the run (classifier version) with the number: 12 upstream / 5 rule
  for the judged M3-C run (`m2c-rules-3`), 13 upstream / 5 rule for
  the R1 re-run (`m2c-rules-4`).

### C-13 — docs/m3/33 harness test count differs — FIXED by direct count (prior wording preserved here)

- **(1) Original conflicting statement:** `docs/m3/33` §12 says the
  harness has "13 test functions"; §14 says "(13 test functions…)";
  §9 says "Full-file run of `test_m3c_r1_eval.py`: 14 tests, 11 passed,
  3 TEST-gated skipped".
- **(2) Conflicting evidence:** the tracker recorded this as UNRESOLVED
  (minor); the R1 report §14 item 8 noted "the gate file has 14 test
  functions; 3 are TEST-gated".
- **(3) Authoritative source:** the gate file itself —
  `backend/tests/evaluation/test_m3c_r1_eval.py` — counted directly:
  14 `def test_` functions (gold_dev/test, e2e_dev/test,
  segmentation_dev/test, stale, invalid-reference, cross-tenant,
  zero-incorrectly-verified, abstention-scenarios, no-m2/m3b,
  dataset-integrity, dataset-determinism). 11 passed + 3 TEST-gated
  skipped = 14, consistent with §9.
- **(4)** §12 and §14 corrected "13 test functions" → "14 test
  functions", each with a dated amendment note recording that the doc
  previously said 13.
- **(5)** `docs/m3/33-m3c-r1-evaluation-corpus.md` §12 + §14.
- **(6)** `grep -c "^def test_\|^    def test_"
  backend/tests/evaluation/test_m3c_r1_eval.py` = 14; the 14 function
  names listed above.
- **(7)** None on the count. (The tracker had labelled this unresolved;
  the count is decided by the file itself, not by choosing between
  the two doc statements — the prior "13" wording is preserved in
  this register entry and in the §12/§14 amendment notes.)

### C-14 — R2 DEV v4 e2e FP count differs, with an explanation — EXPLAINED, NOT a live contradiction (recorded)

- **(1)** `docs/m3/35` §7.2: R2 DEV v4 e2e 141/11/9 (11 FPs).
  `docs/m3/36` §3 Variant C table: R2 141/10/9 (10 FPs).
- **(2) Explanation (`docs/m3/36` §3.4):** the two numbers measured
  different X-03 states of the same check. The `docs/m3/35` runs
  evaluated with X-03 dormant (rivals not yet persisted when they
  ran — workstream C merged D's migration 010 after those harness
  runs), so the triangle variant reproduces 141/11/9 exactly with
  X-03 firing 0 times. Variant C (rival-in-triangle, X-03 live)
  removes one R2 `liability_cap` FP, giving 141/10/9 with the same
  141 TP / 9 FN. Neither set was wrong.
- **(3)** `docs/m3/36` §3 (per-variant table) + §3.4 (reconciliation)
  + §4 (the removed FP is the LC-02 single-fires pair
  `{service-c08, c24}` — a pairing choice, not an LC-03 change).
- **(4)** No number changed. A cross-reference note was added to
  `docs/m3/35` §7.2 pointing to `docs/m3/36` §3/§3.4, so a future
  reader does not "fix" the 11 to 10 or vice versa.
- **(5)** `docs/m3/35-m3c-r1-classifier-changes.md` §7.2 (note added);
  this register entry.
- **(6)** Both numbers re-read from the sources in this session
  (`docs/m3/35` §7.2; `docs/m3/36` §3 table, Variant C row).
- **(7)** None — explained. (Recorded here per the decision sheet §2
  A-3 so the explanation is not lost.)

### C-15 — M2-B row discrepancy — RESOLVED, recorded (no action)

- **(1)** The R2 no-regression table's m2b row reads 1.000 / 1.000 /
  1.000 while the original M2-B record reads 0.835 / 0.907 / 0.929.
- **(2) Reconciliation (M3-C completion report §2):** same corpus
  (`m2b-eval-1`, 7 contracts, 115 clauses), different classifier
  versions measured on it — `m2a-rules-2` frozen at M2-B (segmentation
  exact F1 0.835, accuracy 0.907, macro-F1 0.929) vs `m2c-rules-1`
  re-run (1.000 / 1.000 / 1.000). Both stand; not a live contradiction.
- **(3)** M3-C completion report §2 (lines ~82–97) + M2-B completion
  report.
- **(4)** No wording changed anywhere. Recorded here so a future reader
  does not "fix" either row.
- **(5)** This register entry only.
- **(6)** Re-read from the M3-C report §2 in this session.
- **(7)** None.

### Residual fixed in the same pass — frozen R3 corpus doc, stale gate command

- `docs/m3/39-m3c-r3-evaluation-corpus.md` §12 printed the gate command
  with `PACTSCOPE_M3C_R3_RULE_VERSION=m3b-rules-3`. The judged gate ran
  with **v4**: the gate file default was amended v3 → v4 before the
  first run (dated amendment, `backend/tests/evaluation/test_m3c_r3_eval.py`
  lines 253–269) and the results JSON records `rule_version:
  m3b-rules-4`; the manifest pin (`rule_set_version == "m3b-rules-3"`,
  the authored-against version) was deliberately NOT amended. The
  original §12 command text is preserved as the as-authored command and
  is now labelled as such, with an amendment note stating the judged
  version was v4, the three-way distinction (historical manifest pin
  v3 vs judged gate version v4 vs active runtime version v4), and that
  the corpus is SPENT so the gate must not be re-run. A matching
  amendment note was added to the header "Versions frozen for the judged
  run" line, which named rules `m3b-rules-3` without the v4 amendment.
  The judged result must not be retroactively represented as a v3 run.
  Sources: R3 completion report §3 + §3.1; F-18 report §10.

### Additional factual fixes in the same pass (not C-01–C-15)

- `docs/MEMORY.md` §6: "Maximum upload bytes, page count, job
  concurrency, and timeout: TBD" → decided in M1 (10 MiB / 100 pages /
  60 s / 2 workers / 10 uploads/hour/user; `docs/API.md` §13);
  "Initial legal taxonomy…" → taxonomy v0.2 provisional, D-10 open.
- `docs/MEMORY.md` §8: removed a duplicated "No end-to-end prototype
  or benchmark evidence" debt row (one Partial/M0, one bare Open —
  kept the Partial/M0 row).
- `docs/ARCHITECTURE.md` §5 layout `frontend/` → `web/` (no
  `frontend/` directory exists).

Add new dated entries for architecture decisions, failed experiments, dependency changes, model selections, security exceptions, and lessons learned.

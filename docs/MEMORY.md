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
| No end-to-end prototype or benchmark evidence | Feasibility and performance unverified | TBD | Open |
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

Add new dated entries for architecture decisions, failed experiments, dependency changes, model selections, security exceptions, and lessons learned.

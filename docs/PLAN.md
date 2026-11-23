# Implementation Plan and Project Status

**Baseline date:** 17 November 2026
**Current phase:** M0 Gate 1 complete (2026-11-17); Phases L1–L4
complete (2026-11-17/18); A2 formally accepted (2026-11-18); A3
complete (2026-11-18); M1 complete (2026-11-18) and formally
accepted (2026-11-18); **M2-A complete (2026-11-18)** — see the
M2-A completion report. **M2-B complete (2026-11-19)** and formally
accepted (2026-11-19); **M2-C complete (2026-11-19)** — see the
M2-C completion report. **M2-C formally accepted (2026-11-19 19:48 PKT); M3-A authorized same message** — see the M3-A completion report. **M3-A complete (2026-11-19) and formally accepted (2026-11-20 03:31 PKT); M3-B authorized same message. M3-B IMPLEMENTED 2026-11-20 but NOT COMPLETE — the TEST evaluation gate failed two founder acceptance bars (end-to-end recall 0.590 vs ≥0.60; `payment_terms` FDP 0.333 vs ≤0.30); all safety invariants pass. See the M3-B completion report (verdict NOT COMPLETE) and `docs/m3/14`. M3-B-R1 fix round AUTHORIZED 2026-11-20 13:48 PKT and built 2026-11-20 — also NOT COMPLETE: fresh-corpus TEST gate, overall bars all pass (end-to-end precision 0.870, recall 0.783, FDP 0.130, rejection 0.000; gold precision 0.965, recall 0.908) but per-category FDP fails end-to-end on `termination_rights` 0.467 and `payment_terms` 0.375 (bar ≤0.30), driven 10/14 by upstream classifier mislabels; all safety invariants 0. See the M3-B-R1 completion report and `docs/m3/15`–`17`. STOP at the M3-B-R1 gate:** no M4, M5, hosted Gate 2, or deployment without separate founder approval. Gate 2 remains deferred (P0-E). **M3-B-R2 fix round AUTHORIZED 2026-11-20 20:39 PKT and built 2026-11-20 — verdict PASS (see the M3-B-R2 completion report and `docs/m3/18`–`24`):** new classifier `m2c-rules-2` (force-majeure / delivery-payment / renewal-term / notices / IP disambiguation; heading-once scoring; rival + confidence capping; date guard; paragraph expansion for unnumbered DOCX) + new risk rules `m3b-rules-3` (PT-04 positive-evidence requirement; IP-01/IP-03 ownership patterns); fresh corpus `m3b-r2-eval-1` (12 contracts, 442 clauses, 316 gold, 181 hard negatives; manifest SHA-256 `16d29d9f…ee0b6`; frozen, 3× regeneration byte-identical). Fresh TEST gate evaluated once + verification re-run with zero code changes (identical numbers) + re-verification on the final head (identical again): gold P 0.965 / R 0.994 / FDP 0.035; **end-to-end P 0.889 / R 0.723 / FDP 0.111, worst per-category FDP 0.250 (liability_cap), rejection 0.000, all three safety invariants 0 — every bar passes**. Headline movements vs R1: termination_rights FDP 0.467 → 0.000, payment_terms FDP 0.375 → 0.077, auto_renewal e2e recall 0.273 → 0.727, IP-ownership gold recall 0.250 → 1.000 (e2e 0.867). Caveat: 28/46 e2e FNs and 7/15 FPs come from one TEST contract (`m3b-r2-franchise-02`, 16 vs 40 clauses — unnumbered ALL-CAPS PDF headings; the DOCX paragraph fix does not apply); excluding it, e2e recall would be 0.870 — reported, not fixed (TEST is spent). Regression: backend 707 passed / 0 failed / 6 skipped (CI config 713/0/12), ruff/mypy/pip-audit/typecheck/lint/Vitest 63/63/build clean, **one clean full Playwright run 31/31**. Branch `work/m3b-r2` @ `afe1658` (commits `6241191` + `afe1658` CI harness-default fix), draft PR #2 (DO NOT MERGE), **CI run 44790099313 success** (first run 44787407528 failed on stale harness defaults; fixed test-only).  **M3-B MERGED 2026-11-21 01:43 PKT:** PR #2 merged into `main` @ `0e97b68` (parents `0f23572` + `3079246`; CI run 44813484946 success); PR #1 superseded via ancestry (never merged separately). **M3-C AUTHORIZED 2026-11-21 01:38 PKT and built 2026-11-21 — verdict NOT COMPLETE (see the M3-C completion report and `docs/m3/25`–`31`):** layout-aware PDF extraction + `m2c-rules-3` (`PIPELINE_VERSION m3c-extraction-1`), deterministic segmentation-quality diagnostic + viewer limitation warning, fresh Ireland-voice corpus `m3c-eval-1` (12 contracts, 531 clauses, 387 gold, 236 hard negatives; manifest SHA-256 `6abaf6c4…ecc50`). Fresh TEST gate evaluated once + identical verification re-run (zero code changes): gold P=R=F1 1.000; end-to-end P 0.902 / R 0.808 / FDP 0.098, rejection 0.000; segmentation exact F1 0.979, targeted unnumbered-PDF family F1 0.936; structural gate passes (no zero-recall TEST contract; per-contract e2e recall 0.656–0.853) — **but per-category FDP FAILS: `confidentiality_survival` 0.400 vs ≤0.30 (12/12 FPs upstream — indemnity clauses labelled confidentiality); liability_cap 0.294 passes barely; indemnity_scope e2e recall 0.250 and liability_cap 0.414; all 37 FNs upstream, 0 rule errors. Full backend suite 805 tests, 0 failed (CI config); one clean full Playwright run 36/36; draft PR #3 (DO NOT MERGE), branch `work/m3c` @ `ae8b62e` (final head; CI run 44835988806 success on `ae8b62e`; run 44834936198 success on intermediate head `262ef28`). **STOP after the M3-C report: no merge of M3-C, no M4/M5, no hosted Gate 2, no deployment without separate founder authorization. Founder decision owed: fix round on a fresh corpus, a bar revision, or otherwise.** **M3-C-R1 (2026-11-21/22) — frozen TEST gate PASSED all 10 bars** (e2e P 1.000 / R 0.930 / F1 0.964 / FDP 0.000; indemnity recall 1.000; `confidentiality_survival` FDP 0.000) **but the round FAILED on regression:** v4 trade-off — `confidentiality_survival` recall 0.333 TEST / 0.444 DEV (vs 1.000 under v3 on DEV); Playwright 30/36 (6 in `risk-candidates.spec.ts`, spec expects 11, live v4 shows 5 candidates / 7 abstentions); test-only remediation corrected stale version pins only, new commit `17fab58`, production diff ZERO; backend 917 collected / 899 passed / 0 failed / 18 skipped; CI run 44945341618 success; **milestone NOT YET ACCEPTED; founder does NOT accept CS recall 0.333.** **M3-C-R2 AUTHORIZED 2026-11-22 10:02 PKT and built 2026-11-22 — verdict FAIL** (see the R2 completion report): new classifier `m2c-rules-5`, fresh corpus `m3c-r2-eval-1` (SPENT); frozen TEST gate **11/12 bars** — `confidentiality_survival` recall **0.778 (14/18)** vs 0.80 bar (0.90 target not met; the 4 misses are one bare-prohibition clause shape with no "confidential"/"confidence" token; the fix that would catch it was built, measured, and REJECTED before the gate for silently losing 5 genuine findings); indemnity recall 1.000, confusion 0/0; gold P=R=F1 1.000; e2e P 1.000 / R 0.965 / FDP 0.000; segmentation exact F1 0.995; backend 1006 collected / 985 passed / 0 failed / 21 skipped; Playwright **28/36** (6 × clause-3.1 count gap + 2 × upload quota; the targeted upload-viewer re-run was killed by a VM restart before running — no result, journeys unproven at the R2 head); branch `work/m3c-r2` @ `8352bec`, draft PR #5 (DO NOT MERGE), CI run 44998639619 success; **milestone NOT YET ACCEPTED.** **M3-C-R3 AUTHORIZED 2026-11-22 20:39 PKT (F-15: R3 authorized, 0.778 NOT accepted; F-16: gold-NDA 10 candidates / 13 abstentions accepted as the documented v5 baseline, Playwright correction 11→10 / 15→13 authorized) and built 2026-11-22/23 — interim STOP before the gate** (v7 fixed the classifier — conf-gold 24/24, 0 new FPs — but DEV e2e CS recall stayed 0.778 via a traced CS-01 pairing defect: zero-score `entire_agreement` clause 13.2 inherits `survival` from 13.1 and CS-01 pairs with the last survival-labelled clause; corpus preserved UNSPENT; F-17 owed) **then F-17 Option A AUTHORIZED 2026-11-23 02:59 PKT** (targeted CS-01 pairing correction inside R3; A3 design `docs/m3/43`, approach (C) positive survival-evidence qualification; new risk rules `m3b-rules-4`, CS-01 partner selection only, `m3b-rules-3` preserved; **final verdict PASS — frozen TEST gate 12/12** on candidate `ae1131e` (CS recall **1.000 (18/18)**, bar 0.80 PASS and 0.90 target MET; indemnity **1.000 (24/24)**; gold 201/0/0; e2e 199/0/2, P 1.000 / R 0.990 / F1 0.995, FDP 0.000; segmentation exact F1 0.998, targeted family 0.995; safety invariants 0; only 2 TEST misses, both `payment_terms` r11 upstream-error; 0 rule-side errors, 0 FPs); corpus `m3c-r3-eval-1` now SPENT; branch `work/m3c-r3` @ `295e14f`, draft PR #6 (DO NOT MERGE), CI run 45100225375 success; **F-18 RESOLVED 2026-11-23 14:28 PKT (Option A: accept R3, merge PR #6 alone). M3-C-R3 MERGED 2026-11-23 15:31:41 PKT:** PR #6 merged into `main` @ `f5371ac` (merge commit, parents `0e97b68` + `295e14f`, merge-commit strategy); PR #3/#4/#5 superseded via ancestry — GitHub displays them MERGED because their heads are ancestors of `main`, but they were NEVER merged separately; post-merge verification on the merged tree: backend 1286 collected / 1262 passed / 0 failed / 0 errors / 24 skipped, frontend typecheck/lint/Vitest 73/73/build 0, Playwright 36/36, remote CI run 45156916297 success on `f5371ac`; migration head 010, 34 RLS policies. **Active versions on `main`: classifier `m2c-rules-7`, risk rules `m3b-rules-4`, extraction `m3c-extraction-1`, Alembic 010, 34 RLS policies.** Caveats carried forward: D-11 (`m3b-rules-3` not independently runnable — no risk-rule version dispatch; accepted as documented non-blocking tech debt for local synthetic-only integration; proposal prepared, implementation needs separate authorization); npm audit still proxy-blocked (17 dev-only JS findings conditionally accepted, tree NOT vulnerability-free); worker not OS-sandboxed; D-10 qualified reviewer still not appointed; taxonomy v0.2 + risk rubric provisional; severity NOT recalibrated; `missing_provision` dormant; Gate 2 still deferred (P0-E). M4–M8 remain PLANNED, not implemented. **STOP after the F-18 merge: no deployment, no M4–M8 implementation, no D-11 fix round without separate founder authorization.**
**Implementation status:** M0 scaffold verified (see §2, Phase 0);
Phase L1 migration compatibility verified (see §5); Phase L2 identity
and security hardening verified (see §5); Phase L3 synthetic data and
local backup discipline verified (see §5).
Phase 1 (M1 ingestion) is COMPLETE and formally accepted (2026-11-18); Phase 2 (clause layer: M2-A/B/C) is COMPLETE and accepted; Phase 3 (retrieval and risk) is PARTIAL — M3-A complete and accepted, M3-B merged, M3-C-R3 merged into `main` 2026-11-23 (F-18, PR #6 @ `f5371ac`); Phases 4–8 (M4–M8) remain PLANNED, not implemented. See §2 for the per-phase record.

## 1. Delivery strategy

Build a small, testable end-to-end vertical slice before expanding model sophistication. The sequence is:

**secure upload → page-aware extraction → document/source viewer → clause layer → baseline retrieval/risk → evidence gate → dependency graph → reviewer workflow/report → evaluation and hardening.**

Do not build every feature at once. The dependency graph remains the main research contribution, but it depends on reliable extraction, segmentation, and evidence provenance.

## 2. Phases and exit criteria

Dates are intentionally TBD because the delivery deadline and available weekly capacity have not been confirmed.

| Phase | Goal | Exit criteria | Status |
|---|---|---|---|
| 0. Decisions and scaffold | Resolve major choices, create private repo, env, CI, Supabase isolation | Clean repo, pinned versions, isolated test services, migrations run in CI | **Done (M0 Gate 1, 2026-11-17)** — private repo `riphahsahiwal/pactscope`, pinned versions, separate local PostgreSQL 16 cluster (port 5433, pgvector 0.6.0), Alembic 001+002, 22 backend tests + 5 frontend tests pass, CI green (run 44014785023 — confirm final status in the M0 completion report). Supabase isolation is replaced in M0 by the local cluster + local JWT stub; hosted Supabase is Gate 2 (deferred). |
| 1. Ingestion | PDF/DOCX upload, hash, private storage, page extraction | Synthetic test corpus passes; errors/warnings visible; source references retained | **Done (M1, 2026-11-18):** upload → validate → store → subprocess extract → viewer live on local dev; 45/45 acceptance criteria with test evidence; backend 219/219, frontend 21/21, Playwright 13/13; migrations 005 + 006 applied; see the M1 completion report |
| 2. Clause layer | Segmentation, hierarchy, taxonomy, classifier baseline | Annotated evaluation set; baseline metrics and error analysis | **Done (M2-A, 2026-11-18):** deterministic rules baseline (`m2a-rules-2`), taxonomy v0.2 (provisional), evaluation dataset `m2a-eval-1`; held-out TEST exact F1 1.000, classification accuracy 0.983; see the M2-A completion report. **M2-B (2026-11-19):** independent corpus `m2b-eval-1` (rules exact F1 0.835), TF-IDF experiment `m2a-tfidf-1` verdict INCONCLUSIVE, rules retained. **M2-C (2026-11-19):** hardened rules `m2c-rules-1` (active), third corpus `m2c-eval-1` (untouched TEST exact F1 1.000, completeness 0.931), read-only clause panel in the viewer; see the M2-C completion report. **M3-A workstream A (2026-11-19):** independent corpus `m2d-eval-1` (118 clauses, DEV 60 / TEST 58); frozen `m2c-rules-1` TEST exact F1 0.966, accuracy 0.839, macro-F1 0.739, abstention 8.6%, completeness 0.810; new finding: date-at-line-start false boundaries (5 misses). |
| 3. Retrieval and risk | Keyword/vector retrieval, deterministic risk checks, evidence linking | Retrieval metrics and evidence audit available | **Partial — M3-A (2026-11-19):** deterministic retrieval (Recall@5 1.0000, MRR 0.9878, nDCG@10 0.9897), evidence verifier, re-segmentation STALE lifecycle. **M3-B implemented 2026-11-20 but NOT COMPLETE:** `m3b-rules-1` (32 active rules), migration 009 (5 risk tables, 34 RLS policies), verify-before-persist gate, analysis APIs, minimal viewer surface, dataset `m3b-eval-1`; TEST gate evaluated once — precision 0.899 PASS, recall 0.590 FAIL (bar ≥0.60), `payment_terms` FDP 0.333 FAIL (bar ≤0.30), all safety invariants 0. See the M3-B completion report and `docs/m3/09`–`14`. Founder decision owed on the fix round; TEST must not be re-used to tune against. **M3-B-R1 fix round implemented 2026-11-20 but NOT COMPLETE:** heading-strip interface fix (`m3b-rules-2`), pattern-gap fixes, fresh corpus `m3b-r1-eval-1`; fresh TEST gate (evaluated once + identical verification re-run) — overall bars all pass (end-to-end precision 0.870, recall 0.783, FDP 0.130; gold 0.965/0.908) but per-category FDP fails end-to-end on `termination_rights` 0.467 and `payment_terms` 0.375 (bar ≤0.30), 10/14 FPs upstream classifier mislabels; safety invariants all 0. See the M3-B-R1 completion report and `docs/m3/15`–`17`. Draft PR #1 (DO NOT MERGE), CI run 44739033067 success. Founder decision owed: classifier-scoped fix round on a second fresh corpus, a bar revision, or otherwise. **M3-B-R2 built 2026-11-20 — verdict PASS** (see line 10 / report): `m2c-rules-2` + `m3b-rules-3`, fresh corpus `m3b-r2-eval-1`; TEST e2e P 0.889 / R 0.723 / FDP 0.111, worst per-category FDP 0.250, all bars pass; branch `work/m3b-r2` @ `afe1658`, draft PR #2, CI run 44790099313 success.  STOP after R2 — no merge without founder approval. **M3-B MERGED 2026-11-21 01:43 PKT:** PR #2 merged into `main` @ `0e97b68` (CI run 44813484946 success); PR #1 superseded via ancestry. **M3-C AUTHORIZED 2026-11-21 01:38 PKT and built 2026-11-21 — verdict NOT COMPLETE** (see line 10 / report): `m2c-rules-3` + fresh corpus `m3c-eval-1`; TEST e2e P 0.902 / R 0.808 / FDP 0.098, worst per-category FDP 0.400 (`confidentiality_survival`, bar ≤0.30); structural gate passes; branch `work/m3c` @ `ae8b62e` (final head; CI run 44835988806 success on `ae8b62e`; run 44834936198 success on intermediate head `262ef28`), draft PR #3 (DO NOT MERGE). STOP after M3-C — no merge without founder approval. **M3-C-R1 (2026-11-22):** frozen TEST gate 10/10 PASS but regression FAIL (CS recall 0.333; Playwright 30/36); test-only remediation `17fab58`, production diff ZERO; milestone NOT YET ACCEPTED. **M3-C-R2 (2026-11-22):** verdict FAIL — gate 11/12, CS recall 0.778 < 0.80; Playwright 28/36; PR #5 @ `8352bec`; milestone NOT YET ACCEPTED. **M3-C-R3 (2026-11-22/23):** F-17 pairing correction (`m3b-rules-4`); **verdict PASS — gate 12/12** (CS 1.000, indemnity 1.000, e2e 199/0/2); PR #6 @ `295e14f`. **F-18 (2026-11-23): R3 accepted; PR #6 merged into `main` @ `f5371ac`; PR #3/#4/#5 superseded via ancestry (never separately merged); post-merge backend 1262/0/24, Playwright 36/36, CI 45156916297 success. Active: classifier v7, rules v4, extraction v1, Alembic 010, 34 RLS. M4–M8 PLANNED, not implemented; D-11 accepted tech debt; STOP after the merge — no deployment or M4–M8 without separate founder authorization. |
| 4. Dependency graph | Typed relationships, evidence, reviewer feedback | Graph benchmark and UI navigation; list alternative works | Planned |
| 5. Review UX | Document viewer, findings, decisions, report export | End-to-end reviewer journey passes | Planned |
| 6. Hardening | Security, RLS, privacy, performance, backups | Security checklist, negative tests, resource benchmark | Planned |
| 7. Research evaluation | Baselines, ablations, reproducible reporting | Results documented with limitations and dataset provenance | Planned |
| 8. Pilot/deployment | Staging, user feedback, retention/legal review, runbooks | Approved pilot; production readiness review | Planned |

## 3. Work breakdown

### Foundation and governance

- [x] Confirm repository name, owner, and default branch. — `riphahsahiwal/pactscope`, private, `main`. (M0)
- [x] Create a separate private repository; do not fork PayableFix. (M0)
- [ ] Confirm Supabase region/plan and separate local/test/staging/production projects. — Gate 2, deferred, not authorised.
- [ ] Decide private object storage provider and retention boundary. — Gate 2 / later.
- [x] Choose exactly one schema migration authority. — Alembic only. (M0)
- [x] Scaffold Next.js and FastAPI; pin Python/Node versions. — Next 15.5.29, React 19.1.0, FastAPI 0.163.1, Python 3.12.3, Node 24.22.1. (M0)
- [x] Add `.env.example`, `.gitignore`, lockfiles, formatter/linter, and CI. (M0)
- [x] Configure Supabase Auth and initial RLS policies. — Local-only JWT stub + RLS in M0 (auth stub documented in SETUP.md §0.3 / ARCHITECTURE.md §8); Supabase Auth is Gate 2.
- [x] Create migrations and synthetic seed fixtures. — Alembic 001+002; `scripts/seed.py` idempotent. (M0)

### Ingestion and document viewer

- [ ] Build authorized upload API.
- [ ] Validate extension, MIME/signature, size, and parser behavior.
- [ ] Compute SHA-256 and store the original privately.
- [ ] Extract PDF text page-by-page.
- [ ] Extract DOCX paragraphs, headings, and tables where supported.
- [ ] Persist page text, offsets, and extraction warnings.
- [ ] Build document viewer and source navigation.
- [ ] Test malformed, encrypted, scanned, and oversized files.

### NLP, taxonomy, and retrieval

- [x] Define clause taxonomy with a qualified domain reviewer. — Taxonomy v0.2 drafted (M2-A, `docs/m2/02`); **qualified review still open (D-10)** — the taxonomy is provisional, never described as legally validated.
- [x] Create annotation guide and gold sample. — Annotation guide in `docs/m2/02`; gold sample is evaluation dataset `m2a-eval-1` (M2-A, `docs/m2/03`).
- [ ] Audit dataset licenses, access terms, and provenance. — Synthetic dataset only in M2-A; no external dataset used.
- [x] Prepare contract-level train/validation/test splits. — Contract-level DEV/TEST split in `m2a-eval-1` (M2-A).
- [x] Implement rule/keyword baseline (E1). — Done in M2-A (`m2a-rules-2`, stdlib only).
- [x] Implement TF-IDF baseline where appropriate (E2). — Implemented as an experiment in M2-B (`m2a-tfidf-1`, scikit-learn 1.9.1, multinomial LogisticRegression); compared against the rules baseline on both frozen test materials; verdict INCONCLUSIVE — rules classifier retained, production path unchanged (`m2a-rules-2`). See `docs/m2/06` + `docs/m2/07`. (M2-C: TF-IDF NOT activated or retrained; production path now uses hardened rules `m2c-rules-1`.)
- [x] Harden deterministic segmentation against independently authored structures (M2-C). — `m2c-rules-1` (lettered headings, title-case unnumbered headings, section-body clauses, nested parents); third corpus `m2c-eval-1` (8 contracts, 118 clauses, DEV 60 / TEST 58); untouched TEST exact F1 1.000, completeness 0.931 (baseline 0.517); no segmentation regression on any earlier dataset. See `docs/m2/08`.
- [x] Add a read-only clause panel to the document viewer (M2-C). — `web/src/components/clause-panel.tsx`: ordinal list, provisional labels + confidence words, clause→source-page navigation, exact-span highlight in the extracted text, DOCX without invented pages, `other`/uncertain surfaced, keyboard navigation, responsive 360–1280, both warning lines; consumes the existing clause APIs only. See `docs/m2/09`.
- [ ] Evaluate embedding model(s) and vector retrieval (E3).
- [ ] Implement hybrid retrieval (E4) only after baseline metrics exist.
- [x] Track model/config/version provenance. — M2-B: classifier versions recorded (`m2a-rules-2`, `m2a-tfidf-1`); TF-IDF config saved at `backend/tests/evaluation/m2b-tfidf-config.json`; deterministic training script `scripts/train-tfidf.py` (seed 42); datasets versioned (`m2a-eval-1`, `m2b-eval-1`).

### Risk, evidence, and graph

- [ ] Define initial risk categories and severity rubric.
- [x] M3-B risk-detection design (planning only) — `docs/m3/07-m3b-risk-design.md` (M3-A workstream F, 2026-11-19): 11 provisional risk categories restated unchanged from `docs/m1/06` §3 (taxonomy v0.2, rubric v0.1, D-10 OPEN); deterministic rule shapes per category (`m3b-rules-1`, proposed); evidence-verification-before-persistence gate; abstention recording/reporting per `docs/m2/03` §5.4; explicit `STALE`/invalidation on re-segmentation with no silent transfer; proposed DB/API changes (migration number TBD, not 009); false-positive/adjudication methodology with acceptance bar PROPOSED for the founder to set. **M3-B implementation authorised 2026-11-20 03:31 PKT and built 2026-11-20 (see the M3-B completion report): `m3b-rules-1` (32 active + 2 dormant rules), dataset `m3b-eval-1`, migration 009, persistence gate, analysis APIs, viewer surface, evaluation `docs/m3/09`–`14`. Verdict NOT COMPLETE — TEST gate: recall 0.590 vs ≥0.60, `payment_terms` FDP 0.333 vs ≤0.30; safety invariants all 0. Founder decision owed on the fix round.** **M3-B-R1 fix round authorised 2026-11-20 13:48 PKT and built 2026-11-20 (see the M3-B-R1 completion report): heading-strip interface fix (`m3b-rules-2`, `docs/m3/16`), pattern-gap fixes (`docs/m3/17`), fresh corpus `m3b-r1-eval-1` (`docs/m3/15`), E2E gold-NDA count 12 → 11 (removed candidate was a CS-03 false positive from the heading defect). Verdict NOT COMPLETE — fresh TEST gate: overall bars pass (end-to-end precision 0.870, recall 0.783, FDP 0.130; gold 0.965/0.908) but per-category FDP fails end-to-end on `termination_rights` 0.467 and `payment_terms` 0.375 (bar ≤0.30), 10/14 FPs upstream classifier mislabels; safety invariants all 0. Draft PR #1 (DO NOT MERGE), CI run 44739033067 success. Founder decision owed: classifier-scoped fix round on a second fresh corpus, a bar revision, or otherwise — none started.** **M3-B-R2 fix round authorised 2026-11-20 20:39 PKT and built 2026-11-20 — verdict PASS (see the M3-B-R2 completion report):** `m2c-rules-2` + `m3b-rules-3`, fresh corpus `m3b-r2-eval-1`; TEST e2e P 0.889 / R 0.723 / FDP 0.111, worst per-category FDP 0.250, all bars pass; branch `work/m3b-r2` @ `afe1658`, draft PR #2, CI run 44790099313 success. STOP after R2 — no merge without founder approval.**
- [ ] Implement deterministic checks with tests. — **Done in M3-B (2026-11-20) but the milestone is NOT COMPLETE (see above).**
- [x] M3-C PDF clause-boundary reliability + structural coverage (founder-authorized 2026-11-21 01:38 PKT; stop after the M3-C report): audit `docs/m3/25` (text-only heuristics insufficient; layout gap-vs-pitch signal via pypdf `visitor_text`) + merge record `docs/m3/26`; `m2c-rules-3` (layout-aware extraction, page-boundary guard, uncertainty flags; `docs/m3/28`); segmentation-quality diagnostic + viewer warning (`docs/m3/29`); fresh corpus `m3c-eval-1` (`docs/m3/27`); regression/pins/`PIPELINE_VERSION m3c-extraction-1` (`docs/m3/30`); X-03 design proposal (`docs/m3/31`, design only). **Verdict NOT COMPLETE** — fresh TEST gate: per-category FDP fails on `confidentiality_survival` 0.400 vs ≤0.30 (12/12 FPs upstream); all other bars pass; structural gate passes. See the M3-C completion report. Founder decision owed: fix round on a fresh corpus, a bar revision, or otherwise.
- [ ] Add optional local LLM behind a feature flag after CPU benchmark.
- [ ] Implement evidence-span validation and hard report gate.
- [ ] Define graph relationship taxonomy and annotation rules.
- [ ] Generate candidate edges with source provenance.
- [ ] Build React Flow visualization and accessible list alternative.
- [ ] Add reviewer feedback for findings and edges.

### Review product and evaluation

- [ ] Build separate human decision workflow.
- [ ] Generate reports with source references and disclaimer.
- [ ] Add audit event trail.
- [ ] Add cross-tenant access and storage-policy tests.
- [ ] Benchmark CPU, RAM, latency, and document-size limits.
- [ ] Run baseline and ablation experiments E1–E5.
- [ ] Document results, limitations, and error analysis.
- [ ] Deploy staging only after security/privacy checks; production requires explicit approval.

## 4. Feature status register

| Feature | Priority | Status | Dependency / note |
|---|---|---|---|
| Supabase Auth | MVP foundation | Planned | Dedicated project and token validation |
| Tenant isolation / RLS | MVP foundation | Planned | Membership model and negative tests |
| PDF/DOCX upload | MVP | Planned | Storage decision and limits |
| Page-aware extraction | MVP | Planned | Parser evaluation |
| Clause segmentation | MVP | **Done (M2-A)** | Deterministic rules baseline `m2a-rules-2`; held-out exact F1 1.000 |
| Clause classification | MVP research | **Done — baseline only (M2-A)** | Keyword rules, accuracy 0.983 held-out; TF-IDF is the proposed next stage |
| Hybrid retrieval | MVP research | Planned | Baselines, embeddings, pgvector |
| Evidence-backed risk findings | MVP | **Implemented, NOT COMPLETE (M3-B + M3-B-R1, 2026-11-20)** | Risk rubric (provisional) and evidence verifier (M3-A). M3-B: `m3b-rules-1`, migration 009, persistence gate, analysis APIs, viewer surface; TEST gate recall 0.590 vs ≥0.60 and `payment_terms` FDP 0.333 vs ≤0.30 — both bars fail; safety invariants all 0. See the M3-B completion report and `docs/m3/09`–`14`. M3-B-R1: `m3b-rules-2`, fresh corpus `m3b-r1-eval-1`; fresh TEST gate overall bars pass (end-to-end precision 0.870, recall 0.783, FDP 0.130; gold 0.965/0.908) but per-category FDP fails end-to-end on `termination_rights` 0.467 and `payment_terms` 0.375 (bar ≤0.30), 10/14 FPs upstream classifier mislabels; safety invariants all 0. See the M3-B-R1 completion report and `docs/m3/15`–`17`. D-10 review still OPEN. Founder decision owed: classifier-scoped fix round on a second fresh corpus, a bar revision, or otherwise. **M3-B-R2 built 2026-11-20 — verdict PASS** (see line 10 / report): `m2c-rules-2` + `m3b-rules-3`, fresh corpus `m3b-r2-eval-1`; TEST e2e P 0.889 / R 0.723 / FDP 0.111, worst per-category FDP 0.250, all bars pass; branch `work/m3b-r2` @ `afe1658`, draft PR #2, CI run 44790099313 success.  STOP after R2 — no merge without founder approval. **M3-B MERGED 2026-11-21 01:43 PKT:** PR #2 merged into `main` @ `0e97b68` (CI run 44813484946 success); PR #1 superseded via ancestry. **M3-C AUTHORIZED 2026-11-21 01:38 PKT and built 2026-11-21 — verdict NOT COMPLETE** (see line 10 / report): `m2c-rules-3` + fresh corpus `m3c-eval-1`; TEST e2e P 0.902 / R 0.808 / FDP 0.098, worst per-category FDP 0.400 (`confidentiality_survival`, bar ≤0.30); structural gate passes; branch `work/m3c` @ `ae8b62e` (final head; CI run 44835988806 success on `ae8b62e`; run 44834936198 success on intermediate head `262ef28`), draft PR #3 (DO NOT MERGE). STOP after M3-C — no merge without founder approval. |
| Clause dependency graph | MVP research core | Planned | Relationship taxonomy and evidence |
| Human review decisions | MVP | Planned | Auth and immutable output model |
| Report export | MVP | Planned | Review workflow and disclaimers |
| OCR | V2 | Deferred | Scanned-document evaluation |
| Editable playbooks | V2 | Deferred | Approved rule taxonomy/versioning |
| Contract comparison | V2 | Deferred | Stable version model |
| Pakistan-specific legal analysis | Later | Deferred | Primary sources and qualified legal review |
| External LLM APIs | Optional | Disabled by default | Explicit owner/privacy approval |

## 5. Active task and next steps

**Active phase:** M0 Gate 1 is complete (2026-11-17), Phase L1
(migration compatibility verification) is complete (2026-11-17),
Phase L2 (identity and security hardening) is complete (2026-11-18),
and Phase L3 (synthetic data and local backup discipline) is complete
(2026-11-18), and Phase L4 (M1 planning, docs only) is complete
(2026-11-18).
STOP — Gate 2 and M1 need separate founder approval.
A2 validation formally accepted (2026-11-18). M1 Step A3 authorized
only (2026-11-18). A3 validation submitted (2026-11-18); founder
accepted conditionally the same day and authorized completion of
A3: production-only audit, PostCSS override investigation, and
dependency pinning. **A3 COMPLETE (2026-11-18)** — pins committed
(see §5). Stop at A3; do not begin the remaining M1 implementation
steps without explicit founder authorization.

M0 delivered, with evidence in the completion report
(`~/workspace/your_files/pactscope-m0-completion-report-2026-11-17.md`):

1. Private repo, pinned stack, CI (advisory — branch protection is
   unavailable on GitHub Free private repos).
2. Separate local PostgreSQL 16 cluster (port 5433) with pgvector 0.6.0;
   PayableFix cluster untouched.
3. Alembic 001 (foundation tables + RLS) and 002 (RLS recursion fix);
   upgrade/downgrade cycle verified.
4. Local-only JWT stub; tenant isolation tested at DB and API level.
5. Next.js sign-in + dashboard shells with DESIGN.md tokens (contrast
   verified ≥ 4.5:1 for all text pairs).
6. Idempotent synthetic seed; full local verification gate passed.

Phase L1 delivered, with evidence in the Phase L1 report
(`~/workspace/your_files/pactscope-l1-completion-report-2026-11-17.md`):

1. Migration 004 moves the RLS membership helper to the controlled
   `private` schema (`private.is_member`, `private.current_user_id`),
   with the safe order create → re-point all ten policies → verify
   via `pg_policy` → only then drop `auth.is_member`.
2. Migrations 001–003 carry fail-closed guards for Supabase-managed
   databases (001's stub block is a founder-approved documented
   amendment; 002's whole upgrade and 003's statements are skipped
   on managed databases; all downgrades refuse there).
3. Compatibility tests C1 (local), C2 (Supabase-shaped scratch),
   C3 (local downgrade/upgrade round-trip), three guard fail-closed
   cases, and a ten-policy before/after comparison — 8 new tests,
   backend suite 33/33, frontend 5/5, Playwright 4/4.
4. RLS execution context corrected in the docs: policies run with
   the privileges of the querying user; the SECURITY DEFINER helper
   is the mechanism.

Next (only on founder approval): L4 (M1 planning, docs only); Gate 2
(hosted Supabase project/auth/storage) remains deferred under
decision P0-E; then M1 (upload-to-page-viewer vertical slice).

Phase L3 delivered, with evidence in the Phase L3 report
(`~/workspace/your_files/pactscope-l3-completion-report-2026-11-18.md`):

1. Synthetic corpus (3 organisations, 4 users, 3 contracts, 5
   versions, 19 pages, 11 audit events): NDA, master services
   agreement, supply agreement; deterministic ids, idempotent seed,
   SHA-256 manifest, tenant isolation verified over corpus data.
2. Retention: 30-day cleanup for temporary synthetic records, baseline
   fixtures always preserved, dry-run by default, guarded to
   PactScope databases only (name pattern + live schema-marker probe).
3. Local backup/restore drill, three domains reported separately:
   (A) `pg_dump` restore into a scratch database — migration version,
   counts, and tenant isolation verified; (B) auth users recreated
   from the seed sources after deleting the restored copy's users, a
   recreated user authenticates and sees only its own organisation;
   (C) corpus fixtures verified by SHA-256, missing/corrupted
   reported. Backups in gitignored `backups/`, max 30 days / 10 files,
   no credentials in any report or log.
4. Permanent regression test (L3-5): the API's own engine connection
   is asserted to be `pactscope_app` with neither superuser nor
   `BYPASSRLS` — the test the L2 fixture flaw needed.
   Backend suite 95/95, frontend 5/5, Playwright 4/4. No migration in
   L3; no new dependency.

Phase L4 delivered, with evidence in the Phase L4 report
(`~/workspace/your_files/pactscope-l4-completion-report-2026-11-18.md`):

1. Complete M1 planning package in `docs/m1/` (README + 9 documents):
   M1 architecture, secure upload/storage design, extraction design
   with a verified library comparison, database + migration 005
   proposal, UX/UI specifications, preliminary clause taxonomy and
   risk rubric (drafts for M2–M5 only), test strategy with 45
   measurable acceptance criteria (43 at L4; +2 for subprocess
   worker crash and cleanup, AC-44/AC-45, added in A3), M1 execution checklist, and
   outstanding decisions + risk register (13 open decisions, 11 risks).
2. Library research verified against primary sources on 18 Nov 2026:
   pypdf 7.1.0 (BSD-3-Clause) recommended for PDF extraction,
   python-docx 1.2.0 (MIT) for DOCX, python-magic + hand-rolled
   checks for file-type validation, react-pdf 11.1.0 (fallback
   10.5.0) for the viewer. PyMuPDF excluded — AGPL-3.0 (Artifex
   server-use position verified); ClamAV deferred to pre-hosting.
3. DOCX page-model correction: a DOCX has no pages, so M1 stores
   each DOCX version as a single `document_pages` row (page 1) with
   flowing text; no synthetic page breaks are invented. The L3
   corpus MSA "5 pages" are logical text pages, not rendered pages.
4. Migration 005 proposed (not written or applied): `extraction_metadata`
   JSONB on `document_versions`, CHECK constraints on the extraction
   status/quality value sets, seed-value remap (`complete → ready`,
   `pending → queued`). No new table, no new index, no RLS change.
5. No code, migration, schema change, or new dependency in L4.
   L4 planning only, per the founder's authorization. M1 needs
   separate explicit approval; the M1 founder gates are A2 (library
   stack) and I4 (completion).

A2 validation submitted (2026-11-18), with evidence in the A2 report
(`~/workspace/your_files/pactscope-a2-validation-report-2026-11-18.md`):

1. Backend library stack validated on 15 synthetic fixtures in a
   scratch venv: pypdf 7.1.0 (BSD-3-Clause), python-docx 1.2.0 (MIT),
   python-magic 0.4.27 (MIT); pip-audit clean (no known
   vulnerabilities); all Python licences permissive. Encrypted files
   rejected without decryption; malformed files raise catchable
   errors; oversized rejected before parsing; ZIP bomb caught; DOCX
   page model confirmed (no page numbers in python-docx); extraction
   deterministic (identical SHA-256).
2. Two corrections the founder must decide: the ZIP ratio bound
   (10x) rejects every legitimate DOCX (measured 22.6x on a
   one-paragraph document) — proposed correction 100x (legitimate
   ~24x, bomb 1,015x); the 60 s extraction budget is NOT forcibly
   enforceable in-process (cooperative between pages only; a single
   pathological page measured 9.8 s) — forcible only at a subprocess
   boundary.
3. Frontend validated in a scratch Next.js app (next 15.5.29, react
   19.1.0): react-pdf 11.1.0 (MIT) + pdfjs-dist 6.5.438 (Apache-2.0);
   build exit 0, Playwright 2/2; worker loads locally, zero external
   requests; corrupt PDF shows an accessible error + text fallback.
   Two implementation corrections: `next/dynamic` `ssr: false` must
   live in a client wrapper, and `<Document>` needs `suspense={false}`
   or an error boundary.
4. RLS/tenant-isolation preservation: backend suite fresh 95/95
   (0 failures); migration 005 proposal touches only public-schema
   tables and no policy expression references its columns; migration
   005 is NOT applied.
5. Unresolved: `npm audit` could not run on this VM (registry proxy
   denies the audit endpoint; OSV unreachable) — no vulnerability
   data for the JavaScript tree; the audit must run where registry
   access works before final pin acceptance. react-pdf 10.5.0
   untested fallback.
6. No code, migration, schema change, or new dependency in A2
   validation. Validation ran in scratch directories outside the
   repo; the repo tree is clean at commit 506c586.

A3 validation submitted (2026-11-18), with evidence in the A3 report
(`~/workspace/your_files/pactscope-a3-verification-report-2026-11-18.md`):

1. Founder accepted A2 and authorized M1 Step A3 only (2026-11-18):
   D-01–D-09 and D-11–D-13 approved, D-10 deferred; ZIP ratio bound
   corrected to 100× (other ZIP limits unchanged, enforced on actual
   decompressed bytes); extraction in a separate subprocess
   (parent-enforced 60 s deadline, SIGTERM then SIGKILL, concurrency
   2 workers, no DB credentials in workers); react-pdf 11.1.0
   preferred conditionally on a successful `npm audit`.
2. JS audit ran in GitHub Actions (the VM registry proxy denies the
   audit endpoint) against the exact minimal-diff lockfile (repo web/
   + react-pdf only; 20 packages added, 0 removed, 0 changed):
   **19 vulnerabilities (2 moderate, 15 high, 2 critical)** — all in
   pre-existing packages (vitest/tinypool/picomatch dev tooling;
   next's nested postcss 8.4.31), zero from react-pdf 11.1.0 or
   pdfjs-dist 6.5.438. All fixes are breaking majors only (vitest
   5.1.0, next 16.4.6, eslint-config-next 14.2.35). Findings submitted
   for founder review; dependency pins HELD pending his ruling.
   Audit runs 44253542317 (first tree) and 44253924241 (exact
   lockfile); audit branch deleted after capture; artifact upload
   unavailable (account Actions artifact storage quota hit — the
   audit record is the workflow log).
3. Design docs updated for the approved decisions (100× ratio,
   subprocess design, AC-44/AC-45 worker crash and cleanup, 45
   acceptance criteria, D-07/D-12 rewritten, decision log marked
   Approved). No code, migration, schema change, or new dependency
   in the repo; migration 005 NOT applied.
4. Python pins validated in scratch (fresh venv from the proposed
   lockfile: pypdf 7.1.0, python-docx 1.2.0, python-magic 0.4.27,
   reportlab 5.1.0 test-only, lxml 6.1.3, pillow 13.0.0): backend
   suite 95/95, ruff check + format clean, mypy clean. Web tree
   validated in scratch (exact minimal-diff tree): `npm ci` exit 0,
   typecheck exit 0, lint exit 0, vitest 5/5, production build exit 0.
   Proposed lockfiles are ready to land once the founder rules on
   the JS findings.
5. Stop at A3 — do not continue M1, do not apply migration 005, no
   hosted resources, no PayableFix/CaseThread changes, $0,
   synthetic-data-only.

A3 COMPLETE (2026-11-18), with evidence in the A3 completion report
(`~/workspace/your_files/pactscope-a3-completion-report-2026-11-18.md`):

1. Founder decision (2026-11-18): conditional acceptance for
   local-only M1 development. No breaking upgrade to Next.js 16 or
   Vitest 5 at this stage. A3 completion authorized: production-only
   audit, PostCSS override investigation, dependency pinning.
2. Production-only audit (`npm audit --omit=dev`, CI run
   44298459881, exact proposed lockfile): **2 vulnerabilities
   (1 moderate, 1 high)** — only next's nested postcss 8.4.31 and
   next itself (via postcss). The other 17 findings are dev-only.
3. PostCSS override ADOPTED: narrow override
   `{ next: { postcss: "8.5.33" } }` in `web/package.json`.
   Lockfile change vs the un-overridden tree: exactly one entry
   removed (next's nested postcss 8.4.31, now deduped to the
   top-level 8.5.33). Verified in scratch and against the pinned
   repo files: `npm ci` 0, `npm ls postcss` 0, typecheck 0, lint 0,
   Vitest 5/5, production build 0, A2 React-PDF browser tests 2/2.
   CI audit of the override tree (run 44300199071): full audit
   **17 findings** (the 19 minus the two production findings),
   production-only audit **0 vulnerabilities**. No new findings.
   No `npm audit fix --force`, no lockfile re-resolution.
4. Dependencies pinned in the repo: Python pypdf 7.1.0, python-docx
   1.2.0, python-magic 0.4.27 (direct deps), reportlab 5.1.0
   (dev-only, test fixtures), lxml 6.1.3 + pillow 13.0.0
   (transitive, lockfile only); JS react-pdf 11.1.0 + pdfjs-dist
   6.5.438 + the postcss override. Existing dependency versions
   preserved wherever practical (the only lockfile changes are the
   additions and the one removed nested postcss entry).
5. Accepted vulnerabilities (conditional, local synthetic-only)
   documented in `docs/SECURITY.md` §8 with a per-advisory
   mitigation register (17 dev-only findings); the two
   production-tree findings were eliminated by the override, not
   accepted. The tree is NOT described as vulnerability-free or
   security-cleared. Framework upgrades (vitest 5, next 16)
   recorded as security-maintenance work to revisit before any
   public deployment. CI hardened: `permissions: contents: read`
   in `ci.yml`; CI runs only the repo's own tests with ephemeral
   CI-only credentials (see SECURITY.md §8.4).
6. Final validation against the pinned files: backend **95/95**,
   ruff check + format clean, mypy clean (38 files), `pip-audit`
   clean ("No known vulnerabilities found"); frontend `npm ci` 0,
   typecheck 0, lint 0, Vitest 5/5, production build 0, Playwright
   4/4 against the live API + seeded dev DB.
7. No code, migration, schema change, or new runtime behaviour in
   A3; migration 005 NOT applied; no M1 implementation begun.
   Stop at A3.

Phase L2 delivered, with evidence in the Phase L2 report
(`~/workspace/your_files/pactscope-l2-completion-report-2026-11-18.md`):

1. `organization_ids` fix: the verified user context is set before
   the membership query (shared `_load_current_user` helper); five
   regression tests, principal test demonstrated failing before the
   fix and passing after it. No migration; RLS policies unchanged.
2. Supabase-compatible JWT verifier (`app/auth/supabase.py`, ES256
   only, fixed issuer/JWKS URL from settings, 10-minute JWKS cache
   with one rotation refetch, no HS256 fallback, no secrets in logs),
   tested against a real local mock JWKS endpoint — 26-test matrix.
   Not wired into any route; route wiring is a Gate 2 step.
3. Negative identity battery (17 tests): forged/tampered/expired/
   unknown-user tokens, cross-tenant 404s without data leak, and
   transaction-context leakage prevention (commit, rollback, pooled
   checkout, sequential requests).
4. Test-harness fix found in L2: the migration fixture had left
   `DATABASE_URL` on the superuser URL, so the API suite ran the app
   as `postgres` (RLS bypassed). The fixture now restores the
   app-role URL; the full suite passes as `pactscope_app`.
   Backend suite 81/81, frontend 5/5, Playwright 4/4.

M1 implementation complete (2026-11-18), with evidence in the M1
completion report
(`~/workspace/your_files/pactscope-m1-completion-report-2026-11-18.md`):

1. Authenticate → Upload PDF/DOCX → Validate → Store Privately →
   Extract Text → Display Document → Navigate Source Pages, local-only,
   synthetic-only. Migrations 005 (extraction_metadata + CHECKs, seed
   remap) and 006 (four RLS write policies) verified on seeded scratch
   DBs first, then applied to dev/test.
2. New dependency python-multipart 0.0.34 (Apache-2.0, pip-audit clean).
   Four latent bugs found by the tests and fixed in the same change
   (ORM `auth.users` metadata, RLS write policies, tenant-context loss
   across commits, `STORAGE_READ_FAILED` fail-clean).
3. 45/45 acceptance criteria evidenced; backend 219/219, frontend
   21/21, Playwright 13/13; CI run 44364994049 success. AC-37 partial
   (21–100 pp performance unmeasured), AC-29 client-side-only abort
   coverage, AC-43 docs overstatement — all three carried into M2-A
   as §1 gaps. **M1 formally accepted 2026-11-18 23:37 PKT** as
   functionally complete, subject to those items; M2-A authorized the
   same message.

M2-A complete (2026-11-18), with evidence in the M2-A completion
report (`~/workspace/your_files/pactscope-m2a-completion-report-2026-11-19.md`):

1. M1 gaps closed first: 25/50/100-page deterministic fixtures +
   repeated benchmarks (AC-37 **Pass**: 21–100 pp p95 16.437 s,
   ≤20 pp p95 4.589 s, peak RSS ≤38.2 MB, 0 failures in 50 runs);
   server-observed mid-upload disconnect test (AC-29 **Pass**);
   AC-43 docs corrected (AC-43 **Pass**).
2. Deterministic clause-segmentation baseline (`m2a-rules-2`, stdlib
   only, no new dependency): headings/numbering/subclauses,
   hierarchy, unnumbered sections, tables, multiline and multi-page
   clauses; version-level `"\n"`-joined offset system with exact
   span reconstruction; migration 007 (`clauses` table, 17 RLS
   policies); clause API (`POST /documents/{id}/segment`,
   `GET /documents/{id}/clauses`, `GET /clauses/{id}`).
3. Provisional taxonomy v0.2 + annotation framework (`docs/m2/02`):
   definitions, inclusion/exclusion criteria, guidelines, synthetic
   examples + counterexamples, overlap/nesting/missing/ambiguous
   rules. Taxonomy stays provisional — D-10 (qualified reviewer)
   still open.
4. Evaluation dataset `m2a-eval-1` (8 contracts, 115 clauses,
   contract-level DEV 57 / TEST 58 split, independently specified
   expected boundaries); thresholds set before the final run;
   held-out TEST: segmentation exact F1 **1.000** (58/58),
   classification accuracy **0.983** (57/58), macro-F1 **0.946**,
   abstention **1.7%**. One error (`test-service-01-c15`
   renewal→term). Caveat recorded: DEV and TEST share one synthetic
   generator, so the headline measures generalization across
   same-generator contracts, not real-world drafting.
5. No frontend changes in M2-A; no TF-IDF, M3, embeddings, LLM,
   report generation, deployment, or hosted resources. **STOP at the
   M2-A gate** — the next stage needs explicit founder authorization.

M2-B complete (2026-11-19), with evidence in the M2-B completion
report (`~/workspace/your_files/pactscope-m2b-completion-report-2026-11-19.md`):

1. Independent evaluation (§1): separately authored corpus `m2b-eval-1`
   (7 contracts, 115 clauses, all 21 labels; generator independence
   documented in `docs/m2/03` §12.3); frozen `m2a-rules-2` run once —
   segmentation exact F1 **0.835** (P 0.945 / R 0.748), classification
   accuracy **0.907** (78/86), macro-F1 **0.929**, abstention **1.1%**
   (1/91). All four M2-A reference bars pass; the drop from the
   same-generator headline (F1 1.000 → 0.835) is concentrated in
   lettered sections (consult, 0/18) and title-case unnumbered
   headings (8 clauses); the four handled schemes score 71/71 exact.
2. TF-IDF baseline (§2–§3): `m2a-tfidf-1` (scikit-learn 1.9.1,
   BSD-3-Clause, pip-audit clean; TF-IDF word n-grams (1,2) +
   multinomial LogisticRegression, C=2.0, class_weight balanced,
   seed 42; trained on the 57 DEV clauses only; `assignment` /
   `renewal` have zero training support and cannot be predicted).
   On TEST: accuracy 0.914 / macro-F1 0.837; on `m2b-eval-1`:
   0.895 / 0.841 — against rules 0.983 / 0.946 and 0.907 / 0.929.
   TF-IDF fixes all 8 rules errors on `m2b-eval-1` but makes 9 of
   its own. Under the §5.4 abstention rule it abstains on 100% of
   predictions (max confidence 0.477 / 0.444); under its own 0.15
   threshold, 10.3% (TEST) / 48.4% (m2b). Verdict **INCONCLUSIVE**
   (pre-written rule, `docs/m2/06` §2.2) — rules classifier
   `m2a-rules-2` retained; TF-IDF activation NOT proposed.
   Production API unchanged.
3. Structural integrity (§4): parent-clause invariant enforced at
   the service layer (`clause_service.validate_parent_links`;
   no migration 008 — single write path, trigger deferred until
   a second write path exists); cross-version / cross-tenant /
   dangling parents rejected (422, rolled back); page text
   byte-identical through segmentation; M2-A abstention denominator
   corrected 1/57 → 1/58 (`docs/m2/03` §12.6; rate 1.7% unchanged).
4. Expert review (§5): package in `docs/m2/05` (taxonomy v0.2,
   definitions, examples, counterexamples, boundary cases,
   annotation guidance, disagreements, findings F-01–F-11 as open
   questions, blank review record + sign-off). D-10 still OPEN —
   no reviewer named, taxonomy stays provisional, never described
   as legally validated.
5. Regression evidence: backend **305/305** (271 M2-A + 34 new;
   0 skipped with both gate variables set), ruff + mypy clean,
   pip-audit clean, frontend typecheck/lint clean, Vitest **21/21**,
   production build passes, Playwright **13/13** (final run, warm
   servers, quota window open; earlier cold-start failures + quota
   429 diagnosed as environment — see report §6).
   **STOP at the M2-B gate** — M3, hosted Gate 2, and deployment
   need explicit founder authorization.

M2-C complete (2026-11-19), with evidence in the M2-C completion
report (`~/workspace/your_files/pactscope-m2c-completion-report-2026-11-19.md`):

1. Independent evaluation controls (§1): `m2a-rules-2` frozen hash
   re-verified unchanged (`8175e735…26d24`) before any rule change;
   third corpus `m2c-eval-1` (8 contracts, 118 clauses, all 21
   labels; Australian parties, AUD, 2028 dates, NSW law; DEV 60 /
   TEST 58 at contract level); frozen baseline run once —
   `m2a-rules-2` on TEST exact F1 **0.706** (P 0.818 / R 0.621),
   accuracy 0.833, macro-F1 0.815, completeness **0.517** (30/58);
   DEV F1 0.660 (below the bar — DEV is diagnostic, thresholds
   apply to the held-out TEST split per `docs/m2/03` §6).
   `m2b-eval-1` relabelled previously examined once used for
   development; only `m2c-eval-1` TEST is untouched.
2. Segmentation hardening (§2): `m2c-rules-1` (stdlib only) —
   lettered headings, title-case unnumbered headings, section-body
   clauses, nested parents; frozen `m2a-rules-2` path kept runnable
   (version parameter; default stays frozen so baselines reproduce
   exactly; service passes the active version explicitly).
   Untouched TEST: exact F1 **1.000** (58/58), accuracy 0.931,
   macro-F1 0.936, abstention 0.017, completeness **0.931**
   (54/58) — all bars pass with margin. No segmentation regression
   anywhere (old TP sets are subsets of new TP sets; zero missed
   and zero extra segments on every dataset/split); `m2b-eval-1`
   0.835 → 1.000, `m2a-eval-1` TEST unchanged (same single
   renewal→term error). One newly visible wrong label
   (sponsorship c12 `other`→force_majeure) and one worsened
   per-class metric (force_majeure precision 1.00 → 0.67) are
   documented; three TEST wrong labels persist (payment→delivery
   ×2, indemnity→liability_cap).
3. Clause viewer (§4): read-only panel in the existing viewer
   (ordinal list, provisional labels + confidence words,
   clause→source-page navigation, exact-span `<mark>` highlight in
   the extracted text — no PDF text-layer highlight claimed,
   multi-page ranges, DOCX without invented pages, `other`/low
   surfaced, keyboard + responsive, both warning lines); existing
   clause APIs only, no new endpoints, no editing workflows.
4. Structural integrity (§5): parent-invariant tests 7 → 17
   (nested hierarchy, cycles, cross-version/contract/tenant,
   re-segmentation, page-text immutability); service-layer
   validation re-examined and held sufficient — **no migration
   008** (single write path; a trigger would protect only
   credential-holding direct writers, not superuser); residual
   limitation documented with empirically verified audit queries
   (`docs/m2/01` §13, `docs/DATABASE.md`, `docs/SECURITY.md`).
   Integration fix: `POST /segment` now returns the active
   version (`m2c-rules-1`) — the route had returned the frozen
   constant while rows carried the active one; two stale test
   assertions updated to the intended version.
5. TF-IDF / expert review (§6): TF-IDF NOT activated or retrained
   (M2-B comparison tests pass unchanged); D-10 still OPEN, no
   taxonomy finding in M2-C, taxonomy stays v0.2 provisional.
6. Regression evidence: backend **337/337** (305 M2-B + 32 new;
   0 skipped with all three gate variables set), ruff + mypy
   clean, pip-audit clean, frontend typecheck/lint clean, Vitest
   **36/36**, production build passes, Playwright **18/18**
   (13 existing + 5 new clause-panel, first run).
   **STOP at the M2-C gate** — M3, hosted Gate 2, and deployment
   need explicit founder authorization.

## 6. Initial ingestion milestone acceptance checklist

- [ ] Backend starts successfully from a clean setup.
- [ ] User can upload a valid PDF.
- [ ] User can upload a valid DOCX.
- [ ] Unsupported and mismatched file types are rejected.
- [ ] Upload size/resource limits are enforced.
- [ ] Original files are private and unauthorized access is denied.
- [ ] SHA-256 is generated and stored.
- [ ] Page-level text is extracted with page references.
- [ ] Partial/empty/scanned extraction is clearly marked.
- [ ] Five synthetic test documents of different structures pass the agreed checks.

## 7. Blockers and risks

| Risk / blocker | Impact | Mitigation |
|---|---|---|
| Unapproved provider region/retention | Confidentiality and compliance risk | Resolve before real contract uploads |
| Dataset license uncertainty | Research and redistribution risk | Verify terms and document provenance |
| CPU model performance | Slow or unusable analysis | Start with classical ML/small embeddings; benchmark early |
| Poor PDF extraction | Missing/incorrect evidence | Page quality indicators, parser tests, OCR deferred |
| Legal taxonomy ambiguity | Unreliable labels/findings | Co-design taxonomy with qualified reviewers |
| Prompt injection in contracts | Unsafe model behavior | Treat text as untrusted; no model tools/actions |
| Tenant leakage | Critical confidentiality incident | RLS + API checks + cross-tenant negative tests |
| Free-tier/provider limits change | Deployment instability | Keep boundaries; verify current limits before reliance |
| Over-scoped FYP | Delayed or weak delivery | Vertical slices; cut deferred scope before core quality |
| No legal reviewer available | Weak validation | Identify reviewer early; report limitations transparently |

## 8. Change control

Any change to scope, stack, database, security, or external data flow must be recorded in `MEMORY.md` and, where architectural, in `ARCHITECTURE.md`. Do not mark work complete without a commit, relevant test output, and updated documentation.

# F-19 Workstream D — M3 Integration-Audit Close-Out (A-01–A-24)

**Workstream:** D (M3 integration-audit close-out, A-01–A-24)
**Branch:** `work/m3-closure-hardening-d` (worktree `~/workspace/pactscope-f19-d`)
**Base:** `main` @ `14a7b24` (F-18 merge `f5371ac` + doc follow-up `14a7b24`)
**Date:** 2026-11-23
**Authorization:** Founder decision F-19 (Option A approved, M3 closure-hardening package).
Verification-only workstream — no production code changes in this round.

## 0. Method and evidence basis

- **Starting point, not a restart.** This close-out re-verifies the EXISTING A-01–A-24
  checklist from the master tracker
  (`~/workspace/your_files/pactscope-m3c-m8-master-tracker-2026-11-22.md` §3) and the
  F-18 merge close-out table (2026-11-23, merged tree `main` @ `f5371ac`). Every item
  below was checked again against the CURRENT code/docs in this worktree by reading
  the cited file:line, not by trusting the prior verdict.
- **What counts as fresh evidence.** A code/doc read in this worktree (file:line
  cited), plus the post-merge verification suite run on `f5371ac` (backend 1286
  collected / 1262 passed / 0 failed / 0 errors / 24 skipped, exit 0; frontend
  typecheck 0 / lint 0 / Vitest 73/73 / build 0; Playwright 36/36; remote CI run
  45156916297 SUCCESS — F-18 merge report §8). That suite evidence transfers to
  this worktree because `git diff f5371ac 14a7b24 --stat` is exactly 2 doc files
  (`docs/MEMORY.md`, `docs/PLAN.md`, 4 insertions / 2 deletions); no production,
  test, or harness file differs between the merged tree and this worktree's base.
- **No test runs by this workstream.** Per the brief the coordinator runs the full
  suite; this workstream did NOT run it. One targeted read-only attempt was made
  (`pytest tests/unit/test_upload_validators.py` in this worktree): it errored at
  session setup — `RuntimeError: DATABASE_URL is not set; cannot run migrations`
  (`backend/migrations/env.py:32`), because this worktree has no `.env` and the
  session fixture applies Alembic migrations to the test DB. No test was executed
  by this workstream; no test outcome is claimed from it. Nothing was written to
  any database.
- **No frozen TEST gate was re-run.** `m3c-r3-eval-1` TEST is SPENT (gate 12/12 PASS,
  2026-11-23, run 1 authoritative). Gate numbers below are cited from the R3
  completion report / F-18 merge report, never re-derived.
- **Other F-19 workstreams: nothing credited.** At the time of writing, the
  coordinator branch `work/m3-closure-hardening` and the sibling branches
  `work/m3-closure-hardening-a`, `-b`, `-e`, `-f` are all at `14a7b24` with
  **0 commits ahead** (`git log --oneline 14a7b24..<branch>` empty for each). No
  F-19 change from any other workstream exists yet to verify, so no item below is
  closed on the strength of another workstream's work. Anything a sibling
  workstream later changes is marked **"pending verification against the
  integrated branch"** in §2.
- **Acceptance rule applied.** No GAP below is marked accepted. The founder has NOT
  granted blanket acceptance of existing limitations. The only acceptance basis in
  scope is the F-18 acceptance of D-11 as documented non-blocking tech debt
  (tracker §4, D-11 disposition update 2026-11-23), which covers only the A-16
  scope note, not the A-13/A-14/A-18/A-19/A-24 gaps or A-20/A-21/A-23. Every other
  open item is marked **"acceptance NOT granted — founder decision required"**.
- **Owners** use roles only (Founder, Coordinator, F-19 workstream, M4/M5 milestone
  owner, TBD). No named person is invented.

## 1. Summary counts

| New status | Count | Items |
|---|---|---|
| VERIFIED | 16 | A-01, A-02, A-03, A-04, A-05, A-06, A-07, A-08, A-09, A-10, A-11, A-12, A-15, A-16, A-17, A-22 |
| VERIFIED WITH GAP | 5 | A-13, A-14, A-18, A-19, A-24 |
| GAP | 3 | A-20, A-21, A-23 |
| **Total** | **24** | |

**Net change vs the F-18 merge close-out (2026-11-23): none.** The tally is
identical (16 / 5 / 3). No item changed status in this round: the 16 verified items
still hold on the current tree, and every previously recorded gap is still present
in the code exactly as recorded — each was re-confirmed by a fresh read below
rather than carried forward on trust. **Zero items were closed by this round's
other workstreams** (none has landed a commit yet; see §0 and §2).

**Items closed with evidence by this workstream:** none newly closed — this round
re-verified rather than fixed. The 16 VERIFIED items are re-confirmed closed
against `14a7b24` with the fresh evidence cited in the table.

**Items needing a founder acceptance decision:** A-13, A-14, A-18, A-19, A-24
(accept the gap as a limitation, or order the fix), A-20/A-21 (confirm the by-design
M5 deferral stands), A-23 (accept nondeterministic FN ordering, or order the
determinism fix). A-14 additionally needs the D-10 qualified-reviewer appointment
before any calibration claim can ever be made. See §3.

## 2. A-01–A-24 close-out table

Columns: item · prior status (F-18 merge close-out, 2026-11-23) · fresh evidence
(read in this worktree @ `14a7b24` unless stated) · new status · owner ·
recommended disposition.

| Item | Prior status | Fresh evidence (file:line / log / test) | New status | Owner | Recommended disposition |
|---|---|---|---|---|---|
| A-01 Upload validates before storage | VERIFIED | `backend/app/services/validators.py:19-42` — `ALLOWED_MIMES` {PDF, DOCX}, extension→MIME map, hand-rolled content-signature check (libmagic second opinion only, `:10-12`); `:30-33` ZIP bounds 100× / 100 MiB total / 50 MiB entry / 1,000 entries; `:48` `ValidationError(status_code, code, message)` plain-language first-failure-wins. Test file `backend/tests/unit/test_upload_validators.py` present; its 13 tests were in the post-merge suite (1262 passed, 0 failed on `f5371ac`). No upload-path change since. | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-02 Private storage, dedup, 409 | VERIFIED | `backend/app/services/storage.py:5,33,58` — opaque keys, never exposes a path. `backend/app/services/ingestion.py:147,180,202` — duplicate check under contract-row lock; idempotent re-upload returns the existing version; `:216` 409 on concurrent duplicate; `:526-534` failed-version retry 409 otherwise. In post-merge suite. | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-03 Extraction subprocess | VERIFIED | `backend/app/workers/extract.py:5,11` (worker entry, parent-enforced timeout); `backend/app/services/ingestion.py:334-365` — `subprocess.Popen([sys.executable, "-m", "app.workers.extract", ...], start_new_session=True, env={PATH, PYTHONPATH} only, stdout/stderr DEVNULL)`; `proc.communicate(timeout=settings.extraction_timeout_seconds)`; on timeout `os.killpg(SIGTERM)` → grace → `os.killpg(SIGKILL)`; nonzero return → crashed code, never success. `backend/app/core/config.py:72-74` — timeout 60 s, kill grace 5 s, max RSS 512 MiB. Standing residual (NOT verdict-changing, as before): worker is NOT OS-sandboxed, same UID as API — M6-02, unchanged. | VERIFIED | Coordinator (standing guard); M6 milestone owner for the sandbox residual (M6-02) | Close as verified. Sandbox residual stays open under M6-02; no F-19 action. |
| A-04 Page-aware extraction, empty/scanned marked | VERIFIED | `backend/app/models/tables.py:179-180` — `ck_document_pages_extraction_quality` CHECK over `('good','partial','empty','needs_ocr','failed')`. Viewer `web/src/app/contracts/[id]/documents/[versionId]/page.tsx:42,44,120,310` — `partial` / `needs_ocr` banners render from `extraction_quality` / `extraction_status`. Upload-viewer 9/9 inside post-merge Playwright 36/36. | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-05 Layout-aware extraction | VERIFIED | `backend/app/services/extraction.py:60-61` — `LAYOUT_PARAGRAPH_GAP_RATIO = 1.4`, `LAYOUT_PARAGRAPH_GAP_MIN_EXTRA_PT = 4.0` (matches the specified rule). `PIPELINE_VERSION = "m3c-extraction-1"` (`extraction.py:37`). Determinism evidence as recorded (`docs/m3/28`; double-extraction SHA-256 identical on 7 fixtures, M3-C report §4); R3 gate segmentation exact F1 0.998 (cited, not re-run). | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-06 Exact clause boundaries | VERIFIED | `backend/tests/integration/test_clauses.py:105-112` — span reconstruction asserted live: `assert clause.text_content == joined[clause.start_char:clause.end_char]`, multi-page clause start/end pages asserted. R3 gate segmentation exact F1 0.998 TEST, targeted family 0.995 (cited from R3 completion report §10, not re-run). | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-07 Frozen versions selectable | VERIFIED | `backend/app/services/segmentation.py:281` — `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-7"`; `:283-291` `KNOWN_CLASSIFIER_VERSIONS` 8-tuple (v1–v7 + active); `:3064` unknown version rejected. Frozen-reproduction test files present for every version: `backend/tests/unit/test_segmentation_m2c.py`, `_r2`, `_r4`, `_r5`, `_r6`, `_r7` — all in the post-merge suite (1262 passed, 0 failed). | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-08 No unsupported finding as verified | VERIFIED | `backend/app/services/analysis.py:3,54-60,393-407,611` — verify-before-persist gate: every span verified with `verify_evidence` before persistence; failures write a `rejected_verification` outcome row + content-free metadata, never a finding. Gate evidence (cited): rejection 0.000 (0/229 attempted), incorrectly-verified refs 0. | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-09 Exact source text per finding | VERIFIED | `backend/app/models/tables.py:220-221,269-270` — `evidence_spans` `start_char >= 0` and `end_char > start_char` CHECKs, columns NOT NULL per model; `:204` span reconstructs from concatenated text. Span self-consistency tests in post-merge suite; gate re-verification 0/229 rejected (cited). | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-10 Version provenance | VERIFIED | `backend/app/models/tables.py:440,472-475` — `risk_findings` carries `rule_id`/`rule_version`/`taxonomy_version`/`rubric_version`/`classifier_version` (all NOT NULL). `backend/app/services/risk_rules.py:76` — `RULE_SET_VERSION = "m3b-rules-4"`; `segmentation.py:281` classifier `m2c-rules-7`. UI diagnostics line renders live versions: `web/src/components/candidates-panel.tsx:660` — `Rule set {run.rule_version} · Classifier …`. | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-11 Re-segmentation staling | VERIFIED | `backend/app/models/tables.py:381-388,421-431` — `candidate_status` CHECK (`proposed/verified/rejected/uncertain/stale…`), `invalidation_reason` CHECK (`RESEGMENTED/B…`), and the tie `(candidate_status='stale') = (invalidation_reason IS NOT NULL)`. Gate scenario stale-as-current 0 (cited); Playwright re-segmentation journey passes in post-merge 36/36. | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-12 Rules fire only on correctly labelled text | VERIFIED | Gate assertions in code: `backend/tests/evaluation/test_m3c_r3_eval.py:930-937,949-956` — the 12 bars asserted (overall P ≥ 0.80, R ≥ 0.60, FDP ≤ 0.20, per-category FDP ≤ 0.30, CS recall ≥ 0.80, indemnity recall ≥ 0.90). Gate results (cited, TEST SPENT, not re-run): gold P=R=F1 1.000 (201/201); e2e attribution FP 0 upstream / 0 rule, FN 2 upstream / 0 rule (R3 §10). | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-13 Uncertainty recorded per outcome | VERIFIED WITH GAP | Mechanism RE-VERIFIED: abstain codes in code — `backend/app/services/risk_rules.py:70-71` (new reason A-08: CS-01 abstains when no clause qualifies, instead of pairing wrongly), `:993` `_abstain(...)`, `:1311-1364` A-01/A-02 abstentions; `backend/tests/unit/test_x03_uncertainty.py` + `test_x03_persistence.py` present; A-08 referenced in `backend/tests/unit/test_risk_rules.py`. Diagnostics separate per-category counts — `backend/app/services/analysis.py:904-916` `_summary()` stores `candidates` / `rejected_verification` / `abstentions` per category only. **GAP RE-CONFIRMED: no per-reason abstention counts anywhere** — `_summary()` has no per-reason field; grep over `backend/tests/evaluation/*.py`, `backend/app/ml/*.py`, `analysis.py` finds only a generic `abstention_count` helper (`comparison_helpers.py:56`) and per-category totals, no A-01/X-02 vs A-01/X-03 vs other breakdown for the natural run. R3 §10.4/§16 item 7 says the same. | VERIFIED WITH GAP | F-19 Workstream B (D-05 / M3C-06 / PQ-03 harness + UI reporting) | Hold open. Fix belongs to Workstream B in this F-19 round; **pending verification against the integrated branch** — this workstream verified nothing of B's yet (B at `14a7b24`, 0 commits ahead). Acceptance NOT granted — founder decision required if B does not close it. |
| A-14 Calibration honest | VERIFIED WITH GAP | Label discipline RE-VERIFIED: `backend/app/services/segmentation.py:217` — "Confidence is a deterministic uncertainty score, NOT a probability"; `backend/app/models/tables.py:380-381` — "deterministic uncertainty label, never a probability"; `docs/RULES.md:79` — "Do not call uncalibrated confidence scores probabilities." **GAP RE-CONFIRMED: bands uncalibrated, agreement unmeasured** — `docs/m2/02-taxonomy-annotation.md:1202` (§5.3 bands uncalibrated); `docs/m2/05-expert-review-package.md:136,241` (F-03/B-09: bands high 0.80–1.00 / medium 0.50–0.79 / low <0.50 uncalibrated by design; inter-annotator agreement unknown; expected confidences 0.9/0.7/0.3 are annotation metadata, not measured agreement). No calibration measurement exists anywhere in the tree. | VERIFIED WITH GAP | Founder (D-10 qualified-reviewer appointment) / M7 milestone owner (measurement, M7-07) | Hold open. No F-19 workstream closes this (needs a qualified reviewer + annotator agreement measurement, M3C-18 / S-02). Acceptance NOT granted — founder decision required; do NOT present bands as calibrated. |
| A-15 No cross-tenant exposure | VERIFIED | `backend/tests/integration/test_migration_010.py:56,168` — `EXPECTED_34` policy set asserted against the live DB. Post-merge verification (cited): 34 RLS policies, 0 lacking `private.is_member`, 0 UPDATE on `clauses`, gate leakage 0. (Raw `CREATE POLICY` statement count across migration files is 56 — drops/recreates across versions — so the count is evidenced by the `EXPECTED_34` test + post-merge check, not by grepping statements.) | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-16 Historical versions reproducible | VERIFIED (classifier scope; risk-rule scope note below) | Classifier side RE-VERIFIED: frozen v1–v7 reproduction tests present and green in the post-merge suite (see A-07). **SCOPE NOTE RE-CONFIRMED: risk-rule v3 is NOT independently reproducible** — `backend/app/services/risk_rules.py` has no version dispatch: the only `m3b-rules-3` mention is a comment (`:72`, "preserved as the behaviour…"); no `KNOWN_RULE_SET_VERSIONS`, no dispatch/selection path; `RULE_SET_VERSION = "m3b-rules-4"` is the single installed version. v3 survives in git history only — D-11. This hole is recorded here, not hidden inside the VERIFIED. D-11 was accepted at F-18 as documented non-blocking tech debt for local synthetic-only integration (tracker §4) — that acceptance covers the D-11 residual only. | VERIFIED (with D-11 scope note) | Coordinator (standing guard) for classifier reproduction; F-19 Workstream A for the D-11 dispatch proposal/implementation | Close the classifier part as verified. D-11 dispatch itself is Workstream A's F-19 scope; **pending verification against the integrated branch** (A at `14a7b24`, 0 commits ahead). Implementation still needs its separate founder authorization beyond the F-19 package decision. |
| A-17 Document-quality warnings visible | VERIFIED | Endpoint `backend/app/api/v1/segmentation_quality.py` + router registration present; component `web/src/components/segmentation-quality-warning.tsx` mounted in the viewer (`web/src/app/contracts/[id]/documents/[versionId]/page.tsx:17,601`). Playwright segmentation-quality 5/5 in post-merge 36/36. Documented limits (NOT verdict-changing, as before): fetch failure renders nothing — `segmentation-quality-warning.tsx:205` `if (state.kind === "error") return null;` (this is PQ-02, carried as a gap under A-18); diagnostic blind spots in M3-C report §7 (footer U9/U10, layout signals not inputs, U6 recomputed, U10 v2/v3-only, U2 <4 clauses). | VERIFIED | Coordinator (standing guard); F-19 Workstream E for the PQ-02 fetch-error limit (see A-18) | Close as verified. PQ-02 fix, if ordered, is Workstream E's; it does not change this item's verdict unless the founder rules otherwise. |
| A-18 Zero-candidate ≠ proof of no risks | VERIFIED WITH GAP | Wording RE-VERIFIED in code: `web/src/components/candidates-panel.tsx:572-585` — empty state reads exactly "No potential issues identified by the current experimental rules" + "Absence of a candidate is not a finding of safety, and the missing_provision category is dormant — no playbook has been chosen…". Never "No risks found" (`docs/m3/13-m3b-viewer-surface.md:40`). **GAP 1 RE-CONFIRMED (PQ-02):** `segmentation-quality-warning.tsx:205` — on fetch error the component returns `null`, so the warning is absent exactly when the run is least trustworthy. **GAP 2 RE-CONFIRMED (PQ-01):** no list-runs endpoint exists — grep over `backend/app/api/v1/*.py` finds no runs-listing route (only per-run `analysis-runs/{run_id}` reads), so a zero-candidate run's diagnostics are lost on revisit. | VERIFIED WITH GAP | F-19 Workstream E (PQ-01 list-runs + PQ-02 fetch-error truthful UI) | Hold open. Fixes belong to Workstream E in this F-19 round; **pending verification against the integrated branch** (E at `14a7b24`, 0 commits ahead). Acceptance NOT granted — founder decision required if E does not close them. |
| A-19 Low-confidence distinguishable | VERIFIED WITH GAP | Distinguishability RE-VERIFIED: diagnostics table separates Candidates / Abstentions / Rejected verification per category — `web/src/components/candidates-panel.tsx:664-715` (`Candidates: … · Abstentions: …`, "Per-category outcomes. Abstentions are counted…", per-category Abstentions + Abstention rate rows); clause panel marks `other`/low-confidence clauses uncertain (per prior evidence; dashed border + explanation). **GAP 1 RE-CONFIRMED (PQ-03):** no per-reason abstention breakdown in the diagnostics table or anywhere in the UI — the table is per-category only (see A-13). **GAP 2 RE-CONFIRMED (PQ-04):** per-finding line `candidates-panel.tsx:619-623` renders bare `Confidence: {finding.confidence}` with no not-a-probability qualifier at the point of display. **GAP 3 RE-CONFIRMED (PQ-05):** headline `candidates-panel.tsx:539-549` reads "Analysis complete — {N} potential issue(s) identified in run {id}…" with no abstention count. | VERIFIED WITH GAP | F-19 Workstream B (PQ-03 per-reason breakdown) + F-19 Workstream E (PQ-04 qualifier, PQ-05 headline) | Hold open. Fixes belong to Workstreams B (PQ-03) and E (PQ-04/PQ-05); **pending verification against the integrated branch** (both at `14a7b24`, 0 commits ahead). Acceptance NOT granted — founder decision required if they are not closed. |
| A-20 Reviewer decisions stored separately | GAP (by design, M5) | RE-CONFIRMED absent: no `review_decisions` table exists (only mentions are the reserving comments — `backend/app/models/tables.py:386`, `backend/migrations/versions/009_m3b_risk_findings.py:29`); no decisions endpoint in `backend/app/api/v1/`; `tables.py:385-388` states `review_status` "stays `'unreviewed'` in M3-B because `review_decisions` is not created" and `verified/rejected/uncertain` candidate statuses are "unreachable in M3-B — no decisions API". Not a defect — a planned milestone (M5-02). | GAP (by design, M5) | M5 milestone owner | Hold open as a by-design M5 gap. Not a defect; do NOT build in F-19. Founder to confirm the M5 deferral stands at the next gate. |
| A-21 Report export gates unverified evidence | GAP (by design, M5) | RE-CONFIRMED absent: no report endpoints exist — `backend/app/api/v1/` contains `analysis, auth_dev, clauses, contracts, documents, health, retrieval, router, segmentation_quality` (no reports module); grep for "report" in `router.py` returns nothing. The gate is specified (PRD `docs/PRD.md:151` US-06 Export report; RULES.md §7) and the persistence gate (A-08) already guarantees only verified candidates persist. Not a defect — a planned milestone (M5-04/M5-05). | GAP (by design, M5) | M5 milestone owner | Hold open as a by-design M5 gap. Not a defect; do NOT build in F-19. Founder to confirm the M5 deferral stands at the next gate. |
| A-22 Audit trail content-free | VERIFIED | `backend/app/repositories/audit.py:1-6` — "Audit events are append-only. `metadata` holds allowlisted metadata only — never contract text, excerpts, secrets, tokens, or signed URLs." Call sites construct metadata from counts/ids/codes only, e.g. `backend/app/services/analysis.py:412-420` (`analysis_run_id`, `rule_id`, `risk_category`, `span_count`, `failure_code`, optional `exclusion_reason`). Negative log-leak tests in the post-merge suite (1262 passed, 0 failed). | VERIFIED | Coordinator (standing guard) | Close as verified. No action. |
| A-23 Deterministic ordering of evaluation artifacts | GAP | Mechanism RE-CONFIRMED in code: `backend/tests/evaluation/test_m3c_r3_eval.py:494-496` — `tp_keys`/`fp_keys`/`fn_keys` are `set[...]`; `:571` `result.fn_keys = {g for g in gold if …}` (set comprehension); `:1134` / `:1461` `for key in match.fn_keys: fn_list.append(…)` iterates the set with **no sort of `fn_list` afterwards** (only the inner `clause_ids` are sorted). Aggregate `:1553-1593` extends per-contract details in manifest order, so cross-contract order is deterministic but within-contract FN order follows set iteration. Recorded effect (R3 §16 item 6, cited): DEV FN order differs between the two judged gate runs; metrics identical. | GAP | F-19 Workstream B (D-06 / M3C-06 harness determinism) | Hold open. Fix is a sort in the harness (Workstream B, this F-19 round); **pending verification against the integrated branch** (B at `14a7b24`, 0 commits ahead). Acceptance NOT granted — founder decision required if B does not close it. |
| A-24 `secondary_candidate` bound to version | VERIFIED WITH GAP | Persistence RE-VERIFIED: `backend/app/models/tables.py:242-247` — DB CHECK `ck_clauses_secondary_candidate` over the 21-label list; `:277-282` column populated only from `SegmentedClause.secondary_candidate`, never from API input; `backend/app/services/clause_service.py:55-63` — `validate_secondary_candidates` fails the whole operation on an invalid rival; re-segmentation overwrites. X-03 preserved (cited R3 §10.4/§11: rival available 51, correct 0, no FP from any rivalled candidate). **GAP RE-CONFIRMED (PQ-06):** the UI never renders it — grep for `secondary_candidate`/`secondaryCandidate` over `web/src/` returns nothing; the reviewer cannot see a recorded contest in the clause panel. | VERIFIED WITH GAP | F-19 Workstream E (PQ-06 read-only secondary-candidate display) | Hold open. Fix belongs to Workstream E in this F-19 round; **pending verification against the integrated branch** (E at `14a7b24`, 0 commits ahead). Acceptance NOT granted — founder decision required if E does not close it. |

## 3. Items needing a founder acceptance decision

No gap in §2 is accepted. Each needs an explicit founder ruling at the next gate
(M3 closure-hardening / D-11 / M4-entry decision — number assigned by the founder),
**unless** the named F-19 workstream closes it first and the fix is verified on the
integrated branch:

1. **A-13 / A-19-GAP-1 / A-23** — per-reason abstention reporting + deterministic FN
   ordering (Workstream B). Accept as limitations, or order the B fixes.
2. **A-18 / A-19-GAP-2/3 / A-24** — PQ-01, PQ-02, PQ-04, PQ-05, PQ-06 truthful-UI
   gaps (Workstream E). Accept as limitations, or order the E fixes.
3. **A-14** — uncalibrated confidence bands + unmeasured inter-annotator agreement.
   Accept the honest-but-uncalibrated labelling as a standing limitation, or order
   the D-10 qualified-reviewer appointment + M7-07 measurement. No F-19 workstream
   can close this.
4. **A-20 / A-21** — confirm the by-design M5 deferral (reviewer decisions,
   report export) still stands. Not defects; no F-19 work.
5. **A-16 scope note (D-11)** — already accepted at F-18 as documented non-blocking
   tech debt for local synthetic-only integration; Workstream A's dispatch work
   still needs its separate authorization. No new acceptance asked here.

## 4. Dependencies on other F-19 workstreams (cannot be finally closed until integration)

| Item | Depends on | Why it cannot close here |
|---|---|---|
| A-13, A-19 (PQ-03), A-23 | Workstream B (D-05/D-06: abstention reporting + determinism, M3C-06) | The fixes live in the harness + UI; B has 0 commits ahead of `14a7b24` at the time of writing. This workstream verified the gaps are still present; it cannot verify fixes that do not exist yet. |
| A-18, A-19 (PQ-04/PQ-05), A-24 | Workstream E (PQ-01–PQ-06 truthful UI) | Same — E has 0 commits ahead of `14a7b24`. |
| A-16 (D-11 scope note) | Workstream A (D-11 risk-rule version dispatch) | A has 0 commits ahead of `14a7b24`; dispatch implementation additionally needs separate founder authorization. |
| A-14 | None in F-19 (needs D-10 qualified reviewer + M7-07 measurement) | No F-19 workstream is scoped to close it. |
| A-20, A-21 | M5 milestone (not F-19) | By-design M5 gaps; no F-19 workstream touches them. |
| A-01–A-12, A-15, A-17, A-22 | None | Re-verified closed on this tree; only the standing guards (full suite, CI) ride with the coordinator's integration run. |

## 5. What this workstream did NOT do (boundaries kept)

- Did NOT rerun M3-C/R1/R2/R3 or any frozen TEST gate; did NOT touch a spent corpus.
- Did NOT run the full backend suite (coordinator's run); the one targeted pytest
  attempt is recorded in §0 with its exact failure (missing `DATABASE_URL`/`.env`
  in this worktree) and no outcome is claimed from it.
- Did NOT begin M4, touch `main`, merge, deploy, or push. Work is committed only
  on `work/m3-closure-hardening-d` in this worktree (this file only).
- Did NOT edit any file owned by another workstream (`risk_rules.py`, harness, UI,
  `docs/PLAN.md`, tracker, etc.). Gaps needing fixes elsewhere are recorded as
  findings above for the coordinator, not fixed here.
- Did NOT mark any gap accepted, and did NOT invent any owner name.

## 6. Sources

- Master tracker §3 + §4 (M3C-06, M3C-18, D-05/D-06/D-11, PQ-01–PQ-06, M5-02/M5-04/M5-05):
  `~/workspace/your_files/pactscope-m3c-m8-master-tracker-2026-11-22.md`
- F-18 merge execution report (post-merge suite, CI 45156916297, gate 12/12 on
  `ae1131e`, D-11 acceptance):
  `~/workspace/your_files/pactscope-m3c-f18-merge-execution-report-2026-11-23.md`
- R3 completion report §10/§11/§12/§16 (gate metrics, X-03, D-11, FN-order note):
  `~/workspace/your_files/pactscope-m3c-r3-completion-report-2026-11-23.md`
- Code/docs in this worktree @ `14a7b24` (file:line cited per item in §2).

## 7. Coordinator integration addendum (2026-11-23, integrated branch `work/m3-closure-hardening`)

Workstream D's §2 table is preserved intact above as the pre-integration
record. This section verifies the dependent items against the INTEGRATED
branch (all six workstreams merged: A `824c5a0`, B `2e06b59`, C `8cc1f7b`,
D `199d73c`, E `0a2c37a`, F `66c3bb4`; merge commits `f7dca44`,
`082516a`, `7ee2efa`, `a873833`, `562e2a9`, `bbff61e`). File:line evidence
below was read by the coordinator from the integrated tree.

**Ownership correction.** D's table attributes the PQ truthful-UI items to
"Workstream E". Per the F-19 dispatch the UI items (PQ-02/03/04/05/06)
belong to **Workstream F**; Workstream E owns E2E infrastructure +
PostgreSQL recovery (M3C-03/07/16/17). The owners below are corrected
accordingly; D's original rows are not rewritten.

| Item | Integrated-branch verdict | Fresh evidence (integrated tree) |
|---|---|---|
| A-13 | VERIFIED WITH GAP (narrowed) | Harness part CLOSED by B: `backend/tests/evaluation/m3b_metrics.py:271` `tally_abstentions` + `:316` `build_abstention_report`; `test_m3c_r3_eval.py` emits `extra["abstention_report"]`. Remaining gap is live-API serving only: no route returns per-outcome `abstention_reason` (B + F agree) — needs a founder decision (additive `RunOutcomesOut` fields vs a new per-row endpoint). Acceptance NOT granted for the remaining gap. Owner: Founder (API-shape decision). |
| A-16 | VERIFIED (D-11 scope note CLOSED) | Dispatch implemented by A: `backend/app/services/risk_rules.py:105` `KNOWN_RULE_SET_VERSIONS`, `:4175` `_RULE_FUNCTIONS_V3`, `:4232` fail-closed validation; v3 reconstructed verbatim from `e4f3b45^`. Pending the coordinator's full-suite + CI verification on the integrated branch (not yet run at the time of this addendum). Owner: Coordinator (verification). |
| A-18 | VERIFIED WITH GAP (narrowed) | PQ-02 CLOSED by F: `web/src/components/segmentation-quality-warning.tsx:204-220` renders the neutral "Structure check unavailable" state on fetch error (was `return null`). Remaining gap is PQ-01 only, DEFERRED TO M5 by founder decision F-19 (architecture note `docs/m3/F19-PQ01-ARCHITECTURE-NOTE.md`; no endpoint built). Owner: M5 milestone owner (PQ-01). |
| A-19 | VERIFIED WITH GAP (narrowed) | PQ-04 CLOSED by F: `web/src/components/candidates-panel.tsx:777` "Classifier label confidence: {finding.confidence} (not a probability)". PQ-05 CLOSED by F: `:243` `formatAnalysisComplete()` + `:697` headline with abstentions + rejections. PQ-03 UI half done (grounded reason descriptions with codes; invalidated/stale labelling); per-reason COUNTS blocked — same founder API-shape decision as A-13. Owner: Founder (API-shape decision). |
| A-23 | GAP (narrowed, partial) | R3 harness CLOSED by B: `test_m3c_r3_eval.py` FN/FP lists built in `sorted_gold_keys`/`sorted_emitted_keys` order with repeated-run byte equality demonstrated. Older harnesses (`test_m3b_evaluation`, `m3b_r1/r2`, `m3c`, `m3c_r1/r2`) still iterate `fn_keys`/`fp_keys` sets — frozen evidence left untouched by design. Owner: Coordinator (follow-up decision whether to extend the sort to older harnesses). |
| A-24 | VERIFIED | PQ-06 CLOSED by F: `web/src/components/clause-panel.tsx:369-373` renders "Also considered: … Alternative classifier label only; not a finding or verified evidence" only when `secondary_candidate` is present (`web/src/lib/api.ts:114`); NULL renders nothing. Persistence unchanged (already verified). Owner: none open. |
| A-14, A-20, A-21 | Unchanged (see §2) | No F-19 workstream closes these. A-14 needs D-10 + M7-07; A-20/A-21 are by-design M5 gaps. |

**Updated counts after integration:** VERIFIED 17 (A-01–A-12, A-15, A-16,
A-17, A-22, A-24); VERIFIED WITH GAP 4 (A-13, A-14, A-18, A-19);
GAP 3 (A-20, A-21, A-23). Net change vs D's pre-integration tally
(16/5/3): A-24 closed; A-13/A-18/A-19 gaps narrowed to a single
remaining decision each (live-API per-reason serving; PQ-01/M5);
A-16 scope note closed; A-23 narrowed to the older harnesses.

**Still needing a founder decision at the next gate:** (1) the live-API
per-reason abstention serving shape (A-13/A-19/PQ-03); (2) confirmation
that the M5 deferral stands for A-20/A-21 and PQ-01; (3) A-14
calibration acceptance (D-10 appointment + M7-07 measurement);
(4) whether to extend deterministic FN ordering to the older harnesses
(A-23). No gap in this addendum is marked accepted.

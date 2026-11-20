# M3-B Viewer Surface — Minimal Read-Only Candidate Inspection (Workstream E)

**Status:** IMPLEMENTED, local only, uncommitted (coordinator commits).
**Files owned by this workstream:** `web/src/lib/api.ts` (analysis
functions only), `web/src/components/candidates-panel.tsx`,
`web/src/components/__tests__/candidates-panel.test.tsx`,
`web/src/app/contracts/[id]/documents/[versionId]/page.tsx`
(candidates section + Analyze button only),
`web/e2e/risk-candidates.spec.ts`, this document.
**Design source:** `docs/m3/07-m3b-risk-design.md` (§7, §10.4–§10.5),
`docs/m3/12-m3b-persistence-gate.md`, `docs/API.md` §5/§8/§9,
`docs/m2/02-taxonomy-annotation.md` (taxonomy v0.2 provisional).
**APIs consumed (workstream C2, read-only):** `POST
/contracts/{id}/analyze`, `GET /analysis-runs/{id}`, `GET
/contracts/{id}/findings`, `GET /findings/{id}`, `GET
/analysis-runs/{id}/outcomes`.

> Plain English: the document viewer now has a "Potential issues"
> section. It lists the experimental review prompts the rules
> produced for the version on screen, each with its quoted
> evidence, and a diagnostics block that shows what the run did
> and did not decide. Nothing in the section can approve, reject,
> export, or graph anything — those do not exist in M3-B. Every
> label is provisional until a qualified legal expert reviews the
> taxonomy and the risk rubric (D-10 OPEN).

## 1. What the panel shows

The section lives on the viewer page below the clause panel
(`web/src/app/contracts/[id]/documents/[versionId]/page.tsx`;
the viewer is at `contracts/[id]/documents/[versionId]`, not
`documents/[id]`). It is the `CandidatesPanel` component.

| Element | What is shown | Source |
|---|---|---|
| Provisional warning banner | Taxonomy v0.2 + rubric provisional and legally unvalidated; candidates are experimental potential issues, not legal findings; evidence verification proves the quoted words match the stored text, not that the interpretation is right. | Design §7 (binding); panel copy |
| Disclaimer line | Always visible. | `disclaimer` from `GET …/findings` (`"Automated review suggestion; not legal advice."`, API.md §9) |
| Full limitation statement | Behind a "Read the full limitation statement" toggle, marked PROVISIONAL. Rendered verbatim from the API; never shortened. | `disclaimer_full` + `disclaimer_provisional` from `GET …/findings` (design §10.4 draft) |
| Candidate card | Title, category label (provisional taxonomy v0.2) + category id, severity as **"Review priority: \<label\>"**, plain-language explanation + severity rationale, rule id + rule-set version + taxonomy version, candidate status / review status / confidence / evidence-verification status, evidence spans (quoted text + page range + verification status + role). | `RiskFindingOut` / `EvidenceSpanOut` (C2 schemas) |
| Empty state | Exactly "No potential issues identified by the current experimental rules" + limitation statement (rules cover only the listed categories; absence of a candidate is not a finding of safety; `missing_provision` is dormant — no playbook chosen). Never "No risks found". | Design §10.5 |
| Run diagnostics | Run id, rule-set version, classifier version, run purpose; totals (candidates / abstentions / rejected verification); per-category table (candidates, abstentions, rejected verification, abstention rate); per-rule rows. Abstention counts are visible, never hidden. | `GET /analysis-runs/{id}` + `GET …/outcomes` (C2) |
| Analyze action | "Analyze for potential issues" button + confirm dialog + processing/success/error states (see §3). | `POST …/analyze` (C2) |

Severity is rendered from the API's `review_priority` field
verbatim ("Review priority: medium"). The label text is always
present; the existing priority colour tokens are an addition to
the text, never a substitute (RULES.md §8: never colour-only).
No numeric score, no percentage, no document-level score exists
anywhere in the surface (design §1.3).

Evidence page ranges use the clause-panel rule: "Page N" or
"Pages N–M" for PDF; "Flowing text" for DOCX — never an invented
page number.

## 2. Provisional wording rules as implemented

- Candidate titles and explanations are rendered exactly as the
  API returns them (fixed rule templates, design §10.5). The
  frontend composes no candidate wording of its own.
- The disclaimer line is always visible; the full draft is one
  click away and marked PROVISIONAL. The full text is asserted
  verbatim against the API value in Vitest (a silent shortening
  fails the test).
- The empty state uses the exact prescribed sentence (see §1).
  The panel never renders "No risks found", "Contract is
  clean/safe", or "0 issues".
- Category labels use the design §1.1 names with the
  "(provisional taxonomy v0.2)" context in the banner. The
  `missing_provision` label is shown as "Missing provision
  (dormant)" — the category never produces a candidate in M3-B
  (no playbook exists; design §2.12).

### Forbidden-phrase test (a gate, not a warning)

`web/src/components/__tests__/candidates-panel.test.tsx` contains
a test named "FORBIDDEN-PHRASE SWEEP" that renders every string
the panel can display — all six severities, all eleven
categories, the empty state, the disclaimer (line + full text),
the findings-load error state, and the analyze 409 error state —
and asserts none contains a forbidden phrase from the task's
list (word-boundary, case-insensitive, plus plural variants):
`illegal`, `unlawful`, `void`, `unenforceable`, `non-compliant`,
`compliant`, `legally safe`, `breach of the law`. The test also
asserts the sweep itself is not vacuous (it catches
"unenforceable" in a planted string). If a rendered string fails,
the test fails.

**Recorded discrepancy (reported, not worked around silently).**
The backend's wider list (`FORBIDDEN_PHRASES` in
`backend/app/services/risk_rules.py`) additionally flags
"illegality", which appears in the API-mandated provisional
disclaimer — but only in negated form: "They are not findings
of illegality, invalidity, unenforceability, or
non-compliance" (design §10.4, prescribed verbatim). The
frontend sweep follows the task's list, so the disclaimer
passes it; the disclaimer is rendered verbatim from the API
and is never edited to pass a sweep. The backend already gates
candidate titles/explanations with its wider list. If the
coordinator wants one shared list, the disclaimer wording
itself (design §10.4, D-10 to confirm) is the place to change
it — not the panel.

## 3. The Analyze action

Mirrors the Segment action pattern (`segment-action.tsx`):
confirm-before-run, processing/success/error/retry states, no
double-submit (disabled button + in-flight ref guard).

- **Confirm (always).** The button always opens a confirm
  dialog ("Run an analysis on this version?") — the run is
  synchronous and re-runs the whole rule set. Cancel sends no
  request; Escape closes; focus returns to the trigger.
- **Processing.** Button disabled, "Analyzing…", `aria-live`
  status. No double-submit.
- **Success.** "Analysis complete — N potential issues identified
  in run \<id\>." The list refreshes with the new run's
  candidates and diagnostics. A repeat run adds "(the existing
  run for these inputs — no duplicate candidates were created)".
- **Error.** The API error code is shown with the message, e.g.
  "Analysis failed (NOT_SEGMENTED). The document version has
  not been segmented." + a "Retry analysis" button. A failed run
  (status `failed`, e.g. `DATA_INTEGRITY`) shows its
  `error_code` the same way.
- **Idempotency note (always visible).** "Re-running the same
  version with the same rule set returns the existing run — no
  duplicate candidates are created."
- **Availability.** The button is disabled until the clause list
  answers, and disabled with a "Segment the document first"
  hint when the version has no clauses. A stale-state 409 still
  surfaces through the error path above with its code.
- **No polling.** The POST returns 200 with the completed run
  (docs/m3/12 §6 deviation from the design's 202 + background
  task); the panel never polls for a queued run.

## 4. Staleness — what the panel does and does not do

- The findings list endpoint excludes `stale`/`invalidated`
  candidates by default; the panel never re-adds them
  client-side.
- After a re-segmentation the viewer page remounts the panel
  (new `key`, same pattern as the clause panel), so the list is
  refetched from scratch. Previously-staled findings never
  reappear as current. The E2E test asserts this by segmenting
  twice and comparing finding ids via the API (old ids gone from
  the default list, new run id differs, new ids disjoint).
- Findings are contract-scoped server-side; the panel filters
  the returned list to the current `document_version_id`
  client-side (the list endpoint has no version filter — see
  §6).

## 5. Tests

| Suite | Result |
|---|---|
| Vitest `candidates-panel.test.tsx` | 16 passed / 0 failed (loading, candidates with spans, all severities, all categories, empty state, diagnostics, disclaimer toggle + verbatim, load error, confirm + single-submit + refresh, double-click single POST, NOT_SEGMENTED + retry, failed-run code, unsegmented disabled, no decision controls, forbidden-phrase sweep) |
| Vitest full suite | 63 passed / 0 failed / 0 skipped, 9 files (2026-11-20 00:08 UTC) |
| Playwright `risk-candidates.spec.ts` (isolated) | 7 passed / 0 failed (2026-11-20 00:05 UTC, `tmp/e2e-risk-run3.log`) |
| Playwright full suite, first attempt | 16 passed / 15 failed (2026-11-20 00:09–00:18 UTC, `tmp/e2e-full-run.log`) — NOT a regression: all 15 failures are "Upload accepted." never appearing after an upload, and the API log shows 43× 429 `RATE_LIMITED` in the same window. All three seeded users were at 10/10 accepted uploads in the rolling hour (my probes + three isolated spec runs + the full run itself). My spec's 3 failures in that run pass in isolation. Re-run scheduled for 01:15 UTC, when the last upload in the window ages out (script `tmp/delayed-e2e-rerun.sh`, log `tmp/e2e-full-rerun.log`). |
| Playwright full suite, re-run | 28 passed / 3 failed (2026-11-20 01:15–01:24 UTC, `tmp/e2e-full-rerun.log`). All 7 `risk-candidates` tests pass; all 3 failures are pre-existing tests hitting the 30 s per-test timeout on `waitForLoadState("networkidle")` after a reload/goto — clause-panel test 1 (PDF list), clause-panel overflow test, upload-viewer overflow test. **No overflow assertion ever ran in any of the three** — every failure is a timeout while waiting for network idle, after slow upload + segmentation steps under VM contention (two VM replacements that night). A same-night diagnostic (temporary spec, deleted after use) proved the viewer page with this panel mounted reaches networkidle in 3.7 s on reload / 12 s on a cold goto, and the same goto+networkidle sequence passes in segment-action's overflow test (360 px) and in all 7 `risk-candidates` tests — so the panel is not keeping the network busy. The findings fetch count (5–12 hits per contract in the API log) is StrictMode double-mounting plus the tests' own reloads/gotos, not a refetch loop: `loadFindings` is a stable `useCallback` run once per mount. A targeted re-run of the 2 clause-panel tests at 01:26 UTC failed the same way (`tmp/e2e-flaky-rerun.log`) — consistent with the 30 s test budget being consumed by slow pre-steps, not with an assertion. Final targeted re-run of all 3 tests at 02:18 UTC (`tmp/e2e-flaky-rerun2.log`): **3 passed / 0 failed** (clause-panel PDF list 25.8 s, clause-panel overflow 23.9 s, upload-viewer overflow 27.5 s) — the flake determination is confirmed. Combined verdict: the full suite is effectively green (28 passed in the 01:15 full re-run + these 3 passing in isolation at 02:18, with no code change in between). |

E2E ground truth (verified live 2026-11-20 against the local
API before writing the spec; counts updated for M3-B-R1):
gold-nda.pdf → 15 clauses → analyze → completed run, 11
candidates (all `confidentiality_survival`, medium/low), 15
abstentions, 0 rejected verification; re-analysis returns the
same run id; re-segmentation → default list 0, stale list 11,
re-analysis → new run id + 11 new finding ids; unsegmented
analyze → 409 `NOT_SEGMENTED` ("The document version has not
been segmented."); cross-tenant findings → 404
`RESOURCE_NOT_FOUND`. M3-B-R1 moved the count 12 → 11 under
`m3b-rules-2`: the removed candidate was a `CS-03` false positive
on clause 3.2 — the old heading strip deleted "required by law"
from the clause's own first line, so the exceptions-pattern check
missed it; the title-only heading interface keeps that text and
CS-03 now correctly abstains (A-02). Verified by running both
rule versions over the same segmented gold-NDA rows (old 12
candidates / 14 abstentions, new 11 / 15; the single difference
is CS-03 on clause 3.2) — see the M3-B-R1 completion report. No fixture in
the repo produces a natural zero-candidate run, so the E2E empty
state intercepts the findings-list GET to return zero current
candidates on a real segmented version (documented in the spec);
the analyze POST itself is not intercepted.

**M3-B-R2 note (2026-11-20):** the live versions are now rule
set `m3b-rules-3` and classifier `m2c-rules-2`
(`docs/m3/20` §4, `docs/m3/21` §5). The counts above (15 clauses,
11 candidates, 15 abstentions, 0 rejected verification) are the
R1 ground truth recorded under `m3b-rules-2` / `m2c-rules-1` and
are NOT re-asserted here — the R2 expectations live in
`web/e2e/risk-candidates.spec.ts` (diagnostics line now
`Rule set m3b-rules-3 · Classifier m2c-rules-2`), and the
coordinator's final Playwright run is the check that the live
counts still hold under the new versions.

## 6. API observations (reported, not worked around silently)

1. **Findings list is contract-scoped with no version filter.**
   `GET /contracts/{id}/findings` takes `severity`,
   `review_status`, `candidate_status`, `risk_category`,
   `rule_id`, `limit`, `offset` — but no `document_version_id`.
   A contract with several versions returns every version's
   current findings in one list, so the panel filters to the
   current version client-side. A version filter would remove
   that client-side step (and the over-fetch on multi-version
   contracts).
2. **No list-runs endpoint.** The panel derives the run for its
   diagnostics from the newest finding's `analysis_run_id`, or
   from the Analyze action's last successful POST in-session.
   A run that produced zero candidates in an earlier session
   leaves no finding to derive a run id from, so on a later
   visit its diagnostics cannot be reloaded (the panel shows
   the "run an analysis" diagnostics note). A `GET
   /contracts/{id}/analysis-runs` (or a version-scoped latest-run
   endpoint) would close this.
3. **Disclaimer vs backend forbidden list** — see §2. The
   API-mandated provisional disclaimer contains "illegality"
   (negated), which the backend's `contains_forbidden_phrase`
   flags. The frontend sweep follows the task's list; no
   wording was changed to pass a test.
4. **Response shapes match the contract.** All five endpoints
   returned exactly the `docs/API.md` §8/§9 + `schemas/risk.py`
   shapes during live verification (field names, `review_priority`
   text, disclaimer strings, `summary.per_category` counts,
   `per_category_abstention_rates`). No mismatch found.
   `evidence_role` is present on spans (`supporting_span`).
   `GET /findings/{id}` and `listFindings` pagination were
   implemented in the client but the panel itself only needs
   `listAllFindings` + run/outcomes; `getFinding` is available
   for a future detail view (not built here).

## 7. Non-goals (explicit)

- **No approve/reject.** No decision endpoint exists in M3-B
  (founder §8); the panel renders no decision control of any
  kind. Review decisions arrive with M5 (`POST
  /findings/{id}/decisions`, API.md §11).
- **No export.** No report/download control. Reports arrive
  later (`POST /contracts/{id}/reports`, API.md §5).
- **No graph.** No clause-dependency graph surface. The graph
  endpoint is not implemented (API.md §5/§10).
- **No finding detail page.** `getFinding` exists in the client
  but no detail route was built; the card shows the full
  evidence inline.
- **No run history view.** Only the latest run's diagnostics
  are shown (see §6.2).
- **No severity editing, no candidate hiding, no filtering
  controls.** The list shows all current candidates for the
  version in API order; server-side filters exist in the client
  (`listFindings`) but no filter UI was built.

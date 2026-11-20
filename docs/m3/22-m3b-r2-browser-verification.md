# M3-B-R2 browser verification — Playwright timing brittleness (workstream F)

**Date:** 2026-11-20
**Branch:** `work/m3b-r2` (changes uncommitted; no branch operations, no commits)
**Scope:** TEST CONFIG ONLY. No app code (`web/src/*` untouched), no production
security controls, no weakened assertions, no changed test expectations
(expected counts, labels, and page numbers are exactly as they were).

## Plain-English summary

The Playwright suite kept tripping over its own clock, not over the app.
On this 1.5-CPU VM the viewer tests take 20–80 seconds each when healthy,
but two of the four spec files still ran under Playwright's 30-second
default test timeout — so any contention tipped them over. This workstream
gives those two files the same 120-second ceiling the other two suites
already had, warms the dev server before their clocks start, and gives the
five page-navigation assertions a 15-second wait instead of the 5-second
default (one of them had already failed exactly that way in M3-B-R1).
The trial full run after the change passed 27 of 31 tests. The 4 failures
are not timing: three are the risk-candidate specs expecting the old rule
version string while the in-flight R2 backend already reports
`m3b-rules-3`, and the fourth is a sign-in stall under extreme contention
that this change already addresses with a longer sign-in wait — the
single-test re-run of that test after the quota window cleared passed in
49.4 s (§3.4).

## 1. What was measured

### 1.1 Baseline: the M3-B-R1 full run (`.tmp/m3b-r1-playwright3.log`, 13:42–13:49 UTC 20 Nov)

31 tests, 28 passed, 7.3 min. Per-test durations, with the timeout budget
each file ran under:

| Spec file | Budget | Slowest tests | Failures |
|---|---|---|---|
| `clause-panel.spec.ts` | 30 s (default) | PDF 29.6 s (98.7% of budget); overflow 30.3 s ✘ | overflow: `networkidle`/`load` expired after viewer goto |
| `upload-viewer.spec.ts` | 30 s (default) | PDF happy 18.5 s; keyboard-nav 15.4 s ✘; overflow 30.3 s ✘ | keyboard-nav: expected page "2", got "1" within the 5 s default expect timeout; overflow: `networkidle`/`load` expired after viewer goto |
| `segment-action.spec.ts` | 120 s (per-file) | 13.4–24.3 s (max 20% of budget) | none |
| `risk-candidates.spec.ts` | 120 s (per-file) | 10.3–19.5 s (max 16% of budget) | none |
| `smoke.spec.ts` | 30 s (default) | 1.4–5.2 s | none |

Only the two files without an explicit timeout were anywhere near their
budget. The two files that already had 120 s plus a warm-up never exceeded
20% of it. The three R1 failures all passed on targeted re-runs against
the unchanged tree — timing, never an assertion.

### 1.2 The `networkidle` waits are not themselves slow

R1's exact-flow diagnostic (`.tmp/diag-networkidle.log`, temporary spec,
deleted after use) measured warm viewer-goto `networkidle` at 1.1–2.5 s
and overflow 0 at all four widths. The waits expire because the test's
30 s budget is already consumed by cold Turbopack compiles (first
`/sign-in` compile ~19 s under contention; the viewer route with
react-pdf heavier still) and by the test's own earlier steps — not
because `networkidle` hangs. That is why the fix targets the budget and
the cold compile, not the waits themselves (§4).

### 1.3 Quota arithmetic for a full run (measured from the dev DB)

The API counts only accepted uploads: 10/hour/user
(`backend/app/services/ingestion.py::_check_rate_limits`). Rejected
uploads create no row — verified in this round: `encrypted.pdf` produced
no `document_versions` row. One full run needs 22 accepted uploads:
clause-panel 5, risk-candidates 7, segment-action 6, upload-viewer 5
(oversized, wrong-type, and aborted create no rows; encrypted creates
none either). Per user: A = 9, B = 7, C = 7 (C is 8 if encrypted ever
counted; it does not). A full run from a clear window therefore leaves
user A exactly one upload of headroom — any other workstream uploading
as A in the same hour breaks the run's last A test.

## 2. What was changed and why

Files changed (exclusive to this workstream): `web/playwright.config.ts`,
`web/e2e/clause-panel.spec.ts`, `web/e2e/upload-viewer.spec.ts`.
No assertion, expectation, selector, or flow changed anywhere.

### 2.1 Global test timeout 30 s → 120 s (`web/playwright.config.ts`)

```ts
timeout: 120_000,
```

Justification: the two viewer files without an explicit timeout sat at
98.7% of the 30 s budget (clause-panel PDF, 29.6 s) and expired at
30.3 s (both overflow tests) in the R1 full run. 120 s is not a new
number — it is the ceiling `segment-action` and `risk-candidates`
already set per-file, and those suites never exceeded 20% of it. Making
it global removes the trap for the two files that lacked it without
touching their structure. Smoke tests run in 1.4–5.2 s, so the higher
ceiling costs them nothing. The per-file `describe.configure` 120 s in
the other two suites is now redundant but harmless, and was left alone
(not my files).

### 2.2 Warm-up `beforeAll` in `clause-panel.spec.ts` and `upload-viewer.spec.ts`

Both files gained a top-level `test.beforeAll` that signs in once,
visits `/contracts/new`, and visits an existing viewer's URL from the
dev DB — copied from the identical warm-up already in
`segment-action.spec.ts` / `risk-candidates.spec.ts` (M2-B/M2-C lesson).
It moves the cold Turbopack compiles out of any test's clock. It is
best-effort (try/catch; a failure only means the first test compiles
cold) and performs **no upload**, so the quota is untouched.

### 2.3 Page-navigation value waits 5 s → 15 s (five expects, values unchanged)

| Location | Expect | Old | New |
|---|---|---|---|
| `upload-viewer.spec.ts` keyboard-nav | `toHaveValue("2")` after ArrowRight | 5 s default | 15 s |
| `upload-viewer.spec.ts` keyboard-nav | `toHaveValue("1")` after ArrowLeft | 5 s default | 15 s |
| `upload-viewer.spec.ts` PDF happy path | `toHaveValue("2")` after Next click | 5 s default | 15 s |
| `clause-panel.spec.ts` PDF test | `toHaveValue("2")` after licence click | 5 s default | 15 s |
| `clause-panel.spec.ts` keyboard test | `toHaveValue("3")` after Enter | 5 s default | 15 s |

Justification: the first row is the exact expect that failed in R1
(expected "2", got "1" within 5 s) when the viewer re-render ran slow
under contention. The other four are the same render path — the
page-number label reflecting a navigation — so they carry the same
exposure. Expected values, selectors, and flows are unchanged.

### 2.4 Sign-in dashboard wait 15 s → 30 s (both files, added after the trial run)

The trial full run (§3) failed `upload-viewer`'s overflow test in
`signIn`: the dev-token POST returned 200 (API log), but the dashboard
navigation had not landed within 15 s under the run's extreme
contention. The same 15 s wait is raised to 30 s in both files'
`signIn` helpers — same URL pattern, the wait is for the frontend
navigation, and 30 s matches the other per-step expects in the same
helpers (`waitReady` already uses 30 s). The identical 15 s wait in
`segment-action.spec.ts` / `risk-candidates.spec.ts` is flagged in §5,
not changed (not my files).

## 3. Trial-run results (TRIAL — not the gate run)

The coordinator runs the final clean gate run itself. This section is
the trial only.

### 3.1 Environment incidents during the trial

- **VM replacement mid-round (~15:50 UTC).** An exec-service restart
  killed the first trial attempt after 3 tests (clause-panel PDF 20.5 s,
  DOCX 15.8 s, keyboard 12.1 s — all passing) and took down the API, the
  web server, and PostgreSQL; apt binaries and the `postgres` OS user
  were wiped while `.pgdata` survived. Recovery followed the documented
  path (`docs/SETUP.md` §0.5): `apt-get update` (exit 0; slow, ~9 min),
  `chmod o+x /home/hatch`, and the cluster came back via the pgserver
  fallback binaries (postmaster PID 3930, PostgreSQL 16.2, port 5433,
  clean shutdown 15:50:32 UTC in the log; `alembic` still
  `009_m3b_risk_findings`). The API was restarted (uvicorn, `/ready`).
  A second trial attempt then ran to completion. The interrupted
  attempt's 4 uploads (A×2, B×1, C×1, 15:49–15:50 UTC) counted against
  the quota window for the real attempt — see §3.2.
- **Quota window at trial start (16:01 UTC):** A = 2, B = 1, C = 1 in
  the last hour (the interrupted attempt). A full run needs 9 more A
  uploads, so the 9th (upload-viewer overflow, the last test) was
  predicted to be at risk; it in fact failed earlier, in `signIn`
  (§3.2), before any upload.

### 3.2 Full trial run (`.tmp/r2f-playwright-trial2.log`, 16:02–16:24 UTC)

**27 passed / 4 failed / 0 skipped, 21.2 min** (R1: 28/31 in 7.3 min —
the box was far more contended this run; per-test times roughly doubled
or tripled, e.g. clause-panel PDF 45.8 s vs 29.6 s in R1).

Per-test timings (post-change):

| Test | R1 | Trial |
|---|---|---|
| clause-panel PDF | 29.6 s | 45.8 s ✓ |
| clause-panel DOCX | 10.3 s | 28.6 s ✓ |
| clause-panel keyboard | 11.6 s | 36.8 s ✓ |
| clause-panel cross-tenant | 12.1 s | 33.2 s ✓ |
| clause-panel overflow | 30.3 s ✘ | 1.3 m ✓ |
| risk-candidates happy / idempotent / re-segment | 10.8 / 11.0 / 12.6 s | 37.0 / 48.9 / 44.8 s ✘ (assertion, see below) |
| risk-candidates NOT_SEGMENTED / empty / cross-tenant / overflow | 11.3 / 10.3 / 19.5 / 15.4 s | 30.5 / 26.6 / 48.4 / 43.7 s ✓ |
| segment-action (6 tests) | 13.4–24.3 s | 23.0–33.2 s ✓ |
| smoke (4 tests) | 1.4–5.2 s | 3.0–4.1 s ✓ |
| upload-viewer PDF / DOCX / oversized / wrong-type | 18.5 / 9.2 / 5.0 / 5.2 s | 13.6 / 17.3 / 13.5 / 17.1 s ✓ |
| upload-viewer encrypted / keyboard-nav / scanned / aborted | 7.0 / 15.4 ✘ / 10.5 / 6.7 s | 14.7 / 28.1 / 27.3 / 21.9 s ✓ |
| upload-viewer overflow | 30.3 s ✘ | 2.7 m ✘ (sign-in stall, see below) |

Every test this workstream changed — all five clause-panel tests, and
upload-viewer except the overflow test — passed, including both
previously failing timing tests (clause-panel overflow, now 1.3 m
inside the 120 s budget; upload-viewer keyboard-nav, now 28.1 s with
the 15 s navigation waits). Under this run's contention the old 30 s
budget would have failed clause-panel tests 1–5 outright (all
28.6–78 s).

### 3.3 The 4 failures — none is a timing failure in my scope

**Three risk-candidates assertion failures (happy path, idempotent,
re-segmentation).** Each fails on the diagnostics line: the page shows
`Rule set m3b-rules-3 · Classifier m2c-rules-1 · Purpose evaluation`
while the spec expects `m3b-rules-2` (verified in the Playwright
error-context snapshots). The analysis itself is fine — "Analysis
complete — 11 potential issues" with Candidates 11 · Abstentions 15 ·
Rejected 0 in all three. Another R2 workstream bumped
`RULE_SET_VERSION` to `m3b-rules-3` in the shared working tree
(`backend/app/services/risk_rules.py` modified, uncommitted), so the
spec's `m3b-rules-2` strings are stale against the in-flight backend.
NOT a timing failure, NOT fixable by a timeout, and NOT mine to fix:
changing the expected version string would be a test-expectation
change, which this workstream is forbidden to make. The coordinator /
rule workstreams need to align the spec's version strings with the
final R2 rule version before the gate run. (The NOT_SEGMENTED test,
which also analyzes, passed — its flow never reads the diagnostics
line.)

**One upload-viewer overflow failure (sign-in stall).** Failed in
`signIn` at `toHaveURL(/\/dashboard/, { timeout: 15_000 })` — URL
stayed at `/sign-in` for 15 s; test duration 2.7 m with "Tearing down
context exceeded the test timeout of 120000ms". The API log shows the
dev-token POST returned 200 with no 429/500/traceback anywhere in the
run, so the API call succeeded and the dashboard navigation/render
stalled under contention. No upload was attempted, so this is not a
quota failure. The §2.4 change (sign-in wait 15 s → 30 s) addresses
exactly this wait; the test is re-run separately in §3.4.

### 3.4 Single-test re-run: upload-viewer overflow (after the quota window)

**PASSED.** `npx playwright test upload-viewer.spec.ts -g "no horizontal
overflow"`, run 16:50–16:52 UTC (`.tmp/r2f-playwright-rerun-overflow.log`):
**1 passed in 1.5 min; the test itself took 49.4 s.** Quota at re-run
start: A = 8 in the last hour (the two 15:49–15:50 uploads had aged
out); the re-run's upload landed 16:51:28 UTC (A = 9 afterwards). The
test that failed in the full trial at the 15 s sign-in wait now passes
with the 30 s wait (§2.4) and the 120 s budget — same code path, same
assertions (overflow 0 at all four widths).

Combined trial evidence: 27/31 in the full run plus this 1/1 re-run =
28 of the 31 tests passing, with the 3 remaining failures all the
`m3b-rules-2` vs `m3b-rules-3` expectation drift in §3.3, which is
outside this workstream. No timing failure remains unaddressed.

## 4. What was deliberately not changed

- **`web/src/*` and all backend code:** untouched. No production
  security control touched.
- **No assertion, expectation, selector, or flow:** every expected
  count (15/27 clauses, 11 candidates), label, and page number is
  byte-identical to before. The `m3b-rules-2` strings in
  `risk-candidates.spec.ts` were left stale against the in-flight
  `m3b-rules-3` backend on purpose (§3.3) — updating them is an
  expectation change for the coordinator, not test maintenance.
- **`waitForLoadState("networkidle")` calls:** kept as-is. R1's
  diagnostic proves warm `networkidle` resolves in 1.1–2.5 s; the
  failures were budget exhaustion, not slow waits. Replacing them with
  content waits would be a rewrite without evidence. Every
  `networkidle` is already followed by a content expect (the actual
  readiness signal), so the waits add no fragility of their own.
- **Other per-step timeouts:** `waitReady` 30 s, `toHaveURL` 15 s in
  `createContract`, segment/analyze 15 s expects — no observed failure,
  left alone.
- **No global `expect` timeout change:** only the five navigation
  expects (§2.3) and the two sign-in expects (§2.4) were raised; the
  5 s default stands everywhere else.
- **No config change beyond the timeout:** `webServer.timeout`
  (120 s), `workers: 1`, `fullyParallel: false`, reporter, and
  `trace: on-first-retry` are unchanged.
- **No E2E data changes:** the 3-user rotation for the 10/hour/user
  quota is unchanged; no upload state is shared between specs; the
  warm-ups reuse existing versions and upload nothing.

## 5. Remaining flakiness and recommendations for the coordinator

1. **Re-run §3.4 DONE** — upload-viewer overflow passes standalone
   (49.4 s, 16:50–16:52 UTC) after the sign-in wait fix.
2. **Rule-version drift blocks the gate run independently of timing:**
   the `m3b-rules-2` expectations in `risk-candidates.spec.ts` (and
   `docs/m3/13` §5, `docs/API.md` examples) must be aligned with the
   final R2 rule version (`m3b-rules-3` in the working tree at trial
   time) before the gate run — otherwise the same three tests fail
   regardless of timeouts.
3. **Same 15 s sign-in wait in the other two suites:**
   `segment-action.spec.ts` and `risk-candidates.spec.ts` carry the
   identical `toHaveURL(/\/dashboard/, { timeout: 15_000 })` in their
   `signIn` helpers. The §2.4 evidence (dashboard navigation stalling
   past 15 s under contention) applies equally there; consider the
   same 15 s → 30 s raise when those files are next touched.
4. **Run-to-run contention varies ~3×** (full suite 7.3 min in R1 vs
   21.2 min in this trial, same tree modulo in-flight R2 backend
   changes). The 120 s ceiling absorbed it this time (slowest passing
   test 78 s), but a future heavily contended gate run could still
   press against it — the overflow tests are the long pole (78 s and
   162 s attempts). If the gate run ever times out an overflow test
   again, the next step is splitting the 4-width loop, not raising
   the ceiling further without evidence.
5. **Quota headroom for the gate run is one upload on user A** (§1.3).
   The gate run needs a fully clear hour window and no concurrent
   uploads from other workstreams, or its last A test 429s. The
   14:44 UTC uploads by another workstream during this round show
   concurrent E2E activity is real.

## 6. Frontend checks (post-change)

| Check | Result |
|---|---|
| `npx tsc --noEmit` (after both edit rounds) | exit 0, clean |
| `npx eslint` on the three changed files (after both edit rounds) | exit 0, clean |
| Vitest (`npx vitest run`) | 63 passed / 0 failed, 9 files (35.0 s) |

Logs: `.tmp/r2f-tsc.log`, `.tmp/r2f-eslint.log`, `.tmp/r2f-vitest.log`
(second-round tsc/eslint: `.tmp/r2f-tsc2.log`, `.tmp/r2f-eslint2.log`).
Trial logs: `.tmp/r2f-playwright-trial.log` (interrupted attempt, 3/3
passing before the VM replacement),
`.tmp/r2f-playwright-trial2.log` (full trial, 27/31),
`.tmp/r2f-playwright-rerun-overflow.log` (single-test re-run, 1/1).
Quota scripts (scratch, kept in `.tmp/`): `.tmp/quota-check.py`,
`.tmp/quota-check2.py`, `.tmp/quota-after.py`, `.tmp/db-check.py`.

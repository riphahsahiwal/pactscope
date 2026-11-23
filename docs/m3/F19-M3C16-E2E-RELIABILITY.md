# F-19 M3C-16 — E2E (Playwright) reliability note

Date: 2026-11-23. Workstream E. Branch: `work/m3-closure-hardening-e`.
Baseline: 36/36 Playwright (F-18 post-merge verification on `main` @ `f5371ac`).

## What changed

- New `scripts/e2e-preflight.sh`: fail-fast readiness + quota check
  (cluster up on :5433, 3 corpus operators seeded, API answering
  `/api/v1/health` on :8001, per-user upload-quota headroom for one
  full run). Read-only; it never uploads, seeds, or changes a limit.
  Run it before every Playwright run and record its output.
  Implementation note (2026-11-23): the quota query must run as the
  superuser — the app role is RLS-scoped and sees 0 rows without
  `app.current_user_id` set, which first shipped as a false GO with
  all users at 0/10. Fixed and verified: after run 1 it reported
  A 7/10, B 6/10, C 5/10 and NO-GO.
- Nothing else in the suite changed. No limit was raised, no rate
  limit bypassed, no 429 hidden, no test weakened. Upload quotas and
  the 3-user rotation are production behaviour and stay as they are.

## Quota arithmetic (why two back-to-back runs cannot both pass)

One full run makes 25 accepted uploads (rejected/aborted uploads
create no row and do not count):

| user | per-run accepted uploads | cap/hour | headroom after one run |
|------|--------------------------|----------|------------------------|
| A synthetic-operator-a@example.invalid | 10 | 10 | 0 |
| B synthetic-operator-b@example.invalid | 7 | 10 | 3 |
| C synthetic-operator-c@example.invalid | 8 | 10 | 2 |

Two consecutive runs need ~50 uploads against a 30/hour total budget
(3 users x 10/hour). User A is exactly at cap after a single run, so
the second run 429s on A's upload tests. This is a property of the
production quota, not a test defect, and it cannot be fixed by
reordering: no ordering fits 50 uploads into 30 slots.

## Verdict on the two-consecutive-runs bar

**FAIL as specified** (two consecutive complete runs without a quota
wait). Two independent reasons, both measured this session:

1. **Quota arithmetic.** One full run needs 25 accepted uploads (A 10
   / B 7 / C 8) against a 30/hour total budget; two runs need ~50.
   After run 1 the preflight measured A 7/10, B 6/10, C 5/10 used
   (18 uploads landed; fewer than 25 because 5 clause-panel tests
   were skipped and 2 risk-candidates tests failed before uploading).
   An immediate second run is short 7 / 3 / 3 uploads — the preflight
   correctly reports NO-GO. Full headroom for user A returns only
   after its last run-1 upload ages out (~1 hour after the run).
2. **Run 1 itself did not pass.** Run 1 (2026-11-23, preflight GO at
   16:31 UTC, all users 0/10) finished **26 passed / 6 failed /
   4 skipped in 39.2 minutes** (log:
   `tmp/playwright-run1.log` in the workstream E worktree). All 6
   failures are timeouts under severe VM contention, not content
   assertions and not 429s: clause-panel `beforeAll` warm-up compile
   exceeded its 120 s hook timeout (cold `/sign-in` compile alone
   took 112.3 s), which skipped the other 4 clause-panel tests;
   risk-candidates create/upload navigation timeouts (15 s / 5 s);
   upload-viewer "Open document" navigation timeouts (5 s default);
   upload-viewer overflow test hit the 120 s test timeout on a
   `page.goto`. The run took 39.2 min vs the 12.7–25.6 min baselines
   because sibling workstreams ran full pytest suites for its whole
   duration on the shared 1.5-CPU VM. No production code changed in
   this workstream (test helpers, comments, scripts, docs only), so
   nothing in the failures implicates the closure-hardening changes.

A fresh two-run attempt needs a quiet window (no sibling full suites)
plus the quota window rolled; see the procedure below. Do not mark
the bar PASS on this evidence.

## Reproducible run procedure

1. `bash scripts/db-start.sh` (cluster up on :5433; refuses with a
   diagnostic if binaries/ownership are broken after a VM
   replacement — see `docs/SETUP.md` §0.5).
2. `python3 scripts/seed.py` if the corpus operators are not seeded
   (idempotent; check with the preflight, do not reseed blindly).
3. Start the API: `make dev-api` (uvicorn on :8001). The Playwright
   config auto-starts the web dev server on :3001.
4. `bash scripts/e2e-preflight.sh` — proceed only on GO; record the
   per-user table. On NO-GO, wait until the oldest in-window uploads
   age out (oldest + 1 hour) and re-run the preflight.
5. Pre-warm the web dev server when the VM is contended: start
   `npm run dev -- -p 3001` by hand and wait for `/sign-in` to
   return 200 (cold `/sign-in` compile took 112.3 s under load on
   2026-11-23, past the config's 120 s webServer timeout, which
   killed run 1's first attempt). The Playwright config reuses an
   already-running server (`reuseExistingServer: true`).
6. `cd web && TMPDIR=$PWD/../tmp npx playwright test` (or
   `make e2e` from the repo root). Record tests passed/total,
   duration, and the log path.
7. For a second full run: wait until the first run's uploads are over
   an hour old (preflight GO again), then repeat from step 4. Do not
   start the second run early — it will 429 on user A.
8. If a run fails mid-suite on 429, that is quota exhaustion, not a
   product regression: note the failing user, wait out the window,
   and re-run from step 4. Never raise the limit to make a run pass.
9. If a run fails on navigation/hook timeouts (not assertions), that
   is VM contention, not a product regression: check for sibling
   suites running (`ps` for `pytest tests/`), re-run in a quiet
   window from step 4. Never lengthen timeouts to make a run pass
   without a workstream decision.

## Known environmental constraints

- The suite depends on the dev DB, the 10/hour/user quota, and
  dev-server compile time under VM contention (1.5 CPU). A VM
  replacement mid-session wipes the PostgreSQL binaries and the
  `postgres` OS user; recovery is `scripts/db-start.sh` after an apt
  reinstall (see `docs/SETUP.md` §0.5).
- Other workstreams running Playwright against the same shared dev DB
  consume the same quota; coordinate runs or the preflight will
  (correctly) refuse.

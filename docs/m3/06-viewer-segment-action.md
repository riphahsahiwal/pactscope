# M3-A · 06 — Viewer "Segment clauses" Action

- **Status:** implemented (workstream E, M3-A)
- **Owner workstream:** E (viewer segment action, frontend only)
- **References:** `docs/m2/09-clause-viewer.md` (read-only panel; the
  deliberate no-"Segment"-button omission this workstream reverses
  by founder authorisation of M3-A workstream E),
  `docs/API.md` §5 + §12a (`POST /documents/{id}/segment` — 200,
  409 unless ready/partial),
  `docs/m2/01-segmentation-design.md` §7 + §13–§14
  (re-segmentation deletes all clauses of a version and re-inserts;
  clause IDs are replaced; previously verified evidence references
  become stale),
  `docs/TESTING.md` §4 (frontend/E2E conventions)
- **Files:** `web/src/components/segment-action.tsx` (new),
  `web/src/app/contracts/[id]/documents/[versionId]/page.tsx`
  (wiring only),
  `web/src/components/__tests__/segment-action.test.tsx` (new),
  `web/e2e/segment-action.spec.ts` (new)
- **No backend change. No new endpoint.** No edit to
  `web/src/lib/api.ts`: the action reuses the existing
  `segmentDocument()` and `listAllClauses()` helpers.
  `web/src/components/clause-panel.tsx` is untouched.

## 0. Summary in plain English

The document viewer gains a **Segment clauses** action, directly
above the read-only Clauses panel. The first segmentation runs
immediately; a second one first asks for explicit confirmation,
because re-segmentation replaces the whole clause set, including
every clause ID, and any previously verified evidence that refers
to the old IDs becomes stale. While a request is in flight the
button is disabled and a double-click cannot submit twice. Success
shows the new clause count and the classifier version; failure
shows a plain-language reason (never a raw code) with a Retry
button. The clause panel itself stays read-only: no editing, no
approve/reject, no risk UI.

## 1. Where the action lives, and why

The action is its own component, `SegmentAction`
(`web/src/components/segment-action.tsx`), mounted in the viewer
page in the same `extraction_status !== "failed"` block as the
clause panel, directly above it. It is deliberately NOT inside
`ClausePanel`: the panel is a read-only inspection surface (M2-C
§0/§9) and this is a version-level mutation, so the two concerns
stay separate and the panel's tests and contract are unchanged.

The panel does not take a refresh prop. After a successful
segmentation the page remounts the panel with a new React `key`
(`segmentationRefresh` state), which refetches the clause list —
the old clause IDs no longer exist, so a remount is the correct
refresh, not a patch of the old list. The page also clears its
`activeClause` on success, for the same reason: the active clause
refers to an ID that no longer exists.

The action mounts only where the panel mounts: a `failed`
extraction shows neither (the page's existing extraction-failed
banner covers that state), and a cross-tenant version 404s at the
viewer level (`getVersion`), so the action never mounts for a
foreign document. As defence in depth, the action also renders
nothing if its own clause-count fetch 404s.

**Naming (regression found and fixed in verification).** The
section is labelled "Segmentation" (aria-label + heading), NOT
"Segment clauses": Playwright/TL accessible-name matching is
substring-based, so a region named "Segment clauses" made the
pre-existing M2-C spec's `getByRole("region", { name: "Clauses" })`
resolve to two elements (strict-mode violation, 3 failures in
`e2e/clause-panel.spec.ts`). Renaming the section — the button
keeps its "Segment clauses" label — restores the old spec
unchanged. No other spec or component queries a "Clauses" region
or heading.

## 2. States

| State | What the user sees |
|---|---|
| Checking | Button disabled, "Checking clauses…", while the action learns whether a segmentation already exists (one `listAllClauses` call on mount). The button never fires before this answers, so a first click can never skip a required confirm step. |
| Idle, no segmentation | "Segment clauses" button + "Split this document into clauses so they can be listed and inspected below." Clicking segments immediately — no confirm step. |
| Idle, segmentation exists | "Segment clauses" button + "This document already has a segmentation. Segmenting again replaces it with a fresh one." Clicking opens the confirm step. |
| Confirming | Inline `role="alertdialog"` (see §3). |
| Processing | Button disabled, "Segmenting…", plus "Segmenting clauses…" (`role="status"`). A second activation is dropped by an in-flight ref guard as well as by the disabled button (see §4). |
| Success | "Segmented N clauses using {classifier_version}." (`role="status"`, `aria-live="polite"`), plus "The clause list below has been refreshed." The panel remounts and lists the new clauses. |
| Error | The plain-language reason (`role="alert"`, `aria-live="polite"`), plus a "Retry segmentation" button. Retry re-issues the request directly — the user already confirmed the replacement, if one was needed, so it is not asked again. |

## 3. Confirm flow (replace)

When a segmentation already exists, clicking **Segment clauses**
opens an inline `role="alertdialog"` titled "Replace the existing
segmentation?" with this body, in plain words:

> This document already has a segmentation. Segmenting again will
> replace it: the current clauses will be deleted and replaced
> with a fresh set, including new clause IDs. Any previously
> verified evidence that refers to the old clause IDs will become
> stale and will need to be checked again.

Buttons: **Replace clauses** (danger variant) and **Cancel**.
This is a real user gesture — a button click — never
`window.confirm`. There is no dialog component in the tree (only
`ui/button`), so the alertdialog is built from plain buttons with
focus management: focus moves to Cancel (the safe action) when the
dialog opens, Escape closes it, and focus returns to the trigger
on close. Cancelling sends no request and leaves the clauses
untouched (asserted in Vitest and E2E by counting segment POSTs).

Edge case, recorded honestly: if the mount-time clause-count
fetch fails for a reason other than 404, the action falls back to
treating the version as already segmented (confirm required) — the
safe direction, an extra click rather than a silent replace.

## 4. Preventing accidental repeated requests

Two layers, both tested:

1. The button is disabled while a request is in flight
   (`disabled` + "Segmenting…").
2. An `inFlight` ref guard in `runSegment()` drops any second
   activation that arrives before React re-renders — the race a
   double-click can actually win.

Vitest asserts exactly one segment POST for a double-click
against a deferred promise; Playwright asserts one network
request for a real double-click against a delayed route.

## 5. Error mapping

`segmentErrorMessage(err)` (exported from `segment-action.tsx`,
unit-tested) maps `ApiError` to plain language; no raw code or
status number ever reaches the user:

| Condition | Message shown |
|---|---|
| 409 (version not ready/partial) | The server's own message, which is already plain language: "Only a ready or partially extracted document version can be segmented." (Reused, not paraphrased, so it cannot drift from the server rule.) |
| 404 | "This document is no longer available. It may have been removed, or you may no longer have access to it." |
| 401 | "Your session has expired. Sign in again and try again." |
| 429 | "Too many requests. Wait a little while and try again." |
| Network failure (status 0 / fetch failure) | "Could not reach the local API. Check the connection and try again." |
| Anything else | The API message when present, else "Segmentation failed. Try again." |

The 409 path is reachable from the UI whenever a version is not
yet ready/partial (the action is mounted for every non-`failed`
version, including `queued`/`processing` ones); the E2E error
test replays the server's exact 409 envelope via route
interception so the failure is deterministic, and retry then
succeeds against the real API.

## 6. What is deliberately not built

- **No clause editing, approve/reject, or risk controls.** The
  action segments; the panel inspects. A Vitest test asserts no
  edit/approve/reject/risk control exists in the action's section.
- **No new endpoint, no `api.ts` change.** `segmentDocument()`
  and `listAllClauses()` already served the action.
- **No new dependency.** Only the existing `ui/button` (with its
  `danger` variant for "Replace clauses") is used; the confirm
  dialog is plain buttons, not a new dialog library.
- **No `window.confirm`.** See §3.
- **No PDF text-layer highlight, no hierarchy display.** Out of
  scope; unchanged from M2-C (`docs/m2/09` §9).

## 7. Accessibility and responsive decisions

- The trigger is a real `<button>` with a visible focus ring
  (from `ui/button`'s `focus-visible` styles); the confirm
  dialog is keyboard operable (Tab between its two buttons,
  Escape closes, focus returns to the trigger).
- Status changes are announced via `aria-live="polite"`
  (`role="status"` for processing/success, `role="alert"` for
  errors); the confirm dialog is `role="alertdialog"` with
  `aria-labelledby`/`aria-describedby`.
- Uncertain/error state is text, never colour alone (M1 rule).
- Layout: full-width section above the panel, wrapping buttons,
  no fixed widths; the exact-text block and dialog scroll/wrap
  internally. Verified at 360/768/1024/1280 px with zero
  horizontal overflow, including with the confirm dialog open at
  360 px (E2E viewport test, M1 pattern).

## 8. Verification

- Vitest `web/src/components/__tests__/segment-action.test.tsx`
  — 11 tests: direct first segmentation with count + version,
  processing/disabled + double-click single-POST, confirm text +
  Cancel sends nothing + focus return + Replace sends one POST,
  Escape closes without segmenting, 409 plain message + retry
  succeeds, network failure + retry offered, 404 count fetch
  renders nothing, no edit/approve/reject/risk controls +
  `aria-live`, singular "1 clause", plus `segmentErrorMessage`
  unit tests (409/404/401/429/network). Full suite: 47 passed
  (8 files) — was 36 before this workstream.
- Playwright `web/e2e/segment-action.spec.ts` — 6 tests: happy
  path (gold NDA → 15 clauses, `m2c-rules-1`, panel lists 15 in
  order); confirm-replace (Cancel sends no POST, Replace sends
  one, clause IDs all change, count stays 15); error + retry
  (intercepted exact-409 envelope → plain message, no
  CONFLICT/409 text, retry succeeds); double-click → one segment
  request; cross-tenant → no action and no panel; no overflow at
  360/768/1024/1280, including with the dialog open at 360 px.
  Run 2026-11-19 against live API :8001 + dev server :3001:
  **6 passed (2.0 min)** — after two earlier runs diagnosed as
  environment flakes, not product failures: run 1 (1 passed / 5
  failed) ran concurrently with a production `next build` on the
  same 1.5-CPU VM and every failure was a navigation/load timeout;
  run 2 (4 passed / 2 failed) failed the first two tests on cold
  Turbopack compiles of the contract/viewer routes (30 s default
  test timeout). The fix, in the spec, is a `beforeAll` warm-up
  (sign in + visit `/contracts/new` + an existing viewer URL, so
  all routes are compiled before the first test) and a 120 s
  per-test timeout (`test.describe.configure`); per-step expects
  keep their tighter timeouts. The same re-run round also caught
  a real regression (see §1, "Naming"): 3 failures in the
  pre-existing `e2e/clause-panel.spec.ts`, fixed by renaming this
  section to "Segmentation" with the old spec untouched.
  Post-rename verification, same day: `e2e/clause-panel.spec.ts`
  **5 passed**; `e2e/segment-action.spec.ts` 4 passed / 2 failed,
  both failures the documented 10-uploads/hour/user limit (the
  page showed "Too many uploads. You can upload up to 10 files
  per hour."; all three rotation users were at exactly 10 in the
  sliding window, verified by DB query) — not a product failure.
  The 2 blocked tests were re-run individually in a fresh quota
  window and both passed (error + retry 10.2 s, viewports
  15.3 s), completing the 6/6 coverage after the rename.
- `npm run typecheck`, `npm run lint`, `npm run test`,
  `npm run build` — all clean (see the workstream report for
  exact counts).

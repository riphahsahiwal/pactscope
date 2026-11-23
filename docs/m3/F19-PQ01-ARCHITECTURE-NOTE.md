# PQ-01 architecture note — zero-candidate runs lose diagnostics on revisit

**Status: DEFERRED to M5. No implementation in the F-19 package.**
**Author: PactScope F-19 Workstream F (product truthfulness UI).**
**Date: 2026-11-23. Decision: F-19 (M3 closure-hardening package).**

## 1. The problem, precisely

The candidates panel loads run diagnostics (`GET /analysis-runs/{run_id}`
+ `GET /analysis-runs/{run_id}/outcomes`) only when it knows a run id.
It learns the run id in exactly two ways (`web/src/components/candidates-panel.tsx`,
`knownRunId`): from the newest finding's `analysis_run_id`, or from the
Analyze action's last successful POST in the current session.

A run that produced **zero candidates** leaves no finding behind, so in a
later session there is nothing to derive a run id from — and there is no
other way to discover the run. The panel then shows "Run an analysis to see
run diagnostics for this version", even though a completed run with real
diagnostics (abstentions, rejected verifications, rule versions) exists.
Recorded in `docs/m3/13-m3b-viewer-surface.md` §6 item 2 and in the panel's
own code comment. This is the one PQ item that needs an API decision: every
other PQ fix in the F-19 package is presentation of data the API already
returns.

Constraints any fix must respect (standing rules, not new):

- **Tenant authorization.** A run belongs to a contract inside an
  organization. Any new read path must return 404 cross-tenant, exactly
  like `GET /analysis-runs/{run_id}` does today — never a 403 that
  confirms the run exists, never a list that leaks another tenant's runs.
- **Immutability.** Analysis runs are immutable (AGENTS.md rule 9).
  Discovering a run must never mutate it, and a "latest run" pointer must
  never rewrite history — re-analysis creates a new run.
- **Content-free diagnostics.** Run summaries and outcome counts contain
  no contract text. A run-listing response must stay that way: run
  metadata + counts only, never findings, spans, or quoted text.
- **No silent activation.** A run list is also the natural home of the
  M5 review workspace; listing runs must not imply reviewer decisions,
  report export, or any M5 capability exists yet.

## 2. Option A — list-runs endpoint (new API surface)

**Shape:** `GET /contracts/{contract_id}/analysis-runs` (contract-scoped,
paginated, newest-first), or version-scoped
`GET /documents/{version_id}/analysis-runs`. Each item is the existing
`AnalysisRun` shape (id, version, status, rule/classifier/taxonomy/rubric/
verifier versions, run purpose, summary counts, created/completed at) —
the same shape `GET /analysis-runs/{run_id}` already returns, so no new
schema type is needed. A version-scoped variant answers the panel's exact
question ("the latest run for this version") with one call; a
contract-scoped variant also serves the M5 run-history view.

**Security trade-offs.** New API surface, so it needs the same treatment
as every other endpoint: `get_current_user` + organization-membership
check, 404 cross-tenant, pagination bounds, and tests for cross-tenant
listing (an empty list for a foreign contract, never the runs). The
enumeration risk is bounded because run ids are UUIDs and the response is
content-free — but the endpoint must not accept an arbitrary
`document_version_id` filter that lets a caller probe versions outside
the contract. No RLS change is needed if the repository filters by the
caller's membership the way the existing run/outcomes reads do; that
filtering is the part to get reviewed.

**Usability trade-offs.** Fixes the reported case completely and
generally: any past run — zero-candidate or not — is revisitable, and the
reviewer can compare runs across re-segmentations instead of seeing only
the latest. It is also the only option that gives M5 a run history to
build on. Cost is the highest of the three: new route + repository query
+ API tests (including cross-tenant) + a UI list (or at minimum a
"latest run" selection) + docs. It also creates a new decision: what
"latest" means when several runs exist for one version (newest completed
run is the obvious rule, but it must be stated, and a failed run must
never be presented as the version's diagnostics).

**Verdict on this option:** the durable fix, and the one the M5
review-workspace design should adopt. Not the smallest fix.

## 3. Option B — persisted last-run reference (schema change, no new endpoint)

**Shape:** store the latest completed run id per document version on the
server, so `GET /documents/{version_id}` (or the findings/analysis
response) can return it. Concretely that is a new nullable column on
`document_versions` (e.g. `last_analysis_run_id`, FK to `analysis_runs`)
via a new Alembic migration — the Alembic-only rule applies, and no
applied migration is ever edited. The panel then reads the run id from
the version it already fetches, with no new endpoint and no new fetch.
An alternative with no migration is stuffing the id into the version's
existing `extraction_metadata` JSON — cheaper, but that field is
extraction metadata, not run provenance, and a run pointer hidden in it
would be undiscoverable and untyped; not recommended.

**Security trade-offs.** Minimal new surface: no new endpoint, and the
reference is only ever returned to a caller who can already read the
version, so the tenant check is the existing version read — no new
authorization path to get wrong. The migration itself is the risk to
manage: a backfill for existing versions (NULL = "no run yet", which is
already the panel's current behaviour), a downgrade path, and the FK
discipline (a run row must never be deleted while a version points at
it; runs are never deleted today, but the constraint should say so
rather than assume it).

**Usability trade-offs.** Fixes exactly the reported case — the latest
run's diagnostics survive a revisit — and nothing else. A reviewer can
never reach an older run, compare two runs, or recover the diagnostics
of a run superseded by a re-analysis. It also bakes in a "latest wins"
semantic: after a re-segmentation the pointer must be cleared or
re-pointed (a stale pointer to a pre-resegmentation run would show
diagnostics for a segmentation that no longer exists — fail closed by
clearing the pointer whenever a new version is created or a version is
re-segmented, and by the panel verifying the run's
`document_version_id` matches the version it is showing).

**Verdict on this option:** the narrowest server-side fix, but it pays a
migration for one run's worth of history. Dominated by Option A unless
the founder explicitly rules run history out of scope.

## 4. Option C — reuse the existing analysis response (client-side only, no backend change)

**Shape:** keep the completed run's POST response where the panel can
find it later in the same browser: `sessionStorage` keyed by document
version id (or in-memory state if only same-mount revisits matter),
written on a successful Analyze and read on mount when no finding
yields a run id. No endpoint, no migration, no schema change. The
cached entry must be validated before use — run id + document version
id must match the version being shown, and the entry must be dropped
when the version is re-segmented (a new segmentation invalidates the
run it supersedes) — otherwise the panel could show diagnostics for a
run that no longer describes the current segmentation.

**Security trade-offs.** No new server surface at all, and the cached
data is data the same user was already authorized to see (their own run
response), so there is no new disclosure. The residual risks are all
client-side: the cache lives in one browser only, it is readable by any
script on the same origin (same as the session token already is — no new
exposure class), and it must never be written to `localStorage` shared
across sessions without an expiry, or a stale run could outlive the
version it describes. No cross-device, cross-user, or shared-machine
story.

**Usability trade-offs.** Fixes the same-session revisit only. The
reported complaint is "come back later" — a reviewer who closes the tab,
switches machine, or returns tomorrow still loses the diagnostics,
because the cache is gone. It also adds a client-side staleness hazard
that Options A and B do not have: the UI must police cache validity
itself, and any bug there shows wrong-run diagnostics — the exact
failure mode the evidence rules exist to prevent. Its one real advantage
is cost: a few dozen lines, no backend review, no migration, shippable
immediately.

**Verdict on this option:** a stopgap, not a fix for the reported case.
Only worth doing if a same-session improvement is wanted before M5, and
even then it must carry the version-match + drop-on-resegment guards.

## 5. Recommendation

**Recommend Option A (list-runs endpoint), decided and built as part of
the M5 review-workspace design — not as a standalone F-19 change.**

Reasons: (i) it is the only option that fixes the reported "come back
later" case in full, for every run, on every device; (ii) M5 needs a run
history anyway, so building the endpoint inside M5 avoids paying for a
narrower mechanism (Option B's migration, or Option C's client cache)
and then replacing it; (iii) its costs — new endpoint, tenant tests,
"latest run" rule — are exactly the design decisions M5 already has to
make about runs. Option B is the fallback if the founder rules run
history out of scope and wants only the latest run recoverable. Option C
is not recommended as the fix: it leaves the reported case broken across
sessions, which is the case that was reported.

**What stays open (PQ-01 remains open):** the founder decision on which
option (A recommended), the endpoint scope (contract vs version), the
"latest run" rule, and the M5 placement. No endpoint, persistence
mechanism, migration, or client cache was built in F-19. The panel's
"run an analysis" diagnostics note for zero-candidate revisits is the
current honest behaviour until that decision lands.

# M3-B Persistence Gate + Analysis APIs — Implementation Record (Workstream C2)

**Status:** IMPLEMENTED, local only, uncommitted (coordinator commits).
**Files owned by this workstream:** `backend/app/services/analysis.py`,
`backend/app/repositories/risk.py`, `backend/app/schemas/risk.py`,
`backend/app/api/v1/analysis.py`, `backend/app/api/v1/router.py` (mount only),
`backend/tests/integration/test_analysis_gate.py`,
`test_analysis_runs.py`, `test_analysis_api.py`, this document,
`docs/API.md` (risk-endpoint sections only).
**Design source:** `docs/m3/07-m3b-risk-design.md` (§3, §6, §8.3, §10.4–§10.5),
`docs/m3/03-evidence-verifier.md`, `docs/m3/04` §2, `docs/m3/10-m3b-schema.md`.
**Engine (read-only import):** `backend/app/services/risk_rules.py`
(`m3b-rules-1`, C1). **Verifier (read-only import):**
`backend/app/services/evidence.py` (`evidence-verifier-1`, M3-A C).

> Plain English: this workstream turns the C1 rules engine's
> candidates into stored, evidence-verified review prompts — or
> rejects them. Every candidate is verified span-by-span against
> the exact stored document version before anything is stored; a
> candidate that fails verification leaves no trace except a
> content-free rejection record. Runs are synchronous, recorded
> as rows, and idempotent; a failed run leaves no verified
> findings behind and can be retried cleanly. Nothing here is
> reviewed or approved by a qualified legal expert (D-10 OPEN);
> all output is provisional review prompts for synthetic
> evaluation material.

## 1. What was built

| Piece | File | What it does |
|---|---|---|
| Run orchestration + gate | `backend/app/services/analysis.py` | `run_analysis` (preconditions, idempotency, engine call, per-candidate gate, abstentions, completion/failure); `gate_candidate` (separately callable gate); `record_abstentions`; `compute_input_fingerprint` / `compute_clause_set_hash` |
| Persistence operations | `backend/app/repositories/risk.py` | `create_run`, `get_run`, `get_run_by_fingerprint`, `get_latest_completed_run`, `update_run_status`, `create_finding`, `create_evidence_span`, `create_finding_evidence`, `create_rule_outcome`, `list/count_findings_for_contract`, `get_finding`, `list_spans_for_finding`, `list_outcomes_for_run`, `delete_run_findings` |
| Schemas | `backend/app/schemas/risk.py` | `AnalyzeRequest`, `AnalysisRunOut`, `RiskFindingOut`, `RiskFindingListOut`, `EvidenceSpanOut`, `RiskRuleOutcomeOut`, `RunOutcomesOut`, disclaimer constants |
| API | `backend/app/api/v1/analysis.py` | The five endpoints (§6); mounted in `router.py` |
| Tests | `backend/tests/integration/test_analysis_{gate,runs,api}.py` | §7 |

## 2. The gate, in order (design §6.1, binding)

For each candidate, in its OWN transaction (`gate_candidate`;
one commit per candidate):

1. **Assemble** whole-clause spans from the candidate's evidence
   (dedup by `(clause_id, start_char, end_char)` — the same span
   cited twice counts as ONE).
2. **Re-read the CURRENT clause rows** (fresh reads — see §5)
   and re-check, in order:
   - row missing → reject `STALE` (deleted by re-segmentation,
     or outside the caller's tenant boundary — RLS makes the two
     indistinguishable by design);
   - row's `document_version_id` ≠ run version → reject
     `WRONG_VERSION`;
   - row's `classifier_version` ≠ run classifier version →
     reject `STALE`;
   - candidate evidence ≠ stored row (offsets, pages, quoted
     text) → reject `TEXT_MISMATCH` (or `INVALID_OFFSET` for a
     missing page range). The gate verifies the candidate AS
     CLAIMED; it never silently substitutes the row's current
     span for a forged claim;
   - row fails its own span invariant (X-05:
     `text_content != joined[start:end]`) → **halt the run**
     (`DataIntegrityHalt` → `DATA_INTEGRITY`, §6.3), not a
     rejection. Checked only after the evidence-vs-row check
     passes, so a candidate that merely disagrees with its row
     is a rejection, while a row that disagrees with the stored
     pages is a halt;
   - exclusion re-check (X-01–X-10 against the current rows,
     §3 below) → reject `CLAUSE_EXCLUDED` (specific reason,
     e.g. `A-01/X-02`, in the audit metadata);
   - source confidence not in (`high`, `medium`, `low`) →
     reject `INVALID_CONFIDENCE`.
3. **Verify EVERY span** with `verify_evidence`
   (`build_reference` per current row). Any non-OK status
   rejects the WHOLE candidate with that status as the failure
   code (`TEXT_MISMATCH`, `STALE`, `CROSS_TENANT`,
   `INVALID_OFFSET`, `MISSING_PAGE`, `WRONG_DOCUMENT`,
   `WRONG_VERSION`).
4. **Severity gate:** `critical` needs ≥ 2 DISTINCT verified
   spans (dedup applied first); any other severity needs ≥ 1.
   Otherwise reject `CRITICAL_SINGLE_SPAN`.
5. **Persist** the `risk_findings` row + `evidence_spans` rows
   + `finding_evidence` join rows + the `candidate`
   `risk_rule_outcomes` row, in the same transaction.
6. **Audit** a content-free `risk.candidate_persisted` event
   (run id, finding id, rule id, category, severity, span
   count — no contract text) in the same transaction.

On rejection (steps 2–4): NO finding/span/join rows are
persisted. A `rejected_verification` outcome row (failure code
set) + a content-free `risk.candidate_rejected` audit event
(run id, rule id, category, span count attempted, failure code,
exclusion reason when applicable) are written and committed in
the candidate's own transaction. The run CONTINUES with the
remaining candidates — a verification failure does not poison
the run.

## 3. Exclusion re-check (design §4.6.1, §3.2)

The re-check is the RULE layer's job at gate time, not the
verifier's: the verifier is classification-independent
(`label_endorsed` is always False) and cannot decide
exclusions. `analysis._exclusion_reason` mirrors the engine's
`_exclusion_reason` exactly (same codes, same order) but runs
against the CURRENT rows:

- X-01 `clause_type` is `other` (or missing) → `A-01/X-01`.
- X-02 confidence `low` → `A-01/X-02`.
- X-03 `medium` + rival `secondary_candidate` → `A-01/X-03`.
  NOTE: `secondary_candidate` is not a stored column on
  `clauses` — the engine reads it with `getattr` and it is
  always None for persisted rows, so X-03 cannot fire on a
  persisted row in the engine or in the gate. The check is
  kept so the two stay in agreement if the column ever exists.
- X-04 subsumed by X-01/X-02 (design §3.2, engine docstring).
- X-05 is the halt (§6.3), not an exclusion.
- X-06 (second clause excluded) is covered: the check runs
  over EVERY evidence span.
- X-07 parent clause with sub-clause listing markers →
  `A-01/X-07` (children computed from the run-start clause set;
  children only change via re-segmentation, which also changes
  clause ids and therefore rejects as STALE anyway).
- X-08 not applicable at gate time (the engine already
  abstained on an unparseable number).
- X-09 page quality `failed`/`needs_ocr` or unknown (no page
  row for a touched page — fail closed) → `A-01/X-09`, against
  a FRESH pages snapshot taken just before the gate loop.
- X-10 registry-level dormancy (the engine never emits a
  dormant rule's candidate).

DRIFT RISK, recorded honestly: the gate re-implements the
exclusion checks rather than importing the engine's private
`_exclusion_reason` (which needs the engine's private `_Ctx`).
If C1 changes an exclusion, this mirror must change with it.
The gate tests pin the observable behaviour (low-confidence
re-check, X-09 via page quality) so a drift fails loudly.

## 4. Idempotency, fingerprint, and the clause-set hash

`input_fingerprint` = SHA-256 over, in fixed order:
`document_version_id`, version `sha256`, page-text hash
(SHA-256 over `join_pages()` text), `classifier_version`,
rule version — the brief's five inputs — PLUS a clause-set
hash (SHA-256 over the sorted per-clause lines
`id|ordinal|start_char|end_char|classifier_version|sha256(text_content)`).

The sixth input is a DELIBERATE EXTENSION of the brief's
five-input definition, and the reason is design §7.2:
re-segmentation deletes and re-inserts every clause row with
NEW ids while changing none of the five inputs (same pages,
same classifier version). With the five inputs alone, a
re-analysis after re-segmentation would idempotently return
the OLD run — whose findings' clause links re-segmentation
nulled out (ON DELETE SET NULL). The clause-set hash makes a
post-re-segmentation run a NEW run with NEW candidates, and
the old run's findings are never silently transferred to the
new clause rows. Same inputs (no re-segmentation) → same
fingerprint → the same completed run is returned (same run id,
same candidate ids, no duplicates). A FAILED (or queued /
running) run never satisfies idempotency — a retry creates a
NEW run (the partial unique index enforces the same rule in
the database).

## 5. Lock protocol + fresh reads

**Version-row lock.** `run_analysis` opens a DEDICATED
connection that runs `SELECT ... FOR SHARE` on the
`document_versions` row AND takes
`pg_advisory_xact_lock(hashtext(version_id))`, and holds both
for the whole run. The locks live on their own connection
precisely so the working session's per-candidate commits do
not release them. The lock connection sets the RLS tenant
context and a 30-second `lock_timeout` (a timeout surfaces
as 409 CONFLICT, "another operation on this document version
is in progress"). The working session does all run writes on
its own connection.

**Why FOR SHARE, not FOR UPDATE (proved live 2026-11-20).**
The first live `run_analysis` (workstream D's probe) wedged
forever and took the gate suite down with it: the lock
connection held `FOR UPDATE` on the version row while the
working session's `INSERT INTO analysis_runs` — which FKs to
the version row — waited on `transactionid` behind it
(`pg_locks` showed the insert holding a tuple
`AccessShareLock` on `document_versions`, i.e. its FK check's
`FOR KEY SHARE`, blocked by the `FOR UPDATE` holder). Every
run row the service inserts FKs to the version
(`analysis_runs`, `risk_findings`, `risk_rule_outcomes`), so
`FOR UPDATE` on a separate connection is a deterministic
self-deadlock. `FOR SHARE` is compatible with `FOR KEY
SHARE` and still conflicts with D's `FOR UPDATE`, so
serialisation against re-segmentation survives. `FOR SHARE`
alone is shareable, so two concurrent analyses of the same
version could both proceed and duplicate findings (the
partial unique index only covers completed runs) — the
advisory lock supplies the analysis-vs-analysis exclusion:
the second analysis waits until the first finishes, then
idempotency returns the first run. A `hashtext` collision
across two unrelated versions only serialises them.

**Dependency (RESOLVED — workstream D landed 2026-11-20):**
`segment_version` now takes the SAME `FOR UPDATE` lock on the
version row (`clause_service.py`, docs/m2/01 §7), so analysis
and re-segmentation serialise: whoever holds the lock first
completes, the other waits. Direction 1 is now proved by
`test_resegmentation_mid_run_blocks_then_stales` — a
re-segmentation attempted mid-run blocks on the lock (fails
fast with a 500 under a 200 ms `lock_timeout` in the test),
the run completes normally, and a re-segmentation after it
succeeds and stales the findings. The gate's fresh reads
remain as the fail-closed fallback if the lock were ever
bypassed: the gate re-reads every evidence clause by id, and
deleted ids reject as STALE.

**Fresh reads (identity-map staleness).** The working session
uses `expire_on_commit=False`, so ORM objects loaded at run
start stay in the identity map and a later query would return
their STALE attributes even if another session changed or
deleted the rows. The gate therefore calls `db.expire_all()`
before every fresh read (run start, each candidate, the fresh
pages snapshot, abstention recording). Without this, the
mid-run re-segmentation test would pass verification against
deleted clauses. This is load-bearing, not hygiene.

**Tenant context.** The RLS tenant setting is
transaction-local — every commit clears it. The service
re-establishes it (`_reset_tenant`) after every commit and
rollback, and every repository function re-establishes it on
entry (defence in depth).

## 6. Deviations from the design (each with a reason)

| Design / brief | What this workstream does | Why |
|---|---|---|
| §8.3: `POST /analyze` returns 202 + background task | Synchronous execution returning **200 with the completed run** | Analysis is fast and CPU-trivial; synchronous execution is deterministically testable with no polling flakes; the run lifecycle is still fully recorded as rows. If the founder wants async later, that is a separate decision. Recorded here and in API.md §8. |
| §8.3: `POST /findings/{id}/decisions` | NOT implemented | Founder §8 forbids approval/rejection decisions in M3-B. The endpoint is not routed (tested: 404). |
| §6.1 step 3: "verify every span" | The gate ALSO compares the candidate's evidence against the current row before calling the verifier (§2 step 2) | Without it, a forged candidate (wrong quoted text) would verify OK — the reference is built from the row, so the forged text would be silently discarded and the candidate would persist. The comparison makes a forged claim reject as `TEXT_MISMATCH`. |
| Brief §1(e): "each candidate in its OWN transaction" | One commit per candidate, via the working session; the version-row lock lives on a separate connection (§5) | A single session cannot hold a `FOR UPDATE` lock across commits. The dedicated lock connection is the mechanism that makes per-candidate commits compatible with holding the lock for the whole run. |
| Brief fingerprint: five inputs | Six inputs (clause-set hash added) | §4: without it, re-segmentation would idempotently return findings bound to deleted rows. |
| Design §3.1: refusal "recorded in the run record" | Precondition refusals raise before any run row exists; the refusal surfaces as the API error code only | There is no run row to record a refusal in when the run never starts. The error code (NOT_SEGMENTED / CLASSIFIER_VERSION_UNKNOWN / REVIEW_NOT_COMPLETE / VERSION_CHANGED) is the record. |
| Design §6.3 / brief (h): failed run leaves no verified findings | `_fail_run` DELETES this run's findings/spans/joins/`candidate` outcomes before marking it failed | The brief states it explicitly for exceptions; the same cleanup is applied to the DATA_INTEGRITY halt, so no partial run state is ever presented as current. `abstained` / `rejected_verification` outcomes survive as the diagnostics of the failed attempt. |

## 7. Preconditions as implemented (design §3.1)

| # | Check | Refusal |
|---|---|---|
| P-01 | ≥ 1 clause row for the version | 409 `NOT_SEGMENTED` |
| P-02 | Every clause row has a non-NULL `classifier_version`; exactly one distinct version across rows; the version is known (`m2a-rules-2` / `m2c-rules-1`) | 422 `CLASSIFIER_VERSION_UNKNOWN` (NULL, mixed, and unknown all refuse with the same code — the caller cannot learn which case failed) |
| P-03 | Version `sha256` unchanged since the last COMPLETED run for the version; page-text hash recorded at run start and re-checked before the gate loop | 422 `VERSION_CHANGED` (file-hash tripwire); a mid-run page-text change halts with `DATA_INTEGRITY` instead (§6.3). LIMIT, recorded honestly: no column stores the segmentation-time page-text hash, so a run-start page-hash comparison against segmentation time has no stored reference to compare against. The enforceable P-03 checks are the file-hash tripwire at run start and the mid-run hash re-check. |
| P-04 | Rule version frozen (`m3b-rules-1`) + rule-module hash recorded | The manifest records both; a rule change mid-run is a new run (runs are immutable). |
| P-05 | Taxonomy `0.2` + rubric `0.1` recorded in the manifest | Recorded from the engine's frozen constants; the engine enforces the same constants with its A-07 check. No refusal path exists for constants that are compiled in — the test pins the recorded values. |
| P-06 | Tenant authorisation (contract visible, version visible, version belongs to the contract) | 404 (never 403, never a leak) |
| P-07 | `review` purpose requires a `d10_review_record` argument | 422 `REVIEW_NOT_COMPLETE`. The argument is always None in M3-B (D-10 deferred, no record), so ALL review-purpose runs refuse; evaluation runs always proceed. The check is implemented and tested, not stubbed. |

M3-B-R2 note (2026-11-20): the known classifier versions now include `m2c-rules-2` (the active version; `risk_rules.KNOWN_CLASSIFIER_VERSIONS` is `("m2a-rules-2", "m2c-rules-1", "m2c-rules-2")`), and the active rule-set version is `m3b-rules-3` (docs/m3/21). The P-02/P-04 rows above are the M3-B-R1 record.

The run manifest records: `rule_version`, `rule_module_hash`
(SHA-256 of `risk_rules.py` file bytes, read from disk at run
start), `classifier_version`, `taxonomy_version`, `rubric_version`,
`verifier_version` (`evidence-verifier-1`), `document_sha256`,
`page_text_hash`, `run_purpose`, `d10_review_record` (None),
`missing_provision_playbook` (None) + `missing_provision_reason`
("no playbook chosen" — no playbook exists, so the category is
dormant by design), and — at completion — `summary`
(`candidates_persisted`, `rejected_verification`, `abstentions`,
`per_category` counts).

## 8. Audit durability, per event type (founder §3)

An audit event is durable ONLY in the transaction that commits
it. No event is ever claimed durable from a rolled-back
transaction:

| Event | Commits with |
|---|---|
| `risk.candidate_persisted` | Its candidate's transaction (finding + spans + joins + candidate outcome + event, one commit). |
| `risk.candidate_rejected` | Its own rejection transaction (outcome row + event, one commit — durable precisely because nothing else was written for that candidate). |
| `risk.run_completed` | The run-status update transaction (status + `completed_at` + summary manifest + event, one commit). |
| `risk.run_failed` | The failure transaction in `_fail_run` (finding cleanup + failed status + event, one commit). |
| `clauses.segmented` | Not this workstream's event (segmentation service). |

All audit metadata is content-free (ids, rule ids, categories,
severities, span counts, reason codes). No contract text, no
quoted spans, no clause content — tested
(`test_no_contract_text_in_audit_events`, `test_no_contract_text_in_logs`).

## 9. API shapes (design §8.3, API.md §5/§8/§9)

- `POST /contracts/{contract_id}/analyze` — body
  `AnalyzeRequest` (`document_version_id`, `purpose` default
  `"evaluation"`; `review` accepted by the schema, refused by
  P-07 without a D-10 record). 200 with `AnalysisRunOut`.
- `GET /analysis-runs/{run_id}` — `AnalysisRunOut`.
- `GET /contracts/{contract_id}/findings` — query `severity`,
  `review_status`, `candidate_status` (default excludes
  `stale`/`invalidated`), `risk_category`, `rule_id`, `limit`
  (default 20), `offset`. Server-side filtering; unknown filter
  values are 422 `VALIDATION_ERROR`.
- `GET /findings/{finding_id}` — `RiskFindingOut` (design §8.3
  shape + §8.1.1 fields). Evidence entries carry
  `verification_status: "verified"`.
- `GET /analysis-runs/{run_id}/outcomes` — per-rule outcome
  counts + per-category abstention rates (abstentions / all
  outcomes in the category — design §5.3, the denominator is
  outcomes, not clauses). Content-free.

Severity is shown as `review_priority`: "Review priority:
<label>" (the raw label is carried alongside as `severity`
for filtering/diagnostics). Every findings view carries the
disclaimer: `disclaimer` is the API.md §9 first line
("Automated review suggestion; not legal advice."), always;
`disclaimer_full` is the provisional §10.4 draft (both
paragraphs), flagged `disclaimer_provisional: true` — it must
never be presented as settled text. A failed run is returned
with status `failed` and a content-free `error_code` (200 —
the run resource carries the outcome); the caller retries with
a fresh POST, which creates a new run.

## 10. Duplicate handling

The engine emits at most one candidate per (rule_id, sorted
evidence clause-id set) per run. The gate deduplicates engine
output by that key BEFORE verification. A duplicate is an
engine bug: the gate drops it and records a visible
`rejected_verification` outcome with code
`DUPLICATE_CANDIDATE` — never silently. (The engine's own
tests cover the no-duplicates invariant; this is the visible
tripwire if it ever breaks.)

## 11. What this workstream did NOT do

- `risk_rules.py` — read-only import. No engine bug was found
  while building the gate (see §12). If one is found later, it
  is reported to the coordinator, not fixed in place.
- `clause_service.py` (D owns — including the shared
  version-row lock, §5), migrations, `tables.py`, frontend,
  dataset, evaluation harness.
- No `review_decisions` table, no decisions endpoint (founder §8).
- No absence candidates: `missing_provision` stays dormant (no
  playbook) and `m3b-governing_law-01` stays dormant (the
  verifier has no absence support, design §4.6.1). The engine
  never emits them; the gate has no absence path.
- No new dependencies.

## 12. Engine observations (reported, not fixed)

No engine bug was found during this workstream. Two
observations for the coordinator's record:

1. **Registry count (already recorded by C1, docs/m3/11 §1):**
   the design tables list 33 rules in §2.2–§2.11, but
   `m3b-governing_law-01` is dormant, so the active count is
   32 (34 registry entries with `m3b-missing_provision-01`).
   The gate relies on the registry for the API's `rule_id`
   allowlist; no rule was invented to fill the gap.
2. **Explanation strings carry extracted numbers**
   (e.g. `m3b-liability_cap-04`'s explanation names the cap
   and fees figures). That is by design (the explanation states
   the observed pattern), but it means explanations are
   contract-derived text: they are never logged and never
   written to audit metadata — only ids/codes/counts are.
   The log/audit tests pin this.

## 13. Test evidence

Serial integration suites, JUnit counts from the XML (never
the piped summary). Fixture: one synthetic single-page version
(liability cap USD 100 / uncapped indemnity / payment USD
5,000) → the real segmenter emits 3 clauses, the engine emits
6 candidates (including critical `m3b-liability_cap-04`, 3
spans) and 5 abstentions; the default two-page fixture emits
7 candidates / 7 abstentions.

| Suite (2026-11-20, serial, as `pactscope_app`) | Tests | Failures | Errors | Skipped | JUnit |
|---|---|---|---|---|---|
| `test_analysis_gate.py` — persistence gate | 12 | 0 | 0 | 0 | `/tmp/junit-gate.xml` (~21 s) |
| `test_analysis_runs.py` — preconditions, idempotency, lifecycle, concurrency, determinism, no-text-in-logs | 18 | 0 | 0 | 0 | `/tmp/junit-runs.xml` (~29 s) |
| `test_analysis_api.py` — five endpoints + codes + filtering + pagination | 12 | 0 | 0 | 0 | `/tmp/junit-api.xml` (~19 s) |
| **C2 total** | **42** | **0** | **0** | **0** | |

Regression: workstream D's full-suite run the same evening
(`~/workspace/pactscope/.tmp/junit-full2.xml`) — **545 tests,
0 failures, 0 errors, 6 skipped** — includes all three C2
files plus the neighbouring migration/clauses/evidence suites,
so no regressions from this workstream's changes. (The 6
skips are pre-existing skips in other suites, not C2 tests.)

Incidents found by the runs themselves: (1) the first live
`run_analysis` (D's probe, before the gate suite) wedged
forever — the version-row lock was `FOR UPDATE` and the
working session's FK checks (`FOR KEY SHARE`) conflict with
it, a deterministic self-deadlock proved from `pg_locks`
(see §5). Fixed to `FOR SHARE` + advisory lock; covered by
`test_concurrent_same_version_analyses_return_one_run`.
(2) `test_no_contract_text_in_logs` first failed with zero
captured records — the session fixture's Alembic `fileConfig`
disables every logger created before it (collection-time
imports), including the service's logger, so levels alone do
not re-enable it; the test clears `disabled` first. No
service change was needed for either incident.

# M3-A · 04 — Re-segmentation and Provenance Lifecycle

- **Status:** implemented (workstream C — invalidation semantics in the
  verifier; strategy + trade-offs recorded here), tests passing (see §6)
- **Owner workstream:** C (evidence verifier + re-segmentation lifecycle)
- **Code:** `backend/app/services/evidence.py` (`verify_binding`,
  `verify_evidence`); segmentation itself unchanged in
  `backend/app/services/clause_service.py`, `backend/app/services/segmentation.py`
- **Tests:** `backend/tests/integration/test_evidence_verifier.py`
  (lifecycle tests), `backend/tests/unit/test_evidence_verifier.py`
  (binding checks)
- **References:** `docs/m2/01-segmentation-design.md` §1, §7, §13;
  `docs/m3/03-evidence-verifier.md`; `docs/AGENTS.md` rules 8–10.

## 0. Summary in plain English

Segmenting a document deletes its old clauses and inserts new ones.
That is fine for the clauses themselves — but anything that POINTED at
an old clause (an evidence reference today, a finding tomorrow) must
not silently start pointing at a new clause. This document defines what
happens on re-segmentation: old references fail as `STALE`, new
evidence must be built from the new rows, and the audit trail records
the version change. The strategy itself is NOT rebuilt in M3-A; the
trade-offs of rebuilding it are recorded here for the founder.

## 1. The current strategy (reviewed, not changed)

`clause_service.segment_version` (docs/m2/01 §7) deletes a version's
clause rows and inserts the new run's rows in ONE transaction:

- Same pages + same pipeline version → identical rows (excluding `id`
  and `created_at`): re-segmentation is idempotent in content, but NOT
  in identity — every row gets a fresh `id` on every run.
- Different pipeline version → the rows are replaced with that
  version's output; each row carries its `classifier_version`.
- A crash mid-write rolls back; the version never holds a half-old,
  half-new clause set.
- Children link to the NEW parent rows, never to stale ids from the
  previous run (pinned by the parent-invariant tests, docs/m2/01 §13).

Consequence that matters for provenance: **clause ids are
run-scoped, not stable.** Anything bound to a clause id is bound to one
segmentation run, not to the clause as an enduring thing.

## 2. Invalidation semantics (implemented in M3-A)

An evidence reference is bound to (clause_id, document_version_id,
classifier_version, offsets, text) — `docs/m3/03` §1. The verifier
enforces the lifecycle:

| Event | Effect on a previously verified reference |
|---|---|
| Re-segmentation (same pages, same classifier version) | Old clause ids are gone → `STALE`. Fresh references built from the new rows verify `OK`. |
| Re-segmentation with a new classifier version | Same as above, and additionally any reference whose `classifier_version` differs from the stored row's is `STALE` even if the id survived (it cannot survive a delete-and-reinsert, but the check is defence in depth). |
| Clause boundaries change | The stored span differs from the reference's span → `STALE`. The text may be identical; the binding is what broke. |
| Existing clause ids replaced | The old ids do not resolve → `STALE`. |
| Document pages change (new version) | A new document version is a different `document_version_id`; a reference naming the old version does not apply to it (`WRONG_VERSION` if the new version is the caller's own, `CROSS_TENANT` otherwise). Versions are immutable, so pages never change under a reference. |
| Source pages deleted (retention) | Nothing to reconstruct from → `MISSING_PAGE`, fail closed. |

**Design rule (M3-A, enforced by the verifier):** never silently
transfer findings — or evidence — to newly segmented clauses without
validating their evidence again. There are no persistent findings yet;
the rule is stated here so M3-B inherits it as a constraint, not a
suggestion (see §5).

Tests proving (a) and (b) of the task (`test_evidence_verifier.py`,
integration):

- `test_stale_after_resegmentation_same_shape`: segment → verify OK →
  re-segment (same shape) → the SAME old reference fails as `STALE`;
  a fresh reference from the new rows verifies `OK`.
- `test_stale_after_resegmentation_new_shape_and_audit`: re-segment
  with a different shape (6 clauses → 2) → EVERY old reference fails
  as `STALE`.
- Unit binding checks: clause gone → `STALE`; classifier version
  changed → `STALE`; span moved → `STALE`.

## 3. Trade-offs: four ways to handle clause identity across runs

| Strategy | How it works | What it costs | What it buys |
|---|---|---|---|
| **Delete-and-reinsert (CURRENT)** | Each run deletes all rows and inserts fresh ones with fresh ids. | References die on every run and must be rebuilt; history of "what changed between runs" exists only as consecutive audit events + clause counts. | Simplest correct store: no orphan ids, no half-old state, one transaction, idempotent content, no migration. The parent invariant's single-write-path argument (docs/m2/01 §13) depends on this shape. |
| **Stable identifiers** | A clause keeps its id across runs when its span (or a content hash) is unchanged; only genuinely changed clauses get new ids. | Needs a stable-identity rule (span equality? span + text hash?), a merge step in `segment_version` (upsert, not delete+insert), and a migration if identity needs a stored key. The parent invariant's "parent ordinal is always strictly earlier" argument must be re-proven for the merge path, and the re-segmentation tests must be rewritten. Risk: a wrong stability rule silently transfers a finding to a clause whose meaning changed while its span did not. | References survive no-op re-segmentations; findings stay attached across runs that did not change them. |
| **Immutable analysis snapshots** | Each segmentation run is a snapshot (run id + classifier version + clause set); evidence and findings bind to a (run, clause) pair, never to a bare clause id. | A new table (runs), a snapshot reference in every evidence/finding row, and a rule for which snapshot is "current". Reads must scope to a snapshot. More machinery, more to keep consistent. | Full history: any past finding can be re-verified against the exact run that produced it; re-segmentation never destroys provenance, it only supersedes it. Closest to AGENTS.md rule 9 (analysis runs are immutable) — today the rule is honoured for document versions, not for segmentation runs. |
| **Explicit invalidation (CURRENT + this workstream)** | Keep delete-and-reinsert; make staleness a first-class, tested outcome (`STALE` in the verifier) and record each run in the audit trail. | References still die on every run; consumers must handle `STALE` (rebuild or re-verify) rather than assuming permanence. | No store change, no migration, no new write path; the failure mode (stale reference used as if live) is closed by the verifier rather than by identity machinery. This is what M3-A implements. |

**Judgement (M3-A):** explicit invalidation is the right scope for
M3-A. Stable identifiers and immutable snapshots both change the write
path that the parent invariant's safety argument rests on, and both
need a founder decision (they change what a clause id MEANS, which is
a product decision, not an engineering tidy-up). They are recorded
below as proposals, not implemented.

## 4. Audit event on re-segmentation (finding: SUFFICIENT as-is)

**Finding: the existing `clauses.segmented` event is SUFFICIENT for the
M3-A lifecycle requirement — no code change is needed in
`clause_service.py`.**

Evidence (`clause_service.py`, `segment_version`, audit call): every
segmentation — first run and re-segmentation alike — records one
`clauses.segmented` event with content-free metadata:

```python
metadata={
    "document_version_id": str(version.id),
    "clause_count": len(inserted),
    "classifier_version": ACTIVE_CLASSIFIER_VERSION,
}
```

A version change across runs is therefore recorded: consecutive
`clauses.segmented` events for the same `document_version_id` show the
`classifier_version` before and after, and the `clause_count` shows the
shape change. The integration test
(`test_stale_after_resegmentation_new_shape_and_audit`) pins this: two
events, counts 6 then 2, both `classifier_version == "m2c-rules-1"`,
no contract text in the metadata.

What the event does NOT record: whether a given run was a first
segmentation or a re-segmentation, the previous classifier version in
the same event, or the previous clause count. For M3-A that is
acceptable — the comparison across consecutive events supplies it — but
it is a real gap for a reader of a single event. Proposal (NOT
implemented; for the coordinator to apply or decline — it requires a
change to `clause_service.py`, which this workstream must not edit):

> In `segment_version`, before the `DELETE`, read the version's current
> clause rows (count + distinct `classifier_version` values). Extend
> the audit metadata with `previous_clause_count` (int, 0 on first run),
> `previous_classifier_version` (the distinct value, or null on first
> run), and `resegmentation` (bool — true when previous rows existed).
> Content-free metadata only; no clause text, no clause ids. Update the
> lifecycle integration test to assert the new keys on both runs.

This is an enrichment, not a fix: the lifecycle requirement (an audit
event on re-segmentation recording the version change) is met today.

## 5. What M3-B needs (design rules, not code)

These are constraints on the risk-detection milestone, stated here so
they are inherited, not rediscovered:

1. **Persistent findings must never silently transfer to newly
   segmented clauses without re-validating evidence.** A finding
   binds to (clause_id, document_version_id, classifier_version,
   offsets, text) exactly as an evidence reference does. After a
   re-segmentation, every finding bound to a deleted clause id is
   STALE until its evidence is re-verified against the new rows — and
   re-verification means running the verifier on the NEW span, not
   copying the old verdict across.
2. **A finding whose evidence is `STALE` must be blocked from final
   reports** (AGENTS.md rule 8: unsupported findings must be blocked
   from final reports). "Stale" is a kind of unsupported: the words
   may still be there, but the binding that proved it is gone.
3. **A finding must record the classifier version and verifier version
   that produced/checked it** (RULES.md §7: store the rule/pipeline
   version with each analysis run). A version change is a
   re-verification trigger, not a silent upgrade.
4. **If M3-B wants findings to survive no-op re-segmentations, that is
   the stable-identifiers proposal (§6) — a founder decision, not a
   quiet engineering choice.** Until it is decided, findings die with
   their clause ids, by design.

## 6. Proposals for the founder (NOT implemented in M3-A)

1. **Stable clause identifiers.** Keep a clause's id across runs when
   its span (start/end offsets + text hash) is unchanged; new ids only
   for genuinely changed clauses. Cost: a merge step replacing
   delete-and-reinsert, re-proof of the parent invariant for the merge
   path, rewritten re-segmentation tests; risk of a wrong stability
   rule silently transferring a finding to a clause whose meaning
   changed while its span did not. Benefit: references and (later)
   findings survive no-op re-segmentations.
2. **Immutable segmentation snapshots.** Record each run as a snapshot
   (run id, classifier version, clause set); bind evidence/findings to
   (run, clause). Cost: a runs table, snapshot scoping on every read,
   more machinery. Benefit: full provenance history; any past finding
   re-verifiable against the exact run that produced it. Closest to
   AGENTS.md rule 9 as literally written.
3. **Audit-event enrichment** (§4 proposal): `previous_clause_count`,
   `previous_classifier_version`, `resegmentation` on
   `clauses.segmented`. Small, coordinator-appliable, no migration.
4. **Stored span hash on the clause row** (`docs/m3/03` §4 proposal):
   only if a future milestone needs to verify evidence without reading
   the pages. No such need exists in M3-A.

None of these is required for M3-A. (1) and (2) change what a clause id
means and need an explicit founder decision; (3) is a small enrichment
the coordinator may apply; (4) is dormant until a use case appears.

## 7. Tests (lifecycle)

- `backend/tests/integration/test_evidence_verifier.py`:
  `test_stale_after_resegmentation_same_shape`,
  `test_stale_after_resegmentation_new_shape_and_audit` (also pins the
  audit event: two `clauses.segmented` events, counts 6 then 2, both
  `classifier_version == "m2c-rules-1"`, content-free metadata),
  `test_verifier_modifies_nothing` (byte-compare before/after).
- `backend/tests/unit/test_evidence_verifier.py`: binding checks for
  clause-gone → `STALE`, classifier-version-changed → `STALE`,
  span-moved → `STALE`.
- Pre-existing coverage relied on, not duplicated: idempotent
  re-segmentation and parent re-linking (`test_clauses.py`,
  `test_parent_clause_invariant.py` — re-segmentation deletes +
  re-inserts in one transaction; children link to NEW parent rows).

Run: `cd backend && TMPDIR=~/workspace/pactscope/.tmp
.venv/bin/python -m pytest tests/unit/test_evidence_verifier.py
tests/integration/test_evidence_verifier.py -q` — 44 passed, 0 failed.

## 8. M3-B — Persisted invalidation + version-row lock (workstream D, implemented)

M3-B turns the verifier's `STALE` semantics (§2) into PERSISTED
state: re-segmentation now marks the version's findings `stale` in
the database, in the same transaction. Code:
`backend/app/services/risk_lifecycle.py`
(`invalidate_findings_for_version`), hooked into
`clause_service.segment_version` after the clause DELETE and before
the new inserts. Tests:
`backend/tests/integration/test_resegmentation_invalidation.py`
(7 tests, all passing — see the evidence table at the end of this
section).

### 8.1 The founder's override of the byte-identical exception — READ THIS FIRST

Design §7.2 of `docs/m3/07` says a re-segmentation producing a
byte-identical clause set with the same classifier version does NOT
stale candidates. **The founder explicitly rejected this** (M3-B
authorisation §4): "M3-A currently deletes and recreates clause IDs
during re-segmentation, even when the text is identical. Therefore,
findings referencing those old clause IDs must become STALE... Do NOT
adopt the M3-B document's proposed byte-identical exception unless an
independently verified mechanism actually preserves clause identity
and all evidence bindings." No such mechanism exists in M3-B — no
stable clause identifiers, no immutable snapshots (founder §1; §6
proposals remain unbuilt). **Therefore: EVERY re-segmentation stales
ALL `proposed` findings on the version, in the same transaction —
including byte-identical re-segmentations — with reason
`RESEGMENTED`.** The finer reason codes (`BOUNDARY_CHANGED`,
`CLASSIFIER_VERSION_CHANGED`, `CLAUSE_REMOVED`, `CLAUSE_RETYPE`)
exist in the schema but are UNUSED in M3-B: the founder's rule
stales everything as `RESEGMENTED` without comparing the old and new
clause sets, so no comparison is performed and no finer code is ever
assigned. Do not "fix" this back to the design's byte-identical
exception without a founder decision AND an independently verified
identity-preserving mechanism. (The design doc's §7.2 is the
superseded text; this section is the authority.)

The idempotency of the CLAUSE rows is unchanged: same pages + same
pipeline version still produce identical rows excluding `id` and
`created_at`. Only the FINDINGS now go stale on every
re-segmentation. That asymmetry is deliberate — clause ids are
run-scoped (§1), findings bind to those ids, and a no-op
re-segmentation still mints fresh ids.

### 8.2 The invalidation function

`invalidate_findings_for_version(db, *, document_version_id,
actor_user_id, organization_id) -> int` (the organisation id is
resolved the way `clause_service._organization_id` does, from the
version's contract id, and passed in — the lookup is not duplicated):

- One UPDATE statement (SQLAlchemy `update()`), not a row-by-row
  loop: `candidate_status = 'stale'`,
  `invalidation_reason = 'RESEGMENTED'` on every row with
  `candidate_status = 'proposed'` for the version. No other column
  is touched (`risk_findings` has no `updated_at` column).
  Already-stale/invalidated rows are untouched. The UPDATE is
  permitted by the narrow `risk_findings_update` RLS policy
  (migration 009, `docs/m3/10` §5): USING `candidate_status =
  'proposed'` + membership, WITH CHECK `candidate_status IN
  ('stale', 'invalidated')` with the `stale`-iff-reason table CHECK.
- It takes the ALREADY-OPEN session/transaction from
  `segment_version` and never commits, rolls back, or opens its own
  transaction. The caller must have set the tenant context on the
  session, as `segment_version` does.
- It records a content-free audit event `risk.findings_invalidated`
  (`document_version_id`, `invalidated_count`, `reason =
  'RESEGMENTED'`) in the SAME transaction — but ONLY when
  `invalidated_count > 0`. A zero-findings re-segmentation writes no
  invalidation event.
- It returns the invalidated count (counted from the UPDATE's
  `RETURNING` ids, so the count is exact).

Placement in `segment_version`: immediately AFTER the clause DELETE
and BEFORE the new inserts. The invalidation matches on
`document_version_id`, not on clause ids, so it would work either
before or after the delete — after is chosen so the findings go
stale at the moment their clause rows disappear (their clause links
null out via ON DELETE SET NULL in the same statement).

### 8.3 Atomicity guarantee

The invalidation is part of the SAME transaction as the
re-segmentation. If any later step fails (parent validation, span
validation), the whole transaction rolls back — including the
invalidation AND the `clauses.segmented` audit event AND the
`risk.findings_invalidated` event. A failed re-segmentation leaves
the old clauses intact, the findings still `proposed`, and no
invalidation event. Pinned by
`test_invalidation_atomicity_parent_failure_rolls_back`.

### 8.4 Version-row lock protocol

At the START of `segment_version`'s transaction (after the version
is loaded and confirmed segmentable, before the DELETE and before
the previous-count read), the service executes `SELECT ...
FOR UPDATE` on the `document_versions` row. This is the SAME lock
the analysis service takes (workstream C2): the two operations
serialize — whoever holds the lock first completes, the other
waits, then sees the new state. The lock is held for the whole
transaction (DELETE → invalidation → inserts → validation →
audit → commit), so no concurrent writer can change the clause
set, or invalidate findings, underneath a running segmentation
or analysis. Recorded also in `docs/m2/01` §7 so the next
workstream does not remove it. Pinned by
`test_concurrent_segmentation_blocks_on_version_lock` (the second
caller blocks and times out with a short `lock_timeout`, then the
first completes and a later call succeeds).

### 8.5 What was NOT built

No trigger, no stable-id mechanism, no immutable snapshot
(founder §1 — none without a new founder decision). No change to
the segmentation logic, parent validation, span validation, the
`clauses.segmented` audit event shape (it keeps its M3-A
enrichment), or the idempotency semantics of clause rows.

### 8.6 Test evidence

`backend/tests/integration/test_resegmentation_invalidation.py`,
serial, as `pactscope_app` (JUnit counts from the XML): **8 passed
/ 0 failed / 0 skipped**.

| Test | What it proves |
|---|---|
| `test_byte_identical_resegmentation_stales_findings` | Same pages + same classifier version → findings `stale` + `RESEGMENTED`; clause rows idempotent in content with fresh ids; finding + span rows retained, clause links NULL; one invalidation event with count 2; current-only list empty, stale list returns them; old evidence reference fails `STALE` in the verifier while a fresh reference verifies `OK` (persisted + verifier agreement); a further re-segmentation writes NO second event (already-stale rows untouched). |
| `test_changed_shape_resegmentation_stales_findings` | 6 → 2 clause shape: same staleness assertions. |
| `test_classifier_version_change_resegmentation_stales_findings` | Classifier-version change: same assertions; reason still `RESEGMENTED` (finer codes unused). |
| `test_no_silent_transfer_new_run_produces_new_findings` | A new run produces NEW finding rows (new ids); no old id reused, no old finding flips back to `proposed`. |
| `test_invalidation_atomicity_parent_failure_rolls_back` | Bad parent (422) after the invalidation → full rollback: clauses unchanged, findings still `proposed`, no invalidation event, no new `clauses.segmented` event. |
| `test_zero_findings_resegmentation_writes_no_event` | No findings → no `risk.findings_invalidated` event. |
| `test_concurrent_segmentation_blocks_on_version_lock` | A second `segment_version` blocks on the version-row lock (short `lock_timeout`, timeout error not deadlock); first completes, later call succeeds. |
| `test_concurrent_analysis_and_resegmentation` | Analysis running while a re-segmentation is attempted: the two serialize on the version-row lock; the analysis run completes, then the re-segmentation stales every finding it produced — no `proposed` row cites a deleted clause id. Honest scope note (in the test): the overlap is opportunistic — the analysis is synchronous and fast — while the deterministic blocking proof is the lock test above. |

Findings in these tests are created through C2's REAL analysis
service (`app/services/analysis.py`, `run_analysis`), which landed
in the working tree while this workstream was running — the tests
were first written with findings created directly through the ORM
models (the task's sanctioned fallback while C2 had not landed),
then switched to the real service and re-run green. The
deterministic rules fire 7 findings on the standard fixture; no
count is hardcoded — the tests use `len(finding_ids)`. The only
fakes are the `segment_document` replacements for the
changed-shape / classifier-change / parent-failure cases. Every
test exercises the REAL `segment_version` path.

Regression: the related suites (`test_clauses`,
`test_parent_clause_invariant`, `test_evidence_verifier` unit +
integration, `test_migration_009`, `test_migration_009_rls`,
`test_migration_compatibility`) pass 87/87 in the same run as the
new tests, and the FULL backend suite passes **545 passed / 0
failed / 0 errors / 6 skipped** (JUnit counts from the XML; the 6
skips are pre-existing coordinator-gated evaluations, unrelated to
this workstream).

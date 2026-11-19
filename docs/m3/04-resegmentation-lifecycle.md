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

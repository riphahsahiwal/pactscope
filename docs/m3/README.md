# M3-A · Evidence Integrity and Risk Intelligence Foundations

**Status:** complete, stopped at the M3-A gate (founder authorization
2026-11-19 19:48 PKT). **STOP after M3-A** — no M3-B, hosted Gate 2,
or deployment without separate founder approval.

**Scope:** local-only, synthetic-data-only, $0, CPU-first. Active
classifier `m2c-rules-1`; frozen `m2a-rules-2` remains runnable for
baselines; `m2a-tfidf-1` stays experimental and inactive. Taxonomy
v0.2 provisional; D-10 (qualified legal reviewer) still OPEN. No
persistent risk findings, no severity scoring, no embeddings, no LLM,
no graphs, no report export were implemented in M3-A.

## What M3-A established

M3-A prepares PactScope for evidence-backed risk intelligence without
implementing legal conclusions or risk scoring. It answers: can the
system prove, for any clause it shows, exactly where the words came
from — and can it prove that a parent link, a retrieved hit, or a
re-segmentation did not silently change what the evidence says?

| # | Piece | Doc | Code / evidence |
|---|---|---|---|
| 1 | Fourth independent evaluation (`m2d-eval-1`) | `01-fourth-corpus-evaluation.md` | `scripts/generate-m2d-eval-dataset.py`, `backend/tests/fixtures/m2d-eval/`, `backend/tests/evaluation/test_m2d_independent_eval.py` (gated on `PACTSCOPE_RUN_M2D_EVAL=1`) |
| 2 | Database-level parent integrity (migration 008) | `02-database-parent-integrity.md` | `backend/migrations/versions/008_m3a_parent_integrity.py`, `backend/tests/integration/test_migration_008.py` |
| 3 | Deterministic evidence verifier | `03-evidence-verifier.md` | `backend/app/services/evidence.py`, `backend/tests/unit/test_evidence_verifier.py`, `backend/tests/integration/test_evidence_verifier.py` |
| 4 | Re-segmentation + provenance lifecycle | `04-resegmentation-lifecycle.md` | Lifecycle tests in the verifier integration file; `clauses.segmented` audit event now records the version change (previous count/version, `resegmentation` flag) |
| 5 | Deterministic retrieval baseline | `05-deterministic-retrieval.md` | `backend/app/services/retrieval.py`, `GET /documents/{id}/clauses/search`, `backend/tests/fixtures/m3-retrieval/queries.json` |
| 6 | Viewer Segment clauses action | `06-viewer-segment-action.md` | `web/src/components/segment-action.tsx`, `web/e2e/segment-action.spec.ts` |
| 7 | M3-B risk-detection design (planning only) | `07-m3b-risk-design.md` | Docs only — no implementation |
| 8 | Execution checklist | `08-execution-checklist.md` | This package |

## Headline results (full numbers in the M3-A completion report)

- **Fourth corpus:** frozen `m2c-rules-1` on untouched `m2d-eval-1`
  TEST (58 clauses): exact F1 **0.966**, matched-only accuracy 0.839,
  macro-F1 0.739, abstention 8.6%, completeness **0.810**. All four
  reference bars pass. One new failure mechanism found, not fixed:
  date-at-line-start false boundaries (5 misses). No rule, label,
  threshold, or dataset change was made in response.
- **Migration 008:** the M2-C demonstrated residual is CLOSED for
  every non-superuser writer — composite same-version FK + self-parent
  CHECK + deferred acyclic trigger (invoker rights, not SECURITY
  DEFINER). Policy set stays 17, byte-identical. Remaining caveat:
  no DB constraint binds a superuser.
- **Evidence verifier:** fail-closed, 8 rejection statuses, label
  independence structural (a mislabelled clause with intact text
  verifies as text and says nothing about the label). Integrity by
  SHA-256 computed at verification time; no hash column stored.
- **Retrieval:** Recall@5 1.0000, Recall@10 1.0000, MRR 0.9878,
  nDCG@10 0.9897 (41 queries, binary relevance, frozen `m2c-eval-1`
  TEST split). Deterministic ranking, version-scoped only.
- **Viewer action:** controlled "Segment clauses" with
  checking/processing/success/error/retry states, explicit
  confirm-before-replace (all clause IDs change, evidence goes
  stale), double-submit guard. The clause panel stays read-only.
- **M3-B design:** 11 provisional categories, deterministic rule
  shapes (`m3b-rules-1`, proposed), evidence-verification-before-
  persistence gate, false-positive/adjudication methodology with the
  acceptance bar PROPOSED for the founder to set. Reconciled with
  the M3-A verifier in `07` §4.6.1 (checks 1–4 implemented exactly;
  exclusion re-check and `needs_review` are rule-layer concerns;
  absence verification not supported — those rules stay dormant).

## How the pieces fit

```
segment (m2c-rules-1) ──> clauses (migration 008: parents provably sound)
        │                          │
        │                          ├─> evidence verifier (is this span real, in this version?)
        │                          └─> retrieval (find clauses, same references, deterministic rank)
        │
        └─> re-segment ──> old clause ids gone ──> old references fail STALE (never silent transfer)
```

A future risk candidate (M3-B) must carry a verifier-passing
evidence reference for every span, or it is never persisted. That
gate is the whole point of M3-A.

## Reading order

1. `01` — the fourth corpus and what the frozen rules actually do
   on unseen drafting (start here for the honest headline).
2. `02` — why the database now enforces what the service used to
   enforce alone, and what a superuser can still do.
3. `03` + `04` — the verifier and the lifecycle it enforces.
4. `05` — retrieval: what it can and cannot find.
5. `06` — the viewer action and its confirm-before-replace rule.
6. `07` — the M3-B design (planning only; read §11 open questions
   for what the founder / D-10 reviewer must still decide).
7. `08` — how M3-A was executed and gated.

## Standing warnings

- All evaluation corpora are synthetic; no number here is a
  real-world generalization claim.
- The taxonomy (v0.2) and risk rubric (v0.1) are provisional until
  D-10 is resolved by the founder. No annotation or risk category
  here is legally validated.
- TF-IDF (`m2a-tfidf-1`) was not activated or retrained in M3-A.
- The `m2d-eval-1` TEST split is **Untouched**; `m2c-eval-1` TEST
  is now Previously examined. Do not tune rules on either.

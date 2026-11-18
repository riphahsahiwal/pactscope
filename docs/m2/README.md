# M2-A — Clause Intelligence Foundations and Deterministic Baseline

**Status:** Implemented (2026-11-18), founder-authorized 2026-11-18 23:37 PKT.
Stop at the M2-A gate — do not begin the next M2 stage (TF-IDF
classification), M3, hosted Gate 2, or deployment without explicit
founder authorization.

**Report:** `~/workspace/your_files/pactscope-m2a-completion-report-2026-11-18.md`

## Plain-English summary

M2-A does two things. First, it closes the three verification gaps
M1 left open: long documents are now measured (25, 50, and 100
pages), a mid-upload disconnect is proven to leave nothing behind
on the server, and the documentation no longer overstates what CI
does about the network. Second, it builds the first clause layer:
the system can now split an extracted contract into its clauses,
label each clause with a provisional type (confidentiality,
termination, payment, and so on), and point at the exact source
text each clause came from — page numbers and character offsets
included.

Everything here is deterministic rules, not machine learning. No
LLM, no training, no embeddings, no new runtime dependency. The
clause labels are provisional: they have not been reviewed by a
qualified legal expert, and the report never describes them as
legally validated.

## What is in this package

| Doc | Contents | Status |
|---|---|---|
| `01-segmentation-design.md` | Offset coordinate system, segmentation rules, keyword classification, confidence, API surface, migration 007, security, limitations | Implemented (`m2a-rules-2`) |
| `02-taxonomy-annotation.md` | Provisional taxonomy v0.2: definitions, inclusion/exclusion criteria, annotation guidelines, synthetic examples + counterexamples, overlap/nesting/missing/ambiguous rules, versioned schema | Proposed / Draft — provisional until qualified expert review (D-10 open) |
| `03-evaluation.md` | Synthetic evaluation dataset `m2a-eval-1`, contract-level splits, metric definitions, pass thresholds (set before the final run), DEV + held-out TEST results | Implemented; held-out TEST evaluation passed |
| `04-execution-checklist.md` | How M2-A was executed, phase by phase, with exit criteria and evidence | Implemented |

## M1 gaps closed in M2-A (§1 of the authorization)

| Gap | Outcome | Evidence |
|---|---|---|
| AC-37 (21–100 pp performance unmeasured) | **Pass.** 21–100 pp p95 = 16.437 s (target < 60 s); ≤20 pp p95 = 4.589 s (target < 10 s) | 50 benchmark runs, 0 failures; `scripts/bench-extraction-results.json`; fixtures `backend/tests/fixtures/m2a-long/` (25/50/100 pp) |
| AC-29 (abort coverage client-side only) | **Pass (server-observed).** Truncated multipart body against a live server leaves no version row, no stored file, no audit events | `backend/tests/api/test_upload_disconnect.py` (2 tests) |
| AC-43 (docs overstated CI network isolation) | **Pass.** AC-43 row corrected: no test contacts an external host by inspection; CI does NOT disable the network | `docs/m1/07-test-strategy.md` lines 81, 117 |

## Evaluation headline (held-out TEST split, 4 contracts, 58 clauses)

- Segmentation exact-boundary F1 **1.000** (58/58) — threshold ≥ 0.70
- Classification accuracy **0.983** (57/58) — threshold ≥ 0.75
- Macro-F1 **0.946** — threshold ≥ 0.60
- Abstention rate **1.7%** — threshold ≤ 0.25
- One error: `test-service-01-c15`, expected `renewal`, predicted `term`.

Read the headline with its caveat (03 §8.3): the DEV and TEST
contracts come from the same synthetic generator, so the held-out
split measures generalization across contracts built the same way,
not across real-world contract drafting. Real contracts will score
lower; the next stage must measure that on independently built
material, not by re-tuning these rules.

## What M2-A deliberately does NOT do

No TF-IDF classification (proposal only, report §8), no M3 risk
detection, no semantic retrieval, no embeddings, no clause
dependency graphs, no legal conclusions, no LLM inference, no
report generation, no public deployment, no frontend clause
display (clause display in the viewer is a later-stage item), no
hosted resources, no CaseThread or PayableFix changes. Gate 2
remains deferred (P0-E). $0, CPU-first, synthetic-only.

## Key facts for the next stage

- Segmenter: `backend/app/services/segmentation.py`,
  `classifier_version` `m2a-rules-2`, stdlib only (`re`,
  `unicodedata`). Offset system: version-level concatenated text,
  pages joined in page order with a single `"\n"` separator;
  `join_pages()` is the single source of truth; clause
  `text_content` equals `concatenated[start_char:end_char]` exactly.
- Migration 007 adds the `clauses` table (17 RLS policies total:
  14 + 3 for clauses: SELECT/INSERT/DELETE; no UPDATE policy —
  re-segmentation deletes + re-inserts in one transaction).
- API: `POST /documents/{id}/segment` (409 unless `ready`/`partial`),
  `GET /documents/{id}/clauses` (paginated, `clause_type` filter),
  `GET /clauses/{id}`; audit event `clauses.segmented`
  (content-free metadata only).
- Taxonomy v0.2 stays provisional. D-10 (who reviews it) is still
  open — the founder has not named a reviewer.
- `classification_confidence` is a TEXT label (`high`/`medium`/`low`),
  a deterministic uncertainty score — not a probability, and not a
  REAL column as the DATABASE.md §4 proposal originally sketched.
- Sub-clauses under an attached section heading have `parent_clause_id`
  NULL: the heading is not a clause row (01 §3/§10).

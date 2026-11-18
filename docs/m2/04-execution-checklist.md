# M2-A Execution Checklist

**Status:** Implemented (2026-11-18). This checklist records how
M2-A was executed, phase by phase. It is not authorization for the
next stage.

## How to read this checklist

- Work ran in five parallel workstreams (A–E) with exclusive file
  ownership, merged sequentially by the coordinator. A step's exit
  criterion had to be met before merge; a failed check stopped the
  line.
- "Verify" means: run the command, record the output, keep the
  evidence for the M2-A report. A step without evidence is not done.
- The founder's stop point is marked **FOUNDER GATE**. Work does
  not pass it without his explicit approval in this chat.

## Phase A — Close the M1 gaps first (§1 of the authorization)

| # | Step | Exit criterion | Result |
|---|---|---|---|
| A1 | Generate deterministic 25/50/100-page text-extractable PDF fixtures within limits; clause-rich so they double as segmentation fixtures | Fixtures + manifest committed; byte-determinism verified by regenerating twice | Done — `scripts/generate-m2a-long-fixtures.py`, `backend/tests/fixtures/m2a-long/` (25/50/100 pp, 52/104/210 KB), identical hashes across 3 regenerations |
| A2 | Extend `scripts/bench-extraction.py` for repeated runs; benchmark per size class | ≥5 reps/fixture; n, mean, p50/p95, CPU, peak RSS, failures reported per class | Done — 50 runs, 0 failures; ≤20 pp p95 4.589 s, 21–100 pp p95 16.437 s, peak RSS ≤38.2 MB |
| A3 | Record AC-37 honestly | Pass only if 21–100 pp p95 < 60 s is measured with evidence; otherwise stays Partial | **AC-37 Pass** — measured p95 16.437 s, ~3.6× margin. Caveat recorded: VM heavily contended during the run (load 18.37), so wall times are conservative, not flattered |
| A4 | Build a server-observed mid-upload disconnect test | Live server + truncated body; assert no version row, no stored file, no audit events; report what the server observed | Done — `backend/tests/api/test_upload_disconnect.py` (2 tests). Server observed `http.disconnect` mid-body (64 of 1574 declared bytes); FastAPI returns 400; clean state proven. **AC-29 Pass (server-observed)** |
| A5 | Correct docs overstating CI network isolation | Every "network disabled" claim fixed to the truth | Done — `docs/m1/07-test-strategy.md` AC-43 (line 117) + AC-29 (line 81) corrected; repo-wide grep found no other overstatement. **AC-43 Pass** |

## Phase B — Segmentation core + migration 007

| # | Step | Exit criterion | Result |
|---|---|---|---|
| B1 | Define the offset coordinate system in writing before implementing | Version-level concatenated text, single documented separator, one joining function as source of truth | Done — `"\n"` separator; `join_pages()` in `segmentation.py`; documented in `docs/m2/01` |
| B2 | Implement `backend/app/services/segmentation.py` (stdlib only) + keyword classification | Pure functions, no I/O/DB/network; headings, numbering, subclauses, unnumbered sections, tables as containing-clause content, multiline + multi-page clauses; ambiguous region → one low-confidence `other` clause | Done — `classifier_version` `m2a-rules-2` (v1 failed the DEV gate at exact F1 0.355; v2 fixes 6 root causes + 7 label defects; see 01 §11) |
| B3 | Implement the clause service + repository + schemas + API | Segment persists clauses; re-segmentation idempotent (delete + re-insert, one transaction); tenant-authorized endpoints; content-free audit event | Done — `POST /documents/{id}/segment` (409 unless `ready`/`partial`), `GET /documents/{id}/clauses`, `GET /clauses/{id}`; `clauses.segmented` |
| B4 | Write migration 007; verify on a seeded scratch DB FIRST | Policy set 14 → 17 with zero drift on the old fourteen; upgrade/downgrade/upgrade round-trip; member/non-member writes; tenant isolation; backward compat | Done — verified on scratch, then applied to dev/test; both at `007_m2a_clauses` |
| B5 | Write `docs/m2/01-segmentation-design.md` | Offset system, rules, scoring, API, migration, security, limitations, API.md edits listed | Done (recreated in full during the follow-up; it was missing from disk) |

## Phase C — Taxonomy + annotation framework

| # | Step | Exit criterion | Result |
|---|---|---|---|
| C1 | Produce `docs/m2/02-taxonomy-annotation.md` from doc 06 v0.1 | Definitions + inclusion/exclusion per type; annotation guidelines; synthetic examples + counterexamples per type; overlap/nested/missing/ambiguous rules; versioned schema v0.2 with change log | Done — label set unchanged (20 + `other`); v0.2 is definitions/criteria/guidance only |
| C2 | Record the `other`-vs-`unclassified` decision explicitly | Keep `other` + low confidence for uncertainty, or justify a second catch-all | Done — keep `other` only; no second catch-all (§6) |
| C3 | Keep the provisional warning visible | Taxonomy provisional until qualified expert review; D-10 open; never described as legally validated | Done — warning at the top and repeated in §2, §5, §7 |

## Phase D — Evaluation

| # | Step | Exit criterion | Result |
|---|---|---|---|
| D1 | Build synthetic dataset `m2a-eval-1` with independently specified expected boundaries | Generator authors expectations from explicit clause markup; builder never imports segmentation code; contract-level dev/test split | Done — 8 contracts, 115 clauses (DEV 57 / TEST 58); `scripts/generate-m2-eval-dataset.py`; `backend/tests/fixtures/m2-eval/` |
| D2 | Write thresholds in `docs/m2/03-evaluation.md` BEFORE the final run | Segmentation F1, classification accuracy, macro-F1, abstention thresholds fixed in writing | Done — exact F1 ≥ 0.70, accuracy ≥ 0.75, macro-F1 ≥ 0.60, abstention ≤ 0.25 |
| D3 | DEV smoke run against the segmenter | Gate fails honestly if thresholds missed; fix the segmenter, never the thresholds or the dataset | Done — v1 failed (exact F1 0.355); v2 passes DEV at 1.000 exact F1 / 1.000 accuracy |
| D4 | Held-out TEST evaluation (coordinator-run, gated) | `PACTSCOPE_RUN_HELDOUT_EVAL=1`; fails on any missed threshold; no re-tuning on TEST | Done — exact F1 **1.000** (58/58), accuracy **0.983** (57/58), macro-F1 **0.946**, abstention **1.7%**; one error (`test-service-01-c15` renewal→term). Recorded in 03 §11 |

## Phase E — Full verification gate

| # | Step | Exit criterion | Result |
|---|---|---|---|
| E1 | Full backend suite + ruff + mypy, serially (no parallel pytest against the shared test DB) | Every check green; exact counts in the report | Backend full suite incl. evaluation: see the M2-A report §6 (run by the coordinator on the final tree) |
| E2 | Frontend typecheck + lint + Vitest + production build | Green (no frontend changes in M2-A) | See the M2-A report §6 |
| E3 | Playwright suite | Green (no frontend changes in M2-A) | See the M2-A report §6 |
| E4 | Commit + push + CI green | Single M2-A commit on `main`; CI run success | See the M2-A report §7 |
| E5 | **FOUNDER GATE — M2-A completion.** Submit the M2-A completion report. Stop; do not begin the next M2 stage or M3. | Founder acceptance in this chat. | Report submitted; awaiting founder decision. |

## Do-not list (applied to every phase)

- No TF-IDF classification implementation (proposal only, report §8),
  no M3 risk detection, no embeddings, no dependency graphs, no legal
  conclusions, no LLM inference, no report generation.
- No migration other than 007; never edit 001–006.
- No new runtime dependency (none added; stdlib only).
- No hosted resource, no Supabase project change, no CaseThread or
  PayableFix change.
- No real client contracts in fixtures, logs, screenshots, or bug
  reports. Synthetic data only.
- No test skipped, weakened, or deleted to make the suite green.
  A failing test is a finding, not an inconvenience. (The DEV gate
  failing on v1 is the process working as designed.)

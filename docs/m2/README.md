# M2-A — Clause Intelligence Foundations and Deterministic Baseline

**Status:** M2-A implemented (2026-11-18), founder-authorized 2026-11-18 23:37 PKT.
**M2-B implemented (2026-11-19)** — independent evaluation + TF-IDF baseline; verdict
INCONCLUSIVE, rules classifier `m2a-rules-2` retained. Stop at the M2-B gate — do not
begin M3, hosted Gate 2, or deployment without explicit founder authorization.
**M2-C implemented (2026-11-19)** — boundary hardening (`m2c-rules-1` active),
third corpus `m2c-eval-1`, read-only clause panel in the viewer. Stop at the M2-C
gate — do not begin M3, hosted Gate 2, or deployment without explicit founder
authorization.

**Reports:** M2-A `~/workspace/your_files/pactscope-m2a-completion-report-2026-11-19.md`;
M2-B `~/workspace/your_files/pactscope-m2b-completion-report-2026-11-19.md`;
M2-C `~/workspace/your_files/pactscope-m2c-completion-report-2026-11-19.md`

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
| `03-evaluation.md` | Synthetic evaluation dataset `m2a-eval-1`, contract-level splits, metric definitions, pass thresholds (set before the final run), DEV + held-out TEST results; M2-B §12 freeze + independent corpus `m2b-eval-1` (§13), §12.6 abstention/accuracy denominator clarification | Implemented; held-out TEST evaluation passed; M2-B independent evaluation passed all four reference bars |
| `04-execution-checklist.md` | How M2-A was executed, phase by phase, with exit criteria and evidence | Implemented |
| `05-expert-review-package.md` | Expert-review package (M2-B): taxonomy v0.2, definitions, examples, counterexamples, boundary cases, annotation guidance, evaluation disagreements, findings F-01–F-11 as open questions, blank review record + sign-off | Implemented; D-10 still OPEN — no reviewer named, taxonomy stays provisional |
| `06-evaluation-m2b.md` | M2-B rules-vs-TF-IDF comparison: thresholds + verdict rule (written before the run), results on both frozen materials, rare-class analysis, latency, verdict INCONCLUSIVE | Implemented |
| `07-tfidf-design.md` | TF-IDF baseline design (M2-B): scikit-learn RULES.md §3 review, training decision, LOCO validation, abstention-threshold selection, limitations | Implemented (`m2a-tfidf-1`, experiment only) |
| `08-evaluation-m2c.md` | M2-C third corpus `m2c-eval-1` + frozen `m2a-rules-2` baseline (§1) and new-rules gate `m2c-rules-1` (§2): before/after by dataset status (development / previously examined / untouched), per-contract + per-style, completeness metric, deteriorations | Implemented (`m2c-rules-1` active) |
| `09-clause-viewer.md` | M2-C read-only clause panel design: exact-span highlight in the extracted text (no PDF text-layer highlight claimed), clause→source-page navigation, DOCX without invented pages, uncertainty states, keyboard + responsive, warnings | Implemented |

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

Read the headline with its caveat (03 §11): the DEV and TEST
contracts come from the same synthetic generator, so the held-out
split measures generalization across contracts built the same way,
not across real-world contract drafting. Real contracts will score
lower; the next stage must measure that on independently built
material, not by re-tuning these rules.

## M2-B headline (independent evaluation + TF-IDF comparison)

- **Independent evaluation** (frozen `m2a-rules-2` on separately authored corpus
  `m2b-eval-1`, 7 contracts, 115 clauses): segmentation exact F1 **0.835** (P 0.945 /
  R 0.748), classification accuracy **0.907** (78/86), macro-F1 **0.929**, abstention
  **1.1%** (1/91). All four M2-A reference bars pass; the drop from the same-generator
  headline is concentrated in two schemes the rules never met — lettered sections
  (consult, 0/18) and title-case unnumbered headings (8 clauses). On the four schemes
  the rules do handle, the independent corpus scores 71/71 exact (03 §13).
- **TF-IDF baseline** (`m2a-tfidf-1`, scikit-learn 1.9.1, word n-grams (1,2) +
  multinomial LogisticRegression, trained on the 57 DEV clauses only): on TEST
  accuracy 0.914 / macro-F1 0.837; on `m2b-eval-1` accuracy 0.895 / macro-F1 0.841 —
  against rules 0.983 / 0.946 and 0.907 / 0.929. TF-IDF fixes all 8 rules errors on
  `m2b-eval-1` but makes 9 of its own, 7 structurally impossible (zero training
  support for `assignment` / `renewal`). Under the §5.4 abstention rule TF-IDF
  abstains on 100% of predictions (max confidence 0.477 TEST / 0.444 m2b); under
  its own 0.15 threshold it abstains on 10.3% (TEST) / 48.4% (m2b) (06 §§6–8).
- **Verdict: INCONCLUSIVE** (pre-written rule, 06 §2.2). Retain `m2a-rules-2`;
  do not activate TF-IDF. What would decide it: training support for
  `assignment` / `renewal` and the support-1/2 classes, a second independent
  corpus, and calibrated probabilities or an accepted abstention policy.
- **Integrity:** parent-clause invariant enforced at the service layer
  (`clause_service.validate_parent_links`, no migration 008); page text
  byte-identical through segmentation; M2-A abstention denominator corrected
  from 1/57 to 1/58 (03 §12.6; rate 1.7% unchanged). Expert-review package
  delivered (05); D-10 still OPEN — taxonomy stays v0.2, provisional.

## M2-C headline (boundary hardening + third corpus + clause viewer)

- **Third corpus** `m2c-eval-1` (8 contracts, 118 clauses, Australian parties,
  AUD, 2028 dates, NSW law; DEV 60 / TEST 58): frozen `m2a-rules-2` baseline on
  TEST exact F1 **0.706**, completeness **0.517** (30/58). New rules
  `m2c-rules-1` on the untouched TEST: exact F1 **1.000** (58/58), accuracy
  **0.931**, macro-F1 **0.936**, abstention **0.017**, completeness **0.931**
  (54/58) — all bars pass with margin; no segmentation regression on any
  earlier dataset (`m2b-eval-1` 0.835 → 1.000; `m2a-eval-1` TEST unchanged).
  The DEV 1.000 / m2b 1.000 figures are development/previously-examined fits,
  not generalisation claims; the honest headline is the untouched TEST result.
  Four TEST labels remain wrong (payment→delivery ×2, indemnity→liability_cap,
  other→force_majeure); force_majeure precision 1.00 → 0.67 is the only
  per-class metric that worsened while previously perfect (08 §2.5).
- **Viewer:** read-only clause panel in the existing document viewer
  (ordinal list, provisional labels + confidence words, clause→source-page
  navigation, exact-span highlight in the extracted text, DOCX without
  invented pages, `other`/uncertain surfaced, keyboard + responsive, both
  warning lines). No PDF text-layer highlight was built or is claimed (09).
- **Integrity:** parent-invariant tests 7 → 17; service-layer validation
  re-examined and held sufficient, **no migration 008**; residual
  direct-write limitation documented with empirically verified audit queries.
  TF-IDF not activated or retrained; D-10 still OPEN, taxonomy stays v0.2.

## What M2-A deliberately does NOT do

No TF-IDF classification in the production path (M2-B built it as an experiment only —
`m2a-tfidf-1`, verdict INCONCLUSIVE, rules classifier retained), no M3 risk
detection, no semantic retrieval, no embeddings, no clause
dependency graphs, no legal conclusions, no LLM inference, no
report generation, no public deployment, no hosted resources, no CaseThread or PayableFix changes. Gate 2
remains deferred (P0-E). $0, CPU-first, synthetic-only. (Clause display in the
viewer, a later-stage item in M2-A, was built read-only in M2-C — see 09.)

## Key facts for the next stage

- Segmenter: `backend/app/services/segmentation.py`,
  `classifier_version` `m2c-rules-1` (active as of M2-C; `m2a-rules-2` frozen
  and kept runnable via a version parameter for baselines — the module
  default stays frozen so baseline tests reproduce exactly, the service
  passes the active version explicitly), stdlib only (`re`,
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

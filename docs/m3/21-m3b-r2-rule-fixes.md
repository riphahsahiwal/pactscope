# M3-B-R2 Rule Fixes — Workstream D Evidence (`m3b-rules-3`)

**Status:** IMPLEMENTED, local only, uncommitted (coordinator commits).
**Scope:** `backend/app/services/risk_rules.py` (PT-04, IP-01, IP-03
only), `backend/tests/unit/test_risk_rules_pt04_ip.py` (25 new tests,
all red-green), two fixture/version updates in the existing
`test_risk_rules.py`, one version pin in
`test_analysis_api.py`, this document. Plus a coordinator
follow-up (2026-11-20 evening): registering classifier
`m2c-rules-2` in `KNOWN_CLASSIFIER_VERSIONS` (§5) and the
first R2 DEV gold measurement (§6).
**Rule-set version:** `m3b-rules-3` (was `m3b-rules-2`).
**Method:** each fix was developed against the R1 report §5–§6 plus
the DEV gold inputs it had to match; every behaviour-change test
failed on the pre-fix code first (verified by stashing the rule
change only). No TEST split was run, no gold label was changed, no
threshold was moved, no existing test was deleted or relaxed.
**DEV material used:** `m3b-r1-eval-1` DEV (78 annotations) and
`m3b-eval-1` DEV (68 annotations), gold level, measured while the
rule work was done. The fresh R2 DEV corpus landed after the rule
work (12 contracts, 6 dev / 6 test, 442 clauses) and was measured
at gold level afterwards (§6: PT and IP both P/R 1.000, support 14
each); its end-to-end DEV path is blocked on a harness bug (§6).
The R2 TEST gate adjudicates the residual PT-04 risk in §3.4.

> Plain English: the R1 gate found two rule-level problems. First,
> PT-04 cried wolf: it paired any two payment clauses that happened
> to mention different currencies, even when the clauses had nothing
> to do with each other — three false alarms on the held-out test
> set. It now fires only when the two clauses are positively linked
> (same clause, a cross-reference, or the same payment section) and
> the foreign currency is actually the currency of a stated payment,
> not a passing mention or a ceiling. Second, the IP-ownership rules
> missed most held-out IP issues (3 of 12 found) because they only
> recognised the wordings "belong to" and "retains ownership". They
> now recognise the plain ownership wordings ("owns", "shall own",
> "is the owner/property of"), ownership transfers ("assigns /
> transfers ownership"), and tell same-work conflicts apart from
> split ownership ("packaging designs" vs "product designs" are
> different work). On all three DEV corpora the payment-terms and
> IP-ownership scores are perfect (R1 DEV: unchanged; R2 DEV:
> P/R 1.000), and no valid warning was lost.

## 1. Overall before/after (DEV gold only)

Baselines are the `m3b-rules-2` code at `f335f59`, before any
workstream D fix. "Fresh DEV" is `m3b-r1-eval-1` DEV; "m3b DEV" is
`m3b-eval-1` DEV.

| Level | Before (`m3b-rules-2`) | After (`m3b-rules-3`) |
|---|---|---|
| Fresh DEV gold, overall | TP 78 / FP 0 / FN 0 — P 1.000, R 1.000 | **Identical, every cell** — raw candidates 86, keys 78, abstentions 229 |
| Fresh DEV gold, payment_terms | TP 7 / FP 0 / FN 0 — P 1.000, R 1.000 | **Identical** |
| Fresh DEV gold, ip_ownership | TP 8 / FP 0 / FN 0 — P 1.000, R 1.000 | **Identical** |
| m3b DEV gold, overall | TP 66 / FP 4 / FN 2 — P 0.943, R 0.971 | **Identical TP/FP/FN** — raw candidates 77 → 76, abstentions 186 → 187 |
| m3b DEV gold, payment_terms | TP 7 / FP 0 / FN 0 — P 1.000, R 1.000 | **Identical** |
| m3b DEV gold, ip_ownership | TP 6 / FP 0 / FN 0 — P 1.000, R 1.000 | **Identical** |

**Payment-terms recall delta on DEV: zero.** No payment-terms
recall was lost on either DEV corpus (7/7 before and after on
both). **IP recall delta on DEV: zero** (8/8 fresh, 6/6 m3b,
before and after).

The single changed outcome across both DEVs (found by diffing
every PT/IP candidate and abstention before/after with
harness-faithful inputs): `m3b-supply-01-c13` no longer yields an
IP-01 candidate. The clause states created-work ownership *and*
"shall retain ownership" of the same work, so IP-01 now correctly
abstains (the bare-infinitive pre-existing pattern, §4.2). No gold
annotation is lost: the clause's gold key (`ip_ownership`,
{c13}) is the IP-03 annotation, still matched by the IP-03
same-clause candidate. The old IP-01 emission was a duplicate-key
emission (same category + same clause set as the IP-03 gold key),
so removing it is strictly cleaner — the clause now yields one
candidate (the conflict) instead of two. That is the whole
77 → 76 / 186 → 187 move. The remaining m3b DEV gold gaps are
unchanged and are the known disputed cases (IS-03 ×2, GL-03 ×1,
CS-01 ×1 FPs; CoC-02 ×2 FNs — none touched by this workstream).

## 2. PT-04 before/after

### 2.1 The defect (R1 report §5.4, §6)

PT-04 fired on any two payment clauses whose currency sets
differed (amounts or bare mentions), provided at least one amount
appeared in the pair and neither span stated a conversion. A
shared currency mention was enough — no relationship between the
clauses was required. On the spent R1 TEST it produced three
gold-level false positives (service-02 c08+c24, supply-02
c08+c09, supply-02 c09+c10): payment-clause pairs that share only
a bare currency mention, with no payment-terms relationship. The
R1 Group 4 fix (bare mentions count as the second currency token)
cleared DEV but left this pair shape firing. The TEST clause texts
were NOT read for this fix (spent corpus; tuning against it is
forbidden) — the fix is designed from the rule's own definition
plus the DEV gold pairs it must preserve.

### 2.2 The positive-evidence requirement (precise statement)

`m3b-payment_terms-04` fires only when ALL of the following hold:

1. **Attached currencies differ.** A currency counts only where
   it is the currency of a stated payment: it must occur (as an
   amount or a bare mention) in a sentence that contains a
   payment word — a fee/price/cost noun or a pay/bill/invoice
   verb (`fee`, `price`, `cost`, `amount`, `charge`, `payment`,
   `invoice`, `bill`, `levy`, `royalty`, `instalment`,
   `subscription`, `pay`, `payable`, `billed`, `invoiced`,
   `reimburse`, … — `_PAYMENT_WORDS` in the code) — **and** no
   cap/limit marker (`not exceed`, `no more than`, `not more
   than`, `up to`). A currency mentioned only in a sentence with
   no payment wording ("the USD figure in schedule 2 is shown
   for reference only") is a passing mention, not a payment term.
   A currency stated only as a ceiling ("the total amount payable
   must not exceed USD 10,000") states a limit, not the currency
   the payment is made in. (`maximum`/`cap` are deliberately NOT
   cap markers: "the maximum fee is USD 5,000" still states the
   fee's own currency.)
2. **At least one actual amount** appears in the pair (unchanged
   from `m3b-rules-2`: two bare mentions alone do not fire).
3. **No conversion pattern** in either span (unchanged, plus one
   addition: a stated equivalence — "NZD 5,000, equivalent to
   USD 3,000" — states the conversion between the two currencies,
   so it now abstains; see §3.3).
4. **Positive evidence of the relationship** between the two
   clauses — one of:
   - **(a) Same clause.** Both currencies sit in one payment
     clause; the clause itself joins them.
   - **(b) Explicit cross-reference.** Either clause cites the
     other's clause number (`_cross_ref_to`, either direction).
   - **(c) Same payment section.** Both clauses share the same
     top-level section number (the integer part of
     `clause_number`: "4.1" and "4.2" share section "4").

   A shared currency, amount, party name, or date alone is NOT
   evidence and never satisfies (4). When the first later partner
   with a differing currency lacks evidence, the rule keeps
   searching later partners instead of pairing with it.

The DEV gold pairs satisfy (4c) and (1): fresh
`m3b-r1-service-01` c07/c08 are clauses 4.1/4.2 ("monthly fee of
NZD 18,000" / "costs are billed in USD"), and m3b
`m3b-service-01` c06/c07 are clauses 6.1/6.2 ("monthly fee of SGD
18,000" / "costs shall be invoiced in USD"). Both are preserved
(§1).

### 2.3 Hard negatives (new tests, all red-green)

All fixture text in `test_risk_rules_pt04_ip.py` is independently
authored; no TEST text was used.

| Test | Shape | Pre-fix | Post-fix |
|---|---|---|---|
| `different_sections_no_link` | Fee NZD 18,000 (4.1) + costs billed USD (9.2), no link | FIRES | silent |
| `shared_party_and_date_do_not_link` | Same parties, same date 1 June 2029, sections 3.1/8.1 | FIRES | silent |
| `shared_amount_figure_does_not_link` | Same figure 5,000 in NZD vs USD, sections 2.1/7.1 | FIRES | silent |
| `cap_sentence_currency_does_not_count` | Fee NZD (4.1) + "total must not exceed USD 10,000" (4.2, same section) | FIRES | silent |
| `passing_currency_mention_does_not_count` | Fee NZD (4.1) + "USD figure in schedule 2 is shown for reference only" (4.2) | FIRES | silent |
| `stated_equivalence_is_a_conversion` | "NZD 5,000, equivalent to USD 3,000" in one clause | FIRES | silent |

Preservation tests (pass before and after by design — they pin
recall, they are not behaviour-change tests): same-section pair
(5.1/5.2, EUR fee + GBP costs) fires; cross-reference pair
(5.1 citing 7.2) fires; same-clause pair (USD fee + GBP charge)
fires.

### 2.4 Residual risk, stated plainly

The gate cannot be verified against the spent R1 TEST, and the
fix was deliberately NOT tuned to it. Two same-section pairs with
payment-attached currencies still fire — if the R1 TEST false
positives turn out to be same-section pairs (supply-02 c08+c09
and c09+c10 cannot be excluded on the evidence available to this
workstream), they will still fire under `m3b-rules-3`. The far-apart
pair (service-02 c08+c24) is the shape this fix certainly kills.
The fresh R2 TEST gate is the adjudicator; if it shows same-section
false positives, the next step is a finer link (e.g. same named
payment item), which this round deliberately did NOT impose
because it would kill both DEV gold PT-04 pairs (fee vs costs are
different payment items, and DEV gold counts them as a genuine
PT-04 conflict).

A second limitation: the same-section leg needs `clause_number`.
Clauses with no parseable number (the two unnumbered-heading
contracts in the fresh corpus carry `clause_number` None) can only
pair cross-clause via an explicit cross-reference. The segmenter
normally emits clause numbers, so this bites only unnumbered
contracts; it is a recall limitation, recorded here, not silently
worked around with ordinal adjacency (adjacent ordinals do not
discriminate the TEST false-positive shape).

## 3. What changed in `risk_rules.py` (PT-04)

- New `_attached_currencies` (attached currency codes + amounts
  per span), `_PAYMENT_WORDS` / `_PT04_CAP_MARKERS`,
  `_top_section`, `_pt04_positive_evidence`.
- `_rule_payment_terms_04` rewritten around them: attached
  currencies replace `_find_currency_codes`/`_find_amounts` for
  the pair test; partner search skips unlinked partners;
  conversion check gains `"equivalent"`.
- Registry trigger summary for `m3b-payment_terms-04` updated to
  record the evidence requirement. No other rule, no threshold,
  no operative-text interface, no persistence gate touched.
- Existing-test fixture updates (NOT weakenings — the clause texts
  and assertions are unchanged; the fixtures now supply the
  structural metadata the rule requires, matching the DEV gold
  numbering): `POSITIVE_FIXTURES["m3b-payment_terms-04"]` clauses
  now carry numbers 5.1/5.2; `test_r1_pt04_bare_currency_mention_fires`
  now carries 6.1/6.2. Without the numbers those tests assert a
  firing the new rule definition forbids, so the fixtures had to
  move with the rule; the assertions themselves (PT-04 fires on
  exactly these texts) are untouched and still strict.

## 4. IP-01 / IP-03 recall gap

### 4.1 The gap

R1 TEST gold IP recall was 0.250 (3/12) while DEV gold IP was
perfect — a genuine held-out pattern gap, not an upstream error
(5 of the 9 misses were on correctly labelled `ip` clauses). The
DEV-driven rules only ever saw two ownership wordings: "belong
to" (IP-01/IP-03) and "retains/keeps ownership" (pre-existing /
IP-03). The classifier audit (`docs/m3/18` §5) independently found
the same word on the classifier side: "`ip` loses because 'owns'
is not a keyword" — corroboration that "owns" is the missing
vocabulary on both sides of the pipeline. All fixes below are
general pattern families, derived from the rule code and the five
dimensions in the brief; no new legal interpretation was invented.

### 4.2 IP-01 — weaknesses found and fixed

1. **Trigger vocabulary too narrow.** Only "belong to /
   belongs to / owned by / vests in / shall be owned by" fired.
   Added: "owns", "shall/will/must own", "vest in", "is/are/be
   the owner of", "is/are/be/becomes/become the property of".
   Bare "own" is deliberately NOT added: "own business" is an
   IP-02 scope phrase and would match it.
2. **Pre-existing patterns too narrow and verb-form blind.**
   "retain ownership" (bare infinitive, as in "shall retain
   ownership") did not match "retains ownership"; "retains all
   rights" / "retains title" / "remains the property of" were
   absent; "background" only matched as "background ip". Added:
   "retain/keep ownership" (both forms), "retains/retain all
   rights", "retains/retain title", "remains/remain the property
   of", bare "background", "existing/prior intellectual property",
   "existing/prior ip", and verb-qualified "before/prior to this
   agreement" ("made/created/developed/produced/written/existing
   before this agreement", "made/created/developed/existing prior
   to this agreement"). Bare "before this agreement" was
   deliberately NOT added: it also matches work created during
   the agreement ("created before this agreement ends"), which is
   created work, not pre-existing material.

Dev-example evidence (new tests; all failed pre-fix):

| Test | Result post-fix |
|---|---|
| `owns_and_shall_own_fire` ("The Supplier owns all reports…"; "The Customer shall own all training notes…") | IP-01 fires (×2) |
| `owner_and_property_phrasings_fire` ("is the owner of…"; "are the property of…") | IP-01 fires (×2) |
| `bare_retain_ownership_abstains` ("…belong to the Customer. The Supplier shall retain ownership of its background materials.") | silent |
| `retains_all_rights_abstains` | silent |
| `background_material_abstains` ("…background technology remains the property of the Supplier.") | silent |
| `work_made_before_the_agreement_abstains` ("All reports made before this agreement belong to the Supplier.") | silent |

### 4.3 IP-03 — weaknesses found and fixed

1. **Statement shapes too narrow.** `_ownership_statements`
   recognised only belong-to / owned-by / vests-in /
   retain-or-keep-ownership / grants-ownership. Added:
   "owns" / "shall/will/must own"; "is the owner of" (both
   directions: "<party> is the owner of <work>" and "the owner
   of <work> is <party>"); "<work> is/are/be/becomes the
   property of <party>"; "vest in"; assignment/transfer as
   ownership transfer — "assigns/transfers ownership of <work>
   to <party>" (the recipient owns), "assigns/transfers …
   in <work> to <party>" ("assigns all right, title and interest
   in the Deliverables to the Customer"), "… to <party> …
   in <work>"; and a trailing "to <party>" recipient on
   grants-ownership. A licence grant ("grants a licence to use")
   is still NOT an ownership statement — only a grant *of
   ownership* is.
2. **Work capture swallowed the second statement.** Every work
   capture was `(.+)$`, so "The Customer owns the Deliverables
   and the Supplier owns the Deliverables" produced ONE statement
   (the second "owns" sat inside the first match). All work
   captures now end at a lookahead (`_WORK_CAPTURE_END`) that
   stops before a second "and the <party> <ownership verb>"
   statement. (Found by the new tests, not by inspection alone.)
3. **Head noun alone does not identify the work.** "packaging
   designs" vs "product designs" shared the head "design" and
   counted as a conflict (documented residual in `docs/m3/11`
   §13 Group 9). Statements now carry (party, head, modifier);
   a conflict needs the same head AND the same modifier where
   both sides state one. A side with no modifier ("the
   Deliverables") still conflicts with any modifier — the
   unmodified phrase does not distinguish the work.
4. **Negation discipline kept.** "shall not own" does not match
   "shall own"; "does not own" has no "owns"; "jointly owned by
   both parties" yields one statement (joint ownership is not a
   conflict between owners).

Dev-example evidence (new tests; all failed pre-fix except the
two guards marked †):

| Test | Result post-fix |
|---|---|
| `owns_conflict_fires` (Customer owns vs Supplier owns the Deliverables) | IP-03 fires, 2 spans |
| `shall_own_against_belongs_to_fires` | IP-03 fires, 2 spans |
| `property_of_against_belongs_to_fires` | IP-03 fires, 2 spans |
| `assignment_against_retained_ownership_fires` ("assigns all right, title and interest in the Deliverables to the Customer" vs "retains ownership of the Deliverables") | IP-03 fires, 2 spans |
| `transfer_of_ownership_fires` | IP-03 fires, 2 spans |
| `same_clause_owns_conflict_fires` | IP-03 fires, 1 span |
| `same_head_different_subject_no_fire` ("packaging designs" vs "product designs") | silent |
| `licence_against_retained_ownership_no_fire` † (guard: licence + retained ownership is consistent) | silent |
| `split_by_subject_no_fire` ("keeps ownership of its earlier templates" vs "owns the Deliverables") † (guard) | silent |
| `joint_ownership_no_fire` † (guard) | silent |

All five brief dimensions are covered by the tests above:
newly created work (owns/shall-own positives); pre-existing
exclusions (§4.2); licensing vs ownership transfers (licence
negative + assignment/transfer positives); split ownership and
permitted exceptions (subject-split negatives, joint ownership);
conflicting ownership obligations (all conflict positives).

### 4.4 Deliberately NOT changed (IP)

- **Temporal splits are not suppressed.** "The Supplier owns the
  Deliverables until paid, then they belong to the Customer"
  still fires IP-03 (two owners, same work). Treating sequential
  ownership as non-conflicting would need a legal interpretation
  of when ownership passes; none was invented.
- **Synonym work is not equated.** "Work Product" vs
  "Deliverables" for the same deliverable still do not match —
  equating them would need a synonym map, which is a semantic
  judgement, not a pattern. The modifier check only separates
  work that is *stated* differently.
- **No guard / label-trust change.** No new abstention guard was
  needed: the fixes are pattern-level, inside the rules. Nothing
  to hand to workstream C on this point.
- **IP-02 untouched.** Licence-scope detection was not part of
  the gap (DEV IP-02 was perfect; the TEST gap is IP-01/IP-03).
- **CoC-02, IS-03, LP-01, thresholds, gold labels:** untouched,
  per the brief (CoC-02 interpretation preserved; IS-03 corpus
  disagreement unresolved by design; no threshold moved).

## 5. Version record — `m3b-rules-3`

- `RULE_SET_VERSION`: `m3b-rules-2` → **`m3b-rules-3`** in
  `backend/app/services/risk_rules.py` (module docstring,
  `evaluate_rules` docstring, and the `detection_basis` /
  `interpretation_status` comments updated to match). The
  analysis service (`backend/app/services/analysis.py`) reads
  the constant — no literal there to change; it stamps
  `m3b-rules-3` on runs automatically.
- Registry test pin updated to 3
  (`test_risk_rules.py::test_registry_counts_and_dormant_rules`,
  rule counts 32/2/34 unchanged — the pin was updated, not
  deleted, and no count assertion was relaxed).
- Analysis API pin updated to 3
  (`test_analysis_api.py::test_analyze_happy_path`, a
  version-pin follow-through, not a rule change).
- Classifier version untouched: `m2c-rules-1`,
  `ACTIVE_CLASSIFIER_VERSION`, and `segmentation.py` were not
  modified in any way.
- Classifier **registration** (coordinator follow-up, 2026-11-20
  evening — version-registration change, NOT a rule-behaviour
  change): `"m2c-rules-2"` added to `KNOWN_CLASSIFIER_VERSIONS`
  in `risk_rules.py` (now `("m2a-rules-2", "m2c-rules-1",
  "m2c-rules-2")`). Workstream C had introduced
  `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-2"` in
  `segmentation.py`, but `analysis.run_analysis` (P-02) and
  `evaluate_rules` (A-07) both read the `risk_rules` tuple, so
  the new classifier's clauses were rejected as unknown —
  this is what made three `test_resegmentation_invalidation`
  tests fail (§6) and what made the R2 harness fail loudly at
  its version assert before touching the DB. `segmentation.py`
  itself was still not modified.
- NOT updated (coordinator follow-ups, outside this workstream's
  files): the `rule_version` examples in `docs/API.md`
  (still `m3b-rules-2`) and the `web/e2e/risk-candidates.spec.ts`
  assertions (still `m3b-rules-2`) — both will fail against a
  `m3b-rules-3` build until updated; `docs/m3/11` §2/§13 has no
  R2 entry yet. Frozen manifests (`m3b-eval-1`,
  `m3b-r1-eval-1`) correctly still record `m3b-rules-2` and were
  NOT touched — they record the version evaluated against, not
  the live engine.

## 6. Verification evidence

Commands run from `backend/` (venv `backend/.venv`, `TMPDIR`
under the project):

```
.venv/bin/ruff check app/services/risk_rules.py tests/unit/test_risk_rules.py \
    tests/unit/test_risk_rules_pt04_ip.py tests/integration/test_analysis_api.py
.venv/bin/ruff format --check <same four files>
.venv/bin/mypy app/services/risk_rules.py
TMPDIR=.../.tmp .venv/bin/python -m pytest tests/unit/test_risk_rules_pt04_ip.py \
    tests/unit/test_risk_rules.py -q --junitxml=.tmp/junit-r2d-unit.xml
TMPDIR=.../.tmp .venv/bin/python -m pytest tests/evaluation/test_m3b_r1_evaluation.py::test_m3b_r1_gold_dev \
    tests/evaluation/test_m3b_evaluation.py::test_m3b_gold_dev -q -s
TMPDIR=.../.tmp .venv/bin/python -m pytest tests/ -q --junitxml=.tmp/junit-r2d-full.xml
TMPDIR=.../.tmp .venv/bin/python -m pytest tests/integration/test_clauses.py \
    tests/integration/test_corpus.py tests/integration/test_evidence_verifier.py \
    tests/integration/test_extraction_pipeline.py tests/integration/test_ingestion.py \
    tests/integration/test_ingestion_state.py tests/integration/test_membership_loading.py \
    tests/integration/test_negative_identity.py tests/integration/test_parent_clause_invariant.py \
    tests/integration/test_resegmentation_invalidation.py tests/integration/test_retention.py \
    tests/integration/test_retention_storage.py tests/integration/test_rls_tenant_isolation.py \
    tests/integration/test_supabase_jwt.py -q --junitxml=.tmp/junit-r2d-rerun.xml
TMPDIR=.../.tmp .venv/bin/python -m pytest \
    tests/integration/test_resegmentation_invalidation.py::test_no_silent_transfer_new_run_produces_new_findings \
    tests/integration/test_resegmentation_invalidation.py::test_invalidation_atomicity_parent_failure_rolls_back \
    tests/integration/test_resegmentation_invalidation.py::test_concurrent_analysis_and_resegmentation \
    tests/integration/test_rls_tenant_isolation.py -q --junitxml=.tmp/junit-r2d-rerun2.xml
PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=m2c-rules-2 PACTSCOPE_M3B_R2_RULE_VERSION=m3b-rules-3 \
    TMPDIR=.../.tmp .venv/bin/python -m pytest \
    tests/evaluation/test_m3b_r2_eval.py::test_m3b_r2_gold_dev \
    tests/evaluation/test_m3b_r2_eval.py::test_m3b_r2_e2e_dev -q -s \
    --junitxml=.tmp/junit-r2d-r2eval-dev.xml
```

Results:

- `ruff check`: clean on all four files. `ruff format --check`:
  clean (two files reformatted once during the work).
- `mypy` (`app/services/risk_rules.py`): clean.
- New tests: **25 passed, 0 failed** on the fixed code. Red-green:
  with only `risk_rules.py` stashed (pre-fix code), **19 failed /
  6 passed** — the 19 are exactly the behaviour-change tests
  (PT-04 hard negatives, IP-01/IP-03 new positives and new
  negatives); the 6 that pass on both versions are the documented
  preservation guards (PT-04 same-section / cross-reference /
  same-clause pairs; IP-03 licence, split-by-subject, and joint-
  ownership negatives). Stash restored afterwards; version
  re-verified as `m3b-rules-3`.
- Unit area (`test_risk_rules.py` 97 + `test_risk_rules_pt04_ip.py`
  25): **122 passed, 0 failed** (JUnit
  `.tmp/junit-r2d-unit.xml`).
- DEV gold re-measured after the fix (§1): PT and IP recall
  unchanged on both corpora; the only changed DEV outcome is the
  IP-01 duplicate emission on `m3b-supply-01-c13` (§1).
- Full backend suite: **654 tests — 557 passed, 19 failed, 68
  errors, 10 skipped** (JUnit `.tmp/junit-r2d-full.xml`).
  **Zero failures in this workstream's area** (no
  `test_risk_rules*`, `test_analysis_api`, or evaluation test
  failed — including `test_analyze_happy_path`, whose
  `candidates_persisted` / `abstentions` counts are unchanged).
  The 10 skips are the gated evaluation tests (M2-B, M2-C,
  M2-D, M3-B TEST ×2, M3-B-R1 TEST ×2, segmentation held-out).
  Caveat, stated plainly: this run was **contended** — a
  sibling workstream started a second full backend suite
  against the same shared test DB at 16:12 while mine (started
  15:58) was still running, and the suite took 30 min instead
  of R1's ~11 min. All 87 bad rows were integration tests whose
  setup/teardown hit the shared DB (`UniqueViolation` on the
  fixed seed UUIDs, `ForeignKeyViolation` on
  contracts/document_versions/document_pages) — the classic
  signature of two suites seeding/truncating the same tables.
- Serial re-run of the 14 affected integration files alone
  (no other suite running, `.tmp/junit-r2d-rerun.xml`):
  **83 of 87 passed**. The 4 that still failed were NOT
  contention: three `test_resegmentation_invalidation` tests
  failed inside `analysis.run_analysis` with a 422
  `CLASSIFIER_VERSION_UNKNOWN` — the clauses carried the new
  active classifier `m2c-rules-2`, which `risk_rules.
  KNOWN_CLASSIFIER_VERSIONS` did not yet list (the
  registration gap fixed by the coordinator follow-up, §5);
  the fourth (`test_rls_tenant_isolation::
  test_cross_tenant_insert_is_blocked_by_rls`) errored at setup
  with a `UniqueViolation` on `organizations_pkey` from stale
  seed state left by the contended run.
- After the `m2c-rules-2` registration: re-run of those 4
  tests **9 passed, 0 failed** (exit 0,
  `.tmp/junit-r2d-rerun2.xml` — the 3 resegmentation tests plus
  all 6 RLS tests). Unit area re-run after the registration:
  **122 passed, 0 failed**; `ruff check` / `ruff format
  --check` clean on `risk_rules.py`.
- R2 DEV gold (corpus landed after the rule work — first
  measurement, `m2c-rules-2` / `m3b-rules-3`,
  `test_m3b_r2_gold_dev` **PASSED**): OVERALL P 0.955, R
  0.980, F1 0.967, support 150, FDP 0.045; raw candidates 174,
  distinct keys 154, abstentions 275, severity agreements 147
  of 147 TPs. **payment_terms: P 1.000, R 1.000, support 14,
  FDP 0.000, HN-emit 0/11. ip_ownership: P 1.000, R 1.000,
  support 14, FDP 0.000, HN-emit 0/5.** No `m3b-rules-2`
  baseline exists for R2 DEV (the corpus did not exist while
  rules-2 was installed), so this is the `m3b-rules-3`
  baseline, not a delta. Non-perfect categories are outside
  this workstream: liability_cap FDP 0.143, limitation_period
  FDP 0.036, change_of_control P/R 0.833.
- R2 DEV end-to-end: **BLOCKED — no baseline numbers exist.**
  The registration fix let the harness past its version
  asserts and the pipeline ran (segmentation + analysis
  completed for the first DEV contract), but
  `test_m3b_r2_e2e_dev` **FAILED** with `TypeError: '<' not
  supported between instances of 'str' and 'NoneType'` in
  `tests/evaluation/m3b_r2_metrics.py:88` (`dedup_emitted`
  sorts clause-id sets that contain `None`). The `None` comes
  from the harness's own `_manifest_id_for_span`, which
  returns `None` when a live segment's `(start_char,
  end_char)` matches no manifest clause — the e2e code
  deliberately allows `None` in the set ("an upstream boundary
  error, not a rule match"), but the metrics sort cannot
  handle it. This is a **harness bug (workstream B's file,
  not touched here)**, unmasked by the registration fix, not
  a rule bug. A read-only probe replicating the harness's
  mapping for all 6 DEV contracts (`/tmp/r2e2-probe.py`,
  harness's own helpers) found: 5 contracts have 1 unmapped
  segment each and **zero** `None`-bearing finding keys;
  `m3b-r2-saas-01` is the outlier — the live segmenter emits
  **17 clauses vs 35 in the manifest** (13 unmapped segments),
  producing 12 `None`-bearing keys across 8 categories
  (including one `m3b-payment_terms-02` key; **no
  PT-04/IP-01/IP-03 candidate carries a `None` clause id in
  any DEV contract**). Once workstream B makes `dedup_emitted`
  tolerate `None`, saas-01's e2e numbers will still be
  dominated by that upstream segmentation gap (workstream C's
  area).
- No migration, no new dependencies (stdlib only), no gold-label
  changes, no threshold changes. The spent R1 TEST corpus was
  never executed and never read for tuning; the fresh TEST
  numbers in `.tmp/m3b-r1-eval-results.json` are the R1 gate's,
  untouched by this workstream.

## 7. Environment note (verification only)

During this work the VM had again wiped the apt PostgreSQL
binaries and the `postgres` OS user while `.pgdata` survived
(known lesson, `docs/SETUP.md` §0.5). The cluster was recovered
with the documented pgserver fallback: recreated the `postgres`
user (uid 103 / gid 105), `chmod 711 /home/hatch`, started the
cluster with
`~/.local/lib/python3.12/site-packages/pgserver/pginstall/bin/pg_ctl
-D ~/workspace/pactscope/.pgdata start`. A sibling workstream's
`apt-get update` was still running at the time; no apt install
was attempted by this workstream and no data directory was
touched. The test database is up on port 5433; `alembic_version`
was not changed (no migration in this workstream).

## 8. What this workstream did NOT do (for the coordinator)

- No changes to `segmentation.py`, `clause_service.py`,
  `analysis.py`, `evidence.py`, or any evaluation
  fixture/generator/harness. No changes to gold labels (any
  corpus), no threshold changes, no test weakening (two existing
  PT-04 fixtures gained clause numbers — §3 — which is a fixture
  update to the new rule definition, not a relaxation: the texts
  and assertions are unchanged).
- No branch operations, no commits, no pushes. Changes are
  uncommitted, as briefed.
- No guard/label-trust implementation (none was found necessary —
  §4.4).
- `docs/API.md` and `web/e2e/risk-candidates.spec.ts` version
  strings, and a `docs/m3/11` R2 entry, are left for the
  coordinator (§5).
- The R2 DEV corpus landed after the rule work (§6): gold
  re-measured on it (PT recall 1.000, IP recall 1.000, both
  FDP 0.000); the R2 TEST gate still adjudicates the §2.4
  residual. R2 DEV end-to-end is blocked on a harness bug in
  `m3b_r2_metrics.py:88` (`dedup_emitted` cannot sort `None`
  clause ids) plus the saas-01 segmentation gap (17 live
  clauses vs 35 in the manifest) — both outside this
  workstream (B and C respectively).
- `"due"` was NOT added as a payment word in
  `_attached_currencies`: no DEV example or R1 FP evidences a
  currency attached only via "due" (all DEV PT-04 pairs attach
  via fee/billed/invoiced sentences), so adding it would be
  speculative tuning without a failing dev example.

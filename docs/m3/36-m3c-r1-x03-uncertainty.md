# 36 — M3-C-R1: X-03 uncertainty behaviour (narrowed to the contested triangle)

**Date:** 2026-11-21. **Branch:** `work/m3c-r1`. **Status:** implemented, tested, DEV-evaluated (TEST untouched).

## Plain-English summary

The risk engine has a safeguard called X-03: when a clause's label is
contested — the classifier recorded a rival label that disagrees with
the primary label — the engine abstains instead of firing a finding
on that clause, and records the abstention. The version of X-03 that
shipped with M3-B treated *any* rival as a contest. That turns out
to be far too blunt: on the development corpora it suppressed **38
genuine findings**, including all seven missed findings on the
oldest corpus, and — worse — it *created* false positives by forcing
multi-clause rules to pair with the wrong partner clause. The rival
on a correctly labelled clause is usually a routine runner-up
(`notices`, `term`, `payment`, `delivery`, `ip`), not a real
disagreement.

This round narrows X-03 to the distinction that actually failed the
M3-C gate: the triangle **indemnity / confidentiality /
liability_cap**. Only a rival naming one of those three labels
triggers abstention. Measured on all three development corpora, the
narrowed check recovers all 38 genuine findings, keeps the one
genuine catch (a mislabelled liability-cap clause), and produces
zero X-03 abstentions on correctly labelled clauses. Nothing else
changed: same abstain mechanism, same recorded reason
(`A-01/X-03`), same outcome model, no rule rewritten, no severity
recalibrated, no probability score invented.

## 1. What X-03 is, and what shipped

The engine's exclusion conditions are specified in
`docs/m3/07-m3b-risk-design.md` §3.2. X-03 reads a clause's
`classification_confidence` and its persisted
`secondary_candidate` (migration 010, docs/m3/34) and abstains a
rule that would otherwise fire on that clause. The abstention is
recorded as a `RiskRuleOutcome` row (`rule_id`, `clause_id`,
`outcome='abstained'`, `abstention_reason='A-01/X-03'`), and the
gate mirror in `analysis.py` applies the same check before a
candidate is persisted. Exact text verification is a separate step
and never consults the label or the rival.

The shipped definition (M3-B, docs/m3/07 §3.2 as written before
this round) was:

> medium confidence AND a recorded `secondary_candidate` that is
> the primary type of a different risk rule that would also fire.

In code, `risk_rules.py` carried `_RIVAL_PRIMARY_TYPES` — the set
of every taxonomy label that is the primary type of some rule
family — and the gate mirror in `analysis.py` carried its own copy
of that mapping (`PRIMARY_TYPE_BY_CATEGORY`). With that definition,
a rival of `notices`, `term`, `payment`, `delivery`, or `ip`
abstains just as readily as a rival of `indemnity`.

Workstream A (docs/m3/32) had already projected the cost of the
shipped definition on the **v3** classifier: confidentiality
false-discovery would fall from 0.400 to 0.000, but only by losing
10 true positives and keeping indemnity recall at 0.250 — a passing
false-discovery number produced by suppressing findings, not by
fixing classification. The v4 classifier (docs/m3/35) fixed the
labelling itself, which changed the question: with correct labels,
what does the shipped X-03 still cost?

## 2. How the cost was measured (probe, DEV only, TEST untouched)

A probe (`~/workspace/r1e-scratch/probe_x03.py`, outputs
`probe_x03.out`, `probe_x03b.out`, `probe_x03c.out`) ran the real
in-memory pipeline — `parse_document` + `segment_document` with
classifier `m2c-rules-4` + `evaluate_rules` — over the three DEV
corpora (m3c, M3-B R2, M3-B R1), under three variants of the X-03
trigger, using the frozen-harness matching conventions
(category + clause-set equality, support counts from the manifest).
TEST was never evaluated. The probe's per-variant, per-corpus
numbers are the evidence for the decision below.

One probe bug was found and fixed in the probe only: the frozen
harness's `m3b_metrics.dedup_emitted` crashes sorting mixed
`None`/string clause sets (an unmapped span's `None` sorts against
a string id). The probe uses a local `_dedup` with a string-safe
sort and identical grouping semantics. The harness itself was not
changed for this; it is a pre-existing harness bug, recorded here
for the coordinator (the frozen gate test uses the same helper and
should be checked before the judged TEST run).

## 3. The evidence: blunt, triangle, rival-in-triangle

Three variants of the trigger, all keeping the medium-confidence
gate and the same abstain mechanism:

- **Variant A (blunt, shipped):** rival is the primary type of any
  other rule family.
- **Variant B (triangle):** primary AND rival are both in
  `{indemnity, confidentiality, liability_cap}`.
- **Variant C (rival-in-triangle, adopted):** rival names a
  triangle label, whatever the primary is.

End-to-end DEV results (TP / FP / FN, support 422 in total):

| Variant | m3c | R2 | R1 | Total TP / FP / FN | P / R / F1 | FDP |
|---|---|---|---|---|---|---|
| A blunt | 172 / 2 / 22 | 120 / 7 / 30 | 71 / 0 / 7 | 363 / 9 / 59 | 0.976 / 0.860 / 0.914 | 0.024 |
| B triangle | 182 / 1 / 12 | 141 / 11 / 9 | 78 / 0 / 0 | 401 / 12 / 21 | 0.971 / 0.950 / 0.960 | 0.029 |
| C rival-in-triangle | 182 / 1 / 12 | 141 / 10 / 9 | 78 / 0 / 0 | 401 / 11 / 21 | 0.973 / 0.950 / 0.962 | 0.027 |

Blunt X-03 abstained **180 times** on DEV (70 m3c + 76 R2 + 34
R1), every one of them on a **gold-correct** clause. It cost 38
true positives (401 → 363) and pushed overall recall from 0.950 to
0.860. The worst per-category damage: `termination_rights` recall
0.500 (m3c) and 0.308 (R2) under blunt — recovered to 1.000 in
both under C. The R1 corpus's 7 end-to-end false negatives under
blunt were **all** X-03 abstentions on gold-correct clauses
(confidentiality/notices, notices/termination ×2 annotations,
assignment/termination, renewal/notices ×2, termination/notices);
C recovers all 7, and R1 DEV end-to-end becomes 78/0/0 (perfect).

Variant C strictly dominates B (same 401 TP, one fewer FP — the
R2 `liability_cap` false positive discussed in §4) and dominates
blunt on every axis that matters: TP 363 → 401, FN 59 → 21,
overall F1 0.914 → 0.962. Its FDP (0.027) is marginally above
blunt's (0.024) and far below the 0.20 bar — the correct reading
is that blunt's slightly lower FDP was bought with 38 suppressed
genuine findings, which is exactly the blanket-abstention failure
the brief forbids presenting as a correction.

### 3.1 The rival census: rivals are almost never a contest

Across all matched DEV clauses under v4, the rival census is:

| Corpus | Rival-carrying clauses | Rival == gold (correct) | Rival != gold |
|---|---|---|---|
| m3c | 46 | 46 | 0 |
| R2 | 48 | 47 | 1 |
| R1 | 34 | 34 | 0 |
| **Total** | **128** | **127** | **1** |

127 of 128 rivals sit on correctly labelled clauses. The rival is
a routine runner-up: a confidentiality clause whose runner-up is
`notices`, an indemnity clause whose runner-up is `payment`, a
termination clause whose runner-up is `notices`. Under v4 there
are **zero** triangle pairs on DEV (no clause whose primary and
rival are both triangle labels) — the classifier now resolves the
indemnity/confidentiality distinction itself, and X-03 under
variant C fires only where the rival *names* a triangle label from
a non-triangle primary, i.e. where the classifier still sees the
contested distinction as a live runner-up.

### 3.2 The one genuine catch: `m3b-r2-service-01-c15`

The single rival-carrying clause whose primary label is wrong is
`m3b-r2-service-01-c15`: gold `liability_cap`, predicted
`payment`, rival `liability_cap`. It is the one case the blunt
check catches — and variant C also catches it, because its rival
names a triangle label. Variant B would miss it (its primary,
`payment`, is outside the triangle), which is why C was chosen
over B. Under C, all four payment_terms rules that would fire on
that clause abstain with `A-01/X-03` (the unit test pins this:
4 abstentions, no candidate citing the clause). The
`liability_cap` finding on that clause is genuinely unavailable
(the label is wrong); abstaining is the honest outcome, and the
clause's `liability_cap` gold annotation is counted as a false
negative, not hidden.

### 3.3 The blunt check also *creates* false positives

Blunt X-03 does not merely suppress findings. Excluding one
partner of a cross-clause rule makes the rule pair with a *wrong*
partner, producing 4 false positives that the triangle variants do
not produce:

- m3c `confidentiality_survival`: `{service-c36}` (paired with a
  wrong partner after the correct one was excluded);
- R2 `indemnity_scope`: `{supply-c14, c16}` and `{supply-c17,
  c14}`;
- R2 `liability_cap`: `{saas-c08, c24}`.

A safeguard that manufactures the very false positives it exists
to prevent is not a safeguard. Variant C removes all four.

### 3.4 Reconciling workstream C's recorded numbers

Workstream C (docs/m3/35) recorded m3c/R2 v4 harness numbers of
182/1/12 and 141/11/9, and R1 numbers of 71/0/7. The probe
reconciles both: the m3c/R2 numbers are reproduced **exactly** by
the triangle variant (X-03 fires 0 times there) and not by the
blunt variant (172/2/22, 120/7/30) — so those runs evaluated with
X-03 dormant, the rivals not yet persisted when they ran (C merged
D's migration 010 after those harness runs). The R1 numbers match
the blunt variant exactly — those runs evaluated with X-03 live.
Neither set was wrong; they measured different states of the same
check. The probe is the first run to hold the classifier, the
persisted rivals, and the X-03 definition constant across all
three corpora.

## 4. The decision: variant C

**Trigger:** a clause's `classification_confidence` is `medium`
AND its recorded `secondary_candidate` names one of
`{indemnity, confidentiality, liability_cap}`, AND the rival
differs from the clause's primary label.

**Behaviour:** unchanged from the shipped check — the rule that
would otherwise fire produces no candidate and records an
abstention (`outcome='abstained'`, `abstention_reason='A-01/X-03'`,
carrying the rule id and the clause id); the analysis gate mirror
applies the same check before persisting. A cross-clause rule whose
second clause is excluded by X-03 abstains under X-06, with the
abstention carried on the first clause's id (the pre-existing X-06
convention).

**What this deliberately does not do:**

- No rule rewritten, no category redefined, no severity
  recalibrated. LC-03 is untouched (its diagnostic stays a
  diagnostic, docs/m3/32 §5; the one R2 `liability_cap` false
  positive that C removes relative to B is the LC-02 single-fires
  pair `{service-c08, c24}` — a pairing choice, not an LC-03
  change).
- No broad confidence suppression: medium confidence without a
  triangle rival still reads; low confidence is still X-02's
  job, not X-03's.
- No probability score, no new statuses, no new columns. The
  existing `RiskRuleOutcome` row already stores (rule id, clause
  id, outcome, reason) — the persistence schema **can** honestly
  represent the chosen semantics, so no STOP was needed under the
  brief §6. A rival naming a non-triangle label is not "proven
  unambiguous" — it is a recorded runner-up that the check treats
  as non-contested; the distinction between "no rival recorded"
  (`NULL`) and "classification proven unambiguous" remains a
  limitation of the schema (docs/m3/34 §7), and is not claimed to
  be resolved here.
- Exact text verification stays separate: the verifier never
  consults the label or the rival, and `label_endorsed` is always
  `False` (verified in the integration test with a rivalled clause
  whose exact span is accepted).
- CoC-02 and `missing_provision` (dormant) are untouched.

**Code locations:**

- `backend/app/services/risk_rules.py`: `_RIVAL_PRIMARY_TYPES`
  replaced by `_X03_CONTESTED_RIVALS =
  frozenset({"indemnity", "confidentiality", "liability_cap"})`
  with an evidence comment citing this doc; the `_exclusion_reason`
  X-03 branch now tests `secondary_candidate in
  _X03_CONTESTED_RIVALS` (and `!= clause_type`); the
  `PRIMARY_TYPE_BY_CATEGORY` mapping is kept (it documents the
  design §1.1 primary-type mapping) with the "used by X-03" note
  removed.
- `backend/app/services/analysis.py`: identical mirror change;
  `PRIMARY_TYPE_BY_CATEGORY` removed from the import (otherwise
  unused — ruff F401); the gate docstring now states migration
  010 and the triangle definition, and no longer claims the rival
  "is not a stored column".
- `backend/app/services/segmentation.py`: the
  `SegmentedClause.secondary_candidate` docstring now says it is
  persisted since migration 010.
- `backend/app/services/segmentation_quality.py`: the
  `ClauseInput` docstring likewise; the flags note now covers
  `m2c-rules-3` **and** `m2c-rules-4` (U10 proven identical v3 vs
  v4).

**Documentation amendments:** the X-03 row in
`docs/m3/07-m3b-risk-design.md` §3.2 and the second bullet of §3.3
are amended with a dated M3-C-R1 note recording the narrowed
definition and the evidence. One pre-existing doc/code gap is
noted, not changed: §3.3 used to say the rival "is recorded on the
candidate for the reviewer" — candidates carry no rival field; the
rival is visible on the clause via `ClauseOut.secondary_candidate`
(docs/m3/34). The sentence was corrected to say so rather than
left claiming a field that does not exist.

## 5. Tests

New files (both under the X-03 uncertainty behaviour, no existing
test logic rewritten):

- `backend/tests/unit/test_x03_uncertainty.py` — 38 tests.
  Trigger table: all 12 ordered pairs of distinct triangle labels
  abstain; representative non-triangle rivals (`notices`, `term`,
  `payment`, `delivery`, `ip`, `warranties`, `governing_law`,
  `assignment`) read; `NULL` rival reads; rival == primary reads;
  high confidence + triangle rival reads; low confidence +
  triangle rival is X-02, not X-03; abstention records carry the
  rule id, clause id, and reason; X-06 with a triangle rival on
  the second clause abstains the pair on the first clause's id,
  and with a non-triangle rival the pair fires; LC-04 critical
  abstains `A-01/X-03` before the span check with no A-05
  abstention; the trigger reads the same under `m2c-rules-3` and
  `m2c-rules-4` (version-agnostic by design); DEV end-to-end pins
  (182,1,12), (141,10,9), (78,0,0).
- `backend/tests/integration/test_x03_uncertainty.py` — 2 tests,
  DB-backed through the real API: a persisted triangle rival
  (`indemnity` clause with `confidentiality` rival) produces no
  confidentiality finding and the X-03 outcome rows are recorded
  per rule with reason and clause id; a control clause with a
  `notices` rival fires CS-01 and CS-03. Verification accepts the
  exact span of a rivalled clause (label and verification are
  separate).

Updated (behaviour-change updates, justified by the evidenced
redefinition — the old expectations encoded the blunt trigger):

- The four harness abstention-scenario tests
  (`test_m3c_eval.py`, `test_m3b_r2_eval.py`,
  `test_m3b_r1_evaluation.py`, `test_m3c_r1_eval.py`): the LC-03
  second-clause rival `"payment"` → `"liability_cap"` with an
  updated comment. The payment_terms X-03 variant already used a
  `"liability_cap"` rival and passes unchanged.
- `test_risk_rules.py`: the
  `test_x03_medium_with_non_rival_secondary_fires` comment updated
  (its behaviour is unchanged under C: an indemnity rival still
  abstains, a warranties rival still fires).
- `test_m3c_r1_eval.py`: one pre-existing E501 long line fixed
  (the D6 "in due course" assertion message) and the file run
  through `ruff format` (the formatter found two pre-existing
  reflows in that file; the change is whitespace-only, 12
  insertions / 9 deletions in total for the file).

Verification (serial runs, DB up on 5433, 2026-11-21):

- New unit file: 38/38 pass. Unit files together
  (`test_x03_uncertainty.py` + `test_risk_rules.py`): 135/135
  pass.
- Four harness abstention-scenario tests: 4/4 pass.
- New integration file: 2/2 pass (JUnit XML).
- `ruff check` + `ruff format --check` clean over all touched
  files. `mypy` clean over the four changed service files.

The firing texts used in the new tests were verified in scratch
before the tests were written (LC-01 "The Supplier's liability
under this agreement is limited."; CS-01/03 on both confidentiality
sentences; PT-01 "The Customer shall pay USD 5,000 in fees within
30 days of invoice."; IS-01 "The Supplier shall indemnify the
Customer for any and all losses howsoever arising."; TR-01 "The
Customer may terminate this agreement on 30 days' written
notice."; the LC-04 triple: cap USD 100 + uncapped indemnity +
payment USD 5,000).

## 6. Residual limitations and follow-ups

- **Zero triangle pairs on DEV.** Under v4 the classifier resolves
  the triangle distinction on every DEV clause, so variant C
  abstains 4 times on DEV in total (all on `service-01-c15`). The
  safeguard is armed for the M3-C failure shape, but DEV cannot
  show it firing on a genuinely contested triangle pair. Whether
  the frozen TEST corpus contains such a pair is unknown until the
  judged run — and must stay unknown until then (TEST is not to be
  inspected to tune the check).
- **Version-agnostic by design.** The trigger reads the persisted
  rival and the stored confidence, not the classifier version. A
  v3 rival (which the v3 tie-break produced by taxonomy order)
  abstains exactly like a v4 rival. That is intentional — X-03
  protects the finding, not the classifier version — but it means
  the check cannot distinguish a v3-order rival from a v4
  substantive rival.
- **The R2 IS-02 pair `{supply-c14, c16}`** remains a false
  positive under C (it is also one under blunt). It is a rule-side
  pairing choice independent of X-03, out of this round's scope,
  and is recorded here rather than fixed.
- **High confidence + triangle rival reads.** The taxonomy
  (§5.3, contested ⇒ never-high) makes this combination
  unreachable from the classifier, so the check does not abstain
  on it. If a future classifier ever emits it, the check would
  need revisiting — the unit test pins the current behaviour
  explicitly.
- **The `m3b_metrics.dedup_emitted` mixed-type sort crash**
  (§2) is a pre-existing harness bug, fixed only in the probe.
  The frozen gate test should be checked before the judged TEST
  run, because it shares the helper.
- **Endpoint wiring (docs/m3/34 §7).** The viewer-quality
  `ClauseInput` path still recomputes the rival from text; it
  does not pass the persisted `secondary_candidate` through. That
  follow-up is unchanged by this round.

## 7. Files changed (workstream E)

| Path | Change |
|---|---|
| `backend/app/services/risk_rules.py` | `_X03_CONTESTED_RIVALS` triangle; X-03 branch; mapping note |
| `backend/app/services/analysis.py` | Gate mirror; import + docstring |
| `backend/app/services/segmentation.py` | `secondary_candidate` docstring (persisted since 010) |
| `backend/app/services/segmentation_quality.py` | `ClauseInput` docstring; flags note v3+v4 |
| `backend/tests/unit/test_x03_uncertainty.py` | New, 38 tests |
| `backend/tests/integration/test_x03_uncertainty.py` | New, 2 tests |
| `backend/tests/unit/test_risk_rules.py` | Comment update (behaviour unchanged) |
| `backend/tests/evaluation/test_m3c_eval.py` | LC-03 scenario rival `"payment"` → `"liability_cap"` |
| `backend/tests/evaluation/test_m3b_r2_eval.py` | Same |
| `backend/tests/evaluation/test_m3b_r1_evaluation.py` | Same |
| `backend/tests/evaluation/test_m3c_r1_eval.py` | Same + E501 fix + `ruff format` |
| `docs/m3/07-m3b-risk-design.md` | §3.2 X-03 row + §3.3 bullet, dated M3-C-R1 amendment |
| `docs/m3/36-m3c-r1-x03-uncertainty.md` | This document |

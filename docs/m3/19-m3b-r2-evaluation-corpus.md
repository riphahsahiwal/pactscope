# M3-B-R2 risk evaluation dataset `m3b-r2-eval-1`

**Status: FROZEN 2026-11-20.** The dataset is complete and frozen.
Nothing in it changes after this date except a genuine manifest error,
fixed with a dated note here *before* the coordinator's evaluation
runs — never after seeing evaluation scores. The `m3b-eval-1` and
`m3b-r1-eval-1` corpora are spent and are never used here: no import,
no fixture read, no clause copied from either (asserted by
`test_no_m2_or_m3b_corpora_used`).

**Plain summary.** Twelve synthetic Australian contracts (six for
development, six held out for final evaluation) carry 442
gold-labelled clauses, 316 gold risk annotations and 181 hard
negatives across the ten active risk categories. Every support target
the founder set is met: at least 10 positives and 10 hard negatives
per active category in TEST, at least 5 + 5 in DEV. Fifty-two
upstream-error cases are recorded in the manifest and verified on the
real segmenter. No rule code was run or imported to produce any gold
annotation. The dataset was authored against `m3b-rules-2`; the
harness evaluates whichever rule set is installed (see §12) and
records the evaluated version in its results.

## 1. Thresholds (frozen, unchanged from M3-B)

Written here and in the harness docstring (`test_m3b_r2_eval.py`)
**before** any gate run. The coordinator's TEST gate uses these bars;
DEV numbers in §9 are development material, not a gate.

| Bar | Value |
| --- | --- |
| Overall precision | ≥ 0.80 |
| Overall recall | ≥ 0.60 |
| Overall FDP (FP / (TP + FP)) | ≤ 0.20 |
| Per-category FDP (adequately supported categories) | ≤ 0.30 |
| Evidence-verification rejection | ≤ 0.05 |
| Incorrectly verified refs | 0 |
| Cross-tenant leakage | 0 |
| Stale-as-current | 0 |
| Abstention threshold | UNSET — abstentions + coverage reported per category |

Matching: same category + same clause-id SET; severity is NOT part of
matching. Abstention rate = abstentions ÷ all rule outcomes.
Effective coverage = distinct emitted keys ÷ (keys + abstentions).
Rejection fraction is over ALL attempted candidates. The TEST harness
tests are skipped unless `PACTSCOPE_RUN_M3B_R2_EVAL=1` is set; the
workstream that authored this corpus never set it and never ran them.

## 2. Voice (the seventh voice)

`m3b-r2-eval-1` is a SEVENTH authoring voice, separate from
`m2a-eval-1`, `m2b-eval-1`, `m2c-eval-1`, `m2d-eval-1`,
`m3b-eval-1` and `m3b-r1-eval-1`: fresh invented Australian parties
(`Pty Ltd`), AUD amounts, 2030 dates, Australian governing law
(NSW/VIC/QLD/SA; Sydney/Melbourne/Brisbane/Adelaide courts; foreign
forums London/Hong Kong/New York where a governing-law/dispute
mismatch is the point). Formal Australian legal English: operative
verb "will", defined terms in quotes ("Confidential Material"),
cross-references "clause 4.2" / "schedule 2", longer sentences with
"subject to" qualifications. Numbering is plain `1.`/`1.1` in most
contracts; two contracts use unnumbered ALL-CAPS descriptive headings
(D4 SaaS DEV, T5 franchise TEST). No clause, party, amount, or
sentence is copied from any previous corpus; the generator was
written from the rule design (`docs/m3/07` §2) and the taxonomy
(`docs/m2/02`), not from earlier fixtures.

## 3. Contract inventory

Six DEV + six TEST, two of each type (one DEV + one TEST per type).
Formats alternate PDF (numbered) and DOCX (numbered) except the two
unnumbered-heading contracts. Every page is headed as synthetic
fixture material per the existing convention; no real contracts.

| ID | Split | Type | Format | Clauses | Ann | HN | UE |
| --- | --- | --- | --- | --- | --- | --- | --- |
| m3b-r2-nda-01 | DEV | nda | pdf, numbered 1./1.1 | 29 | 23 | 12 | 6 |
| m3b-r2-service-01 | DEV | service | docx, numbered | 34 | 26 | 12 | 4 |
| m3b-r2-supply-01 | DEV | supply | pdf, numbered | 37 | 28 | 11 | 4 |
| m3b-r2-saas-01 | DEV | saas | docx, UNNUMBERED ALL-CAPS | 35 | 25 | 11 | 4 |
| m3b-r2-franchise-01 | DEV | franchise | pdf, numbered | 36 | 27 | 14 | 4 |
| m3b-r2-distribution-01 | DEV | distribution | docx, numbered | 33 | 21 | 13 | 2 |
| m3b-r2-nda-02 | TEST | nda | pdf, numbered | 37 | 28 | 16 | 4 |
| m3b-r2-service-02 | TEST | service | docx, numbered | 41 | 28 | 20 | 5 |
| m3b-r2-supply-02 | TEST | supply | pdf, numbered | 43 | 29 | 21 | 4 |
| m3b-r2-saas-02 | TEST | saas | docx, numbered | 40 | 26 | 19 | 5 |
| m3b-r2-franchise-02 | TEST | franchise | docx, UNNUMBERED ALL-CAPS | 40 | 28 | 17 | 8 |
| m3b-r2-distribution-02 | TEST | distribution | docx, numbered | 37 | 27 | 15 | 2 |
| **Total** | | | | **442** | **316** | **181** | **52** |

DEV: 204 clauses / 150 annotations / 73 hard negatives / 24
upstream errors. TEST: 238 clauses / 166 annotations / 108 hard
negatives / 28 upstream errors.

## 4. Support table (positives / hard negatives)

The generator's support report is the authority; the integrity test
(`test_m3b_r2_dataset.py`) re-asserts every cell. Targets: TEST ≥ 10
+ 10, DEV ≥ 5 + 5 per ACTIVE category. All targets met, in both
splits, spread across multiple contracts (no category's support comes
from a single contract).

| Category | DEV | TEST |
| --- | --- | --- |
| liability_cap | 24 / 6 | 25 / 10 |
| indemnity_scope | 15 / 7 | 15 / 10 |
| termination_rights | 13 / 10 | 12 / 12 |
| auto_renewal | 9 / 5 | 11 / 10 |
| payment_terms | 14 / 11 | 15 / 12 |
| confidentiality_survival | 16 / 6 | 18 / 10 |
| ip_ownership | 14 / 5 | 15 / 10 |
| governing_law | 5 / 5 | 13 / 10 |
| limitation_period | 28 / 12 | 30 / 13 |
| change_of_control | 12 / 6 | 12 / 11 |

`missing_provision` is DORMANT and has no positives or hard
negatives anywhere. The absence rule `m3b-governing_law-01` is
DORMANT and likewise has no annotations (§6).

## 5. Gold conventions and ambiguity cases

Gold follows the design's written triggers (`docs/m3/07` §2) and the
annotation discipline of `docs/m2/02` §3. Where the design is silent
the convention below is recorded, not asserted as law. One gold
annotation exists per (category, clause-id set) per contract; where
two rules fire on one fact they merge into a single annotation whose
severity is the max (e.g. TR-01 + TR-02 on one exit clause,
AR-01/02/03 on one renewal clause, IS-01 + IS-03 on one indemnity).

- **Clause numbers are plain `1.1` style**, never `"Clause 1.1"` as
  the `clause_number` field — the engine's cross-reference matching
  uses bare numbers, so a `"Clause 1.1"` value would silently never
  link (CS-01 survival listings, IS-02/LC-03 cross-ref links).
- **LC-03** fires once per cap clause against the FIRST uncapped
  indemnity; the cap body contains no "indemnity"/"indemnif" word
  and no cross-ref to the indemnity's number. **LC-04** evidence is
  `[cap, indemnity, first-payment-clause-with-amounts]` (3 spans);
  the cap amount is below that payment clause's FIRST amount, same
  currency. A cap with no amount abstains X-08 (LC-01). **LC-01**:
  no cap amount and no exclusion phrase. **LC-02**: cap amount +
  exclusion whose post-marker segment contains no recognised word.
- **IS-02** evidence is `[indemnity, LAST cap clause]`; the link is
  defeated by the word "liability" in the indemnity clause or a
  cross-ref to a cap clause number. **IS-01** broad phrases: "any
  and all losses", "all claims", "howsoever arising", "whether
  direct or indirect"; limiting = cap amount OR "third-party
  claim"/"intellectual property"/"personal injury"/"property
  damage" OR ("notice" AND ("control" or "defend")). **IS-03** has
  NO cap condition (design §5); a reciprocal indemnity naming the
  other party defeats it — D3/T3 use reciprocal indemnities (IS-03
  defeated on both), D5/T5 use a capped second indemnity with the
  same beneficiary (IS-03 fires).
- **TR-01** uses the exit-right holders: "either party"/"both
  parties" suppresses TR-01/TR-03; another termination clause
  naming a DIFFERENT holder suppresses TR-01, the same holder does
  not. Exit phrases include "may terminate", "may end", "right to
  terminate", "terminate this agreement", "end this agreement" —
  "bring this agreement to an end" does NOT count. **TR-02**: exit
  right + no notice-period pattern + no "immediate"/"with
  immediate effect". **TR-03**: exit + consequence phrase with
  exactly one party in the window. **TR-04**: breach/default/
  insolvency trigger + no cure pattern.
- **AR-01**: auto-renewal phrase + no opt-out. **AR-02**: opt-out
  days < 30. **AR-03**: opt-out present + no "in writing"/"written
  notice". D2/T2 use the term-first renewal shape (the renewal
  clause sits under a term heading, which the segmenter reads as
  `term` — see §7.1).
- **PT-04 fires ONCE per unordered pair** — the partner search only
  looks at LATER payment clauses, so at most two currency-bearing
  payment clauses per contract; T4 carries the AUD/USD pair as a
  single annotation. Conversion words in either span defeat it; at
  least one span must state an actual amount.
- **CS-01**: confidentiality clause with NO survival pattern + no
  survival clause listing its exact number; evidence `[conf, LAST
  survival clause]` if one exists. **CS-02**: survival duration =
  FIRST duration in the clause; fires when < 12 months. **CS-03**:
  no exceptions pattern. CS hard negatives sit on a clean
  confidentiality clause (≥ 3 years + exceptions) or the
  data-protection clause, never on the survival clause (CS-01 cites
  it).
- **IP-01**: ownership phrase ("belong to", "belongs to", "owned
  by", "vests in", "shall be owned by") + NO pre-existing pattern
  ("pre-existing", "background ip", "retains ownership", "keeps
  ownership"). "owns" alone is NOT an ownership phrase. **IP-02**:
  licence-grant phrase + NO scope pattern ("for the purpose of",
  "own business", "solely for", "for a period of", "for the term
  of"). **IP-03**: two ownership statements, different parties,
  SAME work head noun — T2/T3/T6 carry conflicting-ownership
  pairs.
- **GL-02**: governing-law phrase + NO forum pattern. **GL-03**:
  forum regex on the governing-law clause vs the FIRST
  dispute_resolution clause with a forum; requires a forum on the
  gov clause itself (no forum → abstain A-02). TEST GL positives
  come from two gov clauses per contract (GL-02 on a no-forum clause
  + GL-03 on a forum clause), mirroring the R1 pattern; late
  same-forum gov/dispute pairs supply the GL hard negatives.
- **LP-01**: ONE candidate per deadline verb key; takes the FIRST
  deadline-bearing clause and the first later clause with a
  different number and compatible form; period + effective pair
  (two "period" forms never pair; two "effective" forms never
  pair); hours = N/24 days, months = N×30; renewal opt-out
  deadlines excluded; "Within 5 business days" does NOT match.
  **LP-02**: termination notice period + FIRST notices clause with
  a deemed value (number + days/months + "after sending"/"after
  delivery"/"after posting"/"deemed received" — "45 days after it
  is posted" does NOT match, use "45 days after posting"); fires
  once per termination clause with a notice period. **LP-03**:
  notices clause with NO address/method.
- **CoC-01**: assignment with NO restriction AND NO
  change-of-control phrase. Restriction includes adjacent phrases,
  prohibition markers before "consent", and group-only assignment.
  **CoC-02** (approved provisional interpretation, kept): scans
  only `termination`-labelled clauses, so a force-majeure clause's
  "may end" does NOT block it; blocked if the assignment span has
  "may end"/"may terminate" with notice/days, OR if ANY termination
  clause contains "may end"/"may terminate"; evidence
  `[assignment, LAST termination clause]`. CoC-02 contracts phrase
  all termination exits as "has the right to terminate" / "will be
  entitled to end" (never "may end"/"may terminate"). **CoC-03**:
  "except"/"other than" + group/buyer/successor target + NO notice
  duty. CoC hard negatives all sit on `assignment` clauses.
- **Exclusions**: gold harness clauses are high-confidence with no
  rival, so X-02/X-03 do not apply at gold level; X-07 excludes a
  parent clause whose text contains `(a)`-style markers — no parent
  clause's own body text carries such markers.
- **Ambiguous `other` regions** (deliberate, one per split): D4
  `m3b-r2-saas-01-c31` and T6 `m3b-r2-distribution-02-c32` are
  good-faith clauses flagged `ambiguous=True` — no taxonomy label
  fits, low confidence. The integrity test asserts at least one per
  split.

## 6. Coverage gaps (dormant categories)

The no-governing-law contract is TEST `m3b-r2-distribution-02`:
it records the dormant absence as coverage gaps
`m3b-governing_law-01` + `m3b-missing_provision-01`, never as
annotations. (DEV reaches its GL support target because D6 carries
a governing-law clause.) `missing_provision` stays dormant
throughout: no missing-provision case is authored as a gold
positive anywhere, and no contract asserts a missing provision as a
finding. D-10 is deferred; taxonomy v0.2 is provisional; no legal
validation is claimed.

## 7. Upstream-error cases

### 7.1 Recorded in the manifest (verified, not invented)

52 upstream errors are recorded (24 DEV / 28 TEST), each a clause
whose recorded `segmented_label` really differs from its gold label
(the integrity test asserts this per case). They were found by
running the real segmenter over the fixtures during authoring and
recording only the rule-relevant ones — mismatched AND cited by ≥ 1
gold risk annotation, so the mislabel changes a rule outcome
end-to-end. Dominant patterns:

| Segmented as | Gold label | Count |
| --- | --- | --- |
| term | renewal (term-first renewal shape) | 15 |
| force_majeure | data_protection (shared "Events Beyond Control and Data" heading) | 11 |
| dispute_resolution | assignment (appended after dispute clauses) | 8 |
| non_solicitation | other (good-faith / miscellaneous) | 7 |
| warranties | assignment | 6 |
| delivery | notices | 6 |
| survival | entire_agreement | 6 |
| delivery | confidentiality | 5 |
| term | termination | 5 |
| dispute_resolution | governing_law | 4 |

Notably NO force-majeure→termination mislabels occurred (FM clauses
segment correctly as `force_majeure`), and NO delivery→payment
mislabels occurred (delivery clauses segment correctly as
`delivery`) — the corpus still covers both confusions with hard
negatives (FM clauses containing `terminate`/`notice`/`delay`/`end`;
delivery clauses carrying amounts/deadlines that are NOT payment).

### 7.2 Observed during the DEV end-to-end run (NOT in the manifest)

None. No end-to-end run happened in this workstream — the DEV e2e
level is blocked (see §9.2), so no further upstream mislabels were
surfaced. If the gate e2e run surfaces more, they are documented in
the gate report, not retro-fitted into this frozen manifest.

## 8. Failing shapes included (for the fix round)

The corpus deliberately includes the difficult cases the fix round
must survive, in both splits:

- **Force majeure**: FM clauses with `terminate`, `notice`, `delay`,
  `end` wording as hard negatives; termination vs force-majeure
  remedies (FM suspension vs termination exit rights on the same
  fact pattern).
- **Delivery/payment overlap**: delivery conditions carrying amounts
  and deadlines that are NOT payment (no PT rule may fire on them).
- **Renewal notices vs initial term vs duration**: the term-first
  renewal shape (D2/T2); renewal opt-out deadlines that must not
  pair as LP-01 deadlines; AR-01/02/03 merges on single clauses.
- **IP ownership**: newly created work (IP-01), pre-existing IP
  exclusions, licensing vs ownership transfer (IP-02), split
  ownership, conflicting obligations (IP-03 pairs, T2/T3/T6).
- **Dates and deadlines**: LP-01/LP-02/LP-03 shapes, including the
  "after posting" vs "after it is posted" distinction and the
  business-days non-match.
- **Cross-clause reasoning**: every multi-clause rule (LC-03, LC-04,
  IS-02, CS-01, GL-03, LP-01, LP-02, CoC-02, PT-04, IP-03) fires on
  clause pairs/triples spread across the contract, not adjacent
  boilerplate.
- **Missing/ambiguous/conflicting provisions**: the no-governing-law
  contract (T6, §6); the two ambiguous `other` regions (§5);
  conflicting-ownership pairs; reciprocal vs capped indemnities.
- **False positives from incorrect upstream classifications**: the
  52 recorded upstream errors (§7.1) — the e2e gap vs gold level is
  attributable per FP/FN by the harness.
- **Stale/invalid-reference scenarios**: the harness's scenario
  tests re-segment a DEV contract and forge an evidence quote
  (§9.3).
- **Abstentions and rule exclusions**: the natural A-02 payment
  clause (D6 c33, "payable in due course" — no amount, fee or
  timing pattern; all four PT rules abstain), cap-with-no-amount
  LC-01 shapes, no-forum GL A-02 shapes, and the X-01/X-02/X-03/
  X-06/X-09 exclusion scenarios (§9.3).


## 9. DEV baseline results (development material, not a gate)

DEV numbers are diagnostic. Thresholds (§1) apply to TEST at the
coordinator's gate, never to DEV.

### 9.1 DEV gold level

Run 2026-11-20 with classifier `m2c-rules-1` / rules `m3b-rules-3`
(the installed versions at the time; see §12 for why those, and §14
for the gate versions). Support 150. Raw candidates 174, distinct
emitted keys 154, abstentions 275, severity agreements 147 of 147
TPs, 0 severity disagreements, 20 double-fires (counted once per key
after dedup), 0 hard negatives emitted.

| Category | P | R | F1 | Support | FDP | Abst | Cover | HN-emit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| liability_cap | 0.857 | 1.000 | 0.923 | 24 | 0.143 | 0.364 | 0.636 | 0/6 |
| indemnity_scope | 1.000 | 1.000 | 1.000 | 15 | 0.000 | 0.208 | 0.750 | 0/7 |
| termination_rights | 1.000 | 1.000 | 1.000 | 13 | 0.000 | 0.647 | 0.228 | 0/10 |
| auto_renewal | 1.000 | 1.000 | 1.000 | 9 | 0.000 | 0.636 | 0.300 | 0/5 |
| payment_terms | 1.000 | 1.000 | 1.000 | 14 | 0.000 | 0.821 | 0.169 | 0/11 |
| confidentiality_survival | 1.000 | 1.000 | 1.000 | 16 | 0.000 | 0.556 | 0.444 | 0/6 |
| ip_ownership | 1.000 | 1.000 | 1.000 | 14 | 0.000 | 0.708 | 0.292 | 0/5 |
| governing_law | 1.000 | 1.000 | 1.000 | 5 | 0.000 | 0.583 | 0.417 | 0/5 |
| limitation_period | 0.964 | 0.964 | 0.964 | 28 | 0.036 | 0.370 | 0.622 | 0/12 |
| change_of_control | 0.833 | 0.833 | 0.833 | 12 | 0.167 | 0.778 | 0.222 | 0/6 |
| **OVERALL** | **0.955** | **0.980** | **0.967** | **150** | **0.045** | **0.612** | **0.359** | **0/73** |

TP 147, FP 7, FN 3. The 7 gold FPs and 3 gold FNs are recorded here
as gold-vs-rule reading differences for the fix round, not silently
fixed and not gold errors asserted either way:

- **LC-02 × 4** (D2 c15, D3 c15, D5 c14, D6 c13): the rule fires
  LC-02 on cap clauses where gold records no LC-02 annotation — the
  exclusion phrase's post-marker segment reads as recognised to the
  gold author and unrecognised to the rule. Same clause shape in
  four contracts; systematic, worth a rule-side or gold-side ruling.
- **CoC-01 × 2 + CoC-02 × 2 FN** (D4 c26, D6 c24): the rule fires
  CoC-01 on the assignment clause alone, while gold records CoC-02
  on `[assignment, LAST termination clause]` (D4 r24, D6 r20). The
  CoC-02 pair did not fire.
- **LP-02 × 1 FP + × 1 FN** (D4 [c07, c23] FP; D2 [c07, c25] FN
  r21): the rule's FIRST notices clause with a deemed value differs
  from gold's reading of which notices clause the termination
  notice period pairs with.

Abstention rates are high by design: the corpus deliberately carries
many abstention shapes (cap-with-no-amount, no-forum governing law,
the natural A-02 payment clause, renewal opt-out deadlines excluded
from LP-01), so abstentions dominate the rule-outcome denominator in
several categories. Coverage is reported, never gated.

### 9.2 DEV end-to-end level — RUN 2026-11-20 (baseline recorded by the coordinator)

The DEV e2e level ran after the two unblockers landed (the
`m2c-rules-2` registration in `risk_rules.KNOWN_CLASSIFIER_VERSIONS`
by workstream D, and the `None`-tolerance fix in `dedup_emitted` by
the harness fix-up agent). Test `test_m3b_r2_e2e_dev` PASSED (exit 0)
with classifier `m2c-rules-2` / rules `m3b-rules-3` (env vars
`PACTSCOPE_M3B_R2_CLASSIFIER_VERSION` /
`PACTSCOPE_M3B_R2_RULE_VERSION` required; defaults are still
`m2c-rules-1` / `m3b-rules-2`). Results JSON:
`.tmp/m3b-r2-eval-results.json` (`dev:end-to-end`). Support 150.

| category | P | R | F1 | support | FDP | TP | FP | FN |
|---|---|---|---|---|---|---|---|---|
| liability_cap | 0.762 | 0.667 | 0.711 | 24 | 0.238 | 16 | 5 | 8 |
| indemnity_scope | 0.818 | 0.600 | 0.692 | 15 | 0.182 | 9 | 2 | 6 |
| termination_rights | 1.000 | 0.923 | 0.960 | 13 | 0.000 | 12 | 0 | 1 |
| auto_renewal | 1.000 | 1.000 | 1.000 | 9 | 0.000 | 9 | 0 | 0 |
| payment_terms | 0.867 | 0.929 | 0.897 | 14 | 0.133 | 13 | 2 | 1 |
| confidentiality_survival | 0.778 | 0.875 | 0.824 | 16 | 0.222 | 14 | 4 | 2 |
| ip_ownership | 1.000 | 1.000 | 1.000 | 14 | 0.000 | 14 | 0 | 0 |
| governing_law | 1.000 | 1.000 | 1.000 | 5 | 0.000 | 5 | 0 | 0 |
| limitation_period | 0.963 | 0.929 | 0.945 | 28 | 0.037 | 26 | 1 | 2 |
| change_of_control | 0.833 | 0.833 | 0.833 | 12 | 0.167 | 10 | 2 | 2 |
| **OVERALL** | **0.889** | **0.853** | **0.871** | **150** | **0.111** | **128** | **16** | **22** |

Supporting figures: raw candidates 163, distinct emitted keys 144,
abstentions 276, rejected at gate 0/163, severity agreements 128/128
TPs (0 disagreements), hard-negative emission 0/73. Attribution: FP
10 upstream-error / 6 rule-error; FN 17 upstream-error / 5
rule-error. **5 of the 16 FPs carry a `None` clause id** — unmapped
live spans (upstream boundary misses), counted as FPs and attributed
upstream-error, exactly as intended; the `None`-tolerance fix
preserves them in the keys (never dropped, never reclassified).
DEV is diagnostic only; thresholds apply to TEST. No TEST metric has
been computed; no e2e run of any kind touched TEST.

### 9.3 Scenario tests (DEV)

- **Abstention scenarios: PASS.** X-01 (`other` invisible),
  X-02 (low confidence → `A-01/X-02`), X-03 (medium + rival →
  `A-01/X-03`), X-06 via LC-03 second-clause exclusion, X-09
  (failed page → `A-01/X-09`), and the natural A-02 case (D6 c33,
  clause 16.3 — all four PT rules abstain `A-02`, no PT candidate
  cites it). These run on `evaluate_rules` only, so they were
  verifiable with the registered classifier.
- **Corpus-exclusivity: PASS** (`test_no_m2_or_m3b_corpora_used` —
  only `m3b-r2-` fixtures + `manifest.json`; no m2a–m2d, m3b-eval-1
  or m3b-r1-eval-1 material).
- **Stale-after-resegmentation, forged-reference, cross-tenant,
  zero-incorrectly-verified-refs: BLOCKED** with the e2e level
  (§9.2 — they segment and analyse through the real pipeline).
  They run once the classifier registration lands, on DEV, before
  the gate.

## 10. Determinism evidence

Three consecutive regenerations produce byte-identical SHA-256s for
all 13 fixture files (12 contracts + `manifest.json`), verified
2026-11-20 via `diff` of the hash lists
(`.tmp/r2-freeze-hashes-run{1,2,3}.txt`, all identical). The
integrity test's own determinism test (two regenerations in place)
also passes. The determinism mechanism follows the M1/M2 generator
pattern: PDF creation dates and document IDs are pinned by
length-preserving replacement, DOCX zips are rewritten with fixed
entry timestamps.

Manifest SHA-256 at freeze:
`16d29d9fdc51d652b17495480abbdb7d6c85240ef3eb358a5567cdbfa47ee0b6`

Dataset hash at freeze:
`2bdf8bb0697a8162039802ca2c7b181d953addcdb6c2ac9d0319ece1c8e4364d`

Integrity test result at freeze:
`backend/.venv/bin/python -m pytest tests/evaluation/test_m3b_r2_dataset.py -q`
→ 2 passed. `ruff check` and `ruff format --check` pass on all four
owned Python files (the generator is lint-clean under the repo
config — 0 errors, where the R1 generator carries 35 E501s).
(Pytest must run with cwd `backend/`, as CI does; the shared
conftest resolves the `migrations` path relatively.)

## 11. Authoring corrections (2026-11-20, before freeze)

These were found and fixed during the pre-freeze gold audit, before
the dataset froze. None was made after seeing any evaluation score
on TEST (no TEST evaluation has run).

- **CS hard negatives moved.** First placed on the survival clause,
  which CS-01 itself cites — the generator's collision check
  failed. Moved to the data-protection clause per the R1 pattern
  ("Data-protection duty …, not a confidentiality duty"), 10
  contracts.
- **LC hard negatives moved.** First placed on the LC-04 fees
  clause (cited by LC-04) — collision. Moved to an uncited payment
  clause in 10 contracts. (One edit hit the wrong occurrence —
  removed the flag from T3's cap-b instead of T6's; caught and
  restored T3's flag, removed T6's.)
- **PT-04 duplicate removed (T4).** Two annotations `[10,11]` and
  `[11,10]` on the same pair — the generator rejects duplicates.
  Verified against the rule code and the R1 manifest: PT-04 fires
  ONCE per unordered pair (partner search only looks at LATER
  clauses). Removed the reversed duplicate.
- **T6 span flag removed.** T6's cap-b was flagged
  `span_page_break=True` but does not span a page break (DOCX
  pagination) — flag removed.
- **Support shortfalls fixed by inserting/appending clauses** (no
  target weakened). First full generation was short in DEV GL HNs
  (4/5) and CoC HNs (1/5); TEST GL positives (5/10) and HNs
  (1/10), LC HNs (6/10), IS (8/10), AR (6/10), CS (6/10), IP
  (7/10), CoC HNs (1/10). Fixed per contract: clean
  confidentiality clauses (3 years + exceptions, number "2.3")
  inserted after conf-b in T1/T3/T4/T6; clean renewal clauses
  (90-day written opt-out, number "3.4") inserted after ren-b in
  T2/T3/T4/T5; late governing-law/dispute pairs appended in T1–T5
  (R1 pattern: bare numbered clauses after warranties — a no-forum
  gov clause giving GL-02, plus a forum gov clause pairing with the
  FIRST dispute clause giving GL-03, plus uncited dispute clauses
  as GL hard negatives); a dispute-only clause appended to T6
  (keeps its no-governing-law coverage gap); clean
  group-only-with-notice assignment clauses appended (CoC hard
  negatives) to D2–D6 (×1) and T2–T6 (×2); LC hard negatives added
  on pay-c in T1–T4, IS hard negatives on cap-a in T2/T3, IP hard
  negatives on the warranties clause in T3/T4/T5, a GL hard
  negative on D5's dispute clause.
- **Editing incident (lesson).** A mistaken second `sed` invocation
  during the support fix deleted 4 intended hard negatives (T1 LC,
  T2 LC, T3 IS, T4 GL) — all four were identified from the
  surrounding text and restored; four wrongly-added payment_terms
  hard negatives (they duplicated PT annotations on the same
  clauses) were removed. T5's appended dispute clause duplicated
  the original dispute text verbatim (expected-text collision) —
  reworded to "may also be settled by arbitration in Adelaide".
- **D6 natural A-02 clause added.** The harness's abstention
  scenarios need a natural A-02 test (R1 pattern: D6 clause 3.3,
  "payable in due course"). Appended a payment clause to D6 after
  its appended assignment clause (clause 16.3, c33): "The
  Distributor will pay the Supplier in due course for any extra
  services the Supplier provides at the Distributor's request." —
  no fee/timing/currency pattern, so all four PT rules abstain
  A-02 — plus a PT hard negative on it. DEV totals became 204
  clauses and 11 PT hard negatives.
- **Generator line-length rewrap (semantics-preserving).** The
  generator carried 105 lines over the 100-char limit (mostly
  `_b.ue()` one-liners and long note strings). Rewrapped by splitting
  string literals at word boundaries (adjacent literals, identical
  values) — verified by the dataset hash returning to exactly its
  pre-rewrap value (`2bdf8bb0…`) after regeneration. The generator
  is now lint-clean under the repo config.

## 12. Manifest schema and harness

Top level: `dataset_version: "m3b-r2-eval-1"`, `generator_version:
"1.0"`, `taxonomy_version: "0.2"`, `rubric_version: "0.1"`,
`rule_set_version: "m3b-rules-2"` (the version the dataset was
AUTHORED against, for reference only — NOT necessarily the version
evaluated; see below), `schema_version: "0.2"`,
`dataset_status` (dev = development, test = untouched final
evaluation material), `splits` (contract ids per split),
`contracts` (keyed by contract id), `dataset_hash`.

Per contract: `id`, `filename`, `sha256`, `document_text_sha256`,
`split`, `contract_type`, `kind` (`pdf` / `docx`),
`numbering_scheme`, `size_bytes`, `page_count`, `clauses[]`,
`risk_annotations[]`, `hard_negatives[]`, `coverage_gaps[]`,
`upstream_errors[]`.

Per clause: `id`, `label`, `start_char`, `end_char`, `start_page`,
`end_page`, `expected_text`, `clause_number` (authored; null for the
two unnumbered-heading contracts), `heading` (section title for the
first clause in a section, null otherwise), `ambiguous` (bool),
`segmented_label` (the real segmenter label, recorded
observationally), `segmented_confidence`.

Per risk annotation: `id` (`{contract}-r{nn}`), `category`,
`clause_ids` (1–3 manifest clause ids; for cross-clause rules the
SET of clause ids), `severity` (one of critical / high / medium /
low / informational / unrated), `note` (why this category applies),
`rival` (the rival category considered, or null).

Per hard negative: `clause_id`, `category`, `note` (why gold says
no candidate, so the evaluator can classify false positives as
deliberate-hard-negative hits vs accidental).

Per coverage gap: `rule`, `note`.

Per upstream error: `clause_id`, `gold_label`, `segmented_label`
(the actual wrong label, observed on the real segmenter), `note`.

Harness: `test_m3b_r2_eval.py` runs the gold level (rules against
gold clause labels) and the end-to-end level (real `parse_document`
→ real `segment_version` → real `run_analysis`) for DEV ungated
and for TEST behind `PACTSCOPE_RUN_M3B_R2_EVAL=1`, plus the
stale-after-resegmentation, forged-reference, cross-tenant,
zero-incorrectly-verified-refs and abstention scenario tests, and
`test_no_m2_or_m3b_corpora_used`. Deterministic UUID namespace
`EVAL_NS = 5b3b0000-0000-4000-8000-0000000000f3` (differs from
M3-B's `...f1` and R1's `...f2`). Gold clause boundaries come from
the manifest's authored `clause_number` / `heading` directly, with
expected spans as character offsets into the version-level
concatenated text (the `join_pages()` convention).

**Version parameterization.** The harness selects the classifier
version and the rule-set version from the environment, never
hard-coded: `PACTSCOPE_M3B_R2_CLASSIFIER_VERSION` (default
`m2c-rules-1`) and `PACTSCOPE_M3B_R2_RULE_VERSION` (default
`m3b-rules-2`). Before any evaluation it fails loudly unless (a)
the requested rule version equals the installed
`risk_rules.RULE_SET_VERSION`, (b) the requested classifier version
is registered in `risk_rules.KNOWN_CLASSIFIER_VERSIONS`, and (c)
for any test that segments, the requested classifier version equals
the installed `segmentation.ACTIVE_CLASSIFIER_VERSION`. The
selected versions are printed in the run header and recorded in the
results JSON (`<repo>/.tmp/m3b-r2-eval-results.json`), so a result
is never read without knowing which code produced it. The
dataset-test (`test_m3b_r2_dataset.py`) and the metrics module
(`m3b_r2_metrics.py`, same definitions as the R1 module, reused
unchanged) import no rule code.

## 13. Limitations

- TEST is untouched final evaluation material. The coordinator runs
  the gate; this workstream never ran TEST and never set the gate
  variable. The only TEST contact in this workstream is the
  integrity test's load/parse smoke check: it extracts every
  fixture (including TEST) through the real M1 pipeline to verify
  spans reconstruct — that parses TEST fixtures but computes no
  TEST metrics and reads no TEST labels into any tuning decision.
- DEV end-to-end has NOT run yet (§9.2) — no e2e recall/precision,
  no upstream-vs-rule attribution, and no e2e scenario-test results
  exist for R2. The gold level is the only measured level so far.
- The gold-level reading differences in §9.1 (LC-02 × 4, CoC-01/02,
  LP-02) are unresolved: they are fix-round targets, not gold
  errors asserted either way. A ruling either way changes gold or
  rules, never silently.
- Abstention rates are high by design (§9.1) — the corpus is heavy
  with abstention shapes, so per-category abstention and coverage
  are diagnostic, never gated (the abstention threshold is UNSET).
- No legal validation of the taxonomy (provisional v0.2, D-10
  deferred). Gold follows the design's written triggers; where the
  design is silent, the convention is recorded in §5, not asserted
  as law.
- Synthetic data only. No real contracts, no real client data, no
  new dependencies (stdlib + pinned reportlab / python-docx for
  fixture generation, test-only).

## 14. TEST seal

DEV fixtures are the only ones workstreams C/D may use for
development. TEST fixtures live in the same directory
(`backend/tests/fixtures/m3b-r2-eval/`) but are sealed by structure,
not by location:

- The harness reads TEST only in the two TEST tests, both skipped
  unless `PACTSCOPE_RUN_M3B_R2_EVAL=1` is set. That variable was
  never set in this workstream, and no TEST test ran.
- No development run in this workstream computed TEST metrics, and
  no TEST label or TEST clause text was handed to any other
  workstream. The generator's support report (§4) counts TEST
  positives/hard negatives per category — counts only, no labels,
  no text — because the support targets must be verified before the
  freeze; the counts are the freeze evidence, not evaluation.
- The integrity test parses TEST fixtures (load/parse smoke check,
  §13) but asserts only internal consistency — it never compares
  rule output against TEST gold.
- If a harness bug is found after the gate run, any fix is re-run
  on DEV first and documented here before TEST is re-run, per the
  no-changes-after-TEST rule in the harness docstring.

## 15. Gate versions (to be filled at gate time)

The code the gate will run is versioned and frozen by the harness's
own preconditions (§12) — but the versions themselves are NOT
pre-filled here, because the new versions did not exist as
registered, runnable code when this corpus froze. Fill this table at
gate time from the installed modules; do not back-fill it from
expectation.

| Field | Value at freeze (2026-11-20) | At gate time |
| --- | --- | --- |
| Classifier version the gate will run | — (to be filled) | |
| Rule-set version the gate will run | — (to be filled) | |
| Classifier version expected | `m2c-rules-2` (installed in segmentation, NOT yet registered in `risk_rules`) | |
| Rule-set version expected | `m3b-rules-3` (installed) | |
| Rule-set version the dataset was authored against | `m3b-rules-2` (manifest `rule_set_version`) | — |

**Gate blocker, recorded plainly:** at freeze, the installed
segmenter emits `m2c-rules-2` but `risk_rules` only registers
`m2c-rules-1`, so NO version selection can run the end-to-end level
until `m2c-rules-2` is added to
`risk_rules.KNOWN_CLASSIFIER_VERSIONS` (one line, workstreams C/D
scope). The gold level runs with classifier `m2c-rules-1` + rules
`m3b-rules-3` in the meantime (§9.1). The gate must not proceed
until the DEV e2e baseline (§9.2) exists.

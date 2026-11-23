# M3-C-R1 evaluation corpus `m3c-r1-eval-1` (workstream B)

## Plain-English summary

This is a fresh set of 12 invented South African contracts — 6 for
development (DEV), 6 held back for the final test (TEST) — built to
measure whether the M3-C-R1 classifier fix really repairs the
indemnity/confidentiality confusion that failed M3-C. The M3-C
verdict was NOT COMPLETE: `confidentiality_survival` FDP 0.400
(12 of 12 false positives upstream, indemnity clauses labelled
confidentiality) and `indemnity_scope` recall 0.250 (4 of 16). This
corpus makes that defect the main thing under test: every contract
carries TWO indemnity clauses (a reciprocal pair) and THREE
confidentiality clauses, plus TWO extra clauses per contract with
deliberately misleading headings — an indemnity clause headed
"Confidentiality" and a confidentiality clause headed "Cover for
Loss" — so the classifier must read the operative body, not the
heading. The DEV half is fully measured below; the TEST half is
frozen and has never been evaluated by the corpus author.

## 1. Thresholds (frozen before the gate, never moved)

The risk thresholds are unchanged from M3-B: overall precision ≥
0.80, overall recall ≥ 0.60, overall FDP ≤ 0.20, per-category FDP ≤
0.30 for adequately supported categories (≥ 10 gold positives),
evidence-verification rejection ≤ 0.05, and three zero-invariants
(incorrectly verified refs = 0, cross-tenant leakage = 0,
stale-as-current = 0). FDP = FP / (TP + FP). The abstention
threshold is unset — abstentions and coverage are reported per
category, never gated.

The structural reliability gate is unchanged from M3-C and
prospective: for contracts with ≥ 5 gold risk annotations,
per-contract end-to-end recall is reported, and NO adequately
supported TEST contract may have zero end-to-end recall; for the
targeted unnumbered-PDF family, exact-boundary segmentation F1 ≥
0.90; the three zero-invariants remain zero.

**Asserted thresholds (the M3-C harness gap is NOT repeated).**
M3-C's `test_m3c_e2e_test` asserted only the structural gate while
the M3-B bars were judged by the coordinator. In this harness every
judged bar is asserted in code, in
`backend/tests/evaluation/test_m3c_r1_eval.py`:

| Judged bar | Asserted in |
|---|---|
| Overall precision ≥ 0.80, recall ≥ 0.60, FDP ≤ 0.20 | `test_m3c_r1_gold_test` and `test_m3c_r1_e2e_test`, via `_assert_gate_bars` |
| Per-category FDP ≤ 0.30 (every adequately supported category) | `test_m3c_r1_gold_test` and `test_m3c_r1_e2e_test`, via `_assert_gate_bars` |
| Evidence-verification rejection ≤ 0.05 | `test_m3c_r1_e2e_test`, via `_assert_gate_bars` (gold level attempts nothing at the gate, so the bar is vacuous there) |
| Targeted unnumbered-PDF segmentation F1 ≥ 0.90 | `test_m3c_r1_segmentation_test` |
| Supported TEST contracts with zero end-to-end recall = 0 | `test_m3c_r1_e2e_test` (per-contract loop) |
| Incorrectly verified refs = 0 | `test_m3c_r1_zero_incorrectly_verified_refs` (re-verifies every persisted DEV span through the M3-A verifier) |
| Cross-tenant leakage = 0 | `test_m3c_r1_cross_tenant_isolated` (404, no findings for the other tenant) |
| Stale-as-current = 0 | `test_m3c_r1_stale_after_resegmentation` (re-segmentation stales every finding, none exposed as current) |

There is NO judged bar without an assertion in this file: a green
suite never stands for a failed gate.

## 2. Jurisdiction and drafting voice (ninth voice)

South Africa. Previous voices were England & Wales, Pakistan,
Australia/NSW, Canada/Ontario, Singapore (M3-B), New Zealand (R1),
Australia again (R2), and Ireland (M3-C — whose doc notes a future
corpus should pick a jurisdiction with no prior use). South African
Ltd companies, ZAR amounts (USD as the second currency), 2032
dates, South African governing law, Johannesburg / Cape Town /
Durban / Pretoria / Bloemfontein forums. Plain South African
commercial English: the operative verb is "shall", defined terms
sit in quotes, cross-references read "Clause 4.2" / "Schedule 1".
No party name, amount, or distinctive phrasing is reused from any
earlier corpus — the generator's anti-copy guard fails generation
on any earlier-voice token (EUR, Ireland/Irish, Dublin, Cork,
Galway, Limerick, Waterford, Shannon, Claddagh, Liffey, Boyne,
Suir, Nore, Corrib, Avoca, Slaney, Barrow, Erne, Wicklow, Dundalk,
Athlone, Kilkenny, Tralee, Ennis, Sligo, Drogheda, Carlow,
Tullamore, SGD/Singapore/Pte. Ltd./Merlion/Raffles, NZD/New
Zealand/Aoraki/Canterbury/Auckland/Wellington/Christchurch/Tasman,
AUD/Pty Ltd/Wattle/Blue Gum/Ironbark/Mallee/Sydney/Melbourne/
Brisbane/Adelaide/New South Wales/Queensland, Pakistan/PKR/rupees/
Lahore/Karachi, Ontario/Toronto).

## 3. Contract inventory

12 contracts, 6 DEV / 6 TEST, split by contract (never by clause).
Two of each type — NDA, service, supply, SaaS, franchise,
distribution — one DEV and one TEST per type.

| Contract | Split | Kind | Type | Numbering | Typesetting | Pages | Clauses | Annotations | Hard negs | Upstream errs |
|---|---|---|---|---|---|---|---|---|---|---|
| m3c-r1-nda-01 | dev | pdf | nda | numbered-1.1 | generous | 5 | 47 | 34 | 22 | 3 |
| m3c-r1-service-01 | dev | docx | service | numbered-1.1 | generous | 1 | 47 | 34 | 22 | 3 |
| m3c-r1-supply-01 | dev | pdf | supply | numbered-1.1 | tight | 5 | 47 | 34 | 22 | 3 |
| m3c-r1-saas-01 | dev | pdf | saas | unnumbered-caps | generous | 5 | 47 | 34 | 20 | 4 |
| m3c-r1-franchise-01 | dev | pdf | franchise | unnumbered-caps | bold-small | 5 | 47 | 32 | 22 | 6 |
| m3c-r1-distribution-01 | dev | docx | distribution | numbered-1.1 | generous | 1 | 48 | 34 | 23 | 3 |
| m3c-r1-nda-02 | test | pdf | nda | unnumbered-caps | generous | 5 | 47 | 34 | 21 | 4 |
| m3c-r1-service-02 | test | docx | service | numbered-1.1 | generous | 1 | 47 | 34 | 22 | 3 |
| m3c-r1-supply-02 | test | pdf | supply | numbered-1.1 | tight | 5 | 47 | 34 | 22 | 3 |
| m3c-r1-saas-02 | test | docx | saas | numbered-1.1 | generous | 1 | 48 | 35 | 21 | 3 |
| m3c-r1-franchise-02 | test | pdf | franchise | unnumbered-caps | generous | 5 | 47 | 32 | 22 | 4 |
| m3c-r1-distribution-02 | test | pdf | distribution | numbered-1.1 | tight | 5 | 44 | 32 | 21 | 3 |

Totals: 563 clauses (DEV 283, TEST 280), 403 risk annotations
(DEV 202, TEST 201), 260 hard negatives (DEV 131, TEST 129), 42
recorded upstream errors (DEV 22, TEST 20).

The targeted family is the four unnumbered ALL-CAPS-heading PDFs:
DEV saas-01 + franchise-01, TEST nda-02 + franchise-02. The other
PDFs are numbered; the four DOCX contracts are numbered controls
for regression (flowing text, no invented pagination). Every PDF
contract has at least one clause spanning a page break (the force
majeure clause is forced across a break at its midpoint; natural
page-break splits occur elsewhere too). Multi-paragraph sections,
ordinary wrapped paragraphs, two-sentence clauses, wrapped lines,
and single-newline-separated transfer pairs are all present.

### 3.1 Typesetting — real layout signals (audit docs/m3/25 F8/F9)

Same three families as M3-C (the layout signal is unchanged; the
text is new):

- **generous**: body Helvetica 10 pt, line pitch 14.0 pt,
  paragraph gap 26.0 pt (12 pt extra), heading Helvetica-Bold 14 pt
  (bold + larger), heading-body gap 24.0 pt. Contracts: nda-01,
  saas-01, nda-02, franchise-02 (PDFs); service-01, distribution-01,
  service-02, saas-02 (DOCX — recorded but not rendered).
- **tight**: body Helvetica 11 pt, line pitch 15.0 pt, paragraph
  gap 21.0 pt (6 pt extra), heading Helvetica 14 pt (larger only,
  not bold), heading-body gap 20.0 pt. Contracts: supply-01,
  supply-02, distribution-02.
- **bold-small**: body Helvetica 10 pt, line pitch 14.0 pt,
  paragraph gap 22.0 pt (8 pt extra), heading Helvetica-Bold 12 pt
  (bold + slightly larger), heading-body gap 22.0 pt. Contract:
  franchise-01.

A paragraph break (new clause, new paragraph inside a clause, or a
section heading) is always a vertical gap clearly larger than the
within-paragraph line pitch; a wrapped line inside a paragraph is
exactly one line pitch. The targeted unnumbered ALL-CAPS family
carries these signals (generous / bold-small). Every PDF contract's
`typesetting` family and full `typesetting_params` are recorded in
the manifest, and the integrity test asserts every PDF has
paragraph gap > line pitch and heading larger than body or bold.

The M1 extractor consumes these signals
(`extraction._layout_paragraph_breaks`): it inserts a blank line
after a visual line whose following gap is at least
`max(1.4 * modal_pitch, modal_pitch + 4.0)` pt, where the modal
pitch is the most common between-line gap on that page (ties take
the smallest). Which gaps break, per family: generous breaks at
24.0 and 26.0 (threshold 19.6); bold-small breaks at 22.0
(threshold 19.6); tight breaks at paragraph gaps of 21.0 but NOT
at heading-body gaps of 20.0 (threshold 21.0). The generator's
`expected_text` replicates that rule exactly from the drawn gaps,
and its exact-once assertion fails loudly if the extractor ever
changes its threshold. See §11 for the phantom-boundary guard this
layout rule made necessary.

## 4. Support table (positives / hard negatives)

Founder §5 targets: TEST ≥ 10 + 10, DEV ≥ 5 + 5, per ACTIVE
category. All targets met; nothing was weakened to fit.

| Category | DEV pos / HN | TEST pos / HN |
|---|---|---|
| liability_cap | 29 / 12 | 29 / 12 |
| indemnity_scope | 24 / 18 | 24 / 18 |
| termination_rights | 18 / 12 | 18 / 12 |
| auto_renewal | 12 / 12 | 12 / 12 |
| payment_terms | 22 / 13 | 22 / 12 |
| confidentiality_survival | 18 / 18 | 18 / 18 |
| ip_ownership | 24 / 12 | 24 / 12 |
| governing_law | 13 / 11 | 12 / 10 |
| limitation_period | 24 / 12 | 24 / 12 |
| change_of_control | 18 / 11 | 18 / 11 |

TEST governing_law is the tightest (12 / 10). Indemnity_scope
support rose from 16 per split in M3-C to 24 per split here: every
contract now carries TWO indemnity clauses (a reciprocal pair),
each with IS-01 + IS-02 gold, so the targeted defect is
meaningfully assessable in both splits (24 indemnity_scope
annotations per split, over 12 indemnity-gold clauses per split).

## 5. Gold conventions (authored against `m3b-rules-3`)

One parameterized skeleton builds all 12 contracts (same section
order, same risk-bearing shapes; per-contract parties, amounts,
dates, forums, work nouns, variant flags), so trigger shapes recur
but every clause text is written fresh for its own contract. Section
order (numbered): 1 Definitions; 2 Confidentiality (2.1/2.2/2.3);
3 Term and Renewal (3.1 term, 3.2 ren-a, 3.3 ren-b, 3.4 ren-c);
4 Ending the Agreement (4.1 term-a, 4.2 term-b, 4.3 term-c);
5 Payment (5.1–5.5); 6 Liability (6.1 cap-a, 6.2 cap-b); 7 Cover for
Loss (7.1 ind-a, 7.2 ind-b reciprocal); 8 Intellectual Property
(8.1–8.4); 9 Law and Disputes (9.1 gov-a, 9.2 gov-b, 9.3 gov-c
variant, 9.4 dis-a, 9.5 dis-b, 9.6 dis-c variant); 10 Events Beyond
Control and Data (10.1 force majeure, 10.2 data protection);
11 Notices (11.1–11.3); 12 Assignment (12.1–12.5); 13 Survival and
General (13.1 survival, 13.2 entire); 14 Staff and Severability
(14.1 non-solicitation, 14.2 severability); 15 Warranties (15.1);
16 Delivery (16.1, 16.2 natural A-02 in distribution-01 only);
17 Cooperation (17.1 ambiguous good-faith, saas-01 + saas-02 only);
18 Confidentiality (misleading heading: an indemnity clause);
19 Cover for Loss (misleading heading: a confidentiality clause).

Each trigger was verified against `backend/app/services/risk_rules.py`
(the rule code, not the harness) before authoring; the DEV gold
level confirms the alignment exactly (202/202, §9). The conventions
are the M3-C conventions unless noted:

- **LC-01**: cap clause states no cap amount and no exclusion.
  **LC-02**: cap amount + exclusion naming a category the rule does
  not recognise ("tint of the sample packaging" — reworded from
  M3-C's "colour of the packaging"; the M3-C wording's "delivery
  vehicles" variant was rejected during authoring because the word
  "delivery" flipped cap-b to `delivery` in the classifier, see
  §11). **LC-03**: once per cap clause against the FIRST uncapped
  indemnity; the cap body carries no "indemnity" word and no
  cross-reference. **LC-04**: [cap-b, indemnity, first payment clause
  with amounts], cap below that payment clause's FIRST amount,
  same currency. High-cap contracts (franchise-01 DEV, franchise-02
  TEST: cap ZAR 1,300,000 / 1,350,000 vs fee ZAR 720,000 /
  810,000) carry no LC-04.
- **IS-01**: broad phrases ("any and all losses", "all claims",
  "howsoever arising") with no limiting pattern; limiting is a cap
  amount, or "third-party claim" / "intellectual property" /
  "personal injury" / "property damage", or ("notice" AND ("control"
  or "defend")). **IS-02**: evidence [indemnity, LAST cap clause];
  defeated by a "liability" word in the indemnity or a cross-reference
  to a cap number. **IS-03**: a reciprocal indemnity naming the other
  party defeats it — and in R1 EVERY contract carries a reciprocal
  indemnity (ind-b names the other party), so IS-03 is defeated
  everywhere and IS-01 stands alone on each indemnity. IS-01 + IS-03
  on one clause merge into one annotation (one annotation per
  category and clause set). Each indemnity therefore carries IS-01 +
  IS-02 (4 indemnity_scope annotations per contract).
- **TR-01** uses exit-right holders; "either party" names no holder
  (never suppresses); the same holder does not suppress. **TR-02**:
  exit + no notice-period + no "immediate". **TR-03**: exit +
  consequence phrase ("must pay" / "shall pay" / etc.) with exactly
  one party in the window. **TR-04**: breach/default/insolvency + no
  cure pattern. NO termination clause in any contract uses "may end"
  or "may terminate" — exits are phrased "shall have the right to
  terminate" / "shall be entitled to end" — because CoC-02 is blocked
  if ANY termination clause contains them. The force majeure
  clause's "may end" is safe: CoC-02 scans only termination-labelled
  clauses.
- **AR-01**: auto-renewal + no opt-out. **AR-02**: opt-out days < 30.
  **AR-03**: opt-out present + no "in writing" / "written notice".
  Term-first renewal shape in service-01 (DEV) and service-02 (TEST).
- **PT-01**: fee pattern + no timing pattern. **PT-02**: late + no
  consequence. **PT-03**: set-off/deduct + no limit ("up to" / "not
  exceed" / "provided that" / "only if" / "subject to" / "maximum").
  **PT-04**: once per unordered pair, partner search over LATER
  payment clauses only, needs positive evidence (same top-level
  section here) — at most two currency-bearing payment clauses per
  contract, and PT-04 cannot fire in unnumbered contracts (no clause
  numbers → no same-section evidence, no cross-reference).
- **CS-01**: confidentiality clause with no survival pattern + no
  survival clause listing it; evidence [conf, LAST survival clause];
  survival lists Clause 2.1 and 2.3 only (unnumbered: the survival
  clause lists no numbers, so CS-01 still fires on conf-2).
  **CS-02**: first duration < 12 months (6 months). **CS-03**: no
  exceptions pattern.
- **IP-01**: ownership phrase ("belong to" etc.) + no pre-existing
  pattern. **IP-02**: licence grant + no scope pattern ("for the
  purpose of" / "own business" / "solely for" / "for a period of" /
  "for the term of"). **IP-03**: two ownership statements, different
  parties, SAME work head noun + modifier.
- **GL-02**: governing-law phrase + no forum pattern. **GL-03**:
  gov-clause forum vs FIRST dispute clause forum (Johannesburg in
  every contract), must differ; requires a forum on the gov clause
  itself. Gov-c clean in nda-01, supply-01, distribution-01 (DEV) +
  supply-02 (TEST) — Johannesburg, so no GL-03 on gov-c; gov-c
  firing (second forum differs from Johannesburg) in saas-01 (DEV,
  Durban) + nda-02 (TEST, Bloemfontein) + saas-02 (TEST, Cape Town).
  Gov-b's forum is the contract's governing forum (Cape Town /
  Durban / Pretoria / Bloemfontein), always different from
  Johannesburg, so GL-03 fires on gov-b in every contract that has
  governing law.
- **LP-01**: label-agnostic; FIRST deadline-bearing clause per verb
  key + first later clause with a different number and compatible
  form (period + effective pair; two period forms never pair; two
  effective never pair); renewal opt-out deadlines excluded;
  "Within 5 business days" does NOT match; "notifies" does NOT match
  verb "notify" (verbs are notify / give notice / provide notice /
  report / claim / raise). **LP-02**: termination notice period +
  FIRST notices clause with a deemed value ("45 days after posting"
  etc.; "45 days after it is posted" does NOT match). **LP-03**:
  notices clause with no address/method ("email" / "post" / "hand
  delivery" / "address").
- **CoC-01**: assignment with no restriction AND no change-of-control
  phrase. **CoC-02**: CoC phrase ("change of control" / "ownership
  changes" / etc.) + no "may end" / "may terminate" in the assignment
  span or any termination clause; evidence [assignment, LAST
  termination clause] = [asg_b, term_c]. **CoC-03**: "except" /
  "other than" + group/buyer/successor target + no notice duty.
- **Exclusions**: gold clauses are high-confidence with no rival, so
  X-02/X-03 do not apply at gold level; X-07 excludes a parent clause
  whose text contains `(a)`-style markers — no parent clause body
  carries such markers.

Per-contract variants: reciprocal indemnity-b in ALL contracts
(new in R1 — M3-C had it in 4); dispute-c in service-01,
franchise-01, distribution-01 (DEV) + service-02, supply-02,
franchise-02, distribution-02 (TEST); assign-e in every contract
except saas-01 (DEV) and distribution-02 (TEST); ambiguous
good-faith clause in saas-01 (DEV) + saas-02 (TEST); term-first
renewal in service-01 (DEV) + service-02 (TEST); multipara delivery
in supply-01 (DEV) + supply-02 (TEST); DOCX tables in delivery for
docx contracts (service-01, distribution-01, service-02, saas-02);
natural A-02 payment clause ("shall pay … in due course", no
amount/fee/timing) appended in distribution-01 (DEV) only, with a
payment_terms hard negative on it; no-governing-law contract =
distribution-02 (TEST).

### 5.1 Misleading headings — the targeted defect (§18/§19)

Every contract carries TWO extra clauses with deliberately
misleading headings (taxonomy v0.2 §3.4: the body decides the
label, the heading is only a hint). Both are clean of every risk
trigger, so neither adds a gold annotation; each is a hard negative
for its own category instead.

- **§18, heading "Confidentiality", gold `indemnity`** (clause id
  `mis_ind`): "{RB} shall indemnify and hold harmless {RA} for any
  third-party claim arising from the disclosure of the Confidential
  Material. {RB} shall inform {RA} promptly of any such claim and
  shall let {RA} control the defence. The amount {RB} must pay
  under this clause is limited to ZAR 50,000." The heading plus the
  Confidential Material vocabulary beat the operative indemnity
  text: the classifier labels it `confidentiality` in all 12
  contracts (exact spans, medium confidence, rival `indemnity` in
  memory — §7). The cap amount and the third-party-claim limit
  defeat IS-01/IS-02; the reciprocal indemnity defeats IS-03.
- **§19, heading "Cover for Loss", gold `confidentiality`** (clause
  id `mis_conf`): "{RB} shall hold the Confidential Material in
  confidence for three years after this Agreement ends. This duty
  shall not cover information that is already public or information
  that must be disclosed because the law requires it." The heading
  ("Cover for Loss") carries no confidentiality keyword, but the
  body labels `confidentiality` correctly in all 12 contracts — the
  control case: same misleading-heading device, opposite outcome.
  The three-year period with stated exceptions defeats CS-01/02/03.

Genuine confidentiality clauses carry NO indemnity obligation, and
genuine indemnity clauses carry confidentiality vocabulary (the
Confidential Material) — the confusion runs in the body, not just
the headings.

## 6. Coverage gaps, natural abstention, ambiguous regions

The contract with no governing-law clause (distribution-02, TEST)
records the dormant absence rules as coverage gaps, never as
annotations: `m3b-governing_law-01` and `m3b-missing_provision-01`.
`missing_provision` is dormant (no playbook); no gold annotation in
the corpus uses it.

The natural A-02 example is distribution-01's "shall pay … in due
course" clause (`m3c-r1-distribution-01-c46` in the frozen
manifest): a payment clause with no amount, no fee pattern and no
timing pattern. All four payment_terms rules abstain A-02 on it and
no payment_terms candidate cites it. The harness asserts this as
authored, not as a flag flip — and finds the clause by its text
("in due course"), never by a hardcoded clause id, because the id
shifted with the R1 skeleton (it was `m3c-distribution-01-c45` in
M3-C).

Each split has one deliberately ambiguous `other` region: the
good-faith clause 17.1 in saas-01 (DEV, `m3c-r1-saas-01-c45`) and
saas-02 (TEST, `m3c-r1-saas-02-c46`) — "act together in support of
the aims of this Agreement and … treat one another fairly in all
their dealings under it" — no taxonomy label fits; one clause, low
confidence (docs/m2/02 §4.4). The wording was chosen during
authoring because the first draft ("work together to carry out the
purpose …") scored `delivery` (2 points, "carry out"); the final
wording scores 0 on every label and the segmenter returns `other`
(see §11).

## 7. Upstream errors (42 recorded, verified on the real segmenter)

Gold is right in every case; the classifier is wrong. The generator
asserts each recorded prediction matches the segmenter's actual
label, so a classifier/extractor change breaks generation loudly
instead of silently changing the corpus. Recorded against
`m2c-rules-2` (the preserved version the generator observes) with
the layout-aware extraction in force.

| Pattern | Count | Where |
|---|---|---|
| indemnity → confidentiality | 12 | ind_a, all 12 contracts |
| indemnity → confidentiality (misleading heading) | 12 | mis_ind (§18), all 12 contracts |
| other (severability) → non_solicitation | 8 | sev, the 8 numbered contracts |
| payment → other (low confidence) | 8 | pay_c + pay_d, the 4 unnumbered contracts |
| governing_law → dispute_resolution | 2 | gov_a + gov_b, franchise-01 only |

Mechanisms, as verified by probe:

- **Indemnity → confidentiality (12, ind_a).** The indemnity body
  mentions the Confidential Material and the heading "Cover for
  Loss" carries no indemnity keyword; the classifier's
  confidentiality score wins. Exact spans, medium confidence,
  rival `indemnity` in memory.
- **Misleading-heading indemnity → confidentiality (12, mis_ind).**
  The §18 clause IS an indemnity, headed "Confidentiality", and
  the classifier calls it confidentiality — exact spans, medium
  confidence, rival `indemnity` in memory. This is the targeted
  defect in its cleanest form: heading + Confidential Material
  vocabulary beat operative indemnity text.
- **Severability → non_solicitation (8, numbered only).** The
  severability clause inherits the "Staff and Severability"
  section heading, whose words carry the label. In the four
  unnumbered contracts the layout breaks split it into its own
  segment and it scores "other" correctly.
- **Payment → other (8, unnumbered only).** Once split from the
  PAYMENT heading, the set-off clause ("may deduct any amount …")
  and the second-currency clause ("shall charge USD …") carry too
  few payment keywords on their own and score "other" at low
  confidence. In numbered contracts the same texts label payment
  correctly.
- **Governing law → dispute_resolution (2, franchise-01 only).**
  In franchise-01, page 3 is a short page (the force-majeure clause
  forces a page break at its midpoint) where the paragraph gaps
  outnumber the line-pitch gaps, so the extractor's modal pitch
  flips to the paragraph gap (22.0 pt) and it inserts ZERO layout
  breaks on that page — the LAW AND DISPUTES section still merges
  into one segment labelled dispute_resolution. Saas-01 was in the
  M3-C merge set, but in this voice its page-3 layout keeps modal
  pitch 14.0, its gov clauses split, and they label governing_law
  correctly, so no error is recorded for saas-01. Nda-02's page 3
  likewise keeps modal pitch 14.0, and franchise-02 labels its gov
  clauses governing_law correctly, so no error is recorded for
  either. The franchise gov_c clause (clean, no forum) labels
  correctly in both franchise contracts.

Observed but NOT recorded in the upstream-error set (documented
here so the gap is explicit, not hidden):

- **Second indemnity → confidentiality (9 of 12, ind_b).** The
  reciprocal indemnity mislabels `confidentiality` in every
  contract except supply-01, supply-02 and distribution-02, where
  it labels `indemnity` correctly. The split is layout-dependent
  (heading attachment varies with page-2 line wraps); the set
  records only the consistent instances (ind_a, mis_ind), and the
  harness measures ind_b's behaviour in its confusion matrix
  regardless of the recording choice.
- **Franchise-01 section merges (boundaries, not labels).**
  Under `m2c-rules-2`, term_a + term_b merge (a page-break blank
  inside term_b's sentence defeats the clean-sentence guard) and
  ip_c + ip_d merge with the gov section (same page-3 modal flip
  as the gov error). Under `m2c-rules-3` the term merge is fixed
  by the page-boundary guard but the ip merge persists, and saas-01
  gains a nonsol + sev merge under v3 only (the page-boundary
  guard keeps two clauses that v2 splits). These are segmentation
  boundary errors visible in the per-contract exact F1 (§9), not
  label errors, so they are not upstream-error cases.
- **The pre-layout upstream set is gone.** The M3-C record (47
  cases before the M1 layout extraction landed) included term →
  renewal, data_protection → force_majeure and survival →
  entire_agreement merges in all four unnumbered contracts. Those
  merges are GONE once the layout breaks split the sections per
  paragraph — the fix working as designed on most of the targeted
  family. The 2 remaining governing-law cases are the residual
  shape: a short page defeats the modal-pitch estimate, and the
  section still merges. That residual is part of what the TEST gate
  measures, not something the corpus hides.

## 8. Failing shapes the corpus is designed to catch

- Unnumbered ALL-CAPS sections merging into one segment per section
  (R2 franchise-02: 16 segments vs 40 gold clauses, 0 of 28 issues
  found; M3-C nda-02's first probe: 22 segments vs 47 gold clauses
  — see §11 for the phantom-boundary cause). The layout breaks
  repair most of it; the page-3 modal-pitch flip (§7) preserves a
  live instance.
- Indemnity clauses mislabelled confidentiality — the targeted
  defect, now with three instances per contract (ind_a, ind_b,
  mis_ind): indemnity_scope recall end-to-end on DEV is 0.167 (§9),
  worse than M3-C's 0.250 because the reciprocal indemnity
  mislabels too.
- Misleading headings: a confidentiality-headed indemnity and a
  loss-headed confidentiality clause in every contract, so a
  heading-only classifier fails in both directions.
- Severability inheriting a section heading's label.
- Short payment clauses scoring "other" once split from their
  heading.
- Liability-cap recall loss end-to-end (DEV 0.414): cap/indemnity
  pairs depend on correct segmentation of both clauses, and on the
  indemnity being labelled `indemnity` at all.
- Cross-page clauses: the force majeure clause spans a page break
  in every PDF contract; several other clauses split naturally at
  page boundaries.

## 9. DEV baselines (diagnostic only — DEV, `m2c-rules-3` / `m3b-rules-3`)

All numbers below are DEV-only sanity runs with the EXISTING
classifier (`m2c-rules-3`) and rules (`m3b-rules-3`), after the
workstream-D merge (migration 010, `secondary_candidate`
persisted). They are diagnostic, not gate results: TEST has never
been evaluated by the corpus author. Full-file run of
`test_m3c_r1_eval.py`: 14 tests, 11 passed, 3 TEST-gated skipped
without the env var, 0 failures.

### 9.1 Gold level (DEV) — rules on gold clauses

P = R = F1 = 1.000 overall and per category (TP 202, FP 0, FN 0,
support 202); severity agreements 202/202; hard negatives emitted
0/131; raw candidates 226; abstentions 437 (reported per category
by the harness). Gold level confirms the gold annotations are
exactly consistent with the `m3b-rules-3` rule definitions — the
same alignment M3-C recorded at 1.000.

### 9.2 Segmentation level (DEV)

Exact-boundary P = 0.986, R = 0.961, F1 = 0.973 (TP 272 of 283
expected, 276 predicted, 0 invalid). Matched-only classification
accuracy 0.912, macro-F1 0.893 (matched 272, correct 248).
Abstentions 5 (1.8%). Completeness 0.876 (248/283). Targeted
family P = 0.954, R = 0.883, F1 = 0.917 (TP 83 of 94, 87
predicted) — above the 0.90 structural bar on DEV. Per-contract
exact F1: distribution-01 1.000, nda-01 1.000, service-01 1.000,
supply-01 1.000, saas-01 0.968, franchise-01 0.864 (P 0.927,
R 0.809, TP 38/47).

Rival labels on matched pairs (in-memory segmenter output):
available 64/272, correct 16. Indemnity → confidentiality confusion
16; confidentiality → indemnity 0 — the confusion runs one way,
exactly the M3-C defect shape.

### 9.3 End-to-end (DEV) — the numbers the fix must move

Overall P = 0.949, R = 0.738, F1 = 0.830, FDP = 0.051 (TP 149,
FP 8, FN 53, support 202); evidence-verification rejection 0.0
(0 of 174 attempted); severity agreements 149; abstentions 466
(reported per category by the harness). Attribution: FP 1 upstream
/ 7 rule; FN 43 upstream / 10 rule. Per-contract end-to-end recall:
nda-01 0.824, service-01 0.676, supply-01 0.824, saas-01 0.735,
franchise-01 0.625, distribution-01 0.735 (none zero).

Per-category end-to-end (P / R / FDP / support):

| Category | P | R | FDP | Support |
|---|---|---|---|---|
| liability_cap | 0.667 | 0.414 | 0.333 | 29 |
| indemnity_scope | 1.000 | 0.167 | 0.000 | 24 |
| termination_rights | 1.000 | 0.500 | 0.000 | 18 |
| auto_renewal | 1.000 | 1.000 | 0.000 | 12 |
| payment_terms | 1.000 | 0.909 | 0.000 | 22 |
| confidentiality_survival | 1.000 | 1.000 | 0.000 | 18 |
| ip_ownership | 0.957 | 0.917 | 0.043 | 24 |
| governing_law | 1.000 | 0.846 | 0.000 | 13 |
| limitation_period | 1.000 | 1.000 | 0.000 | 24 |
| change_of_control | 0.944 | 0.944 | 0.056 | 18 |

Reading the DEV numbers (diagnostic only):

- **Indemnity_scope recall 0.167 (4/24)** — worse than M3-C's
  0.250, by design: the reciprocal indemnity mislabels too, so
  both indemnities now miss in most contracts (20 upstream FNs).
  Confidentiality_survival FDP is 0.000 on DEV (M3-C 0.400) for
  the same reason — the mislabelled indemnities emit no CS
  candidates at all. The two numbers move together: fixing the
  indemnity label should raise indemnity_scope recall AND raise
  confidentiality_survival FDP back toward the failure the corpus
  is built to catch. A fix that merely suppresses CS candidates
  would look good on FDP and terrible on recall; the corpus
  measures both.
- **Liability_cap FDP 0.333 on DEV exceeds the 0.30 bar
  (diagnostic only, not gated).** Six of the 8 FPs are LC-03/LC-04
  firing on the second (reciprocal) indemnity, whose label is
  correct in those contracts — a rule-vs-gold convention gap, not
  a segmentation error: gold records LC-03 once per cap, against
  the FIRST uncapped indemnity only, while the rule fires against
  any uncapped indemnity. The remaining FPs are 1 change_of_control
  (CoC-02, rule-error) and 1 ip_ownership (IP-03 on a merged
  franchise-01 segment, upstream-error).
- **Termination_rights recall 0.500 (9 rule-error FNs)** — the
  segmented labels were correct but the rule did not fire. The
  mechanism is X-03 abstention, verified clause by clause: all 9
  rule-error FN clauses (term_a in every DEV contract) carry a
  termination_rights X-03 abstention — a correctly labelled
  termination clause with medium confidence and a rival present
  abstains instead of emitting. The X-03 abstentions fire because
  workstream D's migration 010 persists `secondary_candidate` —
  this run reflects the integrated tree. The other rule-error FN
  is change_of_control (1).
- **Abstentions.** 466 in total. A-02 dominates — the rule's
  patterns simply do not match the segmented text: payment_terms
  88, confidentiality_survival 54, change_of_control 48,
  ip_ownership 46, auto_renewal 30, liability_cap 28,
  termination_rights 17, limitation_period 17, governing_law 17,
  indemnity_scope 1. A-01/X-03 (rival label present, medium
  confidence) is large: confidentiality_survival 48,
  termination_rights 36, change_of_control 21, auto_renewal 12,
  limitation_period 1 — 118 in total. Liability_cap A-01/X-08: 2.
  The reason breakdown is an in-memory tally over the segmented
  DEV clauses (segmenter + `evaluate_rules`, no DB); its totals
  match the harness JSON per-category abstentions exactly (466),
  so the breakdown is cross-checked against the persisted run.
  A DB read of the same run was NOT used: the shared test DB was
  being concurrently truncated by another workstream, and a DB
  query mid-race returned a partial state (238 rows).
- **Zero-invariants (DEV).** 229 persisted evidence spans
  re-verified through the M3-A verifier, all OK (0 incorrectly
  verified refs); cross-tenant isolation holds (404, no leakage);
  re-segmentation stales old findings with none exposed as
  current.

### 9.4 What the TEST gate must show

The fix (workstream C, `m2c-rules-4`) must lift TEST
indemnity_scope recall and liability_cap recall without pushing
confidentiality_survival FDP above 0.30 or overall FDP above
0.20 — and the gate asserts all of those bars (§1), so a green
suite cannot hide a failure on any of them.

## 10. Determinism

Regenerating 3× consecutively produces byte-identical fixtures
(identical dataset hash each time; the determinism test regenerates
2× in place and asserts identical hashes). Dataset hash
`fc800e58707a478fa9220a46ddffa6e78903101361acb8625c125b7e62ed405a`.
No encrypted fixtures: the `encrypted.pdf`-style OS randomness is
avoided entirely in this corpus.

## 11. Authoring corrections (what changed while building, and why)

- **The nda-02 section-merge bug (phantom boundaries).** The first
  probe segmented `m3c-r1-nda-02.pdf` into only 22 segments under
  both `m2c-rules-2` and `m2c-rules-3`, while `m3c-nda-02.pdf`
  splits into 44. Root cause: a wrapped line starting with a
  4-digit year + period + uppercase sentence ("2032. The Disclosing
  Party shall pay ZAR 25,000…") was read by `_detect_boundary` as
  a NUMBERED clause boundary, flipping the whole document to
  `has_numbered=True`, so `_expand_paragraph_regions` required
  `_is_different_provision` and sections merged. (The segmenter's
  own date-fragment guard covers only day-first wraps like
  "31 July 2032.") A first fix (delivery reorder) created a SECOND
  phantom: "1. Delivery shall be completed by 31 July 2032." from
  a "Schedule 1." wrap. Final fix: the delivery sentence was
  restructured to "{deliv} shall deliver {what} to {recip} at
  {where} by {when}, and delivery shall be completed on that date."
  (year followed by lowercase "and"), and the term clause was
  joined with "and" ("shall begin on 1 April 2032 and shall run
  for 2 years. It shall come to an end on 31 March 2034…").
- **Phantom-boundary guard (general).** The generator now fails
  generation loudly on any extracted line matching
  `^\d+(?:\.\d+)*[.)]?\s+[A-Z]` that is not a genuine
  paragraph-first line (first line of an entry, after a blank line,
  or right after a section-heading line); day-first date wraps
  ("1 April 2032 …") are exempt via a `_DATE_WORD` regex (the
  segmenter's own date-fragment rule already ignores them). The
  first version of the guard false-positived on genuine "2.1 …"
  clause lines (heading and body are separated by a single `\n`
  in expected_text); fixed with the heading-line rule. The guard
  is an authoring correction in the generator, never a segmenter
  change — the corpus was built around the segmenter's real
  behaviour, not the other way round.
- **Wording fixes from probe observations (authoring corrections,
  never segmenter changes):** cap_b exclusion "shade of the
  delivery vehicles" → "tint of the sample packaging" (the word
  "delivery" flipped cap_b to `delivery`); the entire-agreement
  clause restored the phrase "entire agreement" (was "records the
  whole agreement", labelled `survival`); ren_a "first term" →
  "initial period" (was tipping renewal → term); conf3 "in
  confidence" → "treat … as confidential" (was scoring `other`
  low); the good-faith clause reworded to "The parties shall act
  together in support of the aims of this Agreement and shall
  treat one another fairly in all their dealings under it."
  (verified score 0 → `other`; the old "carry out" wording scored
  `delivery` 2).
- **Effect.** After the fixes nda-02 segments into 47 segments
  under both v2 and v3 (was 22/23), 5 mismatched clauses. Total
  probe mismatches fell from 92/93 to 58 (v2) / 59 (v3). The
  upstream-error predictions were finalised from the corrected
  probes (the generator asserts each strictly — a temporary probe
  patch that printed `PROBE-UE-NOERROR` / `PROBE-UE-WRONG` and
  continued was REVERTED to raising `SystemExit`).
- **Pay-ue layout sensitivity.** The first probe had nda-02 and
  franchise-02's pay_c/pay_d labelling payment, but the term/delivery
  rewordings shifted page-2 layout — in the frozen text all four
  unnumbered contracts split pay_c/pay_d from the heading and the
  generator asserts payment → other (low) for all 8. The upstream
  set is layout-sensitive by construction; the generator asserts
  the frozen layout's actual behaviour, so any layout change
  breaks generation loudly.
- **Workstream-D merge (coordinator-ordered, 2026-11-21).**
  Migration 010 (`clauses.secondary_candidate`) and the head pin
  009→010 landed on `work/m3c-r1` after this branch was cut; the
  coordinator ordered the merge (`git merge work/m3c-r1`, local
  branch — `origin` carries no `work/m3c-r1`). The merge is
  exactly D's content (migration 010, `clause_service.py`,
  `tables.py`, schemas, D's tests, docs 32/34) — none of this
  workstream's exclusive files. It changes the DEV sanity numbers
  (X-03 abstentions now fire; rival labels persist) and the
  harness's rival reporting; it does not change the corpus, the
  gold, or the independence requirement.

## 12. Manifest schema and harness

Manifest (`backend/tests/fixtures/m3c-r1-eval/manifest.json`):
`dataset_version` (`m3c-r1-eval-1`), `dataset_hash`, per-contract
`id` / `split` / `kind` / `type` / `numbering` / `typesetting` /
`typesetting_params` / `file` / `sha256`, `clauses` (id, label,
`secondary_candidate`, `segmented_label`, `segmented_confidence`,
`ambiguous`, `heading`, `clause_number`, `start_char`/`end_char`,
`start_page`/`end_page`, `expected_text`), `risk_annotations` (id,
category, severity, clause_ids, evidence summary, note),
`hard_negatives` (category, clause_id, reason),
`upstream_errors` (pattern, clause_id, observed label, mechanism),
`coverage_gaps`, `support` (per-category positives / hard
negatives per split). The generator writes the manifest from the
same in-memory build as the PDFs/DOCX, so the manifest cannot
drift from the fixtures.

Harness (`backend/tests/evaluation/test_m3c_r1_eval.py`, 14 test
functions, all renamed `test_m3c_*` → `test_m3c_r1_*`):

- Env vars: `PACTSCOPE_RUN_M3C_R1_EVAL=1` (gate),
  `PACTSCOPE_M3C_R1_CLASSIFIER_VERSION` (default `m2c-rules-3`;
  the gate runs the FINAL version `m2c-rules-4` via env once
  workstream C lands it), `PACTSCOPE_M3C_R1_RULE_VERSION`
  (default `m3b-rules-3`).
- Evaluation namespace `5b3b0000-0000-4000-8000-0000000000f5`
  (differs from m3b f1, R1 f2, R2 f3, m3c f4).

> **Amendment 2026-11-23 (F-19 Workstream C, C-13):** this section and
> §14 previously said the harness has "13 test functions". The gate
> file has **14** `def test_` functions (verified by direct count;
> §9 already said "14 tests, 11 passed, 3 TEST-gated skipped"). Both
> occurrences were corrected to 14; the prior wording is preserved
> here and in `docs/MEMORY.md` §10.
- Gate assertions: `_assert_gate_bars` (overall P ≥ 0.80, R ≥
  0.60, FDP ≤ 0.20, per-category FDP ≤ 0.30 for every category
  with ≥ 10 gold positives, evidence-verification rejection ≤
  0.05) applied in `test_m3c_r1_gold_test` and
  `test_m3c_r1_e2e_test`; targeted-family F1 ≥ 0.90 in
  `test_m3c_r1_segmentation_test`; zero-recall structural gate in
  `test_m3c_r1_e2e_test`; the three zero invariants in their own
  scenario tests in the same file. No judged bar lacks an
  assertion (§1).
- Rival-label reporting: `_versioned_segmenter` carries
  `secondary_candidate` from the in-memory output; the
  segmentation level reports rival availability/correctness over
  matched pairs + the indemnity↔confidentiality confusion cells
  (printed + stored in the results JSON); `_run_e2e_contract`
  reads persisted `clauses.secondary_candidate` (guarded by
  `"secondary_candidate" in type(clause).__table__.c`), records
  `rival_persisted` / `rival_available` / `rival_correct`,
  aggregated in `_evaluate_e2e_split` as `rival_labels`
  ("not persisted" when the column is absent; the gate never fails
  merely for the absent migration). The A-02 natural example is
  found dynamically by text ("in due course" in
  `m3c-r1-distribution-01` — clause `m3c-r1-distribution-01-c46`,
  never hardcoded).
- `test_no_m2_or_m3b_corpora_used` asserts `m3c-r1-eval-1`,
  fixtures start with `m3c-r1-`, and the spent `m3c-eval-1` is
  excluded; the integrity test asserts the ue counts (22 DEV /
  20 TEST), the distribution-02 id, and the typesetting record;
  the determinism test regenerates 2× in place and asserts
  identical hashes.
- Results JSON: `.tmp/m3c-r1-eval-results.json` (keys
  `dev:gold`, `dev:end-to-end`, `dev:segmentation`, and the TEST
  keys once the gate runs).

## 13. Limitations

- Taxonomy v0.2 is PROVISIONAL (D-10 open). Labels follow the
  taxonomy as written; any D-10 revision after the freeze would
  need a new corpus version, not a silent relabelling.
- PT-04 cannot fire in unnumbered contracts (no clause numbers →
  no same-section evidence, no cross-reference). That is a
  rule-design limitation the corpus exposes, not a corpus gap.
- TEST governing_law is the tightest support in the corpus
  (12 positives / 10 hard negatives).
- The tight typesetting family's heading-body gap (20.0 pt) sits
  below the extractor's break threshold (21.0 pt) — headings in
  tight contracts do not produce a layout break by themselves.
- The page-3 modal-pitch flip is extractor-dependent: it fires
  when a short page's paragraph gaps outnumber its line-pitch
  gaps. A different extractor threshold would change which
  contracts exhibit it.
- Synthetic data only: invented parties, amounts, dates and
  forums. No real contract text is used, and no real-world
  drafting defect is claimed beyond what the rules measure.
- The upstream-error set records the consistent instances
  (ind_a, mis_ind, sev, pay_c/pay_d, gov_a/gov_b in franchise-01);
  the inconsistent ind_b behaviour (9/12) is documented in §7
  but not recorded as an error case.

## 14. Freeze record (frozen BEFORE any TEST evaluation)

- **Frozen:** 2026-11-21 12:02 PKT, by the corpus author (workstream
  B), before any TEST evaluation. The author has never evaluated
  TEST: the TEST-gated tests were skipped in every development run
  (3 skipped, 0 run), and the TEST labels were used only to build
  the fixtures and the support table — never to choose or tune
  rules.
- **Code head:** `c779c92` (work/m3c-r1-b, after the
  coordinator-ordered merge of work/m3c-r1: D's migration 010 +
  head pin 009→010) plus the uncommitted workstream-B files
  (generator, fixtures + manifest, harness, this doc). Nothing
  else on the branch is uncommitted.
- **Dataset hash:** `fc800e58707a478fa9220a46ddffa6e78903101361acb8625c125b7e62ed405a`
  (3× regeneration, byte-identical).
- **Manifest SHA-256:**
  `4033f0bc66f91f62df438d2854402aa614ef88ae0a8bf49f611d48128b0110e3`.
- **DEV/TEST assignments:** §3 table (6/6, split by contract, one
  DEV + one TEST per type).
- **Expected boundaries / labels / annotations / evidence sets:**
  the manifest (per-clause `expected_text`, `start_char` /
  `end_char`, `start_page` / `end_page`, label,
  `secondary_candidate`, `segmented_label`,
  `segmented_confidence`; per-annotation clause sets and evidence
  summaries).
- **Support counts:** §4 table (every category ≥ 10 + 10 on TEST).
- **Thresholds:** §1 (overall P ≥ 0.80, R ≥ 0.60, FDP ≤ 0.20;
  per-category FDP ≤ 0.30; rejection ≤ 0.05; targeted-family F1 ≥
  0.90; zero-recall contracts = 0; three zero-invariants).
- **Harness version:** `test_m3c_r1_eval.py` as committed on this
  branch (14 test functions; `_assert_gate_bars` asserts every
  judged bar; see §12).
- **Final DEV run (before freeze):** 11 passed / 3 TEST-gated
  skipped / 0 failures (classifier `m2c-rules-3`, rules
  `m3b-rules-3`).
- **Per-file SHA-256** (fixtures, as frozen):

| File | SHA-256 |
|---|---|
| m3c-r1-distribution-01.docx | `2fdc48c5152910c31c2423119f9333688fb339b18687df054d38e950cd2cf04a` |
| m3c-r1-distribution-02.pdf | `3a273910b6ef3d4368730dd32043804541b269b60c7c081218a16a3983a33206` |
| m3c-r1-franchise-01.pdf | `4c39857a11b5e749a9a6b04bda7322471299a6c9132df1e73cd615bff26e9802` |
| m3c-r1-franchise-02.pdf | `f8589a7409f7d7d3e9426b2c0e3fe4340685a8e55ce49580cfae5aaa79385ee4` |
| m3c-r1-nda-01.pdf | `a0fc00ad6ec9fd276b8c3c37e9bf169cdfb1cddf3c5fb11e2a6d3899f4754e60` |
| m3c-r1-nda-02.pdf | `074f8806c3731d1a41f5a3a028d21b3e594ecbb539b83c945ebabcab196f8905` |
| m3c-r1-saas-01.pdf | `f4df2c054a14d0cd41b05fc7259c8ab354f9fee9b82f2ff97ca5a56d7e9a709f` |
| m3c-r1-saas-02.docx | `c51452a02e3e4dcca7dccfffee52a9af364c0e740b6436343e4d5693a2d6c252` |
| m3c-r1-service-01.docx | `b6efbb29988d09ebb6daf0aecd85e7814b0740925eeefe1e54439e67667280d7` |
| m3c-r1-service-02.docx | `1596a84bf4432446d2a2ba2b87d7350bb5012cd7917c24e63b3272702c39a3af` |
| m3c-r1-supply-01.pdf | `b8d06028e721529e4d7c8aff281be281ca55839bb7d9e24ed6fd6f6b84dfa69f` |
| m3c-r1-supply-02.pdf | `9eef564d236ef1af69c331ff6a9743c09f14f72a700e2e7d5e865d0379a6a7ee` |

After this freeze the corpus is spent only by the judged gate run:
the gate evaluates TEST once; a verification repeat on the
unchanged code head only. Any later change to the corpus, the
thresholds, or the harness requires a new corpus version.

## 15. Gate versions

- Risk rules: `m3b-rules-3` (unchanged from M3-C).
- Classifier: default `m2c-rules-3` (the installed version at
  authoring); the gate runs the FINAL classifier `m2c-rules-4`
  (workstream C) via `PACTSCOPE_M3C_R1_CLASSIFIER_VERSION=m2c-rules-4`.
- Gate command (from `backend/`):
  `PACTSCOPE_RUN_M3C_R1_EVAL=1 PACTSCOPE_M3C_R1_CLASSIFIER_VERSION=m2c-rules-4 PACTSCOPE_M3C_R1_RULE_VERSION=m3b-rules-3 backend/.venv/bin/python -m pytest tests/evaluation/test_m3c_r1_eval.py -q`
  (use the MAIN repo venv `~/workspace/pactscope/backend/.venv/bin/python`;
  DB `pactscope_test` on port 5433 at migration 010).
- The gate runs on the final integrated tree by the coordinator,
  not by the corpus author. The TEST-gated tests skip without the
  env var, so the default suite never spends TEST.

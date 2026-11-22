# M3-C-R2 evaluation corpus `m3c-r2-eval-1` (workstream D)

## Plain-English summary

This is a fresh set of 12 invented Kenyan contracts — 6 for
development (DEV), 6 held back for the final test (TEST) — built to
measure whether the M3-C-R2 classifier fix really repairs the
confidentiality-recall defect in `m2c-rules-4`. The R1 verdict was
regression verification FAIL: `confidentiality_survival` recall
0.333 on TEST / 0.444 on DEV under v4 (the founder does NOT accept
it). The v4 secrecy-duty gate misses "hold … in confidence" and
"treat [long noun phrase] as confidential" (40-char window), and
Playwright is 30/36 because live gold-NDA analysis under v4 yields
5 candidates / 7 abstentions vs 11 / 15 under v3. This corpus makes
that defect the main thing under test: every contract carries THREE
confidentiality clauses phrased in the families the fix must
recognise — hold in confidence; keep confidential; treat specified
information as confidential (INCLUDING long noun phrases, 43–82
chars, as natural drafting); protect confidential information;
restrict disclosure; prohibit unauthorised use or disclosure;
surviving confidentiality obligations; and common equivalent forms
— rotated across three drafting variants so no single phrasing
dominates either split. Every contract also carries TWO indemnity
clauses (a reciprocal pair) and TWO extra clauses with deliberately
misleading headings, as in R1. The DEV half is fully measured
below; the TEST half is frozen and the TEST-gated tests have never
been run by the corpus author.

## 1. Thresholds (frozen before the gate, never moved)

The risk thresholds are unchanged from M3-B: overall precision ≥
0.80, overall recall ≥ 0.60, overall FDP ≤ 0.20, per-category FDP ≤
0.30 for adequately supported categories (≥ 10 gold positives),
evidence-verification rejection ≤ 0.05, and three zero-invariants
(incorrectly verified refs = 0, cross-tenant leakage = 0,
stale-as-current = 0). FDP = FP / (TP + FP). The abstention
threshold is unset — abstentions and coverage are reported per
category, never gated.

The structural reliability gate is unchanged from M3-C-R1 and
prospective: for contracts with ≥ 5 gold risk annotations,
per-contract end-to-end recall is reported, and NO adequately
supported TEST contract may have zero end-to-end recall; for the
targeted unnumbered-PDF family, exact-boundary segmentation F1 ≥
0.90; the three zero-invariants remain zero.

**The two R2 gates (new in this round, frozen before the gate):**
(11) `confidentiality_survival` recall ≥ 0.80 on fresh TEST
(improvement target ≥ 0.90 — the 0.80 bar is asserted in code; the
0.90 target is reported against, never asserted as a bar);
(12) `indemnity_scope` recall ≥ 0.90 on fresh TEST. The gate also
REPORTS (not asserted as bars): no systematic
indemnity/confidentiality confusion; no unsupported confidentiality
findings from broader duty patterns; per-category recall for ALL
categories. If a target cannot be met, the gate reports FAIL
honestly — no gate revision after viewing TEST outcomes.

**Asserted thresholds (the M3-C harness gap is NOT repeated).**
Every judged bar is asserted in code, in
`backend/tests/evaluation/test_m3c_r2_eval.py`:

| Judged bar | Asserted in |
|---|---|
| Overall precision ≥ 0.80, recall ≥ 0.60, FDP ≤ 0.20 | `test_m3c_r2_gold_test` and `test_m3c_r2_e2e_test`, via `_assert_gate_bars` |
| Per-category FDP ≤ 0.30 (every adequately supported category) | `test_m3c_r2_gold_test` and `test_m3c_r2_e2e_test`, via `_assert_gate_bars` |
| Evidence-verification rejection ≤ 0.05 | `test_m3c_r2_e2e_test`, via `_assert_gate_bars` (gold level attempts nothing at the gate, so the bar is vacuous there) |
| `confidentiality_survival` recall ≥ 0.80 (target 0.90 reported) | `test_m3c_r2_gold_test` and `test_m3c_r2_e2e_test`, via `_assert_gate_bars` |
| `indemnity_scope` recall ≥ 0.90 | `test_m3c_r2_gold_test` and `test_m3c_r2_e2e_test`, via `_assert_gate_bars` |
| Targeted unnumbered-PDF segmentation F1 ≥ 0.90 | `test_m3c_r2_segmentation_test` |
| Supported TEST contracts with zero end-to-end recall = 0 | `test_m3c_r2_e2e_test` (per-contract loop) |
| Incorrectly verified refs = 0 | `test_m3c_r2_zero_incorrectly_verified_refs` (re-verifies every persisted DEV span through the M3-A verifier) |
| Cross-tenant leakage = 0 | `test_m3c_r2_cross_tenant_isolated` (404, no findings for the other tenant) |
| Stale-as-current = 0 | `test_m3c_r2_stale_after_resegmentation` (re-segmentation stales every finding, none exposed as current) |

There is NO judged bar without an assertion in this file: a green
suite never stands for a failed gate.

## 2. Jurisdiction and drafting voice (tenth voice)

Kenya. Previous voices were England & Wales, Pakistan,
Australia/NSW, Canada/Ontario, Singapore (M3-B), New Zealand (R1),
Australia again (R2), Ireland (M3-C), and South Africa (M3-C-R1 —
whose doc notes a future corpus should pick a jurisdiction with no
prior use). Kenyan Ltd companies, KES amounts (USD as the second
currency), 2033 dates, Kenyan governing law, Nairobi / Mombasa /
Kisumu / Nakuru / Eldoret forums. Plain Kenyan commercial English:
the operative verb is "shall", defined terms sit in quotes,
cross-references read "Clause 4.2" / "Schedule 1". No party name,
amount, or distinctive phrasing is reused from any earlier corpus
— the generator's anti-copy guard fails generation on any
earlier-voice token (EUR, Ireland/Irish, Dublin, Cork, Galway,
Limerick, Waterford, Shannon, Claddagh, Liffey, Boyne, Suir, Nore,
Corrib, Avoca, Slaney, Barrow, Erne, Wicklow, Dundalk, Athlone,
Kilkenny, Tralee, Ennis, Sligo, Drogheda, Carlow, Tullamore,
SGD/Singapore/Pte. Ltd./Merlion/Raffles, NZD/New Zealand/Aoraki/
Canterbury/Auckland/Wellington/Christchurch/Tasman, AUD/Pty Ltd/
Wattle/Blue Gum/Ironbark/Mallee/Sydney/Melbourne/Brisbane/
Adelaide/New South Wales/Queensland, Pakistan/PKR/rupees/Lahore/
Karachi, Ontario/Toronto, ZAR/South Africa/Johannesburg/Cape Town/
Durban/Pretoria/Bloemfontein and the South African company-name
tokens Vaal/Drakensberg/Karoo/Outeniqua/Kalahari/Table Mountain/
Garden Route/Highveld/Lowveld/Cederberg/Namaqua/Kogelberg/
Swartland/Baviaanskloof/Sneeuberg/Magalies/Waterberg/Boland/
Overberg/Limpopo/Mpumalanga/Roggeveld/Tankwa).

## 3. Contract inventory

12 contracts, 6 DEV / 6 TEST, split by contract (never by clause).
Two of each type — NDA, service, supply, SaaS, franchise,
distribution — one DEV and one TEST per type.

| Contract | Split | Kind | Type | Numbering | Typesetting | Pages | Clauses | Annotations | Hard negs | Upstream errs |
|---|---|---|---|---|---|---|---|---|---|---|
| m3c-r2-nda-01 | dev | pdf | nda | numbered-1.1 | generous | 5 | 48 | 34 | 23 | 1 |
| m3c-r2-service-01 | dev | docx | service | numbered-1.1 | generous | 1 | 48 | 34 | 23 | 1 |
| m3c-r2-supply-01 | dev | pdf | supply | numbered-1.1 | tight | 5 | 48 | 34 | 23 | 2 |
| m3c-r2-saas-01 | dev | pdf | saas | unnumbered-caps | generous | 5 | 48 | 34 | 21 | 2 |
| m3c-r2-franchise-01 | dev | pdf | franchise | unnumbered-caps | bold-small | 5 | 48 | 32 | 23 | 4 |
| m3c-r2-distribution-01 | dev | docx | distribution | numbered-1.1 | generous | 1 | 49 | 34 | 24 | 2 |
| m3c-r2-nda-02 | test | pdf | nda | unnumbered-caps | generous | 5 | 48 | 34 | 22 | 2 |
| m3c-r2-service-02 | test | docx | service | numbered-1.1 | generous | 1 | 48 | 34 | 23 | 1 |
| m3c-r2-supply-02 | test | pdf | supply | numbered-1.1 | tight | 5 | 48 | 34 | 23 | 2 |
| m3c-r2-saas-02 | test | docx | saas | numbered-1.1 | generous | 1 | 49 | 35 | 22 | 1 |
| m3c-r2-franchise-02 | test | pdf | franchise | unnumbered-caps | generous | 5 | 48 | 32 | 23 | 2 |
| m3c-r2-distribution-02 | test | pdf | distribution | numbered-1.1 | tight | 5 | 45 | 32 | 22 | 2 |

Totals: 575 clauses (DEV 289, TEST 286), 403 risk annotations
(DEV 202, TEST 201), 272 hard negatives (DEV 137, TEST 135), 22
recorded upstream errors (DEV 12, TEST 10).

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

Same three families as M3-C / M3-C-R1 (the layout signal is
unchanged; the text is new):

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
| confidentiality_survival | 18 / 24 | 18 / 24 |
| ip_ownership | 24 / 12 | 24 / 12 |
| governing_law | 13 / 11 | 12 / 10 |
| limitation_period | 24 / 12 | 24 / 12 |
| change_of_control | 18 / 11 | 18 / 11 |

TEST governing_law is the tightest (12 / 10). Confidentiality
hard negatives rose from 18 per split in R1 to 24 per split here:
every contract now carries a Clause 2.4
definitions/exceptions clause (what is NOT Confidential Material,
with no operative duty), recorded as a confidentiality_survival
hard negative. Indemnity_scope support stays at 24 per split (two
indemnity clauses per contract, a reciprocal pair, each with
IS-01 + IS-02 gold).

## 5. Gold conventions (authored against `m3b-rules-3`)

One parameterized skeleton builds all 12 contracts (same section
order, same risk-bearing shapes; per-contract parties, amounts,
dates, forums, work nouns, variant flags), so trigger shapes recur
but every clause text is written fresh for its own contract. Section
order (numbered): 1 Definitions; 2 Confidentiality (2.1/2.2/2.3/2.4);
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
are the M3-C-R1 conventions unless noted:

- **LC-01**: cap clause states no cap amount and no exclusion.
  **LC-02**: cap amount + exclusion naming a category the rule does
  not recognise ("shade of the sample cartons" — reworded from
  R1's "tint of the sample packaging"). **LC-03**: once per cap
  clause against the FIRST uncapped indemnity; the cap body carries
  no "indemnity" word and no cross-reference. **LC-04**: [cap-b,
  indemnity, first payment clause with amounts], cap below that
  payment clause's FIRST amount, same currency. High-cap contracts
  (franchise-01 DEV, franchise-02 TEST: cap KES 1,320,000 /
  1,365,000 vs fee KES 733,000 / 824,000) carry no LC-04.
- **IS-01**: broad phrases ("any and all losses", "all claims",
  "howsoever arising") with no limiting pattern; limiting is a cap
  amount, or "third-party claim" / "intellectual property" /
  "personal injury" / "property damage", or ("notice" AND ("control"
  or "defend")). **IS-02**: evidence [indemnity, LAST cap clause];
  defeated by a "liability" word in the indemnity or a cross-reference
  to a cap number. **IS-03**: a reciprocal indemnity naming the other
  party defeats it — and in R2 EVERY contract carries a reciprocal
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
  gov-clause forum vs FIRST dispute clause forum (Nairobi in every
  contract), must differ; requires a forum on the gov clause
  itself. Gov-c clean in nda-01, supply-01, distribution-01 (DEV) +
  supply-02 (TEST) — Nairobi, so no GL-03 on gov-c; gov-c firing
  (second forum differs from Nairobi) in saas-01 (DEV, Kisumu) +
  nda-02 (TEST, Eldoret) + saas-02 (TEST, Mombasa). Gov-b's forum
  is the contract's governing forum (Mombasa / Kisumu / Nakuru /
  Eldoret), always different from Nairobi, so GL-03 fires on gov-b
  in every contract that has governing law.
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

Per-contract variants: reciprocal indemnity-b in ALL contracts;
dispute-c in service-01, franchise-01, distribution-01 (DEV) +
service-02, supply-02, franchise-02, distribution-02 (TEST);
assign-e in every contract except saas-01 (DEV) and distribution-02
(TEST); ambiguous good-faith clause in saas-01 (DEV) + saas-02
(TEST); term-first renewal in service-01 (DEV) + service-02 (TEST);
multipara delivery in supply-01 (DEV) + supply-02 (TEST); DOCX
tables in delivery for docx contracts (service-01, distribution-01,
service-02, saas-02); natural A-02 payment clause ("shall pay … in
due course", no amount/fee/timing) appended in distribution-01 (DEV)
only, with a payment_terms hard negative on it; no-governing-law
contract = distribution-02 (TEST).

### 5.1 Confidentiality drafting variants — the targeted defect

Three drafting variants rotate across the twelve contracts by
position in the generator's contract list (`conf_variant` =
position % 3), so each variant appears in both splits (four
contracts per variant, two DEV + two TEST):

| Variant | Contracts | conf1 (CS-02, 6 mo) | conf2 (CS-01 + CS-03) | conf3 (clean) | mis_conf (clean) |
|---|---|---|---|---|---|
| 0 | nda-01, saas-01, nda-02, saas-02 | keep … in confidence | keep … confidential | protect … as confidential | hold … in confidence |
| 1 | service-01, franchise-01, service-02, franchise-02 | treat … as confidential | treat [82-char NP] as confidential (+ damages for breach) | restrict disclosure | keep … confidential |
| 2 | supply-01, distribution-01, supply-02, distribution-02 | protect … from unauthorised disclosure | prohibit unauthorised use or disclosure | duty … shall survive the ending … for three years | treat … as confidential |

Every variant keeps the gold triggers exact (see the variant
comment in the generator): conf1 always carries a 6-month
survival pattern AND stated exceptions (so CS-02 fires, CS-03
does not, and the survival pattern defeats CS-01); conf2 never
carries a survival pattern or an exceptions pattern (so CS-01 +
CS-03 both fire); conf3 and mis_conf always carry a three-year
survival pattern AND stated exceptions (clean: no CS rule fires).
The long noun phrases are natural drafting, not regex bait: V1
conf2's "detailed pricing schedules, customer account records and
product development plans" is 82 chars; V2 conf3's "price lists,
customer lists and sales plans" is 43 chars. V1 conf2 also
mentions damages ("shall be responsible for the loss that
disclosure causes") — a confidentiality clause mentioning
damages, with no extra risk trigger (CS rules read only
survival/exceptions patterns). Word order, punctuation, and line
breaks vary across variants as a drafter would vary them.

Hard cases deliberately included (all as natural drafting):

- indemnification for confidentiality breaches (ind_a: losses
  "from the use of the Confidential Material"; ind_b: losses "from
  any disclosure of the Confidential Material by" the other party);
- hold-harmless obligations involving confidential information
  (both indemnities "indemnify and hold harmless … for … the
  Confidential Material"; mis_ind: third-party claim "arising from
  the disclosure of the Confidential Material");
- losses resulting from disclosure (ind_a "any and all losses
  howsoever arising from the use of the Confidential Material";
  V1 conf2's damages sentence);
- liability caps affecting indemnification (LC-03/LC-04 pair each
  cap clause against the uncapped indemnity);
- confidentiality clauses mentioning damages (V1 conf2);
- defined terms containing "Confidential Material" (Clause 1.1
  defines it; ind_a, ind_b, mis_ind, conf1, conf_ex all use it);
- multiple obligations within one clause (every conf2 states two
  duties: a secrecy duty plus a use restriction);
- definitions/exceptions without operative obligations (Clause 2.4
  in every contract: what is NOT Confidential Material — gold
  `definitions`, hard negative for confidentiality_survival);
- deliberately misleading headings as hard negatives (§18/§19,
  below).

### 5.2 Misleading headings (§18/§19)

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
  under this clause is limited to KES 50,000." The cap amount and
  the third-party-claim limit defeat IS-01/IS-02; the reciprocal
  indemnity defeats IS-03.
- **§19, heading "Cover for Loss", gold `confidentiality`** (clause
  id `mis_conf`): three-year survival period with exceptions
  stated, phrased per the contract's variant (V0 "hold … in
  confidence", V1 "keep … confidential", V2 "treat … as
  confidential"). The three-year period with stated exceptions
  defeats CS-01/02/03.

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
course" clause (`m3c-r2-distribution-01-c47` in the frozen
manifest): a payment clause with no amount, no fee pattern and no
timing pattern. All four payment_terms rules abstain A-02 on it and
no payment_terms candidate cites it. The harness asserts this as
authored, not as a flag flip — and finds the clause by its text
("in due course"), never by a hardcoded clause id.

Each split has one deliberately ambiguous `other` region: the
good-faith clause 17.1 in saas-01 (DEV, `m3c-r2-saas-01-c46`) and
saas-02 (TEST, `m3c-r2-saas-02-c47`) — "act together in support of
the aims of this Agreement and … treat one another fairly in all
their dealings under it" — no taxonomy label fits; one clause, low
confidence (docs/m2/02 §4.4).

## 7. Upstream errors (22 recorded, verified on the real segmenter)

Gold is right in every case; the classifier is wrong. The generator
asserts each recorded prediction matches the segmenter's actual
label, so a classifier/extractor change breaks generation loudly
instead of silently changing the corpus. Recorded against
`m2c-rules-4` (the ACTIVE version at authoring; the version the
generator observes) with the layout-aware extraction in force.

| Pattern | Count | Where |
|---|---|---|
| confidentiality → term | 4 | conf2 (variant 2), supply-01, distribution-01, supply-02, distribution-02 |
| other (severability) → non_solicitation | 8 | sev, the 8 numbered contracts |
| payment → other (low confidence) | 8 | pay_c + pay_d, the 4 unnumbered contracts |
| governing_law → dispute_resolution | 2 | gov_a + gov_b, franchise-01 only |

Mechanisms, as verified by probe:

- **Confidentiality → term (4, variant 2 only).** The variant-2
  conf2 clause ("shall not use or disclose … methods and pricing,
  and shall prohibit any unauthorised use or disclosure of them by
  its staff. The duty shall run for the term of this Agreement.")
  carries no "confidential"/"confidence" token at all, and "shall
  run for the term of this Agreement" carries the term keyword;
  the classifier labels it `term` at high confidence in all four
  variant-2 contracts (supply-01, distribution-01 DEV; supply-02,
  distribution-02 TEST) and nowhere else. This is the R2 targeted
  defect in its cleanest form: a confidentiality duty phrased as
  a prohibition on unauthorised use or disclosure is missed
  entirely.
- **Severability → non_solicitation (8, numbered only).** The
  severability clause inherits the "Staff and Severability"
  section heading, whose words carry the label. In the two
  unnumbered TEST contracts the layout breaks split it into its
  own segment and it scores `other` correctly; in the two
  unnumbered DEV contracts it merges with the non-solicitation
  clause instead (boundary error, §7 below).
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
  into one segment labelled dispute_resolution. Saas-01's page 3
  likewise flips in this voice (see below), but its gov clauses
  merge into the same LAW AND DISPUTES segment, which is recorded
  as a boundary error, not a label error — the segmenter never
  emits a governing_law segment to mislabel there.

The v4 fix WORKS on indemnity: all 36 indemnity clauses (ind_a,
ind_b, mis_ind in all 12 contracts) label `indemnity` under v4,
so the R1 upstream errors (indemnity → confidentiality, 24
cases) are GONE and are not recorded here. The indemnity ↔
confidentiality confusion matrix on DEV is 0 / 0 (§9). The
remaining defect is on the confidentiality side.

Observed but NOT recorded in the upstream-error set (documented
here so the gap is explicit, not hidden):

- **Variant-1 conf3 → other (2 of 4).** The variant-1 conf3
  clause ("shall restrict disclosure of … price lists and customer
  lists, and shall keep them confidential for three years…")
  labels `other` (low confidence) in saas-01 and nda-02, but
  labels `confidentiality` correctly in service-01, franchise-01,
  service-02, franchise-02, and saas-02. The split is
  layout-dependent; the set records only the consistent
  instances, and the harness measures conf3's behaviour in its
  confusion matrix regardless of the recording choice.
- **Misleading-heading confidentiality → other (4 of 12).**
  The §19 clause labels `other` (low confidence) in nda-01,
  saas-01, nda-02, and saas-02, but labels `confidentiality`
  correctly in the other eight contracts. Same policy: documented,
  not recorded.
- **Unnumbered DEV section merges (boundaries, not labels).**
  Under `m2c-rules-4`, both DEV unnumbered contracts merge three
  sections each: ip_a–ip_d into one `ip` segment, gov_a–dis_c
  into one `dispute_resolution` segment (the page-3 modal flip,
  now in saas-01 as well as franchise-01), and nonsol + sev into
  one `non_solicitation` segment. These are segmentation boundary
  errors visible in the per-contract exact F1 (§9), not label
  errors, so they are not upstream-error cases. They are why the
  DEV targeted-family F1 is 0.841 (§9.3) — a DEV-only layout
  accident; the bar is asserted on TEST only.

## 8. Failing shapes the corpus is designed to catch

- Confidentiality duties phrased without an explicit
  "confidential" token (variant-2 prohibition phrasing) labelling
  `term` — the targeted defect, 4 recorded cases plus the
  variant-1 "restrict disclosure" and misleading-heading misses
  documented in §7.
- Unnumbered ALL-CAPS sections merging into one segment per section
  (DEV saas-01/franchise-01: 40 segments vs 48 gold clauses; the
  page-3 modal-pitch flip preserves a live instance in both DEV
  unnumbered contracts).
- Indemnity clauses mislabelled confidentiality — GONE under v4
  (36/36 correct); the corpus now proves the fix holds on fresh
  material while measuring the confidentiality side instead.
- Misleading headings: a confidentiality-headed indemnity and a
  loss-headed confidentiality clause in every contract, so a
  heading-only classifier fails in both directions.
- Severability inheriting a section heading's label.
- Short payment clauses scoring "other" once split from their
  heading.
- Liability-cap recall loss end-to-end: cap/indemnity pairs depend
  on correct segmentation of both clauses — in R2 this is repaired
  on DEV (liability_cap recall 1.000, §9) because the indemnities
  now label correctly.
- Cross-page clauses: the force majeure clause spans a page break
  in every PDF contract; several other clauses split naturally at
  page boundaries.

## 9. DEV baselines (diagnostic only — DEV, `m2c-rules-4` / `m3b-rules-3`)

All numbers below are DEV-only sanity runs with the EXISTING
classifier (`m2c-rules-4`) and rules (`m3b-rules-3`). They are
diagnostic, not gate results: TEST has never been evaluated by the
corpus author (the TEST-gated tests were skipped in every
development run). Full-file run of
`test_m3c_r2_eval.py`: 14 tests, 11 passed, 3 TEST-gated skipped
without the env var, 0 failures.

### 9.1 Gold level (DEV) — rules on gold clauses

P = R = F1 = 1.000 overall and per category (TP 202, FP 0, FN 0,
support 202); severity agreements 202/202; hard negatives emitted
0/137; raw candidates 226; abstentions 437 (A-02 431, A-01/X-08 6,
all six of the latter liability_cap). Gold level confirms the gold
annotations are exactly consistent with the `m3b-rules-3` rule
definitions — the same alignment R1 recorded at 1.000. The new
Clause 2.4 definitions/exceptions clause and the three
confidentiality variants introduce no gold-level error: every
variant's CS-01/02/03 patterning is exactly as authored (§5.1).

### 9.2 Segmentation level (DEV)

Exact-boundary P = 0.978, R = 0.924, F1 = 0.950 (TP 267 of 289
expected, 273 predicted, 0 invalid). Matched-only classification
accuracy 0.951, macro-F1 0.928 (matched 267, correct 254).
Abstentions 8 (2.9%). Completeness 0.879 (254/289). Targeted
family P = 0.925, R = 0.771, F1 = 0.841 (TP 74 of 96, 80
predicted) — below the 0.90 structural bar on DEV, reported here,
not gated; the bar is asserted on TEST only. Per-contract exact F1:
nda-01 1.000, service-01 1.000, supply-01 1.000, saas-01 0.841,
franchise-01 0.841, distribution-01 1.000.

Rival labels on matched pairs (in-memory segmenter output):
available 48/267, correct 0. Indemnity → confidentiality confusion
0; confidentiality → indemnity 0 — the v4 fix holds on DEV: the
confusion runs neither way at the segmentation level. What the
confidentiality clauses lose instead is recall to `term` (2 in
DEV, variant 2) and to `other` (3 in DEV: variant-1 conf3 plus
the misleading-heading confidentiality clause in two DEV
contracts) — see §7.

The DEV targeted-family dip (0.841 vs R1's 0.917) is the page-3
modal-pitch flip (§7): in both DEV unnumbered contracts the flip
merges the IP section (4 clauses), the LAW AND DISPUTES section
(6 clauses), and the non-solicitation + severability pair (2
clauses) into three segments, costing 11 exact matches per
contract. It is a DEV-only layout accident in the frozen text —
the generator asserts the frozen layout's actual behaviour, and
no clause was reworded to chase the DEV number (see §11).

### 9.3 End-to-end (DEV) — the numbers the fix must move

Overall P = 1.000, R = 0.906, F1 = 0.951, FDP = 0.000 (TP 183,
FP 0, FN 19, support 202); evidence-verification rejection 0.0
(0 of 207 attempted); severity agreements 183; abstentions 397
(reported per category by the harness). Attribution: FP 0 upstream
/ 0 rule; FN 19 upstream / 0 rule — every end-to-end false
negative is an upstream segmentation/classification error, not a
rule error. Per-contract end-to-end recall: nda-01 1.000,
service-01 1.000, supply-01 0.941, saas-01 0.765, franchise-01
0.781, distribution-01 0.941 (none zero).

Per-category end-to-end (P / R / FDP / support):

| Category | P | R | FDP | Support |
|---|---|---|---|---|
| liability_cap | 1.000 | 1.000 | 0.000 | 29 |
| indemnity_scope | 1.000 | 1.000 | 0.000 | 24 |
| termination_rights | 1.000 | 1.000 | 0.000 | 18 |
| auto_renewal | 1.000 | 1.000 | 0.000 | 12 |
| payment_terms | 1.000 | 0.909 | 0.000 | 22 |
| confidentiality_survival | 1.000 | 0.778 | 0.000 | 18 |
| ip_ownership | 1.000 | 0.667 | 0.000 | 24 |
| governing_law | 1.000 | 0.615 | 0.000 | 13 |
| limitation_period | 1.000 | 1.000 | 0.000 | 24 |
| change_of_control | 1.000 | 1.000 | 0.000 | 18 |

Reading the DEV numbers (diagnostic only):

- **Indemnity_scope recall 1.000 (24/24)** — the v4 fix, measured
  on fresh material: both indemnities label correctly in every DEV
  contract, so IS-01/IS-02 fire end-to-end. The R1 DEV number was
  0.167. The fix must hold this on TEST (gate bar 0.90, §1).
- **Confidentiality_survival recall 0.778 (14/18)** — the targeted
  defect, still present under v4 on DEV: all 4 FNs are the
  variant-2 conf2 clause labelling `term` (CS-01 + CS-03, two
  annotations per clause, in supply-01 and distribution-01).
  Confidentiality_survival FDP is 0.000 on DEV for the same reason
  the R1 FDP was 0.000 — the missed confidentiality clauses emit
  no CS candidates at all. A fix that merely suppresses CS
  candidates would look good on FDP and terrible on recall; the
  corpus measures both, and the R2 gate asserts CS recall ≥ 0.80
  with a 0.90 target.
- **Ip_ownership recall 0.667 (16/24) and governing_law recall
  0.615 (8/13)** — both are the page-3 flip in the two DEV
  unnumbered contracts: 8 IP FNs (all four IP annotations in each
  of saas-01 and franchise-01, whose IP section merges) and 5 GL
  FNs (3 in saas-01, 2 in franchise-01, whose LAW AND DISPUTES
  section merges). These are segmentation losses, not rule losses
  (FN attribution 19 upstream / 0 rule).
- **Payment_terms recall 0.909 (20/22)** — the 2 FNs are pay_c
  (PT-03) in saas-01 and franchise-01, split from the PAYMENT
  heading and scoring `other`.
- **Abstentions.** 397 in total at end-to-end level (gold level:
  437). Per category (e2e): payment_terms 88,
  change_of_control 69, confidentiality_survival 43, ip_ownership
  38, termination_rights 36, indemnity_scope 30, liability_cap 19,
  limitation_period 18, governing_law 14, auto_renewal 42. A-02
  dominates at gold level (431 of 437) — the rules' patterns
  simply do not match the non-trigger clauses; no A-01/X-03
  abstention fires at gold level (gold clauses are high-confidence
  with no rival).
- **Zero-invariants (DEV).** 281 persisted evidence spans
  re-verified through the M3-A verifier, all OK (0 incorrectly
  verified refs); cross-tenant isolation holds (404, no leakage);
  re-segmentation stales old findings with none exposed as
  current.

### 9.4 What the TEST gate must show

The fix (workstream C, `m2c-rules-5`) must lift TEST
confidentiality_survival recall to ≥ 0.80 (target ≥ 0.90) and hold
TEST indemnity_scope recall at ≥ 0.90, without pushing any
per-category FDP above 0.30 or overall FDP above 0.20 — and the
gate asserts all of those bars (§1), so a green suite cannot hide
a failure on any of them. The DEV numbers show the fix has two
distinct jobs: recognise the confidentiality duty families
(CS recall 0.778 → ≥ 0.80) and keep the indemnity distinction
already achieved under v4 (indemnity recall 1.000 on DEV).

## 10. Determinism

Regenerating 3× consecutively produces byte-identical fixtures
(identical dataset hash each time; the determinism test regenerates
2× in place and asserts identical hashes). Dataset hash
`cf4838f3e9e5d66c5ded470e1f76f89ad5241d47d69b4b48531d496284d68191`.
No encrypted fixtures: the `encrypted.pdf`-style OS randomness is
avoided entirely in this corpus.

## 11. Authoring corrections (what changed while building, and why)

- **Confidentiality variants, not one phrasing.** The first draft
  reused the R1 conf1/conf2/conf3 wording with only the
  jurisdiction changed. That would have measured the same three
  sentences twelve times, not the duty families the fix must
  recognise. The final text rotates three variants (§5.1) with
  distinct families per variant, verified trigger-by-trigger
  against `risk_rules.py` (survival/exceptions patterns) before
  generation; the DEV gold level (202/202) confirms the rotation
  introduced no gold error.
- **Clause 2.4 added.** The brief requires
  definitions/exceptions without operative obligations as a hard
  case. A Clause 2.4 definitions clause was added to every
  contract (numbered form cites Clause 1.1; unnumbered form cites
  no number), with a confidentiality_survival hard negative. It
  labels `definitions` in all 12 contracts under v4.
- **Upstream-error set revised after the v4 probe.** The starting
  predictions (R1's ind_a/mis_ind → confidentiality) were
  DISPROVED by the probe over the frozen text: under `m2c-rules-4`
  all 36 indemnity clauses label `indemnity`, so those errors are
  gone and are not recorded. The recorded set is the probe's
  consistent residue: variant-2 conf2 → term (4), sev →
  non_solicitation (8), pay_c/pay_d → other (8), gov_a/gov_b →
  dispute_resolution in franchise-01 (2). The generator asserts
  each strictly — a classifier/extractor change breaks generation
  loudly instead of silently changing the corpus.
- **The gov_c "South Africa" split-string fix.** The gov_c
  clauses were written as two adjacent string literals ("laws of
  South " + "Africa. …"), so the bulk jurisdiction rename missed
  them and the anti-copy guard failed generation on "South
  Africa". Fixed in the generator (both clauses now read "laws of
  Kenya"), never excepted.
- **Amount overrides.** The first attempt overrode fee/cap/usd
  via `**over` kwargs, which collided with the positional
  fee/cap/usd arguments (`_spec() got multiple values for
  argument 'fee'`). The positional values were edited instead;
  every contract now carries fresh KES amounts (cap below fee
  except the two high-cap franchise contracts).
- **Page-3 flip in both DEV unnumbered contracts (accepted).**
  Adding Clause 2.4 lengthened section 2 and shifted pagination,
  so saas-01's page 3 now flips like franchise-01's (R1: only
  franchise-01 flipped). The DEV targeted-family F1 fell to 0.841
  as a result. No clause was reworded to chase the DEV number:
  the flip is extractor behaviour on the frozen layout, the bar
  is asserted on TEST only, and rewording to move a page break
  would be tuning the corpus to the segmenter.
- **Environment: cluster ownership.** The local PostgreSQL
  cluster would not start for the DEV harness run (`.pgdata`
  owned by uid 999 from before a VM replacement; the current
  `postgres` user is uid 103). Fixed with the documented recovery
  (`sudo chown -R postgres:postgres .pgdata`, then
  `bash scripts/db-start.sh`); no corpus file was touched for it.
- **Branch note.** This branch was created from `work/m3c-r2` @
  `17fab58` as instructed. Workstream B's root-cause commit
  `7a8003b` (`docs/m3/33-m3c-r2-root-cause.md`, diagnosis only)
  subsequently landed on this branch as well as on `work/m3c-r2`;
  it is not part of this workstream's files, was not read or used
  by this workstream, and no corpus decision in this document
  follows from it. The freeze head in §14 is therefore `7a8003b`
  (the actual head the corpus was verified against) plus the
  uncommitted workstream-D files.

## 12. Manifest schema and harness

Manifest (`backend/tests/fixtures/m3c-r2-eval/manifest.json`):
`dataset_version` (`m3c-r2-eval-1`), `dataset_hash`, per-contract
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

Harness (`backend/tests/evaluation/test_m3c_r2_eval.py`, 14 test
functions):

- Env vars: `PACTSCOPE_RUN_M3C_R2_EVAL=1` (gate),
  `PACTSCOPE_M3C_R2_CLASSIFIER_VERSION` (default `m2c-rules-4`;
  the gate runs the FINAL version `m2c-rules-5` via env once
  workstream C lands it), `PACTSCOPE_M3C_R2_RULE_VERSION`
  (default `m3b-rules-3`).
- Evaluation namespace `5b3b0000-0000-4000-8000-0000000000f6`
  (differs from m3b f1, R1 f2, R2 f3, m3c f4, M3-C-R1 f5).
- Gate assertions: `_assert_gate_bars` (overall P ≥ 0.80, R ≥
  0.60, FDP ≤ 0.20, per-category FDP ≤ 0.30 for every category
  with ≥ 10 gold positives, evidence-verification rejection ≤
  0.05, PLUS the R2 bars CS recall ≥ 0.80 and indemnity recall ≥
  0.90) applied in `test_m3c_r2_gold_test` and
  `test_m3c_r2_e2e_test`; targeted-family F1 ≥ 0.90 in
  `test_m3c_r2_segmentation_test`; zero-recall structural gate in
  `test_m3c_r2_e2e_test`; the three zero invariants in their own
  scenario tests in the same file. No judged bar lacks an
  assertion (§1). The e2e TEST test additionally prints CS recall
  against the 0.90 improvement target.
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
  `m3c-r2-distribution-01` — clause `m3c-r2-distribution-01-c47`,
  never hardcoded).
- `test_no_m2_or_m3b_corpora_used` asserts `m3c-r2-eval-1`,
  fixtures start with `m3c-r2-`, and the spent `m3c-r1-eval-1` is
  excluded; the integrity test asserts the ue counts (12 DEV /
  10 TEST), the distribution-02 id, and the typesetting record;
  the determinism test regenerates 2× in place and asserts
  identical hashes.
- Results JSON: `.tmp/m3c-r2-eval-results.json` (keys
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
  contracts exhibit it. In this voice it fires in both DEV
  unnumbered contracts (saas-01, franchise-01) and in none of the
  TEST unnumbered contracts' gov sections — that asymmetry is
  frozen layout behaviour, not a design choice, and the
  structural bar is asserted on TEST only.
- The DEV targeted-family F1 (0.841) is below the 0.90 bar on DEV
  (§9.2). That is diagnostic only; the gate asserts the bar on
  TEST. If the TEST gate fails on that bar, the failure is honest
  and must be reported as such, not fixed by rewording the corpus.
- Synthetic data only: invented parties, amounts, dates and
  forums. No real contract text is used, and no real-world
  drafting defect is claimed beyond what the rules measure.
- The upstream-error set records the consistent instances
  (variant-2 conf2, sev, pay_c/pay_d, gov_a/gov_b in franchise-01);
  the inconsistent variant-1 conf3 and §19 behaviours (6 cases)
  are documented in §7 but not recorded as error cases.
- The v4 probe that fixed the upstream-error set observes the
  segmenter's labels on all 12 contracts (DEV + TEST) — the same
  design R1 used (the manifest records `segmented_label` per
  clause, including TEST, and the generator asserts the recorded
  upstream errors). That observation is NOT a TEST evaluation: no
  TEST-gated test was run, no threshold was judged on TEST, and
  no corpus change followed any TEST observation. The gate runs
  once, later, on the finalized implementation.

## 14. Freeze record (frozen BEFORE any TEST evaluation)

- **Frozen:** 2026-11-22 10:36 PKT, by the corpus author (workstream
  D), before any TEST evaluation. The author has never evaluated
  TEST: the TEST-gated tests were skipped in every development run
  (3 skipped, 0 run), and the TEST labels were used only to build
  the fixtures and the support table — never to choose or tune
  rules.
- **Code head:** `7a8003b` (work/m3c-r2-d; see §11 branch note)
  plus the uncommitted workstream-D files (generator, fixtures +
  manifest, harness, this doc). Nothing else on the branch is
  uncommitted.
- **Dataset hash:** `cf4838f3e9e5d66c5ded470e1f76f89ad5241d47d69b4b48531d496284d68191`
  (3× regeneration, byte-identical).
- **Manifest SHA-256:**
  `c40af952cb970c5087580de940b5b71be346beb15e9fd672713c23ed37357ac8`.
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
  0.90; zero-recall contracts = 0; three zero-invariants; R2 bars
  CS recall ≥ 0.80 with 0.90 target, indemnity recall ≥ 0.90).
- **Harness version:** `test_m3c_r2_eval.py` as committed on this
  branch (14 test functions; `_assert_gate_bars` asserts every
  judged bar including the two R2 bars; see §12).
- **Final DEV run (before freeze):** 11 passed / 3 TEST-gated
  skipped / 0 failures (classifier `m2c-rules-4`, rules
  `m3b-rules-3`).
- **Generator + harness line counts:** generator 3,229 lines;
  harness 2,432 lines. Evaluation namespace
  `5b3b0000-0000-4000-8000-0000000000f6`.
- **Per-file SHA-256** (fixtures, as frozen):

| File | SHA-256 |
|---|---|
| m3c-r2-distribution-01.docx | `f8b853f00503df9154c2a88a2b8260ead52ed8d2c28b662a8f26848a11c7e6de` |
| m3c-r2-distribution-02.pdf | `036ad234ee0d52628574cca5c2b8b6ef62f708dae5841aee6ac2f6f7df31e57b` |
| m3c-r2-franchise-01.pdf | `6bee89bdb96c12ab3d3c672f34784dbce914454365a7272fa7f036b6838bb781` |
| m3c-r2-franchise-02.pdf | `cadd42849ca5872a07b0c22415c94e506c3217fa62e096bd4cfd4d8375138139` |
| m3c-r2-nda-01.pdf | `197dbc8f8cf0faa8a33413e7f26563a807af7a371603e06db9358b84195ddebc` |
| m3c-r2-nda-02.pdf | `4bf47e7e60fff616443bd5dd964671ed3c279a0cf40be52695f220d9f603e57b` |
| m3c-r2-saas-01.pdf | `5be9f9376c0c3383e0da49cff3746011f551e9e26641cf3010c0b70b4b9b6d76` |
| m3c-r2-saas-02.docx | `8d6e77a5e9e5656f3bf036a6528a832193169b6212994965fffc665925262ea6` |
| m3c-r2-service-01.docx | `2f2faa88d83728950c60a4c973838f67eafdd8b8f49be1049de450c9ed7e6d82` |
| m3c-r2-service-02.docx | `b836cb3ecf2b057fbd43841fad2ec594b5ae1228f2581b5ea26f02c15ea5a726` |
| m3c-r2-supply-01.pdf | `a14a638ee2277a199a1a1b8d4ec392b4f9152e02f8b67efc5bc6958330cdd400` |
| m3c-r2-supply-02.pdf | `28647ca5843afd484fa079bc995cd09cd32bd87d08e8a12b0fb175d367ca9d18` |

After this freeze the corpus is spent only by the judged gate run:
the gate evaluates TEST once; a verification repeat on the
unchanged code head only. Any later change to the corpus, the
thresholds, or the harness requires a new corpus version.

## 15. Gate versions

- Risk rules: `m3b-rules-3` (unchanged from M3-C-R1).
- Classifier: default `m2c-rules-4` (the installed version at
  authoring); the gate runs the FINAL classifier `m2c-rules-5`
  (workstream C) via `PACTSCOPE_M3C_R2_CLASSIFIER_VERSION=m2c-rules-5`.
- Gate command (from `backend/`):
  `PACTSCOPE_RUN_M3C_R2_EVAL=1 PACTSCOPE_M3C_R2_CLASSIFIER_VERSION=m2c-rules-5 PACTSCOPE_M3C_R2_RULE_VERSION=m3b-rules-3 backend/.venv/bin/python -m pytest tests/evaluation/test_m3c_r2_eval.py -q`
  (use the MAIN repo venv `~/workspace/pactscope/backend/.venv/bin/python`;
  DB `pactscope_test` on port 5433 at migration 010).
- The gate runs on the final integrated tree by the coordinator,
  not by the corpus author. The TEST-gated tests skip without the
  env var, so the default suite never spends TEST.

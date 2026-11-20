# M3-C evaluation corpus `m3c-eval-1` (workstream B)

## Plain-English summary

This is a fresh set of 12 invented Irish contracts — 6 for development
(DEV), 6 held back for the final test (TEST) — built to measure
whether the M3-C fix really repairs PDF segmentation. The previous
corpus (R2) showed the failure clearly: one unnumbered ALL-CAPS
franchise contract segmented into 16 pieces instead of 40, and none
of its 28 risk issues was found end-to-end. This corpus makes that
failure the main thing under test: four contracts use unnumbered
ALL-CAPS headings, and every PDF carries real layout signals
(paragraph spacing and heading styling) that a layout-aware
extractor can use. The DEV half is fully measured below; the TEST
half is frozen and has never been run by the corpus author.

## 1. Thresholds (frozen before the gate, never moved)

The risk thresholds are unchanged from M3-B: overall precision ≥
0.80, overall recall ≥ 0.60, overall FDP ≤ 0.20, per-category FDP ≤
0.30 for adequately supported categories, evidence-verification
rejection ≤ 0.05, and three zero-invariants (incorrectly verified
refs = 0, cross-tenant leakage = 0, stale-as-current = 0). FDP =
FP / (TP + FP). The abstention threshold is unset — abstentions and
coverage are reported per category, never gated.

The structural reliability gate is new in M3-C and prospective: for
contracts with ≥ 5 gold risk annotations, per-contract end-to-end
recall is reported, and NO adequately supported TEST contract may
have zero end-to-end recall; for the targeted unnumbered-PDF family,
exact-boundary segmentation F1 ≥ 0.90; the three zero-invariants
remain zero. Both bars are asserted in the TEST tests of
`backend/tests/evaluation/test_m3c_eval.py`, never on DEV.

## 2. Jurisdiction and drafting voice (eighth voice)

Ireland. Previous voices were England & Wales, Pakistan,
Australia/NSW, Canada/Ontario, New Zealand (R1), and Australia again
(R2 — whose doc notes a future corpus should pick a jurisdiction
with no prior use). Irish Ltd companies, EUR amounts (USD as the
second currency), 2031 dates, Irish governing law, Dublin / Cork /
Galway / Limerick / Waterford forums. Formal Irish legal English:
the operative verb is "shall", defined terms sit in quotes,
cross-references read "Clause 4.2" / "Schedule 1", sentences are
shorter and more direct than the Australian voice. No party name,
amount, or distinctive phrasing is reused from any earlier corpus.

## 3. Contract inventory

12 contracts, 6 DEV / 6 TEST, split by contract (never by clause).
Two of each type — NDA, service, supply, SaaS, franchise,
distribution — one DEV and one TEST per type.

| Contract | Split | Kind | Type | Numbering | Typesetting | Pages | Clauses | Annotations | Hard negs | Upstream errs |
|---|---|---|---|---|---|---|---|---|---|---|
| m3c-nda-01 | dev | pdf | nda | numbered-1.1 | generous | 5 | 44 | 32 | 20 | 2 |
| m3c-service-01 | dev | docx | service | numbered-1.1 | generous | 1 | 45 | 34 | 20 | 2 |
| m3c-supply-01 | dev | pdf | supply | numbered-1.1 | tight | 5 | 44 | 32 | 20 | 2 |
| m3c-saas-01 | dev | pdf | saas | unnumbered-caps | generous | 5 | 44 | 32 | 18 | 6 |
| m3c-franchise-01 | dev | pdf | franchise | unnumbered-caps | bold-small | 5 | 45 | 32 | 20 | 5 |
| m3c-distribution-01 | dev | docx | distribution | numbered-1.1 | generous | 1 | 45 | 32 | 21 | 2 |
| m3c-nda-02 | test | pdf | nda | unnumbered-caps | generous | 5 | 44 | 32 | 19 | 3 |
| m3c-service-02 | test | docx | service | numbered-1.1 | generous | 1 | 45 | 34 | 20 | 2 |
| m3c-supply-02 | test | pdf | supply | numbered-1.1 | tight | 5 | 44 | 32 | 20 | 2 |
| m3c-saas-02 | test | docx | saas | numbered-1.1 | generous | 1 | 45 | 33 | 19 | 2 |
| m3c-franchise-02 | test | pdf | franchise | unnumbered-caps | generous | 5 | 45 | 32 | 20 | 5 |
| m3c-distribution-02 | test | pdf | distribution | numbered-1.1 | tight | 5 | 41 | 30 | 19 | 2 |

Totals: 531 clauses (DEV 267, TEST 264), 387 risk annotations
(DEV 194, TEST 193), 236 hard negatives (DEV 119, TEST 117), 35
recorded upstream errors (DEV 19, TEST 16).

The targeted family is the four unnumbered ALL-CAPS-heading PDFs:
DEV saas-01 + franchise-01, TEST nda-02 + franchise-02. The other
PDFs are numbered; the four DOCX contracts are numbered controls
for regression (flowing text, no invented pagination). Every PDF
contract has at least one clause spanning a page break (the force
majeure clause is forced across a break at its midpoint; natural
page-break splits occur elsewhere too). Multi-paragraph sections,
ordinary wrapped paragraphs, two-sentence clauses, wrapped lines,
and single-newline-separated transfer pairs are all present — the
R2 §15.3 record that single newlines are indistinguishable from
wrapped lines still holds for the text, which is why the layout
signal (§3.1) matters.

### 3.1 Typesetting — real layout signals (audit docs/m3/25 F8/F9)

The audit proved text-only heuristics are not sufficient for the
general PDF paragraph-structure class, and that the layout signal
which resolves it — the vertical gap between successive text lines
vs the document's modal line pitch, plus heading font size/bold —
exists in the PDF but was absent from all earlier corpora (uniform
Helvetica 12 pt, 14.0 pt pitch, x = 72.0 for every line). M3-C PDFs
therefore carry real layout signals, varied across contracts:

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

Layout signals were verified in the PDF bytes with a visitor probe
(y-positions, font sizes, `BaseFont`): generous shows pitch 14.0
with gaps 24.0/26.0 and Helvetica-Bold 14 headings vs Helvetica 10
body; tight shows pitch 15.0 with gaps 20.0/21.0 and Helvetica 14
headings vs Helvetica 11 body; bold-small shows pitch 14.0 with gap
22.0 and Helvetica-Bold 12 headings vs Helvetica 10 body.

The M1 extractor now consumes these signals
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
changes its threshold. See §11 for how this landed mid-authoring.

## 4. Support table (positives / hard negatives)

Founder §5 targets: TEST ≥ 10 + 10, DEV ≥ 5 + 5, per ACTIVE
category. All targets met; nothing was weakened to fit.

| Category | DEV pos / HN | TEST pos / HN |
|---|---|---|
| liability_cap | 29 / 12 | 29 / 12 |
| indemnity_scope | 16 / 12 | 16 / 12 |
| termination_rights | 18 / 12 | 18 / 12 |
| auto_renewal | 12 / 12 | 12 / 12 |
| payment_terms | 22 / 13 | 22 / 12 |
| confidentiality_survival | 18 / 12 | 18 / 12 |
| ip_ownership | 24 / 12 | 24 / 12 |
| governing_law | 13 / 11 | 12 / 10 |
| limitation_period | 24 / 12 | 24 / 12 |
| change_of_control | 18 / 11 | 18 / 11 |

TEST governing_law is the tightest (12 / 10) and change_of_control
hard negatives were topped up during authoring (an extra clean
assignment clause was added to two TEST contracts) to reach 11.

## 5. Gold conventions (authored against `m3b-rules-3`)

One parameterized skeleton builds all 12 contracts (same section
order, same risk-bearing shapes; per-contract parties, amounts,
dates, forums, work nouns, variant flags), so trigger shapes recur
but every clause text is written fresh for its own contract. Section
order (numbered): 1 Definitions; 2 Confidentiality (2.1/2.2/2.3);
3 Term and Renewal (3.1 term, 3.2 ren-a, 3.3 ren-b, 3.4 ren-c);
4 Ending the Agreement (4.1 term-a, 4.2 term-b, 4.3 term-c);
5 Payment (5.1–5.5); 6 Liability (6.1 cap-a, 6.2 cap-b); 7 Cover for
Loss (7.1 ind-a, 7.2 ind-b reciprocal only); 8 Intellectual Property
(8.1–8.4); 9 Law and Disputes (9.1 gov-a, 9.2 gov-b, 9.3 gov-c
variant, 9.4 dis-a, 9.5 dis-b, 9.6 dis-c variant); 10 Events Beyond
Control and Data (10.1 force majeure, 10.2 data protection);
11 Notices (11.1–11.3); 12 Assignment (12.1–12.5); 13 Survival and
General (13.1 survival, 13.2 entire); 14 Staff and Severability
(14.1 non-solicitation, 14.2 severability); 15 Warranties (15.1);
16 Delivery (16.1, 16.2 natural A-02 in distribution-01 only);
17 Cooperation (17.1 ambiguous good-faith, saas-01 + saas-02 only).

Each trigger was verified against `backend/app/services/risk_rules.py`
(the rule code, not the harness) before authoring; the DEV gold
level confirms the alignment exactly (194/194, §9). The conventions:

- **LC-01**: cap clause states no cap amount and no exclusion.
  **LC-02**: cap amount + exclusion naming a category the rule does
  not recognise ("colour of the packaging"). **LC-03**: once per cap
  clause against the FIRST uncapped indemnity; the cap body carries
  no "indemnity" word and no cross-reference. **LC-04**: [cap-b,
  indemnity, first payment clause with amounts], cap below that
  payment clause's FIRST amount, same currency. High-cap contracts
  (franchise-01 DEV, franchise-02 TEST: cap EUR 120,000 / 125,000
  vs fee EUR 66,000 / 74,000) carry no LC-04.
- **IS-01**: broad phrases ("any and all losses", "all claims",
  "howsoever arising") with no limiting pattern; limiting is a cap
  amount, or "third-party claim" / "intellectual property" /
  "personal injury" / "property damage", or ("notice" AND ("control"
  or "defend")). **IS-02**: evidence [indemnity, LAST cap clause];
  defeated by a "liability" word in the indemnity or a cross-reference
  to a cap number. **IS-03**: a reciprocal indemnity naming the other
  party defeats it. IS-01 + IS-03 on one clause merge into one
  annotation (one annotation per category and clause set).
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
  gov-clause forum vs FIRST dispute clause forum, must differ;
  requires a forum on the gov clause itself. Gov-c clean in nda-01,
  supply-01, distribution-01 (DEV) + supply-02 (TEST); gov-c firing
  (second forum differs from Dublin) in saas-01 (DEV, Cork/Galway)
  + nda-02 (TEST, Limerick/Waterford) + saas-02 (TEST, Galway/Cork).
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

Per-contract variants: reciprocal indemnity-b in service-01,
franchise-01 (DEV) + service-02, franchise-02 (TEST); dispute-c in
service-01, franchise-01 (DEV) + service-02, franchise-02,
distribution-02 (TEST); assign-e in nda-01, service-01, supply-01,
franchise-01, distribution-01 (DEV) + service-02, supply-02,
franchise-02 (TEST); ambiguous good-faith clause in saas-01 (DEV) +
saas-02 (TEST); term-first renewal in service-01 (DEV) + service-02
(TEST); multipara delivery in supply-01 (DEV) + supply-02 (TEST);
DOCX tables in delivery for docx contracts (service-01,
distribution-01, service-02, saas-02); natural A-02 payment clause
("shall pay … in due course", no amount/fee/timing) appended as
16.2 in distribution-01 (DEV) only, with a payment_terms hard
negative on it; no-governing-law contract = distribution-02 (TEST).

## 6. Coverage gaps, natural abstention, ambiguous regions

The contract with no governing-law clause (distribution-02, TEST)
records the dormant absence rules as coverage gaps, never as
annotations: `m3b-governing_law-01` and `m3b-missing_provision-01`.
`missing_provision` is dormant (no playbook); no gold annotation in
the corpus uses it.

The natural A-02 example is distribution-01 clause 16.2
(`m3c-distribution-01-c45`): a payment clause with no amount, no
fee pattern and no timing pattern. All four payment_terms rules
abstain A-02 on it and no payment_terms candidate cites it. The
harness asserts this as authored, not as a flag flip.

Each split has one deliberately ambiguous `other` region: the
good-faith clause 17.1 in saas-01 (DEV) and saas-02 (TEST) —
"cooperate to give effect to the purpose … act … consistent with
the commercial aims" — no taxonomy label fits; one clause, low
confidence (docs/m2/02 §4.4).

## 7. Upstream errors (35 recorded, verified on the real segmenter)

Gold is right in every case; the classifier is wrong. The generator
asserts each recorded prediction matches the segmenter's actual
label, so a classifier/extractor change breaks generation loudly
instead of silently changing the corpus. Recorded against
`m2c-rules-2` (the preserved version the generator observes) with
the layout-aware extraction in force.

| Pattern | Count | Where |
|---|---|---|
| indemnity → confidentiality | 12 | ind_a, all 12 contracts |
| other (severability) → non_solicitation | 8 | sev, the 8 numbered contracts |
| payment → other (low confidence) | 8 | pay_c + pay_d, the 4 unnumbered contracts |
| governing_law → dispute_resolution | 7 | gov_a + gov_b in saas-01, franchise-01, franchise-02; gov_c in saas-01 only |

Mechanisms, as verified by probe:

- **Indemnity → confidentiality (12).** The indemnity body
  mentions the Confidential Material and the heading "Cover for
  Loss" carries no indemnity keyword; the classifier's
  confidentiality score wins. The second indemnity (ind_b) now
  splits and labels correctly everywhere, so no error is recorded
  for it.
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
- **Governing law → dispute_resolution (7, three unnumbered
  contracts).** In saas-01, franchise-01 and franchise-02, page 3
  is a short page (the force-majeure clause forces a page break at
  its midpoint) where the paragraph gaps outnumber the line-pitch
  gaps, so the extractor's modal pitch flips to the paragraph gap
  (26.0 / 22.0 pt) and it inserts ZERO layout breaks on that page —
  the LAW AND DISPUTES section still merges into one segment
  labelled dispute_resolution. Nda-02's page 3 keeps modal pitch
  14.0, its gov clauses split, and they label governing_law
  correctly, so no error is recorded for it. The franchise gov_c
  clause (clean, no forum) labels correctly in both franchise
  contracts; only the firing gov_c (saas-01) is recorded.

The pre-layout upstream set (47 cases, recorded before the M1
layout extraction landed) included term → renewal, data_protection
→ force_majeure and survival → entire_agreement merges in all four
unnumbered contracts. Those merges are GONE once the layout breaks
split the sections per paragraph — the fix working as designed on
most of the targeted family. The 7 remaining governing-law cases
are the residual shape: a short page defeats the modal-pitch
estimate, and the section still merges. That residual is part of
what the TEST gate measures, not something the corpus hides.

## 8. Failing shapes the corpus is designed to catch

- Unnumbered ALL-CAPS sections merging into one segment per section
  (R2 franchise-02: 16 segments vs 40 gold clauses, 0 of 28 issues
  found). The layout breaks repair most of it; the page-3
  modal-pitch flip (§7) preserves a live instance.
- Indemnity clauses mislabelled confidentiality (kills
  indemnity_scope recall end-to-end: DEV 0.250, §9).
- Severability inheriting a section heading's label.
- Short payment clauses scoring "other" once split from their
  heading.
- Liability-cap recall loss end-to-end (DEV 0.414): cap/indemnity
  pairs depend on correct segmentation of both clauses.
- Cross-page clauses: the force majeure clause spans a page break
  in every PDF contract; several other clauses split naturally at
  page boundaries.

## 9. DEV baselines (measured, `m2c-rules-3` / `m3b-rules-3`)

DEV is reported, never gated. All numbers below come from
`.tmp/m3c-eval-results.json` (the harness run of 2026-11-21); the
harness prints the same tables with `pytest -s`.

**GOLD level, DEV** — the rules on correctly specified gold
clauses: precision 1.000, recall 1.000, F1 1.000 (TP 194, FP 0,
FN 0, support 194). Severity agreements 194 of 194 TPs. Hard
negatives emitted 0 of 119. Raw candidates 227, abstentions 388.
Every category is 1.000 / 1.000. The gold annotations are exactly
what `m3b-rules-3` emits on gold inputs — no authoring correction
was needed at gold level.

**END-TO-END level, DEV** — the real pipeline (extraction +
`m2c-rules-3` segmentation + persistence gate): overall precision
0.895, recall 0.789, F1 0.838, FDP 0.105 (TP 153, FP 18, FN 41,
support 194); evidence-verification rejection 0.000 (0 of 203
attempted); hard negatives emitted 0 of 119; severity agreements
153 of 153 TPs.

| Category | P | R | F1 | Support | FDP |
|---|---|---|---|---|---|
| liability_cap | 0.706 | 0.414 | 0.522 | 29 | 0.294 |
| indemnity_scope | 1.000 | 0.250 | 0.400 | 16 | 0.000 |
| termination_rights | 1.000 | 1.000 | 1.000 | 18 | 0.000 |
| auto_renewal | 1.000 | 1.000 | 1.000 | 12 | 0.000 |
| payment_terms | 1.000 | 0.909 | 0.952 | 22 | 0.000 |
| confidentiality_survival | 0.600 | 1.000 | 0.750 | 18 | 0.400 |
| ip_ownership | 0.950 | 0.792 | 0.864 | 24 | 0.050 |
| governing_law | 1.000 | 0.615 | 0.762 | 13 | 0.000 |
| limitation_period | 1.000 | 1.000 | 1.000 | 24 | 0.000 |
| change_of_control | 1.000 | 1.000 | 1.000 | 18 | 0.000 |

Per-contract end-to-end recall (DEV): nda-01 0.844, service-01
0.853, supply-01 0.844, saas-01 0.625, franchise-01 0.719,
distribution-01 0.844. No DEV contract has zero recall. The
unnumbered contracts are the weakest (saas-01, franchise-01), as
designed. Attribution of the DEV gap vs gold level: FP 13
upstream / 5 rule; FN 41 upstream / 0 rule — every end-to-end
false negative is an upstream segmentation/classification error,
not a rule error.

**SEGMENTATION level, DEV** — the real segmenter
(`m2c-rules-3`) over real M1 extraction: exact-boundary P 0.980,
R 0.936, F1 0.958 (TP 250 of 267 expected, 255 predicted, 0
invalid); matched-only classification accuracy 0.944, macro-F1
0.916 (matched 250, correct 236); abstentions 6 (2.4% of
predictions); completeness 0.884 (236 of 267 correctly segmented
AND classified). Per-contract exact F1: nda-01 1.000, service-01
1.000, supply-01 1.000, saas-01 0.878, franchise-01 0.857,
distribution-01 1.000. The targeted unnumbered-PDF family: P
0.935, R 0.809, F1 0.867 (TP 72 of 89 expected, 77 predicted) —
below the 0.90 gate bar on DEV, which is reported here, not gated;
the gate asserts the bar on TEST. The numbered contracts segment
perfectly (F1 1.000); the residual loss is entirely in the
unnumbered family (saas-01: 38 of 44 segments, 2 unmapped;
franchise-01: 39 of 45, 3 unmapped).

Zero-invariants on DEV: 260 persisted evidence spans re-verified
through the M3-A verifier, all OK (0 incorrectly verified refs);
cross-tenant isolation holds (404, no leakage); re-segmentation
stales old findings with none exposed as current.

## 10. Determinism

Regenerating the dataset produces byte-identical fixtures:
verified by regenerating 3× after the freeze (all 13 files +
manifest identical SHA-256 each time; dataset hash
`c7294053ded179e8180edba3a1216eacccfe1515de90b601c1f4a7facdc7c18a`),
and by the harness determinism test, which regenerates 2× in place
and asserts identical hashes. The generator is deterministic by
construction (fixed party/amount/date parameters, fixed
reportlab/python-docx output, no timestamps, no randomness, no
wall-clock reads); the only variable input is the installed
extractor/segmenter, whose behaviour the generator's assertions pin
(see §14).

## 11. Authoring corrections (what changed during authoring, and why)

- **Clause bodies must open capital.** The first generator draft
  wrote role phrases lowercase at sentence starts ("2.1 the
  Receiving Party shall keep …"). The segmenter's numbered-boundary
  rule only splits a numbered line whose text after the number
  starts uppercase, so whole numbered sections merged into single
  "other" segments (178 label mismatches on the first probe). The
  fix capitalizes every clause body's first letter and every
  sentence start inside a body (a one-line change in the builder).
  Mismatches fell to 47.
- **IS-01 + IS-03 merge.** The first draft recorded two annotations
  for the same category and clause set; the generator's
  duplicate-annotation assertion caught it. They merge into one
  annotation (one per category and clause set).
- **Change-of-control hard negatives topped up.** First generation
  gave TEST 9 / 10; an extra clean assignment clause was added to
  two TEST contracts (nda-02, saas-02) to reach 11. Targets were
  never weakened.
- **The M1 layout extraction landed mid-authoring.** Workstream C's
  `_layout_paragraph_breaks` (blank line at layout-detected
  paragraph breaks) arrived in `extraction.py` while this corpus
  was being built, and `m2c-rules-3` became the active classifier
  while the harness was being written. Two consequences, both
  handled in this corpus rather than worked around: (a) the
  generator's `expected_text` now replicates the layout-break rule
  exactly from the drawn gaps (per-page modal pitch, threshold
  `max(1.4 * modal, modal + 4.0)`), because the extracted text now
  carries `\n\n` at paragraph breaks; (b) the upstream-error set
  was revised from 47 to 35 cases once the breaks split most
  unnumbered sections — the term, data-protection and survival
  merges disappeared, the second indemnity started labelling
  correctly, and the remaining 35 are the verified current
  behaviour (see §7). The generator's exact-once and upstream-error
  assertions fail loudly on any further extractor/segmenter drift.
- **A transient mid-edit read.** One mismatch dump taken while the
  segmenter file was being edited concurrently showed 108
  mismatches; the immediately repeated dumps before and after
  showed the stable 35. That dump was discarded, not recorded.

## 12. Manifest schema and harness

Files owned by workstream B (no other agent touches them):

- `scripts/generate-m3c-eval-dataset.py` — the generator (authored
  clauses, annotations, hard negatives, upstream errors; computes
  expected spans by exact search in real M1 extracted text, never
  by importing segmentation code for expectations; records the
  observed `m2c-rules-2` segmented label per clause).
- `backend/tests/fixtures/m3c-eval/` + `manifest.json` — 12 fixture
  files + manifest (schema 0.2: per-clause `clause_number` /
  `heading`, `expected_text`, `start_char` / `end_char` /
  `start_page` / `end_page`, `segmented_label` /
  `segmented_confidence`; per-contract `typesetting` +
  `typesetting_params`, `sha256`, `document_text_sha256`,
  `page_count`; `dataset_hash` = SHA-256 of the canonical
  sorted-key JSON of the contracts map).
- `backend/tests/evaluation/test_m3c_eval.py` — the self-contained
  harness (manifest loader, integrity + determinism tests, pure
  metrics helpers with the founder §5 definitions, gold / end-to-end
  / segmentation levels, scenario tests, per-contract end-to-end
  recall). It imports the shared segmentation metric functions
  (`exact_metrics`, `classification_metrics`) from
  `tests.evaluation.test_segmentation_eval`.
- `docs/m3/27-m3c-evaluation-corpus.md` — this doc.

Harness versions (env vars, never hard-coded):
`PACTSCOPE_M3C_CLASSIFIER_VERSION` (default `m2c-rules-3`, the
installed active version — the M3-C fix version) and
`PACTSCOPE_M3C_RULE_VERSION` (default `m3b-rules-3`). The harness
FAILS LOUDLY before any evaluation when the requested rule version
is not the installed one, the requested classifier is not
registered, or a segmenting test requests a classifier other than
the active one. `m2c-rules-2` remains selectable for comparison
runs. TEST tests are gated behind `PACTSCOPE_RUN_M3C_EVAL=1` and
skip without it. Results print with `pytest -s` and are written to
`.tmp/m3c-eval-results.json` (scratch, not a deliverable).

## 13. Limitations

- Taxonomy v0.2 stays PROVISIONAL (D-10 deferred — no legal
  reviewer has validated the labels; do not claim legal validation).
- PT-04 cannot fire in unnumbered contracts by construction (no
  clause numbers → no same-section evidence). PT-04 support in TEST
  comes from the numbered contracts only.
- TEST governing_law support is the tightest (12 positives, 10 hard
  negatives) — adequate, not generous.
- The tight family's heading-body gaps (20.0 pt vs 15.0 pt pitch)
  sit BELOW the extractor's layout threshold (21.0 pt), so no blank
  line is inserted after tight headings, while tight paragraph gaps
  (21.0 pt) do break. That is a deliberate threshold-boundary case,
  not an oversight.
- The page-3 modal-pitch flip (§7) is extractor-behaviour-dependent:
  if workstream C changes the modal-pitch estimate or the threshold,
  the residual governing-law merges may move. The generator's
  assertions catch such drift at regeneration time.
- The corpus measures the installed fix as of the freeze (§14). A
  later segmenter/extractor change requires re-running the DEV
  harness and, if the upstream-error assertions fail, re-recording
  §7 — the corpus text itself does not change.
- Synthetic data only: invented parties, no real contracts, no real
  client documents, no secrets in fixtures or logs.

## 14. Freeze record

Frozen 2026-11-21 02:19 PKT by workstream B, before any fix was
evaluated on TEST and before the coordinator lets workstream C
touch TEST. What was frozen: the 12 fixture files + `manifest.json`
(hashes below), the expected boundaries/labels/annotations, the
category-support counts (§4), the harness + thresholds (§1, §12).
The TEST labels were frozen before any evaluation of TEST; the
corpus author has never run a TEST test (the three gated TEST tests
skip without `PACTSCOPE_RUN_M3C_EVAL=1`, verified in the final DEV
run: 11 ran and passed, 3 skipped, 0 failures).

Dataset hash:
`c7294053ded179e8180edba3a1216eacccfe1515de90b601c1f4a7facdc7c18a`

Manifest SHA-256:
`6abaf6c4b6611e0eacc0b69f5744f6c5ef80b2b270acaffc83525248626ecc50`

Per-file SHA-256:

| File | SHA-256 |
|---|---|
| m3c-distribution-01.docx | a5bbbe0873babef901adce72f1a0490de34069d8d4245ae2cfb37616717f6b74 |
| m3c-distribution-02.pdf | fcc7b3919b203c090a19cee56bd91d55ee996d21f15280f9f36d8e2936e7434b |
| m3c-franchise-01.pdf | 546b85e6a8391a036459b3c26eb882b57907b90b857d9e65f761fbf6d06e71f3 |
| m3c-franchise-02.pdf | c37db8c4c2d73977e8b5471a3c68663ebff3935cd39e363f7c8b1fa56b0e928d |
| m3c-nda-01.pdf | 92c58143a626cffb047f61ae52a54d0bb36819188ce2dc5f367bec3c8355daca |
| m3c-nda-02.pdf | 063201b624dc6aa646bc3513909b9bb16468d75e104e77f253b8bd17decfdc2b |
| m3c-saas-01.pdf | 1a57f67a20cc35116e8355900fd883cd4bb54a8f237078dc700768f017bb57ef |
| m3c-saas-02.docx | 2dc97ef547f5213a2240b310a100e18c1355fcd199a4f64bd0024179dd9817bc |
| m3c-service-01.docx | 93a9d503b861b8bd73df6205f25d865b41e00067956918a30bea00b8749b4bab |
| m3c-service-02.docx | 0bf6bdfc5c51710f677661aa75953f955d1346736c57f8f2d4beaeabe5a70101 |
| m3c-supply-01.pdf | 594fe8b82bfbb5cbabcb836e57a05a211b169fb91b8f76bf42f7aa418357164b |
| m3c-supply-02.pdf | 8d61a64a2aa0eec79a17b360b7f5f297493807e60dc996938a7cdbba75c478be |

Code state the freeze was verified against: repo HEAD `0e97b68`
(Merge PR #2, work/m3b-r2), branch `work/m3c`, with workstream C's
in-progress uncommitted changes to `backend/app/services/extraction.py`
(md5 `db7d70381caca41e1bcf7e73a32ad8f3`, layout paragraph breaks)
and `backend/app/services/segmentation.py` (md5
`d32cfceb17c5920021ec0e791e3328d4`, `m2c-rules-3` active) and the
unchanged `backend/app/services/risk_rules.py` (md5
`27b87832cbcf755681be0483f1842502`, `m3b-rules-3`). If those files
change after this freeze, the corpus must be re-verified by
regeneration (the generator asserts) and a DEV harness re-run
before any TEST evaluation.

## 15. Gate versions

- Rule set authored against and evaluated: `m3b-rules-3`
  (installed `risk_rules.RULE_SET_VERSION`).
- Classifier evaluated by default: `m2c-rules-3` (installed ACTIVE
  classifier version; docs/m3/28). Selectable: `m2c-rules-2`
  (preserved; the version the generator recorded the manifest's
  `segmented_label` fields and upstream-error labels against),
  `m2c-rules-1`, `m2a-rules-2` (all registered).
- Taxonomy v0.2, rubric v0.1, manifest schema 0.2, generator v1.0.
- Gate command (coordinator only, run from `backend/`):
  `PACTSCOPE_RUN_M3C_EVAL=1 PACTSCOPE_M3C_CLASSIFIER_VERSION=m2c-rules-3 PACTSCOPE_M3C_RULE_VERSION=m3b-rules-3 backend/.venv/bin/python -m pytest tests/evaluation/test_m3c_eval.py -q`

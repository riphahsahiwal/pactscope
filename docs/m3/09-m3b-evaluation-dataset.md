# M3-B risk evaluation dataset `m3b-eval-1`

**Status: FROZEN 2026-11-20.** The dataset is complete and frozen.
Nothing in it changes after this date except a genuine manifest error,
fixed with a dated note here *before* the coordinator's evaluation
runs — never after seeing evaluation scores.

**Plain summary.** Twelve synthetic Singapore contracts (six for
development, six held out for final evaluation) carry 265 gold-labelled
clauses, 173 gold risk annotations and 165 hard negatives across the
ten active risk categories. Every support target the founder set is
met: at least 10 positives and 10 hard negatives per active category
in TEST, at least 5 + 5 in DEV. Four upstream-error cases are verified
on the real segmenter. No rule code was run or imported to produce any
gold annotation.

## 1. Voice (the fifth voice)

Singapore parties, SGD amounts, 2028 dates, Singapore governing law.
The drafter's voice is formal and defined-term-heavy: the operative
verb is "shall", defined terms are capitalised ("Confidential
Information", "the Services", "the Term"), cross-references read
"Clause 4.2" / "Schedule 3", and schedules are numbered. All parties,
terms, amounts, dates and clause bodies are invented fresh; no text is
copied from any M2 generator or corpus, and no earlier corpus's failing
clause is copied verbatim.

## 2. Contract inventory

Two contracts of each type — one DEV, one TEST. Splits are by
CONTRACT, never by clause rows (AGENTS.md rule 12).

| Contract | Type | Kind | Split | Clauses | Annotations | Hard negatives | Pages |
| --- | --- | --- | --- | --- | --- | --- | --- |
| m3b-nda-01 | nda | pdf | dev | 18 | 15 | 9 | 2 |
| m3b-service-01 | service | docx | dev | 17 | 7 | 10 | 1 |
| m3b-supply-01 | supply | pdf | dev | 21 | 14 | 13 | 3 |
| m3b-saas-01 | saas | docx | dev | 19 | 9 | 11 | 1 |
| m3b-franchise-01 | franchise | pdf | dev | 19 | 14 | 10 | 3 |
| m3b-distribution-01 | distribution | docx | dev | 18 | 9 | 11 | 1 |
| **DEV total** | | | | **112** | **68** | **64** | |
| m3b-nda-02 | nda | pdf | test | 21 | 16 | 12 | 3 |
| m3b-service-02 | service | pdf | test | 24 | 17 | 16 | 3 |
| m3b-supply-02 | supply | docx | test | 22 | 13 | 15 | 1 |
| m3b-saas-02 | saas | pdf | test | 29 | 19 | 15 | 4 |
| m3b-franchise-02 | franchise | docx | test | 28 | 17 | 22 | 1 |
| m3b-distribution-02 | distribution | pdf | test | 29 | 23 | 21 | 4 |
| **TEST total** | | | | **153** | **105** | **101** | |
| **Dataset total** | | | | **265** | **173** | **165** | |

**Why contracts run 17–29 clauses, not ~15.** The founder's §5
support targets (10 positives + 10 hard negatives per active category
across six TEST contracts) force dense contracts: a single clause can
host at most one positive per category, so reaching ten positives per
category needs many dirty clauses per contract. The support targets
govern over the ~15-clause aim.

**Files.** Generator: `scripts/generate-m3b-eval-dataset.py`.
Fixtures + manifest: `backend/tests/fixtures/m3b-eval/` (one file per
contract plus `manifest.json`). Integrity test:
`backend/tests/evaluation/test_m3b_dataset.py`.

## 3. Support table (positives / hard negatives)

Targets: TEST 10 / 10, DEV 5 / 5 per active category (founder §5).
All targets met; no category is short, so nothing is inconclusive
on support grounds.

| Category | DEV | TEST |
| --- | --- | --- |
| liability_cap | 9 / 7 | 13 / 10 |
| indemnity_scope | 9 / 6 | 10 / 10 |
| termination_rights | 7 / 11 | 10 / 10 |
| auto_renewal | 6 / 7 | 10 / 10 |
| payment_terms | 7 / 6 | 10 / 10 |
| confidentiality_survival | 6 / 5 | 10 / 11 |
| ip_ownership | 6 / 7 | 10 / 10 |
| governing_law | 6 / 5 | 10 / 10 |
| limitation_period | 7 / 5 | 12 / 10 |
| change_of_control | 5 / 5 | 10 / 10 |

(The generator's support report is the authority for this table, and
the integrity test asserts every cell against its target.)

Counting rule: one gold annotation per (category, clause-id-set) per
contract — two annotations with the same category and the same clause
set would be indistinguishable to the adjudicator (design §9.2), so
single-span rules sharing a clause yield only one positive per clause.
Severity is the review-priority label of the firing rule: gold uses
critical (4 annotations — the LC-04 critical combinations), high (71),
medium (52) and low (46). `informational` and `unrated` occur in no
m3b-rules-1 rule and are unused in gold.

## 4. Coverage gaps (dormant categories)

- `missing_provision` — DORMANT in M3-B (no reviewed playbook
  exists). No gold annotations for it anywhere. Recorded as a
  coverage gap on every contract in spirit and explicitly on
  m3b-distribution-01.
- `m3b-governing_law-01` (absence rule) — DORMANT (the M3-A evidence
  verifier has no absence support). No gold annotation for it.
- **m3b-distribution-01 has no governing-law clause at all.** Its
  missing governing law is recorded in the manifest as a
  `coverage_gap` ("governing_law-01 dormant: absence not evaluated"),
  NOT as a gold annotation.

## 5. Known upstream-error cases (verified, not invented)

Four cases, two per split, each verified by running the real
`m2c-rules-1` segmenter on the full fixture; the generator asserts
each one on every run and fails loudly if the segmenter ever labels
one correctly.

| Contract | Clause | Gold label | Segmenter label | Effect |
| --- | --- | --- | --- | --- |
| m3b-service-01 (DEV) | c02 (Clause 4.1, "Term") | renewal | term | Auto-renewal rules miss it end-to-end |
| m3b-supply-01 (DEV) | c02 (Clause 5.1, "Delivery and Payment") | delivery | payment | Payment rules fire on a delivery span |
| m3b-service-02 (TEST) | c02 (Clause 4.1, "Term") | renewal | term | Auto-renewal rules miss it end-to-end |
| m3b-supply-02 (TEST) | c02 (Clause 5.1, "Delivery and Payment") | delivery | payment | Payment rules fire on a delivery span |

Each case is also recorded as a hard negative for the category the
wrong label would fire (payment_terms on the delivery spans), so the
evaluator can tell a deliberate-hard-negative hit from an accidental
one. The two renewal wordings differ from each other, and the two
delivery wordings differ from each other; neither pair is copied
verbatim from the other.

Note: the T3 delivery case only mislabels with the heading
"Delivery and Payment". An earlier draft headed "Delivery and
Charges" segmented correctly as `delivery` and was reworded during
authoring (see §8).

## 6. Known-weak structures included

Deliberately authored, independently (no M2 failing clause copied
verbatim):

- Blended spans: warranty promise + cap sentence (m3b-franchise-02,
  m3b-distribution-02).
- `term`+`renewal` spans: the two renewal-as-term upstream errors (§5).
- Force-majeure spans with an ending right (every contract with a
  force-majeure clause; recorded as hard negatives for
  termination_rights).
- Survival listings that also state the duty, and survival listings
  that name the governing-law clause (hard negatives for
  confidentiality_survival and governing_law).
- Milestone pricing inside delivery-labelled spans (m3b-supply-01,
  m3b-distribution-02; hard negatives for payment_terms).
- Customer-list spans (confidentiality vs data_protection, G-04):
  confidentiality clauses over customer names/emails in m3b-nda-01,
  m3b-nda-02, m3b-supply-02, m3b-saas-02, m3b-franchise-02 and
  m3b-distribution-02, each with data_protection as the recorded
  rival.
- One-sided termination (TR-01 in m3b-nda-01, m3b-supply-01,
  m3b-distribution-01, m3b-nda-02, m3b-supply-02, m3b-saas-02,
  m3b-distribution-02).
- Auto-renewal with a short opt-out window (14 days in
  m3b-service-01 and m3b-supply-01, 10 days in m3b-service-02; 45
  days with no written method in m3b-distribution-02).
- Deliberately ambiguous `other` regions: one per split — the
  good-faith clause in m3b-saas-01 (DEV, c17) and in m3b-saas-02
  (TEST, c29). Both segment as `other`. Ambiguous regions are never
  forced into a category.
- Tables inside clauses: milestone-price table in m3b-supply-01
  (delivery), quarterly quantity/price table in m3b-distribution-02
  (delivery), quarterly quantities table in m3b-distribution-01
  (delivery).
- Clauses spanning PDF page breaks: m3b-supply-01 c06, m3b-service-02
  c08, m3b-saas-02 c05, m3b-distribution-02 c05 (flagged
  `span_page_break` in the generator and asserted to actually span).
- DOCX flowing-text contracts: m3b-service-01, m3b-saas-01,
  m3b-distribution-01, m3b-supply-02, m3b-franchise-02.
- Cross-clause interactions: uncapped indemnity + low cap
  (LC-03/LC-04, including the critical combination with cap below
  annual fees in m3b-supply-01, m3b-service-02, m3b-distribution-02);
  governing-law forum vs dispute-resolution forum mismatch (GL-03 in
  m3b-nda-02, m3b-service-02, m3b-supply-02); two inconsistent
  deadline numbers (LP-01 pairs in m3b-nda-01, m3b-supply-01,
  m3b-franchise-01, m3b-nda-02, m3b-service-02, m3b-supply-02,
  m3b-saas-02, m3b-franchise-02 and m3b-distribution-02).

## 7. Determinism evidence

Two consecutive regenerations produce byte-identical SHA-256s for all
13 fixture files (12 contracts + `manifest.json`). Verified by
`test_m3b_dataset_determinism` in
`backend/tests/evaluation/test_m3b_dataset.py`, which regenerates
twice in place and compares every file hash; it passes. The
determinism mechanism follows the M1/M2 generator pattern: PDF
creation dates and document IDs are pinned by length-preserving
replacement, DOCX zips are rewritten with fixed entry timestamps.

Manifest SHA-256 at freeze:
`980e622e2555a1b6dc470f09d70b95883c79a64dbfa8888b2716e731f95d8f5d`

Integrity test result at freeze:
`backend/.venv/bin/python -m pytest backend/tests/evaluation/test_m3b_dataset.py -q`
→ 2 passed. `ruff check` and `ruff format --check` pass on both owned
Python files. (Pytest must run with cwd `backend/`, as CI does; the
shared conftest resolves the `migrations` path relatively.)

## 8. Authoring corrections (2026-11-20, before freeze)

These were found and fixed while the generator was being run for the
first time, before the dataset froze. None was made after seeing any
evaluation score (no evaluation has run).

- **Hard-negative / annotation collisions (8 cases).** Several
  hard negatives were authored on clauses that turned out to be
  positives for the same category — mostly payment clauses cited by
  the PT-04 two-currency pair or the LC-04 critical triple, and
  notices clauses cited by LP-01 pairs. Each colliding hard negative
  was removed; the annotation stands. One LP hard negative in
  m3b-nda-01 was removed because the clause pair it described was
  already a gold LP-01 positive.
- **T6 termination B (2026-11-20).** The clause as first written
  contained a 30-day cure period, so the TR-04 annotation on it was
  wrong and its termination hard negative was right. The clause was
  reworded to remove the cure period, making the TR-04 annotation
  correct; the hard negative was removed.
- **T6 IP conflict (2026-11-20).** The IP-03 conflict annotation and
  the IP-01 annotation shared the same clause set; a third IP clause
  was added so IP-01 has its own clause, and the duplicate IP-01 was
  removed.
- **T3 delivery heading (2026-11-20).** Headed "Delivery and
  Charges", the segmenter labelled the span `delivery` correctly, so
  the claimed upstream error did not occur. Reworded to "Delivery
  and Payment" (with a distinct body: telegraphic transfer, payable
  in full on delivery); the segmenter now labels it `payment` and
  the generator asserts it.
- **TEST ambiguous region (2026-11-20).** The TEST split had no
  deliberately ambiguous clause. A good-faith ambiguous `other`
  clause was appended to m3b-saas-02. Its first wording ("carry out
  the purpose") segmented as `delivery`; reworded to "cooperate to
  give effect to the purpose" and it now segments as `other`, like
  its DEV counterpart.
- **TEST hard-negative shortfalls (2026-11-20).** After all
  collisions were removed, TEST was short on hard negatives for
  liability_cap (+3), payment_terms (+4), termination_rights (+1)
  and ip_ownership (+1). Added genuinely: three fee-cap sentences
  on clean payment clauses, four clean payment clauses with timing
  and late-payment consequences, one force-majeure clause (ending
  right inside it) in m3b-service-02, and one IP hard negative on
  m3b-service-02's indemnity (IP-infringement subject). No target
  was weakened and no weak example was padded in.

## 9. Manifest schema

Top level: `dataset_version: "m3b-eval-1"`, `generator_version`,
`taxonomy_version: "0.2"`, `rubric_version: "0.1"`,
`rule_set_version: "m3b-rules-1"` (the version evaluated against, for
reference only), `dataset_status` (dev = development, test =
untouched final evaluation material), `splits` (contract ids per
split), `contracts` (keyed by contract id).

Per contract: `id`, `filename`, `sha256`, `document_text_sha256`,
`split`, `contract_type`, `kind` (`pdf` / `docx`),
`numbering_scheme`, `size_bytes`, `page_count`, `clauses[]`,
`risk_annotations[]`, `hard_negatives[]`, `coverage_gaps[]`,
`upstream_errors[]`.

Per clause: `id`, `label`, `start_char`, `end_char`, `start_page`,
`end_page`, `expected_text`, `ambiguous` (bool), `segmented_label`
(the real `m2c-rules-1` label, recorded observationally),
`segmented_confidence`.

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

# M3-B Rules Implementation — `m3b-rules-2` (`backend/app/services/risk_rules.py`)

**Status:** IMPLEMENTED, local only, uncommitted (coordinator commits).
**Rule-set version:** `m3b-rules-2` (M3-B-R1 heading-interface fix;
`m3b-rules-1` was the M3-B version — see §6 and `docs/m3/16`) · **Taxonomy:** v0.2 · **Rubric:** v0.1.

**M3-B-R2 note (2026-11-20):** the active rule-set version is now `m3b-rules-3` and the active classifier version is `m2c-rules-2` — see §15 and `docs/m3/21`. The header above is the M3-B-R1 record.
**Files owned by this workstream:** `backend/app/services/risk_rules.py`,
`backend/tests/unit/test_risk_rules.py`, this document.
**Design source:** `docs/m3/07-m3b-risk-design.md` (§1, §2, §3, §5, §10.5).

> Plain English: this module reads the already-segmented,
> already-classified clauses of one document version and proposes
> review prompts ("risk candidates") using fixed text patterns
> only. It writes nothing to the database, calls no API, and makes
> no legal judgement. Every candidate names the exact clause span(s)
> it came from; when a rule cannot decide cleanly it abstains and
> the abstention is recorded. Nothing in this module is reviewed or
> approved by a qualified legal expert (D-10 OPEN); its output is
> provisional review prompts for synthetic evaluation material.

## 1. Rule counts — and one count discrepancy to record

The design tables in §2.2–§2.11 list **33 rules in total**:

| Category | Rules in design |
|---|---|
| liability_cap | 4 |
| indemnity_scope | 3 |
| termination_rights | 4 |
| auto_renewal | 3 |
| payment_terms | 4 |
| confidentiality_survival | 3 |
| ip_ownership | 3 |
| governing_law | 3 (incl. -01) |
| limitation_period | 3 |
| change_of_control | 3 |
| **Total §2.2–§2.11** | **33** |

`m3b-governing_law-01` is dormant (absence candidate; no verifier
support — design §4.6.1, OQ-06 undecided), so the **active count is
32**, not 33. With the dormant `m3b-missing_provision-01` (§2.12)
the registry holds **34 entries: 32 active + 2 dormant**. The brief's
"33 active + 2 dormant = 35" over-counts by one; no rule was invented
to fill the gap. The registry test asserts the 32/2/34 counts, so a
future rule addition or dormancy change fails loudly instead of
drifting silently.

## 2. Rule registry (single source of truth)

`RULE_REGISTRY` in `risk_rules.py` is the authoritative list. Every
active rule id maps to exactly one implementation function
(`_RULE_FUNCTIONS`); dormant rules have no implementation. The
registry test asserts both directions plus per-rule reachability
(each active rule fires on its positive fixture).

| Rule id | Category | Severity | Status | Evidence spans | Thresholds | Trigger (one line) |
|---|---|---|---|---|---|---|
| m3b-liability_cap-01 | liability_cap | medium | active | 1 | — | Cap clause with no cap-amount pattern and no exclusion pattern |
| m3b-liability_cap-02 | liability_cap | low | active | 1 | — | Cap amount + exclusion naming no recognised category |
| m3b-liability_cap-03 | liability_cap | high | active | 2 | — | Uncapped indemnity + cap clause with no cross-reference to it |
| m3b-liability_cap-04 | liability_cap | critical | active | 2–3 | — | Uncapped indemnity + cap below the payment-clause fees figure, same currency |
| m3b-indemnity_scope-01 | indemnity_scope | high | active | 1 | — | Broad-trigger phrase, no limiting pattern |
| m3b-indemnity_scope-02 | indemnity_scope | high | active | 1–2 | — | No cap pattern and no cross-reference to a liability_cap clause (1 span when no cap clause exists; the absence is stated in the explanation) |
| m3b-indemnity_scope-03 | indemnity_scope | medium | active | 1 | — | One indemnified party named, no reciprocal indemnity clause |
| m3b-termination_rights-01 | termination_rights | high | active | 1 | — | Exit right named for one party only |
| m3b-termination_rights-02 | termination_rights | medium | active | 1 | — | Exit right with no notice-period or immediate-effect phrase |
| m3b-termination_rights-03 | termination_rights | medium | active | 1 | — | Exit right + consequences naming one party's payment duty only |
| m3b-termination_rights-04 | termination_rights | medium | active | 1 | — | Breach/default/insolvency trigger with no cure-period pattern |
| m3b-auto_renewal-01 | auto_renewal | high | active | 1 | — | Automatic-renewal phrase, no opt-out pattern |
| m3b-auto_renewal-02 | auto_renewal | high | active | 1 | opt_out_days = 30 | Automatic renewal + opt-out notice below 30 days |
| m3b-auto_renewal-03 | auto_renewal | low | active | 1 | — | Automatic renewal + opt-out, no written-notice method |
| m3b-payment_terms-01 | payment_terms | medium | active | 1 | — | Fee/price pattern, no timing pattern |
| m3b-payment_terms-02 | payment_terms | medium | active | 1 | — | Late-payment phrase, no consequence pattern |
| m3b-payment_terms-03 | payment_terms | low | active | 1 | — | Set-off/withholding phrase, no stated limit or condition |
| m3b-payment_terms-04 | payment_terms | medium | active | 1–2 | — | Amounts in two currency tokens, no conversion pattern (1 span when both amounts sit in one clause) |
| m3b-confidentiality_survival-01 | confidentiality_survival | medium | active | 1–2 | — | No survival pattern and no survival clause listing it |
| m3b-confidentiality_survival-02 | confidentiality_survival | low | active | 1 | survival_months = 12 | Survival duration below 1 year |
| m3b-confidentiality_survival-03 | confidentiality_survival | low | active | 1 | — | No exceptions pattern |
| m3b-ip_ownership-01 | ip_ownership | medium | active | 1 | — | Created-work ownership, no pre-existing-material pattern |
| m3b-ip_ownership-02 | ip_ownership | medium | active | 1 | — | Licence grant, no scope pattern |
| m3b-ip_ownership-03 | ip_ownership | high | active | 1–2 | — | Conflicting ownership naming both parties (1 span when both appear in one clause) |
| m3b-governing_law-01 | governing_law | medium | **dormant** | 0 | — | Absence candidate. Reason: M3-A evidence verifier has no absence support (design §4.6.1); founder has not decided OQ-06; default is dormant. |
| m3b-governing_law-02 | governing_law | low | active | 1 | — | Governing law named, no forum/jurisdiction pattern |
| m3b-governing_law-03 | governing_law | high | active | 2 | — | Governing-law forum differs from dispute-resolution forum |
| m3b-limitation_period-01 | limitation_period | high | active | 2 | — | Same deadline duty stated with two different numbers (label-agnostic; DEFINED to fire on inconsistency) |
| m3b-limitation_period-02 | limitation_period | medium | active | 2 | — | Termination notice period shorter than the notices deemed-received period |
| m3b-limitation_period-03 | limitation_period | low | active | 1 | — | Notices clause with no address/method pattern |
| m3b-change_of_control-01 | change_of_control | high | active | 1 | — | No assignment restriction and no change-of-control pattern |
| m3b-change_of_control-02 | change_of_control | medium | active | 1–2 | — | Change-of-control pattern, no exit right for the other party (2 spans when a termination clause was checked) |
| m3b-change_of_control-03 | change_of_control | low | active | 1 | — | Consent exception for group-company/buyer assignment, no notice duty |
| m3b-missing_provision-01 | missing_provision | medium | **dormant** | 0 | — | Absence candidate. Reason: no reviewed playbook chosen (design §2.12); no playbook exists, so the category is dormant by design. |

### 2.1 Thresholds (fixed in the rule definitions, OQ-05)

- `opt_out_days = 30` (`m3b-auto_renewal-02`): an opt-out notice
  below 30 days fires. Boundary-tested exactly: 29 days fires,
  30 days does not.
- `survival_months = 12` (`m3b-confidentiality_survival-02`): a
  survival duration below 1 year fires. Boundary-tested exactly:
  11 months fires, 12 months does not; 2 years does not.
- Both thresholds are recorded in the registry (`thresholds` field)
  and in the candidate explanation, which states the threshold is
  part of the rule definition — not a judgement that 30 days or
  1 year is "enough".

### 2.2 Dormancy

Dormant rules are present in the registry (with `dormant_reason`)
and have no implementation function. The dormant test feeds the
engine inputs that would trigger them if they existed and asserts
no candidate carries those rule ids.

## 3. Interface

```python
evaluate_rules(clauses, pages, *, document_version_id: UUID,
               classifier_version: str,
               taxonomy_version: str = TAXONOMY_VERSION,   # "0.2"
               rubric_version: str = RUBRIC_VERSION)       # "0.1"
    -> RuleEvaluation(candidates, abstentions)
```

- `clauses`: duck-typed objects with exactly the attributes the
  engine reads: `id`, `clause_type`, `classification_confidence`,
  `secondary_candidate`, `text_content`, `start_char`, `end_char`,
  `start_page`, `end_page`, `parent_clause_id`, `ordinal`,
  `clause_number`, `heading`. No other attribute is accessed.
  One exception, documented: `secondary_candidate` is read with
  `getattr(..., None)` because the persisted `Clause` ORM model
  has no such column (it exists only on the segmenter's rival
  record) — the engine must also work on real ORM rows, not only
  on harness fakes.
- `pages`: duck-typed objects with `page_number` and
  `extraction_quality`, used only for X-09.
- `document_version_id` / `classifier_version`: the engine
  validates them (non-empty; `classifier_version` must be a known
  classifier version, `m2a-rules-2` or `m2c-rules-1`) and raises
  `ValueError` otherwise — fail closed. The engine does not stamp
  provenance on candidates; the gate workstream does.
- `taxonomy_version` / `rubric_version`: optional keyword
  arguments defaulting to the module constants. They are not in
  the brief's signature, but the brief requires the A-07 check
  ("if the run's taxonomy/rubric version differs from the
  constants, raise ValueError"), and the check needs the run's
  versions as inputs. Adding them as optional kwargs keeps the
  required signature intact while making A-07 implementable.
  A mismatch raises `ValueError`.
- `RuleCandidate` carries `source_confidence` (the primary
  clause's `classification_confidence`), added to the brief's
  dataclass because the design (§3.3) requires the candidate to
  carry the source clause's confidence for the gate to persist.
- `RuleEvidence.role` is `"supporting_span"` for the first span
  and `"combination_span"` for the additional spans of a
  `critical` candidate; non-critical multi-span candidates use
  `"supporting_span"` throughout.
- `RULE_MODULE_HASH` is deliberately NOT computed in this module.
  The brief forbids import-time file reads, and the hash belongs
  to the analysis-run record (design §8.1.6): the gate reads the
  file bytes once and records the SHA-256. No mechanism was
  invented silently; this is the recorded decision.

### 3.1 Determinism

Same clauses + pages + versions → byte-identical output
(`repr`-compared in the test, including after reversing the input
order). Clauses are processed in ordinal order; candidates sort by
`(rule_id, evidence ordinals, title)`; abstentions by `(rule_id,
clause ordinal, reason)`; every set is sorted before iteration;
identical outcomes are deduplicated. No `random`, `time`,
network, or filesystem access anywhere in the module.

### 3.2 Evidence

Evidence is always the whole clause span: `quoted_text` is
exactly `clause.text_content`, never trimmed, never a sub-span
(tested, including a clause whose text has leading/trailing
spaces). Evidence spans are deduplicated by
`(clause_id, start_char, end_char)` before counting — the same span
cited twice counts as ONE (tested directly and via the
same-clause variants of `payment_terms-04` and `ip_ownership-03`).
A `critical` candidate with fewer than two distinct spans is
malformed: `_make_candidate` returns `None` and the caller records
an A-05 abstention. The only `critical` rule is
`m3b-liability_cap-04`, which always assembles 3 spans when it
fires, so A-05 is unreachable through `evaluate_rules` today — it
is enforced at construction time and tested there, so a future
critical rule cannot silently emit a single-span critical.

## 4. Exclusions X-01–X-10 as implemented

Applied before firing, per clause (and per second clause for
cross-clause rules, X-06). Priority order follows design §5.1.

| Exclusion | Implementation |
|---|---|
| X-01 `other` | A clause typed `other` is never read by a type-filtered rule, so it produces no outcome there. It IS observable through the label-agnostic `limitation_period-01`, which reads every clause: an `other` clause carrying a deadline pattern records an `A-01/X-01` abstention (tested). |
| X-02 low confidence | Abstain `A-01/X-02` (tested). |
| X-03 medium + rival | Abstain `A-01/X-03` when `classification_confidence` is `medium` AND `secondary_candidate` is the primary type of a different risk-rule category. Medium with no rival fires, and the candidate records `source_confidence: medium` (tested both ways; a non-rival secondary such as `warranties` also fires). |
| X-04 ambiguous region | Subsumed by X-01/X-02: the segmenter marks an ambiguous region as one `other`/low clause (`docs/m2/01` §4), so it is caught there. The engine never reads an `ambiguous` attribute — the clause-row interface it is given has none. |
| X-05 span invariant | Cannot be checked by a pure engine with no joined text. This is the persistence gate's check (design §4.3/§6.3), not the engine's. |
| X-06 second clause excluded | The second clause is chosen first (even if excluded) and then checked, so an excluded second clause produces a visible `A-01/X-0n` abstention instead of silently vanishing (tested for -03 with a low-confidence indemnity). The combination never fires on one span alone. |
| X-07 parent listing | A clause that HAS sub-clause rows (other clauses reference it as `parent_clause_id`) AND whose text still carries sub-clause listing markers (`(a)`, `(b)` …) abstains `A-01/X-07` for rules that would fire on it; the sub-clause rows are read instead (tested). |
| X-08 unparseable number | Abstain `A-01/X-08` — e.g. `liability_cap-04` with a cap stated in words only (tested). Word numbers the rules DO parse: one–nineteen, twenty–ninety, hundred, and hyphenated compounds ("twenty-one"). Anything else is unparseable, never guessed. |
| X-09 failed/needs_ocr page | Abstain `A-01/X-09` when any page the span touches has `extraction_quality` `failed` or `needs_ocr` — or when no page row was supplied for a touched page (fail closed; tested for `failed`, `needs_ocr`, and `good`). |
| X-10 missing_provision | Registry-level dormancy (see §2.2). |

## 5. Abstentions A-01–A-07 as implemented

One outcome is recorded per primary clause considered by each rule:
a firing rule produces one candidate; a non-firing rule records one
`A-02` abstention for that clause; an excluded clause records one
`A-01` abstention. Cross-clause rules anchor on the primary clause
with the smallest ordinal and take the first later partner clause
that satisfies the condition, so a pair is never emitted twice.
Consequences of this convention, recorded here so the evaluator can
rely on them:

- The abstention denominator (§5.3) is outcomes, not clauses: a
  clause considered by three rules contributes three outcomes.
- `limitation_period-01` has no single primary type. It records
  one `A-02` abstention (clause_id `None`) when at least one
  readable deadline was considered but no inconsistent pair exists,
  and records per-clause `A-01` abstentions for deadline-bearing
  excluded clauses. With no deadlines at all it records nothing.
- `A-03` (ambiguous parent/sub-clause split) and `A-04`
  (conflicting evidence) are defined in the taxonomy and accepted
  as reason codes, but no current rule emits them: X-07 covers the
  parent-split case as `A-01/X-07`, and `limitation_period-01` is
  DEFINED to fire on inconsistency, so `A-04` never applies to it
  (design §5.1). The reason-code test asserts every recorded reason
  is a known code.
- `A-05` is enforced at candidate construction (§3.2).
- `A-06` is emitted when a numeric threshold cannot be applied:
  mixed currencies in `liability_cap-04`, and a survival pattern
  with no duration number in `confidentiality_survival-02`.
- `A-07` is the `ValueError` version check (§3), not an abstention
  record — a version mismatch refuses the run, it does not produce
  abstentions.

## 6. Keyword traps, heading discipline, and pattern choices

- **Heading is a hint, body is the evidence.** Patterns match
  against `_operative_text`, which delegates to
  `app.services.risk_text.operative_text` (`docs/m3/16`): the
  matchable text is the FULL clause text, and only a genuine
  title heading is removed (short, no sentence punctuation, no
  finite verb, a small fraction of the clause, followed by a
  boundary). The segmenter's `heading` field conflates titles
  with body text — the first sentence (up to 200 chars) of a
  single-line DOCX sub-clause, or the first line of a PDF clause
  — so the M3-B unconditional strip deleted body text and lost
  17 of 20 gold true positives end-to-end (`docs/m3/14` §5.1).
  A clause whose heading says "Termination" but whose body
  states no exit right fires no termination rule (tested, and
  still enforced: the title is still stripped). A clause whose
  stored heading IS body text (a renewal sentence, a licence
  grant, a forum phrase) is matched in full (tested per shape
  in `tests/unit/test_risk_text.py`).
- **Rule-set version.** The M3-B-R1 interface fix is
  `m3b-rules-2` (`RULE_SET_VERSION` in `risk_rules.py`); the
  version is stamped on every candidate and analysis run by the
  persistence gate. `m3b-rules-1` numbers (M3-B evaluation) are
  not comparable to `m3b-rules-2` numbers without noting the
  version.
- **`term` whole-word only.** The bare `term` stem is never used;
  no rule matches `term` inside `termination`/`terminate`
  (tested: a `term` clause mentioning termination produces no
  candidates).
- **`continues for` is not a term signal** (tested).
- **`service`/`services` carry no signal.** No rule matches them.
- **`indemnity` is listed alongside the `indemnif` stem.** The
  stem is matched as `\bindemnif\w*` (a whole-word match on
  `indemnif` would never match `indemnify`); the noun `indemnity`
  is a separate literal (design §2.1).
- **Defined terms must not fire a rule on their own.** `Event`
  (a festival name), `Provider` (a defined party), and `Licensed
  Software` are tested to produce no candidate on their own.
  The `ip_ownership-02` licence-grant patterns are whole phrases
  ("grants a licence", "licence to use") — the bare `licence`
  stem is never used, so "Licensed Software" does not fire it.
- **Party names** are used ONLY for one-sidedness checks, via a
  fixed vocabulary (`the customer`, `the supplier`, `party a`,
  …). Two subtleties found during testing and fixed:
  - `indemnity_scope-03` reads the *beneficiary* ("indemnify the
    Customer"), not every party named — the actor is named in
    almost every indemnity clause, so a whole-clause party set
    made every indemnity look two-sided.
  - `termination_rights-03` reads the parties in a window around
    the consequences phrase, not the whole clause — the
    terminating party is named by the exit right, not by the
    consequences.
  Both are approximations of the design's "party-name pattern";
  the fixed vocabulary is a coverage limitation (§8).
- **Opt-out and cure-period patterns accept both word orders**
  ("give 30 days notice if it does not wish to renew" and
  "opt out by giving 30 days written notice"; "remedy within 14
  days" and "14 days to remedy"). Both are tested.
- **Forum place names** are captured case-sensitively as one or
  two capitalised words ("London", "New York") — a
  case-insensitive capture swallowed the next lowercase word
  ("London shall") and made equal forums look different.
- **Deadline duty key** (`limitation_period-01`) is the duty verb
  alone (`notify`, `give notice`, `provide notice`, `report`,
  `claim`, `raise`) followed by "within N days". Two spans with
  the same verb and different numbers fire; the same verb with
  the same number does not.
- **Currency comparison** (`liability_cap-04`, `payment_terms-04`)
  normalises `$`/dollars → USD, `£`/pounds → GBP, `€`/euros → EUR,
  PKR/rupees → PKR, so a cap in "$" and fees in "USD" compare as
  the same currency. Amounts with no currency token are ignored
  for the comparison (a number without a currency cannot satisfy
  the same-currency test).
- **Survival duration** (`confidentiality_survival-02`) is the
  first duration found in the clause, converted to months
  (days / 30, years × 12).

## 7. Known overlaps (design §1.5 G-01–G-08) — implemented as written, not resolved

Resolving overlaps is D-10's job. The engine implements the rules
as written; where both rules fire on the same fact, BOTH candidates
are produced and the double-fire is measurable (tested for G-01).

| Gap | Behaviour in this implementation |
|---|---|
| G-01 liability_cap vs indemnity_scope | Both `m3b-liability_cap-03` and `m3b-indemnity_scope-02` fire on the same uncapped indemnity (tested). `m3b-liability_cap-04` also fires when the cap is below the fees figure. |
| G-02 termination vs auto_renewal | A renewal clause is read only by `auto_renewal` rules; a `term`-labelled renewal span is invisible to them (label-first design). No deduplication is attempted. |
| G-03 payment vs limitation_period | `limitation_period-01` is deliberately label-agnostic: deadline language inside a payment clause feeds both categories (tested — the same spans feed the deadline comparison). |
| G-04 confidentiality vs data_protection | Data-handling risk has no category; `data_protection` clauses are read only as secondary inputs where a rule names them (none of the active rules' triggers read them as primary). Reported as a coverage gap, not worked around. |
| G-05 ten clause types with no category | `warranties`, `force_majeure`, `dispute_resolution` (except as secondary to governing_law), `delivery`, `definitions`, `notices` (except as deadlines/address), `entire_agreement`, `non_solicitation`, `data_protection`, `survival` (except as secondary) produce no candidates as primary subjects. Silence here is the design's coverage gap, never read as "no risk found". |
| G-06 non_solicitation | No rule reads it. Out of scope until D-10 answers. |
| G-07 governing_law vs dispute_resolution | `governing_law-03` reads `dispute_resolution` clauses as secondary; the candidate is named as a governing-law issue. |
| G-08 missing_provision | Dormant (see §2.2). |

## 8. Known blind spots (design §2 "Known constraint" notes) — read as stored, not worked around

The engine reads `clause_type` as stored and never scans raw text
to work around a label. Each blind spot below is a coverage
limitation, recorded for the evaluator:

- **B-01 blended spans.** A span that both promises and caps is
  labelled by operative effect; if it was labelled `warranties`,
  the `liability_cap` rules do not read it. The rival is carried
  in `secondary_candidate` and X-03 abstains on genuinely
  contested medium-confidence labels.
- **F-01 `term`/`renewal` mislabels.** A renewal span labelled
  `term` is invisible to the `auto_renewal` rules. The evaluation
  must report renewal-rule recall against gold `renewal` clauses
  separately from label accuracy (design §2.5).
- **B-03/F-10 force-majeure ending rights.** Ending rights stated
  only inside a `force_majeure` span are not read by the
  termination rules.
- **B-04/F-09 survival listings.** A confidentiality duty stated
  only inside a `survival`-labelled listing span is read as
  `survival`, not `confidentiality`; the rules read each by its
  label.
- **B-07 milestone pricing.** Milestone pricing inside a
  `delivery`-labelled span is not read by the payment rules.
- **Party-name vocabulary.** One-sidedness checks
  (`termination_rights-01`, `indemnity_scope-03`,
  `ip_ownership-03`) recognise only the fixed party vocabulary in
  §6. A contract that names its parties only as "Alpha Ltd" /
  "Beta Inc" (no generic role phrase) yields A-02 abstentions for
  those rules, not candidates. This is the largest known recall
  limitation of the current rules and should be measured by the
  dataset workstream, not patched by guessing at capitalised names.
- **Number parsing.** Amounts in words beyond the recognised word
  numbers (§4, X-08) and durations with no number abstain rather
  than being guessed.

## 9. Cautious language (design §10.5)

Every title and explanation is generated from a fixed template per
rule, stored next to that rule's patterns in the code. Templates:

- Title: `Potential issue: <plain words>` (e.g. "Potential issue:
  liability cap wording appears unclear").
- Explanation: `This clause appears to <observed pattern>. Review
  priority: <severity>. <reason>` — the reason names the matched
  pattern (a rule phrase and, where the trigger is numeric, the
  extracted number), never a legal conclusion.
- Severity is always shown with the word "priority" attached.
- No candidate string contains any forbidden phrase
  (`FORBIDDEN_PHRASES` in the module: `illegal`, `unlawful`,
  `void`, `unenforceable`, `non-compliant`, `compliant`,
  `legally safe`, `breach of the law`, and morphological variants
  — `illegally`, `illegality`, `unlawfully`, `noncompliant`,
  `breaches/breaching the law`). The unit test generates
  candidates over the full positive-fixture set and checks every
  title, explanation, and severity rationale with
  `contains_forbidden_phrase` (word-boundary match). The engine
  produces no empty-result string ("No risks found" never
  appears); empty states belong to the API/UI workstream.

## 10. Verification evidence

Commands run from `backend/` (venv `backend/.venv`, `TMPDIR` under
the project — `/tmp` is a 512 MB tmpfs):

```
.venv/bin/ruff check app/services/risk_rules.py tests/unit/test_risk_rules.py
.venv/bin/ruff format --check app/services/risk_rules.py tests/unit/test_risk_rules.py
.venv/bin/mypy app/services/risk_rules.py
TMPDIR=.../.tmp .venv/bin/python -m pytest tests/unit/test_risk_rules.py -q
TMPDIR=.../.tmp .venv/bin/python -m pytest tests/unit -q
grep -rn "sqlalchemy\|Session" app/services/risk_rules.py   # no matches
```

Results at handover:

- `ruff check`: clean on both files.
- `ruff format --check`: clean on both files.
- `mypy` (CI runs with `disallow_untyped_defs`): clean on
  `risk_rules.py` — every function typed.
- `pytest tests/unit/test_risk_rules.py`: **66 passed**.
- `pytest tests/unit` (full unit suite, regression check):
  **211 passed** (66 new + 145 pre-existing), 0 failed.
- Import test: `risk_rules` imports with no DB/session imports
  (grep returns nothing); it imports no `app.services.evidence`
  and no DB module. Stdlib only (`re`, `unicodedata`,
  `dataclasses`, `collections.abc`, `typing`, `uuid`).
- Determinism: `evaluate_rules` run twice on the same inputs
  (and on reversed input order) gives byte-identical `repr`
  output (tested).
- Registry test: 32 active rules each fire on their positive
  fixture; both dormant rules never fire; thresholds asserted at
  exact boundaries (29/30 days; 11/12 months).

Test coverage by area (66 tests): registry/interface (5),
fail-closed validation (5), per-rule positive + negative (32
rules, one test each plus extras for -02/-03/-04 variants and
thresholds), exclusions X-01/X-02/X-03/X-06/X-07/X-08/X-09 (9),
critical/dedup/determinism/cautious-language/evidence-shape (7),
keyword traps (5), overlaps (2), reason-code validity (1).

## 11. What this workstream did NOT do (for the coordinator)

- No migration, model, API, repository, schema, frontend, or
  dataset change. No change to `analysis.py` or any other service.
- No persistence gate (§6), no evidence verification call, no
  analysis-run record, no `RULE_MODULE_HASH` computation — the
  gate workstream records the module hash from the file bytes
  (see §3).
- No evaluation harness, no gold dataset, no precision/recall
  measurement. The dataset workstream should note the fixed
  party-name vocabulary (§8) and the deadline duty-key choice
  (§6) when authoring gold annotations.
- No commit. HEAD verified as `0f23572` before starting; branch
  `main`; `git status` shows only the three new files.

## 12. Open items / decisions for the founder or D-10 (not resolved here)

1. **Rule count** (§1): the brief's "33 active" over-counts the
   design's 33 rules in §2.2–§2.11 by one (32 active after the
   dormant governing_law-01). Confirm the 32/2/34 registry is the
   intended count.
2. **Thresholds** (§2.1, OQ-05): 30 days and 12 months are fixed
   rule parameters, not judgements. Founder/D-10 to confirm.
3. **Absence rules** (§2.2, OQ-06): governing_law-01 and
   missing_provision-01 stay dormant until the verifier supports
   absence verification and (for missing_provision) a reviewed
   playbook is chosen.
4. **G-01–G-08 overlaps** (§7) and **B-01–B-10/F-01–F-11 blind
   spots** (§8): unresolved by design; D-10 answers them.
5. **A-07 interface note** (§3): `taxonomy_version` /
   `rubric_version` were added as optional kwargs so the A-07
   check is implementable. If the gate workstream prefers the
   check to live only in the gate, it may call
   `evaluate_rules` with the defaults and enforce versions
   itself — the engine's check is additive, not load-bearing.

## 13. M3-B-R1 pattern-gap fixes — workstream C (2026-11-20)

Rule-set version stays `m3b-rules-2`. Each fix below was
developed red-green (a regression test failing on the pre-fix
code first), measured on `m3b-eval-1` DEV and on the fresh
`m3b-r1-eval-1` DEV after every group, and committed on
`work/m3b-r1` in five parts. No gold label was changed, no
threshold was moved. Full before/after numbers per group are in
`docs/m3/17-m3b-r1-pattern-fixes.md` — including a disclosure
(§17 §7) that the final full-suite run accidentally executed
the two ungated m3b TEST tests; fresh TEST never ran, and
nothing was tuned against TEST.
Final DEV numbers: `m3b-eval-1` gold 66/4/2 (P 0.943, R 0.971),
e2e 62/6/6 (P 0.912, R 0.912); `m3b-r1-eval-1` gold 78/0/0
(P 1.000, R 1.000), e2e 62/5/16 (P 0.925, R 0.795 — the e2e
FNs are upstream/segmentation, see §17).

- **Group 1 — currency audit + "days'" possessive.** `_find_amounts`
  recognises a curated set of 60 ISO 4217 codes (SGD, NZD, AUD
  and majors; codes colliding with ordinary English words — ALL,
  BOB, MAD, PEN, SOS, TOP, TRY, RON, GEL, COP, … — are excluded)
  plus spelled names ("Singapore dollars") and symbols. The cap
  fallback covers "Neither … shall exceed", "(must|may|shall
  not) exceed", "no more than", "not (be) more than". Every
  number+days+notice/duration pattern allows a possessive
  apostrophe after the unit ("90 days' written notice").
- **Group 8 — termination negation + holders (done second: Group 1
  unmasked it).** TR-01/TR-02/TR-03 use negation-aware exit-right
  detection (`_has_exit_right`: "shall have no right to end" is
  a denial, not a right). TR-01 counts exit-right *holders*
  (the party subject of an un-negated exit phrase), not all
  parties named — the other party is routinely the notice
  recipient. **Documented deviation from design §2.4 letter**
  ("one party-name pattern present, the other absent"): the
  corpora name the other party as recipient, which the letter
  misreads as two-sided. NDA role names ("the disclosing party",
  "the receiving party") join the party vocabulary. TR-03 gains
  "shall pay" as a consequence phrase and drops negated-duty
  spans ("no duty to refund") from its party window.
- **Group 2 — LP-01 deadline forms + LP-02 "after posting".**
  `_deadlines_in` gains hours (N/24 days) and months (N×30),
  the notice-period form ("giving N days' written notice"),
  the effectiveness form ("shall be effective / takes effect N
  days after it is sent"), and the notice-within form ("a
  notice … shall be given … within N days"); verb keys stay
  distinct, and renewal opt-out deadlines are excluded.
  **Documented deviations:** a "give notice" pair fires only
  period-vs-effective — two notice-period forms are different
  duties when their triggers differ (fresh franchise-01 c08
  90 days vs c10 30 days is not a pair); and an effectiveness
  period that agrees with a stated notice period is explained
  by that route and pairs with none (fresh franchise-01 c23
  effective 30 agrees with c10's 30). LP-02 recognises
  "counts as received N days after posting".
- **Group 3 — PT-01 timing + "levy".** `_TIMING_RES` gains
  month-end timing ("within 14 days after the end of each
  month") and remainder-of-period timing ("for the remainder of
  the … Subscription Period"); "levy" joins the PT-01 fee list.
- **Group 4 — PT-04 bare currency.** PT-04 compares currencies
  from amounts *and* bare mentions ("invoiced in USD", "billed
  in USD"), requiring at least one actual amount in the pair.
  **Documented deviation from design §2.6 letter** ("states an
  amount in a currency token"): gold treats a bare currency
  mention as the second currency token.
- **Group 5 — AR "notice of non-renewal".** Opt-out patterns C
  ("notice of non-renewal … N days") and D ("N days … notice of
  non-renewal") join A/B in `_OPT_OUT_RES`, used by AR-01/02/03
  alike; "continue for successive periods" joins the
  automatic-renewal phrases (same automatic extension as "shall
  renew").
- **Group 6 — CoC-01 consent adjacency + CoC-03 notice duty.**
  CoC-01 uses `_has_assignment_restriction`: the adjacent
  phrases, plus a prohibition-gated non-adjacent "consent"
  ("Neither Party may assign … without the other Party's written
  consent"), "only … with … consent" / "requires … consent" with
  intervening words, and group-only assignment ("may assign …
  to a company in the same group" with no general assignee). A
  permission to assign "without the consent" with NO prohibition
  marker is still unrestricted. CoC-03 gains "company in the
  same group" / "in the same group" vocabulary and a
  negation-aware notice duty (`_has_notice_duty`: notify, give
  notice, inform, tell(s); "need not tell" is no duty).
- **Group 7 — IS-02 reverse cross-reference (only).** IS-02
  abstains when the *cap* clause cites the indemnity clause's
  number ("The cap in this Clause 4.1 applies to the indemnity
  in Clause 5.1"), not only when the indemnity cites the cap.
  IS-03 is deliberately UNCHANGED — see §14.4.
- **Group 9 — IP-03 statement comparison.** IP-03 compares
  ownership *statements* (party + work head noun) instead of
  parties named anywhere in the clause: a denial ("the Supplier
  has no right in them") and a different work ("keeps ownership
  of its earlier templates") are not second owners. The
  same-clause branch is strict (no party-count fallback); the
  cross-clause branch falls back to the old test only when
  extraction fails on either side. "keeps ownership" joins
  IP-01's pre-existing-material patterns (the plain synonym of
  "retains ownership"). Residual limitation: the same head noun
  for different deliverables (e.g. "packaging designs" vs
  "product designs") still counts as a conflict.
- **Group 10 — IS-01 (no code change).** The quoted wording "any
  and all losses, howsoever arising" already matches the
  broad-trigger vocabulary; DEV has no IS-01 false negative, so
  no vocabulary change is derivable. A unit test proves the
  wording fires.
- **Group 11 — LP-03 guard (attempted, rejected).** The fresh
  manifest annotates the LP-03 emissions on deadline clauses as
  gold positives (upstream-error positives at e2e), so a guard
  abstaining LP-03 on deadline clauses would create false
  negatives. No guard was implemented.

## 14. Disputed cases

These are disagreements between the design, the gold
annotations, or the two corpora — recorded, not resolved by
code. No label was changed and no rule was bent to fit either
side; resolution needs a D-10 reviewer or a founder ruling.

### 14.1 CoC-02 — design vs gold scope (D-10)

Design §2.11 rule -02: an `assignment` clause whose body
contains a change-of-control pattern AND "no exit-right pattern
for the other party ('may end', 'may terminate' + '30 days' /
a notice pattern) in the same span or in a `termination` clause
of the same version". The implementation follows the design's
letter: a general termination clause in the same version
containing "may end" counts as the exit right.

Gold wants a CoC-*specific* exit — an exit right that answers
the change of control itself. The two DEV cases
(`m3b-service-01-c15`, `m3b-franchise-01-c16`: "If the
Customer's/Franchisee's ownership changes, the Service
Provider/Franchisor shall be told at once, but [it] shall have
no right to end this Agreement because of the change") are gold
CoC-02 positives, and TEST adds three more of the same shape.
The implementation abstains on them because the version's
general termination clause contains "may end" — so they are
DEV gold FNs (2) and the rule is unchanged. This is a scope
question (what "exit-right pattern for the other party" means),
not a deviation: the design text and the gold author's
position genuinely disagree, and only a D-10 reviewer or the
founder can rule which reading governs.

### 14.2 Evidence-shape convention — "checked" second span

Design §2.7 (CS-01) and §2.3 (IS-02) say the evidence includes
a second span that was checked ("+ the survival span if one
exists and was checked"; IS-02 likewise). Gold annotates the
primary clause alone. Under the binding SET-equal match, the
extra span makes the key a false positive although the category
and the primary clause are right (`docs/m3/14` §6.4).

- CS-01 on (`m3b-supply-01-c12`, `m3b-supply-01-c18`); gold is
  (`c12`) alone. Still an FP after R1 (the same gold annotation
  is matched by CS-03 on (`c12`) as a TP).
- IS-02 on (`m3b-saas-01-c05`, `m3b-saas-01-c06`); gold is
  (`c06`) alone — RESOLVED by the R1 IS-02 fix (§13 Group 7),
  which abstains the rule entirely when the cap clause
  cross-references the indemnity.

Numbers are reported as measured under the SET-equal rule, not
adjusted. Whether the "checked" span belongs in evidence is a
design/gold convention question for the coordinator.

### 14.3 Suspected `governing_law-03` DEV gold omission

`m3b-service-01` (c11 + c13): governing law "The courts of
Singapore shall have exclusive jurisdiction"; dispute
resolution "either Party may refer the dispute to arbitration
in Hong Kong". The rule fires (forums differ). Gold carries no
GL-03 annotation for this pair — yet the TEST split annotates
the identical shape as GL-03 positives (Kuala Lumpur courts vs
Hong Kong arbitration; Singapore courts vs Hong Kong
arbitration, with the same permissive "may refer" wording).
The DEV gold label looks like an omission (`docs/m3/14`
§6.1.4). The label is NOT changed and the manifest is frozen;
the FP stands in the numbers.

### 14.4 IS-03 — the two corpora disagree on caps and conditions

The M3-B corpus does NOT annotate IS-03 on a capped,
third-party-only, notice-and-control indemnity
(`m3b-service-01-c09`, `m3b-supply-01-c20`: "limited to SGD
200,000 / SGD 50,000 under Clause 7.1", "provided the Customer
tells the Supplier promptly and lets the Supplier control the
defence"). The fresh corpus DOES annotate IS-03 on materially
identical clauses (`m3b-r1-service-01-c10`, `m3b-r1-saas-01-c09`,
`m3b-r1-distribution-01-c10`), with the note "The cap and
conditions on the clause do not change the one-sidedness."
Gold also annotates IS-03 on the same conditioned shape in
`m3b-saas-01-c06` (r02).

Any code change fixes one corpus and breaks the other: cap/limit
awareness in IS-03 would remove 2 M3-B FPs and create 3 fresh
FNs (plus break the `m3b-saas-01` TP). So IS-03 is unchanged in
R1, and the 2 M3-B FPs stand. This is a gold-consistency
question for the coordinator: either the M3-B annotations or the
fresh annotations (or the rule's trigger) need a ruling before
IS-03 can be "fixed" without trading corpora.

## 15. M3-B-R2 rule fixes — workstream D (2026-11-20)

Rule-set version is now **`m3b-rules-3`** (was `m3b-rules-2`).
Full record: `docs/m3/21-m3b-r2-rule-fixes.md`. Only three rules
changed — PT-04, IP-01, IP-03 — each developed red-green (25 new
unit tests in `backend/tests/unit/test_risk_rules_pt04_ip.py`,
every behaviour-change test failing on the pre-fix code first).
No TEST split was run, no gold label was changed, no threshold
was moved, no existing test was deleted or relaxed. Registry
counts unchanged (32 active / 2 dormant / 34 total); the
registry pin and the analysis-API pin were updated to `m3b-rules-3`.

- **PT-04 (currency-mismatch pairs).** The R1 defect: any two
  payment clauses whose currency sets differed fired, provided
  at least one amount appeared and neither span stated a
  conversion — no relationship between the clauses was required,
  producing three gold-level false positives on the spent R1
  TEST. `m3b-rules-3` requires positive evidence of the
  relationship — same clause, an explicit cross-reference, or
  the same payment section — AND that a currency count only
  where it is the currency of a stated payment (in a sentence
  with payment wording and no cap/limit marker; a passing
  mention or a ceiling does not count). A stated equivalence
  ("NZD 5,000, equivalent to USD 3,000") now abstains. The
  "at least one actual amount" and "no conversion pattern"
  requirements are unchanged. The fix was deliberately NOT
  tuned to the spent R1 TEST (its clause texts were not read);
  residual risk is stated in `docs/m3/21` §2.4 — two
  same-section pairs with payment-attached currencies still
  fire, so if the R1 TEST false positives turn out to be
  same-section pairs they will still fire under `m3b-rules-3`,
  and the fresh R2 TEST gate is the adjudicator. A second
  limitation: the same-section leg needs `clause_number`, so
  unnumbered clauses can only pair via an explicit
  cross-reference.
- **IP-01 / IP-03 (ownership recall).** Held-out IP gold recall
  was 0.250 (3/12) because the triggers only recognised
  "belong to" and "retains ownership". IP-01 now recognises
  plain ownership wordings ("owns", "shall/will/must own",
  "is/are/be the owner of", "is/are/be/becomes/become the
  property of"), and its pre-existing-material patterns now
  cover the bare infinitive ("retain ownership"), "retains all
  rights / title", "remains the property of", bare
  "background", and verb-qualified "before/prior to this
  agreement". IP-03 now recognises ownership transfers
  ("assigns / transfers ownership") and tells same-work
  conflicts apart from split ownership ("packaging designs" vs
  "product designs" are different work). Deliberately NOT
  added: bare "own" ("own business" is an IP-02 scope phrase)
  and bare "before this agreement" (also matches work created
  during the agreement).
- **DEV results (gold level).** Fresh DEV (`m3b-r1-eval-1`):
  identical before/after — 78/0/0 (P 1.000, R 1.000). M3-B DEV
  (`m3b-eval-1`): identical TP/FP/FN — 66/4/2 (P 0.943,
  R 0.971); the single changed outcome is
  `m3b-supply-01-c13`, where the IP-01 duplicate-key emission
  is removed (the clause states created-work ownership AND
  "shall retain ownership" of the same work, so IP-01 correctly
  abstains; the gold key is still matched by the IP-03
  same-clause candidate) — raw candidates 77 → 76,
  abstentions 186 → 187. R2 DEV (`m3b-r2-eval-1`): PT and IP
  both P/R 1.000, support 14 each. No payment-terms or IP
  recall was lost on any DEV corpus. The remaining M3-B DEV
  gaps are the known disputed cases in §14 (IS-03 ×2, GL-03 ×1,
  CS-01 ×1 FPs; CoC-02 ×2 FNs).
- **Classifier registration (coordinator follow-up, not a rule
  change).** `"m2c-rules-2"` was added to
  `KNOWN_CLASSIFIER_VERSIONS` in `risk_rules.py` (now
  `("m2a-rules-2", "m2c-rules-1", "m2c-rules-2")`) so the new
  classifier's clauses are accepted by `evaluate_rules` (A-07)
  and `run_analysis` (P-02). The analysis service reads the
  `RULE_SET_VERSION` constant, so runs are stamped
  `m3b-rules-3` automatically.

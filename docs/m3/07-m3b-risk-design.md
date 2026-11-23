# M3-B Risk-Detection Design — Deterministic Evidence-Backed Risk Candidates

**Status:** DESIGN ONLY — planning for M3-B. Nothing in this document is
implemented. No risk detection runs, no severity is scored, no table,
endpoint, migration, or rule code exists because of this document.
**M3-A scope:** this document is the M3-B design deliverable of M3-A
workstream F. M3-B itself is NOT authorised; implementation needs a
separate founder authorisation at the M3-B gate.

**Rule-set version proposed:** `m3b-rules-1` (proposed name only; the
version string is fixed when M3-B is authorised, and frozen before any
evaluation run against it — same discipline as `m2a-rules-2` /
`m2c-rules-1`, `docs/m2/01` §5/§14).

**Owner workstream:** F (M3-B design, M3-A).

**Founder authorisation:** M3-A authorised 2026-11-19 19:48 PKT
("Evidence Integrity and Risk Intelligence Foundations" — M3-B
risk-detection *design*, planning only). No M3-B implementation
authorisation exists.

> **Standing warning — read this first.** Everything this design
> builds on is **PROVISIONAL until reviewed by an appropriately
> qualified legal/domain expert. Decision D-10 (who that reviewer
> is) is still OPEN** — the founder has not named a reviewer
> (`docs/m1/09-decisions-risks.md` D-10; `docs/m2/02` §7;
> `docs/m2/05` §8). The 11 risk categories (§1) and the severity
> scale (§1.4) are restated from `docs/m1/06-taxonomy-risk-rubric.md`
> §3 exactly as drafted; their meanings are NOT changed here, and
> they must never be described as reviewed, approved, or legally
> validated. The clause taxonomy is v0.2, provisional, D-10 OPEN
> (`docs/m2/02`). A risk candidate produced under this design says
> a combination of text *appears to* deserve a reviewer's attention.
> It never says a clause is illegal, void, unenforceable, compliant,
> or safe (AGENTS.md rule 11; RULES.md §9.1). No candidate is ever
> shown on a real contract until the D-10 review of the categories,
> the severity meanings, and the evidence rules is complete and
> recorded (`docs/m2/02` §7, step 3).

## 0. Summary in plain English

M3-B will add one new pipeline step after segmentation and
classification (ARCHITECTURE.md §6, steps 9–11): deterministic rules
read the already-segmented, already-classified clauses of one
document version and propose **risk candidates** — review prompts,
not verdicts. Every candidate must carry at least one evidence
reference that can be re-verified mechanically against the exact
document version; a candidate whose evidence fails verification is
never stored. Rules are stdlib-only keyword/pattern/structural
conditions in the style of the `m2c-rules-1` segmenter
(`docs/m2/01` §4/§14) — no ML, no embeddings, no LLM. When a rule
cannot decide, it abstains, and the abstention is recorded and
reported, never hidden. Re-segmentation, a classifier-version change,
or a clause-boundary change invalidates affected candidates
explicitly (`STALE`); findings are never silently transferred to new
text. A qualified reviewer (D-10, still OPEN — role named, person
not named) reviews the taxonomy, the categories, and the severity
meanings before any of this touches a real contract, and human
review decisions are stored separately from machine output
(AGENTS.md rules 8, 9, 11; DATABASE.md §1).

What this document is: the implementation-ready design — categories,
rule shapes, preconditions, evidence requirements, abstention and
failure behaviour, proposed schema/API changes, evaluation
methodology, and human-review and legal-safety requirements. What it
is not: code, tests, migrations, schema, or an evaluation result.
There are no numbers in this document that claim a measured result;
every threshold or acceptance bar that would be a number is marked
PROPOSED for the founder to set (§9.4).

## Sources and dependencies

| Source | What this design takes from it |
|---|---|
| `docs/m1/06-taxonomy-risk-rubric.md` §3 | The 11 risk categories + severity scale (§1). Restated, not changed. |
| `docs/m2/02-taxonomy-annotation.md` (v0.2) | Clause-type definitions, inclusion/exclusion criteria, overlap rules (§4), confidence bands (§5.3), `other` decision (§6), review path (§7), open questions (§8). Taxonomy stays v0.2 provisional; D-10 OPEN. |
| `docs/m2/05-expert-review-package.md` | Findings F-01–F-11 + the ten §8 boundary cases (B-01–B-10). Carried into §2 as rule-design constraints, not resolved here. |
| `docs/m2/01-segmentation-design.md` | Offset coordinate system (§1: `join_pages()`, `text_content == concatenated[start_char:end_char]`), rule style (§4: weighted keyword scoring, heading tie-break, whole-word matches), versioning (§5/§14: frozen vs active versions), re-segmentation semantics (§7: delete + re-insert in one transaction), parent invariant (§13: service-layer validation, NO migration 008, stated residual). |
| `docs/m2/08-evaluation-m2c.md` | Evaluation discipline (§1.4: thresholds written BEFORE the final run; §1.5: dataset-status table; §2.5: deteriorations reported explicitly; completeness metric). |
| `docs/m2/07-tfidf-design.md` | How an experimental classifier is kept inactive and honestly reported (frozen baseline kept runnable, support < 3 reported never claimed, abstention under two rules reported separately, no rescaling of uncalibrated scores). The same discipline applies to risk rules (§9). |
| `docs/DATABASE.md` §4 | PROPOSED tables `risk_findings`, `evidence_spans`, `finding_evidence`, `review_decisions`, `analysis_runs`, `playbooks`/`playbook_rules`. Built on, not duplicated (§8). Proposed, not implemented. |
| `docs/API.md` §5, §9, §11, §12a | Clause endpoints + `Clause` object; findings endpoints listed as "not implemented (M2+)"; finding response example; disclaimer line. |
| `docs/ARCHITECTURE.md` §6 | Pipeline steps 9–11 (risk analysis → relationship analysis → evidence verification). |
| `docs/RULES.md` | §7 (ML/evaluation rules), §9 (AI boundaries — esp. §9.1, §9.2, §9.6, §9.7, §9.9), §11 (status labels). |
| `docs/AGENTS.md` | Rule 8 (findings require source provenance), rule 9 (analysis runs immutable), rule 10 (boundaries are structural facts), rule 11 (cautious language). |
| M3-A workstream C docs | `docs/m3/03-evidence-verifier.md` and `docs/m3/04` (lifecycle) **did not exist when this document was written** (checked 2026-11-19; `docs/m3/` did not exist). §4 therefore defines the evidence requirement from the `Clause` row fields + `join_pages()` reconstruction (`docs/m2/01` §1), and §7 states the invalidation requirement in the same terms, with an explicit alignment note for workstream C to reconcile when its docs land. This document does NOT edit or pre-empt C's files. |

## 1. Provisional risk categories

The 11 categories below are restated from `docs/m1/06` §3.2, with
their review question, their scope, and the clause types each one
reads. **Their meanings are unchanged.** Every category is
PROVISIONAL until the D-10 review (06 §6, step 3). Gaps and overlaps
found while restating them are recorded in §1.5 as open questions —
they are not resolved here, because resolving them would change a
legal meaning without qualified review.

### 1.1 The eleven categories

| ID | Category | Review question (06 §3.2) | Clause types read (primary → secondary) |
|---|---|---|---|
| `liability_cap` | Liability cap | Is the cap amount, scope, and carve-outs clear, and does it interact with the indemnity? | `liability_cap` → `indemnity`, `warranties` |
| `indemnity_scope` | Indemnity scope | How broad is the indemnity, who benefits, and is it capped? | `indemnity` → `liability_cap` |
| `termination_rights` | Termination rights | Can each party exit, on what notice, and with what consequences? | `termination` → `term`, `force_majeure` |
| `auto_renewal` | Auto-renewal | Does the agreement renew automatically, and is the opt-out clear and workable? | `renewal` → `term` |
| `payment_terms` | Payment terms | Are amounts, timing, late-payment consequences, and set-off rights clear? | `payment` → `delivery` (milestones), `termination` (payment on exit) |
| `confidentiality_survival` | Confidentiality survival | Does confidentiality outlive the agreement for long enough, and are the exceptions clear? | `confidentiality` → `survival`, `data_protection` |
| `ip_ownership` | IP ownership | Who owns what is created, and are licences and pre-existing rights clear? | `ip` → `confidentiality`, `warranties` |
| `governing_law` | Governing law / jurisdiction | Is the chosen law and forum clear and workable for both parties? | `governing_law` → `dispute_resolution` |
| `limitation_period` | Limitation / notice periods | Are claim and notice deadlines clear and consistent? | `notices` → `termination`, `payment`, `force_majeure`, `data_protection` (deadline-bearing spans) |
| `change_of_control` | Change of control / assignment | Can the agreement move to a new owner without consent? | `assignment` → `termination` (change-of-control exit) |
| `missing_provision` | Missing provision | Is a provision the chosen playbook expects absent? | No clause read — see §2.11. Judged ONLY against an explicitly chosen, reviewed playbook (RULES.md §9.6; 06 §3.4). |

### 1.2 What a candidate is

A candidate is a **review prompt**, not a verdict (06 §3.1). It
says: "this combination of text may deserve a reviewer's attention,
for this stated reason, at this source location." It always carries:
risk category, severity (review-priority label, §1.4), title,
explanation, the exact evidence span(s), the method that produced it
(`rule`, per DATABASE.md §4 `risk_findings.source_method`), the
rule id and rule-set version that fired, and the analysis-run
version. A candidate whose evidence cannot be verified is blocked
from persistence entirely (§6) — a stricter gate than 06 §3.1's
"blocked from the final report", because M3-A workstream C's
evidence-integrity work makes verification a precondition of
storage, not only of reporting. (If workstream C's verifier defines
a different gate, this design defers to it; see §4.6.)

### 1.3 Severity scale (provisional, restated from 06 §3.3)

Severity is a **review-priority label**, not a predicted legal-loss
probability (ARCHITECTURE.md principle 2; 06 §3.3). The scale is
unchanged:

| Severity | Meaning (review priority) | Example of use (06 §3.3) |
|---|---|---|
| `critical` | Review first; the combination of provisions may create a large or unclear exposure. | An uncapped indemnity combined with a low liability cap. |
| `high` | Review early; a material term is unclear, one-sided, or inconsistent with another clause. | Termination only for one party; an auto-renewal with a short opt-out window. |
| `medium` | Review in the normal pass; a term deserves attention but is not obviously inconsistent. | A liability cap expressed without stating what it excludes. |
| `low` | Note for completeness; a minor clarity point. | A notice clause that names a role rather than a person. |
| `informational` | Context for the reviewer; not a problem by itself. | The governing law is stated clearly. |
| `unrated` | The system could not assign a priority; a human must. | Any finding whose evidence is weak or whose category is uncertain. |

Rules carried forward from 06 §3.3, unchanged:

- Severity is never assigned by the model alone without the
  evidence that justifies it. In this design: severity is assigned
  by the deterministic rule that fired, from the evidence the rule
  matched — and the rule's severity assignment is part of the rule
  definition (§2), reviewable as text, not a learned score.
- `critical` requires at least two supporting evidence spans (a
  combination, not a single clause). A rule that would assign
  `critical` on one span is malformed and must abstain (§5).
- A finding's severity can be changed only by a reviewer decision,
  stored separately (M5; DATABASE.md `review_decisions`).

**M3-B severity is assignment, not scoring.** No numeric risk
score, no document-level score, and no "this contract is N% safe"
figure exists in this design (06 §3.4 forbids the document-level
score outright). Severity values are the six labels above, nothing
else.

### 1.4 Scope notes (what the categories do and do not cover)

- The categories cover the three corpus contract types the
  taxonomy was drafted for (NDA, service agreement, supply
  agreement — 06 Summary). Contract types outside those three
  (the M2-C corpora already include franchise, joint venture,
  SaaS, lease, manufacturing, research, sponsorship, warehousing)
  are NOT covered by any validated category meaning; a rule firing
  on such a contract is still a candidate under the same
  definitions, but its evaluation must report per-contract-type
  results separately (§9.5) and must not claim the categories were
  drafted for those types.
- Nothing jurisdiction-specific is covered. All Pakistan-focused
  analysis is out of scope until validated primary sources and
  qualified review exist (PRD §11; 06 §6, step 5). A rule must
  never encode a jurisdiction-specific judgement (e.g. "this
  non-compete is unenforceable in Pakistan") — see §2, per-rule
  out-of-scope lists.
- The categories describe *combinations and properties of text*,
  not legal conclusions. A candidate titled "uncapped indemnity"
  means "the indemnity clause as segmented contains no cap
  pattern the rules recognise" — it does not mean the indemnity
  is legally uncapped.

### 1.5 Gaps and overlaps found — open questions, NOT changes

These are recorded here so the D-10 reviewer and the founder can
see them; none is resolved by this design.

| # | Gap / overlap | Why it matters for M3-B | Who must answer |
|---|---|---|---|
| G-01 | **Overlap: `liability_cap` vs `indemnity_scope`.** Both categories read `liability_cap` + `indemnity` clauses, and the flagship `critical` example (uncapped indemnity + low cap) is a combination of the two. A single span that both caps and indemnifies (boundary B-01) can fire both categories' rules. | Without a stated rule, one span produces two candidates for the same text, inflating the candidate count and the false-positive denominator (§9). | D-10 reviewer: state whether a blended span fires one category (which one, by what test) or both, and whether the `critical` combination is one candidate with two spans or two candidates. |
| G-02 | **Overlap: `termination_rights` vs `auto_renewal`.** An auto-renewal opt-out deadline is also an exit mechanism; a renewal clause that states a duration and a renewal (finding F-01, `test-service-01-c15`) sits on the same boundary. | A renewal clause can fire both `auto_renewal` and `termination_rights` rules. The `term`/`renewal` label error that produced the single M2-A held-out error propagates directly into risk candidates. | D-10 reviewer (with F-01's answer): state the test that separates "exit" from "opt-out of renewal". |
| G-03 | **Overlap: `payment_terms` vs `limitation_period`.** Late-payment interest deadlines and claim/notice deadlines are both deadlines; a payment clause stating "interest after 14 days" is deadline-bearing text for both categories. | Same span, two categories; the per-category false-positive rates (§9) double-count one adjudication. | D-10 reviewer: state whether deadline language inside a payment clause belongs to `payment_terms`, `limitation_period`, or both. |
| G-04 | **Overlap: `confidentiality_survival` vs `data_protection`.** Boundary B-02 (a customer list is both a business asset and personal data) means a confidentiality span can also be a data-protection span; the category has no data-protection sibling, so data-handling risk has no home of its own. | Risk in data handling (breach notification, deletion, transfer) is invisible to the 11 categories unless forced into `confidentiality_survival`. | D-10 reviewer: state whether data-protection risk belongs inside `confidentiality_survival`, needs a 12th category, or is out of scope for M3-B. |
| G-05 | **Gap: no category reads `warranties`, `force_majeure`, `dispute_resolution`, `delivery`, `definitions`, `notices` (as a subject, not as deadlines), `entire_agreement`, or `non_solicitation` as primary subjects.** Ten of the 21 clause types have no dedicated risk category. | Whole classes of provision (e.g. a warranty disclaimer that removes all promises, a force majeure clause with no notice duty, a dispute clause with no workable forum) produce no candidate at all. That silence is by design of the 11-category draft, not a rule failure — but it must be reported as a coverage gap, never read as "no risk found". | Founder + D-10 reviewer: decide whether M3-B adds categories (a taxonomy/rubric change needing qualified review + a dated change log, 06 §1) or ships with the stated coverage gap and reports it. |
| G-06 | **Gap: `non_solicitation` has no category, and its scope question (B-08/F-07: non-solicitation vs non-compete, jurisdiction-sensitive) is unresolved.** | A non-compete with no time or place limit is the kind of span a reviewer would want flagged, but no category owns it. | D-10 reviewer: state whether non-compete risk belongs in an existing category, a new one, or out of scope (with the jurisdiction note from F-07). |
| G-07 | **Overlap: `governing_law` vs `dispute_resolution`.** A clause choosing arbitration in a named seat is both a forum choice and a dispute process; the category `governing_law` reads `dispute_resolution` clauses as secondary, and there is no `dispute_resolution` risk category. | A dispute clause with an unworkable process (e.g. no seat, no rules) fires `governing_law` rules only if the rule is written to read it — the category name then misdescribes the candidate. | D-10 reviewer: state the boundary, or accept the naming. |
| G-08 | **`missing_provision` has no rule shape until a playbook exists.** The category is defined only against "an explicitly chosen, reviewed playbook" (06 §3.2; RULES.md §9.6). No playbook exists, none is proposed here, and the playbooks feature is V2/deferred in PLAN.md §4. | Until a playbook is chosen and reviewed, the `missing_provision` rules MUST NOT fire — there is nothing to judge absence against. Any M3-B run that emitted a `missing_provision` candidate without a playbook would violate RULES.md §9.6. | Founder: choose (or decline) a playbook and its review; D-10 reviewer: review it. Until both happen, §2.11's rules stay dormant by design. |

## 2. Rule definitions and scope

### 2.1 Rule-shape conventions (read before the per-category rules)

Every rule in §2.2–§2.12 follows the same shape, modelled on the
`m2c-rules-1` segmenter (`docs/m2/01` §4, §14):

- **Deterministic, stdlib only.** Rules are keyword/pattern/
  structural conditions over segmented clauses: whole-word and
  stem matches (`re`, stdlib only), phrase matches, presence/
  absence of a pattern inside a span, numeric comparisons over
  numbers extracted from the span text, and cross-clause
  conditions (a second clause of a stated type in the same
  document version, found by `clause_type`). No ML, no embeddings,
  no TF-IDF, no LLM, no new dependency (RULES.md §3; ARCHITECTURE.md
  principle 10, CPU-first; `docs/m2/07` §8 boundary).
- **One rule, one category, one severity.** A rule has a stable
  id (`m3b-<category>-<nn>`), a category, a fixed severity
  assigned by the rule definition (reviewable as text), a trigger
  condition, an explicit out-of-scope list, and the clause types
  it reads. Severity is assigned by the rule, never computed from
  a score.
- **Scoring inside a rule, where needed, mirrors the segmenter:**
  a pattern that matches counts at most once per clause; a
  multi-word operative phrase weighs more than a passing mention;
  a heading match is a hint, the body is the evidence (01 §4).
  The exact weights are part of each rule's definition when M3-B
  implements it; this design fixes the *shape* (which patterns,
  which weights are 1 vs 2) and leaves the numeric calibration to
  the M3-B implementation + evaluation, with thresholds written
  before the final run (§9.3).
- **Heading is a hint, body is the evidence** (02 §3.4). A rule
  must never fire on a heading alone. A heading/body mismatch
  (heading says "Payment", body ends the agreement) is resolved
  on the body — the clause's `clause_type` is already decided on
  the body by the segmenter, and risk rules read `clause_type`
  first, text second.
- **Keyword-trap discipline (from 05 §6.3 / F-05).** Every rule's
  patterns must state the traps they avoid: `term` is a whole-word
  match (never inside `termination`/`terminate`); `continues for`
  is not a term signal; `service`/`services` carry no signal;
  `indemnity` must be listed alongside the `indemnif` stem; a
  defined term that happens to contain a keyword (e.g. the
  festival named `Event`, `Provider` as a defined party,
  `Licensed Software`) must not fire a rule on its own. Where a
  trap is known, the rule states it; where a trap is unknown, the
  rule abstains on ambiguous matches (§5) rather than guessing.
- **Cross-clause rules read `clause_type`, not raw text search.**
  A rule that needs a second clause (e.g. "indemnity + cap")
  finds it by querying the version's clause rows for the stated
  type. It never re-segments text and never searches the raw
  document for a clause the segmenter did not emit.
- **A rule never fires on a clause the segmenter did not emit.**
  Unclaimed spans (text the rules could not place — 01 §10) are
  invisible to risk rules. That is a coverage limitation, recorded
  in the run's coverage report (§9.5), not a gap the rules fill by
  scanning raw text.
- **Rule versioning.** All rules in a run share one rule-set
  version (`m3b-rules-1`, proposed). The version is recorded on
  every candidate and every abstention record, and in the analysis
  run's `model_manifest` (DATABASE.md `analysis_runs`). A rule
  change is a version bump; a rule is never silently edited
  (06 §1; 02 §5.1 discipline).

### 2.2 `liability_cap` — Liability cap

**Review question:** Is the cap amount, scope, and carve-outs clear,
and does it interact with the indemnity?

| Rule | Trigger (deterministic shape) | Severity | Evidence |
|---|---|---|---|
| `m3b-liability_cap-01` | A `liability_cap` clause whose body contains NO cap-amount pattern (a currency amount, a number + "times"/"multiple of" + fees, or a stated maximum) AND no exclusion pattern ("excludes", "does not apply to", "carve-out", "except for"). | `medium` | The `liability_cap` clause span. |
| `m3b-liability_cap-02` | A `liability_cap` clause whose body contains a cap-amount pattern AND an exclusion pattern, but the exclusion names a category the rule cannot parse (free text after "except" with no recognised category word: fees, wilful misconduct, IP, data, death/personal injury — list fixed in the rule). | `low` | The `liability_cap` clause span. |
| `m3b-liability_cap-03` | A `liability_cap` clause AND an `indemnity` clause in the same version, where the indemnity clause contains NO cap pattern of its own AND the cap clause contains no cross-reference to the indemnity (no "clause N" reference matching the indemnity's `clause_number`, no "indemnif" stem in the cap clause). | `high` | Both spans (2 spans). |
| `m3b-liability_cap-04` | A `liability_cap` clause AND an `indemnity` clause in the same version, where the indemnity clause contains no cap pattern AND the cap amount (if parseable as a number) is below the fees figure stated in a `payment` clause of the same version (numeric comparison over extracted numbers, same currency token). | `critical` | Both spans + the `payment` span if used (2–3 spans; `critical` requires ≥ 2 — §1.3). |

**Reads:** `liability_cap` (primary), `indemnity`, `payment`
(secondary, for -04's numeric comparison only).

**Explicitly OUT of scope for these rules:** whether the cap amount
is adequate, fair, or enforceable (a legal judgement, not a text
pattern); whether the cap complies with any jurisdiction's law
(PRD §11; RULES.md §9.7); carve-outs expressed only in a schedule
or attachment the segmenter did not emit as a clause; caps stated
in words the rule's amount patterns do not recognise (the rule
abstains — §5 — it does not guess a number).

**Known constraint carried from review:** boundary B-01 /
finding F-02 — a blended span that both promises and caps is
labelled by operative effect (02 §4.1) with the rival in
`secondary_candidate`. A risk rule reading `clause_type` therefore
sees only the primary label; if the blended span was labelled
`warranties`, the `liability_cap` rules do not read it. That is a
known coverage gap of the label-first design, recorded here, not
fixed by scanning raw text. If the D-10 reviewer changes the
blended-span rule (B-01 answer), the affected risk rules are
revised with a version bump.

### 2.3 `indemnity_scope` — Indemnity scope

**Review question:** How broad is the indemnity, who benefits, and
is it capped?

| Rule | Trigger | Severity | Evidence |
|---|---|---|---|
| `m3b-indemnity_scope-01` | An `indemnity` clause whose body contains a broad-trigger phrase ("any and all losses", "all claims", "howsoever arising", "whether direct or indirect") AND no limiting pattern (a stated cap, a named claim type, a "third-party claim" restriction, a notice/control condition). | `high` | The `indemnity` clause span. |
| `m3b-indemnity_scope-02` | An `indemnity` clause whose body contains no cap pattern AND no cross-reference to a `liability_cap` clause (no "clause N" reference matching a cap clause's number, no "liability" stem in the indemnity clause). | `high` | The `indemnity` span + the cap clause's span if one exists and was checked (1 span when no cap clause exists; the "no cap clause exists" fact is recorded in the candidate's explanation, not as a span). |
| `m3b-indemnity_scope-03` | An `indemnity` clause whose beneficiary pattern is one-sided as written: the indemnified party is named (party name pattern from the clause) and no reciprocal indemnity clause exists in the version (no second `indemnity` clause naming the other party). | `medium` | The `indemnity` clause span. |

**Reads:** `indemnity` (primary), `liability_cap` (secondary).

**Explicitly OUT of scope:** whether the indemnity is enforceable
or reasonable; whether the named beneficiary is the "right" party;
indemnities for IP infringement vs general loss distinguished by
anything beyond the stated claim-type words; any indemnity whose
scope is defined only by a schedule.

**Known constraint:** rule -02 and `m3b-liability_cap-03` fire on
the same underlying fact (uncapped indemnity, no cap link) from
opposite directions — this is the G-01 overlap. Until the D-10
reviewer answers G-01, both rules are specified as written and the
evaluation reports the double-fire rate (§9.5) so the overlap is
measured, not hidden.

### 2.4 `termination_rights` — Termination rights

**Review question:** Can each party exit, on what notice, and with
what consequences?

| Rule | Trigger | Severity | Evidence |
|---|---|---|---|
| `m3b-termination_rights-01` | A `termination` clause whose body names an exit right for one party only (one party-name pattern present, the other absent, and no "either party" / "both parties" phrase) AND no second `termination` clause in the version names the other party's exit right. | `high` | The `termination` clause span. |
| `m3b-termination_rights-02` | A `termination` clause whose body contains an exit right with NO notice-period pattern (a number + "days"/"months" + "notice") and no "immediate" / "with immediate effect" phrase. | `medium` | The `termination` clause span. |
| `m3b-termination_rights-03` | A `termination` clause whose body contains an exit right AND a consequences pattern ("must pay", "payment for work completed", "return of") where the consequences pattern names only one party's payment duty and no corresponding duty for the other party appears in the same span. | `medium` | The `termination` clause span. |
| `m3b-termination_rights-04` | A `termination` clause whose body contains a termination-for-breach trigger ("breach", "default", "insolvency") AND no cure-period pattern (a number + "days" + "remedy"/"cure"/"rectify"). | `medium` | The `termination` clause span. |

**Reads:** `termination` (primary), `term`, `force_majeure`
(secondary — see below).

**Explicitly OUT of scope:** whether a notice period is "enough"
(a judgement, not a pattern); whether termination for convenience
is commercially fair; ending rights stated only inside a
`force_majeure` span — those are read by the `force_majeure`
clause's own type, and the termination rules do NOT re-read a
force-majeure span as a termination clause. Boundary B-03/F-10
(the ending right inside a force majeure span) is therefore a
known blind spot of the label-first design until the reviewer
answers B-03/F-10; if the answer changes the label rule, the
risk rules follow with a version bump.

### 2.5 `auto_renewal` — Auto-renewal

**Review question:** Does the agreement renew automatically, and is
the opt-out clear and workable?

| Rule | Trigger | Severity | Evidence |
|---|---|---|---|
| `m3b-auto_renewal-01` | A `renewal` clause whose body contains an automatic-renewal phrase ("renews automatically", "automatically renewed", "shall renew") AND no opt-out pattern (a number + "days"/"months" + "notice" + "not wish to renew"/"does not wish to renew"/"opt out"). | `high` | The `renewal` clause span. |
| `m3b-auto_renewal-02` | A `renewal` clause whose body contains an automatic-renewal phrase AND an opt-out pattern whose notice number is below a fixed threshold stated in the rule (PROPOSED threshold: fewer than 30 days — the number is part of the rule definition, set before evaluation, and recorded in §9.3; it is not a legal judgement that 30 days is "enough"). | `high` | The `renewal` clause span. |
| `m3b-auto_renewal-03` | A `renewal` clause whose body contains an automatic-renewal phrase AND an opt-out pattern, but the opt-out method pattern is absent (no "in writing" / "written notice" phrase). | `low` | The `renewal` clause span. |

**Reads:** `renewal` (primary), `term` (secondary — a span that
states duration AND renewal together, finding F-01, is labelled by
operative effect; if it was labelled `term`, the renewal rules do
not read it).

**Explicitly OUT of scope:** whether the renewal period length is
reasonable; whether the opt-out window is workable in practice;
renewal by agreement (not automatic) — a renewal-only-if-agreed
span fires none of these rules.

**Known constraint:** F-01 — the `term`/`renewal` boundary
produced the single M2-A held-out error and one rival case
(`dev-service-01-c14`). A mislabelled renewal span is invisible to
these rules. The evaluation must report renewal-rule recall against
gold `renewal` clauses separately from label accuracy (§9.5), so a
labelling error is not misread as a rule error.

### 2.6 `payment_terms` — Payment terms

**Review question:** Are amounts, timing, late-payment
consequences, and set-off rights clear?

| Rule | Trigger | Severity | Evidence |
|---|---|---|---|
| `m3b-payment_terms-01` | A `payment` clause whose body contains a fee/price pattern but NO timing pattern (a number + "days" + "of receiving"/"after invoice"/"of the invoice date", or a stated date). | `medium` | The `payment` clause span. |
| `m3b-payment_terms-02` | A `payment` clause whose body contains a late-payment phrase ("late", "overdue", "fails to pay") AND no consequence pattern ("interest", "charge", "suspend", "terminate"). | `medium` | The `payment` clause span. |
| `m3b-payment_terms-03` | A `payment` clause whose body contains a set-off/withholding phrase ("set off", "set-off", "withhold", "deduct") with no stated limit or condition pattern in the same span. | `low` | The `payment` clause span. |
| `m3b-payment_terms-04` | A `payment` clause whose body states an amount in one currency token AND a second `payment` clause (or the same clause) states an amount in a different currency token, with no currency-conversion pattern in either span. | `medium` | Both spans (2 spans). |

**Reads:** `payment` (primary), `delivery` (milestone pricing —
boundary B-07/F-02: a milestone span labelled `delivery` is not
read by the payment rules), `termination` (payment-on-exit spans
are `termination` by operative effect, 02 §2.6 counterexample —
not read here).

**Explicitly OUT of scope:** whether the price is fair or the
interest rate is lawful; whether amounts are correct arithmetic;
tax treatment; milestone pricing inside a `delivery`-labelled span
(B-07 — known blind spot until the reviewer answers it).

### 2.7 `confidentiality_survival` — Confidentiality survival

**Review question:** Does confidentiality outlive the agreement for
long enough, and are the exceptions clear?

| Rule | Trigger | Severity | Evidence |
|---|---|---|---|
| `m3b-confidentiality_survival-01` | A `confidentiality` clause whose body contains NO survival/duration pattern (a number + "years"/"months" + "after" + "ends"/"terminates"/"expiry", or "survives"/"continues after") AND no `survival` clause in the version lists it (no `survival` clause whose body references the confidentiality clause's number). | `medium` | The `confidentiality` span + the `survival` span if one exists and was checked. |
| `m3b-confidentiality_survival-02` | A `confidentiality` clause whose body contains a survival pattern with a stated duration AND the duration number is below a fixed threshold stated in the rule (PROPOSED threshold: fewer than 1 year — part of the rule definition, set before evaluation; not a legal judgement). | `low` | The `confidentiality` clause span. |
| `m3b-confidentiality_survival-03` | A `confidentiality` clause whose body contains NO exceptions pattern ("does not apply", "except", "already public", "required by law", "independently developed"). | `low` | The `confidentiality` clause span. |

**Reads:** `confidentiality` (primary), `survival`,
`data_protection` (secondary — see G-04).

**Explicitly OUT of scope:** whether the survival period is "long
enough" as a legal matter (the rule checks a stated numeric
threshold, and says so in the candidate's explanation); personal-
data handling duties (breach notification, deletion, transfer —
those belong to `data_protection` spans, which have no risk
category of their own, G-04); a confidentiality duty stated only
inside a `survival`-labelled listing span (boundary B-04/F-09 —
the listing span is `survival`, the duty span is `confidentiality`;
the rules read each by its label).

### 2.8 `ip_ownership` — IP ownership

**Review question:** Who owns what is created, and are licences
and pre-existing rights clear?

| Rule | Trigger | Severity | Evidence |
|---|---|---|---|
| `m3b-ip_ownership-01` | An `ip` clause whose body contains an ownership pattern ("belongs to", "owned by", "vests in") for created work AND no ownership pattern for pre-existing material (no "pre-existing", "background IP", "retains ownership" phrase). | `medium` | The `ip` clause span. |
| `m3b-ip_ownership-02` | An `ip` clause whose body contains a licence grant ("grants a licence", "licence to use") AND no scope pattern (a stated purpose, duration, or "for the Customer's own business" / equivalent limitation phrase). | `medium` | The `ip` clause span. |
| `m3b-ip_ownership-03` | An `ip` clause whose body contains an ownership pattern for created work AND a second `ip` clause (or the same clause) contains a conflicting ownership pattern naming the other party for the same work (both parties named as owner of the same described deliverable). | `high` | Both spans (2 spans). |

**Reads:** `ip` (primary), `confidentiality`, `warranties`
(secondary — an IP-infringement promise is `warranties` or
`indemnity` by operative effect, not `ip`; the IP rules do not
re-read those spans).

**Explicitly OUT of scope:** who "should" own the work; whether a
licence is valid or adequate; trade-mark / patent specifics;
ownership stated only in a schedule.

### 2.9 `governing_law` — Governing law / jurisdiction

**Review question:** Is the chosen law and forum clear and workable
for both parties?

| Rule | Trigger | Severity | Evidence |
|---|---|---|---|
| `m3b-governing_law-01` | NO `governing_law` clause exists in the version at all (and no `dispute_resolution` clause states a governing law). | `medium` | No span exists — this is an absence candidate. See §2.11 for why absence candidates are recorded differently and what they require. |
| `m3b-governing_law-02` | A `governing_law` clause whose body names a governing law but NO forum/jurisdiction pattern ("courts of", "jurisdiction", "exclusive" / "non-exclusive"). | `low` | The `governing_law` clause span. |
| `m3b-governing_law-03` | A `governing_law` clause whose body names a forum AND a `dispute_resolution` clause in the same version names a different forum (different place-name token in the forum pattern). | `high` | Both spans (2 spans). |

**Reads:** `governing_law` (primary), `dispute_resolution`
(secondary).

**Explicitly OUT of scope:** whether the chosen law is the "right"
law for the parties; whether the forum is convenient or workable
in practice (a judgement, not a pattern); any assessment of a
jurisdiction's law (RULES.md §9.7 — no US-dominated or any
single-jurisdiction dataset is used to judge another
jurisdiction's requirements); governing law stated only in a
recital or header (not a clause — 02 §3.2, not annotated).

**Known constraint:** rule -01 is an absence candidate. Absence
is not a text pattern, and §2.11's conditions apply: it fires
only when the version has at least one segmented clause (so
"no governing law clause" is a finding about a real document,
not about an empty extraction) and it is reported as
"no governing-law clause was found in the segmented text" —
never as "the agreement has no governing law".

### 2.10 `limitation_period` — Limitation / notice periods

**Review question:** Are claim and notice deadlines clear and
consistent?

| Rule | Trigger | Severity | Evidence |
|---|---|---|---|
| `m3b-limitation_period-01` | Two deadline-bearing clauses in the same version state inconsistent numbers for the same duty: the same deadline phrase (e.g. "notify within N days" / "give notice within N days") appears with two different numbers N in two spans. | `high` | Both spans (2 spans). |
| `m3b-limitation_period-02` | A `termination` clause whose body contains a notice-period pattern for ending AND a `notices` clause in the same version states a different deemed-received period (number + "days" after sending) that would make the termination notice effective after its own deadline — numeric comparison over the two extracted numbers. | `medium` | Both spans (2 spans). |
| `m3b-limitation_period-03` | A `notices` clause whose body contains NO address/method pattern (no postal address pattern, no "email", no "post"/"hand delivery" phrase) — the notice mechanism is stated without a destination or a method. | `low` | The `notices` clause span. |

**Reads:** `notices` (primary), `termination`, `payment`,
`force_majeure`, `data_protection` (secondary — any clause type
whose span contains a deadline pattern is a candidate input for
rule -01's cross-clause comparison; the rule reads the deadline
pattern, not the label).

**Explicitly OUT of scope:** whether a deadline is "enough" time
as a legal matter; limitation periods imposed by statute (no rule
encodes a statutory period); deadlines stated only in schedules.

**Known constraint:** G-03 — deadline language inside a payment
clause is also `payment_terms` material. Rule -01's cross-clause
comparison is deliberately label-agnostic (it reads deadline
patterns wherever they appear), so the same span can feed both
`limitation_period` and `payment_terms` candidates. The evaluation
reports this double-feed rate (§9.5).

### 2.11 `change_of_control` — Change of control / assignment

**Review question:** Can the agreement move to a new owner without
consent?

| Rule | Trigger | Severity | Evidence |
|---|---|---|---|
| `m3b-change_of_control-01` | An `assignment` clause whose body contains NO restriction pattern ("without consent", "may not assign", "only with consent", "requires consent") AND no change-of-control pattern ("change of control", "ownership changes", "taken over"). | `high` | The `assignment` clause span. |
| `m3b-change_of_control-02` | An `assignment` clause whose body contains a change-of-control pattern AND no exit-right pattern for the other party ("may end", "may terminate" + "30 days" / a notice pattern) in the same span or in a `termination` clause of the same version. | `medium` | The `assignment` span + the `termination` span if one was checked. |
| `m3b-change_of_control-03` | An `assignment` clause whose body contains a consent exception ("except", "other than") that permits assignment to a group company or buyer, with no stated notice duty to the other party in the same span. | `low` | The `assignment` clause span. |

**Reads:** `assignment` (primary), `termination` (secondary).

**Explicitly OUT of scope:** whether assignment without consent is
lawful or commercially acceptable; change-of-control rights stated
only in a `termination`-labelled span (read by the termination
rules, not re-read here); assignment of IP (an `ip` matter).

### 2.12 `missing_provision` — Missing provision

**Review question:** Is a provision the chosen playbook expects
absent?

**Status of these rules: DORMANT BY DESIGN.** No rule in this
section may fire until all three conditions hold:

1. A playbook has been explicitly chosen for the document
   (DATABASE.md `playbooks` / `playbook_rules` — deferred feature,
   PLAN.md §4 V2).
2. That playbook has been reviewed by the D-10 qualified reviewer
   (RULES.md §9.6; 06 §3.4; 02 §4.3).
3. The playbook's expected-provision list names the provision type
   explicitly (a named clause type from taxonomy v0.2, not "the
   taxonomy lists this type" — 02 §4.3).

Until then, the `missing_provision` category has NO active rules,
and a run records that fact ("`missing_provision`: no playbook
chosen — category not evaluated") rather than emitting absence
candidates. This is the same rule as 02 §4.3 for annotators: an NDA
with no delivery clause is not missing a delivery clause.

When (and only when) the three conditions hold, the rule shape is:

| Rule | Trigger | Severity | Evidence |
|---|---|---|---|
| `m3b-missing_provision-01` | The chosen playbook names a clause type T as expected for this contract type, and no clause of type T exists in the version's segmented clauses. | `medium` (or the playbook's stated severity for T, if the reviewed playbook states one — the playbook's severity, not a rule invention). | No span exists. The candidate records the playbook id + version, the expected type T, and the contract type it was expected for. It is labelled as an absence candidate in every surface that shows it. |

**Reads:** no clause. It reads the playbook and the version's
clause-type inventory.

**Explicitly OUT of scope:** any absence judged without a playbook;
any absence judged against "the taxonomy lists this type";
inventing the missing text (never written, never guessed — 02 §4.3);
assigning a confidence score to an absence as if it had been
observed (02 §4.3 — a missing record has no offsets and no text
content).

**Absence candidates generally (§2.9 rule -01 and §2.12).**
Absence candidates are a distinct kind: they have no evidence span,
so they cannot pass the §4 evidence-verification gate as written.
The design resolves this by a separate rule, stated here and to be
confirmed by workstream C's verifier: an absence candidate is
persisted ONLY with (a) the playbook reference (for
`missing_provision`) or the stated inventory check (for
`governing_law` -01), (b) a `verification_status` of `verified`
meaning "the inventory check was re-run against the exact version
and confirms the absence", and (c) the `evidence_role` recorded as
`absence` (not `supporting_span`) in `finding_evidence`. If
workstream C's verifier does not support absence verification, both
absence rules stay dormant and absence candidates are not persisted
at all. The founder decides this at the M3-B gate; the default is
dormant.

## 3. Preconditions and exclusion conditions

### 3.1 Preconditions — what must be true before ANY rule may run

A risk run is refused (no rules run, no candidates produced, the
refusal recorded in the run record) unless ALL of the following hold:

| # | Precondition | How it is checked (design) | If it fails |
|---|---|---|---|
| P-01 | The document version is segmented. At least one `clauses` row exists for the version, produced by a recorded `classifier_version` (`m2a-rules-2` or `m2c-rules-1`; the active version at run time). | The run reads the version's clause rows and their `classifier_version` values; a version with zero clause rows is not segmented. | Run refused with `NOT_SEGMENTED`. No rules run. |
| P-02 | The classifier version that produced the clauses is recorded on every clause row the rules read, and is recorded in the run's `model_manifest`. | `classifier_version` is non-NULL on every clause row; the run copies it into `analysis_runs.model_manifest` alongside `rule_version`. | Run refused with `CLASSIFIER_VERSION_UNKNOWN`. A clause row with NULL `classifier_version` blocks the run (it cannot be attributed). |
| P-03 | The document version is immutable for the run's lifetime: the version's `sha256` and page rows are unchanged between segmentation and the risk run. | The run records the version's `sha256` and a page-text hash (same SHA-256 comparison as 01 §13's page-text immutability test) at run start. | If the hash differs from the segmentation-time hash, the run is refused with `VERSION_CHANGED` and the caller must re-segment first. |
| P-04 | The rule-set version is frozen and recorded. `m3b-rules-1` (or its successor) is the frozen version for the run; no rule, pattern, or threshold changed after the run started. | The run records `rule_version` in `model_manifest` and on every candidate; the rule module's hash is recorded the way 08 §2.2 records the segmenter hash. | A rule change mid-run is a new run, not an edit to the running one (AGENTS.md rule 9: runs are immutable). |
| P-05 | The taxonomy version and the risk-category version are recorded. Taxonomy v0.2 (provisional), risk rubric v0.1 draft (06 §3). | Both version strings are recorded in the run's `model_manifest` / configuration. | If either is unrecorded, the run is refused — an unattributed candidate cannot be reviewed. |
| P-06 | Tenant authorisation holds: the caller is a member of the organisation that owns the contract (same `private.is_member` boundary as the clause endpoints, 01 §6/§9). | Authorisation checked in the service layer before any clause row is read, and enforced by RLS on every table the run touches (§8). | 404 for another tenant's version (same as the clause endpoints — never reveal existence). |
| P-07 | The D-10 gate for the run's purpose: a run on synthetic evaluation material may proceed with the provisional taxonomy/rubric; a run on a real contract may proceed ONLY after the D-10 review of the categories, severity meanings, and evidence rules is complete and recorded (02 §7, step 3). | The run records its purpose (`evaluation` vs `review`) and, for `review` purpose, the D-10 review record id + date. | A `review`-purpose run without a recorded D-10 review is refused with `REVIEW_NOT_COMPLETE`. Evaluation runs are never presented as review output. |

M3-B-R2 note (2026-11-20): the active classifier version is now `m2c-rules-2` (recorded versions are `m2a-rules-2` / `m2c-rules-1` / `m2c-rules-2`; the code tuples in `segmentation.py` / `risk_rules.py` already list all three), and the active rule-set version is `m3b-rules-3` (docs/m3/21). The P-01/P-02 rows above are the M3-B-R1 record.

### 3.2 Exclusion conditions — what excludes a candidate

A rule that would otherwise fire produces NO candidate (and records
an abstention, §5) when ANY of the following holds for the clause(s)
it would read:

| # | Exclusion | Rationale |
|---|---|---|
| X-01 | The clause's `clause_type` is `other`. | `other` means "fits no type" (02 §6). A risk rule that reads an `other` clause would be guessing at its subject. |
| X-02 | The clause's `classification_confidence` is `low`. | Low confidence is the segmenter's statement of doubt (01 §4). A risk candidate built on a doubtful label inherits the doubt and presents it as a finding. The rule abstains instead. |
| X-03 | The clause's `classification_confidence` is `medium` AND the clause has a recorded `secondary_candidate` naming one of the contested triangle labels: `indemnity`, `confidentiality`, or `liability_cap`. | The label is genuinely contested toward the indemnity / confidentiality / liability-cap distinction (02 §4.1) — the distinction whose mislabelling failed the M3-C gate. Firing on a contested label risks a candidate for the wrong subject. The rule abstains and records the rival. (If the medium-confidence clause has no rival, the rule may fire — medium is not excluded by itself.) **M3-C-R1 amendment (2026-11-21, docs/m3/36):** the trigger was narrowed from "rival is any other rule family's primary type" to "rival names a triangle label". The old trigger suppressed 38 genuine findings across the three DEV corpora, all on correctly labelled clauses with routine runner-up rivals (`notices`, `term`, `payment`, `delivery`, `ip`), and redirected cross-clause pairing into 4 wrong-pair false positives; the narrowed trigger fires on DEV exactly 4 times, all on the one genuinely mislabelled clause. A `secondary_candidate` naming any other label is a routine runner-up, not a contest — see §3.3. |
| X-04 | The clause span is an ambiguous region: the segmenter marked the region ambiguous (a whole region kept as one clause, `other`/low — 01 §3) or the clause's boundary is recorded as uncertain in its notes. | An ambiguous boundary means the evidence span itself is uncertain; a candidate citing it cannot be verified cleanly (§4). |
| X-05 | The clause's evidence cannot be reconstructed: `text_content != concatenated[start_char:end_char]` for the clause's own span (the 01 §1 invariant). | The clause row itself fails the span invariant. No candidate may cite a span that does not reconstruct. The run records this as a data-integrity failure, not an abstention (§6.3). |
| X-06 | A cross-clause rule's second clause is excluded by X-01–X-05. | A combination candidate is only as sound as its weakest span. If the second span is excluded, the combination rule abstains (it does not fire on one span alone — and for `critical`, a single span is forbidden anyway, §1.3). |
| X-07 | The clause is a parent clause whose sub-clauses carry the operative content (02 §3.5/§4.2), and the rule's trigger pattern matches only the parent's heading or listing text, not a sub-clause body. | The parent's span overlaps its children; matching on the parent's listing text double-counts the children's content. Rules read the sub-clause rows, not the parent's aggregate span, for operative patterns. |
| X-08 | The rule's trigger depends on a number the rule cannot parse (an amount in words with no figure, a currency token the rule does not recognise, a duration with no number). | The rule abstains rather than guessing a number (cf. §2.2 out-of-scope). A guessed number would be an invented metric (RULES.md §9.9). |
| X-09 | The document version's extraction quality for a page the span touches is `failed` or `needs_ocr` (DATABASE.md `document_pages.extraction_quality`, migration 005). | The underlying text may be incomplete or garbled (02 §3.6: extraction-fidelity risk R-03). A candidate citing possibly-garbled text cannot be verified. |
| X-10 | The rule is `missing_provision` (or any absence rule) and no reviewed playbook is chosen (§2.12). | RULES.md §9.6. The category is dormant, not evaluated. |

### 3.3 What is NOT an exclusion

- A `medium`-confidence clause with no rival is readable (§3.2
  X-03). Medium means "fits, with some doubt recorded" (02 §5.3),
  and the doubt is carried into the candidate (the candidate
  records the source clause's confidence).
- A clause with a `secondary_candidate` naming a label outside
  the contested triangle (indemnity / confidentiality /
  liability_cap) is readable; the rival is a routine runner-up,
  not a contest (M3-C-R1, docs/m3/36 §3). The persisted rival
  stays visible on the clause (API `ClauseOut`) for the reviewer.
- A `high`-confidence clause is readable even if its boundary was
  once uncertain and later resolved — what matters is the stored
  row's confidence and span, not its history.
- The absence of a second clause is not an exclusion for
  single-span rules; it is data (e.g. `m3b-indemnity_scope-02`
  fires precisely because no cap clause exists, and says so).

## 4. Source-evidence requirements

### 4.1 The rule — stated once, applied everywhere

**Every candidate MUST carry a verifiable evidence reference. No
candidate without one is persisted. A candidate whose evidence fails
verification is never persisted (§6).**

An evidence reference is a record that names, for one span:

| Field | Meaning | Source |
|---|---|---|
| `document_version_id` | The exact immutable document version the span belongs to. | The version the run segmented (P-03). |
| `clause_id` | The clause row the span is taken from (NULL only for an absence candidate — §2.12). | `clauses.id`. |
| `start_char`, `end_char` | Character offsets in the version-level concatenated text. | The clause row's own offsets. |
| `start_page`, `end_page` | Page numbers holding the first and last characters (PDF only; NULL for DOCX — 02 §3.7, never invented). | The clause row's own page fields. |
| `quoted_text` | The exact text of the span. | MUST equal `concatenated_text[start_char:end_char]` exactly, where the concatenated text is `document_pages` joined in page order with a single `"\n"` separator — `join_pages()`, the single source of truth (`docs/m2/01` §1). |
| `verification_status` | `verified` / `failed` / `needs_review` (DATABASE.md §4 `evidence_spans`, proposed). | Set by the verifier (§4.3), never by the rule. |

This is the shape DATABASE.md §4 proposes for `evidence_spans`,
with the verification rule below added. It is defined here from
the `Clause` row fields + `join_pages()` reconstruction because
workstream C's verifier document (`docs/m3/03-evidence-verifier.md`)
**did not exist when this document was written** (§0, Sources).
The requirement is written so that C's verifier can implement
exactly this check; §4.6 records the alignment and the reconciliation
step. This document does not edit, duplicate, or pre-empt C's files.

### 4.2 What counts as evidence for a candidate

- **Single-span rules:** the evidence is the clause span itself —
  the whole clause row's `[start_char:end_char]`, not a sub-span
  the rule carves out of it. Rules do not invent sub-spans: the
  segmenter's clause boundary is the evidence boundary (AGENTS.md
  rule 10). If the operative words sit in one sentence of a long
  clause, the evidence is still the whole clause span, and the
  candidate's explanation names the operative words.
- **Cross-clause rules:** one evidence span per clause read (2
  spans for a two-clause combination; 2–3 for
  `m3b-liability_cap-04`). Each span is verified independently;
  the candidate is persisted only if ALL spans verify (§6).
- **`critical` candidates:** at least two supporting evidence
  spans (06 §3.3). A rule that would assign `critical` on one
  span is malformed (§1.3) and must abstain.
- **Absence candidates** (`m3b-governing_law-01`,
  `m3b-missing_provision-01`): no span exists. Their evidence is
  the inventory check described in §2.12 — the playbook reference
  (for `missing_provision`) or the recorded clause-type inventory
  of the exact version (for `governing_law` -01) — with
  `evidence_role` = `absence` in `finding_evidence`. They are
  persisted only if workstream C's verifier supports absence
  verification; otherwise they stay dormant (§2.12).
- **What is never evidence:** a heading alone; a paraphrase or
  summary written by the rule; text from a different document
  version; text from a schedule or attachment the segmenter did
  not emit as a clause; a span reconstructed from a different
  page join (any join other than `join_pages()`); a span whose
  `quoted_text` was edited, trimmed, or "cleaned" before storage.

### 4.3 Verification — the check itself

Before persistence, each evidence span is verified by re-running
the reconstruction the segmenter already guarantees for clauses
(01 §1, §9 — `validate_spans()`):

1. Rebuild the version's concatenated text with `join_pages()`
   from the current `document_pages` rows, in page order, single
   `"\n"` separator.
2. Slice `[start_char:end_char]` and compare byte-for-byte with
   the stored `quoted_text` (equivalently, with the clause row's
   `text_content`).
3. Check the offsets are in range (`0 <= start_char < end_char
   <= len(concatenated)`), the pages are in range, and
   `start_page`/`end_page` name the pages holding the first and
   last characters (same CHECKs as migration 007, 01 §8).
4. Check the span belongs to the run's document version
   (`document_version_id` matches the run's version) and the
   clause row exists in that version with the same
   `classifier_version` recorded at run start (P-02/P-03).
5. Check the span's clause is not excluded by §3.2 at
   verification time (re-check, because the clause rows could
   have been re-segmented between rule evaluation and
   verification — see §7).

A span passes only if all five checks pass. The result is
`verified` or `failed`; `needs_review` is reserved for a span the
verifier cannot decide mechanically (e.g. a page row whose
extraction quality changed after the run started) — and a
`needs_review` span blocks persistence exactly like a `failed`
one (§6). Verification is deterministic and content-free in its
logging: the audit event records the span id, the version id, and
the pass/fail outcome — never contract text (DATABASE.md §1;
01 §6).

### 4.4 Evidence and the viewer

A persisted candidate's evidence spans must be displayable the way
M2-C displays clauses (`docs/m2/09`, API.md §12a): exact-span
highlight in the extracted text, clause → source-page navigation.
The design requires the API to return spans in the same coordinate
system the clause panel already uses (`start_char`/`end_char` on
the joined text, `start_page`/`end_page`), so the frontend needs
no new coordinate system. No PDF text-layer highlight is claimed
for candidates (same limitation as the clause panel for DOCX).

### 4.5 Evidence retention and immutability

Evidence spans belong to the analysis run that produced them
(DATABASE.md §4: `evidence_spans.document_version_id`,
`finding_evidence` join). Runs are immutable (AGENTS.md rule 9):
a re-run creates a new run with new evidence rows; an old run's
spans are never edited to point at new text. If the underlying
clauses change, the old candidates become `STALE` (§7) — their
evidence rows are kept as the record of what was verified at the
time, and are never re-pointed.

### 4.6 Alignment with workstream C's verifier

Workstream C (M3-A) owns the evidence verifier
(`docs/m3/03-evidence-verifier.md`) and the re-segmentation /
provenance lifecycle (`docs/m3/04`). Neither document existed when
this design was written. This design therefore:

- defines the evidence requirement from first principles that C
  can implement directly (§4.1–§4.3 — the same reconstruction the
  segmenter already enforces in `validate_spans()`, so C's
  verifier and this design's requirement are the same check
  applied to a new row type);
- does NOT prescribe C's module layout, function names, or table
  changes beyond the §8 proposals, which are marked PROPOSED;
- requires one reconciliation step at M3-B authorisation: the
  M3-B implementer must confirm, in the M3-B implementation
  record, that C's verifier implements the §4.3 checks (or record
  the exact differences, with reasons, and adjust §4 by a dated
  change to this document — never silently). If C's verifier
  defines a stricter check, the stricter check governs. If C's
  verifier does not support absence verification, §2.12's absence
  rules stay dormant.
- notes the one deliberate difference from the M1 draft: 06 §3.1
  says an unverifiable finding is "blocked from the final report";
  this design blocks it from *persistence* (§6). The stricter
  gate is intentional (M3-A's evidence-integrity scope) and is
  flagged here for C and the founder to confirm or correct at the
  M3-B gate — it is a design decision, not an established rule.

### 4.6.1 Coordinator reconciliation (2026-11-19, M3-A integration)

Workstream C's verifier (`docs/m3/03-evidence-verifier.md`,
`backend/app/services/evidence.py`) now exists, so the
reconciliation this section required is done here, not deferred
to M3-B authorisation:

- **§4.3 checks 1–4: implemented exactly.** C's verifier rebuilds
  the concatenated text with `join_pages()`, compares the slice
  byte-for-byte with the claimed quotation (SHA-256 of both spans
  recorded), checks offset/page ranges, and checks version
  membership plus classifier-version match — returning `OK` /
  `INVALID_OFFSET` / `WRONG_DOCUMENT` / `WRONG_VERSION` /
  `CROSS_TENANT` / `MISSING_PAGE` / `TEXT_MISMATCH` / `STALE`.
  C's statuses map onto this design's `verification_status` as
  `OK` → `verified`, any rejection → `failed`. C's check order
  (binding first, then text) matches §4.3's ordering.
- **§4.3 check 5 (exclusion re-check): a rule-layer
  responsibility, not a verifier function.** C's verifier is
  classification-independent by design (`label_endorsed` is always
  False; the claimed clause type plays no part in any check), so
  it cannot decide whether a clause is excluded by §3.2. At M3-B
  persistence time the rule layer must re-check exclusions
  before calling the verifier — that step belongs in the M3-B
  persistence gate (§6), not in the verifier.
- **Absence verification: NOT supported by C's verifier.**
  `EvidenceReference` requires a `clause_id` and verifies a span
  that exists; there is no absence-reference shape. §2.12's
  absence rules therefore stay dormant, exactly as §4.6
  anticipated — M3-B must either add absence support to the
  verifier or keep those rules dormant.
- **`needs_review`: no verifier output for it.** C fails closed
  with a concrete rejection status; a span the verifier cannot
  decide mechanically fails rather than queuing. At M3-B,
  `needs_review` would have to be a rule-layer state (e.g. a page
  whose extraction quality changed after the run started), not a
  verifier status.
- **The stricter persistence gate (§6) stands as a design
  decision** for the founder to confirm or correct at the M3-B
  gate, as §4.6 already flagged.

## 5. Uncertainty and abstention behaviour

### 5.1 When a rule abstains

A rule abstains — produces no candidate — when it cannot decide
cleanly. The abstention triggers, in priority order:

| # | Abstention trigger | Example |
|---|---|---|
| A-01 | The clause it would read is excluded by §3.2 (X-01–X-10). | `other` clause; low-confidence clause; contested medium-confidence clause; ambiguous region; unparseable number. |
| A-02 | Insufficient signal: the trigger pattern is absent AND its absence is not itself the trigger (i.e. the rule cannot tell whether the provision is present in a form it recognises). | A `payment` clause with no fee pattern and no timing pattern — the rule cannot tell if it is a payment clause about something else or a mislabelled clause. |
| A-03 | Ambiguous structure: the span's operative effect is split across a parent and its sub-clauses, and the rule cannot attribute the pattern to one span. | A cap stated in the parent listing and the amount in a sub-clause; the rule cannot decide which span is the evidence. |
| A-04 | Conflicting evidence: two spans the rule reads state contradictory facts the rule cannot resolve (same deadline, two numbers — where the rule is not the inconsistency rule `m3b-limitation_period-01`, which is *defined* to fire on inconsistency). | Two `payment` clauses state different currencies for the same fee and the rule cannot tell which governs. |
| A-05 | A `critical` assignment would rest on one span. | Any rule whose severity logic yields `critical` with fewer than two verified spans. |
| A-06 | The rule's numeric threshold cannot be applied (unparseable number, missing currency token, mixed units). | "Fees payable in due course" — no number to compare against the 30-day threshold. |
| A-07 | The taxonomy/rubric version the rule was written against is not the version recorded for the run (P-05). | A rule written for rubric v0.1 run against a rubric v0.2 that changed a category meaning. |
| A-08 | No survival-labelled clause states a survival obligation. | A confidentiality clause's section siblings are all survival-labelled, but none of their operative text states a survival obligation — e.g. an entire-agreement clause that inherited the survival label (CS-01, `m3b-rules-4`, docs/m3/43 §6.3). |

### 5.2 What is recorded for an abstention

An abstention is a first-class run outcome, not a silent non-event.
Each abstention records (content-free — no contract text):

- `analysis_run_id`, `document_version_id`
- `rule_id` and `rule_version` (`m3b-rules-1`)
- `clause_id`(s) the rule considered (or NULL for an absence
  rule that abstained)
- `abstention_reason`: one of the A-01–A-08 codes above, plus a
  short machine-readable sub-code (e.g. `A-01/X-02` for a
  low-confidence exclusion, `A-01/X-01` for `other`)
- `candidate_category` (the category the rule would have
  produced, so per-category abstention rates are measurable)
- `created_at`

Abstention records live in the proposed `risk_rule_outcomes`
table (§8.2). They contain no contract text, no quoted spans, and
no severity — an abstention has no severity, and must never be
displayed as a `low` or `unrated` candidate. (Displaying an
abstention as an `unrated` finding would launder uncertainty into
a finding; `unrated` is a severity for a candidate that exists,
not a bucket for candidates that do not.)

### 5.3 How abstention is reported — the 03 §5.4 discipline

The reporting discipline is taken directly from `docs/m2/03` §5.4
and `docs/m2/08` §1.3/§1.4:

- **Abstention rate = abstentions ÷ all rule outcomes**
  (candidates produced + abstentions), reported per run, per
  category, and per rule. The denominator is outcomes, not
  clauses — a clause considered by three rules contributes three
  outcomes.
- **Abstention is never hidden inside accuracy.** Candidate
  accuracy / false-positive rate (§9) is computed over candidates
  only; abstentions are reported alongside, never folded into the
  numerator or denominator of the accuracy figure. A run that
  abstains on half its decisions and is right on the other half
  reports "abstention 50%, accuracy-over-candidates X" — never
  "accuracy X" alone.
- **Correct abstentions are distinguished from incorrect ones**
  in evaluation: an abstention on a gold `other`/ambiguous clause
  is correct; an abstention on a clause where the gold label says
  a candidate should have fired is a miss (it counts against
  recall, §9.3). The evaluation dataset marks both (§9.5).
- **Abstention rate has no pass/fail bar of its own in this
  design.** The M2 bars (abstention ≤ 0.25, 03 §6) were set for
  segmentation; no equivalent bar is set for risk rules here —
  the founder sets it (§9.4) after seeing the first measured
  abstention rates on synthetic material. Setting a number now
  would be inventing a metric (RULES.md §9.9; 02 §8.10 discipline).
- **Two-rule reporting (from `docs/m2/07` §5).** If a future
  risk mechanism has its own abstention threshold (e.g. an ML
  classifier's probability cut-off), its abstention rate is
  reported under BOTH its own rule and the §5.4-style rule, and
  the gap is reported, never closed by rescaling scores. The
  deterministic rules in this design have no probability threshold,
  so this applies only if a second mechanism is ever added.

### 5.4 Abstention in the user interface

Abstentions are NOT shown as findings. They are shown, if shown at
all, in a separate run-diagnostics view for the reviewer/operator:
per-category abstention counts and the reason codes, with no
contract text. A reviewer must be able to see that a category
produced zero candidates because the rules abstained (rather than
because the contract is "clean") — the run summary states, per
category: candidates produced, abstentions, and clauses read.
Silence about abstention would let "no candidates" be misread as
"no risk".

## 6. Evidence verification before persistence — the persistence gate

### 6.1 The gate, in order

For each candidate a rule produces, the service performs these
steps in one transaction, in this order. The candidate is stored
only if every step passes:

1. **Evaluate** the rule against the version's clause rows
   (preconditions P-01–P-07 already checked at run start, §3.1).
2. **Assemble** the evidence spans (§4.2) from the clause rows
   the rule read — whole clause spans, no sub-spans.
3. **Verify** every span with the §4.3 checks (reconstruction
   against `join_pages()`, range checks, version match,
   classifier-version match, exclusion re-check).
4. **Check** the severity gate: `critical` has ≥ 2 verified
   spans; any other severity has ≥ 1.
5. **Persist** the `risk_findings` row + its `evidence_spans`
   rows + `finding_evidence` join rows, in the same transaction.
6. **Audit** a content-free event (`risk.candidate_persisted`:
   run id, finding id, rule id, category, severity, span count —
   no contract text).

If step 3 or 4 fails, the candidate is NOT persisted — there is no
partial persist, no "store the candidate and mark it unverified",
and no "store the spans and drop the finding". The whole
candidate is rejected.

### 6.2 What happens on verification failure

| Item | Behaviour |
|---|---|
| The candidate | Rejected. No `risk_findings` row, no `evidence_spans` row, no `finding_evidence` row. The rejection is final for this run — the run does not retry the rule. |
| The audit event | A content-free event is written: `risk.candidate_rejected` with run id, rule id, category, span count attempted, and the verification failure code (e.g. `SPAN_MISMATCH`, `OFFSET_OUT_OF_RANGE`, `VERSION_MISMATCH`, `CLAUSE_EXCLUDED`, `CRITICAL_SINGLE_SPAN`). No contract text, no quoted span, no clause content. |
| The run record | The run's summary counts the rejection (`candidates_rejected_verification`: N). The count is reported per run and per rule, so a rule that persistently fails verification is visible. |
| The reviewer surface | Nothing. A rejected candidate never appears in any finding list, report, or reviewer queue. It is visible only in the run-diagnostics view (counts + reason codes) and the audit trail. |
| The underlying data | Untouched. Verification failure never modifies clause rows, page rows, or the document version. If the failure indicates a data-integrity problem (X-05: a clause span that does not reconstruct), the run is ALSO halted with a data-integrity error (§6.3) rather than continuing past it. |

### 6.3 Data-integrity failure vs verification failure

The two are different and are handled differently:

- **Verification failure** (a candidate's span fails §4.3):
  the candidate is rejected, the run continues with the remaining
  rules. One bad span does not poison the run.
- **Data-integrity failure** (a clause row the run read fails
  its own span invariant, X-05, or the page-text hash changed
  mid-run, P-03): the run halts immediately, no further candidates
  are evaluated, and no partial run state is presented as
  complete. The run's status is `failed` with error code
  `DATA_INTEGRITY` (content-free). The prior good run, if any,
  survives intact (same pattern as 01 §13's rollback on parent
  validation failure).

### 6.4 Why the gate is "verify first, store only on pass"

The M1 draft (06 §3.1) blocks an unverified finding from the
final report. This design blocks it from persistence because:

- a stored-but-unverified finding can leak into a report through
  any future query that forgets the report gate (the gate would
  have to be re-implemented in every reader);
- an unverified span is, by definition, not evidence — storing
  it as an `evidence_spans` row with `verification_status =
  'failed'` preserves a row that asserts a false provenance;
- the segmenter already applies the same discipline to clauses
  (01 §1/§9: a span that cannot be verified is rejected, never
  stored).

The one deliberate difference from 06 §3.1 is flagged in §4.6 for
confirmation at the M3-B gate.

## 7. Failure and invalidation states

### 7.1 The states

A persisted candidate has a lifecycle status (proposed
`candidate_status` on `risk_findings`, §8.2). The states are:

| Status | Meaning | How it is reached |
|---|---|---|
| `proposed` | The candidate was produced by a rule, its evidence verified, and it is persisted, awaiting human review. | Set at persistence (§6.1). |
| `verified` | A reviewer has looked at the candidate and its evidence and accepted it as a review prompt (decision recorded separately in `review_decisions`; the status change is a derived view, not an edit to the machine output — see §10). | Reviewer decision `accept`. |
| `rejected` | A reviewer has rejected the candidate as a review prompt. | Reviewer decision `reject`. |
| `uncertain` | A reviewer has marked the candidate uncertain. | Reviewer decision `uncertain`. |
| `stale` | The candidate's evidence is no longer valid: the underlying clauses were re-segmented, a clause boundary changed, or the classifier version changed (§7.2). The candidate is retained as a historical record and is never shown as current. | Invalidation event (§7.2). |
| `invalidated` | The candidate's evidence was found to fail re-verification (e.g. a later verification pass, or an audit query, shows the span no longer reconstructs). Distinct from `stale`: `stale` means the input changed; `invalidated` means the stored evidence itself is now shown wrong. | Re-verification failure (§7.3). |

`review_status` (DATABASE.md §4: `unreviewed` / `accepted` /
`rejected` / `edited` / `uncertain`) and `candidate_status` are
related but distinct: `review_status` records the human decision
on the candidate; `candidate_status` records the candidate's
standing against the current document state. A candidate can be
`accepted` by a reviewer and later become `stale` when the
document is re-segmented — the acceptance is history, the
staleness is current fact. Neither field is ever overwritten to
hide the other; both are kept, and the UI shows both.

### 7.2 Re-segmentation invalidates candidates — never silent transfer

This is the central lifecycle rule, aligned with workstream C's
lifecycle doc (`docs/m3/04`) — which did not exist when this
document was written, so the requirement is stated here in full
and the alignment note is in §7.5.

**Rule:** when a document version is re-segmented (01 §7: delete +
re-insert in one transaction, new clause rows with new ids), every
persisted candidate whose evidence cites a clause row of that
version becomes `stale` — in the same transaction as the
re-segmentation, or in a transaction that runs before any new risk
run on the new clause set. The staleness is recorded with:

- the re-segmentation's timestamp and the new `classifier_version`
  (if it changed);
- the reason code: `RESEGMENTED`, `BOUNDARY_CHANGED`, or
  `CLASSIFIER_VERSION_CHANGED` (see below);
- the old evidence spans retained unchanged (they are the record
  of what was verified at the time — §4.5).

**What never happens:** a candidate is never silently transferred
to the new clause rows. Even if the new segmentation produces a
clause with identical text and offsets, the old candidate does not
adopt it. The new clause set gets a NEW risk run, which produces
NEW candidates (possibly identical in content). The old candidates
stay `stale` and are excluded from every current finding list,
report, and reviewer queue. A reviewer who wants the old
candidate's substance must find it in the new run's output; the
system never asserts the two are the same finding.

**Reason codes:**

| Code | When it applies |
|---|---|
| `RESEGMENTED` | The version was re-segmented with the same classifier version and the clause set changed in any way (any clause added, removed, or re-typed). |
| `BOUNDARY_CHANGED` | A clause cited by the candidate has a different `[start_char:end_char]` in the new segmentation (same `ordinal`, different span) — including a boundary that moved by one character. Exact-boundary discipline (03 §5.1): a span off by one character is a different span. |
| `CLASSIFIER_VERSION_CHANGED` | The version was re-segmented with a different `classifier_version` (e.g. `m2a-rules-2` → `m2c-rules-1`). Even if every span is byte-identical, the attribution changed, so the old candidates are `stale` — a candidate must always name the classifier version that produced its input clauses (P-02). |
| `CLAUSE_REMOVED` | A clause cited by the candidate no longer exists in the new segmentation (no row with that `ordinal`). |
| `CLAUSE_RETYPE` | A clause cited by the candidate has a different `clause_type` in the new segmentation. The risk rule that fired on the old type may not fire on the new type; the old candidate is `stale`, not re-typed. |

A re-segmentation that produces a byte-identical clause set with
the same classifier version (the idempotency case, 01 §7) does NOT
stale candidates: identical rows excluding `id`/`created_at` mean
the evidence is unchanged. The invalidation check compares the new
clause set (by `ordinal`, `clause_type`, `start_char`, `end_char`,
`classifier_version`) against the cited rows; only a difference
stales. This comparison is deterministic and recorded in the run
record.

### 7.3 When the classifier version changes

Covered by `CLASSIFIER_VERSION_CHANGED` above, plus:

- A risk run records the classifier version of every clause row
  it read (P-02). A candidate whose recorded classifier version
  differs from the version's current clause rows is `stale` by
  definition — the check in §7.2's comparison catches it.
- A classifier-version change does not by itself re-run risk
  rules. A new risk run is a separate, explicit action (a new
  analysis run, AGENTS.md rule 9). The old candidates go `stale`
  at re-segmentation time; the new run's candidates are new rows.
- The frozen-vs-active discipline (01 §14) applies to risk rules
  too: when `m3b-rules-2` supersedes `m3b-rules-1`, the old
  version stays runnable for baselines, and candidates produced
  under each version carry their version string. A rule-version
  change does NOT stale existing candidates by itself (the input
  clauses are unchanged) — but a new run under the new rules
  produces new candidates, and the old run's candidates remain
  attached to the old run. Cross-run comparison is an evaluation
  activity (§9), not a lifecycle event.

### 7.4 When a clause boundary changes

Covered by `BOUNDARY_CHANGED` above. Two further points:

- A boundary change to a clause the candidate does NOT cite does
  not stale the candidate — unless it changes the clause's
  `ordinal` ordering in a way that moves the cited clause (an
  ordinal shift is a change to the cited row's identity for
  comparison purposes, so the comparison in §7.2 treats it as a
  difference and stales conservatively).
- A boundary change discovered outside re-segmentation (e.g. an
  audit query finds a clause span that no longer reconstructs)
  moves the candidate to `invalidated` (§7.1), not `stale`: the
  stored evidence itself is now shown wrong. `invalidated`
  candidates are excluded from all current surfaces, like `stale`
  ones, and are additionally flagged in the run-diagnostics view
  so the integrity failure is investigated rather than treated as
  routine re-segmentation.

### 7.5 Alignment with workstream C's lifecycle doc

Workstream C owns the re-segmentation / provenance lifecycle
(`docs/m3/04`). It did not exist when this document was written.
This design therefore states the full requirement here (§7.1–
§7.4) and requires the same reconciliation step as §4.6: at M3-B
authorisation, the implementer confirms C's lifecycle implements
explicit `STALE` on re-segmentation with no silent transfer (or
records the exact differences, with reasons, by a dated change to
this document). If C's lifecycle defines additional states or a
different invalidation trigger, the M3-B implementation follows
C's lifecycle and this document is updated to match — the
lifecycle doc is the authority for lifecycle, this document is
the authority for what the risk rules need from it. The
non-negotiable part, which no reconciliation may remove: **no
silent transfer of a finding to new text, ever** (M3-A
authorisation, item 4).

## 8. Proposed database and API changes

**Status of everything in this section: PROPOSED, not implemented.**
No migration exists, no table is created, no endpoint is added by
this document. Each object states whether it is new or a change to
a DATABASE.md §4 proposal, its RLS policy shape, and what migration
would create it. **Migration number: TBD.** Do NOT claim 009 — the
number is assigned when M3-B is authorised (migrations 001–007
exist; 008 was deliberately not created for the parent invariant,
01 §13, so the next number is not assumed here).

Conventions carried from the implemented migrations (01 §8,
DATABASE.md §6): RLS enabled on every table; policies use
`private.is_member` via the version→contract→organisation join
(never `auth.uid()` directly); grants to `pactscope_app`; NO UPDATE
policy where immutability is enforced by delete + re-insert or by
append-only decisions; CHECKs for value sets and offset ranges;
indexes on the query paths the API uses.

### 8.1 Proposed tables

#### 8.1.1 `risk_findings` — CHANGE (extend the DATABASE.md §4 proposal)

DATABASE.md §4 already proposes `risk_findings` with:
`id`, `analysis_run_id`, `contract_id`, `primary_clause_id`,
`risk_category`, `severity`, `title`, `explanation`,
`suggested_review_question`, `confidence`, `source_method`,
`review_status`, `created_at`.

Proposed changes (additive columns only — no proposed column is
removed or retyped):

| Column (proposed) | Type / constraint (proposed) | Why |
|---|---|---|
| `rule_id` | `TEXT NOT NULL` — e.g. `m3b-liability_cap-03` | Attribution: which rule fired. Required for per-rule false-positive rates (§9). |
| `rule_version` | `TEXT NOT NULL` — e.g. `m3b-rules-1` | Attribution + frozen/active discipline (§2.1). |
| `taxonomy_version` | `TEXT NOT NULL` — `0.2` | Which taxonomy the clause types came from. |
| `rubric_version` | `TEXT NOT NULL` — `0.1` (06 §3 draft) | Which rubric version the category/severity meanings came from. |
| `classifier_version` | `TEXT NOT NULL` — e.g. `m2c-rules-1` | Which classifier produced the input clauses (P-02). |
| `document_version_id` | `UUID NOT NULL FK → document_versions.id` | The exact version the evidence belongs to. (The §4 proposal reaches the version only via `analysis_run_id`; a direct FK makes the evidence-version check (§4.3 step 4) a single join and lets the invalidation comparison (§7.2) run without going through the run.) |
| `candidate_status` | `TEXT NOT NULL DEFAULT 'proposed'` — CHECK in (`proposed`, `verified`, `rejected`, `uncertain`, `stale`, `invalidated`) | Lifecycle state (§7.1), distinct from `review_status`. |
| `invalidation_reason` | `TEXT NULL` — CHECK in (`RESEGMENTED`, `BOUNDARY_CHANGED`, `CLASSIFIER_VERSION_CHANGED`, `CLAUSE_REMOVED`, `CLAUSE_RETYPE`) | Why a `stale` candidate went stale (§7.2). NULL unless `candidate_status = 'stale'`. |
| `evidence_verification_status` | `TEXT NOT NULL DEFAULT 'verified'` — CHECK in (`verified`, `failed`, `needs_review`) | The §4.3 outcome at persistence time. A persisted candidate is always `verified` at persistence (failed ones are never stored, §6); the column exists so a later re-verification can record `invalidated` without rewriting history. |
| `severity_rationale` | `TEXT NOT NULL` | The rule's stated reason for the severity (e.g. "two spans: uncapped indemnity + cap below fees"). Severity is never assigned without the evidence that justifies it (06 §3.3). |
| `abstention_note` | — | NOT a column. Abstentions are not findings and are not stored here (§5.2). |

Proposed CHECKs (additive): `severity` CHECK stays
(`informational`/`low`/`medium`/`high`/`critical`/`unrated`,
DATABASE.md §4); add `CHECK (severity <> 'critical' OR
(array_length of linked evidence spans) >= 2)` — enforced in the
service layer, not as a DB CHECK (the span count lives in the join
table), recorded here as a service invariant with a test, the way
01 §13 records the parent invariant as service-layer validation.

Proposed indexes (additive): `risk_findings(analysis_run_id,
severity, review_status)` (already proposed in DATABASE.md §5);
add `risk_findings(contract_id, candidate_status)` (current-
finding lists exclude `stale`/`invalidated`) and
`risk_findings(rule_id, rule_version)` (per-rule evaluation).

RLS (proposed, mirroring migration 007's clause policies):
enabled; SELECT / INSERT / DELETE policies using
`private.is_member` via the `contract_id` → `organizations` join.
NO UPDATE policy: candidates are immutable once persisted; a
reviewer decision is a new `review_decisions` row (§8.1.4), and
`candidate_status` transitions to `stale`/`invalidated` are
performed by the service layer through a dedicated, audited
invalidation path — NOT by a general UPDATE grant. (If the
implementer finds a general UPDATE policy is needed for the
invalidation path, that is a design change to record with reasons
at M3-B authorisation, not a silent addition. The no-UPDATE
default follows the clause-table precedent, 01 §8.)

#### 8.1.2 `evidence_spans` — CHANGE (extend the DATABASE.md §4 proposal)

DATABASE.md §4 already proposes `evidence_spans` with:
`id`, `document_version_id`, `clause_id`, `page_number`,
`start_char`, `end_char`, `quoted_text`, `source_kind`,
`verification_status`, `created_at`.

Proposed changes (additive):

| Column (proposed) | Type / constraint (proposed) | Why |
|---|---|---|
| `verifier_version` | `TEXT NOT NULL` — e.g. `m3a-evidence-1` (workstream C's verifier version, name TBD by C) | Attribution: which verifier version passed the span (§4.3). |
| `verified_at` | `TIMESTAMPTZ NOT NULL` | When the §4.3 checks ran. |
| `reconstruction_hash` | `CHAR(64) NULL` — SHA-256 of the concatenated version text the span was verified against | Lets a later re-verification detect that the underlying text changed, without re-reading the whole version. NULL only if C's verifier does not produce it (then re-verification re-reads the pages). |
| `rule_id` | `TEXT NULL` | Which rule's evidence this span is (denormalised for per-rule diagnostics; the authoritative link is `finding_evidence`). |

Proposed CHECKs (additive): `start_char`/`end_char` range CHECKs
mirroring migration 007 (offsets in range, `start_char <
end_char`); `verification_status` CHECK stays
(`verified`/`failed`/`needs_review`). Note the §6 consequence:
a row with `verification_status = 'failed'` should not exist for
a persisted candidate — if one ever appears, it is a bug, and the
audit query in §8.4 finds it.

RLS (proposed): enabled; SELECT / INSERT / DELETE via
`private.is_member` through `document_version_id` → contract.
NO UPDATE policy (spans are immutable; re-verification writes a
new row or updates `verification_status` only through the audited
invalidation path — same caveat as §8.1.1).

#### 8.1.3 `finding_evidence` — NO CHANGE (use the DATABASE.md §4 proposal as-is)

Composite PK `(finding_id, evidence_span_id)`, plus the proposed
`evidence_role TEXT NULL`. This design fixes the role vocabulary
(proposed): `supporting_span` (a clause span the rule read),
`absence` (an absence candidate's inventory check, §2.12),
`combination_span` (a span that only counts toward a `critical`
combination — a subset of `supporting_span`, distinguished so the
severity rationale can name which spans carried the `critical`
threshold). No new columns proposed.

RLS (proposed): enabled; SELECT / INSERT / DELETE via the finding
→ contract join. NO UPDATE policy (join rows are immutable).

#### 8.1.4 `review_decisions` — NO CHANGE (use the DATABASE.md §4 proposal as-is)

`id`, `finding_id`, `reviewer_user_id`, `decision` CHECK
(`accept`/`reject`/`edit`/`uncertain`), `reviewer_note`,
`previous_status`, `created_at`. Append-only (DATABASE.md §4).
This design adds one requirement: a decision MUST record the
finding's `candidate_status` at decision time in
`previous_status` (so a later `stale` transition does not erase
the fact that the candidate was accepted while current — §7.1).
No schema change is needed for that; it is a service rule.

RLS (proposed): enabled; SELECT / INSERT via `private.is_member`
through the finding → contract join. NO DELETE, NO UPDATE
(append-only history).

#### 8.1.5 `risk_rule_outcomes` — NEW table (proposed)

Records every rule outcome — candidates AND abstentions — so
abstention rates and per-rule diagnostics are measurable (§5, §9).
This table does not exist in DATABASE.md §4; it is new.

| Column (proposed) | Type / constraint (proposed) | Why |
|---|---|---|
| `id` | `UUID PK` | |
| `analysis_run_id` | `UUID NOT NULL FK → analysis_runs.id` | The run the outcome belongs to. |
| `document_version_id` | `UUID NOT NULL FK → document_versions.id` | The exact version evaluated. |
| `rule_id` | `TEXT NOT NULL` | Which rule was evaluated. |
| `rule_version` | `TEXT NOT NULL` | Rule-set version. |
| `clause_id` | `UUID NULL FK → clauses.id` | The clause the rule considered (NULL for absence rules). |
| `outcome` | `TEXT NOT NULL` — CHECK in (`candidate`, `abstained`, `rejected_verification`) | `candidate` = persisted; `abstained` = §5; `rejected_verification` = §6.2 (candidate produced, verification failed, not persisted). |
| `finding_id` | `UUID NULL FK → risk_findings.id` | Set only when `outcome = 'candidate'`. NULL otherwise — an abstention has no finding. |
| `candidate_category` | `TEXT NOT NULL` | The category the rule would have produced (so per-category abstention rates are measurable even when no candidate exists). |
| `abstention_reason` | `TEXT NULL` — CHECK in (`A-01`…`A-08`, §5.1) + sub-code | Set only when `outcome = 'abstained'`. |
| `verification_failure_code` | `TEXT NULL` | Set only when `outcome = 'rejected_verification'` (§6.2 codes). |
| `created_at` | `TIMESTAMPTZ NOT NULL` | |

Proposed indexes: `(analysis_run_id, rule_id)`,
`(analysis_run_id, outcome)`, `(document_version_id, rule_id)`.
No contract text in any column (content-free by construction).

RLS (proposed): enabled; SELECT / INSERT / DELETE via
`private.is_member` through `document_version_id` → contract.
NO UPDATE policy (outcomes are immutable run records).

#### 8.1.6 `analysis_runs` — CHANGE (extend the DATABASE.md §4 proposal)

DATABASE.md §4 already proposes `analysis_runs` with
`model_manifest JSONB NOT NULL`. No new column is proposed. The
design fixes what `model_manifest` must contain for a risk run
(service rule, not a schema change):

- `rule_version` (`m3b-rules-1`), `rule_module_hash`
  (SHA-256 of the rule module, cf. 08 §2.2)
- `classifier_version` (the version that produced the input
  clauses), `taxonomy_version` (`0.2`), `rubric_version` (`0.1`)
- `verifier_version` (workstream C's verifier version)
- `document_sha256` + page-text hash at run start (P-03)
- `run_purpose`: `evaluation` or `review` (P-07)
- `d10_review_record` (for `review` purpose: the review record
  id + date; NULL for `evaluation`)
- `missing_provision_playbook`: the playbook id + version, or
  NULL with the reason "no playbook chosen" (§2.12)

Proposed run-status addition: the existing status CHECK
(`queued`/`running`/`completed`/`failed`/`cancelled`) is kept; a
`failed` run with `error_code = 'DATA_INTEGRITY'` is the §6.3
halt. No schema change.

#### 8.1.7 `playbooks` / `playbook_rules` — NO CHANGE (deferred, DATABASE.md §4)

No change proposed. The tables stay deferred (PLAN.md §4, V2).
§2.12's dormant `missing_provision` rules are the only consumer,
and they do not fire until a playbook exists and is reviewed.
No M3-B migration touches these tables.

### 8.2 Migration plan (proposed, number TBD)

One migration (number TBD — assigned when M3-B is authorised; do
NOT claim 009) would create the new table and the additive columns:

1. `risk_rule_outcomes` (new table, §8.1.5) + its RLS policies
   (SELECT/INSERT/DELETE) + grants to `pactscope_app`.
2. Additive columns on `risk_findings` (§8.1.1) + its RLS
   policies (SELECT/INSERT/DELETE) + grants. (If `risk_findings`
   does not yet exist as a table when M3-B is authorised — it is
   still a DATABASE.md §4 proposal, not an implemented migration —
   the migration creates the whole table with the §8.1.1 columns
   included, and this section is updated to say so. The migration
   must not assume the §4 proposal was already applied.)
3. Additive columns on `evidence_spans` (§8.1.2) + its RLS
   policies + grants. (Same caveat as (2): if `evidence_spans`
   does not yet exist, the migration creates it whole.)
4. `finding_evidence` and `review_decisions` (no change — created
   whole from the §4 proposal if they do not exist, otherwise
   untouched).
5. Scratch-database verification first, following the migration
   007 pattern (01 §8): policy-set comparison with zero drift on
   the existing policies, member/non-member write checks as the
   app role (never superuser), CHECK rejection tests, upgrade /
   downgrade / upgrade round-trip, backward compatibility (seeded
   versions/pages/clauses byte-identical after the migration).

The migration must NOT include a trigger for the parent invariant
or for candidate invalidation: invalidation is a service-layer
operation in the re-segmentation transaction (§7.2), following the
01 §13 precedent (service-layer validation, no migration 008,
stated residual). If a second finding-writing path is ever added,
the no-trigger decision must be revisited — same tripwire as 01
§13.

### 8.3 Proposed API changes

Base `/api/v1` (API.md §1–§5). All endpoints below are PROPOSED,
not implemented. Existing endpoints named in API.md §5 as "not
implemented (M2+)" are adopted here with their M3-B shape fixed;
new endpoints are marked NEW.

| Method | Endpoint | Status | Purpose / M3-B shape |
|---|---|---|---|
| POST | `/contracts/{contract_id}/analyze` | CHANGE (adopt the API.md §5/§8 proposal) | Start an analysis run. Request: `document_version_id`, `playbook_id` (NULL unless a reviewed playbook is chosen), `review_perspective` (as API.md §8), `analysis_profile` (`baseline` = rules-only, §9.2). Response 202: `analysis_run_id`, `status: queued`, `pipeline_version` (now fixed: the rule version + classifier version + verifier version, not TBD). Refuses with 409 unless the version is segmented (P-01) and with 422 + `REVIEW_NOT_COMPLETE` for a `review`-purpose run without a D-10 record (P-07). |
| GET | `/analysis-runs/{run_id}` | CHANGE (adopt the API.md §5 proposal) | Run status/configuration metadata. Response adds: `rule_version`, `classifier_version`, `taxonomy_version`, `rubric_version`, `verifier_version`, `run_purpose`, per-category outcome counts (candidates / abstentions / rejected-verification), `candidates_rejected_verification`. No contract text in the response. |
| GET | `/contracts/{contract_id}/findings` | CHANGE (adopt the API.md §5 proposal) | List risk findings. Query params: `severity`, `review_status`, `candidate_status` (default excludes `stale`/`invalidated` — current findings only), `risk_category`, `rule_id`, `limit` (default 20), `offset`. Server-side filtering (API.md §12), not client-side. 404 for another tenant's contract. |
| GET | `/findings/{finding_id}` | CHANGE (adopt the API.md §5 proposal) | Finding + evidence details. Response is the API.md §9 example, extended with the §8.1.1 fields: `rule_id`, `rule_version`, `taxonomy_version`, `rubric_version`, `classifier_version`, `document_version_id`, `candidate_status`, `invalidation_reason`, `evidence_verification_status`, `severity_rationale`, `source_method: "rule"`, and the existing `disclaimer`. Evidence entries carry `verification_status: "verified"` (a persisted candidate's spans are always verified, §6). |
| POST | `/findings/{finding_id}/decisions` | CHANGE (adopt the API.md §5/§11 proposal) | Record a human review decision. Request: `decision` (`accept`/`reject`/`edit`/`uncertain`), `reviewer_note`. Appends a `review_decisions` row (§8.1.4); never edits the finding row. A decision on a `stale`/`invalidated` finding is refused with 409 (`FINDING_STALE`) — reviewers decide current candidates, not history. Response: the decision record + the finding's derived `review_status`. |
| GET | `/analysis-runs/{run_id}/outcomes` | NEW (proposed) | Run diagnostics: per-rule outcome counts (candidates / abstentions / rejected-verification) and per-category abstention rates (§5.3). Content-free (counts + reason codes only). This is the surface where abstentions are visible; it is not a findings list. |
| GET | `/contracts/{contract_id}/findings?candidate_status=stale` | (covered by the findings list above) | Historical findings, explicitly requested. The response marks each with `candidate_status: stale` + `invalidation_reason` + the run it came from. Never the default view. |

Error codes (proposed, additive to API.md §4): `NOT_SEGMENTED`
(P-01), `CLASSIFIER_VERSION_UNKNOWN` (P-02), `VERSION_CHANGED`
(P-03), `REVIEW_NOT_COMPLETE` (P-07), `FINDING_STALE` (decision
on a stale finding), `EVIDENCE_VERIFICATION_FAILED` (returned
only in the run-diagnostics surface, never as a finding — §6.2).
Cross-tenant lookups return 404 without disclosing existence
(API.md §4). No contract excerpts in generic errors.

### 8.4 Audit queries (proposed, for the M3-B implementation record)

The M3-B implementer adds these to the implementation record
(the way 01 §13 records its audit queries), to be run as superuser
against a suspect database:

```sql
-- Candidates persisted with failed verification (must be zero):
SELECT id FROM risk_findings WHERE evidence_verification_status <> 'verified';
-- Critical candidates with fewer than two evidence spans (must be zero):
SELECT f.id FROM risk_findings f
LEFT JOIN finding_evidence fe ON fe.finding_id = f.id
WHERE f.severity = 'critical'
GROUP BY f.id HAVING COUNT(fe.evidence_span_id) < 2;
-- Stale candidates still shown as current (must be zero in any
-- current-findings query result; the query below finds rows whose
-- cited clause no longer matches the current segmentation):
SELECT f.id FROM risk_findings f
JOIN evidence_spans e ON e.id IN
  (SELECT evidence_span_id FROM finding_evidence WHERE finding_id = f.id)
JOIN clauses c ON c.id = e.clause_id
WHERE f.candidate_status = 'proposed'
  AND (c.start_char <> e.start_char OR c.end_char <> e.end_char
       OR c.classifier_version <> f.classifier_version);
```

## 9. Evaluation and false-positive measurement methodology

### 9.1 What a false positive is — definition

A **false positive** is a candidate whose evidence verifies (§4.3)
but whose risk label is wrong on adjudication. The two halves are
deliberately separate:

- **Evidence verifies** means the §4.3 checks pass: the span
  reconstructs exactly from the version text. A candidate whose
  evidence fails verification is not a false positive — it is a
  rejected candidate (§6.2) and never enters the evaluation.
- **Risk label is wrong on adjudication** means the adjudicator
  (§9.2) judges that the candidate's category does not apply to
  the cited span(s), or that the rule fired on a pattern that is
  not the risk it names (e.g. the "cap" the rule matched is a
  payment cap, not a liability cap).

A **true positive** is a candidate whose evidence verifies AND
whose risk label is right on adjudication. A **false negative**
(miss) is a gold risk annotation (§9.5) for which no candidate
was produced — including the case where the rule abstained (§5.3:
an incorrect abstention counts against recall).

**What is NOT a false positive:** a candidate the reviewer
disagrees with on severity but agrees with on category (that is a
severity disagreement, recorded separately — the severity
assignment is a review-priority label, not the risk label); a
candidate whose category is right but whose explanation wording is
poor (a wording defect, not a label error); a candidate for a
clause the adjudicator thinks is mislabelled by the segmenter
(that is a segmentation error, counted in the segmentation
evaluation, not here — §9.5 separates the two).

### 9.2 Adjudication — who/what decides

Adjudication is the process that decides, for each candidate, whether
its risk label is right. It has three parts, all defined before the
evaluation run:

1. **Gold labels (synthetic only).** The evaluation dataset (§9.5)
   carries, for each contract, a gold set of expected risk
   annotations: each names a category, the clause(s) it applies to
   (by clause id in the dataset manifest), and the severity the
   dataset author assigns (as a review-priority label, not a legal
   judgement). Gold annotations are authored by the dataset author
   (a human, following the same annotation discipline as 02 §3:
   read the whole provision, decide by operative effect, record
   the rival) — they are not produced by running the rules.
   A gold annotation is a statement about synthetic text, not a
   legal conclusion about a real contract.
2. **The adjudicator is the gold set, applied mechanically.**
   A candidate matches a gold annotation when (a) the category is
   equal, and (b) the cited clause id(s) are equal (for a
   cross-clause candidate, the SET of clause ids must be equal).
   Severity is NOT part of the match: a candidate with the right
   category and clauses but a different severity from gold is a
   true positive with a severity disagreement, recorded separately.
   A candidate with no matching gold annotation is a false
   positive. A gold annotation with no matching candidate is a
   false negative.
3. **Human review of the disagreements.** Every false positive and
   every false negative is listed in the per-case error table
   (§9.6) with its reason, and a human (the evaluation author, not
   the rule author — separation of duties, cf. 08 §2 "Separation
   (auditable)") reads each one and records whether the gold label
   or the rule was wrong. If the gold label was wrong, the dataset
   is corrected with a dated change and the evaluation re-run — the
   correction is to the dataset, never to the rule in response to a
   test number (same discipline as 08 §1.6: no corpus, label,
   threshold, or classifier change in response to an evaluation
   number, except through the frozen-version process in §9.3).

**Who the adjudicator is NOT:** not the D-10 qualified reviewer
(the reviewer reviews the taxonomy/rubric, not individual synthetic
candidates); not the founder (the founder sets the acceptance bar,
§9.4, and names the reviewer, D-10); not an LLM or model (no model
adjudicates — the match is mechanical against human-authored gold
labels).

### 9.3 Baseline and the thresholds-before-results discipline

**Baseline: rules-only, no ML.** The M3-B baseline is
`m3b-rules-1` as specified in §2 — deterministic rules, stdlib
only. There is no ML baseline to compare against in M3-B: the
TF-IDF classifier (`m2a-tfidf-1`) was INCONCLUSIVE against the
rules baseline and stays experimental/inactive (MEMORY.md; 08 §2.3.2),
and no embedding/LLM risk mechanism exists. If a future milestone
proposes an ML risk mechanism, it is evaluated as an experiment
against this rules baseline on the same frozen test material, with
the same discipline as `docs/m2/07` (support < 3 reported never
claimed; abstention under both rules reported; no rescaling).

**Thresholds written BEFORE the final run** (08 §1.4 discipline —
the rule, not the numbers, is fixed here):

- The acceptance bar (§9.4) is PROPOSED for the founder to set,
  and must be set — in writing, in the M3-B evaluation document —
  BEFORE the final gate run on the untouched TEST split.
- The per-category false-positive rates, the abstention rates,
  and the completeness figure are reported on DEV (development
  material) first, and the TEST numbers are reported once, by the
  gate test. No rule, pattern, threshold, label, or expected
  annotation is changed in response to any TEST number.
- If the final run misses a bar, the report records the miss, the
  cause, and either a fix to the rules (followed by a version bump
  and a re-run) or a dated, reasoned bar change approved by the
  founder — never a silent edit (08 §1.4).

**Metrics (defined before the run):**

| Metric | Definition |
|---|---|
| False-positive rate (per category) | False positives in the category ÷ all candidates produced in the category. Reported per category (§9.5), never only as an overall figure. |
| Precision (per category + overall) | True positives ÷ (true positives + false positives), per category and overall. |
| Recall (per category + overall) | True positives ÷ all gold annotations, per category and overall. Abstentions on gold annotations count as misses (recall denominator includes them). |
| F1 (per category + overall) | Harmonic mean of precision and recall, per category and overall. |
| Abstention rate (per category + overall) | §5.3: abstentions ÷ all rule outcomes, per category and overall. Reported alongside precision/recall, never inside them. |
| Verification-rejection rate | Candidates rejected at the §6 gate ÷ all candidates produced. Reported per rule. A high rate names a rule whose evidence assembly is broken, not a risk finding. |
| Completeness (risk) | Candidates that are true positives with verified evidence ÷ all gold annotations. The end-to-end figure, analogous to the M2-C completeness metric (08 §1.4: correctly segmented AND classified ÷ all expected). For risk, the chain is longer: segmented AND classified AND rule-fired AND evidence-verified AND label-right. |
| Severity-agreement rate | Among true positives, the fraction whose severity equals the gold severity. Reported separately; a severity disagreement is not a false positive (§9.1). |

**Minimum support rule (from `docs/m2/07` §3):** a category with
fewer than 3 gold annotations in a split is reported, never claimed
as measured. Its precision/recall/F1 are printed with the support
count and the label "thin — not informative" (cf. finding F-11:
a single error moves a whole per-class score from 1.00 to 0.00).
No acceptance bar is applied to a thin category.

### 9.4 Acceptance bar — PROPOSED, for the founder to set

**This design does NOT set the acceptance bar.** The numbers below
are a proposal for the founder to accept, change, or reject at the
M3-B gate — they are not bars, and no M3-B run may treat them as
bars until the founder sets them in writing.

| Metric (proposed bar) | Proposed value | Rationale for the proposal (not a justification for the value) |
|---|---|---|
| Overall false-positive rate | ≤ 0.20 | A review-prompt system that is wrong more than 1 time in 5 wastes the reviewer's time and trains them to ignore candidates. The value is a starting proposal; the founder may set it tighter or looser. |
| Per-category false-positive rate | ≤ 0.30 for any category with support ≥ 3 | Per-category rates expose a category whose rules are systematically wrong even when the overall rate looks fine. The looser per-category value reflects thinner per-category support. |
| Overall recall | ≥ 0.60 | Below this, the system misses more gold risk than it finds, and "no candidates" is more often a miss than a clean contract. |
| Overall precision | ≥ 0.80 | The complement of the overall false-positive bar, stated for symmetry. |
| Abstention rate | Reported, no bar proposed | No measured baseline exists yet (same reasoning as 02 §8.10 for the `other` rate). The founder sets a bar only after the first measured abstention rates on synthetic material. |
| Verification-rejection rate | ≤ 0.05 | A rule that assembles bad evidence more than 1 time in 20 has a broken evidence path, not a risk insight. |
| Completeness (risk) | ≥ the baseline value on the same material | Same rule-form as 08 §1.4: the bar is defined as "≥ baseline", and the numeric baseline is filled in from the first measured run, never picked after seeing new-rules scores. |

**What the founder must also decide at the gate:** whether the bar
applies to the TEST split only (the M2 precedent, 08 §1.4 — DEV is
reported, not gated) or to both splits; and whether any category is
exempted from the per-category bar (e.g. a category with thin
support — §9.3 minimum-support rule — is exempt by definition, not
by exception).

### 9.5 Evaluation dataset requirements

A dedicated evaluation dataset is required — the M2 corpora
(`m2a-eval-1`, `m2b-eval-1`, `m2c-eval-1`) measure segmentation and
classification, not risk. The risk dataset (proposed name
`m3b-eval-1`) must satisfy:

| Requirement | Detail (same discipline as M2-B/M2-C) |
|---|---|
| Synthetic only | All contracts invented; no real contract text, names, or terms. Same as 08 §1.2. |
| Separate authoring | A fourth authoring voice, independent of the M2-A/M2-B/M2-C generators: new parties, terms, amounts, dates, governing laws, clause templates, and drafter phrasing. No M2 generator text copied. The author of the risk dataset must not be the author of the rules (§9.2 separation). |
| Contract-level splits | Split by contract, never by clause rows (RULES.md §12; AGENTS.md rule 12). DEV (development) + TEST (untouched final evaluation material). A contract in TEST is never used to tune a rule, a pattern, a threshold, or a gold annotation. |
| Gold risk annotations | Each contract carries gold risk annotations (§9.2): category, clause id(s), severity, and the annotation author's note (why this category applies, and the rival category considered — the 02 §4.1 discipline applied to risk). Ambiguous regions are annotated as such, with the ambiguity recorded, not forced into a category. |
| Coverage | Every one of the 11 categories has at least 3 gold annotations in EACH split (the §9.3 minimum-support rule), except `missing_provision`, which has gold annotations ONLY if a reviewed playbook exists for the dataset (otherwise the category is recorded as "not evaluated", not as zero support). Contract types: the three taxonomy types (NDA, service, supply) plus at least two M2-C types (to measure the §1.4 coverage note), reported per contract type. |
| Known-weak structures included deliberately | Blended spans (B-01: a clause that both promises and caps), `term`+`renewal` spans (F-01), force-majeure spans with an ending right (B-03/F-10), survival listings that also state the duty (B-04/F-09), milestone pricing (B-07), customer-list spans (B-02), uncapped indemnity + low cap combinations (the `critical` example), one-sided termination, auto-renewal with a short opt-out window, and at least one deliberately ambiguous `other` region per split. Each is authored independently — no M2 failing clause copied verbatim. |
| Determinism | The generator is run twice; fixture SHA-256s byte-identical across runs (08 §1.2). The dataset manifest records the generator version, the taxonomy version (0.2), the rubric version (0.1), and the dataset-status table (08 §1.5 form). |
| Frozen baseline | The frozen `m3b-rules-1` is verified unchanged (module SHA-256 recorded before and after the baseline run) before the baseline is measured (08 §1.1 form). |
| Dataset-status table | The evaluation document carries a status table (08 §1.5 form): which datasets are development, previously examined, or untouched. `m3b-eval-1` TEST is untouched until the final gate run. |

**What the dataset must NOT contain:** real contracts; gold
annotations produced by running the rules (that would measure the
rules against themselves); severity labels presented as legal
judgements (gold severity is a review-priority label assigned by
the dataset author, nothing more).

### 9.6 Error reporting (per-case lists)

Every evaluation run prints a per-case error table, in the form of
03 §5.5 / 08 §2.4–§2.5:

- **False positives:** candidate id, rule id, category, cited
  clause id(s), and the adjudicator's reason (why the label is
  wrong). No contract text in the table — clause ids and reason
  codes only.
- **False negatives:** gold annotation id, category, clause
  id(s), and whether the rule abstained (with reason code) or
  simply did not fire.
- **Severity disagreements:** candidate id, rule severity, gold
  severity — listed separately from false positives.
- **Verification rejections:** rule id, failure code, count —
  listed separately from false positives (a rejected candidate is
  not a false positive, §9.1).
- **Deteriorations:** every regression against the previous
  rule version, even where the total improved (08 §2.5 form) —
  per-category, per-rule, with the clause ids. A new rule version
  that fixes three categories and breaks one reports the break.

## 10. Human-review and legal-safety requirements

### 10.1 Who reviews

| Role | Who it is | What they do |
|---|---|---|
| **Qualified legal/domain reviewer (D-10)** | A qualified legal or domain expert, **named by the founder**. No person is named here — D-10 is still OPEN, no reviewer has been named, and none is invented in this document. | Reviews the risk categories, the severity meanings, and the evidence rules (02 §7, step 3) before M3-B is used on any real contract; answers the open questions in §1.5 (G-01–G-08) and the carried boundary questions (B-01–B-10, F-01–F-11) where they touch risk rules; records verdicts in the review record (05 §8 form). The reviewer's verdicts are recorded with dates; a change to a category or severity meaning becomes a dated change-log entry + version bump, never a silent edit (06 §1; 02 §5.1). |
| **Contract reviewer (product role)** | A user with the `reviewer` role (DATABASE.md `organization_members.role`, proposed values `owner`/`admin`/`reviewer`/`viewer`; ARCHITECTURE.md §8). A named person is not required — the role is the requirement. | Accepts, rejects, edits, or marks uncertain individual candidates (`review_decisions`, §8.1.4). A reviewer's decision is stored separately from the machine output and shown distinctly (RULES.md §9.5; ARCHITECTURE.md principle 2). |
| **Evaluation author** | The human who authors the evaluation dataset and adjudicates disagreements (§9.2). Not the rule author. | Authors gold annotations, reads every false positive/false negative, records whether the gold label or the rule was wrong. |
| **Founder** | Abdullah Shafique (USER.md). | Names the D-10 reviewer; sets the acceptance bar (§9.4); authorises M3-B; decides the playbook question (§2.12) and the G-05 coverage question (§1.5). |

No other reviewer is invented. In particular: no "legal team", no
named law firm, no external counsel, and no automated system is
presented as a reviewer anywhere in this design.

### 10.2 What blocks persistence

A candidate is NOT persisted when any of the following holds
(the gate is §6; this table is the checklist form of it):

| Blocker | Check |
|---|---|
| Unreviewed taxonomy/rubric (for `review`-purpose runs) | P-07: no recorded D-10 review of the categories, severity meanings, and evidence rules → run refused. (Evaluation runs on synthetic material are not blocked by this — they are the material the review will eventually judge — but their output is never presented as review output.) |
| Unverified evidence | §6: any §4.3 check fails → candidate rejected, never stored. |
| High-uncertainty candidates | §3.2 X-02/X-03/X-04: low-confidence source clause, contested medium-confidence clause, or ambiguous region → rule abstains; no candidate exists to persist. |
| `critical` on one span | §1.3/§5 A-05: rule abstains. |
| No reviewed playbook (for `missing_provision`) | §2.12: category dormant. |
| Version mismatch | P-02/P-03: classifier version unrecorded, or page-text hash changed → run refused. |
| Cross-tenant access | P-06: 404, no disclosure. |

**What does NOT block persistence:** a candidate the reviewer
has not yet looked at (that is the normal state — `review_status =
'unreviewed'`, `candidate_status = 'proposed'`); a candidate with
a `medium`-confidence source clause and no rival (§3.3); a
candidate whose severity the reviewer may later disagree with
(severity disagreement is not a persistence blocker, §9.1).

### 10.3 What blocks a report

Even a persisted candidate is blocked from a final report when:

- its evidence no longer verifies on re-verification (it becomes
  `invalidated`, §7.4);
- it is `stale` (§7.2) — a re-segmented document's old candidates
  never enter a report for the new segmentation;
- its `review_status` is `unreviewed` AND the report is a final
  report (a draft/internal report may list unreviewed candidates
  marked as such — the report rules in 06 §5: machine suggestions
  and reviewer decisions are visually and structurally distinct,
  and unsupported findings appear in an internal/debug view only,
  never as validated support);
- the report's disclaimer (§10.4) is missing — a report without
  the disclaimer is not generated.

### 10.4 Disclaimer — drafted, marked provisional

The existing line (API.md §9) is reused verbatim as the first line.
The risk-specific second line is drafted here and marked
PROVISIONAL — its final wording is for the D-10 reviewer to confirm
and the founder to approve before any report carries it.

> **Disclaimer (draft — PROVISIONAL, not approved).**
>
> "PactScope extracts and organises contract text. It does not
> provide legal advice."
>
> "The risk candidates in this report are automated review prompts
> based on patterns in the contract text. They are not findings of
> illegality, invalidity, unenforceability, or non-compliance, and
> they do not assess whether any term is adequate, fair, or
> enforceable. Each candidate should be reviewed by a qualified
> person with the source text cited. PactScope does not replace
> legal advice."

Rules for the disclaimer:

- It appears on every report that contains risk candidates, and
  on every findings-list view that shows candidates to a reviewer
  (the viewer shows the first line at minimum; the full text is
  one click away).
- It is never shortened to a form that drops "does not provide
  legal advice".
- The provisional second paragraph is marked as a draft in the
  product until the D-10 reviewer confirms it — the UI must not
  present draft disclaimer wording as settled text. (How the UI
  marks it is a frontend decision for M3-B; the requirement is
  that it is marked.)
- The disclaimer wording is versioned with the rubric version
  (§8.1.1 `rubric_version`): a report records which disclaimer
  version it carried.

### 10.5 Cautious language — AGENTS.md rule 11 applied to every user-facing risk string

Rule 11: use "potential issue", "review priority", "appears to";
never assert illegality, invalidity, enforceability, or legal
compliance. Applied to M3-B:

| User-facing string | Required form | Forbidden form |
|---|---|---|
| Candidate title | "Potential issue: [category in plain words]" — e.g. "Potential issue: liability cap wording appears unclear". | "Liability cap is invalid / unenforceable / illegal". |
| Candidate explanation | "This clause appears to [observed pattern]. Review priority: [severity as a priority label]." The explanation states the observed pattern (what the rule matched) and the reason it may deserve review — never a legal conclusion. | "This clause is unenforceable / breaches the law / is non-compliant / is void". |
| Severity label in the UI | Shown as "Review priority: high" (or the severity word with the word "priority" attached), never as a bare risk score. No numeric score, no percentage, no colour-only indicator (RULES.md §8: never use colour as the only status indicator). | "Risk: 82%", "High risk" presented as a measured probability, a red/green verdict. |
| Absence candidate | "No [provision] clause was found in the segmented text." | "The agreement has no governing law" / "The contract is missing a liability cap" (stated as a fact about the agreement rather than about the segmented text). |
| Missing-provision candidate | "The chosen playbook expects a [type] provision; none was found in the segmented text." | "The contract illegally omits…" |
| Empty result | "No risk candidates were produced for this document. N rules abstained (see run diagnostics)." — never "No risks found" or "This contract is safe". | "No risks found", "Contract is clean/safe", "0 issues". |
| `critical` candidate | "Review first: [pattern]. This combination of provisions may create a large or unclear exposure." (06 §3.3 wording, kept.) | "Critical risk: the contract exposes you to…", any quantified loss claim. |
| Rule names / ids in the UI | Rule ids (`m3b-…`) are shown in diagnostics only, never as the candidate's title. The title is plain English. | Presenting a rule id as the finding. |

**Enforcement (design):** every user-facing risk string is
generated from a fixed template per rule (the template is part of
the rule definition in §2, reviewed as text), not composed freely
by any model. The M3-B implementation includes a test that asserts
no rendered candidate string contains any forbidden phrase from a
fixed list (`illegal`, `unlawful`, `void`, `unenforceable`,
`non-compliant`, `compliant`, `legally safe`, `breach of the law`,
and their morphological variants) — the same "forbidden phrase"
discipline the clause panel already applies to its own strings
(where applicable). A candidate whose rendered string fails the
test is not rendered; the failure is logged and the candidate is
held for review of its template.

### 10.6 Human decisions stay separate (AGENTS.md rule 9; RULES.md §9.5)

- Machine output (`risk_findings`, `evidence_spans`,
  `risk_rule_outcomes`) and human decisions (`review_decisions`)
  are separate tables; a decision never edits a finding row.
- In every UI surface, machine suggestions and reviewer decisions
  are visually and structurally distinct (06 §5).
- A reviewer's severity change is a decision (`edit`), stored in
  `review_decisions` with the previous severity in
  `previous_status`; the finding row's `severity` is not
  overwritten (06 §3.3: "a finding's severity can be changed only
  by a reviewer decision, which is stored separately").
- Analysis runs are immutable: a re-analysis creates a new run
  (AGENTS.md rule 9). A reviewer decision on run N does not carry
  to run N+1 automatically; the new run's candidates are new rows,
  and the reviewer decides them afresh. (Whether the UI surfaces
  "you accepted a similar candidate in the last run" is a product
  decision for M3-B, not a data rule — and if it does, it must
  label it as history, not as a decision on the new candidate.)

## 11. Open questions left open (deliberately)

| # | Question | Who must answer | What happens until then |
|---|---|---|---|
| OQ-01 | G-01–G-08 (§1.5): the eight category gaps/overlaps (liability_cap vs indemnity_scope double-fire; termination vs auto-renewal; payment vs limitation_period; data-protection's missing home; the ten clause types with no category; non-solicitation's scope; governing_law vs dispute_resolution; `missing_provision`'s dormant state). | D-10 reviewer (gaps/overlaps, category scope); founder (G-05: add categories or ship with the gap; §2.12 playbook). | Rules specified as written; overlaps measured, not hidden (§9.5 double-fire rates). No category added, split, or merged by this design. |
| OQ-02 | B-01–B-10 + F-01–F-11 (05 §4/§7) where they touch risk rules: blended-span primary-label rule (B-01/F-02); confidentiality/data-protection line (B-02); force-majeure ending right test (B-03/F-10); survival-vs-duty rule (B-04/F-09); inline definitions (B-05/F-08); entire_agreement split (B-06/F-06); milestone pricing (B-07); non_solicitation split (B-08/F-07); confidence-band calibration (B-09/F-03); `other` rate threshold (B-10/F-04); keyword-trap exclusions in definitions (F-05); thin evidence for rare labels (F-11). | D-10 reviewer. | Risk rules read `clause_type` as stored; the label-first blind spots (§2.2–§2.6 "Known constraint" notes) stand and are reported as coverage gaps. |
| OQ-03 | Acceptance bar values (§9.4): overall/per-category false-positive bars, recall/precision bars, verification-rejection bar, and whether the bar applies to TEST only. | Founder (sets in writing before the final gate run). | No bar is treated as set. Evaluation reports measured numbers only. |
| OQ-04 | Abstention-rate bar (§5.3/§9.4): no bar proposed; set only after the first measured rates. | Founder, after seeing measured rates. | Abstention reported, never gated. |
| OQ-05 | Numeric thresholds inside rules (§2.5 rule -02: < 30 days opt-out; §2.7 rule -02: < 1 year survival): are these the right numbers, and should they be rule parameters rather than fixed values? | D-10 reviewer (are the numbers meaningful as review prompts?) + founder (accept the numbers as rule definitions). | The numbers are part of the rule definitions as drafted; they are not legal judgements and must be presented as such in every candidate explanation. |
| OQ-06 | Absence-candidate persistence (§2.12/§4.6): does workstream C's verifier support absence verification, and does the founder accept the "verify first" gate being stricter than 06 §3.1's report-level gate? | Workstream C (verifier capability) + founder (gate strictness). | Default: absence rules dormant; the persistence gate stays "verify first, store only on pass". |
| OQ-07 | `risk_findings` / `evidence_spans` creation order (§8.2): do the §4-proposal tables exist when M3-B is authorised, or does the M3-B migration create them whole? | M3-B implementer (checks repo state at authorisation) + coordinator. | The migration plan is written to handle both cases; the number is TBD either way. |
| OQ-08 | Migration number (§8): assigned when M3-B is authorised. | Coordinator at M3-B authorisation. | Not claimed here (explicitly not 009). |
| OQ-09 | Pakistan-focused risk categories: none drafted, none proposed here (PRD §11). | Founder + D-10 reviewer, after validated primary sources exist. | Out of scope for M3-B. |
| OQ-10 | Disclaimer second paragraph (§10.4): final wording. | D-10 reviewer (confirm) + founder (approve). | Draft marked PROVISIONAL; not presented as settled text. |

## 12. What M3-B implementation must do first (checklist for the implementer)

This checklist is the handover from design to implementation. It is
not implementation itself.

1. Confirm workstream C's verifier (`docs/m3/03`) implements the
   §4.3 checks and its lifecycle (`docs/m3/04`) implements explicit
   `STALE` with no silent transfer (§7.5/§4.6). Record any
   differences with reasons; update this document by dated change.
2. Get the founder's M3-B authorisation, including: the acceptance
   bar (§9.4), the §2.5/§2.7 numeric thresholds (OQ-05), the
   absence-candidate decision (OQ-06), and the G-05 coverage
   decision (§1.5).
3. Get the D-10 review of the categories, severity meanings, and
   evidence rules recorded (02 §7, step 3) before any `review`-
   purpose run on a real contract. Until then, evaluation runs on
   synthetic material only.
4. Build the `m3b-eval-1` dataset (§9.5) with a separate authoring
   voice; freeze `m3b-rules-1` (module SHA-256 recorded before and
   after the baseline run); write the thresholds in the evaluation
   document BEFORE the final gate run.
5. Implement the §8 migration (number TBD at authorisation) with
   scratch-database verification first (01 §8 pattern); implement
   the §8.3 endpoints; implement the §6 persistence gate as a
   single transaction (verify first, store only on pass).
6. Implement the §5 abstention recording (`risk_rule_outcomes`)
   and the §8.3 run-diagnostics endpoint; verify abstentions are
   reported per category and never folded into accuracy.
7. Implement the §7 invalidation in the re-segmentation
   transaction; add the §8.4 audit queries to the implementation
   record; verify with tests that a re-segmentation stales old
   candidates and never transfers them.
8. Implement the §10.5 forbidden-phrase test for every rendered
   risk string; verify the disclaimer (§10.4) appears on every
   report and findings view.
9. Run the evaluation (§9): DEV first, then the gate test on the
   untouched TEST split exactly once for the gate (diagnostic runs
   before it are recorded, 08 §2 form). Report per-category
   false-positive rates, abstention rates, completeness, and the
   per-case error tables (§9.6). Report deteriorations explicitly.
10. STOP at the M3-B gate. No merge, deploy, or hosted change
    without separate founder authorisation.

## Sources

- `docs/m1/06-taxonomy-risk-rubric.md` — §2 taxonomy v0.1, §3 risk
  rubric (11 categories + severity scale), §4 relationship types,
  §5 report rules, §6 review path.
- `docs/m2/02-taxonomy-annotation.md` — taxonomy v0.2 (provisional,
  D-10 OPEN): definitions §2, guidelines §3, overlap rules §4,
  schema §5, `other` decision §6, review path §7, open questions §8.
- `docs/m2/05-expert-review-package.md` — findings F-01–F-11 (§7),
  ten boundary cases B-01–B-10 (§4/§8), review record (§8).
- `docs/m2/01-segmentation-design.md` — offsets §1, rule style §4,
  versioning §5/§14, re-segmentation §7, migration 007 §8, parent
  invariant §13 (service-layer validation, NO migration 008).
- `docs/m2/03-evaluation.md` — metric definitions §5 (esp. §5.4
  abstentions), thresholds-before-results §6, error reporting §5.5.
- `docs/m2/08-evaluation-m2c.md` — §1.4 thresholds written before
  the run, §1.5 dataset-status table, §2.5 deteriorations, §2.2
  versioning/baseline reproduction, completeness metric.
- `docs/m2/07-tfidf-design.md` — experimental-classifier discipline:
  inactive by default (§8), support < 3 reported never claimed (§3),
  abstention under two rules (§5), no rescaling (§5).
- `docs/DATABASE.md` — §4 proposed tables (`risk_findings`,
  `evidence_spans`, `finding_evidence`, `review_decisions`,
  `analysis_runs`, `playbooks`), §6 RLS, §1 principles.
- `docs/API.md` — §5 endpoint inventory, §9 finding example +
  disclaimer line, §11 review decisions, §12a Clause object.
- `docs/ARCHITECTURE.md` — §6 pipeline steps 9–11, principles
  (evidence-or-suppress, human in control, reproducibility).
- `docs/RULES.md` — §7 ML/evaluation, §9 AI boundaries, §11
  documentation status labels.
- `docs/AGENTS.md` — rules 8 (provenance), 9 (immutable runs),
  10 (structural boundaries), 11 (cautious language).
- `docs/m1/09-decisions-risks.md` — D-10 (reviewer decision, OPEN).
- `docs/PLAN.md` — §3 work breakdown (risk/evidence/graph), §4
  feature status register.

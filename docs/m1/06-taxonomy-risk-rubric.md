# Preliminary Clause Taxonomy and Risk Rubric

**Status:** DRAFTS for future milestones (M2–M5). Planning only
(Phase L4). **Nothing in this document is implemented, and nothing
in it is used by M1.** M1 extracts and displays text; it does not
classify clauses, score risk, or produce findings.

> **Standing warning (Selected, RULES.md §9):** these are working
> drafts, not legal advice and not validated classifications. Every
> category below needs review by a qualified legal reviewer before
> it is used to label a real contract (PRD OQ-05). No category here
> asserts that a clause is illegal, void, unenforceable, compliant,
> or safe. In the product, categories surface as "potential issues"
> and "review priorities", never as legal conclusions.

## Summary

This document does two things for the milestones after M1. First, it
drafts a clause taxonomy — the list of clause types M2 will learn to
recognise (confidentiality, termination, liability cap, and so on).
Second, it drafts a risk rubric — the categories and severity scale
M3 will use to flag potential issues, always tied to exact source
text. Both drafts are deliberately small: they cover the three
contract types the synthetic corpus already contains (NDA, service
agreement, supply agreement), and they stop where expertise is
required. Anything jurisdiction-specific, including all
Pakistan-focused analysis, is out of scope until validated primary
sources and qualified review exist (PRD §11).

## 1. Milestone map (Selected)

| Milestone | What it adds | What this document contributes |
|---|---|---|
| **M1** | Upload → storage → extraction → viewer | Nothing. No taxonomy or rubric is applied. |
| **M2** | Clause identification and segmentation | The taxonomy (§2) becomes the label set; the segmentation rules (§2.4) become the implementation spec. |
| **M3** | Evidence-backed risk findings | The risk categories and severity scale (§3) become the finding schema; every finding needs a verified evidence span. |
| **M4** | Cross-clause relationship analysis | The relationship types (§4) become the edge taxonomy. |
| **M5** | Review and reporting | The report rules (§5) govern what enters a final report. |

A milestone may revise these drafts — but only with a dated change
record and, for any change to a legal meaning, qualified review.
Drafts are never silently edited.

## 2. Clause taxonomy — draft v0.1

### 2.1 Principles

- **One label set for all three corpus contract types.** A clause
  type means the same thing in an NDA, a service agreement, and a
  supply agreement.
- **Labels describe what the clause does, not what it means
  legally.** "Limitation of liability" is a description; whether
  the cap is adequate is a review question for M3, not a property
  of the label.
- **Every label has a plain-English definition and an example
  pattern.** If a label cannot be defined in one sentence, it is
  not ready.
- **"Other" is a real label.** Forcing an uncertain clause into the
  nearest category creates false confidence. M2 measures how often
  "other" is used; a high rate means the taxonomy is incomplete,
  not that the classifier is wrong.

### 2.2 Clause types (draft)

| ID | Clause type | Plain-English definition | Typical home (corpus) |
|---|---|---|---|
| `definitions` | Definitions | Defines a term used elsewhere in the agreement. | All three |
| `confidentiality` | Confidentiality | Sets what must be kept secret, for how long, and the exceptions. | NDA, service |
| `term` | Term and duration | How long the agreement lasts and when it starts. | All three |
| `termination` | Termination | How and when a party can end the agreement early. | Service, supply |
| `renewal` | Renewal / auto-renewal | Whether the agreement renews automatically and how to stop it. | Service, supply |
| `payment` | Payment terms | What is paid, when, how, and what happens if payment is late. | Service, supply |
| `delivery` | Delivery / performance | What must be delivered or performed, by when, and to what standard. | Supply, service |
| `warranties` | Warranties | Promises a party makes about its goods, services, or authority. | Supply, service |
| `liability_cap` | Limitation of liability | Caps the amount one party can be asked to pay for a failure. | All three |
| `indemnity` | Indemnity | One party agrees to cover the other's loss or cost in stated situations. | Service, supply |
| `ip` | Intellectual property | Who owns work, licences, and pre-existing material. | Service |
| `governing_law` | Governing law & jurisdiction | Which country's law applies and where disputes are heard. | All three |
| `dispute_resolution` | Dispute resolution | How disputes are handled (negotiation, mediation, arbitration, courts). | Service, supply |
| `assignment` | Assignment / change of control | Whether rights or duties can be transferred to someone else. | All three |
| `force_majeure` | Force majeure | What happens when an event outside a party's control prevents performance. | Supply, service |
| `data_protection` | Data protection | How personal data is handled and who is responsible for it. | Service |
| `non_solicitation` | Non-solicitation / non-compete | Limits on hiring staff or competing, where present. | NDA, service |
| `notices` | Notices | How formal communications must be sent to count as received. | All three |
| `entire_agreement` | Entire agreement / amendments | Whether the written agreement is the whole deal and how it can be changed. | All three |
| `survival` | Survival | Which duties continue after the agreement ends. | NDA, service |
| `other` | Other / unclassified | A provision that does not fit the types above. | Any |

Twenty content types plus `other`. The list is intentionally
short: M2's job is to recognise these reliably, not to cover every
conceivable clause. New types are added only after the M2 evaluation
shows a repeated, well-defined gap.

### 2.3 What M2 must record per clause (draft)

From DATABASE.md §4 (`clauses` table, proposed): `clause_number`,
`heading`, `clause_type` (from §2.2), `text_content`, `start_page` /
`end_page`, `start_char` / `end_char` (offset coordinate system to
be defined in M2, per DATABASE.md), `ordinal`,
`classification_confidence`, `classifier_version`. A clause with no
detectable number or heading keeps those fields NULL rather than
inventing them. Confidence is an uncertainty score, never a
probability unless calibrated (RULES.md §7).

### 2.4 Segmentation rules (draft, for M2)

- Preserve the document's own numbering and hierarchy (1, 1.1,
  1.1(a)) where detected; never re-number.
- A clause boundary is a structural fact (heading, number, list
  item), not a fixed word window (AGENTS.md rule 10).
- Nested sub-clauses keep their parent link (`parent_clause_id`).
- Tables are segmented as their containing clause's content in M2
  unless the M2 evaluation justifies table-aware segmentation.
- Uncertain boundaries are stored with a low confidence and shown
  as uncertain in the UI — never silently merged or split.

## 3. Risk rubric — draft v0.1

### 3.1 What a "finding" is (draft)

A finding is a **review prompt**, not a verdict. It says: "this
combination of text may deserve a reviewer's attention, for this
stated reason, at this source location." It always carries: risk
category, severity (review priority), title, explanation, the exact
evidence span(s), the method that produced it, and the analysis-run
version. A finding whose evidence cannot be verified is blocked
from the final report (the hard evidence gate, PRD §4).

### 3.2 Risk categories (draft)

| ID | Category | The review question it asks |
|---|---|---|
| `liability_cap` | Liability cap | Is the cap amount, scope, and carve-outs clear, and does it interact with the indemnity? |
| `indemnity_scope` | Indemnity scope | How broad is the indemnity, who benefits, and is it capped? |
| `termination_rights` | Termination rights | Can each party exit, on what notice, and with what consequences? |
| `auto_renewal` | Auto-renewal | Does the agreement renew automatically, and is the opt-out clear and workable? |
| `payment_terms` | Payment terms | Are amounts, timing, late-payment consequences, and set-off rights clear? |
| `confidentiality_survival` | Confidentiality survival | Does confidentiality outlive the agreement for long enough, and are the exceptions clear? |
| `ip_ownership` | IP ownership | Who owns what is created, and are licences and pre-existing rights clear? |
| `governing_law` | Governing law / jurisdiction | Is the chosen law and forum clear and workable for both parties? |
| `limitation_period` | Limitation / notice periods | Are claim and notice deadlines clear and consistent? |
| `change_of_control` | Change of control / assignment | Can the agreement move to a new owner without consent? |
| `missing_provision` | Missing provision | Is a provision the chosen playbook expects absent? (Only judged against an explicitly chosen, reviewed playbook — RULES.md §9.6.) |

Eleven categories. Each maps to one or more clause types in §2.2
(e.g. `liability_cap` draws on `liability_cap` and `indemnity`
clauses). New categories need the same treatment as new clause
types: a definition, a review question, and evidence requirements.

### 3.3 Severity scale (draft)

The scale is taken from the proposed `risk_findings.severity`
values (DATABASE.md §4). Severity is a **review-priority label**,
not a predicted legal-loss probability (ARCHITECTURE.md principle
2).

| Severity | Meaning (review priority) | Example of use |
|---|---|---|
| `critical` | Review first; the combination of provisions may create a large or unclear exposure. | An uncapped indemnity combined with a low liability cap. |
| `high` | Review early; a material term is unclear, one-sided, or inconsistent with another clause. | Termination only for one party; an auto-renewal with a short opt-out window. |
| `medium` | Review in the normal pass; a term deserves attention but is not obviously inconsistent. | A liability cap expressed without stating what it excludes. |
| `low` | Note for completeness; a minor clarity point. | A notice clause that names a role rather than a person. |
| `informational` | Context for the reviewer; not a problem by itself. | The governing law is stated clearly. |
| `unrated` | The system could not assign a priority; a human must. | Any finding whose evidence is weak or whose category is uncertain. |

Rules: severity is never assigned by the model alone without the
evidence that justifies it; `critical` requires at least two
supporting evidence spans (a combination, not a single clause); a
finding's severity can be changed only by a reviewer decision, which
is stored separately (M5).

### 3.4 What M3 must never do (Selected)

- Never assert illegality, invalidity, enforceability, or
  compliance.
- Never present a finding without its evidence spans.
- Never score a document as a whole ("this contract is 82% safe").
- Never treat the absence of a provision as a problem unless a
  chosen, reviewed playbook expects it.
- Never use US-dominated training data to judge another
  jurisdiction's requirements (RULES.md §9.7).

## 4. Relationship types — draft v0.1 (for M4)

Taken from the proposed `clause_relationships` taxonomy
(DATABASE.md §4). Each edge needs a rationale, evidence spans, and
a status (`proposed`, `accepted`, `rejected`, `uncertain`).

| Relationship | Meaning (draft) |
|---|---|
| `references` | Clause A mentions clause B (e.g. "subject to clause 8"). |
| `defines` | Clause A defines a term clause B uses. |
| `modifies` | Clause A changes how clause B operates. |
| `overrides` | Clause A takes precedence over clause B where they conflict. |
| `exception` | Clause A is an exception to clause B. |
| `survival` | Clause A continues after termination, per clause B. |
| `depends_on` | Clause A cannot be understood without clause B. |
| `potential_conflict` | Clauses A and B may pull in different directions. |
| `same_obligation` | Clauses A and B impose the same duty in different words. |
| `potentially_limits` | Clause A may limit the effect of clause B. |

Edges are proposals until a reviewer accepts them. An edge is never
expressed as a legal conclusion.

## 5. Report rules (draft, for M5)

- A final report contains only findings and edges whose evidence
  verified against the exact document version.
- Machine suggestions and reviewer decisions are visually and
  structurally distinct.
- Every report carries the disclaimer (wording TBD — PRD OQ-09),
  the analysis-run version, and the pipeline/model/rule versions.
- Unsupported findings are listed in an internal/debug view only,
  never as validated support in the report.

## 6. Review and approval path (Selected)

1. This draft is an L4 planning artefact. It is not approved for
   use on real contracts.
2. Before M2 uses the taxonomy, a qualified legal reviewer checks
   the definitions and the label set against real (properly
   licensed or synthetic) agreements and records the review.
3. Before M3 uses the rubric, the same reviewer checks the risk
   categories, the severity meanings, and the evidence rules.
4. The founder decides who that reviewer is (PRD OQ-05, OQ-12;
   document 09 D-10). Until then, the taxonomy and rubric stay
   drafts, and M2/M3 planning must not treat them as settled.
5. Pakistan-focused categories are not drafted here at all. They
   need validated primary sources first (PRD §11).

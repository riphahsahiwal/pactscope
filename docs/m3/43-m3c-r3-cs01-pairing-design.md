# M3-C-R3 workstream A3 — CS-01 survival-partner selection design

**Status:** design only — no code changed by this workstream.
**Authorization:** founder decision F-17 (Option A, 2026-11-23 ~02:59 PKT) —
a TARGETED CS-01 pairing correction inside R3.
**Branch:** `work/m3c-r3-a3`, from `work/m3c-r3` @ `ac7e005`.
**Classifier:** `m2c-rules-7` (frozen, untouched). **Rules:** `m3b-rules-3`
(frozen, untouched by this workstream; see §10 for the versioning the
implementation needs). **Corpus:** `m3c-r3-eval-1`, DEV evidence only.
**TEST:** never accessed, never measured, never used for tuning.

## 1. Selection (read this first)

**Selected: (C) positive survival-evidence qualification, no-duration arm,
last among qualified, abstain when no candidate qualifies.**

In `_rule_confidentiality_survival_01` (`backend/app/services/risk_rules.py`)
only, a survival-labelled clause becomes a CS-01 partner candidate only
when its own operative text states a survival obligation through one of
three bounded, deterministic frames (§6.3): a survive-verb
(`survive/survives/survived/surviving`), a `continue(s) after` frame, or a
`stay/remain/continue … in force / in effect / binding … after … ends /
terminates / expires` frame — each evaluated per sentence, with a
negation guard (`not/never/no` within 40 chars before the frame) and a
defined-term guard (a survive-verb followed by `means` in the same
sentence is a definition, not an obligation). A bare duration
(`N years/months after … ends`) is explicitly NOT qualifying evidence.
Among qualified candidates the rule keeps its existing last-wins order.
When no candidate qualifies, the rule abstains with a NEW distinct
abstention reason instead of emitting a finding with a wrong partner or
with a single span. Nothing else changes: the cross-reference listing
check, the exclusions, CS-02/CS-03, the classifier, and every other rule
are untouched.

**DEV measurements for the selected approach (R3 DEV, in-memory
end-to-end simulation reproducing the harness baseline exactly —
probe2, `~/workspace/pactscope-verify/a3/probe2_variants_e2e.py`):**

| | Baseline (last survival wins) | Selected (C) |
|---|---|---|
| Overall e2e | 190 TP / 4 FP / 12 FN, P 0.979 / R 0.941 | **194 / 0 / 8, P 1.000 / R 0.960** |
| CS recall | 14/18 = **0.778** | **18/18 = 1.000** |
| CS FP / FN | 4 / 4 | **0 / 0** |
| Indemnity recall | 24/0/0, 1.000 | **24/0/0, 1.000 (unchanged)** |
| Partner identity | 2/6 correct (the 2 unnumbered) | **6/6 correct** |
| Remaining FNs | 12 | **8, all pre-existing upstream** (saas/franchise payment, ip, governing-law boundary misses — doc 42 §7.3) |
| Gold level | 202/0/0, 1.000 | **202/0/0, 1.000 (rules cannot change gold; C3 to re-verify)** |

**Generality (DEV only, probe4):** the same (C) simulation leaves
m3c-r2 DEV (187/0/15), m3c-r1 DEV (196/1/6) and m3c DEV (182/1/12)
byte-identical, and fixes a second, previously unrecorded instance of
the same defect on m3b-r2 DEV — CS 14/16 = 0.875 → 16/16 = 1.000,
overall 141/10/9 → 143/8/7. The defect is not R3-specific and neither
is the fix.

**Rejected alternatives, one line each** (full evidence in §4, §5, §7):

- **(A) First survival-labelled clause** — measures 6/6 (R3) and 30/30
  (all DEV) but FAILS criterion 7 by construction: it assumes the
  correct partner is always first, with no content test and no defence
  against an earlier decoy.
- **(B-oracle) Exclude inherited-only labels, identified by recomputing
  the classifier score** — correct on DEV (194/0/8) but the runtime
  does not receive the score; it needs a new persisted field (NOT
  authorized — recorded as a requirement in §5.4) or a new
  rule-engine → classifier coupling, and it would also exclude a
  correctly-inherited genuine partner, which (C) qualifies by text.
- **(B-proxy) Exclude numbered + medium-confidence survival clauses** —
  measures 6/6 on R3 and 0 wrongful exclusions on 30 DEV contracts, but
  its premise is false in general: medium confidence also arises from
  subject-test overrides and rivals, so a genuine numbered survival
  clause that ties or is overridden would be wrongly excluded.
- **(D) Broader inheritance resemantics** — NOT selected and NOT
  implemented (F-17 does not authorize it): it changes global
  classification behaviour for all versions and corpora; documented
  in §7 only.

If no approach had met the ten criteria on DEV evidence, this document
would have stopped there. (C) meets all ten (§8).

## 2. The defect, verified on DEV (not re-litigated)

Coordinator trace (interim report §3, doc 42 §7.3), re-verified by this
workstream with probe1
(`~/workspace/pactscope-verify/a3/probe1_survival_segments.py`,
real extraction + real `segment_document` under `m2c-rules-7` on the
DEV-only extract):

| Contract | Survival-labelled segments (document order) | Gold partner |
|---|---|---|
| nda-01, service-01, supply-01, distribution-01 (numbered) | 13.1 `survival`, high, oracle `(survival, 1, None, False)`; 13.2 `entire_agreement`, **medium**, rival None, oracle `(definitions, 0, None, False)` | 13.1 |
| saas-01, franchise-01 (unnumbered) | one clause, `survival`, medium, oracle `(survival, 1, None, False)` | that clause |

Clause 13.2 — "This Agreement is the whole agreement between the
parties on its subject matter. It replaces all earlier discussions and
agreements on that subject. …" — scores 0 on every type and inherits
`survival` from its section sibling 13.1 via the score-0 inheritance
branch (`segmentation.py`, `score == 0 and not overridden`). CS-01
(`risk_rules.py`, `_rule_confidentiality_survival_01`) keeps the LAST
non-excluded survival-labelled clause as its evidence partner
(`checked`), so it pairs the confidentiality clause c03 with 13.2
instead of 13.1: per numbered contract one FP (CS-01 on (c03, c42),
attribution upstream-error) and one FN (gold r02 (c03, c41) missed,
attribution rule-error). The classifier is not failing: conf-gold
24/24, 0 new FPs on 1,128 DEV clauses, indemnity 1.000 (doc 42 §7.3).
The defect is survival-partner eligibility/selection only.

The gold survival clause's text (identical in all six DEV contracts,
modulo the listed-clause numbers and the unnumbered wording) is:

> "Clause 2.1 and Clause 2.3 shall stay in force after this Agreement
> ends, and shall bind the parties for the periods stated in those
> provisions."
> (unnumbered: "The confidentiality duties set out above shall stay in
> force after this Agreement ends, and shall bind the parties for the
> periods stated in those provisions.")

Two facts about that text drive the whole design:

1. It contains **no** `surviv*` token and **no** duration number. The
   risk engine's own survival pattern (`_SURVIVAL_RES`: `surviv*`,
   `continues after`, `N years/months after … ends/terminates`) does
   NOT match it (probe3: the noun pattern qualifies only 3/30 gold
   survival clauses across five DEV corpora). Any qualification test
   that reuses `_has_survival_pattern` is dead on arrival (§6.4).
2. Its survival content is the frame **"shall stay in force after
   this Agreement ends"** — an obligation-continuation frame, not a
   keyword. That frame is what (C) tests for.

## 3. What the runtime can and cannot see (approach (B) groundwork)

CS-01 runs over persisted clause rows (`evaluate_rules`, clause objects
with the `Clause` model's fields). The table below is the complete
provenance available to the rule at decision time, established by
reading `segmentation.py` (`SegmentedClause`, `segment_document`),
`risk_rules.py` (`_Ctx`, `_exclusion_reason`) and `tables.py`
(`Clause`), and confirmed on DEV by probe1.

| Field | Decoy 13.2 (numbered) | Genuine 13.1 (numbered) | Genuine survival (unnumbered) |
|---|---|---|---|
| `clause_type` | `survival` | `survival` | `survival` |
| `classification_confidence` | medium | high | medium |
| `secondary_candidate` (rival) | None | None | None |
| `parent_ordinal` / `parent_clause_id` | None | None | None |
| `clause_number` | `13.2` | `13.1` | None |
| `heading` | None (section heading sits on 13.1) | `Survival and General` | `SURVIVAL AND GENERAL` |
| `text_content` | whole-agreement text | stay-in-force text | stay-in-force text |
| `classifier_version` | `m2c-rules-7` | `m2c-rules-7` | `m2c-rules-7` |
| winner score / matched keywords | **not stored** | **not stored** | **not stored** |
| inherited flag | **does not exist** | **does not exist** | **does not exist** |

`_classify_v2` returns `(label, winner_score, rival, overridden)`.
The inheritance branch triggers exactly when `winner_score == 0 and
not overridden`. Probe1's oracle call shows: decoy 13.2 →
`(definitions, 0, None, False)`; genuine survival → `(survival, 1,
None, False)` — in all 6 R3 DEV contracts. So the inherited-ness of
13.2 **is** determinable at classification time, but the value is
discarded before persistence: `segment_document` stores only the label,
the confidence (medium — the inheritance cap), and the rival. No
persisted row, and no in-memory `SegmentedClause`, records that a
label was inherited, nor the winner score, nor the matched list.

Consequences:

- **(B) as stored provenance is impossible.** There is no field whose
  value distinguishes 13.2 from the genuine unnumbered survival clause
  except the text itself (and, incidentally, clause-number presence).
- The only runtime-visible discriminator between the decoy and the
  genuine unnumbered partner is **(numbered ∧ medium confidence)** —
  the (B-proxy) heuristic (§5.3). It works on DEV only because no
  genuine numbered survival clause on DEV is medium for another reason.
- `secondary_candidate` is useless here: the decoy's rival is None
  (score 0, no contest), so X-03 cannot exclude it — X-03 needs a
  contested rival, and inheritance produces an *uncontested* wrong
  label. This is why the decoy sails through every existing exclusion.
- The X-03 persistence (migration 010) records only the rival. There
  is no second provenance column to repurpose, and inventing one is a
  schema change (see §5.4).

## 4. Approach (A) — first survival-labelled clause

**Definition.** Replace `checked = <last>` with `checked = <first
non-excluded survival-labelled clause>`.

**DEV evidence.** Partner identity 6/6 on R3 DEV (probe2) and 30/30
across the 30 DEV contracts of the five corpora that carry a two-clause
CS annotation (probe3). End-to-end on R3 DEV: 194/0/8, P 1.000 /
R 0.960, CS 18/18 = 1.000, indemnity 24/0/0 — identical to (C) and to
(B). On m3b-r2 DEV it also fixes the second instance: CS 16/16,
overall 143/8/7. No measured failure anywhere on DEV.

**Why it is rejected anyway.** It fails selection criterion 7 ("does
not assume the correct partner is always first") **by construction**:
the approach IS that assumption, with no content test behind it. Its
DEV success is positional luck, not evidence: in every DEV contract
the generator drafts the survival clause (13.1/14.1) before the
entire-agreement clause (13.2/14.2), so "first" and "correct" coincide
by construction of the fixture family, not by any property of the
clauses. The approach has no defence against:

- a contract drafting the entire-agreement clause *before* the
  survival clause (numbering order is a drafting choice, not a rule);
- any earlier survival-labelled decoy (e.g. a definitions or term
  clause inheriting `survival` from an earlier sibling — the same
  inheritance branch, one section earlier);
- a document with two genuine survival provisions, where the correct
  partner for a given confidentiality clause is the later one (the
  cross-reference listing check exists precisely because pairing is
  clause-specific, not positional).

(A) also fails criterion 2 in principle: it does not *reject* decoys,
it outruns them positionally — a decoy that happens to come first is
selected, and the finding is then emitted with a wrong partner and no
signal that anything is wrong. A design that is right only while the
generator keeps drafting in the same order is not generalizable, and
the ten criteria exist to prevent exactly this selection. **Verdict:
REJECTED — criterion 7, positional assumption with no content test.**

## 5. Approach (B) — exclude unsupported inherited labels

### 5.1 (B-oracle): the information exists, the runtime does not have it

**Definition.** Exclude a survival-labelled candidate when the
classifier gave it no keyword credit and no override — i.e. when
`_classify_v2` returns `winner_score == 0 and not overridden` — the
exact trigger of the inheritance branch. Select the last remaining
candidate.

**DEV evidence.** Oracle identification is exact on R3 DEV: 4/4 decoys
flagged, 0/6 genuine survival clauses flagged (probe1). End-to-end:
194/0/8, CS 18/18, indemnity 24/0/0 (probe2) — identical to (A) and
(C). No DEV counterexample.

**Why it is not selected.** Two independent problems:

1. **It cannot be implemented from what the rule receives.** §3 shows
   the score is discarded before persistence. Implementing the oracle
   needs either a new persisted field (§5.4, not authorized) or
   recomputing `_classify_v2` inside the rule engine at evaluation
   time — a new `risk_rules → segmentation` dependency, version-pinned
   per row (`classifier_version`), duplicating classifier internals
   (keyword tables, gates, credits) in a second call site that must
   then be kept in lock-step with every future classifier version.
   The rule engine today depends only on clause rows and
   `risk_text`; that layering is worth preserving for a one-rule fix.
2. **It is weaker than (C) on generality.** Score-0 inheritance is
   sometimes *correct*: the branch exists so a sub-clause that only
   elaborates its parent keeps the parent's label (docs/m2/02 §3.5).
   A genuine survival obligation living in such an elaborating
   sub-clause would score 0, inherit `survival` correctly — and (B)
   would exclude the only correct partner. No such case exists on DEV
   (all 6 non-gold survival-labelled segments across five corpora are
   decoys), but the mechanism exists in the code and in the design
   rationale for the branch. (C) handles that case correctly: if the
   sub-clause's text states survival, it qualifies regardless of how
   its label was produced. (B) tests a classifier-internal fact;
   (C) tests what the finding asserts — that the cited partner states
   a survival obligation.

**Verdict: NOT SELECTED — unimplementable from stored provenance
without a new field or a new cross-module coupling, and strictly
dominated by (C) on the correctly-inherited-partner case.**

### 5.2 (B-proxy): numbered ∧ medium confidence

**Definition.** Exclude a survival-labelled candidate when it is
numbered (`clause_number is not None`) and medium-confidence — the
only runtime-visible combination that separates the R3 decoy (numbered,
medium) from the genuine partners (numbered-high, unnumbered-medium).

**DEV evidence.** 6/6 partner identity on R3 DEV; 194/0/8, CS 18/18
(probe2). Across 30 DEV contracts in five corpora: **zero** genuine
gold-survival partners would be wrongly excluded (probe3).

**Why it is rejected.** Its premise is false in general. In
`segment_document`, medium confidence has three distinct causes: (i)
score-0 inheritance, (ii) a subject-test override, (iii) a recorded
rival (tie / close contest). The proxy treats "numbered ∧ medium" as
meaning (i), but (ii) and (iii) produce exactly the same stored values
for a genuine clause: a numbered survival clause that ties with another
type, or whose label rests on an override, is numbered-medium and
would be wrongly excluded — silently dropping the correct partner and
losing the finding (or, with fallback, re-selecting the decoy). No such
clause exists on DEV, so the proxy's DEV record is clean; but the
failure mode is present in the code paths, not hypothetical in the
sense of requiring new behaviour, and the proxy has no way to tell the
three causes apart. It is a heuristic inference of provenance, not
provenance, and it bakes a fact about the current fixture family
("genuine numbered survival clauses are always high") into a rule.
**Verdict: REJECTED — false premise (medium has three causes);
an inference, not evidence.**

### 5.3 What (B) would need (recorded, not implemented)

- **(B1) New persisted provenance field** (e.g. a boolean
  `label_inherited` / the winner score on `clauses`): a migration,
  a persist-path change in the segmentation service, and a new
  version registration. **NOT authorized by F-17 and not requested
  here.** If a future round wants (B), that round needs explicit
  authorization for the schema change, and the design in §5.1 (exact
  oracle condition, 4/4 + 0/6 DEV evidence) is ready to be picked up.
  This workstream does not create the field, the migration, or any
  code that reads one.
- **(B2) Recompute at rule time:** possible without a schema change
  but carries the coupling cost in §5.1(1). Kept as the fallback if
  (C)'s patterns prove unmaintainable in a future round — it is the
  second choice, not the selected approach.

## 6. Approach (C) — positive survival-evidence qualification (SELECTED)

### 6.1 Definition

A survival-labelled candidate qualifies as a CS-01 partner only when
its own operative text states a survival obligation. The test is
applied to `_operative_text(survival)` (genuine title headings are
stripped, so a heading that merely says "Survival" is not evidence),
evaluated **per sentence** (sentence split `(?<=[.!?])\s+`, the same
split M7 uses), with three frames, a negation guard, and a defined-term
guard (§6.3). Duration wording alone does not qualify. Among qualified
candidates the rule keeps its existing last-wins order. When no
candidate qualifies, the rule abstains (§6.5).

### 6.2 Why the obvious reuse fails (measured)

- **Reusing `_has_survival_pattern` (`_SURVIVAL_RES`) as the qualifier
  fails: it qualifies only 3/30 gold survival clauses** across five
  DEV corpora (probe3). The genuine survival text says "stay in
  force", not "surviv", and carries no duration number — the engine's
  own survival pattern was written for the *confidentiality* clause's
  duration wording (CS-02), not for survival-clause text.
- **The noun form is worse, not better.** `\bsurviv\w*` also fires on
  mere mentions ("Clause 13 (Survival)"), definitions ("'Survival
  Period' means … 2 years after …"), and exceptions ("Clauses 5 and 7
  do not survive termination") — battery 15/27 (§6.4). The qualifier
  must use verb forms plus frames, not the stem.

### 6.3 The pattern set (prototype v2, exact)

All patterns are case-insensitive, applied to one sentence of operative
text at a time. A sentence qualifies when any frame matches AND the
guards pass.

**Frames:**

- **F1 — survive-verb:** `\b(survive|survives|survived|surviving)\b`
  — "shall survive termination", "survives for 3 years after this
  Agreement ends". Verb forms only; the noun `survival` is
  deliberately excluded (it is a heading/mention word, §6.2).
- **F2 — continues-after:** `\bcontinues?\s+after\b` — "continues
  after termination". (One of the two `_SURVIVAL_RES` arms that does
  carry over.)
- **F3 — stay/remain/continue in force/effect/binding after end:**
  `\b(stay|stays|remain|remains|continue|continues)\b[^.;]{0,50}?\b(in\s+force|in\s+effect|binding)\b[^.;]{0,60}?\bafter\b[^.;]{0,50}?\b(ends?|terminat\w*|expir\w*)\b`
  — "shall stay in force after this Agreement ends", "shall remain
  binding after the expiry of this Agreement". This is the frame the
  gold survival clause actually uses; windows are bounded (50/60/50)
  so a frame cannot span unrelated sentences or whole clauses.

**Guards (per sentence):**

- **Negation guard:** if `not` / `never` / `no` occurs within 40
  chars before the frame match in the same sentence, that frame does
  not qualify the sentence ("No duty … shall survive the expiry",
  "This duty does not continue after termination"). The 40-char window
  was widened from 20 after the battery caught S-X2 at 31 chars.
- **Defined-term guard:** if a survive-verb is followed within 40
  chars by `means` in the same sentence, the sentence does not qualify
  ("'Surviving Obligations' means Clauses 2, 5 and 9" — a definition,
  not an obligation).

**Explicitly NOT a frame — duration:** `N years/months after …
ends/terminates` is not qualifying evidence. A duration states how
long something lasts, not that an obligation survives; definitions
("'Survival Period' means the period of 2 years after this Agreement
ends") and ordinary duties ("shall keep the price lists to itself for
6 months after this Agreement ends") both carry durations without
stating survival (§6.4: with-duration battery 24/27 vs 26/27 without,
and 88 vs 32 matches over all DEV segments).

### 6.4 Qualification precision/recall (DEV + synthetic)

**Partner-selection task** (the only task that matters for CS-01):
over the 36 survival-labelled segments in 30 DEV contracts across five
corpora (30 gold survival + 6 decoys: 4 × R3 13.2 + 2 × m3b-r2 14.2),
(C) v2 qualifies **30/30 genuine** and **0/6 decoys** — precision
1.000, recall 1.000 (probe3). On R3 DEV alone: 6/6 genuine, 0/4
decoys.

**All-segments census** (same corpora, every segmented clause tested,
to bound false qualification): the patterns match 32 segments in
total — the 30 gold survival clauses plus 2 confidentiality clauses
(m3c-r2-supply-01-c04, m3c-r2-distribution-01-c04). Those two are
**not errors**: their text genuinely states survival — "The duty to
keep the Supplier's price lists … confidential shall survive the
ending of this Agreement for three years." They are
confidentiality-labelled, so they never enter partner selection; the
match is correct detection of a survival statement in a clause of a
different type. The with-duration variant matches 88 segments (58
extra, mostly duration wording) and is rejected on that evidence.

**Synthetic battery** (27 cases authored for A3, probe3; classes the
task requires distinguished):

| Class | Cases | (C) v2 correct |
|---|---|---|
| genuine survival obligations | 7 (survive termination, survive + duration, stay in force, continues after, remain in effect, survive + 3 years, remain binding) | 7/7 |
| duration wording only | 3 | 3/3 rejected |
| entire-agreement language | 3 (incl. the R3 13.2 text verbatim) | 3/3 rejected |
| mere mentions of survival | 3 | 2/3 (S-M3 residual, below) |
| definitions | 2 | 2/2 rejected |
| exceptions / non-survival | 4 (do not survive, no duty shall survive, does-not-apply, does not continue) | 4/4 rejected |
| cross-references | 2 ("As stated in Clause 13 …", "Subject to Clause 13 …") | 2/2 rejected |
| term clauses, data-protection | 3 | 3/3 rejected |
| **Total** | **27** | **26/27** |

For comparison on the same battery: with-duration 24/27, noun
`surviv*` 15/27. The single (C) v2 miss is **S-M3**: "The Survival
section lists the clauses that continue after the end of the term."
The continues-after arm fires on a listing sentence. It is recorded
as a known residual, not hidden: the sentence does assert that listed
clauses continue, so the misfire is a weak-evidence case rather than a
nonsense match; no such sentence occurs in 1,300+ DEV clauses (1,332 gold DEV clauses across the five corpora); and
the clause would still have to be survival-labelled by the classifier
to reach partner selection. C3 must pin S-M3 as a measured residual in
a unit test (pass = documents the behaviour, not asserts it correct).

**Discrimination checklist (task-required classes):** genuine survival
obligations ✓ (7/7 synthetic, 30/30 DEV); duration wording ✓
(3/3 synthetic rejected, duration arm excluded by design); entire
agreement ✓ (3/3); mere mentions ✓ (2/3, S-M3 residual); definitions
✓ (2/2); exceptions ✓ (4/4); cross-references ✓ (2/2); other clauses
that inherit `survival` without expressing it ✓ (6/6 DEV decoys
rejected — the R3 and m3b-r2 entire-agreement clauses are exactly
this class).

### 6.5 End-to-end effect (R3 DEV)

Probe2 (in-memory `evaluate_rules`, harness-identical matching
including dedup to distinct keys; baseline reproduces doc 42 §7.3
exactly):

- Baseline: 190/4/12, P 0.979 / R 0.941, CS 14/18 = 0.778, indemnity
  24/0/0.
- Selected (C), all orderings/fallbacks equivalent on DEV: **194/0/8,
  P 1.000 / R 0.960, CS 18/18 = 1.000, indemnity 24/0/0.**
- Every CS-01 emission now pairs c03 with the gold partner (6/6).
  The 4 FPs and 4 FNs attributable to the defect disappear; the
  remaining 8 FNs are the pre-existing upstream losses (doc 42 §7.3).
- No other category moves: the change touches only CS-01's partner
  loop, and probe4 confirms the other four DEV corpora are either
  improved (m3b-r2) or byte-identical (m3c-r2, m3c-r1, m3c).

**Last vs first among qualified:** indistinguishable on DEV (exactly
one qualified candidate per contract everywhere). The design keeps
**last**, preserving CS-01's existing ordering convention — the
narrowest change. First-among-qualified is rejected on that ground,
not on evidence.

**No-qualified-partner behaviour:** abstain with a NEW distinct
abstention reason (not `A-02` — that reason means a pattern-based
abstention on the primary clause; not `A-07` — that is the
version-mismatch fail-closed check). Rationale: CS-01's finding is
defined by its two-clause evidence `[confidentiality, survival]`; a
finding emitted with a wrong partner is an unsupported finding, and
AGENTS.md rule 8 blocks unsupported findings from final reports.
Falling back to the last survival-labelled clause would preserve
exactly the known-wrong behaviour the fix exists to remove, so
fallback is rejected. When no survival-labelled clause exists at all,
the current code emits a conf-only candidate; the uniform rule
(abstain whenever no qualified partner exists) is specified here, and
C3 must confirm it against the existing CS-01 unit tests — on DEV the
two readings are indistinguishable (every DEV contract has a survival
clause, and the single-clause key is independently emitted by CS-03),
so either way the DEV numbers are 194/0/8. The coordinator may direct
the minimal variant (preserve conf-only emission when zero survivals
exist) without changing any measurement in this document.

## 7. Approach (D) — broader inheritance resemantics (DOCUMENTED ONLY)

**Definition.** Change the score-0 inheritance branch itself, e.g.:
a zero-score clause does not inherit a sibling's label (labels
`other`/low instead), or inherits only from a parent clause and never
from a sibling, or inherits only when the sibling's label is supported
by a heading match. A sibling variant: add an `entire_agreement`
keyword so "whole agreement" scores instead of inheriting.

**Advantages.** It fixes the mislabel at its source, so every consumer
of the label benefits — not only CS-01 but any current or future rule,
diagnostic, or display that reads a `survival` label. The decoy would
stop existing as a `survival` clause at all, which is the most direct
repair of the traced cause, and it would remove the whole class of
sibling-inheritance mislabels (R2's ranked cause 3, interim report
§3), not just the survival instance.

**Risks (why it is not selected and not implemented here).**

- **Global blast radius.** The inheritance branch runs for every
  zero-score clause under every classifier version (v1–v7) and every
  corpus. Changing it re-decides the label of every clause that
  currently inherits — including the cases the branch exists for
  (elaboration sub-clauses keeping a parent's label, docs/m2/02 §3.5)
  — and therefore re-opens every recorded DEV number (gold,
  segmentation, e2e, X-03) on every corpus, not just CS-01.
- **It is outside F-17.** The founder authorized a *targeted CS-01
  pairing correction* inside R3, with `m3b-rules-3` changes confined
  to CS-01 partner choice. A classifier/segmentation behaviour change
  is a different authorization, a different design round, and a
  different verification burden (full re-validation of all frozen
  versions, which exist precisely so old behaviour can be reproduced).
- **The keyword sibling is a separate change with its own risk.**
  "Whole agreement" as an `entire_agreement` keyword would fix this
  instance, but keyword additions are classifier changes: they need
  their own attestation (gap counts, FP cost on hard negatives) and
  would land in a new classifier version, not in a rule fix.
- **It does not dominate (C) even if authorized later.** Inheritance
  resemantics and (C) are compatible, not alternatives in the long
  run: (D) removes one source of decoys, (C) still guards partner
  selection against any decoy from any source (future inheritance
  shapes, future mislabels). If (D) is ever pursued, (C) stays valid
  and becomes defence-in-depth.

**Verdict: NOT SELECTED, NOT IMPLEMENTED — outside F-17, global
behaviour change, needs its own design round and authorization.**

## 8. Selection-criteria matrix (all 10 must hold)

| # | Criterion | (A) first | (B) exclude inherited | (C) qualify by evidence (SELECTED) | (D) resemantics |
|---|---|---|---|---|---|
| 1 | Selects the correct survival provision | ✓ 6/6 R3, 30/30 DEV | ✓ 6/6 (oracle) | ✓ **6/6 R3, 30/30 DEV** | ✓ (by removing the decoy) |
| 2 | Rejects unsupported survival-labelled decoys | ✗ positional only — a first decoy is selected | ✓ (oracle exact; proxy heuristic) | ✓ **6/6 decoys rejected on content** | ✓ (decoy relabelled) |
| 3 | Preserves legitimate CS-01 findings | ✓ CS 18/18 | ✓ CS 18/18 | ✓ **CS 18/18, overall 194/0/8** | ? unmeasured, global |
| 4 | Does not create an artificial FP-suppression mechanism | ✓ (re-pairs, does not suppress) | ✓ (re-pairs) | ✓ **re-pairs; abstains only when no partner states survival** | ✓ |
| 5 | Maintains evidence verification | ✓ (span is real) | ✓ | ✓ **strengthened: the cited partner span itself contains the survival frame** | ✓ |
| 6 | Does not depend on clause numbers | ✗ depends on document order (position) | ✓ (oracle) / ✗ proxy uses clause-number presence | ✓ **text only; no numbers, no positions** | ✓ |
| 7 | Does not assume the correct partner is always first | ✗ **FAILS by construction** | ✓ | ✓ **keeps last-wins; selection is by content** | ✓ |
| 8 | Does not alter the frozen classifier versions | ✓ | ✓ (recompute) / ✗ needs new field | ✓ **rule-only change; classifier untouched** | ✗ **alters segmentation behaviour for all versions** |
| 9 | Does not change other risk-rule behaviour | ✓ | ✓ | ✓ **CS-01 partner loop only** | ✗ changes labels for all rules |
| 10 | Is fully explainable in the completion report | ✓ (positional — weak) | ◐ (score-0 is explainable; proxy is not) | ✓ **"the cited clause states the survival obligation; here is the frame"** | ✓ |

(C) is the only approach holding all ten. It is also the narrowest
generalizable one meeting them: a bounded text test inside one rule,
using only data the rule already holds.

## 9. Measurements summary (all DEV; no TEST numbers exist in this document)

| Measurement | Value | Probe |
|---|---|---|
| Baseline R3 DEV e2e (reproduced) | 190/4/12, P 0.979 / R 0.941, CS 0.778, indemnity 24/0/0 | probe2 |
| Selected (C) R3 DEV e2e | **194/0/8, P 1.000 / R 0.960, CS 1.000, indemnity 24/0/0** | probe2 |
| (A) / (B-oracle) / (B-proxy) R3 DEV e2e | 194/0/8, CS 1.000 (tie — decided by §8, not by numbers) | probe2 |
| Partner identity, R3 DEV | (A) 6/6, (B) 6/6, (C) 6/6 | probe1/2 |
| Partner identity, 5 corpora / 30 contracts | (A) 30/30, (C) 30/30 | probe3 |
| (C) qualification, survival-labelled segments | 30/30 genuine qualified, 0/6 decoys qualified | probe3 |
| (C) qualification, all DEV segments | 32 matches: 30 gold survival + 2 genuine survival statements in confidentiality clauses (not candidates) | probe3 |
| (C) with-duration variant, all DEV segments | 88 matches (58 extra) — rejected | probe3 |
| (C) noun-`surviv*` variant, gold survival | 3/30 qualified — rejected | probe3 |
| (C) synthetic battery v2 | 26/27 (sole miss S-M3, residual) | probe3 |
| (B-oracle) identification | 4/4 decoys, 0/6 genuine flagged (R3) | probe1 |
| (B-proxy) wrongful exclusions | 0 on 30 DEV contracts | probe3 |
| m3b-r2 DEV, baseline → (C) | CS 0.875 → 1.000; overall 141/10/9 → 143/8/7 | probe4 |
| m3c-r2 / m3c-r1 / m3c DEV, baseline → (C) | byte-identical (187/0/15, 196/1/6, 182/1/12) | probe4 |
| Gold level | 202/0/0 under baseline; rules cannot change gold (C3 to re-verify) | — |

Probe files (NOT committed to the repo; under
`~/workspace/pactscope-verify/a3/`): `probe1_survival_segments.py`,
`probe2_variants_e2e.py`, `probe3_qualification_census.py`,
`probe4_cross_corpus.py`, `c_patterns.py` (the v2 pattern set).
All probes are read-only: real extraction + real segmentation +
in-memory `evaluate_rules`; no DB use, no repo modification, no TEST
access (probe3/4 filter manifests to `splits['dev']` before reading
any contract; the R3 probe uses the DEV-only extract).

## 10. Specification for workstream C3 (implementation)

C3 implements exactly this section. Anything not listed here is out of
scope for C3; anything listed here as "confirm" needs the coordinator's
ruling before C3 changes it.

### 10.1 Files and change surface

- **Only** `backend/app/services/risk_rules.py`: one new helper
  (`_has_positive_survival_evidence`, §10.2) and the partner-selection
  block of `_rule_confidentiality_survival_01` (§10.3). No classifier
  file, no test-file change to production assertions except the new
  tests in §10.5, no migration, no schema change, no new DB field.
- **Versioning (confirm with coordinator):** do NOT silently amend
  `m3b-rules-3`. The CS-01 behaviour change must be registered as a
  NEW rule version (recommendation: `m3b-rules-4`, confined to the
  CS-01 partner selection, following the v6/v7 precedent that one
  version string must never mean two behaviours). That means:
  `RULE_SET_VERSION` + the module docstring + the gate test's
  `PACTSCOPE_M3C_R3_RULE_VERSION` default path, in the same
  three-places-together style as doc 42 §2.2/§6. The corpus was
  authored against `m3b-rules-3` (manifest `rule_set_version` stays
  `m3b-rules-3` — the authored-against pin, not the evaluated
  version, exactly as the v7 amendment did for the classifier).
  If the coordinator directs otherwise, record the direction and
  its reason in the C3 report; do not decide it silently.
- **Do not** import `segmentation` from `risk_rules` (no recompute
  path), do not add a keyword, do not touch `_SURVIVAL_RES`,
  `_has_survival_pattern`, CS-02, CS-03, `_exclusion_reason`, or the
  cross-reference listing loop.

### 10.2 The helper (exact)

```python
# Positive survival-evidence qualification (M3-C-R3 A3, doc 43 §6.3):
# a survival-labelled clause is a CS-01 partner candidate only when its
# own operative text states a survival obligation. Duration wording
# alone is NOT evidence; the noun "survival" is NOT evidence.
_POSITIVE_SURVIVAL_FRAMES = (
    re.compile(r"\b(survive|survives|survived|surviving)\b", re.IGNORECASE),
    re.compile(r"\bcontinues?\s+after\b", re.IGNORECASE),
    re.compile(
        r"\b(stay|stays|remain|remains|continue|continues)\b[^.;]{0,50}?"
        r"\b(in\s+force|in\s+effect|binding)\b[^.;]{0,60}?"
        r"\bafter\b[^.;]{0,50}?\b(ends?|terminat\w*|expir\w*)\b",
        re.IGNORECASE,
    ),
)
_POSITIVE_SURVIVAL_NEGATION = re.compile(r"\b(not|never|no)\b", re.IGNORECASE)
_POSITIVE_SURVIVAL_DEFINED_TERM = re.compile(
    r"\b(survive|survives|survived|surviving)\b[^.;]{0,40}\bmeans\b", re.IGNORECASE
)
_SENTENCE_SPLIT_RE_CS01 = re.compile(r"(?<=[.!?])\s+")


def _has_positive_survival_evidence(operative_text: str) -> bool:
    """True when one sentence of `operative_text` states a survival
    obligation through a bounded frame (§6.3). A heading is never
    evidence: callers pass `_operative_text(clause)`, which strips a
    genuine title heading."""
    for sentence in _SENTENCE_SPLIT_RE_CS01.split(operative_text):
        if _POSITIVE_SURVIVAL_DEFINED_TERM.search(sentence):
            continue
        for frame in _POSITIVE_SURVIVAL_FRAMES:
            match = frame.search(sentence)
            if match is None:
                continue
            if _POSITIVE_SURVIVAL_NEGATION.search(
                sentence[max(0, match.start() - 40):match.start()]
            ):
                continue
            return True
    return False
```

Notes for C3: the sentence split is defined locally in `risk_rules.py`
(deliberately — do not import the segmenter's split and do not import
`segmentation`); the 40-char windows are the measured values from §6.3
(negation widened 20 → 40 on the S-X2 battery case; definition guard
40 on S-F2). Do not widen any window without a fresh attested gap and
a re-run of the battery + census.

### 10.3 The CS-01 change (exact)

In `_rule_confidentiality_survival_01`, keep everything up to and
including the cross-reference listing loop **unchanged** (primary
exclusion, `_has_survival_pattern` A-02 abstain on the primary,
listing loop over ALL survival-labelled clauses, listing A-02
abstain). Replace only the partner loop:

```python
# Before (m3b-rules-3):
#   checked = None
#   for survival in survivals:
#       if _exclusion_reason(survival, ctx, "confidentiality_survival") is not None:
#           continue
#       checked = survival
# After (doc 43 §6):
qualified = [
    survival
    for survival in survivals
    if _exclusion_reason(survival, ctx, "confidentiality_survival") is None
    and _has_positive_survival_evidence(_operative_text(survival))
]
checked = qualified[-1] if qualified else None
if checked is None:
    abstentions.append(
        _abstain(
            "m3b-confidentiality_survival-01",
            "confidentiality_survival",
            clause,
            "<NEW DISTINCT REASON — C3 to define, not A-02, not A-07>",
        )
    )
    continue
```

The evidence construction, `_make_candidate` call, severity
(`medium`), title, pattern, reason, and severity rationale are
unchanged. The candidate's evidence stays `[confidentiality,
partner]`; the partner span now contains the survival frame, so
evidence verification passes on the same mechanics as today and the
finding is self-supporting (criterion 5).

### 10.4 What C3 must NOT do

- No fallback to the last survival-labelled clause when none qualify
  (rejected in §6.5 — it preserves the known-wrong behaviour).
- No duration arm, no noun-`surviv*` arm, no first-among-qualified
  (all rejected in §6 with measurements).
- No change to the listing loop (a decoy that lists the confidentiality
  clause still abstains A-02 — documented non-change; on DEV no
  survival clause lists c03, so this is unmeasured and out of scope).
- No change to the no-survival-at-all path beyond §6.5's uniform
  rule, and confirm that reading against existing CS-01 unit tests
  before implementing (see §10.5).
- No (B) recompute, no new DB field, no (D) inheritance change.

### 10.5 Tests C3 must add (design specifies; C3 writes them)

Unit tests in `backend/tests/unit/test_risk_rules.py` (or the
CS-01 test home C3 identifies), all with invented parties/texts
following the v6/v7 file conventions — no corpus clause text copied:

1. **Helper tests, one per battery case** (27 cases from §6.4,
   including the S-M3 residual pinned as measured behaviour, the
   S-F2 definition guard, the S-X2/S-X4 negation guards, the
   duration-only rejections, and a heading-only case: a clause whose
   only survival signal is its heading must NOT qualify).
2. **CS-01 partner tests (synthetic documents, invented parties):**
   numbered decoy-last (the R3 shape), decoy-first (proves the fix
   is not positional), unnumbered single partner, two qualified
   partners (last wins), no qualified partner → abstains with the NEW
   reason and emits nothing, cross-ref listing still abstains A-02,
   genuine inherited partner qualifies (a survival sub-clause whose
   label comes from inheritance but whose text states survival —
   the case (B) would get wrong).
3. **Red-green:** the new partner tests must fail under `m3b-rules-3`
   code (wrong partner / emitted instead of abstained) and pass under
   the new version. Record the red-phase counts as C2 did.
4. **Regression:** existing CS-01/CS-02/CS-03 unit tests unchanged
   and passing; `ruff check` + `ruff format --check` + `mypy` clean
   on `risk_rules.py`.

### 10.6 Verification C3 must run (DEV only)

1. The R3 DEV harness (DEV-mode gate test): expect **194/0/8,
   P 1.000 / R 0.960, CS 18/18 = 1.000, indemnity 24/0/0**,
   gold 202/0/0 — i.e. exactly the probe2 numbers, now through the
   real harness (probe2 is a simulation; the harness is the proof).
2. Older DEV corpora under the new rule version: m3c-r2 187/0/15,
   m3c-r1 196/1/6, m3c 182/1/12 unchanged; m3b-r2 143/8/7
   (CS 16/16) — the probe4 predictions.
3. Full backend suite + lint/type checks on the C3 branch; the frozen
   TEST gate is workstream E's job, once, after implementation freeze
   — C3 must not run it.
4. The completion report must state the new rule version, the new
   abstention reason, and the S-M3 residual.

## 11. Risks, residuals, and open questions

- **R1 — S-M3 residual.** The continues-after arm fires on a listing
  sentence ("The Survival section lists the clauses that continue
  after the end of the term"). No such sentence occurs in 1,300+ DEV
  clauses (1,332 gold DEV clauses across the five corpora); the clause would still need a `survival` label to be a
  candidate. Pinned as measured behaviour (§10.5.1); not fixed by
  narrowing the arm, because the sentence does assert continuation.
- **R2 — thin attestation.** The stay-in-force frame is attested by
  30 DEV gold survival clauses that all share one generator's
  phrasing ("shall stay in force after this Agreement ends"). The
  survive-verb and continues-after arms are attested only by the
  synthetic battery (7 genuine cases), not by corpus clauses. A fresh
  corpus with different survival phrasings could miss — that is what
  the next round's fresh corpus is for, and the gate (not this design)
  will judge it. Do not widen windows or add frames to chase
  hypothetical phrasings without attested gaps.
- **R3 — generator-voice limit.** All DEV evidence comes from one
  generator family (five corpora, five voices, same annotation
  structure). The 30/30 partner-identity record is strong inside
  that family and weak outside it; the design's defence outside it
  is the content test itself (§6.1), not the counts.
- **R4 — the listing loop (documented non-change).** A decoy that
  cross-refers to the confidentiality clause still abstains the
  finding A-02 (§10.4). Unmeasured on DEV; a future round may scope
  the listing check to qualified partners, with its own evidence.
- **R5 — abstention-reason vocabulary.** The new reason string is
  C3's to define (not A-02, not A-07). It must be distinct,
  greppable, and pinned by a test, so abstention audits can tell
  "no survival clause lists it" apart from "no survival clause
  states survival".
- **Open question for the coordinator:** the new rule version's number
  (`m3b-rules-4` recommended, §10.1) and the uniform-vs-minimal
  no-survival-at-all reading (§6.5). Neither changes any DEV number
  in this document.

## 12. Scope, TEST independence, and provenance of this document

- **Design only.** This workstream changed no production code, no
  classifier, no rule, no test, no migration, and no version
  registration. The only committed file is this document.
- **DEV evidence only.** All measurements use R3 DEV (DEV-only
  extract), four older DEV corpora (manifests filtered to
  `splits['dev']` before any contract was read), and synthetic
  examples authored for A3. No TEST gold label, prediction, or
  metric was used. The pre-freeze TEST layout summary in doc 39 §5
  was not used to tailor any pattern or threshold; no approach in
  this document depends on TEST contract layout, numbering, or
  clause identity, and no rule selects by clause number, position
  in a specific contract, or DEV gold identity.
- **No hardcoding.** The selected approach reads only operative
  clause text. It does not reference 13.1/13.2, any clause number,
  any contract id, or any gold annotation.
- **No new DB field.** None is created; §5.4 records what (B) would
  need if a future round pursues it, without implementing it.
- **Sources read:** interim coordinator report §3; doc 42 §7.3
  (trace) and §2.1/§7.2 (M7 provenance); doc 39 §§1–5, 11, 13
  (DEV sections and design constraints only); `risk_rules.py`
  CS-01/CS-02/CS-03, `_exclusion_reason`, `_Ctx`, `_SURVIVAL_RES`;
  `segmentation.py` `_classify_v2`, `_score_types`,
  `segment_document` inheritance branch; `tables.py` `Clause`;
  the `agent-evaluation-and-regression` and
  `frozen_evaluation_gate` skills (thresholds written before
  measuring; TEST unspent; corpus never reused for tuning).
- **What this document is not:** it is not an implementation, not a
  gate result, and not a merge decision. The gate still runs once,
  after C3's implementation freeze, under workstream E.

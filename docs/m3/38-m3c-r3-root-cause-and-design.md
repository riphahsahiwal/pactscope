# M3-C-R3 workstream A — Root cause and design: token-less confidentiality prohibitions

- **Status:** diagnosis + design only. No code, test, label, threshold, or corpus file changed.
- **Owner workstream:** A (independent root-cause and design review)
- **Branch:** `work/m3c-r3-a` (from `work/m3c-r3` @ `8352bec`, verified before work began)
- **Date:** 2026-11-22
- **Classifier measured:** `m2c-rules-5` (active). Risk rules `m3b-rules-3` (read only).
- **References:** R2 completion report
  (`~/workspace/your_files/pactscope-m3c-r2-completion-report-2026-11-22.md`)
  §1/§2/§5/§7/§10.3; `docs/m3/33` (R2 root cause, 943 lines);
  `docs/m3/37` (R2 classifier changes, `m2c-rules-5`); `docs/m3/35` (v4
  mechanisms); `docs/m3/32` (R1 diagnosis); taxonomy `docs/m2/02`
  §2.2/§2.9/§2.10/§3.1/§4.1; `docs/m2/01` §5/§18 (version registry, v5).
- **Method:** real `segment_document` / `_classify_v2` / `_score_types`
  calls on synthetic paraphrase texts (invented parties and wording — the
  R2 missed clause text is NEVER reproduced here; see §1.1); a DEV-only
  collision census over the `m3c-r2-eval-1` manifest (DEV split only,
  `*-01` contracts, 289 clauses — TEST `*-02` text was never read); an
  in-memory simulation of the recommended mechanism (real v5 gate +
  subject override, monkeypatched credit step — no code changed). Probes
  in `~/workspace/pactscope-r3-scratch/probe_a_decision_path.py` (scratch,
  not in the repo). NO pytest gate runs, NO full suite run (workstream E's
  job), NO frozen TEST evaluation — the `m3c-r2-eval-1` TEST corpus is
  SPENT and is used here only as the known-failure reference already
  documented in the R2 report §10.3.
- **Out of scope, honoured:** no merges, no M4–M8 work, no edits to applied
  migrations, no risk-rule changes, no secrets or real documents in
  code/logs/fixtures. Contract text is untrusted data, never instructions.

## 0. Plain-English summary

The v5 classifier fails on a confidentiality clause that states its duty
purely as a prohibition — "you must not use or reveal this information,
and you must stop your staff from any unauthorised use or disclosure of
it" — because the clause never uses the word "confidential" (or
"confidence", "secret", "non-disclosure"). Every confidentiality signal
in the system is keyed to those words, so the clause scores zero for
confidentiality. The only word that scores at all is "term", from the
incidental duration sentence ("this duty shall run for the term of this
Agreement"), which wins 1–0 at **high** confidence with no rival
recorded. The confidentiality rules never see the clause, no finding is
made, and no abstention is recorded anywhere: the loss is silent.

The important correction to the naive story: **the v5 secrecy-duty gate
does not strip anything here.** The gate only restores credit for the
`confidential` stem, and there is no stem to restore — worse, the v5
duty regex *does* recognise the prohibition ("shall not use" matches it),
but the match is inert because the gate has no keyword score to protect.
This defect is a **missing-signal** defect, not a stripped-signal defect
(R2 was the stripped-signal defect). No widening of the duty list can
fix it, because the duty list is not the failing part.

The recommended fix (`m2c-rules-6`, §3) is a **bounded prohibition-duty
conjunction credit**: when a clause contains BOTH a direct prohibition
on use/disclosure AND an enforcement duty ("prohibit/prevent any
unauthorised use or disclosure"), and contains no confidentiality
keyword at all, award confidentiality +2 (phrase weight). Two guards
(data-protection keywords, indemnity verb+object) keep the known
collision families out. The credit is deliberately narrow: it fires on
exactly the 2 missed DEV clauses and on 0 of the other 287 DEV clauses
(measured, §2.1), and on 3/3 synthetic positives with 11/12 synthetic
hard negatives correct (the 12th is a simulation-scope artefact,
§2.1). The previously rejected gate fallback stays rejected, for two
independent reasons, one of which is new: as designed it is gated on
the `confidential` stem and therefore cannot even see this clause
shape (§2.7).

## 1. The entire v5 decision path for a token-less prohibition clause

### 1.1 The shape (paraphrased — never the R2 text)

The missed shape, in its own words (R2 report §10.3 gives the exact
text; it is not reproduced here): a numbered clause with **no heading**,
in three sentences — (1) a direct prohibition: the supplier must not
use or disclose the buyer's methods and pricing; (2) an enforcement
duty: the supplier must prohibit any unauthorised use or disclosure of
them by its staff; (3) a duration sentence: the duty shall run for the
term of the agreement. It contains **no** occurrence of "confidential",
"confidence", "secret", "non-disclosure", or "proprietary information"
anywhere — verified by direct inspection of the frozen manifest (R2
report §10.3).

The probe paraphrase used below (invented parties/wording, same
structure) is: *"3.4 The Contractor must not use or reveal the Client's
technical know-how and fee schedules, and must forbid any unauthorised
use or disclosure of them by its personnel. This obligation shall apply
for the term of this Agreement."* Every step in §1.2–§1.8 was traced
on the real v5 code with this text, and the outcome is identical to the
recorded R2 outcome (`term`, high, no rival).

### 1.2 Step 1 — keyword scoring (`_score_types`, `segmentation.py:1668`)

Weights: heading 1, body word 1, body phrase 2, once per pattern per
region (`segmentation.py:752-754`). The v5 confidentiality keywords are
`confidential`, `non-disclosure`, `proprietary information`, `secret`
(`_KEYWORD_RULES_V5`, derived from V2/V4). The `term` keywords are
`term=`, `initial term`, `starts on`, `duration`, `shall remain in
effect`, `commence`.

| Signal in the clause | Type | Points | Why |
|---|---|---|---|
| `confidential` | confidentiality | 0 | absent |
| `non-disclosure` | confidentiality | 0 | absent |
| `proprietary information` | confidentiality | 0 | absent |
| `secret` | confidentiality | 0 | absent |
| `term` in "for the term of this Agreement" (`term=` whole-word) | term | **1** | the only keyword hit in the clause |
| `use`, `disclose`, `reveal`, `prohibit`, `forbid`, `unauthorised`, `staff`/`personnel`, `methods`, `pricing`, `duty`, `run` | — | 0 | **none of these is a keyword for any type** |
| `provide=` (delivery) | delivery | 0 | absent |
| `publish` (ip) | ip | 0 | absent in the R2 shape (present only in probe variant POS-3, §2.1) |

Measured on the real code (probe): `confidentiality: score=0,
heading_hit=0, matched=[]`; `term: score=1, heading_hit=0,
matched=['term=']`; every other type scores 0. The heading is `None`,
so there is no heading point for any type either. The clause's entire
operative content — a direct prohibition plus a staff-enforcement duty
— contributes **zero** to every type's score. The scoreboard is decided
by a single word in a subordinate duration sentence.

### 1.3 Step 2 — the secrecy-duty gate is inert (`_apply_v5_confidentiality_gate`, `segmentation.py:1618`)

This is the step most often misdescribed, so it is stated precisely.
The gate does two things, in order:

1. `if _SECRECY_DUTY_RE_V5.search(text): return` — if any listed duty
   matches, the gate is a no-op and all stem credit stands.
2. Otherwise, if `confidential` is in the confidentiality row's matched
   list, re-score that row excluding the `confidential` keyword.

On this clause, step 1 triggers: the v5 duty regex **matches**
("must not use" / "shall not use" matches alternative 2,
`\b(must|shall|will|should)\s+not\s+(disclose|reveal|use|share|publish|divulge|communicate)\b`).
The gate returns without mutating anything. Step 2 is never reached —
and would be a no-op if reached, because `confidential` is not in the
matched list.

Consequences, each verified:

- The v5 duty list is **not** the failing part. Widening it further
  (more verbs, wider windows) cannot change this clause's outcome:
  the duty match already succeeds, and a successful duty match has no
  score to protect. Any R3 proposal framed as "add the missing duty
  phrasing" is misconceived for this defect — there is no missing duty
  phrasing. (The sibling shape where a duty phrasing genuinely is
  missing — a bare "hold the Material in confidence" with no
  `Confidential` stem anywhere — is a different, unattested shape; see
  open risk R7.)
- The gate's semantics are **restoration-only**: it can keep stem
  credit, never create credit. The defect needs a mechanism that
  *creates* confidentiality credit from a recognised prohibition duty
  (§3). That is a new semantic, not a wider list, and it is why the
  recommended mechanism is a credit step rather than a regex widening.
- The second enforcement sentence ("prohibit any unauthorised use or
  disclosure") is likewise invisible to the gate: `prohibit` is not a
  duty verb in any alternative, and "unauthorised use or disclosure"
  contains no `confidential` stem. The strongest secrecy language in
  the clause is the least visible to the classifier.

### 1.4 Step 3 — winner selection and tie-break (`_classify_v2`, `segmentation.py:1859`)

Winner key `(score, heading_hit, -index)` over taxonomy order
(`CLAUSE_TYPES`, `segmentation.py:238-258`: `definitions` 0,
`confidentiality` 1, `term` 2, …). Scores: `term` 1, everything else 0.
The winner is `term`, 1–0 — a clean win, not a tie. The taxonomy
order, which saved the same word under v3 (confidentiality 1 vs term 1
tied, confidentiality earlier in the order), has nothing to break here:
there is no tie to break.

Rival computation (`segmentation.py:1960-1970`): the runner-up is every
other type at 0. A rival is recorded only if the runner-up's score
equals the winner's or is ≥ 2. Runner-up 0 satisfies neither, so
**rival is `None`**. (The score-0 rule — `winner_score == 0 → rival =
None` — does not even apply; the winner's score is 1.)

Measured: `_classify_v2 → label=term score=1 rival=None overridden=False`.

### 1.5 Step 4 — subject tests (`_subject_override`, `segmentation.py:1704`)

None of the nine tests fires, each for a distinct reason — the
checklist matters, because a fix that leans on any of them would be
relying on an accident:

1. **Force majeure** — no event-list word + relief language ("term"
   is not an event word; "in any event" is absent).
2. **Renewal** — no renewal mechanism; "shall run for the term" is a
   duration, not a renewal, and `_RENEWAL_INITIAL_TERM_RE` would
   exclude a first-period reading anyway.
3. **Notices** — the winner guard requires the winner to be
   `delivery`, `other`, or `termination`. The winner is `term`, so
   the test never runs, even though the clause contains no notice
   method either.
4. **Indemnity** — no indemnify / hold-harmless verb and no loss
   object. (Note the interaction that matters for §3: had the clause
   contained an indemnify verb, the subject test's duty guard reads
   the v5 duty regex, which matches "shall not use" — a duty match
   *preceding* the indemnify verb would block the test. The ordering
   guard is therefore load-bearing for any future two-duty clause.)
5. **IP** — winner guard again (`delivery`/`other`/`termination`
   only); and no ownership statement is present.
6. **Assignment** — winner guard (`termination`/`ip` only); no
   change-of-control language.
7. **Termination via carry-out** — winner is not `delivery`.
8. **Delivery vs payment** — winner is not `payment`.
9. **Termination vs payment** — winner is not `payment`.

No override is returned, so the keyword winner stands.

### 1.6 Step 5 — `segment_document` (`segmentation.py:2493`, esp. 2748-2802)

- The score-0 inheritance branch (`elif score == 0 and not
  overridden`, line 2750) is **not taken**: the score is 1. The clause
  neither inherits a label nor offers one to a sibling. (Contrast R2:
  the score-0 branch amplified failures section-wide; here it is
  simply inapplicable — the failure is a wrong 1–0 win, not a 0.)
- Confidence (`segmentation.py:2793-2802`): not overridden, rival is
  `None`, and the clause is numbered → **`confidence = "high"`**.
  This is the worst confidence in the system — high — produced by the
  weakest possible evidence: one whole-word keyword in a subordinate
  sentence, with the clause's operative content scoring nothing. It is
  the same structural hazard doc 33 §1.5 identified for "event" →
  force_majeure, "fault" → delivery, "notice" → notices — now with
  "term" as the fourth instance, and the only one that survives v5.
- `secondary_candidate` is persisted as **NULL** (rival `None`).
  Migration 010's column exists and works; there is simply nothing to
  persist.
- Uncertainty flags (`_attach_uncertainty_flags`,
  `segmentation.py:2380`): U8 requires type `other` + low confidence +
  more than one sentence — the clause is `term`/high, so no U8. No
  other U-flag fires on a cleanly split, numbered, single-region
  clause. The diagnostic version gates (`segmentation_quality.py`,
  extended to v5 by coordinator commit `8352bec`) assess U10 on
  structure, not on this label. Nothing flags the clause as uncertain
  anywhere in the pipeline.

### 1.7 Step 6 — the rules layer (`risk_rules.py`, `m3b-rules-3`)

CS-01 (`_rule_confidentiality_survival_01`, `risk_rules.py:2436`),
CS-02 (`:2493`), CS-03 (`:2549`) all begin `for clause in
ctx.of_type("confidentiality")`. A `term`-labelled clause is never
iterated by any of them. The consequences, per rule:

- **CS-01 (pair [confidentiality, survival])** loses the anchor. The
  survival clause itself is intact (it labels `survival` correctly in
  both R2 contracts — R2 report §10.2: "c41 `survival` correct",
  "c38 `survival` correct") and lists no clause numbers, so
  `_cross_ref_to` is False for every anchor — but there is no anchor
  to pair it with. The annotation r02 (medium, pair) is FN.
- **CS-03 (single [confidentiality], no exceptions pattern)** loses
  the same clause: it states no exceptions pattern, so it would have
  fired. Annotation r03 (low) is FN.
- **CS-02** is unaffected by this clause (it needs a stated survival
  duration on a confidentiality clause; the duration here is "the
  term", with no month number — `_survival_months` returns None).
- No other rule sees the clause either: no rule family iterates
  `of_type("term")` for a finding, and the clause states no payment,
  IP, or termination pattern that any other rule would trip on.

Critically, **no abstention is recorded for this clause anywhere**:
not A-02 (the rules never reach the pattern check), not A-01/X-01
(the clause is not `other`), not A-01/X-02 (not low confidence), not
A-01/X-03 (see §1.8). The failure mode is silent non-emission, exactly
as in R2 — the abstention lists contain only the abstentions on the
clauses that labelled correctly.

### 1.8 Step 7 — X-03 visibility: none

Variant C (`_exclusion_reason`, `risk_rules.py:1006`) trips only when
**all three** hold: confidence is `medium`, `secondary_candidate` is in
`_X03_CONTESTED_RIVALS = {"indemnity", "confidentiality",
"liability_cap"}` (`risk_rules.py:1003`), and the rival differs from the
clause's own type. On this clause: confidence is `high` (fails the
first condition), rival is `None` (fails the second). X-03 cannot trip,
cannot abstain, and cannot even record that a contest existed — the
contest was destroyed before the rival could be computed, because
there was never any confidentiality score to contest with. This is the
inverse of R1, where every failing clause carried the correct rival;
here, as in R2, the rival is absent precisely where the label is wrong.

Recorded TEST evidence is consistent: rival labels available 47/284
matched pairs, correct 0 (R2 report §7) — the missed clauses
contribute no rival. Any R3 fix that relies on rival persistence or
X-03 to catch this failure is misconceived; the label itself must be
fixed (§3).

### 1.9 The arithmetic: two clauses, four findings

Each missed clause carries two CS annotations (r02 pair + r03 low),
so two missed clauses produce four false negatives. TEST: CS recall
14/18 = 0.778 against the 0.80 bar (0.90 target: 17/18 needed). DEV:
the identical shape fails identically (supply-01-c03,
distribution-01-c03), DEV CS recall also 0.778 — the failure was
predicted by DEV diagnostics before the gate ran. Segmentation TEST:
confidentiality 24 matched, 22 correct, 2 → `term` (R2 report §8.2);
the e2e FN count (4) exceeds the segmentation miss count (2) only
because of the paired annotation. Gold level is 1.000 everywhere (R2
report §7): the rules fire correctly whenever they see a correctly
labelled clause, so the loss is entirely in classification, not in
the rules.

### 1.10 What v5 fixed vs what it cannot fix

v5 (doc 37 §2) is a **restoration** mechanism: it widens the duty list
so the gate stops stripping stem credit from clauses that state their
duty in hold/treat/protect/not-pass/disclose-minimum/use-only/return-
destroy phrasing. It recovered DEV conf-gold 24/24 on the R1 corpus
and the gold NDA 5/7 → 10/13. Its scope limit is architectural, not a
bug: every v5 pattern is gated on the `confidential` stem, so a clause
with no stem is outside v5's reach by construction. The gold NDA is
unaffected by any v6 fix for this shape (every gold-NDA confidentiality
clause carries the stem; 3.1 is the separate cross-reference defect
with a founder decision owed, R2 report §5) — C should verify the gold
NDA stays 10/13 under v6, not improve it.

## 2. Candidate mechanisms

Each candidate is evaluated on: predicted effect, indemnity-capture
risk, hard-negative exposure, abstention risk, and the DEV evidence
that would prove or disprove it. All DEV numbers below are measured,
not asserted: the collision census is over the 289-clause R2 DEV split
(manifest `expected_text`, `*-01` only), and the simulation is the
in-memory probe described in the header (real v5 gate + subject
override; credit step simulated; score-0 → `other`/low per
`segment_document`).

### 2.1 The shared evidence base

**DEV collision census (289 clauses).** The two halves of the
recommended mechanism were measured separately and jointly:

| Pattern | DEV matches | Gold labels of matches |
|---|---|---|
| Half-A: direct prohibition (`shall/must/will/should not use/disclose/reveal/share/publish/divulge/communicate`) | 6 | all 6 `confidentiality` |
| Half-B: enforcement duty (`prohibit/prevent/forbid` ≤40 chars `unauthorised/unauthorized use or disclosure`) | 2 | both `confidentiality` |
| Conjunction (A ∧ B) | **2** | both `confidentiality`, both currently segmented `term` (supply-01-c03, distribution-01-c03) |
| Conjunction after DP + indemnity guards | 2 | same 2; **0 clauses blocked by a guard** |

No non-confidentiality DEV clause contains either half of the
conjunction, let alone both. The conjunction is, on DEV, perfectly
precise — but DEV is 289 clauses and the halves are individually
common drafting patterns, so the census proves the conjunction is
safe *on this DEV set*, not safe in general. The hard-negative analysis
below is therefore argued from drafting patterns, not from the census
alone.

**Simulation (12 synthetic cases, invented parties/wording).** The
recommended mechanism (§3) was simulated with the real v5 gate and
subject override:

| Case | Expected | Simulated | Credit? |
|---|---|---|---|
| POS-1: must-form + forbid + "employees", duration sentence | confidentiality | confidentiality (2 vs term 1) | yes |
| POS-2: shall-form + prevent + US spelling, duration sentence | confidentiality | confidentiality (2 vs term 1) | yes |
| POS-3: no duration sentence; "share or publish" verbs | confidentiality | confidentiality (2 vs ip 1) | yes |
| HN-IP: licence, "shall not use the trade marks", "prohibit any unauthorised use of the marks" (no "or disclosure") | ip | ip (2) | no |
| HN-DP: "shall not use or disclose personal data … prevent any unauthorised use or disclosure of personal data" | data_protection | data_protection (2) | **no — DP guard** |
| HN-indemnity: "shall indemnify … losses from unauthorised disclosure … shall prohibit any unauthorised use or disclosure" | indemnity | indemnity (1) | no (half-A absent) |
| HN-half-A-only: "shall not use or disclose the building plans to any other occupier" | other | other (0) | no |
| HN-half-B-only DP: "shall prevent any unauthorised use or disclosure of personal data" | data_protection | data_protection (2) | no |
| HN-premises: "shall not use the premises … prohibit any unauthorised use of the car park" | other | other (0) | no |
| HN-exceptions fragment: "This duty shall not cover information that is already public" | other | other (0) | no |
| HN-survival mention: "The confidentiality duties set out above shall continue …" | survival | other (0) in the sim — see note | no |
| HN-notices: "must notify … within 14 days of discovering a defect in the material" | notices | notices (2) | no |

11/12 correct. The survival-mention row is a simulation-scope
artefact, not a mechanism failure: the sim models `_classify_v2`
only, and the real pipeline labels that clause `survival` via the
`segment_document` inheritance path (attested: doc 37 §3(n), "survival,
no rival, pass"). The mechanism fact that matters there — credit
correctly NOT applied (no half matches; stem present) — holds.

Two simulation details drive the design in §3 and are recorded here
because C will otherwise rediscover them: (a) POS-2 scores
non_solicitation 1 via the `employ` stem ("employees" — the stem was
added to `non_solicitation` in V2, `segmentation.py:465`, and doc 37
notes confidentiality clauses mentioning employees still win). A +1
credit would tie 1–1–1 (confidentiality/term/non_solicitation) and win
only by taxonomy order; +2 gives a clean win. (b) POS-3 scores ip 1
via the `publish` keyword ("share or publish" — `publish` is an ip
keyword). The prohibited verb list and the keyword lists overlap, so
the credit must outscore the side-effect points it creates. Both
details argue for phrase weight (+2), not word weight (+1).

### 2.2 M1 — Prohibition-duty conjunction credit (RECOMMENDED; see §3 for the full specification)

**Description.** After the v5 gate, before winner selection: if the
clause matches BOTH half-A (a direct prohibition on use/disclosure,
reusing v5 duty alternative 2 verbatim) AND half-B (a bounded
enforcement duty, `prohibit|prevent|forbid` within 40 chars of
"unauthorised/unauthorized use or disclosure"), AND the
confidentiality row's matched list is empty after the gate, AND no
data-protection keyword matched, AND no indemnity verb+object
matched, award confidentiality +2.

**Predicted effect.** On R2 DEV: exactly the 2 missed clauses gain
the label (census §2.1); DEV CS recall on that split would move
0.778 → 1.000 on the measured clauses, with 0 other DEV label changes.
On the fresh R3 corpus the effect is unmeasured by definition — that
is what the new gate is for. The gold NDA is unchanged (10/13).

**Indemnity-capture risk: nil on measured evidence, guarded in
design.** Indemnity clauses fail half-A (their operative verb is
"indemnify", not "shall not use/disclose") — the HN-indemnity case
above has half-B but no half-A, so no credit. Stem-bearing indemnity
clauses ("losses from disclosure of the Confidential Material") are
excluded twice over: the matched-empty condition and the indemnity
guard. The residual shape is a combined clause (indemnity-first, both
duties present) — covered by the indemnity guard plus the subject
test's ordering (the indemnify verb precedes the duty match, so the
test fires first; see §3 plumbing). C must measure both-provisions
clauses in both orders on DEV (cases H6/H7, §4).

**Hard-negative exposure.** The live collision is data protection:
a DP clause phrased as a use/disclosure prohibition ("shall not use
or disclose personal data … prevent any unauthorised use or
disclosure") matches BOTH halves. Without the DP guard it ties
data_protection 2–2 (the "personal data" phrase weighs 2) and
confidentiality wins the tie by taxonomy order — a wrong label
produced by the tie-break, the exact pathology v3 had. The DP guard
is therefore load-bearing, not belt-and-braces: it decides the HN-DP
case in simulation. IP is the second collision: "prohibit any
unauthorised use of the marks" fails half-B because the pair
"or disclosure" is required — the pair requirement, not a guard,
does that work, and the DEV list must contain an IP-pair case
(H2, §4) to prove it keeps working. General usage restrictions,
premises clauses, exceptions fragments, and survival mentions fail
at least one half (measured in simulation). The known hole is the
cross-sentence split (H13, §4): both halves present in one clause
but about different objects — the same-clause conjunction would
credit it. That is the mechanism's principal residual risk (§5 R1).

**Abstention risk: low.** A recovered clause labels confidentiality
at medium with rival `term` (the §3 confidence treatment). `term`
is not in `_X03_CONTESTED_RIVALS`, so Variant C cannot trip and the
CS rules see the clause normally. If a future clause's runner-up were
`indemnity` or `liability_cap`, X-03 would abstain it — the safe
direction (abstain rather than mis-emit) — and C must count such
trips on DEV rather than assume there are none.

**What would prove/disprove it.** Prove: fresh-corpus DEV shows the
conjunction matching only gold-`confidentiality` clauses, and the
H-series hard negatives (§4) all keep their labels. Disprove: any
fresh-DEV gold non-confidentiality clause matches the conjunction
(especially DP/IP/indemnity), or the H13 cross-sentence case is
attested in real drafting, or the medium-cap plumbing changes CS-01
behaviour on DEV (e.g. an X-03 trip on a recovered clause).

### 2.3 M1a — Half-A alone as credit (REJECTED)

**Description.** Award the credit on the direct prohibition alone,
without the enforcement half.

**Predicted effect.** Recovers the R2 shape (it contains half-A).
On R2 DEV, half-A alone matches 6 clauses, all gold confidentiality
(census §2.1) — so on this DEV set it looks as safe as the
conjunction. That is a thin record (6 matches) for a pattern as common
as "shall not use or disclose X".

**Indemnity-capture risk: low but unguarded in one direction.** An
indemnity clause does not itself contain half-A; the risk is a
combined clause, handled by the indemnity guard as in M1.

**Hard-negative exposure: fails.** The shapes that kill it are
ordinary drafting, absent from this DEV set only by luck: an IP
licence ("The Licensee shall not use or disclose the licensed
software"), a DP clause ("shall not use or disclose personal data" —
the DP guard would block this one, but the guard is doing all the
work), a premises/plan restriction ("shall not use or disclose the
building plans to any other occupier" — HN-half-A-only case, no guard
covers it). The enforcement half is what distinguishes a secrecy duty
from a permission restriction: a duty to police *others'* use or
disclosure only makes sense for information the clause treats as
secret. Half-A alone has no such distinguishing content. **Rejected:**
DEV-clean but pattern-unsound; the conjunction's second half is the
entire precision mechanism.

**What would change the verdict.** Attestation on a fresh DEV corpus
that half-A alone matches only gold-confidentiality clauses across
IP/DP/premises drafting — i.e. evidence that the failure shapes above
do not occur in real drafting. No such evidence exists; the burden is
on the broader mechanism, not on the narrower one.

### 2.4 M1b — Half-B alone as credit (REJECTED)

**Description.** Award the credit on the enforcement duty alone.

**Predicted effect.** Recovers the R2 shape (it contains half-B).

**Hard-negative exposure: fails, worse than M1a.** "Prevent
unauthorised use or disclosure" is standard data-protection language:
a DP clause routinely states exactly that about personal data, with no
use/disclosure prohibition on the party itself. The DP guard would
block the personal-data cases, but the guard's keyword list is the
only thing standing between half-B-alone and systematic DP capture —
and any DP paraphrase that evades the keyword list ("information
about individuals") would flip. The IP collision is sharper still:
"shall prohibit any unauthorised use or disclosure of the licensed
software" is a natural licence sentence with no DP keywords and no
indemnity verb — half-B alone would label a gold-ip clause
confidentiality. **Rejected:** the enforcement half without the
direct prohibition is a topic phrase, not an operative duty pair.

### 2.5 M5 — "Unauthorised use or disclosure" as a bare confidentiality keyword phrase (rank 2)

**Description.** Add the phrase to the confidentiality keyword list
(weight 2, body phrase). No new machinery: one tuple entry.

**Predicted effect.** Recovers the R2 shape (conf 2 vs term 1, clean
win). Simplest change available, and the natural fallback if C finds
the conjunction plumbing too invasive.

**Indemnity-capture risk: moderate.** Indemnity loss triggers
routinely describe the breach: "losses arising from any unauthorised
disclosure" — the full pair "use or disclosure" is rarer in triggers
than "disclosure" alone, but it occurs ("losses from unauthorised use
or disclosure of the Material"). The subject test would rescue an
indemnity clause only if the indemnify verb precedes any duty match —
and a bare keyword creates no duty match, so the ordering guard does
not engage the way it does for M1. A trigger-phrase indemnity clause
would score confidentiality 2 vs indemnity 1–2 and could flip on
arithmetic alone.

**Hard-negative exposure: the mention problem.** A keyword fires on
mention, not on duty. Definitions ("'Breach' means any unauthorised
use or disclosure of the Material") would score confidentiality 2 —
the definitions keywords (2+) would usually still win, but the margin
is no longer clean. Exceptions fragments mentioning the phrase would
flip to confidentiality. And the DP collision is identical to M1's
(tie 2–2, confidentiality wins by taxonomy order) but without M1's
DP guard — M5 would need the same guard bolted onto a keyword, which
is not how keywords work in `_score_types`. **Ranked second:**
it works, but it reintroduces exactly the bare-mention semantics the
v4 gate was built to exclude, and it needs guard machinery that fits
the credit-step design better than the keyword design.

**What would prove/disprove it.** Prove: fresh DEV shows the phrase
occurring only in gold-confidentiality clauses and never in
definitions/exceptions/indemnity/DP text. Disprove: any occurrence in
those contexts — the H15 definitions case (§4) is designed to test
exactly this.

### 2.6 M2 — Duration-language demotion (rank 3, adjunct only)

**Description.** When a prohibition duty is present in a clause,
ignore the `term=` keyword (and, in the broader variant, other
single-word duration keywords) for that clause.

**Predicted effect: no recall recovery on its own.** Demoting `term`
takes the R2 clause from `term`/high to score 0 → `other`/low via the
score-0 branch. The CS rules still never see it; the FN remains, only
relabeled. The only recovery path is sibling inheritance: the clause
would inherit `confidentiality` from c02 (the earlier same-top-number
sibling, which labels confidentiality) — and that is corpus-shape
luck, not signal. In the R2 contracts c02 happens to be a
confidentiality clause in the same section; in a differently ordered
contract the inheritance would hand the clause whatever its neighbour
is, including `term` again (the doc 33 §2.2 mechanism, in reverse).
**It must not be adopted as a recall mechanism, and C must not report
inheritance recovery as signal recovery.**

**Hard-negative exposure.** Genuine term clauses with subordinate
prohibitions ("The term shall run for two years. The Tenant shall not
use the premises for any trade") would lose their only keyword and
drop to `other`/inheritance. The demotion condition ("a prohibition
duty is present") is itself as broad as half-A, so it inherits all of
M1a's exposure with none of M1's recovery.

**Abstention risk.** Score-0 clauses are `other`/low; the rules
abstain A-01/X-01 on them if iterated, but CS rules never iterate
`other` clauses, so the effect is again silent non-emission — now
with a low-confidence label instead of a high-confidence wrong one.
Honester, but no more useful.

**Role.** Adjunct only: if M1 shipped at +1 (tie, taxonomy-order win),
demotion would make the win honest rather than tie-break-dependent.
Since §3 recommends +2, demotion is unnecessary and should not ship.
**Ranked third** only because it is harmless as an adjunct and honest
as a symptom fix; as a standalone mechanism it is a relabeling, not a
fix.

### 2.7 M3 — Gate fallback instead of a cliff (R2 mechanism 2 — STAYS REJECTED)

**Description (as designed in R2).** When no listed duty matches but
the clause contains the `confidential` stem, keep the stem's credit
(or record `confidentiality` as a rival) instead of zeroing it, so the
contest survives to X-03 and to recall measurement.

**Why it stays rejected — two independent reasons, one new.**

(a) **Structural inapplicability to this defect (new).** The fallback
as designed is gated on the `confidential` stem. The defect clause
contains no stem, so no fallback variant as designed can even see it.
Generalising the fallback to stem-less clauses means "a duty match
keeps a rival" — i.e. a duty-match fallback — which is M1 with worse
scoping: it would record rivals (and, in the score-preserving variant,
credit) on every clause where any duty alternative matches, including
"Use the delivery vehicles only for transport" (the `use … only for`
alternative matches; doc 37 §3(k)) and "shall not pass the cost to any
person". The fallback's generality is precisely what M1's conjunction
and guards are designed to avoid.

(b) **Measured regression stands (R2 evidence, unchanged).** Both
fallback variants recover the gold NDA to 11/15 but regress DEV
end-to-end against shipped v5: m3c-r1 194,1,8; m3c 180,1,14; R2
140,10,10 — versus shipped 196,1,6 / 182,1,12 / 141,10,9 (doc 37
§2.5). Traced cause, verified in the code for this review
(`risk_rules.py:2458-2466`): the survival clause ("The
confidentiality duties set out above shall continue in force…")
gains a spurious confidentiality rival under the fallback →
`_exclusion_reason` returns A-01/X-03 (medium + triangle rival) →
CS-01's partner loop silently `continue`s past it → CS-01 emits a
single-span candidate that dedups with the CS-03 candidate → the r02
pair is lost as FN with **no new FP and no new abstention**. Five
genuine DEV CS-01 findings lost plus 1 mislabel (R2 nda-01-c21
`notices` → `confidentiality` on a 1–1 tie won by taxonomy order).
A rival-only fallback (F2) fails on the same evidence without separate
implementation: the trip condition is (medium + triangle rival), which
F2 satisfies on the survival clause identically — the rival is what
trips the skip, not the score.

**What would have to change for the fallback to become safe — the
proof the brief asked for.** One of the following, each outside
classifier-only scope and each needing its own design + fresh-corpus
evidence + authorisation:

1. **Role-aware rival recording:** the fallback rival must never
   attach to a clause that serves as a CS-01 partner (a `survival`
   clause). That is an ad-hoc exception — rival recording would need
   to know the clause's rule-layer role — untested, and it concedes
   the fallback's premise (that a stem mention is worth recording
   everywhere) is false.
2. **CS-01 partner-loop resemantics:** the loop must not silently
   skip an X-03-excluded partner. Options would be to record an
   abstention instead of `continue`ing, or to fall through to the
   single-span candidate without the dedup loss. That is a **risk-rule
   change to `m3b-rules-3`**, outside R3's classifier-only scope, and
   it would change abstention behaviour for every rule with a partner
   loop (LC-03/LC-04 share the pattern), not just CS-01.
3. **Operative-frame distinction for topic mentions:** the fallback
   would need to exclude clauses where the stem is a topic mention
   ("confidentiality duties" in the survival clause) as opposed to an
   operative duty — the same unattested mechanism-5 distinction doc 33
   §4.5 requires fresh-corpus attestation for, which does not exist.

None of the three is available in R3. The fallback therefore stays
rejected, and the no-fallback behaviour stays pinned by the existing
unit tests (doc 37 §2.5: remedies-sentence, survival-no-rival,
notices-mentioning-material). **Do not re-litigate it without a
rule-layer proposal attached.**

### 2.8 M4 — Minimum-evidence floor for 1–0 winners (rank 4; R2 mechanism 3 — stays rejected)

**Description.** When the winning score is 1 and the runner-up is 0,
do not emit a high-confidence label — cap at medium and record the
runner-up, or fall back to `other`/low with inheritance.

**Predicted effect on this defect.** Converts `term`/high to
`term`/medium (cap variant) or `other`/low (fallback variant). The cap
variant changes nothing about recall: the CS rules still never see the
clause (a medium `term` clause is as invisible to `of_type
("confidentiality")` as a high one). The fallback variant recovers
only via the inheritance luck described in §2.6.

**Measured evidence (R2, unchanged).** 220 DEV 1–0 wins under v5,
**214 correct, 6 wrong**; the floor fixes none of the 6 and demotes
214 correct labels (doc 37 §2.6). The 6 wrong need keyword/subject-
test fixes, not a floor. A floor is a generic intervention on every
1–0 win in the system for the sake of one shape — the opposite of the
bounded fix this defect calls for.

**Abstention risk.** The cap variant records a rival (the 0-scoring
runner-up is not a rival under the current rule, so C would need a new
rival rule); the fallback variant pushes clauses into the score-0
inheritance cascade, which doc 33 §2.2/§2.3 shows amplifies failures
section-wide in both directions.

**Ranked fourth.** Revisit only with a definition of "subordinate
phrase" grounded in attested data — e.g. if the fresh corpus shows
1–0 wins from subordinate duration words systematically wrong. The
R2 shape is one data point for that, not a distribution.

### 2.9 M6 — Cross-reference / heading signals (not applicable)

The missed clause has **no heading** (R2 report §10.3) and no
cross-reference ("clause 2", "as defined in…"). There is no heading
signal to recover and no cross-reference signal to follow. The
cross-reference defect that does exist — gold-NDA 3.1, whose
confidentiality exists only by reference to clause 2 — is a different
defect with a founder decision owed (R2 report §5); it is not this
round's defect and no mechanism here addresses it. Heading-signal
changes (mechanism 6, doc 33 §4) stay out: removing the heading
double-count would flip 7 correct DEV winners and fixes nothing here,
since the gate strips heading and body points together and this clause
has no heading point to strip.

## 3. Ranking and recommendation — exactly one mechanism for workstream C

### 3.1 Ranking

| Rank | Mechanism | Verdict |
|---|---|---|
| 1 | **M1 — prohibition-duty conjunction credit** (§2.2) | **RECOMMENDED for `m2c-rules-6`** |
| 2 | M5 — "unauthorised use or disclosure" as a bare keyword phrase (§2.5) | Fallback if C finds the conjunction plumbing too invasive; carries the mention problem |
| 3 | M2 — duration-language demotion (§2.6) | Adjunct only; no recall recovery standalone |
| 4 | M4 — minimum-evidence floor for 1–0 winners (§2.8) | Stays rejected (214 correct labels would be demoted) |
| — | M3 — gate fallback (§2.7) | **Stays rejected** (inapplicable to stem-less clauses; measured regression stands) |
| — | M1a / M1b — single-half credits (§2.3/§2.4) | Rejected (pattern-unsound despite DEV-clean records) |
| — | M6 — cross-reference / heading (§2.9) | Not applicable to this defect |

### 3.2 The recommended mechanism: prohibition-duty conjunction credit (`m2c-rules-6`)

**One sentence.** A clause that prohibits use/disclosure *and* imposes
a duty to police others' unauthorised use or disclosure, with no
confidentiality keyword at all, is a confidentiality clause.

**Where it sits.** A new credit step in `_classify_v2`, after the v6
gate (a copy of the v5 gate with the same duty regex — the v5 gate and
regex stay frozen) and before winner selection. It does not touch
`_score_types` keyword lists, the subject tests, the score-0
inheritance branch, the heading logic, or any risk rule. It is v6-gated
exactly as v5 was gated on `patterns is _KEYWORD_PATTERNS_V5` (new
`_KEYWORD_PATTERNS_V6` object, same rules as V5; `ACTIVE_CLASSIFIER_VERSION
= "m2c-rules-6"`; registry entries in `segmentation.py`, `risk_rules.py`
tuple only, and `docs/m2/01` §5 + new §19, following the R2 §6 pattern).

**Pattern sketches (bounded, clause-aware).** The patterns run on the
clause's full text (heading included), as the gate does — clause-aware
means the conjunction is evaluated within one clause's text, never
across clauses.

- **Half-A — direct prohibition (REUSE, do not duplicate).** v5 duty
  alternative 2, verbatim:
  `\\b(must|shall|will|should)\\s+not\\s+(use|disclose|reveal|share|publish|divulge|communicate)\\b`
  No new verb list, no window (the verb is adjacent to its object
  verb by construction). "is required not to" / "agrees not to" forms
  are NOT included — no attestation; if the fresh corpus attests
  them, that is a v7 question.
- **Half-B — enforcement duty (NEW, one regex).**
  `\\b(prohibit|prevent|forbid)\\b[\\s\\S]{0,40}\\bunauthori[sz]ed\\s+(use\\s+or\\s+disclosure|disclosure\\s+or\\s+use)\\b`
  Window 40: the attested gap is 4 characters ("prohibit any
  unauthorised"); 40 admits "prohibit its staff from any unauthorised
  …" and similar staff-object insertions with margin, while staying
  far short of the 80–120 windows that span sentences. Both spellings
  (`unauthorised`/`unauthorized`) are included; the pair ("use or
  disclosure" in either order) is required — a lone "unauthorised use"
  or "unauthorised disclosure" does NOT match. "ensure"/"require …
  not to" enforcement forms are NOT included — no attestation.
- **Credit condition (all must hold).**
  1. Half-A matches AND half-B matches (same clause).
  2. The confidentiality row's `matched` list is **empty after the
     gate** — i.e. the clause is token-less for confidentiality
     purposes. If any confidentiality keyword matched (`confidential`,
     `non-disclosure`, `proprietary information`, `secret`), the
     existing keyword/gate machinery owns the label and no credit is
     added (this prevents double-counting on stem-bearing clauses and
     bounds the blast radius to token-less clauses only).
  3. **Data-protection guard:** the data_protection row's `matched`
     list is empty. Read the already-computed scored row — do not
     duplicate the keyword list. (Load-bearing: without it, a DP
     conjunction clause ties 2–2 and confidentiality wins by taxonomy
     order — §2.2.)
  4. **Indemnity guard:** `_INDEMNITY_VERB_RE` does not match the
     clause text (reuse the subject test's regex, not a new list).
     Precautionary on current evidence — no DEV indemnity clause
     matches the conjunction — but it is the same shape of guard as
     the R1 position guard and costs nothing.
- **Scoring.** Award **+2** to the confidentiality row (body-phrase
  weight). +2, not +1: the prohibited-verb side effects (`publish` →
  ip 1, `employees` → non_solicitation 1 via the `employ` stem) mean
  +1 would tie and win only by taxonomy order (§2.1). Record the
  credit in `matched` (e.g. a marker the diagnostic can see) so the
  decision stays explainable in the scored rows.
- **Confidence treatment (a requirement, not a preference).** When
  the label rests **solely** on prohibition credit (condition 2 held —
  no keyword evidence), cap confidence at **medium** and record the
  runner-up as the rival. Rationale: this is a first-round inferred
  signal, and the honest-evidence principle (doc 33 §1.5) forbids
  repeating the defect's own pathology — a high-confidence label from
  a single new pattern with no contest recorded. The cap costs
  nothing downstream: a medium clause with a `term` rival is not
  X-03-excluded (`term` ∉ the triangle), so CS-01/02/03 see it
  normally. If C ships high/no-rival instead, the mechanism still
  recovers recall but loses the uncertainty property, and the
  coordinator should record that as a deviation, not a detail.
- **Plumbing options for C.** Preferred: the credit step sets a
  sole-credit flag that `segment_document` reads for the cap
  (mirroring how `overridden` drives the medium cap at
  `segmentation.py:2793`). Acceptable alternative: implement the
  credit as a subject-test-style override in `_subject_override`
  (returning `confidentiality` with the keyword winner as rival),
  which gets the medium cap and rival recording for free — **provided**
  it is placed AFTER the indemnity test (test 4) so an indemnify verb
  still wins a combined clause, and provided the observable behaviour
  (label, medium, rival = keyword winner) is identical. Not
  acceptable: implementing the credit inside the gate (the gate's
  contract is restoration-only; giving it creation semantics would
  change what every gate caller can assume) or as a bare keyword (that
  is M5, not M1).

**What C must measure on DEV (not assume).** (i) The full DEV harness
(m3c-r1, m3c, m3c-r2 DEV) e2e TP/FP/FN vs v5, with per-clause label
diffs — the prediction is +2 conf labels on R2 DEV, 0 elsewhere.
(ii) Every clause where the credit fires, with its guards' states.
(iii) X-03 trips on recovered clauses: predicted 0. (iv) The gold NDA
in-memory e2e: predicted unchanged 10/13. (v) The H-series cases in
§4 as unit tests (red under v5, green under v6). (vi) Frozen-version
reproduction: v1–v5 byte-identical (v5 gate/regex untouched).

## 4. DEV test-case list for workstream C

All texts are synthetic paraphrases with invented parties — never the
R2 missed clause text, never corpus text. Expected labels are stated
per case; a case whose expectation is contested is marked as such
rather than silently passed either way. C owns the final wording of
each test; the shapes, not the sentences, are the requirement.

### 4.1 Positive shapes (must label `confidentiality`, medium, rival = runner-up)

- **P1 — shall-form + prohibit + duration sentence.** "4.1 The Vendor
  shall not use or disclose the Purchaser's recipes and client rosters,
  and shall prohibit any unauthorised use or disclosure of them by its
  employees. The duty shall run for the term of this Agreement."
  (Exercises the `employ` → non_solicitation 1 side effect; +2 must
  still win clean.)
- **P2 — must-form + forbid + "personnel".** "3.4 The Contractor must
  not use or reveal the Client's technical know-how and fee schedules,
  and must forbid any unauthorised use or disclosure of them by its
  personnel. This obligation shall apply for the term of this
  Agreement." (The probe paraphrase; US/UK verb variation.)
- **P3 — no duration sentence; "share or publish" verbs.** "7.2 The
  Agent must not share or publish the Principal's sales methods, and
  must prohibit any unauthorised disclosure or use of them by its
  staff." (Reversed pair; exercises the `publish` → ip 1 side effect.)
- **P4 — US spelling + prevent.** "…shall prevent any unauthorized
  use or disclosure of them by its workforce." (Spelling variant.)
- **P5 — long object noun phrase between prohibition verb and object.**
  "…shall not use or disclose the Buyer's regional price lists,
  customer lists and seasonal sales plans, and shall prohibit…"
  (Half-A has no object window, so a long object must not matter —
  pins the design against a future windowed half-A.)
- **P6 — two-sentence split, same clause.** Half-A in sentence 1,
  half-B in sentence 2 of the same clause. (Decides same-clause vs
  same-sentence conjunction: if C adopts same-clause, P6 passes; if
  the H13 evidence forces same-sentence scoping, P6 is the case that
  must flip — record the decision explicitly, do not silently drop
  the case.)
- **P7 — with a survival duration.** The P1 shape plus "for three
  years after this Agreement ends" in place of the term sentence.
  (CS-02 interaction: the recovered clause states its own survival
  duration, so CS-02 — not CS-01 — is the rule that should fire.)
- **P8 — "will"-form prohibition.** "…will not use or disclose… will
  prohibit…" (Modal variation; half-A's modal list is `must|shall|
  will|should`.)

### 4.2 Hard-negative shapes (must NOT gain credit; must keep the stated label)

- **H1 — IP licence, pair absent.** "5.1 The Licensee shall not use
  the trade marks except as licensed, and shall prohibit any
  unauthorised use of the licensed marks by its agents." → `ip`.
  (Half-B's pair requirement does the work.)
- **H2 — IP licence, pair PRESENT. [CONTEST CASE]** "5.2 The Licensee
  shall not use or disclose the licensed software, and shall prohibit
  any unauthorised use or disclosure of it by its staff." → expected
  `ip` (operative subject is the licence restriction, taxonomy §4.1).
  If the mechanism labels it `confidentiality`, that is a **measured
  FP to weigh**, not a test to rewrite — report the outcome to the
  coordinator. This is the highest-risk open case (§5 R2).
- **H3 — DP conjunction.** "6.3 The Processor shall not use or
  disclose personal data except as instructed, and shall prevent any
  unauthorised use or disclosure of personal data by its
  sub-processors." → `data_protection`. (The DP guard is decisive
  here; also run it with the guard disabled in a probe to confirm the
  guard is what decides it — cf. §2.2.)
- **H4 — DP half-B only.** "10.2 The Processor shall prevent any
  unauthorised use or disclosure of personal data and shall notify
  the Controller within 72 hours of a breach." → `data_protection`.
- **H5 — indemnity for disclosure losses + half-B.** "8.2 The Supplier
  shall indemnify the Buyer for all losses arising from any
  unauthorised disclosure of the Buyer's pricing, and shall prohibit
  any unauthorised use or disclosure of it by its staff." →
  `indemnity`. (Half-A absent; subject test fires.)
- **H6 — combined clause, indemnity-first.** "…shall indemnify the
  Retailer for all losses… The Fabricator shall not use or disclose the
  Retailer's designs and costings… and shall prohibit any unauthorised use or
  disclosure…" → `indemnity`, rival `confidentiality`, medium.
  (Indemnity guard + subject-test order.)
- **H7 — combined clause, confidentiality-first.** "…shall not use or
  disclose… shall prohibit… The Fabricator shall indemnify the Retailer
  for losses from a breach of this clause." → `confidentiality`,
  rival `indemnity`, medium. (Duty precedes verb, so the subject
  test is blocked — taxonomy §4.1, one primary + rival.)
- **H8 — premises / general restriction.** "11.1 The Tenant shall not
  use the premises for any trade or business, and shall prohibit any
  unauthorised use of the car park by visitors." → `other`.
- **H9 — half-A only.** "9.1 The Tenant shall not use or disclose the
  Landlord's building plans to any other occupier." → `other`.
- **H10 — exceptions fragment.** "2.5 This duty shall not cover
  information that is already public or that the Receiving Party
  already knew." → `other`.
- **H11 — survival mention.** "12.1 The confidentiality duties set
  out above shall continue in force after this Agreement ends." →
  `survival`, no rival. (Regression pin, doc 37 §3(n); no credit —
  no half matches and the stem is present.)
- **H12 — notices mentioning material.** "13.1 The Receiving Party
  must notify the Disclosing Party within 14 days of discovering a
  defect in the material by written notice." → `notices`. (Regression
  pin, doc 37 §2.5 — the fallback's mislabel shape.)
- **H13 — cross-sentence split, DIFFERENT objects. [DISCRIMINATING
  CASE]** "14.1 The Fabricator shall not use or disclose the Retailer's
  designs. The Fabricator shall prohibit any unauthorised use or
  disclosure of the site safety manual by visitors." → expected
  `other` (the two halves are about different objects; the
  conjunction as specified in §3 would credit this — that is the
  known hole, §5 R1). If C's implementation credits H13, the
  mechanism needs same-sentence scoping or an object-agreement
  requirement before it ships; do not pass H13 by rewording it.
- **H14 — near-miss vocabulary (regression pins, doc 37 §3(k)).**
  "treat one another fairly" → `other`; "keep accurate records of
  deliveries" → `delivery`; "protect its own staff and equipment" →
  `other`; "Use the delivery vehicles only for transport" →
  `delivery`.
- **H15 — definitions mentioning the phrase.** "1.4 'Breach' means any
  unauthorised use or disclosure of the Material." → `definitions`.
  (Tests M5's mention problem; for M1, no half matches, so no credit
  — the case pins the difference between M1 and M5.)
- **H16 — liability cap + half-A only.** "15.1 The aggregate liability
  of the Fabricator shall not exceed £100,000. The Fabricator shall not
  use or disclose the Retailer's forecasts to any other person." →
  `liability_cap`. (Half-A alone must not flip a cap clause.)
- **H17 — alt-9 verb + half-B. [SCOPE-BOUNDARY CASE]** "16.1 The
  Fabricator shall not show the drawings to any person, and shall prohibit
  any unauthorised use or disclosure of them by its workforce." → expected
  `other` under §3 (half-A is v5 duty alternative 2 only; "show" is
  alternative 9's verb). If the fresh corpus attests alt-9 halves,
  widening half-A to alternative 9 is a v7 question — measure the
  difference, do not silently widen.
- **H18 — "held … in confidence" inside an indemnity clause.**
  → `indemnity`, no rival. (Regression pin, doc 37 §3(m); "held" is
  deliberately not a duty verb form.)
- **H19 — cap-plus-treat two-duty clause.** → `liability_cap`,
  override False. (Regression pin, doc 37 §3(i).)
- **H20 — gold-NDA 3.1-style fragment with "fault".** An exceptions
  fragment containing "through no fault" → `delivery`/high.
  (Documented residual, doc 37 §2.5; M1 must not touch it — no half
  matches.)

### 4.3 Corpus requirements for the next round (workstream D)

The fresh R3 corpus must contain, as DEV material: the conjunction
shape in a new voice with new objects; half-A-only and half-B-only
hard negatives in IP, DP, premises, and cap drafting; the H13
cross-sentence split; the H2 IP-pair contest; a DP conjunction case
(H3); both-provisions clauses in both orders (H6/H7); and an alt-9
boundary case (H17). The R2 corpus's hard-negative families
(indemnification for confidentiality breaches, hold-harmless involving
confidential information, losses from disclosure, liability caps
affecting indemnification, "Confidential Material" defined terms,
misleading headings) carry over as regression families. Nothing in
this list is TEST material and nothing here tunes on TEST.

## 5. Trade-offs and open risks

- **R1 — Same-clause vs same-sentence conjunction (principal residual
  risk).** The recommended mechanism evaluates the conjunction within
  one clause, with no sentence guard — the same limitation doc 33
  §2.6 records for the widened windows (the regex has no sentence
  guard; the bound is the window). H13 shows the hole concretely: two
  halves about different objects in one clause would be credited.
  Mitigations available to C: same-sentence scoping (needs a sentence
  splitter the classifier does not currently have — a new component,
  not a regex tweak), or an object-agreement requirement (the object
  of half-B must corefer to the object of half-A — "of them" / "of it"
  anaphora, which is how the attested shape is written). Neither is
  recommended blind: H13's attestation (or non-attestation) on the
  fresh DEV corpus decides. If the fresh corpus attests H13-style
  splits in real drafting, same-clause conjunction must not ship as
  specified.
- **R2 — The IP-pair contest (H2).** A licence clause with the full
  conjunction is genuinely ambiguous between the taxonomy's ip and
  confidentiality readings. The recommendation (expected `ip`) rests
  on the operative-subject reading (the clause's subject is the
  licence restriction), but a founder/QA reviewer could reasonably
  read it the other way. Whichever way C's implementation falls, the
  outcome must be reported as a measured decision with the FP/FN
  cost stated, not absorbed into a rewritten test.
- **R3 — Enforcement-verb coverage.** "ensure that its staff do not
  …" / "require its staff not to …" / "take steps to prevent …" are
  real enforcement phrasings with no attestation in this round's
  base. A drafter using them evades half-B. Widening half-B to them
  needs fresh-corpus attestation (each new verb has its own collision
  surface — "ensure" in particular is ubiquitous).
- **R4 — "Without consent/authority" variants.** Half-B requires the
  word "unauthorised/unauthorized". "Any use or disclosure without
  consent" / "without authority" / "unapproved use or disclosure"
  evades it. Same treatment as R3: no attestation, no addition.
- **R5 — The medium cap is new plumbing.** If C cannot implement the
  sole-credit cap cleanly, the fallback is to ship the credit at
  high/no-rival — which recovers recall but repeats the defect's own
  pathology (maximally confident, no contest recorded) and must be
  recorded as a deviation. The override-plumbing alternative (§3.2)
  exists precisely to avoid that trade-off.
- **R6 — Guard lists must not drift.** The DP guard must read the
  data_protection scored row (the same keyword tuple the scorer
  uses), and the indemnity guard must reuse `_INDEMNITY_VERB_RE`.
  Duplicated vocabulary lists will drift — the R2 "held"/"treats"
  lesson applies in reverse: a guard list copied by hand is a future
  false negative.
- **R7 — Sibling shape NOT covered: stem-less "hold … in
  confidence".** A clause "shall hold the Material in confidence"
  with no `Confidential` stem anywhere would still score 0 under v5
  *and* under v6 as specified (it has neither half-A nor half-B).
  The v5 duty regex recognises it, but — the same restoration-only
  limit — there is no score to protect. Covering it needs either a
  hold-credit (a second conjunction, unattested) or the general
  duty-creates-credit rule. The general rule is deliberately NOT
  recommended: duty alternatives like "use … only for" and "disclose
  only the minimum" match stem-less clauses of other types ("Use the
  delivery vehicles only for transport"), so a general rule would
  need a per-verb collision analysis this round has not done. Flag
  for the next round's corpus design, not for v6.
- **R8 — Inheritance knock-on.** Fixing c03 changes nothing for c04
  in R2 (verified on DEV: c04 is a keep-confidential survival clause
  that already labels `confidentiality` under v5, and CS-01 abstains
  A-02 on it because it states its own survival pattern — which is
  why R2 DEV e2e FP is 0 despite c04 being confidentiality). But in
  other corpora a score-0 sibling could newly inherit
  `confidentiality` from a recovered clause. C must check DEV e2e FP
  counts, not assume zero.
- **R9 — The fallback stays rejected; do not re-litigate without a
  rule-layer proposal.** See §2.7: the three changes that could make
  it safe are all outside classifier scope. Any future proposal to
  revive it must arrive with the CS-01 partner-loop change (or the
  role-aware rival exception) designed, measured on a fresh corpus,
  and separately authorised.
- **R10 — Precision bar.** The mechanism is tuned for precision over
  recall by design (conjunction + two guards + stem-less-only). It
  will miss genuine token-less prohibitions phrased with only one
  half (M1a/M1b shapes), with enforcement verbs outside the list
  (R3), or with "without consent" phrasing (R4). That is the correct
  trade for a first round on a fresh corpus: the R2 lesson is that an
  over-broad fix silently loses genuine findings elsewhere, and the
  cost of a miss (one FN) is lower than the cost of a systematic
  mislabel (a new confusion direction).

## 6. Method note, non-goals, and out-of-scope findings

- **No TEST measurement.** No TEST-gated test ran, the R2 gate was
  not re-run, no TEST label, threshold, or corpus file was changed,
  and no TEST clause text was read. TEST numbers in this doc are
  quoted only from the already-recorded R2 gate outcome (R2 report
  §7/§10) to trace mechanisms, never as tuning evidence.
- **No code.** No classifier code was written; the regex sketches in
  §3 are specifications for workstream C, not implementations. No
  frozen version (v1–v5) was modified or re-derived.
- **No risk-rule change proposed.** The CS-01 partner-loop behaviour
  (§2.7) is described, not changed; changing it would be a
  `m3b-rules-3` revision needing its own authorisation.
- **No threshold, label, or taxonomy change proposed.** The FDP bar
  (≤0.30) and the recall bars are not questioned; no gold label was
  changed or challenged. The two missed clauses are gold
  `confidentiality` under taxonomy v0.2 §2.2 (a secrecy duty
  expressed as prohibition), and the classifier's own duty regex
  agrees it is a secrecy duty (§1.3).
- **Version registry (for C).** `m2c-rules-6` as the new active
  version; v5 frozen; new unit-test file
  `backend/tests/unit/test_segmentation_m2c_r6.py` (75-test scale is
  the R2 precedent, not a requirement — the §4 list is); harness
  default pins and e2e version strings updated test-only (R2 §9.1
  pattern); diagnostic version gates (`segmentation_quality.py`
  `SAME_LABEL_GUARD_VERSIONS` + `FLAG_VERSIONS`) extended to v6 by
  the coordinator (R2 precedent, commit `8352bec`); the frozen TEST
  gate for R3 is workstream E's job on a fresh corpus (workstream D).
- **Out-of-scope defects: none found.** Two candidates were checked
  and are documented intended behaviour, not defects: (a) the
  `non_solicitation` `employ` stem scoring 1 on clauses mentioning
  employees (`segmentation.py:465`; doc 37 notes confidentiality
  clauses mentioning employees still win) — it is a side effect the
  +2 credit is sized to beat, not a mislabel; (b) the `_classify_v2`
  score-0 winner artefact (taxonomy-first `definitions` at score 0)
  — handled by the caller's score-0 branch and by the override path's
  documented score-0 contract, and it does not occur on this defect
  (winner score 1). No security findings: the traced paths are
  deterministic pure functions over clause text; contract text is
  treated as data throughout.

## Appendix — probe evidence (summary)

Probe: `~/workspace/pactscope-r3-scratch/probe_a_decision_path.py`.
DEV census over `m3c-r2-eval-1` manifest, DEV split only (289 clauses):
half-A 6 matches (all gold `confidentiality`); half-B 2 matches (both
gold `confidentiality`, both segmented `term`); conjunction 2 matches
(supply-01-c03, distribution-01-c03); 0 conjunction matches blocked
by a guard; 0 non-confidentiality clauses match either half. Decision
path on the paraphrased clause (real `_classify_v2`, v5 patterns):
`confidentiality score=0 matched=[]`; `term score=1 matched=['term=']`;
duty regex matches (inert); `_classify_v2 → term, score 1, rival None,
overridden False`. M1 simulation (real v5 gate + subject override,
simulated credit): 3/3 positives → `confidentiality` (2 vs term 1);
hard negatives 11/12 (the 12th is the simulation-scope artefact
explained in §2.1 — the real pipeline labels the survival-mention
clause `survival` via inheritance, doc 37 §3(n)).

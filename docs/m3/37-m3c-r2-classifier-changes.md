# M3-C-R2 workstream C — classifier `m2c-rules-5`: secrecy-duty correction

Branch `work/m3c-r2-c` (base `work/m3c-r2` @ `7a8003b`, B's root-cause doc
merged; never merged to anywhere else). Design basis: `docs/m3/33`
(workstream B root-cause) ranked causes #1–#7 and ranked mechanisms 1–6;
taxonomy `docs/m2/02` §2.2/§2.9/§2.10/§3.1/§4.1. v4 is frozen and untouched;
every change below is v5-gated (`patterns is _KEYWORD_PATTERNS_V5`).

## 1. Summary

v5 ships **one** mechanism: B's mechanism 1, the missing duty phrasings as one
set. It recovers the confidentiality evidence the v4 gate stripped from 20/24
DEV conf-gold clauses (docs/m3/33 §2.1/§2.6) without touching a keyword, a
threshold, a label, or a risk rule. Mechanisms 2, 3, and 4 were each measured
and **decided NOT to ship** (§2.5–§2.7, with the measured evidence);
mechanism 5 was not added (no fresh-corpus attestation); mechanism 6 was not
revived (B ranked it last).

Results (DEV only, same harness runs, §7): m3c-r1 e2e OVERALL 0.995/0.921/0.956
(186,1,16) → **0.995/0.970/0.982 (196,1,6)**; `confidentiality_survival`
recall **0.444 → 1.000** (8/18 → 18/18); `indemnity_scope` recall stays
**1.000**; indemnity/confidentiality confusion stays **0 both ways**.
m3c and m3b-r2 DEV are byte-identical to v4 (e2e 182/1/12 and 141/1,10,9
respectively — no regression, no change). Segmentation boundaries are
identical v4 vs v5 on every DEV contract (§4). Gold-NDA in-memory e2e:
v3 11/15 → v4 5/7 → **v5 10/13**; the one remaining gap is clause 3.1, a
genuine limit of any per-clause duty test (§7.6) — the Playwright 11/15
expectation is NOT met by legitimate classification, and this doc records
that honestly rather than forcing it (coordinator/founder decision owed).

## 2. The v5 changes as built

All changes are classification-only, deterministic, and v5-gated; v1/v2/v3/v4
code paths are untouched and frozen. No keyword was added, removed, or
re-weighted: `_KEYWORD_RULES_V5` IS the `_KEYWORD_RULES_V4` object, and
`_KEYWORD_PATTERNS_V5` is a fresh compilation of the same rules (a DISTINCT
patterns object so the identity gates select v5). Keyword arithmetic is
identical under v4 and v5; only the duty list changes.

### 2.1 The missing duty phrasings as one set — B mechanism 1 (cause #1)

New `_SECRECY_DUTY_RE_V5` in `backend/app/services/segmentation.py`, v5-only.
It is the v4 regex (`_SECRECY_DUTY_RE`, frozen) plus these alternatives, all
BOUNDED and grounded in the attested gap distribution B measured
(docs/m3/33 §2.6: treat gaps 33–55, protect 55; only the 120-char `keep`
window covered everything attested):

```python
_SECRECY_DUTY_RE_V5 = re.compile(
    r"\bkeep\w*\b[\s\S]{0,120}\b(confidential|secret)\b"          # v4, unchanged
    r"|\b(must|shall|will|should)\s+not\s+(disclose|reveal|use|share|publish|divulge|communicate)\b"
    r"|\bnot(\s+to)?\s+(disclose|reveal|use|share|publish|divulge)\b"
    r"|\bnever\s+(disclose|reveal|share|publish)\b"
    r"|\bduty of confid\w*\b"
    r"|\b(safeguard|protect)\b[\s\S]{0,120}\b(confidential|confidentiality)\b"  # v4 was 40
    r"|\btreat\b[\s\S]{0,80}\bas\s+confidential\b"                # v4 was 40, literal-space tail
    r"|\bhold\w*\b[\s\S]{0,80}\bin confidence\b"                  # NEW (gold-nda 2.1)
    r"|\bnot\s+(pass|give|show|send|provide)\b[\s\S]{0,40}\bto any person\b"  # NEW
    r"|\bdisclose\b[\s\S]{0,40}\bonly the minimum\b"               # NEW (gold-nda 3.2)
    r"|\buse\b[\s\S]{0,60}\bonly for\b"                            # NEW (gold-nda 2.2)
    r"|\b(return|destroy)\b[\s\S]{0,40}\bconfidential\b"          # NEW (gold-nda 4.1)
)
```

- **(a) `hold … in confidence`, 80-char window.** B simulated 40; the
  ~80-char hold object (B probe 6b HN20) misses at 40. Hold-80 recovers it
  with 0 DEV disturbance, so v5 ships 80. The window is bounded: a "hold"
  verb and "in confidence" more than 80 chars apart across sentences do not
  match (unit test §4, cross-sentence hold).
- **(b) treat window 40→80 + newline-tolerant tail** (`as\s+confidential`).
  Covers noun phrases of 43–55 chars (attested) and a line break inside the
  tail, which the v4 literal-space tail could not match.
- **(c) protect/safeguard window 40→120.** Covers the attested 55-char gap
  (gold-nda 2.2) with headroom; the same 120 the `keep` alternative already
  used.
- **(d) Four new duty shapes**, each attested on DEV or in the gold-NDA
  fixture: "shall not pass/give/show/send/provide … to any person" (40),
  "disclose only the minimum" (40), "use … only for" (60), "(return|destroy)
  … confidential" (40).

Deliberately NOT in the list: **"held"** is not a hold verb form — no DEV
attestation for a "held" duty in a confidentiality clause, and "held … in
confidence" inside an indemnity clause stays indemnity (unit test §4).
**"treats"** is not added — the alternative is `\btreat\b` only. "shall not
apply" stays deliberately NOT a duty verb (an exceptions sentence states no
duty). The duty search uses the full clause text (heading included), as in v4.

New `_apply_v5_confidentiality_gate` — a separate function duplicating the v4
gate logic with the v5 regex (the v4 gate is frozen and untouched, so the v5
gate is a separate function rather than a shared helper). `_classify_v2`
dispatches `if V5 → v5 gate elif V4 → v4 gate`. The indemnity subject test is
unchanged except that its duty guard now takes a `duty_re` parameter (default
`_SECRECY_DUTY_RE`, so v4 behaviour is byte-identical); under v5 the guard
reads `_SECRECY_DUTY_RE_V5`, so a "hold … in confidence" duty preceding the
indemnify verb blocks the test exactly as a "keep … confidential" duty does
(unit test §5, `test_subject_override_reads_v5_duty_regex`).

DEV evidence (real v5 code, `.tmp/probe_v5_census.py`, m3c-r1 DEV manifest
census): conf-gold recovered **24/24** (v4: 4/24), non-conf disturbed **0/259**;
all 20 label changes vs v4 are target conf clauses (v4 other/term → v5
confidentiality: c02 ×6, c03 nda/franchise term→conf, c04 ×6, c47/c48 ×6).

### 2.2 Mechanism independence (counterfactual probe)

`.tmp/probe_mech_indep.py` — real v5 code, monkeypatched `_SECRECY_DUTY_RE_V5`
to each addition alone; m3c-r1 DEV conf-gold recovered / non-conf disturbed
vs v4 / gold-NDA conf labels. Matches B's simulation exactly:

| Addition alone | Conf-gold recovered (of 24) | Non-conf disturbed | Gold-NDA conf labels (of 7) |
|---|---|---|---|
| v4 baseline | 4 | 0 | 2 |
| A hold-80 | 16 | 0 | 2 |
| B treat-80 + newline tail | 12 | 0 | 2 |
| C protect-120 | 4 | 0 | 3 (recovers 2.2) |
| D not-pass | 6 | 0 | 2 |
| E disclose-minimum | 4 | 0 | 3 (recovers 3.2) |
| F use-only | 4 | 0 | 3 (recovers 2.2) |
| G return/destroy | 4 | 0 | 4 (recovers 4.1 AND 4.2 via inheritance in the real pipeline — B's classification-only simulation counted 3/7) |
| **ALL (v5)** | **24** | **0** | **6** |

No single addition disturbs any non-conf clause. The additions are
complementary by design: hold and treat recover the bulk of the DEV
conf-gold; protect/use-only/disclose-minimum/return-destroy recover the
gold-NDA clauses.

### 2.3 The v5 gate is a copy, not a shared helper — why

The v4 gate is frozen (docs/m3/35 §6: "v1/v2/v3/v4 paths untouched"). A shared
helper with a regex parameter would have changed the v4 call site and risked
altering frozen behaviour. Duplication is the smaller risk: the two gates are
identical except for the regex, and the frozen-version tests (§7.5) prove v4
is byte-identical.

### 2.4 What mechanism 1 does NOT change

- **No keyword changes** (§2 preamble). The "event"→force_majeure,
  "fault"→delivery, "notice"→notices, "term"→term single-point wins still
  happen on clauses with no duty — they are now confined to clauses that
  genuinely state no secrecy duty (§2.5 explains why the fallback that would
  have caught them is not shipped).
- **No score-0 inheritance change.** The inheritance branch still amplifies
  single failures section-wide; mechanism 1 removes the failures at the
  source (the duty list) instead.
- **No heading double-count change** (mechanism 6, §2.8).

### 2.5 Gate fallback — B mechanism 2: DECIDED NOT TO SHIP

The brief asked for an explicit decision on the gate fallback (keep
`confidentiality` as a recorded rival when no listed duty matches but the
`confidential` stem is present) and its interaction with X-03 Variant C.
**Decision: do NOT ship the fallback.** Measured evidence
(`.tmp/probe_fallback.py`, `probe_fallback_diff.py`, `probe_cs01_trace.py`;
monkeypatched gate, full battery: DEV manifest census all corpora + in-memory
e2e TP/FP/FN per DEV split + gold-NDA + B's SYN 32):

| Variant | Gold-NDA | m3c-r1 e2e (TP,FP,FN) | m3c e2e | R2 e2e | SYN wrong |
|---|---|---|---|---|---|
| **M1 (mechanism 1 only, shipped)** | 10/13 | (196,1,6) | (182,1,12) | (141,10,9) | 0/32 |
| F1 (score-preserving fallback, indemnity-verb exclusion) | 11/15 | (194,1,8) | (180,1,14) | (140,10,10) | 1/32 |
| F1p (contest-only score-preserving fallback — stem kept only when other keyword evidence exists) | 11/15 | (194,1,8) | (180,1,14) | (140,10,10) | 0/32 |

Both fallback variants recover the gold-NDA 3.1 candidate (+1) but REGRESS
DEV end-to-end: 5 genuine DEV CS-01 findings lost (m3c-r1 saas + franchise,
m3c saas + franchise, R2 saas) + 1 mislabel (R2 nda-01-c21 notices→
confidentiality — "The Receiving Party must notify the Disclosing Party
within 14 days of discovering a defect in the Confidential Material":
conf 1 vs notices 1 tie, confidentiality wins by taxonomy order).

Exact failure mechanism (traced on m3c-r1-saas-01): the survival clause
("SURVIVAL AND GENERAL — The confidentiality duties set out above shall
continue in force after this Agreement ends…") gains a spurious
confidentiality rival under the fallback → CS-01's partner loop silently
skips it (`continue`, no abstention recorded) → CS-01 emits a single-span
candidate {c03} that dedups with the CS-03 candidate and matches gold r03,
so the r02 pair ([c03, c39/c40]) is lost as FN with NO new FP and NO new
abstention. A rival-only fallback (F2) is rejected on the same evidence
without separate implementation: the trip condition is (medium +
triangle rival), which F2 would satisfy on the survival clause identically —
the rival is what trips the skip, not the score.

Conclusion: the fallback trades the gold-NDA 3.1 recovery (+1 candidate) for
5 lost genuine DEV findings + 1 mislabel — the same silent-non-emission
failure mode as the v4 gate. 3.1 is a genuine limit of any per-clause duty
test (B §2.4/§5): an exceptions fragment whose confidentiality is established
only by cross-reference ("obligations in clause 2 do not apply…", "(c) not
under a confidentiality obligation" states the ABSENCE of an obligation). No
duty pattern can legitimately match it; mechanism 5 would need fresh-corpus
attestation that does not exist in this workstream's base. **Gold-NDA v5
outcome is honestly 10/13; the Playwright 11/15 expectation is NOT met by
legitimate classification — coordinator/founder decision owed.** The
no-fallback behaviour is pinned by unit tests §4
(`test_hn_remedies_sentence_alone_stays_other`,
`test_hn_survival_clause_carries_no_confidentiality_rival`,
`test_hn_notices_clause_mentioning_confidential_material_stays_notices`).

### 2.6 Minimum-evidence floor — B mechanism 3: DECIDED NOT TO SHIP

Measured (`.tmp/probe_1to0.py`): 220 DEV 1–0 wins under v5, **214 correct,
6 wrong** (m3c-r1 66/0, m3c 54/0, R2 51/2, R1 15/0, m2b 14/0, m2c 11/0,
m2d 9/4). The 6 wrong are pre-existing mislabels with different mechanisms:
R2 franchise-01-c33 + service-01-c32 gold non_solicitation got term ("During
the term and for 12 months after it, each party will refrain…" — doc 35 §8
remaining mislabels); m2d construction-01-c14 gold other got delivery,
employment-01-c04 gold delivery got non_solicitation, employment-01-c07 gold
payment got non_solicitation, escrow-01-c09 gold indemnity got payment
("cover … against" verb form). A floor cannot fix any of the 6 (they need
keyword/subject-test fixes) and would demote 214 correct labels. Not shipped.

### 2.7 Footer / boilerplate — B mechanism 4: DECIDED NOT TO SHIP

Measured (`.tmp/probe_mech4_boundary.py`): simulation (strip footer lines
from extracted gold-NDA text, re-segment under v5) gives **10/13, identical
labels** — because once 2.2 is recovered, 2.3 inherits confidentiality from
2.2 (verified: footer-stripped 2.3 = confidentiality/medium inherited; as-is
2.3 = confidentiality/high via footer keyword "NON-DISCLOSURE"). Count-neutral
under v5; also an extraction-level change, outside classification-only scope.
B's "5→4" warning assumed the v4 state (2.2 = force_majeure). Documented
here: 2.3's label no longer depends on the footer; a general footer-strip
remains future work.

### 2.8 Deliberately NOT changed (mechanisms 5–6 + the rest)

- **Mechanism 5 ("confidentiality obligations/duties" as a duty signal)** —
  not added. It is a topic mention, not a duty; B requires an operative frame
  with fresh-corpus attestation first, and no such attestation exists in this
  workstream's base. The survival clause that mentions "confidentiality
  duties" therefore still carries no confidentiality rival (§2.5).
- **Mechanism 6 (heading double-count removal)** — not revived. B ranked it
  last: it would flip 7 currently-correct DEV winners and fixes nothing here
  (doc 35 §8).
- **The v4 indemnity subject test + position guards** — intact and unchanged
  (confidentiality-first stays confidentiality; cap-first = cap; cap after
  the verb = indemnity carrying its own cap). The only change is the guard's
  `duty_re` parameter (§2.1).
- **X-03** — untouched: migration 010 + persisted `secondary_candidate` model,
  version-bound provenance, NULL semantics, Variant C, evidence verification,
  tenant isolation, stale-finding invalidation all preserved. No abstention
  behaviour broadened. No valid finding suppressed without a recorded reason.
- **Thresholds, labels, taxonomy, risk rules, migration, schema, RLS** — none
  changed.

Remaining mislabels (pre-existing, different mechanisms, out of scope — same
6 as §2.6 plus the doc 35 §8 list, unchanged by v5): R2 franchise-01-c33 +
service-01-c32 (non_solicitation→term); m2d construction-01-c14 (other→
delivery), employment-01-c04 (delivery→non_solicitation), employment-01-c07
(payment→non_solicitation), escrow-01-c09 (indemnity→payment, "cover …
against" verb form); gold-nda 3.1 (→delivery, §2.5).

## 3. Hard negatives — results per §4 shape

All shapes are tested explicitly in
`backend/tests/unit/test_segmentation_m2c_r5.py` (75 tests; §§2–4 of that
file; fresh synthetic wording, invented parties Wexford Components Ltd /
Marlowe Distribution Ltd / Ashfield Foods Ltd — never copied from any corpus;
distinct from R1's Northgate/Harbourlight/Kestrel and B's Aldermore/Bluefin).
All 75 pass under v5; 64 fail at base `7a8003b` (red-green verified, §7.5).

- **(a) Indemnification for confidentiality breaches** → `indemnity`, no
  rival. Pass. The subject test fires on the verb + loss object; the
  "disclosure of the Confidential Material" trigger does not create a duty.
- **(b) Hold-harmless obligations involving confidential information** →
  `indemnity`, no rival. Pass.
- **(c) Losses resulting from disclosure** → `indemnity`, no rival. Pass.
- **(d) Liability caps affecting indemnification** → `liability_cap`, no
  rival, override False. Pass. The cap statement precedes any indemnify verb,
  so the subject test does not fire.
- **(e) Confidentiality clauses mentioning damages** → `confidentiality`,
  no rival. Pass. A duty in the first sentence keeps the stem's credit; the
  damages mention scores nothing.
- **(f) Remedies-only sentence (no duty)** → `other`/low, score 0, no rival.
  Pass — and this is the mechanism-2 decision pinned in test form: the
  fallback that would have restored it is NOT shipped (§2.5).
- **(g) Defined terms containing "Confidential Material"** → `definitions`,
  no rival. Pass.
- **(h) Both provisions in one clause, both orders** — per taxonomy §4.1
  (exactly one primary type, rival in `secondary_candidate`, tie never
  high-confidence): secrecy-first → `confidentiality`, rival `indemnity`,
  medium; indemnity-first → `indemnity`, rival `confidentiality`, medium;
  hold-first (new in v5 — the duty blocking the subject test is a "hold …
  in confidence" duty) → `confidentiality`, rival `indemnity`, medium, and
  the same text under v4 is `indemnity`. Pass, all three.
- **(i) Indemnity with its own cap (cap AFTER the verb)** → `indemnity`.
  Pass. **Cap-plus-treat two-duty clause** → `liability_cap`, override False.
  Pass.
- **(j) Exceptions fragments** → `other`/low, score 0, no rival. Pass. The
  3.1-style fragment with "fault" → `delivery`/high, score 1, no rival —
  documented residual (§2.5), not fixed.
- **(k) Near-miss vocabulary** → "treat one another fairly" `other` (score
  0); "keep accurate records" `delivery`; "protect its own staff" `other`
  (score 0); "use delivery vehicles only for transport" `delivery` (the
  use-only alternative matches but the clause contains no `confidential`
  stem, so the gate never engages). Pass, all four.
- **(l) Indemnity for a data incident** → `indemnity`, rival
  `data_protection`, overridden. Pass.
- **(m) "held … in confidence" inside an indemnity clause** → `indemnity`,
  no rival. Pass — "held" is deliberately not a duty verb form (§2.1).
- **(n) Survival clause mentioning "confidentiality duties"** → `survival`,
  no rival. Pass — the mechanism-2 decision pinned in test form (§2.5).
- **(o) Notices clause mentioning Confidential Material** (R2 nda-01-c21
  shape) → `notices`, no rival. Pass — the fallback regression pinned in
  test form (§2.5).
- **(p) Cross-sentence beyond-window negatives** — treat (>80), hold (>80),
  protect (>120) across a sentence boundary → score 0. Pass, all three. The
  windows are BOUNDED: the regex has no sentence guard, so the bound is
  what stops cross-sentence capture. (Two of these tests needed their
  confounding keywords removed during writing — "duration" is a term keyword,
  "shall keep them insured" matches the pre-existing keep-120 alternative
  across sentences; both are noted in the test comments.)

No §4 shape breaks under v5; the indemnity→confidentiality confusion stays 0
on every DEV corpus (§7).

## 4. Boundary no-change proof

`.tmp/probe_mech4_boundary.py` (v4 vs v5 span sets per contract) and the
harness runs below. Clause boundaries (exact spans) are IDENTICAL v4 vs v5 on:

- m3c-r1 DEV: 6/6 contracts — identical (exact-boundary F1 0.973 both).
- m3c DEV: 6/6 contracts — identical (exact-boundary F1 0.958 both).
- R2 DEV: 6/6 contracts — identical.
- R1 DEV: 6/6 contracts — identical.
- Synthetic 6-clause boundary doc in the new unit tests (§6 of the test
  file): spans identical v4 vs v5; only the two confidentiality labels change
  (v4 `[definitions, other, other, indemnity, payment, term]` → v5
  `[definitions, confidentiality, confidentiality, indemnity, payment, term]`).

No boundary exception occurred; none needed justifying.

## 5. Rival-generation change

`secondary_candidate` semantics are unchanged (in-memory field; workstream D
persists it; E consumes it). WHEN a rival is produced changes in one way,
measured on DEV:

- Rivals that existed only because the label was wrong disappear with the fix:
  the 20 recovered conf clauses no longer carry a wrong-category rival (e.g.
  the "term" rival on treat-55 clauses, the "force_majeure" rival on
  protect-long clauses — both now resolve to confidentiality with the rival
  recorded only where a genuine contest remains).
- The protect-long clause with no heading (conf 1 vs force_majeure 1) still
  records its rival — the tie is real. The same clause with a body-like
  heading (gold-nda 2.2 shape, conf 2 vs force_majeure 1) is a clean win with
  NO rival — and under v5 the margin is real duty evidence, where under v3
  the same no-rival outcome came from the heading double-count (docs/m3/33
  §2.3).
- The survival clause carries NO confidentiality rival (§2.5) — a rival there
  would silently lose genuine CS-01 findings, so its absence is a feature,
  not a gap.
- The subject-test guard change (§2.1) is covered by unit test §5
  (`test_subject_override_reads_v5_duty_regex`): default (v4) regex → subject
  test fires → "indemnity"; v5 regex → blocked → None.

The rival is still NOT blindly trusted: every rival-carrying clause in the
new unit tests is correctly labelled with a genuine runner-up. Unit tests
cover the tie shapes (confidentiality/term, confidentiality/indemnity both
orders, liability_cap/indemnity, indemnity/data_protection).

## 6. Version registry record

All three §15.1a places, plus the new v5-only flags:

1. `backend/app/services/segmentation.py`: `CLASSIFIER_VERSION_V4 =
   "m2c-rules-4"` (now frozen); `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-5"`;
   `KNOWN_CLASSIFIER_VERSIONS` now the 6-tuple `("m2a-rules-2",
   "m2c-rules-1", "m2c-rules-2", "m2c-rules-3", "m2c-rules-4",
   "m2c-rules-5")`; new `_KEYWORD_RULES_V5` (= `_KEYWORD_RULES_V4` object)
   / `_KEYWORD_PATTERNS_V5` (fresh compilation); new `_SECRECY_DUTY_RE_V5`,
   `_apply_v5_confidentiality_gate`; `_subject_override(..., duty_re:
   _SECRECY_DUTY_RE = None)` (default v4 regex — v4 behaviour byte-identical);
   `segment_document` flags: `new_rules` (v1+v2+v3+v4+v5), `new_rules_v2`
   (v2+v3+v4+v5), `new_rules_v3` (v3+v4+v5), `new_rules_v4` (v4 only),
   `new_rules_v5` (v5 only). `new_rules_v4` is used ONLY for pattern
   selection (verified by grep), so boundaries are identical by construction.
   Module docstring: M3-C-R2 paragraph describing v5. The two subject-test
   ordering comments (lines ~1334/1762) updated from "m2c-rules-4 only" to
   "m2c-rules-4 and m2c-rules-5"; the `secondary_candidate` /
   `uncertainty_flags` docstrings were already "and later" from v4, so they
   needed no change.
2. `backend/app/services/risk_rules.py`: `KNOWN_CLASSIFIER_VERSIONS` gains
   `"m2c-rules-5"` — one tuple entry only, registration, not a rule change.
   Workstream E owns all other `risk_rules.py` changes.
3. `docs/m2/01-segmentation-design.md`: §5 (v4 → frozen, v5 entry added) +
   new §18.

## 7. Verification (DEV only)

All harness runs below are DEV only, same harness, same commands, v4 baseline
in a detached scratch worktree at base `7a8003b` (where ACTIVE is v4) vs v5
in this worktree (ACTIVE v5). The v4 baseline CANNOT run on this branch: the
harness's `_require_versions_for_e2e` guard requires the requested classifier
to equal the segmenter's ACTIVE version, so requesting v4 on the v5 branch
fails the guard by design (`requested classifier version 'm2c-rules-4' !=
segmenter ACTIVE_CLASSIFIER_VERSION 'm2c-rules-5'`). 0 TEST-gated tests ran in
every dev run (only DEV tests were selected by node id; the gate env var was
never set). Logs: `.tmp/m3c-r1-dev-v4base.log`, `.tmp/m3c-r1-dev-v5.log`,
`.tmp/m3c-dev-v4base.log`, `.tmp/m3c-dev-v5.log`,
`.tmp/m3b-r2-dev-v4base.log`, `.tmp/m3b-r2-dev-v5.log`,
`.tmp/m3b-r1-dev-v4base.log`, `.tmp/m3b-r1-dev-v5.log`.

### 7.1 m3c-r1 DEV harness under v5 — 3/3 pass

`PACTSCOPE_M3C_R1_CLASSIFIER_VERSION=m2c-rules-5`, `test_m3c_r1_gold_dev` +
`test_m3c_r1_e2e_dev` + `test_m3c_r1_segmentation_dev` (v4 baseline: same
three tests at base, 3/3 pass):

- Gold: OVERALL 1.000/1.000/1.000 (202 support) — unchanged from v4.
- E2E DEV: OVERALL **0.995/0.970/0.982**, TP/FP/FN **196/1/6** (v4:
  0.995/0.921/0.956, 186/1/16), FDP 0.005 (unchanged). Per-category v4→v5:
  liability_cap 1.000/1.000 (29/0/0) unchanged; **indemnity_scope
  1.000/1.000 (24/0/0) unchanged**; termination_rights, auto_renewal,
  limitation_period, change_of_control unchanged at 1.000;
  **confidentiality_survival 1.000/0.444/0.615 (8/0/10) → 1.000/1.000/1.000
  (18/0/0)**; payment_terms unchanged 1.000/0.909 (20/0/2); ip_ownership
  unchanged 0.957/0.917 (22/1/2); governing_law unchanged 1.000/0.846
  (11/0/2). Raw candidates 211 → 221; abstentions 378 → 419 (the CS rules
  now see the recovered confidentiality clauses and abstain on some — the
  honest-uncertainty path, cf. gold-NDA §7.6); rejected at gate 0.
- Segmentation: exact-boundary F1 0.973 (unchanged: TP 272/283, 276
  predicted, 0 invalid); matched-only classification accuracy **0.908 →
  0.971**, macro-F1 0.902 → 0.943 (matched 272, correct 247 → 264);
  abstentions **19 (6.9%) → 5 (1.8%)**; completeness **0.873 (247/283) →
  0.933 (264/283)**; targeted unnumbered-PDF family F1 0.917 (unchanged);
  rival labels available 44 → 46, correct 0 both; **indemnity→
  confidentiality confusion: 0, confidentiality→indemnity: 0** (both
  versions).
- Attribution of the 6 remaining FNs (v4: 16): payment_terms 2, ip_ownership
  2, governing_law 2 — the known segmentation losses (payment/ip/
  governing-law merges), NOT classification. The 1 remaining FP is
  ip_ownership (m3c-r1-franchise-01, upstream-error, unmapped ip segment) —
  unchanged from v4.

### 7.2 m3c DEV harness under v5 — 6/6 pass

`PACTSCOPE_M3C_CLASSIFIER_VERSION=m2c-rules-5`, `test_m3c_gold_dev` +
`test_m3c_e2e_dev` + `test_m3c_segmentation_dev` +
`test_m3c_stale_after_resegmentation` + `test_m3c_invalid_reference_rejected`
+ `test_m3c_cross_tenant_isolated` (v4 baseline: same six tests at base,
6/6 pass). Numbers **byte-identical to v4**:

- Gold: OVERALL 1.000/1.000/1.000 (194 support).
- E2E DEV: OVERALL 0.995/0.938/0.966, TP/FP/FN 182/1/12, FDP 0.005;
  confidentiality_survival 1.000/1.000 (18/0/0); indemnity_scope
  1.000/1.000 (16/0/0).
- Segmentation: exact F1 0.958 (TP 250/267, 255 predicted); matched-only
  accuracy 0.968, macro-F1 0.951, completeness 0.906 (242/267); abstentions
  6 (2.4%); targeted unnumbered-PDF family F1 0.867.
- The three scenario tests pass under v5: re-segmentation stales old
  candidates; invalid references are rejected; cross-tenant access is
  denied. (Initial analysis, idempotent rerun, and NOT_SEGMENTED recovery
  are covered by the e2e/gold tests and the spec's journeys, §7.6.)

### 7.3 m3b-r2 DEV harness under v5 — 2/2 pass

`PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=m2c-rules-5`, `test_m3b_r2_gold_dev` +
`test_m3b_r2_e2e_dev` (v4 baseline: same two tests at base, 2/2 pass).
Numbers **byte-identical to v4**:

- Gold: OVERALL 0.955/0.980/0.967 (150 support).
- E2E DEV: OVERALL 0.934/0.940/0.937, TP/FP/FN 141/10/9;
  confidentiality_survival 0.875/0.875 (14/2/2); indemnity_scope
  0.933/0.933 (14/1/1).

### 7.4 m3b-r1 DEV harness — 2/2 pass (v1-pinned, frozen check)

`test_m3b_r1_gold_dev` + `test_m3b_r1_e2e_dev` (classifier hardcoded to
`m2c-rules-1` in that harness — a frozen-version exercise, not a v5
measurement; run once in this worktree and once at base, identical):
Gold 78/0/0 (1.000/1.000/1.000); E2E **78/0/0 (1.000/1.000/1.000)**. This
differs from doc 35 §7.4's 71/0/7 — the improvement is in the BASE, not
from v5: commit `47371c6` (M3-C-R1 workstream E, X-03 narrowed to the
indemnity/confidentiality/liability_cap triangle) is an ancestor of
`7a8003b`, and the 7 FNs doc 35 recorded were all rule-side (X-03
suppressing findings outside the triangle). Verified: the same two tests
at base give the same 78/0/0.

### 7.5 Unit tests

- New `backend/tests/unit/test_segmentation_m2c_r5.py`: **75 tests, 75/75
  pass under v5**. Red phase: the same file copied into a detached scratch
  worktree at base `7a8003b` gives **64 fail / 11 pass** — the 11 passes are
  all v4-behaviour or frozen-version assertions
  (`test_unknown_version_still_rejected`, the seven `_under_v4` tests, the
  three frozen v2/v4-pattern tests); the 64 failures are ImportError for the
  new V5 names (deferred-import helpers) and the ACTIVE-version assertion.
  Green phase: the same file on this branch gives 75/75.
- Existing segmentation unit files (`test_segmentation.py`,
  `test_segmentation_m2c.py`, `test_segmentation_m2c_r2.py`,
  `test_segmentation_m2c_r4.py`, `test_segmentation_m3c.py`,
  `test_segmentation_quality.py`, `test_x03_uncertainty.py`): 6 failures,
  all expected pins (§9.1) — 5 version pins + 1 diagnostic version gate.
  No other test changed outcome. In particular
  `test_x03_uncertainty.py::test_x03_dev_tradeoff` (3 parametrized cases)
  **passes unchanged under v5**: the pinned in-memory DEV e2e counts
  (m3c 182/1/12, m3b-r2 141/10/9, m3b-r1 78/0/0) are identical under v5, so
  no pin update is needed there and docs/m3/36 §3 stays valid.
- `ruff check` + `ruff format` over the changed files: clean (the format
  diff touched only this workstream's own lines). `mypy` on
  `app/services/segmentation.py` + `app/services/risk_rules.py`: no issues.
- The full backend suite was NOT run (per brief: workstream E owns the
  serial full gate).

### 7.6 Gold-NDA — in-memory + live pipeline

In-memory e2e (probe4-style runner, reproduces B's v3 11/15 and v4 5/7
byte-for-byte): **v5 = 10 candidates / 13 abstentions**. Labels: 2.1, 2.2,
2.3, 3.2, 4.1, 4.2 confidentiality (4.2 via inheritance from recovered 4.1);
3.1 stays delivery/high; the wrong-category LP-03 finding on 3.2 is gone.
Candidates: CS-01 ×6 (2.1, 2.2, 2.3, 3.2, 4.1, 4.2) + CS-03 ×4 (2.1, 2.2,
2.3, 4.2). Abstentions: CS-02 A-02 ×6, CS-03 A-02 ×2, GL-02/03 ×1 each, IP
A-02 ×3. The entire gap to 11/15 is the single clause 3.1 (§2.5).

Live pipeline (Playwright `web/e2e/risk-candidates.spec.ts` as a dev check
in this worktree, API on :8001 + web dev server on :3001, serial, AFTER the
commit-2 version-string pins): **6 failed / 1 passed (7.3m)**. The 1 pass is
the empty-state journey (it asserts no candidates). All 6 failures are the
SAME locator: the banner "Analysis complete — 11 potential issues
identified in run …" / diagnostics "Candidates: 11 · Abstentions: 15 ·
Rejected verification: 0". The live page shows **"Analysis complete — 10
potential issues identified"** and **"Candidates: 10 · Abstentions: 13 ·
Rejected verification: 0"** (6 distinct run ids in the saved error
contexts), with the per-rule breakdown CS-01 6/0, CS-02 0/6, CS-03 4/2,
GL-02/03 0/1 each, IP-01/02/03 0/1 each — exactly the in-memory prediction
above. The version string flows through: "Rule set m3b-rules-3 · Classifier
m2c-rules-5 · Purpose evaluation". The count expectation (11/15) is NOT
changed in this branch — it is the coordinator/founder decision owed (§1).
Every failing journey reached the count assertion (segmentation with the v5
string, analysis completing, idempotent re-run, re-segmentation staling,
NOT_SEGMENTED 409 + retry all worked to that point); the cross-tenant and
overflow assertions themselves were not reached, because they come after
the count assertion in those tests. Pre-pin, the same spec failed 7/7 at
the version-string helper ("Segmented 15 clauses using m2c-rules-4") —
the pins moved every journey past segmentation to the count.

## 8. Deliberately NOT changed

See §2.5–§2.8 (mechanisms 2–6 with measured evidence). In addition:

- **Generic taxonomy-order tie-break** — kept (doc 35 §8 reasoning stands).
- **"cover" as a keyword / "cover … against/for … loss" / "reimburse" /
  "defend" as indemnity verbs** — not added (doc 35 §8; no new attestation).
- **First-operative-sentence requirement for the subject test** — not added
  (position guards do the same job).
- **Boundary/splitting logic** — untouched; none occurred (§4).
- **X-03 alone as the fix** — not used (doc 35 §8).

## 9. Known fallout and follow-ups (coordinator-owned unless noted)

### 9.1 Version pins — SEPARATE commit 2 in this branch (test-only)

The version bump moves ACTIVE to v5; files pinning the literal
`"m2c-rules-4"` now fail (all are assertions on the version stamp, not on
behaviour — the underlying span/label/confidence comparisons in the same
tests still pass). These are updated in commit 2 of this branch (test-only,
listed explicitly; see the pin-change table in the workstream-C report):

- `backend/tests/evaluation/test_m3b_r2_eval.py:159`,
  `test_m3c_eval.py:196`, `test_m3c_r1_eval.py:231` — harness defaults +
  docstrings, `"m2c-rules-4"` → `"m2c-rules-5"`. (`test_m3c_r2_eval.py`
  is NOT in this base — workstream D owns it on a separate branch; do NOT
  create or touch it.)
- `backend/tests/integration/test_m3c_regression.py` —
  `test_active_clauses_carry_active_and_frozen_versions_stay_selectable`
  asserts `clause_service.ACTIVE_CLASSIFIER_VERSION == V4` (V4→V5) +
  docstring line 28; `V4 = "m2c-rules-4"` constant. Frozen v2/v3 baselines
  (`test_r1_r2_dev_baselines_unchanged_under_v3`) stay.
- `backend/tests/unit/test_segmentation_m2c_r2.py::test_version_constants`
  → v5 (ACTIVE + KNOWN 6-tuple + `CLASSIFIER_VERSION_V4` assert).
- `backend/tests/unit/test_segmentation_m3c.py`: `test_m3c_version_registered`,
  `test_m3c_segmenter_rules_are_v2_rules` (line 199),
  `test_layout_pdf_unnumbered_sections_split_per_paragraph` (line 233) → v5.
- `backend/tests/unit/test_segmentation_m2c_r4.py::test_version_constants_v4`
  → v5 (active-version assertion, NOT a historical-version exercise; rest
  of file stays v4-historical). `test_risk_rules_registers_v4` needs NO
  change (v4 stays registered; tuple equality still holds).
- `backend/tests/integration/test_analysis_api.py:72,287` → v5.
- `web/e2e/*.spec.ts` live-UI version strings: `risk-candidates.spec.ts`
  lines 136, 256, 334 (+ header 18–19), `segment-action.spec.ts` 8 expects
  (+ header 23–24), `segmentation-quality.spec.ts` line 46 + line 165.
- `backend/tests/unit/test_x03_uncertainty.py::test_x03_dev_tradeoff` —
  NO change needed (§7.5: counts identical under v5).
  `backend/tests/integration/test_x03_uncertainty.py:55` SQL seed hardcodes
  'm2c-rules-4' as fixture row data — keep (v4 stays registered; the test
  checks X-03 reads the row's rival whatever version recorded it).

### 9.2 Diagnostic extension — coordinator-owned, do NOT edit in this branch

`test_segmentation_m3c.py::test_flags_agree_with_diagnostic` fails under v5
because `segmentation_quality.py` `FLAG_VERSIONS = ("m2c-rules-3",
"m2c-rules-4")` and `SAME_LABEL_GUARD_VERSIONS = (..., "m2c-rules-4")`
don't include v5, so `diagnose()` doesn't assess U10 for v5 or apply the
segmenter-flags override (same pattern as the R1 precedent, doc 35 §9.2;
coordinator commit `fcd54bf` extended the diagnostic to v4).
`segmentation_quality.py` is NOT in this workstream's exclusive files — do
not edit it here. The fix is the two-tuple extension (add `"m2c-rules-5"`
to both). Evidence (`.tmp/probe_u10.py`): the segmenter's U10 is
version-independent (uses default V2 patterns in `_classify_v2`; the
diagnostic's `_classify_block` also uses V2) — U10 identical v4 vs v5.
**U8 differs legitimately**: U8 = type `other` + low confidence + >1
sentence (docs/m3/28 §5); under v4 the mislabelled conf clauses carried
U8, under v5 they label confidentiality so U8 clears (18/24 DEV contracts
have flag diffs, all U8 clearances on fixed clauses). The segmenter is
innocent; the diagnostic's version gate is the cause.

### 9.3 Environment notes (this round)

- The full backend suite was NOT run (per brief: serial only, no full
  suite). The frozen TEST gate was NOT run (coordinator runs it once, on
  the finalized implementation).
- Shared-DB serial rule: before every DB-backed run, `ps` was checked for
  other pytest processes; the only concurrent pytest processes observed
  were other projects' suites (PayableFix adversarial, elarigent MVP
  encryption) on their own databases — none touched the PactScope test DB.
  No PactScope pytest ever ran concurrently with mine.
- **Test DB outage during verification:** a backgrounded exec was SIGTERMed
  mid-run (2026-11-22 ~06:03 UTC), which killed the in-flight m3c v4
  baseline run AND took the PactScope postgres cluster down (postmaster
  gone; `pg_isready` connection refused). The cluster was restarted with
  the pgserver fallback binaries (`~/.local/lib/python3.12/site-packages/
  pgserver/pginstall/bin/pg_ctl`, postgres 16.2) — crash recovery clean
  (redo done, checkpoint complete, ready to accept connections). The
  interrupted m3c v4 baseline run was re-run in full afterwards (6/6 pass).
  **Apt PostgreSQL is wiped again** (`/usr/lib/postgresql/16/bin` does not
  exist), so `scripts/db-start.sh` (which hardcodes that path) will fail
  until apt postgresql-16 is reinstalled — coordinator/founder note, not a
  v5 issue; the cluster currently runs on the pgserver binaries.
- **Playwright web-server quirk:** the worktree's symlinked `web/node_modules`
  is rejected by Turbopack ("Symlink node_modules is invalid, it points out
  of the filesystem root"), so the Playwright config's web server exits
  early. The worktree now carries a REAL copy of `node_modules` (862M,
  copied from the shared checkout; gitignored, never commit). The
  `backend/.venv` symlink still works (uvicorn runs from it).
- **Playwright post-pin result:** `risk-candidates.spec.ts` 6 failed / 1
  passed (7.3m) — all 6 failures are the "11 potential issues" count
  locator; the live page shows 10 candidates / 13 abstentions / 0
  rejected (§7.6). The count expectation is NOT changed in this branch.
- **Playwright pre-pin result:** the same spec failed 7/7 at the
  version-string helper — the commit-2 pins moved every journey past
  segmentation to the count assertion.

## 10. Files changed

Branch `work/m3c-r2-c` (base `work/m3c-r2` @ `7a8003b`; never merged to
anywhere else):

- `backend/app/services/segmentation.py` (classification logic only) — v5
  constants, rules, duty regex, v5 gate, subject-test `duty_re` parameter,
  `new_rules_v5` flag.
- `backend/app/services/risk_rules.py` — one tuple entry (registration only).
- `backend/tests/unit/test_segmentation_m2c_r5.py` (new, 75 tests).
- `docs/m3/37-m3c-r2-classifier-changes.md` (this file).
- `docs/m2/01-segmentation-design.md` — §5 + new §18.

Commits (two, in order): (1) implementation + new unit tests + docs — the
five files above; (2) test-only pin updates — the files listed in §9.1.
The exact commit hashes are recorded in the workstream-C report to the
coordinator. Pushed to `origin/work/m3c-r2-c`. Do NOT merge into
`work/m3c-r2` — the coordinator merges.
